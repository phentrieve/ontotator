"""Who was given a text's tool proposals, and when first (issue 602).

A lead may change a text's annotation mode, so a person who checked the tool
proposals of a text can afterwards annotate it from scratch. That is allowed;
it is recorded instead. Every time the server hands a person the tool
proposals of a text version (a proposal check or a consolidation opening,
a read-only view of the proposal version, a proposal set), the first such
read per person and version is kept in ``proposal_reads``. A submission then
records whether its author had read the proposals of any version of the
same text (case and language) before it, and when first
(``submissions.proposals_seen_before``, ``proposals_seen_at``).

Reads before migration 0060 were never recorded: older submissions keep
NULL, which every reader shows as unknown, never as "not seen".
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Literal

from sqlalchemy import Connection, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import aliased

from ontotator.storage.database import Database
from ontotator.storage.overview_tables import ProposalReadRow
from ontotator.storage.tables import (
    DocumentRow,
    ProjectRow,
    SubmissionRow,
    UserRow,
)

ReadVia = Literal["proposal_check", "consolidation", "read_only"]
# (seen before, first seen at): (None, None) is unknown.
SeenFact = tuple[bool | None, datetime | None]
UNKNOWN: SeenFact = (None, None)


def record_read(
    conn: Connection,
    project_id: int,
    document_id: str,
    via: ReadVia,
    *,
    user_id: int | None = None,
    pseudonym: str | None = None,
) -> None:
    """Keep the first read of ``document_id``'s proposals by one person.

    The person is ``user_id`` or, for a workspace key, its ``pseudonym``. A
    later read inserts nothing (the table is append-only).
    """
    if user_id is None:
        if pseudonym is None:
            raise ValueError("record_read needs a user_id or a pseudonym")
        user_id = conn.execute(
            select(UserRow.id).where(UserRow.pseudonym == pseudonym)
        ).scalar_one_or_none()
        if user_id is None:
            return
    conn.execute(
        insert(ProposalReadRow)
        .values(
            project_id=project_id,
            user_id=user_id,
            document_id=document_id,
            via=via,
        )
        .on_conflict_do_nothing()
    )


def record_read_by_key(
    db: Database,
    project_key: str,
    document_id: str,
    via: ReadVia,
    *,
    user_id: int | None = None,
    pseudonym: str | None = None,
) -> None:
    """``record_read`` in its own transaction, for a route that read the
    proposals in a read-only snapshot. Call it after the snapshot closed."""
    with db.transaction() as conn:
        project_id = conn.execute(
            select(ProjectRow.id).where(ProjectRow.project_key == project_key)
        ).scalar_one_or_none()
        if project_id is None:
            return
        record_read(
            conn, project_id, document_id, via, user_id=user_id, pseudonym=pseudonym
        )


def seen_before_submit(
    conn: Connection, project_id: int, pseudonym: str, document_id: str
) -> SeenFact:
    """Whether ``pseudonym`` had read the proposals of any version of the
    text of ``document_id`` (same case and language) up to now, and when
    first: the fact a new submission records."""
    text = aliased(DocumentRow)
    first = conn.execute(
        select(func.min(ProposalReadRow.first_read_at))
        .join(UserRow, UserRow.id == ProposalReadRow.user_id)
        .join(
            DocumentRow,
            (DocumentRow.project_id == ProposalReadRow.project_id)
            & (DocumentRow.document_id == ProposalReadRow.document_id),
        )
        .join(
            text,
            (text.project_id == DocumentRow.project_id)
            & (text.case_id == DocumentRow.case_id)
            & (text.language == DocumentRow.language),
        )
        .where(
            ProposalReadRow.project_id == project_id,
            UserRow.pseudonym == pseudonym,
            text.document_id == document_id,
            ProposalReadRow.first_read_at <= func.now(),
        )
    ).scalar_one_or_none()
    return (True, first) if first is not None else (False, None)


def stored_facts(
    conn: Connection, project_id: int, submission_ids: Iterable[str]
) -> dict[str, SeenFact]:
    """The recorded fact of each named submission; unknown ones are left out."""
    wanted = sorted(set(submission_ids))
    if not wanted:
        return {}
    return {
        row.submission_id: (row.proposals_seen_before, row.proposals_seen_at)
        for row in conn.execute(
            select(
                SubmissionRow.submission_id,
                SubmissionRow.proposals_seen_before,
                SubmissionRow.proposals_seen_at,
            ).where(
                SubmissionRow.project_id == project_id,
                SubmissionRow.submission_id.in_(wanted),
                SubmissionRow.proposals_seen_before.is_not(None),
            )
        )
    }


def first_reads(
    conn: Connection, project_id: int, texts: Iterable[tuple[str, str]]
) -> dict[tuple[str, str], dict[int, datetime]]:
    """Per text (case, language): who read the proposals of any of its
    versions, by user id, with the first time."""
    wanted = sorted(set(texts))
    if not wanted:
        return {}
    rows = conn.execute(
        select(
            DocumentRow.case_id,
            DocumentRow.language,
            ProposalReadRow.user_id,
            func.min(ProposalReadRow.first_read_at).label("first"),
        )
        .join(
            DocumentRow,
            (DocumentRow.project_id == ProposalReadRow.project_id)
            & (DocumentRow.document_id == ProposalReadRow.document_id),
        )
        .where(
            ProposalReadRow.project_id == project_id,
            tuple_(DocumentRow.case_id, DocumentRow.language).in_(wanted),
        )
        .group_by(DocumentRow.case_id, DocumentRow.language, ProposalReadRow.user_id)
    ).all()
    found: dict[tuple[str, str], dict[int, datetime]] = {}
    for row in rows:
        found.setdefault((row.case_id, row.language), {})[row.user_id] = row.first
    return found
