"""Migration 0061 (issue 688): ``submission_editorial_corrections``, purely
additive. Follows 0060 (proposal reads), which follows 0059 (term link
templates): one head, 0059 → 0060 → 0061, up and down."""

from __future__ import annotations

from typing import Any

from alembic import command
from alembic.script import ScriptDirectory
from pg_harness import unmigrated_database_url
from sqlalchemy import Connection, create_engine, text

from ontotator.storage.schema import (
    alembic_config,
    current_revision,
    head_revision,
    upgrade,
)

REVISION = "0061"
PREVIOUS = "0060"
BEFORE = "0059"
S = "ontotator"


def _table(conn: Connection) -> int:
    found: Any = conn.execute(
        text(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema ="
            f" '{S}' AND table_name = 'submission_editorial_corrections'"
        )
    ).scalar_one()
    return int(found)


def test_one_head_follows_proposal_reads():
    scripts = ScriptDirectory.from_config(alembic_config())
    assert scripts.get_heads() == [head_revision()]
    revision = scripts.get_revision(REVISION)
    assert revision is not None and revision.down_revision == PREVIOUS
    previous = scripts.get_revision(PREVIOUS)
    assert previous is not None and previous.down_revision == BEFORE


def test_the_table_comes_with_0061_and_goes_with_its_downgrade(tmp_path):
    url = unmigrated_database_url(tmp_path / "annotation-editorial-migration.db")
    upgrade(url, BEFORE)
    engine = create_engine(url)
    try:
        upgrade(url, PREVIOUS)
        with engine.begin() as conn:
            assert _table(conn) == 0
        upgrade(url, REVISION)
        with engine.begin() as conn:
            assert _table(conn) == 1
            triggers = {
                row[0]
                for row in conn.execute(
                    text(
                        "SELECT tgname FROM pg_trigger t"
                        " JOIN pg_class c ON c.oid = t.tgrelid"
                        " JOIN pg_namespace n ON n.oid = c.relnamespace"
                        f" WHERE n.nspname = '{S}'"
                        " AND c.relname = 'submission_editorial_corrections'"
                        " AND NOT t.tgisinternal"
                    )
                )
            }
            assert {
                "submission_editorial_corrections_append_only",
                "submission_editorial_corrections_no_truncate",
            } <= triggers
            command.downgrade(alembic_config(conn), PREVIOUS)
        with engine.begin() as conn:
            assert (current_revision(conn), _table(conn)) == (PREVIOUS, 0)
            command.downgrade(alembic_config(conn), BEFORE)
        with engine.begin() as conn:
            assert current_revision(conn) == BEFORE
        upgrade(url, REVISION)
        with engine.begin() as conn:
            assert (current_revision(conn), _table(conn)) == (REVISION, 1)
    finally:
        engine.dispose()
