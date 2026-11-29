"""The real Ontotator app on a fresh test database, for the integration test.

Runs in the main project's environment (``uv run --project <repo>``), never
in the MCP server's. Creates a system administrator, two annotators and two
API tokens, prints one JSON line with the address and the tokens on stdout,
then serves until stdin closes and drops its databases. ``POST
/__test_scenario__?name=...`` builds one of the browser tests' scenario
projects (submitted annotations, final results, translation reviews: work
that only people in the web interface can make) and returns it with a
personal API token of its lead. The database is a
copy of the test template on the server named by ``ONTOTATOR_TEST_PG_URL``;
``PYTEST_XDIST_WORKER`` must be unique, so that only this process's
databases are created and dropped (``tests/pg_harness.py``).
"""

from __future__ import annotations

import json
import socket
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))

import uvicorn  # noqa: E402
from auth_harness import ensure_user  # noqa: E402
from fastapi import FastAPI, HTTPException, Query  # noqa: E402
from ontotator.api.app import create_app  # noqa: E402
from ontotator.auth.audit import Actor  # noqa: E402
from ontotator.config import AppConfig  # noqa: E402
from pg_harness import database_url_for, reset  # noqa: E402

ALL_SCOPES = ["read", "import", "export", "project-admin", "admin"]
LEAD_SCOPES = ["read", "import", "export", "project-admin"]


def register_scenario_route(app: FastAPI) -> None:
    """``POST /__test_scenario__``: a fresh scenario project and a token of
    its lead. ``consolidation`` is the two-annotator text with findings of
    ``browser_consolidation_scenarios``; ``blind-consolidation`` the same
    text consolidated by ``adj`` with annotator names hidden, with personal
    ``read`` tokens of ``adj`` and of the annotator ``ann-0001`` in
    ``tokens``; ``QUESTION_FOR_LEAD`` comes with a ``read`` and
    ``project-admin`` token of its reviewer ``ana``; every other name is a Documents scenario
    (``browser_documents_scenarios.registry``) or a lead workflow scenario
    (``browser_lead_workflow_scenarios.BUILDERS``)."""

    @app.post("/__test_scenario__")
    def scenario(name: str = Query(...)) -> dict[str, object]:
        import browser_consolidation_scenarios as consolidation
        import browser_lead_workflow_scenarios as lead_workflow
        from browser_documents_scenarios import registry

        people: tuple[str, ...] = ()
        scopes = ["read"]
        if name == "consolidation":
            built = consolidation.build(app, started=False)
        elif name == "blind-consolidation":
            built = consolidation.build(app, started=True, blind=True)
            people = ("adj", "ann-0001")
        elif name in registry():
            built = registry()[name](app)
        elif name in lead_workflow.BUILDERS:
            built = lead_workflow.BUILDERS[name](app)
            if name == "QUESTION_FOR_LEAD":
                # Issue 597: the translation reviewer asks the lead (ask_lead).
                people, scopes = ("ana",), ["read", "project-admin"]
        else:
            raise HTTPException(404, f"Unknown scenario {name!r}")
        issued = app.state.api_tokens.create(
            Actor.cli(),
            built["users"]["lead"],
            name="mcp integration lead",
            scopes=LEAD_SCOPES,
            lifetime_days=1,
        )
        tokens = {
            person: app.state.api_tokens.create(
                Actor.cli(),
                built["users"][person],
                name=f"mcp integration {person}",
                scopes=scopes,
                lifetime_days=1,
            ).secret
            for person in people
        }
        return {**built, "token": issued.secret, "tokens": tokens}

    app.router.routes.insert(0, app.router.routes.pop())


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="ontotator-mcp-it-") as folder:
        root = Path(folder)
        port = _free_port()
        app = create_app(
            AppConfig(
                workspace_dir=root,
                database_url=database_url_for(root / "mcp.db"),
                port=port,
            )
        )
        register_scenario_route(app)
        try:
            ensure_user(app, "root", system_admin=True)
            for name in ("ann1", "ann2"):
                ensure_user(app, name)
            tokens = app.state.api_tokens
            admin = tokens.create(
                Actor.cli(),
                "root",
                name="mcp integration",
                scopes=ALL_SCOPES,
                kind="system",
                lifetime_days=1,
            )
            reader = tokens.create(
                Actor.cli(), "root", name="mcp read only", scopes=["read"]
            )
            print(
                json.dumps(
                    {
                        "url": f"http://127.0.0.1:{port}",
                        "admin_token": admin.secret,
                        "read_token": reader.secret,
                    }
                ),
                flush=True,
            )
            server = uvicorn.Server(
                uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
            )

            def stop_on_eof() -> None:
                # The test closes stdin to stop the server; a signal would end
                # the process before the test databases are dropped.
                sys.stdin.read()
                server.should_exit = True

            threading.Thread(target=stop_on_eof, daemon=True).start()
            server.run()
        finally:
            reset()


if __name__ == "__main__":
    main()
