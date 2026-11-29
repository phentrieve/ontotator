"""Migration 0060 (issue 602): ``proposal_reads`` and the two nullable
columns of ``submissions``, purely additive. It follows 0059 (link templates
for term codes); one head, up and down."""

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

REVISION = "0060"
PREVIOUS = "0059"
S = "ontotator"


def _previous() -> str:
    scripts = ScriptDirectory.from_config(alembic_config())
    revision = scripts.get_revision(REVISION)
    assert revision is not None
    previous = revision.down_revision
    assert isinstance(previous, str)
    return previous


def _shape(conn: Connection) -> tuple[int, int]:
    table: Any = conn.execute(
        text(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema ="
            f" '{S}' AND table_name = 'proposal_reads'"
        )
    ).scalar_one()
    columns: Any = conn.execute(
        text(
            "SELECT count(*) FROM information_schema.columns WHERE table_schema ="
            f" '{S}' AND table_name = 'submissions' AND column_name IN"
            " ('proposals_seen_before', 'proposals_seen_at')"
        )
    ).scalar_one()
    return int(table), int(columns)


def test_one_head_and_0060_follows_0059() -> None:
    scripts = ScriptDirectory.from_config(alembic_config())
    assert scripts.get_heads() == [head_revision()]
    assert _previous() == PREVIOUS


def test_the_table_and_columns_come_with_0060_and_go_with_its_downgrade(
    tmp_path: Any,
) -> None:
    previous = _previous()
    url = unmigrated_database_url(tmp_path / "proposal-reads-migration.db")
    upgrade(url, previous)
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            assert _shape(conn) == (0, 0)
        upgrade(url, REVISION)
        with engine.begin() as conn:
            assert _shape(conn) == (1, 2)
            command.downgrade(alembic_config(conn), previous)
        with engine.begin() as conn:
            assert (current_revision(conn), _shape(conn)) == (previous, (0, 0))
        upgrade(url, REVISION)
        with engine.begin() as conn:
            assert (current_revision(conn), _shape(conn)) == (REVISION, (1, 2))
            # Append-only: a recorded read is never changed or deleted.
            triggers = conn.execute(
                text(
                    "SELECT count(*) FROM information_schema.triggers WHERE"
                    f" event_object_schema = '{S}' AND event_object_table ="
                    " 'proposal_reads'"
                )
            ).scalar_one()
            assert triggers >= 2
    finally:
        engine.dispose()
