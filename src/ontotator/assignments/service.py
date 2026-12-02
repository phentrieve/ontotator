"""Transactional assignment administration; drafts and submissions stay untouched.

Administrative writes acquire members SHARED -> project EXCLUSIVE -> sorted
actor SHARE / target NO KEY UPDATE -> assignment NO KEY UPDATE. Membership
writes take members EXCLUSIVE, and settings/imports share the project lock.
Ordinary document commands must take compatible advisory locks before their
draft/assignment rows; they need not serialize on this administrative mutex.
"""

from __future__ import annotations

from builtins import list as List
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal, cast

from pydantic import ValidationError
from sqlalchemy import (
    Connection,
    RowMapping,
    Select,
    and_,
    case,
    func,
    insert,
    select,
    tuple_,
    update,
)

from ontotator.assignments.eligibility import (
    annotation_waits,
    check_variant_assignable,
    check_work_plan,
    conflicting_tasks,
    load_variants,
    open_review_documents,
    reads_all,
    review_covers,
    translation_context,
)
from ontotator.auth.accounts import normalize_username
from ontotator.auth.audit import Actor, record_audit
from ontotator.authz.memberships import grant_lead_self_role
from ontotator.authz.policy import (
    ADMINISTRATION_TASKS,
    TASK_ROLES,
    Access,
    Action,
    Role,
    Task,
    can,
    may_take,
)
from ontotator.authz.project_authority import (
    hidden_from_token,
    require_project_management,
)
from ontotator.domain.annotation_modes import AnnotationMode, workspace_mode
from ontotator.domain.errors import DomainError
from ontotator.domain.next_steps import translations_accepted
from ontotator.domain.translation_review import ReviewDecisionCode
from ontotator.domain.variants import VariantInfo
from ontotator.domain.workspace import WorkspaceMode
from ontotator.projects.assignments import revoke_assignments
from ontotator.storage.database import Database
from ontotator.storage.live_submissions import live_submission_ref
from ontotator.storage.plan_tables import DiscardedVariantRow, EditorialCorrectionRow
from ontotator.storage.repository import _lock_id
from ontotator.storage.tables import (
    AssignmentRow,
    AuditEventRow,
    DocumentRow,
    ProjectMembershipRow,
    ProjectRow,
    TranslationReviewDraftRow,
    UserLanguageRow,
    UserRow,
)
from ontotator.storage.text_pause import PauseCause, pause_causes, pause_columns
from ontotator.storage.text_settings import effective_per_text

TASK_FOR_MODE: dict[WorkspaceMode, Task] = {
    "independent": "annotate",
    "review": "review",
    "proposal_check": "annotate",
}
AssignmentStatus = Literal["open", "in_progress", "submitted", "reopened"]


@dataclass(frozen=True)
class Assignment:
    id: int
    project_key: str
    document_id: str
    user_id: int
    username: str
    pseudonym: str
    task: Task
    status: AssignmentStatus
    created_at: datetime
    updated_at: datetime
    revoked_at: datetime | None
    last_submission_id: str | None
    external_id: str | None = None
    active_round_id: str | None = None
    workflow_revision: int = 0
    # Paused by any cause (``storage.text_pause``); ``pause_causes`` names
    # them, ``hold_reason`` is the report's reason, else the lead's.
    held: bool = False
    hold_reason: str | None = None
    pause_causes: tuple[PauseCause, ...] = field(default_factory=tuple)
    lead_pause_reason: str | None = None
    # FD1: the lead's own translation review of a rejected or queried version.
    lead_correction: bool = False
    # Fixed at creation for task ``annotate`` (plan P3); None for other tasks.
    annotation_mode: AnnotationMode | None = None


def second_review_requests(
    conn: Connection, rounds: Mapping[int, str | None]
) -> dict[int, tuple[datetime, str]]:
    """When and why a lead asked for the review of each assignment with
    "Request correction…": the ``translation.correction_requested`` audit
    event of the assignment's current round (``rounds``: assignment id ->
    active round id). A later round of the task (the lead reopened it, the
    reviewer started a new one) is not that request any more.
    """
    wanted = {str(aid): rid for aid, rid in rounds.items() if rid}
    if not wanted:
        return {}
    events = conn.execute(
        select(AuditEventRow.target_id, AuditEventRow.at, AuditEventRow.details)
        .where(
            AuditEventRow.target_type == "assignment",
            AuditEventRow.target_id.in_(sorted(wanted)),
            AuditEventRow.action == "translation.correction_requested",
        )
        .order_by(AuditEventRow.id)
    )
    found: dict[int, tuple[datetime, str]] = {}
    for event in events:
        details = event.details or {}
        if details.get("round_id") == wanted[event.target_id]:
            found[int(event.target_id)] = (event.at, str(details.get("reason") or ""))
    return found


@dataclass(frozen=True)
class ReasonAddition:
    """A lead's addition to the reason of a correction request (issue 483),
    as the reviewer reads it: what and when. The reviewer reads "the lead",
    not the lead's name, as for the reason itself."""

    note: str
    added_at: datetime


def correction_reason_additions(
    conn: Connection, rounds: Mapping[int, str | None]
) -> dict[int, list[tuple[datetime, str, int | None]]]:
    """The additions to the reason of each assignment's correction request,
    oldest first, as (added_at, note, added_by) (``rounds``: assignment id ->
    active round id). Additions to the request of an earlier round of the
    task are not the current request's."""
    from ontotator.storage.plan_tables import CorrectionReasonAdditionRow as Row

    wanted = {aid: rid for aid, rid in rounds.items() if rid}
    if not wanted:
        return {}
    found: dict[int, list[tuple[datetime, str, int | None]]] = {}
    for row in conn.execute(
        select(Row.assignment_id, Row.round_id, Row.note, Row.added_by, Row.added_at)
        .where(Row.assignment_id.in_(sorted(wanted)))
        .order_by(Row.id)
    ):
        if row.round_id == wanted[row.assignment_id]:
            found.setdefault(row.assignment_id, []).append(
                (row.added_at, row.note, row.added_by)
            )
    return found


def reason_additions(
    conn: Connection, rounds: Mapping[int, str | None]
) -> dict[int, tuple[ReasonAddition, ...]]:
    """``correction_reason_additions`` as the reviewer reads them."""
    return {
        aid: tuple(ReasonAddition(note, at) for at, note, _ in items)
        for aid, items in correction_reason_additions(conn, rounds).items()
    }


def query_answer_times(
    conn: Connection, assignment_ids: Sequence[int]
) -> dict[int, datetime]:
    """When a lead decided the query of each submitted translation review
    (issue 483): only the task's current submission counts."""
    if not assignment_ids:
        return {}
    from ontotator.storage.plan_tables import QueryDecisionRow
    from ontotator.storage.tables import TranslationReviewRow

    rows = conn.execute(
        select(AssignmentRow.id, QueryDecisionRow.decided_at)
        .join(
            TranslationReviewRow,
            TranslationReviewRow.assignment_id == AssignmentRow.id,
        )
        .join(QueryDecisionRow, QueryDecisionRow.review_id == TranslationReviewRow.id)
        .where(
            AssignmentRow.id.in_(sorted(assignment_ids)),
            AssignmentRow.last_submission_id
            == func.concat("tr-", TranslationReviewRow.id),
        )
    )
    return {row.id: row.decided_at for row in rows}


def submitted_review_decisions(
    conn: Connection, assignment_ids: Sequence[int]
) -> dict[int, ReviewDecisionCode]:
    """The decision of each submitted translation review (issue 472): only
    the task's current submission counts, as for ``query_answer_times``."""
    if not assignment_ids:
        return {}
    from ontotator.storage.tables import TranslationReviewRow

    rows = conn.execute(
        select(AssignmentRow.id, TranslationReviewRow.decision)
        .join(
            TranslationReviewRow,
            TranslationReviewRow.assignment_id == AssignmentRow.id,
        )
        .where(
            AssignmentRow.id.in_(sorted(assignment_ids)),
            AssignmentRow.last_submission_id
            == func.concat("tr-", TranslationReviewRow.id),
        )
    )
    return {row.id: cast(ReviewDecisionCode, row.decision) for row in rows}


def latest_reopen(
    conn: Connection, assignment_id: int
) -> tuple[datetime, str | None] | None:
    """When and why a lead last reopened the task (``assignment.reopen``)."""
    event = conn.execute(
        select(AuditEventRow.at, AuditEventRow.details)
        .where(
            AuditEventRow.target_type == "assignment",
            AuditEventRow.target_id == str(assignment_id),
            AuditEventRow.action == "assignment.reopen",
        )
        .order_by(AuditEventRow.id.desc())
        .limit(1)
    ).first()
    if event is None:
        return None
    return event.at, (event.details or {}).get("reason") or None


@dataclass(frozen=True)
class TaskSummary:
    assignment_id: int
    project_key: str
    project_name: str
    document_id: str
    language: str
    task: Task
    status: AssignmentStatus
    updated_at: datetime
    external_id: str | None = None
    active_round_id: str | None = None
    workflow_revision: int = 0
    held: bool = False
    hold_reason: str | None = None
    pause_causes: tuple[PauseCause, ...] = field(default_factory=tuple)
    lead_pause_reason: str | None = None
    source_language: str | None = None
    target_language: str | None = None
    # The text label's case ID (spec "Text label"), and the version and its
    # origin ("v2 corrected", R-11).
    case_id: str | None = None
    version: int | None = None
    origin: str | None = None
    # Spec A.7: failed automatic checks of the reviewed version (the list
    # ReviewWorkspace.failed_checks shows; 0 for a version after the first, which
    # was never checked); None for other tasks.
    failed_check_count: int | None = None
    # Spec 2026-10-23 §2: the assignment date and the annotation mode fixed
    # at assignment time (annotate only).
    assigned_at: datetime | None = None
    annotation_mode: AnnotationMode | None = None
    # A reopened task: when and why the lead reopened it (the latest
    # ``assignment.reopen`` audit event); None for other statuses.
    reopened_at: datetime | None = None
    reopen_reason: str | None = None
    # An open consolidation: the lead's reason from the start command (#146);
    # None without one and for other tasks.
    consolidation_reason: str | None = None
    # A translation review the lead asked for with "Request correction…": when
    # and why (the ``translation.correction_requested`` audit event of the
    # task's current round); None for other tasks.
    second_review_at: datetime | None = None
    second_review_reason: str | None = None
    # What the lead added to that reason afterwards (issue 483), oldest first;
    # None without an addition.
    second_review_additions: tuple[ReasonAddition, ...] | None = None
    # A submitted translation review that asked a query: when the lead decided
    # it (issue 483; the answer is in the review's workspace); None otherwise.
    query_answered_at: datetime | None = None
    # A submitted translation review: the reviewer's decision, so My tasks
    # says more than "Submitted" (issue 472); None for other tasks.
    review_decision: ReviewDecisionCode | None = None
    # Issue 688: set when a lead made a formal editorial correction to this
    # task's latest submitted annotation.
    editorial_corrected_at: datetime | None = None
    editorial_correction_reason: str | None = None
    editorial_corrected_by_label: str | None = None
    editorial_correction_operations_count: int | None = None
    # How many editorial corrections lead to the latest submission (the
    # fields above name the last one).
    editorial_correction_count: int | None = None
    # R-26: a lead answered one of the owner's reports on this task since the
    # owner last opened it.
    report_answered: bool = False
    # The answered report to open (the latest answered one), for the
    # "Answer to your report" link.
    answered_report_id: str | None = None
    # Issue 597: a lead answered one of the owner's questions to the lead on
    # this task, and the owner has not marked the answer read in the task.
    # A factory default keeps the field optional in the generated types.
    question_answered: bool = field(default_factory=lambda: False)
    # Issue 213: an annotation task that opens once the translation review of
    # its version is accepted; not startable until then.
    waiting_for_translation_review: bool = False
    # Closed on a version the text moved on from: the lead decides, no review
    # opens it.
    waiting_for_lead: bool = False
    # An open annotation task whose text's translation is finished for
    # annotation (``text_targets.finished_translation_documents``): the task
    # is on an accepted target version, every parallel translation of the text
    # is accepted and no translation review of the text is open. False for
    # other tasks and for source texts.
    translation_finished: bool = False
    # A task of the user's practice project (issue 266): listed apart.
    practice: bool | None = None


def _assignments() -> Select[tuple[object, ...]]:
    return (
        select(
            AssignmentRow.id,
            ProjectRow.project_key,
            AssignmentRow.document_id,
            AssignmentRow.user_id,
            UserRow.username,
            UserRow.pseudonym,
            AssignmentRow.task,
            AssignmentRow.status,
            AssignmentRow.created_at,
            AssignmentRow.updated_at,
            AssignmentRow.revoked_at,
            AssignmentRow.last_submission_id,
            AssignmentRow.active_round_id,
            AssignmentRow.workflow_revision,
            *pause_columns(),
            AssignmentRow.lead_correction,
            AssignmentRow.annotation_mode,
            DocumentRow.external_id,
        )
        .join(ProjectRow, ProjectRow.id == AssignmentRow.project_id)
        .join(UserRow, UserRow.id == AssignmentRow.user_id)
        .join(
            DocumentRow,
            (DocumentRow.project_id == AssignmentRow.project_id)
            & (DocumentRow.document_id == AssignmentRow.document_id),
        )
    )


_STATUS_RANK = {"reopened": 0, "in_progress": 1, "open": 2, "submitted": 3}


def _in_task_order(
    conn: Connection, user_id: int, rows: List[RowMapping]
) -> List[RowMapping]:
    """A person's tasks in the order of My tasks (issue 488).

    By status, then in the order of assignment (assignment id), with two
    refinements:

    - A task a lead moved to a new text version ("Handle text change") stands
      at the place of the task it continues. The move revokes the old
      assignment and creates the new one in the same transaction, so the new
      one's ``created_at`` is the resolution's ``decided_at``. A task moved
      twice keeps the place of the first one.
    - Texts a lead moved to the front of the queue (issue 339) after their
      task was assigned come first within their status, the latest move
      first, each move in the order of assignment.
    """
    from ontotator.storage.overview_tables import TextChangeResolutionRow

    Key = tuple[str, str, datetime]
    earlier: dict[Key, tuple[int, Key]] = {
        (row.project_key, row.to_document_id, row.decided_at): (
            row.id,
            (row.project_key, row.document_id, row.created_at),
        )
        for row in conn.execute(
            select(
                ProjectRow.project_key,
                TextChangeResolutionRow.to_document_id,
                TextChangeResolutionRow.decided_at,
                AssignmentRow.id,
                AssignmentRow.document_id,
                AssignmentRow.created_at,
            )
            .join(
                AssignmentRow,
                AssignmentRow.id == TextChangeResolutionRow.assignment_id,
            )
            .join(ProjectRow, ProjectRow.id == AssignmentRow.project_id)
            .where(
                TextChangeResolutionRow.resolution == "moved",
                AssignmentRow.user_id == user_id,
            )
        )
    }
    first: dict[int, int] = {}
    for row in rows:
        root = row["assignment_id"]
        key = (row["project_key"], row["document_id"], row["assigned_at"])
        # Ids only fall along the chain, so it ends.
        while row["task"] == "annotate" and key in earlier and earlier[key][0] < root:
            root, key = earlier[key]
        first[row["assignment_id"]] = root
    # Per text, the audit ids of the moves to the front, newest first.
    moves: dict[tuple[str, str, str], List[int]] = {}
    for event in conn.execute(
        select(ProjectRow.project_key, AuditEventRow.id, AuditEventRow.details)
        .join(ProjectRow, ProjectRow.id == AuditEventRow.project_id)
        .where(
            ProjectRow.project_key.in_({row["project_key"] for row in rows}),
            AuditEventRow.action == "project.queue_order",
        )
        .order_by(AuditEventRow.id.desc())
    ):
        for text in event.details.get("moved_to_front") or []:
            moves.setdefault(
                (event.project_key, text["case_id"], text["language"]), []
            ).append(event.id)
    front: dict[int, int] = {}
    if moves:
        # A move counts for tasks assigned before it: audit ids give the order.
        assigned: dict[str, int] = dict(
            conn.execute(
                select(AuditEventRow.target_id, func.min(AuditEventRow.id))
                .where(
                    AuditEventRow.project_id.in_(
                        select(ProjectRow.id).where(
                            ProjectRow.project_key.in_(
                                {project for project, _, _ in moves}
                            )
                        )
                    ),
                    AuditEventRow.target_type == "assignment",
                    AuditEventRow.target_id.in_(
                        [str(root) for root in set(first.values())]
                    ),
                    AuditEventRow.action == "assignment.create",
                )
                .group_by(AuditEventRow.target_id)
            )
            .tuples()
            .all()
        )
        for row in rows:
            created = assigned.get(str(first[row["assignment_id"]]))
            latest = moves.get((row["project_key"], row["case_id"], row["language"]))
            if created is not None and latest and latest[0] > created:
                front[row["assignment_id"]] = latest[0]
    if not front and all(
        first[row["assignment_id"]] == row["assignment_id"] for row in rows
    ):
        return rows

    def place(row: RowMapping) -> tuple[int, int, int, int, int]:
        assignment_id = row["assignment_id"]
        moved = front.get(assignment_id)
        return (
            _STATUS_RANK[row["status"]],
            moved is None,
            -(moved or 0),
            first[assignment_id],
            assignment_id,
        )

    return sorted(rows, key=place)


def _paused(row: RowMapping) -> dict[str, Any]:
    """A row read with ``pause_columns`` as the fields of ``Assignment`` and
    ``TaskSummary``."""
    values = dict(row)
    values["pause_causes"] = tuple(pause_causes(values))
    del values["report_held"], values["lead_paused"]
    return values


def _first_assigned(conn: Connection, rows: list[RowMapping]) -> dict[int, datetime]:
    """Assignment id -> when the person was given the work, for each task a
    typo fix made for a moved annotation (issue 543)."""
    from ontotator.application.typo_fix_carry import typo_fix_moves

    keys = {
        r["project_key"]
        for r in rows
        if r["task"] == "annotate" and r["status"] == "submitted"
    }
    if not keys:
        return {}
    found: dict[int, datetime] = {}
    for pid in conn.execute(
        select(ProjectRow.id).where(ProjectRow.project_key.in_(keys))
    ).scalars():
        for move in typo_fix_moves(conn, int(pid)).values():
            if move.first_assigned_at is not None:
                found[move.assignment_id] = move.first_assigned_at
    return found


def _last_saves(
    conn: Connection, user_id: int, assignment_ids: List[int]
) -> dict[int, datetime]:
    """When the person last saved the draft of each of their tasks: the
    annotation or consolidation draft, or the translation review draft. A
    draft that was only created (revision 0) is not a save."""
    from ontotator.storage.tables import DraftRow

    if not assignment_ids:
        return {}
    result: dict[int, datetime] = {}
    modes = case(
        {mode: task for mode, task in TASK_FOR_MODE.items()}, value=DraftRow.mode
    )
    for assignment_id, at in conn.execute(
        select(AssignmentRow.id, func.max(DraftRow.updated_at))
        .join(UserRow, UserRow.id == AssignmentRow.user_id)
        .join(
            DraftRow,
            and_(
                DraftRow.project_id == AssignmentRow.project_id,
                DraftRow.document_id == AssignmentRow.document_id,
                DraftRow.annotator_id == UserRow.pseudonym,
                modes == AssignmentRow.task,
                DraftRow.revision > 0,
            ),
        )
        .where(AssignmentRow.id.in_(assignment_ids), AssignmentRow.user_id == user_id)
        .group_by(AssignmentRow.id)
    ).tuples():
        result[assignment_id] = at
    for assignment_id, at in conn.execute(
        select(
            TranslationReviewDraftRow.assignment_id,
            TranslationReviewDraftRow.updated_at,
        ).where(
            TranslationReviewDraftRow.assignment_id.in_(assignment_ids),
            TranslationReviewDraftRow.revision > 0,
        )
    ).tuples():
        result[assignment_id] = at
    return result


def _assignment(row: RowMapping) -> Assignment:
    return Assignment(**_paused(row))


ReviewReason = Literal["source_changed"]


def held_annotations(
    conn: Connection, project_id: int, document_ids: Iterable[str]
) -> Counter[str]:
    """Annotate assignments that fill a version's "annotations per text" slots:
    not revoked, or revoked with submitted work that still counts (that
    submission is an annotation of the version). A submission an annotation
    mode change discarded frees its slot, as ``annotation_modes._work`` reads
    it; a restore takes the slot back. The one count for ``_assign_locked``
    and the batch planner."""
    wanted = list(document_ids)
    if not wanted:
        return Counter()
    return Counter(
        dict(
            conn.execute(
                select(AssignmentRow.document_id, func.count())
                .where(
                    AssignmentRow.project_id == project_id,
                    AssignmentRow.document_id.in_(wanted),
                    AssignmentRow.task == "annotate",
                    AssignmentRow.revoked_at.is_(None)
                    | and_(
                        AssignmentRow.last_submission_id.is_not(None),
                        live_submission_ref(
                            AssignmentRow.project_id, AssignmentRow.last_submission_id
                        ),
                    ),
                )
                .group_by(AssignmentRow.document_id)
            )
            .tuples()
            .all()
        )
    )


def _annotation_mode(
    conn: Connection, project_id: int, document_id: str
) -> AnnotationMode:
    """The mode a new annotate assignment on ``document_id`` gets (plan P3)."""
    from ontotator.application.annotation_modes import load_text_mode
    from ontotator.storage.proposal_queries import (
        has_review_items,
        newest_proposal_refs,
    )

    mode = load_text_mode(conn, project_id, document_id)
    if (
        mode.locked
        and mode.mode == "proposals"
        and not newest_proposal_refs(conn, project_id, document_id)
        and not has_review_items(conn, project_id, document_id)
    ):
        # Plan review R10: a new version of a text annotated from proposals
        # needs its own proposals; it never switches to scratch. Proposals
        # that wait for a check there count (#650).
        raise DomainError("NO_PROPOSALS_ON_VERSION", {"document_id": document_id})
    return mode.mode


def source_obligation_documents(
    conn: Connection,
    project_id: int,
    project_key: str,
    variants: Mapping[str, Any] | None = None,
) -> frozenset[str]:
    """Versions with an unresolved ``SOURCE_UPDATE_UNREVIEWED`` obligation."""
    from ontotator.domain.work_rounds import derive_source_obligations
    from ontotator.storage.workflow_tables import ReviewObligationResolutionRow

    if variants is None:
        variants = load_variants(conn, project_id)
    resolved = set(
        conn.execute(
            select(ReviewObligationResolutionRow.cause_id).where(
                ReviewObligationResolutionRow.project_id == project_id
            )
        ).scalars()
    )
    return frozenset(
        cause.document_id
        for cause in derive_source_obligations(project_key, variants.values(), resolved)
    )


def never_opened_tasks(project_id: int, document_id: str) -> tuple[Any, ...]:
    """The live annotation tasks on a version that nobody ever opened: no
    round and nothing submitted, paused or not, from proposals or not."""
    return (
        AssignmentRow.project_id == project_id,
        AssignmentRow.document_id == document_id,
        AssignmentRow.task == "annotate",
        AssignmentRow.revoked_at.is_(None),
        AssignmentRow.status == "open",
        AssignmentRow.active_round_id.is_(None),
    )


def unopened_tasks(project_id: int, document_id: str) -> tuple[Any, ...]:
    """The annotation tasks on a version that ``move_waiting_tasks`` moves:
    nobody ever opened them, they are not paused and not from proposals."""
    return (
        *never_opened_tasks(project_id, document_id),
        AssignmentRow.held.is_(False),
        AssignmentRow.annotation_mode != "proposals",
    )


def unopened_proposal_tasks(project_id: int, document_id: str) -> tuple[Any, ...]:
    """The tasks from proposals on a version that nobody opened and that are
    not paused: after an editorial correction they follow the new version
    once its proposals are there and none of them needs a check (issue 509,
    ``move_unopened_proposal_tasks``)."""
    return (
        *never_opened_tasks(project_id, document_id),
        AssignmentRow.held.is_(False),
        AssignmentRow.annotation_mode == "proposals",
    )


def _move_tasks(
    conn: Connection,
    actor: Actor,
    project_id: int,
    tasks: tuple[Any, ...],
    from_document_id: str,
    to_document_id: str,
    now: datetime,
) -> list[int]:
    """Move the assignments ``tasks`` selects to ``to_document_id``; they keep
    their ids. Audited per assignment."""
    moved = conn.execute(
        update(AssignmentRow)
        .where(*tasks)
        .values(
            document_id=to_document_id,
            workflow_revision=AssignmentRow.workflow_revision + 1,
            updated_at=now,
        )
        .returning(AssignmentRow.id)
    ).scalars()
    ids = list(moved.all())
    for assignment_id in ids:
        record_audit(
            conn,
            actor,
            "assignment.follow_correction",
            target_type="assignment",
            target_id=assignment_id,
            project_id=project_id,
            details={"from_document_id": from_document_id, "to": to_document_id},
            at=now,
        )
    return ids


def move_waiting_tasks(
    conn: Connection,
    actor: Actor,
    project_id: int,
    from_document_id: str,
    to_document_id: str,
    now: datetime,
    *,
    waiting_only: bool = True,
) -> None:
    """Waiting tasks follow a correction of their version, so that they open
    on the accepted text without a lead step (issue 213).

    With ``waiting_only=False`` (an editorial correction, issue 453) every
    task nobody opened follows, also on an accepted version: the new version
    has the status of the one it corrects, so nothing waits for a review.

    Only tasks nobody ever opened: no draft or round exists to carry, so the
    assignment itself moves and keeps its id. Started work, paused tasks and
    tasks from proposals (a new version needs its own proposals, plan review
    R10) stay with the lead's "Handle text change". After an editorial
    correction, unopened tasks from proposals follow later, once the
    re-anchoring job has carried every proposal (issue 509,
    ``move_unopened_proposal_tasks``). The caller holds the project lock and
    has written the status of ``from_document_id``.
    """
    if waiting_only:
        rule_on = conn.execute(
            select(ProjectRow.annotate_accepted_translations_only).where(
                ProjectRow.id == project_id
            )
        ).scalar_one()
        variants = load_variants(conn, project_id, from_document_id)
        if not rule_on or not annotation_waits(
            variants[from_document_id], variants.get
        ):
            return
    _move_tasks(
        conn,
        actor,
        project_id,
        unopened_tasks(project_id, from_document_id),
        from_document_id,
        to_document_id,
        now,
    )


def move_unopened_proposal_tasks(
    conn: Connection,
    actor: Actor,
    project_id: int,
    from_document_id: str,
    to_document_id: str,
    now: datetime,
) -> list[int]:
    """Issue 509: after an editorial correction, the tasks from proposals
    nobody opened follow the new version. The re-anchoring job calls this
    once it has stored the new version's proposals and none of them needed
    a check; a task opened or paused in the meantime stays. The caller holds
    the project lock."""
    return _move_tasks(
        conn,
        actor,
        project_id,
        unopened_proposal_tasks(project_id, from_document_id),
        from_document_id,
        to_document_id,
        now,
    )


def enable_source_change_review(
    conn: Connection,
    actor: Actor,
    project_id: int,
    project_key: str,
    document_id: str,
    *,
    variants: Mapping[str, Any] | None = None,
    obligated: frozenset[str] | None = None,
) -> bool:
    """VD14: a translation review of a version whose source text changed.

    Allowed only while the version has an unresolved
    ``SOURCE_UPDATE_UNREVIEWED`` obligation (only the newest translation
    version has one); then the review may bypass
    ``translation_already_accepted`` (returns True) and Review is turned on
    for the row (D26 pattern: audited, no confirmation). The caller holds the
    project lock.

    The row must be in the plan (Review or Annotate on), the precondition
    the batch applies too (``assignments.batch``): a review of a row the lead
    took out of the plan does not turn Review back on.

    A batch passes its ``variants`` and ``obligated``
    (``source_obligation_documents``) once for all targets: assigning a review
    neither changes the variants nor resolves an obligation.

    Raises:
        DomainError: ``SOURCE_REVIEW_NOT_NEEDED`` without such an obligation
            or for a row not in the plan (``{"reason": "not_in_plan"}``).
    """
    from ontotator.application.work_plans import turn_review_on
    from ontotator.domain.work_plans import OFF, RowKey
    from ontotator.storage import work_plan_store

    if variants is None:
        variants = load_variants(conn, project_id)
    variant = variants.get(document_id)
    if variant is None:
        raise DomainError("DOCUMENT_NOT_FOUND")
    if obligated is None:
        obligated = source_obligation_documents(conn, project_id, project_key, variants)
    if document_id not in obligated:
        raise DomainError("SOURCE_REVIEW_NOT_NEEDED")
    row = RowKey(variant.case_id, variant.language)
    flags = work_plan_store.effective_plan(conn, project_id, [row.case_id]).get(
        row, OFF
    )
    if not (flags.review or flags.annotate):
        raise DomainError("SOURCE_REVIEW_NOT_NEEDED", {"reason": "not_in_plan"})
    turn_review_on(conn, actor, project_id, row)
    return True


class AssignmentService:
    def __init__(
        self, db: Database, *, now: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self.db = db
        self._now = now

    @staticmethod
    def _target(conn: Connection, username: str) -> int:
        name = normalize_username(username)
        user_id = conn.execute(
            select(UserRow.id).where(UserRow.username == name)
        ).scalar_one_or_none()
        if user_id is None:
            raise DomainError("USER_NOT_FOUND", f"There is no user '{name}'.")
        return user_id

    @staticmethod
    def _prepare(
        conn: Connection,
        actor: Actor,
        key: str,
        target: int | None = None,
        *,
        exclusive_members: bool = False,
    ) -> RowMapping:
        """``exclusive_members``: a membership write follows (self-grant)."""
        members_lock = (
            func.pg_advisory_xact_lock
            if exclusive_members
            else func.pg_advisory_xact_lock_shared
        )
        conn.execute(select(members_lock(_lock_id("members", key))))
        conn.execute(select(func.pg_advisory_xact_lock(_lock_id("project", key))))
        project = (
            conn.execute(select(ProjectRow).where(ProjectRow.project_key == key))
            .mappings()
            .one_or_none()
        )
        if project is None:
            raise DomainError("PROJECT_NOT_FOUND", f"There is no project '{key}'.")
        require_project_management(
            conn,
            actor,
            key,
            project["id"],
            Action.MANAGE_ASSIGNMENTS,
            target_user_id=target,
        )
        # Process actors bypass actor policy, but their assignee must still be
        # protected against account deactivation/profile language changes.
        if actor.user_id is None and target is not None:
            conn.execute(
                select(UserRow.id)
                .where(UserRow.id == target)
                .with_for_update(key_share=True)
            ).one()
        return project

    @staticmethod
    def _locate(conn: Connection, assignment_id: int) -> str:
        key = conn.execute(
            select(ProjectRow.project_key)
            .join(AssignmentRow, AssignmentRow.project_id == ProjectRow.id)
            .where(AssignmentRow.id == assignment_id)
        ).scalar_one_or_none()
        # A project token sees no task of another project (issue 351).
        if key is None or hidden_from_token(key):
            raise DomainError("ASSIGNMENT_NOT_FOUND")
        return key

    @staticmethod
    def _locked(conn: Connection, assignment_id: int) -> RowMapping:
        row = (
            conn.execute(
                select(AssignmentRow)
                .where(AssignmentRow.id == assignment_id)
                .with_for_update(key_share=True)
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise DomainError("ASSIGNMENT_NOT_FOUND")
        if row["revoked_at"] is not None:
            raise DomainError("ASSIGNMENT_REVOKED")
        return row

    @staticmethod
    def readable(conn: Connection, assignment_id: int, access: Access) -> Assignment:
        """The assignment, for its qualifying owner or a project's manager.

        Unknown and foreign ids raise the same ASSIGNMENT_NOT_FOUND.
        """
        from ontotator.authz.visibility import qualifying_assignment

        row = (
            conn.execute(_assignments().where(AssignmentRow.id == assignment_id))
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise DomainError("ASSIGNMENT_NOT_FOUND")
        assignment = _assignment(row)
        # A project token sees no task of another project (issue 351).
        if hidden_from_token(assignment.project_key):
            raise DomainError("ASSIGNMENT_NOT_FOUND")
        if not can(access, Action.MANAGE_ASSIGNMENTS, assignment.project_key) and (
            conn.execute(
                select(AssignmentRow.id).where(
                    AssignmentRow.id == assignment_id,
                    qualifying_assignment(access.user_id),
                )
            ).first()
            is None
        ):
            raise DomainError("ASSIGNMENT_NOT_FOUND")
        return assignment

    @staticmethod
    def _get(conn: Connection, assignment_id: int) -> Assignment:
        return _assignment(
            conn.execute(_assignments().where(AssignmentRow.id == assignment_id))
            .mappings()
            .one()
        )

    @staticmethod
    def active_for(
        conn: Connection, project_id: int, document_id: str, user_id: int, task: Task
    ) -> Assignment | None:
        """Find an unrevoked row; callers separately check current work authority.

        This read does not lock. A writing caller must retain the advisory lock
        graph and lock/revalidate the assignment inside its transaction.
        """
        row = (
            conn.execute(
                _assignments().where(
                    AssignmentRow.project_id == project_id,
                    AssignmentRow.document_id == document_id,
                    AssignmentRow.user_id == user_id,
                    AssignmentRow.task == task,
                    AssignmentRow.revoked_at.is_(None),
                )
            )
            .mappings()
            .one_or_none()
        )
        return None if row is None else _assignment(row)

    @staticmethod
    def _require_target(
        conn: Connection,
        project: RowMapping,
        target: int,
        task: Task,
    ) -> None:
        if task not in TASK_ROLES:
            raise DomainError("TASK_INVALID")
        user = (
            conn.execute(select(UserRow).where(UserRow.id == target)).mappings().one()
        )
        if not user["active"]:
            raise DomainError("ASSIGNEE_INACTIVE")
        roles = frozenset(
            cast(Role, role)
            for role in conn.execute(
                select(ProjectMembershipRow.role).where(
                    ProjectMembershipRow.project_id == project["id"],
                    ProjectMembershipRow.user_id == target,
                )
            ).scalars()
        )
        if not roles:
            raise DomainError("NOT_A_MEMBER")
        access = Access(
            target,
            user["pseudonym"],
            user["is_system_admin"],
            {project["project_key"]: roles},
        )
        if not may_take(access, project["project_key"], task):
            raise DomainError("ASSIGNEE_ROLE_MISSING")

    @staticmethod
    def check_assignable(
        conn: Connection,
        project: RowMapping,
        document_id: str,
        target: int,
        task: Task,
        confirm_language: bool,
        *,
        excluding: int | None = None,
        variants: Mapping[str, VariantInfo] | None = None,
        allow_accepted_translation_review: bool = False,
        check_plan: bool = True,
        confirm_unreviewed_translation: bool = False,
    ) -> tuple[str, list[str], bool, list[str], bool]:
        """``check_plan=False`` only for work that already exists (reassign).

        The last element: annotate work on a translation whose review is not
        accepted while the rule is off, acknowledged by the caller (spec
        2026-10-25 §2); ``_create`` audits it."""
        AssignmentService._require_target(conn, project, target, task)
        if variants is None:
            variants = load_variants(conn, project["id"], document_id)
        variant = variants.get(document_id)
        if variant is None:
            raise DomainError("DOCUMENT_NOT_FOUND")
        statuses = None
        review_open = False
        if (
            task == "annotate"
            and translation_context(variant, variants.get) is not None
        ):
            from ontotator.application.text_targets import (
                TextRow,
                text_translation_statuses,
            )

            statuses = text_translation_statuses(
                conn, project["id"], TextRow(variant.case_id, variant.language)
            )
            # A reassignment hands on a task that exists: it may wait on,
            # whatever happened to the review meanwhile.
            review_open = excluding is not None or review_covers(
                variant,
                variants.get,
                open_review_documents(conn, project["id"], variant.case_id),
            )
        required = check_variant_assignable(
            project,
            variant,
            task,
            variants.get,
            allow_accepted_translation_review=allow_accepted_translation_review,
            row_statuses=statuses,
            review_open=review_open,
        )
        if check_plan:
            check_work_plan(conn, project["id"], variant, task)
        language = variant.language
        languages = list(
            conn.execute(
                select(UserLanguageRow.language)
                .where(UserLanguageRow.user_id == target)
                .order_by(UserLanguageRow.language)
            ).scalars()
        )
        mismatch = not reads_all(languages, required)
        if mismatch and not confirm_language:
            raise DomainError(
                "LANGUAGE_CONFIRMATION_REQUIRED",
                {
                    "document_language": language,
                    "user_languages": languages,
                    "required_languages": sorted(required),
                },
            )
        # After the language check: a caller can meet both confirmations.
        unreviewed = (
            statuses is not None
            and not project["annotate_accepted_translations_only"]
            and not translations_accepted(
                False, (variant.translation_status, *statuses)
            )
        )
        if unreviewed and not confirm_unreviewed_translation:
            raise DomainError(
                "TRANSLATION_NOT_REVIEWED", {"document_ids": [document_id]}
            )
        if project["adjudicator_not_annotator"] and conflicting_tasks(task):
            conflict = select(AssignmentRow.id).where(
                AssignmentRow.project_id == project["id"],
                AssignmentRow.document_id == document_id,
                AssignmentRow.user_id == target,
                AssignmentRow.task.in_(conflicting_tasks(task)),
                AssignmentRow.revoked_at.is_(None),
            )
            if excluding is not None:
                conflict = conflict.where(AssignmentRow.id != excluding)
            if conn.execute(conflict.limit(1)).first() is not None:
                raise DomainError("ADJUDICATOR_IS_ANNOTATOR")
        return language, languages, mismatch, sorted(required), unreviewed

    def _create(
        self,
        conn: Connection,
        actor: Actor,
        project: RowMapping,
        document_id: str,
        target: int,
        task: Task,
        eligibility: tuple[str, list[str], bool, list[str], bool],
        now: datetime,
        *,
        lead_correction: bool = False,
        annotation_mode: AnnotationMode | None = None,
    ) -> Assignment:
        if task == "annotate" and annotation_mode is None:
            annotation_mode = _annotation_mode(conn, project["id"], document_id)
        assignment_id = conn.execute(
            insert(AssignmentRow)
            .values(
                project_id=project["id"],
                document_id=document_id,
                user_id=target,
                task=task,
                status="open",
                created_by=actor.user_id,
                created_at=now,
                updated_at=now,
                lead_correction=lead_correction,
                annotation_mode=annotation_mode if task == "annotate" else None,
            )
            .returning(AssignmentRow.id)
        ).scalar_one()
        language, languages, mismatch, required, unreviewed = eligibility
        if unreviewed:
            record_audit(
                conn,
                actor,
                "assignment.unreviewed_translation",
                target_type="assignment",
                target_id=assignment_id,
                project_id=project["id"],
                details={"document_id": document_id},
                at=now,
            )
        if mismatch:
            record_audit(
                conn,
                actor,
                "assignment.language_override",
                target_type="assignment",
                target_id=assignment_id,
                project_id=project["id"],
                details={
                    "document_language": language,
                    "user_languages": languages,
                    "required_languages": required,
                },
                at=now,
            )
        record_audit(
            conn,
            actor,
            "assignment.create",
            target_type="assignment",
            target_id=assignment_id,
            project_id=project["id"],
            details={"document_id": document_id, "user_id": target, "task": task},
            at=now,
        )
        # Issue 557: the bell of the person who got the task.
        from ontotator.application.notifications import notify

        notify(
            conn,
            target,
            project["id"],
            "task_assigned",
            actor_id=actor.user_id,
            assignment_id=assignment_id,
            at=now,
        )
        return self._get(conn, assignment_id)

    def assign(
        self,
        actor: Actor,
        key: str,
        document_id: str,
        username: str,
        task: Task,
        *,
        confirm_language: bool = False,
        confirm_unreviewed_translation: bool = False,
        review_accepted_translation: bool = False,
        review_reason: ReviewReason | None = None,
    ) -> Assignment:
        """``review_accepted_translation`` (D25): a new translation review of a
        newest version with a lead or override acceptance; turns Review on for
        its row in the same transaction. ``review_reason="source_changed"``
        (VD14): a review of a translation whose source text changed, see
        ``enable_source_change_review``. Task ``review`` is created only by
        a consolidation start (D1)."""
        if task == "review":
            raise DomainError("TASK_NOT_ASSIGNABLE", {"task": "review"})
        with self.db.transaction() as conn:
            target = self._target(conn, username)
            # "Annotate from proposals myself" (plan P3): the acting lead.
            myself = task == "annotate" and target == actor.user_id
            project = self._prepare(conn, actor, key, target, exclusive_members=myself)
            if myself:
                grant_lead_self_role(
                    conn,
                    actor,
                    project["id"],
                    key,
                    target,
                    normalize_username(username),
                    "annotator",
                    self._now(),
                )
                # The lead's own work (_create audits it); a system admin
                # who is not lead confirms the language like anybody else.
                confirm_language = confirm_language or (
                    conn.execute(
                        select(ProjectMembershipRow.role).where(
                            ProjectMembershipRow.project_id == project["id"],
                            ProjectMembershipRow.user_id == target,
                            ProjectMembershipRow.role == "lead",
                        )
                    ).first()
                    is not None
                )
            allow = False
            if review_reason == "source_changed":
                # The API refuses another task at request validation.
                if task != "translation_review":
                    raise DomainError("SOURCE_REVIEW_NOT_NEEDED")
                allow = enable_source_change_review(
                    conn, actor, project["id"], key, document_id
                )
            elif review_accepted_translation and task == "translation_review":
                from ontotator.application.work_plans import (
                    enable_review_for_accepted,
                )

                allow = enable_review_for_accepted(
                    conn, actor, project["id"], document_id
                )
            return self._assign_locked(
                conn,
                actor,
                project,
                document_id,
                target,
                task,
                confirm_language,
                allow_accepted_translation_review=allow,
                # Unlike the language, the lead's own work is not confirmed
                # implicitly (plan D5).
                confirm_unreviewed_translation=confirm_unreviewed_translation,
            )

    @staticmethod
    def _require_no_open_lead_correction(
        conn: Connection, project_id: int, document_id: str
    ) -> None:
        """An open lead correction is the version's one review (FD3)."""
        if (
            conn.execute(
                select(AssignmentRow.id)
                .where(
                    AssignmentRow.project_id == project_id,
                    AssignmentRow.document_id == document_id,
                    AssignmentRow.task == "translation_review",
                    AssignmentRow.lead_correction.is_(True),
                    AssignmentRow.status != "submitted",
                    AssignmentRow.revoked_at.is_(None),
                )
                .limit(1)
            ).first()
            is not None
        ):
            raise DomainError("ASSIGNMENT_EXISTS", {"reason": "lead_correction_open"})

    @staticmethod
    def _require_no_typo_fix(
        conn: Connection, project_id: int, document_id: str
    ) -> None:
        """A version a lead fixed typos in takes no further review: the fix
        is the text to review (``VARIANT_REVIEW_STALE`` names it). A review
        of the old text would never reach the fix."""
        fix = conn.execute(
            select(DocumentRow.document_id, DocumentRow.version)
            .join(
                EditorialCorrectionRow,
                (EditorialCorrectionRow.project_id == DocumentRow.project_id)
                & (EditorialCorrectionRow.document_id == DocumentRow.document_id),
            )
            .where(
                EditorialCorrectionRow.project_id == project_id,
                EditorialCorrectionRow.previous_document_id == document_id,
            )
            .limit(1)
        ).first()
        if fix is not None:
            raise DomainError(
                "VARIANT_REVIEW_STALE",
                {
                    "reason": "typos_fixed",
                    "document_id": fix.document_id,
                    "version": fix.version,
                },
            )

    @staticmethod
    def _require_annotation_slot(
        conn: Connection, project: RowMapping, document_id: str
    ) -> None:
        """A new annotate assignment needs a free "annotations per text" slot."""
        # Per version on purpose (plan review R25); the text's own limit
        # when it has one (issue 422).
        limit = effective_per_text(
            conn, project["id"], document_id, int(project["annotations_per_text"])
        )
        held = held_annotations(conn, project["id"], [document_id])[document_id]
        if held >= limit:
            raise DomainError(
                "ANNOTATIONS_PER_TEXT_REACHED", {"limit": limit, "assigned": held}
            )

    def _assign_locked(
        self,
        conn: Connection,
        actor: Actor,
        project: RowMapping,
        document_id: str,
        target: int,
        task: Task,
        confirm_language: bool,
        *,
        variants: Mapping[str, VariantInfo] | None = None,
        allow_accepted_translation_review: bool = False,
        confirm_unreviewed_translation: bool = False,
    ) -> Assignment:
        """Assign on caller's connection under preheld authority/target locks.

        Bulk callers acquire the complete sorted target union before this seam.
        No joined Database scope: a caller can isolate routine row refusals with
        conn.begin_nested without poisoning its outer transaction. An optional
        lookup must be server-owned, freshly revalidated under project EX; only
        metadata is reused, never current target authority/languages/conflicts.
        """
        if task not in ADMINISTRATION_TASKS:
            raise DomainError("TASK_INVALID")
        existing = self.active_for(conn, project["id"], document_id, target, task)
        if existing is not None and existing.lead_correction:
            # The target's own lead correction (FD1) is not this ordinary task.
            raise DomainError("ASSIGNMENT_EXISTS")
        if (
            existing is not None
            and task == "translation_review"
            and existing.status == "submitted"
        ):
            # Issue 340: never hand back submitted work as if it were a new
            # review; the lead reopens it (``reopen``) instead.
            raise DomainError(
                "ASSIGNMENT_ALREADY_SUBMITTED",
                {"assignment_id": existing.id, "hint": "reopen"},
            )
        if existing is not None:
            self._require_target(conn, project, target, task)
            return existing
        if task == "translation_review":
            self._require_no_open_lead_correction(conn, project["id"], document_id)
            self._require_no_typo_fix(conn, project["id"], document_id)
        if task == "annotate":
            self._require_annotation_slot(conn, project, document_id)
        eligibility = self.check_assignable(
            conn,
            project,
            document_id,
            target,
            task,
            confirm_language,
            variants=variants,
            allow_accepted_translation_review=allow_accepted_translation_review,
            confirm_unreviewed_translation=confirm_unreviewed_translation,
        )
        return self._create(
            conn, actor, project, document_id, target, task, eligibility, self._now()
        )

    def reassign(
        self,
        actor: Actor,
        assignment_id: int,
        username: str,
        *,
        confirm_started: bool = False,
        confirm_language: bool = False,
        confirm_unreviewed_translation: bool = False,
    ) -> Assignment:
        with self.db.transaction() as conn:
            key = self._locate(conn, assignment_id)
            target = self._target(conn, username)
            project = self._prepare(conn, actor, key, target)
            old = self._locked(conn, assignment_id)
            if old["status"] != "open" and not confirm_started:
                raise DomainError("REASSIGN_CONFIRMATION_REQUIRED")
            task = cast(Task, old["task"])
            if task not in ADMINISTRATION_TASKS:
                raise DomainError("TASK_INVALID")
            if task == "review":
                # D1: a consolidation task opens only through its round.
                raise DomainError("TASK_NOT_ASSIGNABLE", {"task": "review"})
            existing = self.active_for(
                conn, project["id"], old["document_id"], target, task
            )
            if existing is not None and existing.id != assignment_id:
                raise DomainError("ASSIGNMENT_EXISTS")
            if old["lead_correction"] and target == old["user_id"]:
                # FD9: a lead correction stays the lead's own; handing it to
                # someone else makes it an ordinary review.
                raise DomainError("ASSIGNMENT_EXISTS")
            eligibility = self.check_assignable(
                conn,
                project,
                old["document_id"],
                target,
                task,
                confirm_language,
                excluding=assignment_id,
                check_plan=False,
                confirm_unreviewed_translation=confirm_unreviewed_translation,
            )
            if task == "annotate" and old["last_submission_id"] is not None:
                # Revoked submitted work keeps its slot; an unsubmitted one frees it.
                self._require_annotation_slot(conn, project, old["document_id"])
            now = self._now()
            revoke_assignments(
                conn, actor, project["id"], [dict(old)], now, reason="reassign"
            )
            new = self._create(
                conn,
                actor,
                project,
                old["document_id"],
                target,
                task,
                eligibility,
                now,
                annotation_mode=old["annotation_mode"],
            )
            record_audit(
                conn,
                actor,
                "assignment.reassign",
                target_type="assignment",
                target_id=assignment_id,
                project_id=project["id"],
                details={
                    "from": old["user_id"],
                    "to": target,
                    "replacement_assignment_id": new.id,
                },
                at=now,
            )
            return new

    def reopen(
        self, actor: Actor, assignment_id: int, reason: str | None = None
    ) -> Assignment:
        with self.db.transaction() as conn:
            key = self._locate(conn, assignment_id)
            target = conn.execute(
                select(AssignmentRow.user_id).where(AssignmentRow.id == assignment_id)
            ).scalar_one()
            project = self._prepare(conn, actor, key, target)
            old = self._locked(conn, assignment_id)
            refusal = self.reopen_refusal(conn, project, old)
            if refusal is not None:
                raise refusal
            self.reopen_locked(conn, actor, project, old, reason, self._now())
            return self._get(conn, assignment_id)

    @classmethod
    def reopen_refusal(
        cls, conn: Connection, project: RowMapping, old: RowMapping
    ) -> DomainError | None:
        """Why ``old`` (locked, not revoked) cannot be reopened, else None.

        Shared with the bulk Reopen of Documents (issue 336), whose preview
        lists the refused tasks instead of failing.
        """
        if old["status"] != "submitted":
            return DomainError("ASSIGNMENT_NOT_SUBMITTED")
        # A discarded version takes no work, reopened work included.
        if (
            conn.execute(
                select(DiscardedVariantRow.document_id).where(
                    DiscardedVariantRow.project_id == project["id"],
                    DiscardedVariantRow.document_id == old["document_id"],
                )
            ).first()
            is not None
        ):
            return DomainError("NOT_IN_WORK_PLAN")
        if old["lead_correction"]:
            # A submitted correction made a newer version (FD3, FD4).
            return DomainError(
                "LEAD_CORRECTION_NOT_AVAILABLE", {"reason": "not_newest"}
            )
        try:
            cls._require_target(conn, project, old["user_id"], cast(Task, old["task"]))
            if old["task"] == "translation_review":
                cls._require_no_open_lead_correction(
                    conn, project["id"], old["document_id"]
                )
                cls._require_no_typo_fix(conn, project["id"], old["document_id"])
        except DomainError as refusal:
            return refusal
        return None

    @classmethod
    def reopen_locked(
        cls,
        conn: Connection,
        actor: Actor,
        project: RowMapping,
        old: RowMapping,
        reason: str | None,
        now: datetime,
        *,
        via: str | None = None,
    ) -> None:
        """Reopen ``old`` after ``reopen_refusal`` passed, under the project
        lock. ``via`` names a bulk action in the audit entry."""
        assignment_id = old["id"]
        conn.execute(
            update(AssignmentRow)
            .where(AssignmentRow.id == assignment_id)
            # Issue 268: not started again until the first save from here.
            .values(status="reopened", started_at=None, updated_at=now)
        )
        if old["task"] == "translation_review":
            cls._restart_review_draft(conn, project["id"], old, now)
        if old["active_round_id"] is not None:
            from ontotator.storage.workflow_tables import WorkRoundStateRow

            conn.execute(
                update(WorkRoundStateRow)
                .where(WorkRoundStateRow.round_id == old["active_round_id"])
                .values(state="editable", revision=WorkRoundStateRow.revision + 1)
            )
            conn.execute(
                update(AssignmentRow)
                .where(AssignmentRow.id == assignment_id)
                .values(workflow_revision=AssignmentRow.workflow_revision + 1)
            )
        details: dict[str, Any] = {"reason": reason}
        if via is not None:
            details["via"] = via
        record_audit(
            conn,
            actor,
            "assignment.reopen",
            target_type="assignment",
            target_id=assignment_id,
            project_id=project["id"],
            details=details,
            at=now,
        )
        from ontotator.application.notifications import notify

        notify(
            conn,
            old["user_id"],
            project["id"],
            "task_reopened",
            actor_id=actor.user_id,
            assignment_id=assignment_id,
            at=now,
        )

    @staticmethod
    def _restart_review_draft(
        conn: Connection, project_id: int, old: RowMapping, now: datetime
    ) -> None:
        """A reopened translation review starts from the version's current text.

        As ``assign_correction`` does (issue 340): the submitted decision and
        edits stay in the review record; the draft's revision moves on, so a
        save or submit from before the reopen conflicts.
        """
        text = conn.execute(
            select(DocumentRow.text).where(
                DocumentRow.project_id == project_id,
                DocumentRow.document_id == old["document_id"],
            )
        ).scalar_one()
        conn.execute(
            update(TranslationReviewDraftRow)
            .where(TranslationReviewDraftRow.assignment_id == old["id"])
            .values(
                text=text,
                form={},
                revision=TranslationReviewDraftRow.revision + 1,
                updated_at=now,
                updated_by=old["user_id"],
            )
        )

    def revoke(
        self, actor: Actor, assignment_id: int, reason: str | None = None
    ) -> Assignment:
        with self.db.transaction() as conn:
            key = self._locate(conn, assignment_id)
            project = self._prepare(conn, actor, key)
            old = self._locked(conn, assignment_id)
            revoke_assignments(
                conn, actor, project["id"], [dict(old)], self._now(), reason=reason
            )
            return self._get(conn, assignment_id)

    def remove(self, actor: Actor, assignment_id: int) -> Assignment:
        """Remove an unsubmitted annotate assignment and discard its draft
        (plan P3, review R12), so assigning the person again starts empty."""
        from ontotator.storage.repository import Repository
        from ontotator.storage.workflow_tables import WorkRoundStateRow

        with self.db.transaction() as conn:
            key = self._locate(conn, assignment_id)
            project = self._prepare(conn, actor, key)
            old = self._locked(conn, assignment_id)
            if old["task"] != "annotate":
                raise DomainError("TASK_INVALID")
            if old["status"] == "submitted" or old["last_submission_id"] is not None:
                raise DomainError("ASSIGNMENT_SUBMITTED")
            now = self._now()
            revoke_assignments(
                conn, actor, project["id"], [dict(old)], now, reason="removed"
            )
            pseudonym = conn.execute(
                select(UserRow.pseudonym).where(UserRow.id == old["user_id"])
            ).scalar_one()
            Repository._discard_drafts(
                conn,
                project["id"],
                old["document_id"],
                pseudonym,
                workspace_mode(old["task"], old["annotation_mode"]),
            )
            if old["active_round_id"] is not None:
                # As a clean restart abandons its prior round: never rebound.
                conn.execute(
                    update(WorkRoundStateRow)
                    .where(WorkRoundStateRow.round_id == old["active_round_id"])
                    .values(state="abandoned", revision=WorkRoundStateRow.revision + 1)
                )
            return self._get(conn, assignment_id)

    def list(
        self,
        key: str,
        *,
        document_ids: Iterable[str] | None = None,
        user: str | int | None = None,
        include_revoked: bool = False,
    ) -> list[Assignment]:
        with self.db.transaction() as conn:
            if (
                conn.execute(
                    select(ProjectRow.id).where(ProjectRow.project_key == key)
                ).first()
                is None
            ):
                raise DomainError("PROJECT_NOT_FOUND")
            query = _assignments().where(ProjectRow.project_key == key)
            if not include_revoked:
                query = query.where(AssignmentRow.revoked_at.is_(None))
            if document_ids is not None:
                query = query.where(AssignmentRow.document_id.in_(list(document_ids)))
            if user is not None:
                query = (
                    query.where(AssignmentRow.user_id == user)
                    if isinstance(user, int)
                    else query.where(UserRow.username == normalize_username(user))
                )
            return [
                _assignment(row)
                for row in conn.execute(query.order_by(AssignmentRow.id)).mappings()
            ]

    def my_tasks(self, user_id: int) -> List[TaskSummary]:
        from ontotator.application.problem_report_views import answered
        from ontotator.application.translation_reviews import version_failed_checks
        from ontotator.authz.visibility import qualifying_assignment
        from ontotator.domain.variants import resolve_translation_lineage
        from ontotator.storage.workflow_tables import (
            ProblemReportEventRow,
            ProblemReportRow,
            ProblemReportStateRow,
        )

        query = (
            select(
                AssignmentRow.id.label("assignment_id"),
                AssignmentRow.active_round_id,
                AssignmentRow.workflow_revision,
                *pause_columns(),
                ProjectRow.project_key,
                ProjectRow.name.label("project_name"),
                AssignmentRow.document_id,
                DocumentRow.case_id,
                DocumentRow.language,
                DocumentRow.external_id,
                DocumentRow.version,
                DocumentRow.origin,
                AssignmentRow.task,
                AssignmentRow.status,
                AssignmentRow.updated_at,
                AssignmentRow.created_at.label("assigned_at"),
                AssignmentRow.annotation_mode,
                ProjectRow.practice,
            )
            .join(ProjectRow, ProjectRow.id == AssignmentRow.project_id)
            .join(
                DocumentRow,
                (DocumentRow.project_id == AssignmentRow.project_id)
                & (DocumentRow.document_id == AssignmentRow.document_id),
            )
            .join(UserRow, UserRow.id == AssignmentRow.user_id)
            .where(qualifying_assignment(user_id))
            # Issue 488: within a status, the order of assignment (never the
            # text's upload position); refined by ``_in_task_order``. The
            # editor's "next task" follows this list (frontend ``nextOpenTask``).
            .order_by(case(_STATUS_RANK, value=AssignmentRow.status), AssignmentRow.id)
        )
        with self.db.transaction() as conn:
            rows = _in_task_order(conn, user_id, list(conn.execute(query).mappings()))
            # Issue 213: unsubmitted annotation tasks under the rule may wait.
            ruled: dict[str, int] = dict(
                conn.execute(
                    select(ProjectRow.project_key, ProjectRow.id).where(
                        ProjectRow.project_key.in_({r["project_key"] for r in rows}),
                        ProjectRow.annotate_accepted_translations_only,
                    )
                )
                .tuples()
                .all()
            )

            def may_wait(row: RowMapping) -> bool:
                return (
                    row["task"] == "annotate"
                    and row["status"] != "submitted"
                    and row["project_key"] in ruled
                )

            projects = {
                r["project_key"]
                for r in rows
                if r["task"] == "translation_review" or may_wait(r)
            }
            # One metadata query across all task projects, never one per task/doc.
            from ontotator.assignments.eligibility import VARIANT_COLUMNS

            variants: dict[str, dict[str, VariantInfo]] = {}
            for row in conn.execute(
                select(ProjectRow.project_key, *VARIANT_COLUMNS)
                .join(ProjectRow, ProjectRow.id == DocumentRow.project_id)
                .where(ProjectRow.project_key.in_(projects))
            ).mappings():
                variant = VariantInfo(
                    **{name: row[name] for name in VariantInfo.__dataclass_fields__}
                )
                variants.setdefault(row["project_key"], {})[variant.document_id] = (
                    variant
                )
            reopened = [r for r in rows if r["status"] == "reopened"]
            reopens = (
                {
                    event.target_id: event
                    for event in conn.execute(
                        select(
                            AuditEventRow.target_id,
                            AuditEventRow.at,
                            AuditEventRow.details,
                        )
                        .where(
                            AuditEventRow.project_id.in_(
                                select(ProjectRow.id).where(
                                    ProjectRow.project_key.in_(
                                        {r["project_key"] for r in reopened}
                                    )
                                )
                            ),
                            AuditEventRow.target_type == "assignment",
                            AuditEventRow.target_id.in_(
                                [str(r["assignment_id"]) for r in reopened]
                            ),
                            AuditEventRow.action == "assignment.reopen",
                        )
                        .distinct(AuditEventRow.target_id)
                        .order_by(AuditEventRow.target_id, AuditEventRow.id.desc())
                    )
                }
                if reopened
                else {}
            )
            # #146: the lead's reason of an open consolidation, shown to the
            # consolidator in My tasks.
            from ontotator.application.consolidation import consolidation_reasons

            consolidation_reason = consolidation_reasons(
                conn,
                [
                    r["active_round_id"]
                    for r in rows
                    if r["task"] == "review"
                    and r["active_round_id"]
                    and r["status"] != "submitted"
                ],
            )
            second_reviews = second_review_requests(
                conn,
                {
                    r["assignment_id"]: r["active_round_id"]
                    for r in rows
                    if r["task"] == "translation_review"
                },
            )
            additions = reason_additions(
                conn,
                {
                    r["assignment_id"]: r["active_round_id"]
                    for r in rows
                    if r["assignment_id"] in second_reviews
                },
            )
            submitted_reviews = [
                r["assignment_id"]
                for r in rows
                if r["task"] == "translation_review" and r["status"] == "submitted"
            ]
            query_answers = query_answer_times(conn, submitted_reviews)
            review_decisions = submitted_review_decisions(conn, submitted_reviews)
            reports = {
                r.report_id: r
                for r in conn.execute(
                    select(
                        ProblemReportRow.report_id,
                        ProblemReportRow.assignment_id,
                        ProblemReportRow.kind,
                        ProblemReportStateRow.reporter_seen_at,
                    )
                    .join(
                        ProblemReportStateRow,
                        ProblemReportStateRow.report_id == ProblemReportRow.report_id,
                    )
                    .where(
                        ProblemReportRow.reporter_id == user_id,
                        # Issue 553: a question is no report; issue 597: its
                        # answer is "Answer from the lead".
                        ProblemReportRow.assignment_id.in_(
                            [r["assignment_id"] for r in rows]
                        ),
                    )
                )
            }
            events: dict[str, list[Any]] = {}
            for event in conn.execute(
                select(
                    ProblemReportEventRow.report_id,
                    ProblemReportEventRow.actor_id,
                    ProblemReportEventRow.action,
                    ProblemReportEventRow.details,
                    ProblemReportEventRow.created_at,
                ).where(
                    ProblemReportEventRow.report_id.in_(list(reports)),
                    ProblemReportEventRow.actor_id != user_id,
                )
            ):
                events.setdefault(event.report_id, []).append(event)
            answered_tasks: dict[int, str] = {}
            # Issue 597: tasks with a lead's answer to the owner's question
            # that the owner has not read yet (dismissed in the task).
            answered_questions = {
                r.assignment_id
                for rid, r in reports.items()
                if r.kind == "question"
                and any(
                    e.action == "answer"
                    and (
                        r.reporter_seen_at is None or e.created_at > r.reporter_seen_at
                    )
                    for e in events.get(rid, [])
                )
            }
            # Latest answer first, so each task links its newest answered report.
            for rid, r in sorted(
                reports.items(),
                key=lambda item: (
                    max((e.created_at for e in events.get(item[0], [])), default=None)
                    or datetime.min.replace(tzinfo=UTC)
                ),
                reverse=True,
            ):
                if r.kind == "problem" and answered(
                    events.get(rid, []), user_id, r.assignment_id, r.reporter_seen_at
                ):
                    answered_tasks.setdefault(r.assignment_id, rid)
            closed: dict[str, dict[str, VariantInfo]] = {}
            for row in rows:
                if may_wait(row):
                    known = variants[row["project_key"]]
                    variant = known[row["document_id"]]
                    if annotation_waits(variant, known.get):
                        closed.setdefault(row["project_key"], {})[
                            variant.document_id
                        ] = variant
            superseded: set[tuple[str, str]] = set()
            if closed:
                from ontotator.application.text_targets import superseded_versions

                for project_key, versions in closed.items():
                    superseded |= {
                        (project_key, document_id)
                        for document_id in superseded_versions(
                            conn, ruled[project_key], versions.values()
                        )
                    }
            # Annotation tasks on a finished translation: the next task after
            # a translation review of the same text.
            annotating = [
                r
                for r in rows
                if r["task"] == "annotate" and r["status"] != "submitted"
            ]
            finished: set[tuple[str, str]] = set()
            if annotating:
                from ontotator.application.text_targets import (
                    finished_translation_documents,
                )

                project_ids: dict[str, int] = dict(
                    conn.execute(
                        select(ProjectRow.project_key, ProjectRow.id).where(
                            ProjectRow.project_key.in_(
                                {r["project_key"] for r in annotating}
                            )
                        )
                    )
                    .tuples()
                    .all()
                )
                for project_key, project_id in project_ids.items():
                    finished |= {
                        (project_key, document_id)
                        for document_id in finished_translation_documents(
                            conn,
                            project_id,
                            {
                                r["case_id"]
                                for r in annotating
                                if r["project_key"] == project_key
                            },
                        )
                    }
            saved = _last_saves(conn, user_id, [r["assignment_id"] for r in rows])
            first_assigned = _first_assigned(conn, rows)
            # Issue 688: formal editorial corrections on submitted annotation tasks.
            from ontotator.storage.plan_tables import (
                SubmissionEditorialCorrectionRow,
            )

            submitted_ids = [
                r["assignment_id"]
                for r in rows
                if r["status"] == "submitted" and r["task"] in ("annotate", "review")
            ]
            editorial_by_task: dict[int, dict[str, Any]] = {}
            chain_of: dict[int, tuple[int, str]] = {}
            if submitted_ids:
                for corr_row in conn.execute(
                    select(
                        AssignmentRow.id.label("assignment_id"),
                        AssignmentRow.project_id,
                        SubmissionEditorialCorrectionRow.submission_id,
                        SubmissionEditorialCorrectionRow.previous_submission_id,
                        SubmissionEditorialCorrectionRow.corrected_at,
                        SubmissionEditorialCorrectionRow.reason,
                        SubmissionEditorialCorrectionRow.operations,
                        UserRow.display_name,
                        UserRow.pseudonym,
                    )
                    .join(
                        SubmissionEditorialCorrectionRow,
                        (
                            SubmissionEditorialCorrectionRow.project_id
                            == AssignmentRow.project_id
                        )
                        & (
                            SubmissionEditorialCorrectionRow.submission_id
                            == AssignmentRow.last_submission_id
                        ),
                    )
                    .outerjoin(
                        UserRow,
                        UserRow.id == SubmissionEditorialCorrectionRow.corrected_by,
                    )
                    .where(AssignmentRow.id.in_(submitted_ids))
                ).mappings():
                    label = (corr_row["display_name"] or "").strip() or corr_row[
                        "pseudonym"
                    ]
                    ops = corr_row["operations"] or []
                    editorial_by_task[int(corr_row["assignment_id"])] = {
                        "editorial_corrected_at": corr_row["corrected_at"],
                        "editorial_correction_reason": corr_row["reason"],
                        "editorial_corrected_by_label": label,
                        "editorial_correction_operations_count": len(ops),
                        "editorial_correction_count": 1,
                    }
                    chain_of[int(corr_row["assignment_id"])] = (
                        corr_row["project_id"],
                        corr_row["previous_submission_id"],
                    )
                # Earlier corrections of the same submission, step by step.
                corrected_before: dict[tuple[int, str], tuple[int, str]] = {}
                frontier = set(chain_of.values())
                while frontier:
                    step = conn.execute(
                        select(
                            SubmissionEditorialCorrectionRow.project_id,
                            SubmissionEditorialCorrectionRow.submission_id,
                            SubmissionEditorialCorrectionRow.previous_submission_id,
                        ).where(
                            tuple_(
                                SubmissionEditorialCorrectionRow.project_id,
                                SubmissionEditorialCorrectionRow.submission_id,
                            ).in_(sorted(frontier))
                        )
                    ).all()
                    for project_id, sid, previous in step:
                        corrected_before[(project_id, sid)] = (project_id, previous)
                    frontier = {
                        (project_id, previous) for project_id, _sid, previous in step
                    } - set(corrected_before)
                for assignment_id, at in chain_of.items():
                    seen: set[tuple[int, str]] = set()
                    while at in corrected_before and at not in seen:
                        seen.add(at)
                        editorial_by_task[assignment_id][
                            "editorial_correction_count"
                        ] += 1
                        at = corrected_before[at]
            result = []
            for row in rows:
                source = target = None
                failed: int | None = None
                if row["task"] == "translation_review":
                    project_variants = variants[row["project_key"]]
                    reviewed = project_variants[row["document_id"]]
                    ancestor, original = resolve_translation_lineage(
                        reviewed, project_variants.get
                    )
                    source, target = original.language, row["language"]
                    try:
                        # Only of the reviewed version itself: a later version
                        # was never checked automatically.
                        failed = len(version_failed_checks(reviewed, ancestor))
                    except ValidationError:
                        # A malformed stored run must not hide every task.
                        failed = None
                waiting = may_wait(row) and row["document_id"] in closed.get(
                    row["project_key"], {}
                )
                for_lead = (row["project_key"], row["document_id"]) in superseded
                second = second_reviews.get(row["assignment_id"])
                result.append(
                    TaskSummary(
                        # "Last change" in My tasks: also the person's last
                        # save, which leaves the assignment row as it is.
                        **{
                            **_paused(row),
                            "updated_at": max(
                                row["updated_at"],
                                saved.get(row["assignment_id"], row["updated_at"]),
                            ),
                            # Issue 543: a task a typo fix made for the
                            # person's annotation keeps the day they were
                            # given the work.
                            "assigned_at": first_assigned.get(
                                row["assignment_id"], row["assigned_at"]
                            ),
                        },
                        waiting_for_translation_review=waiting and not for_lead,
                        waiting_for_lead=waiting and for_lead,
                        translation_finished=row["task"] == "annotate"
                        and row["status"] != "submitted"
                        and (row["project_key"], row["document_id"]) in finished,
                        source_language=source,
                        target_language=target,
                        failed_check_count=failed,
                        report_answered=row["assignment_id"] in answered_tasks,
                        question_answered=row["assignment_id"] in answered_questions,
                        answered_report_id=answered_tasks.get(row["assignment_id"]),
                        consolidation_reason=consolidation_reason.get(
                            row["active_round_id"] or ""
                        ),
                        **(
                            {
                                "reopened_at": reopen.at,
                                "reopen_reason": reopen.details.get("reason") or None,
                            }
                            if (reopen := reopens.get(str(row["assignment_id"])))
                            else {}
                        ),
                        second_review_at=second[0] if second else None,
                        second_review_reason=second[1] if second else None,
                        second_review_additions=additions.get(row["assignment_id"]),
                        query_answered_at=query_answers.get(row["assignment_id"]),
                        review_decision=review_decisions.get(row["assignment_id"]),
                        **editorial_by_task.get(row["assignment_id"], {}),
                    )
                )
            return result
