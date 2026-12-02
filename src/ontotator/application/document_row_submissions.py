"""Submissions view of one Documents row (case, language).

Runs its own reads on the caller's connection; the caller (``DocumentRowsService``)
has authorized the lead and holds the shared project lock.

Also the consolidation facts of the lead's row reads (acceptance fixes spec
"WP-B > After consolidation", "Flags", X4, X5): findings kept automatically
and findings flagged "guidelines unclear" of a submitted consolidation. Both
count findings, i.e. consolidation groups (``consolidation_groups``): each
member of a group carries its own decision with the group's mark.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, Text, and_, cast, func, select

from ontotator.application.document_row_reports import report_title
from ontotator.application.people import person_refs
from ontotator.domain import document_rows as rules
from ontotator.domain.errors import DomainError
from ontotator.domain.submission_labels import round_ordinals, submission_kind
from ontotator.packages.models import PackageManifest
from ontotator.storage.final_tables import FinalSelectionEventRow
from ontotator.storage.guidelines import guideline_facts
from ontotator.storage.live_submissions import live_submission
from ontotator.storage.mode_change_tables import AnnotationModeChangeRow
from ontotator.storage.tables import (
    AssignmentRow,
    AuditEventRow,
    DocumentRow,
    ProjectRow,
    SubmissionRow,
    UserRow,
)
from ontotator.storage.workflow_tables import (
    ProblemReportEventRow,
    ProblemReportRow,
    RoundSubmissionBindingRow,
    WorkRoundRow,
    WorkRoundStateRow,
)


def lead_pseudonym_refs(
    conn: Connection,
    pseudonyms: Iterable[str],
    *,
    viewer_id: int,
    logins_of_project: int | None = None,
) -> dict[str, dict[str, Any]]:
    """PersonRefView fields per pseudonym for a lead viewer (D1).

    Submissions and rounds name their author by pseudonym only; a pseudonym
    without an account keeps the pseudonym alone. ``logins_of_project`` as
    in ``person_refs``.
    """
    wanted = sorted(set(pseudonyms))
    if not wanted:
        return {}
    ids = conn.execute(
        select(UserRow.id).where(UserRow.pseudonym.in_(wanted))
    ).scalars()
    refs = person_refs(
        conn,
        ids,
        viewer_id=viewer_id,
        viewer_is_lead=True,
        logins_of_project=logins_of_project,
    )
    known = {ref.pseudonym: ref.model_dump() for ref in refs.values()}
    return {
        pseudonym: known.get(
            pseudonym, {"pseudonym": pseudonym, "display_name": None, "is_me": False}
        )
        for pseudonym in wanted
    }


@dataclass(frozen=True)
class ConsolidationSummary:
    """Findings of a submitted consolidation by their consolidation mark."""

    kept_automatically: int = 0  # groups in state "auto"
    # Groups left out of the result ("not in result"); an attached
    # standalone modifier is not counted (#248).
    left_out: int = 0
    flagged_unclear: int = 0  # groups flagged "guidelines unclear"
    # The first flagged group in reading order (``consolidation_group_id``).
    flagged_group_id: str | None = None


_NO_MARKS = ConsolidationSummary()


def _marked(raw: Any) -> bool:
    """Whether stored decisions carry a consolidation mark (cheap pre-check)."""
    return isinstance(raw, list) and any(
        isinstance(item, dict) and isinstance(item.get("consolidation"), dict)
        for item in raw
    )


def _flagged(raw: Any) -> bool:
    return isinstance(raw, list) and any(
        isinstance(item, dict)
        and isinstance(item.get("consolidation"), dict)
        and item["consolidation"].get("guidelines_unclear") is True
        for item in raw
    )


def consolidation_summaries(
    conn: Connection, pid: int, submissions: Mapping[str, tuple[str, Any]]
) -> dict[str, ConsolidationSummary]:
    """Summary per consolidation submission (``submissions``: submission id
    -> (round id, stored decisions JSON)). A submission without marks, or
    whose decisions do not decode, has the empty summary.

    A group counts by its state (``consolidation._state``, the rule of the
    consolidation view): "auto" counts as kept automatically; a decided group
    with ``guidelines_unclear`` counts as flagged.
    """
    # Imported here: ``consolidation`` imports ``document_row_panel``, which
    # imports this module.
    from ontotator.application.consolidation import (
        _Content,
        _state,
        consolidation_group_id,
        round_members,
    )
    from ontotator.application.document_row_panel import project_profile
    from ontotator.domain.agreement import Finding, groups
    from ontotator.domain.review import ReviewDecision

    result = dict.fromkeys(submissions, _NO_MARKS)
    marked = {
        sid: (rid, raw) for sid, (rid, raw) in submissions.items() if _marked(raw)
    }
    if not marked:
        return result
    profile, defaults = project_profile(conn, pid)
    for submission_id, (round_id, raw) in marked.items():
        try:
            decisions = [ReviewDecision.model_validate(item) for item in raw]
        except ValueError:
            continue
        content = _Content(annotations=(), decisions=decisions)
        found = round_members(conn, pid, round_id, profile, defaults)
        findings: dict[str, list[Finding]] = {sid: [] for sid in found.order}
        for member in found.members.values():
            findings[member.submission_id].append(member.finding)
        kept = flagged = left_out = 0
        first: str | None = None
        for group in groups(findings, found.order):
            inputs = list(group.members.values())
            targets = {
                (
                    found.members[iid].snapshot.annotation.annotation_id,
                    found.members[iid].snapshot.version,
                ): found.members[iid].snapshot.annotation
                for iid in inputs
            }
            state = _state(targets, content)
            if state["state"] == "auto":
                kept += 1
            if state["state"] == "leave_out" and not state.get("attached_to"):
                left_out += 1
            if state["state"] != "open" and state["guidelines_unclear"]:
                flagged += 1
                if first is None:
                    first = consolidation_group_id(inputs)
        result[submission_id] = ConsolidationSummary(
            kept_automatically=kept,
            flagged_unclear=flagged,
            flagged_group_id=first,
            left_out=left_out,
        )
    return result


def stored_decisions(
    conn: Connection, pid: int, submission_ids: Iterable[str]
) -> dict[str, Any]:
    """The stored decisions JSON per submission (without the snapshots)."""
    return {
        row.submission_id: row.decisions
        for row in conn.execute(
            select(
                SubmissionRow.submission_id,
                SubmissionRow.payload["decisions"].label("decisions"),
            ).where(
                SubmissionRow.project_id == pid,
                SubmissionRow.submission_id.in_(sorted(set(submission_ids))),
            )
        )
    }


@dataclass(frozen=True)
class FlaggedConsolidation:
    """A submitted consolidation whose stored decisions carry a "guidelines
    unclear" mark (``load_consolidation_flags``)."""

    round_id: str
    submission_id: str


def load_consolidation_flags(
    conn: Connection, pid: int
) -> dict[str, FlaggedConsolidation]:
    """Per document: its latest submitted consolidation round, if that
    round's submission has a decision flagged "guidelines unclear".

    Cheap pre-check for the facet and the filter (one read of the stored
    decisions JSON, no grouping); the exact counts are computed for the shown
    rows only (``fill_consolidation_flags``). The pre-check and the exact count
    differ only for a flagged decision of a group that is still open, which a
    submitted consolidation does not normally have.

    "Latest submitted" is by round creation: while a newer consolidation of
    the same version is still open (editable), the flags of the older
    submitted round are shown.
    """
    latest: dict[str, tuple[str, str]] = {}
    for row in conn.execute(
        select(
            WorkRoundRow.round_id,
            WorkRoundRow.document_id,
            WorkRoundStateRow.latest_submission_id,
        )
        .join(WorkRoundStateRow, WorkRoundStateRow.round_id == WorkRoundRow.round_id)
        .where(
            WorkRoundRow.project_id == pid,
            WorkRoundRow.kind == "consolidation",
            WorkRoundStateRow.state == "submitted",
            WorkRoundStateRow.latest_submission_id.is_not(None),
        )
        .order_by(WorkRoundRow.created_at, WorkRoundRow.round_id)
    ):
        latest[row.document_id] = (row.round_id, row.latest_submission_id)
    if not latest:
        return {}
    decisions = stored_decisions(conn, pid, (sid for _, sid in latest.values()))
    return {
        document_id: FlaggedConsolidation(round_id=rid, submission_id=sid)
        for document_id, (rid, sid) in latest.items()
        if _flagged(decisions.get(sid))
    }


def fill_consolidation_flags(
    conn: Connection,
    pid: int,
    flagged: Mapping[str, FlaggedConsolidation],
    page: Mapping[str, Any],
) -> None:
    """Exact ``flagged_unclear`` and ``flagged_group_id`` of the page's rows
    that passed the pre-check (``flagged_round_id`` set). Runs after paging,
    so only the shown rows are grouped; a row whose groups turn out not
    flagged is cleared."""
    rows = [
        row
        for group in page["groups"]
        for row in group["rows"]
        if row.get("flagged_round_id") is not None
    ]
    if not rows:
        return
    by_round = {item.round_id: item.submission_id for item in flagged.values()}
    wanted = {
        by_round[row["flagged_round_id"]]: row["flagged_round_id"]
        for row in rows
        if row["flagged_round_id"] in by_round
    }
    decisions = stored_decisions(conn, pid, wanted)
    summaries = consolidation_summaries(
        conn, pid, {sid: (rid, decisions.get(sid)) for sid, rid in wanted.items()}
    )
    for row in rows:
        sid = by_round.get(row["flagged_round_id"])
        summary = summaries.get(sid, _NO_MARKS) if sid is not None else _NO_MARKS
        if summary.flagged_unclear:
            row["flagged_unclear"] = summary.flagged_unclear
            row["flagged_group_id"] = summary.flagged_group_id
        else:
            row["flagged_unclear"] = 0
            row["flagged_group_id"] = None
            row["flagged_round_id"] = None


def _row_versions(
    conn: Connection, pid: int, case_id: str, language: str
) -> list[rules.Version]:
    return [
        rules.Version(
            document_id=row.document_id,
            case_id=row.case_id,
            language=row.language,
            external_id=row.external_id,
            version=row.version,
            origin=row.origin,
            derived_from=row.derived_from,
            translation=row.translation,
            translation_status=row.translation_status,
            position=row.position,
        )
        for row in conn.execute(
            select(
                DocumentRow.document_id,
                DocumentRow.case_id,
                DocumentRow.language,
                DocumentRow.external_id,
                DocumentRow.version,
                DocumentRow.origin,
                DocumentRow.derived_from,
                DocumentRow.translation,
                DocumentRow.translation_status,
                DocumentRow.position,
            ).where(
                DocumentRow.project_id == pid,
                DocumentRow.case_id == case_id,
                DocumentRow.language == language,
            )
        )
    ]


def _live_rounds(conn: Connection, pid: int, documents: list[str]) -> list[Any]:
    """All rounds on the row's versions, translation-review rounds included."""
    return list(
        conn.execute(
            select(
                WorkRoundRow.round_id,
                WorkRoundRow.assignment_id,
                WorkRoundRow.predecessor_round_id,
                WorkRoundRow.document_id,
                WorkRoundRow.kind,
                WorkRoundRow.mode,
                WorkRoundRow.annotator_id,
                WorkRoundStateRow.state,
                WorkRoundStateRow.latest_submission_id,
            )
            .join(
                WorkRoundStateRow, WorkRoundStateRow.round_id == WorkRoundRow.round_id
            )
            .where(
                WorkRoundRow.project_id == pid,
                WorkRoundRow.document_id.in_(documents),
            )
            .order_by(WorkRoundRow.created_at, WorkRoundRow.round_id)
        )
    )


def _archived_rounds(
    conn: Connection, pid: int, documents: set[str], live: set[str]
) -> dict[str, dict[str, Any]]:
    """Imported workflow history of the row's versions (rounds without live rows).

    Used only to name the round of an imported submission, as the editor's
    round reads do; archived rounds are not listed as rounds of the row.
    """
    manifest = PackageManifest.model_validate(
        conn.execute(
            select(ProjectRow.manifest).where(ProjectRow.id == pid)
        ).scalar_one()
    )
    return {
        rid: item
        for rid, item in (manifest.workflow_history or {}).items()
        if rid not in live and item.get("round", {}).get("document_id") in documents
    }


def _submissions(conn: Connection, pid: int, documents: list[str]) -> list[Any]:
    return list(
        conn.execute(
            select(
                SubmissionRow.submission_id,
                SubmissionRow.document_id,
                SubmissionRow.annotator_id,
                SubmissionRow.recorded_at,
                SubmissionRow.mode,
                SubmissionRow.guideline_version,
                SubmissionRow.proposals_seen_before,
                SubmissionRow.proposals_seen_at,
                func.coalesce(
                    func.jsonb_array_length(SubmissionRow.payload["snapshots"]), 0
                ).label("findings"),
                RoundSubmissionBindingRow.round_id,
            )
            .outerjoin(
                RoundSubmissionBindingRow,
                and_(
                    RoundSubmissionBindingRow.project_id == SubmissionRow.project_id,
                    RoundSubmissionBindingRow.submission_id
                    == SubmissionRow.submission_id,
                ),
            )
            .where(
                SubmissionRow.project_id == pid,
                SubmissionRow.document_id.in_(documents),
                live_submission(),
            )
            .order_by(SubmissionRow.recorded_at, SubmissionRow.submission_id)
        )
    )


def _open_translation_reviews(
    conn: Connection, pid: int, documents: list[str]
) -> list[Any]:
    return list(
        conn.execute(
            select(
                AssignmentRow.id,
                AssignmentRow.document_id,
                AssignmentRow.user_id,
                UserRow.pseudonym,
            )
            .join(UserRow, UserRow.id == AssignmentRow.user_id)
            .where(
                AssignmentRow.project_id == pid,
                AssignmentRow.document_id.in_(documents),
                AssignmentRow.task == "translation_review",
                AssignmentRow.revoked_at.is_(None),
                AssignmentRow.status != "submitted",
            )
            .order_by(AssignmentRow.id)
        )
    )


def _kept_automatically(
    conn: Connection, pid: int, rounds: Mapping[str, str]
) -> dict[str, int]:
    """Findings kept automatically per consolidation submission (``rounds``:
    submission id -> its live consolidation round)."""
    if not rounds:
        return {}
    decisions = stored_decisions(conn, pid, rounds)
    summaries = consolidation_summaries(
        conn,
        pid,
        {sid: (rid, decisions.get(sid)) for sid, rid in rounds.items()},
    )
    return {sid: item.kept_automatically for sid, item in summaries.items()}


def _row_changes(
    conn: Connection,
    pid: int,
    documents: list[str],
    case_id: str,
    language: str,
    viewer_user_id: int,
    *,
    ordinals: Mapping[str, int],
    results: Mapping[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """What leads and annotators changed on the row, oldest first:
    reassignments, mode changes, reopened tasks (and a bulk reopen that was
    undone), new rounds, every change of the final result (chosen,
    replaced, a change undone, withdrawn (#343)), each pause and release
    of the text by a lead (issue 464), and each question to the lead with
    its answer (issue 597).

    Tasks and rounds come from the audit trail (``assignment.reopen``,
    ``assignment.reopen_undone``, ``round.create``: the reason is stored
    only there; ``text_change.typo_fix_carry``: a submitted annotation that
    moved to a typo fix by itself, issue 465; a correction request and each
    addition to its reason, issue 483), the final result from its event log. ``ordinals`` numbers
    the row's rounds; ``results`` names a submission as a final result.
    """
    reassigned = conn.execute(
        select(
            AuditEventRow.at,
            AuditEventRow.details,
            AssignmentRow.task,
            AssignmentRow.user_id,
        )
        .join(AssignmentRow, cast(AssignmentRow.id, Text) == AuditEventRow.target_id)
        .where(
            AuditEventRow.project_id == pid,
            AuditEventRow.action == "assignment.reassign",
            AssignmentRow.project_id == pid,
            AssignmentRow.document_id.in_(documents),
        )
    ).all()
    replacements = dict(
        conn.execute(
            select(AssignmentRow.id, AssignmentRow.user_id).where(
                AssignmentRow.id.in_(
                    [row.details["replacement_assignment_id"] for row in reassigned]
                )
            )
        )
        .tuples()
        .all()
    )
    modes = conn.execute(
        select(AnnotationModeChangeRow).where(
            AnnotationModeChangeRow.project_id == pid,
            AnnotationModeChangeRow.case_id == case_id,
            AnnotationModeChangeRow.language == language,
        )
    ).all()
    payload = FinalSelectionEventRow.payload
    finals = conn.execute(
        select(FinalSelectionEventRow.created_at, payload)
        .where(
            FinalSelectionEventRow.project_id == pid,
            payload["case_id"].astext == case_id,
            payload["language"].astext == language,
        )
        .order_by(FinalSelectionEventRow.id)
    ).all()
    task_events = conn.execute(
        select(
            AuditEventRow.at,
            AuditEventRow.action,
            AuditEventRow.actor_user_id,
            AuditEventRow.target_id,
            AuditEventRow.details,
            AssignmentRow.id.label("assignment_id"),
            AssignmentRow.task,
            AssignmentRow.user_id,
        )
        .join(
            AssignmentRow,
            cast(AssignmentRow.id, Text)
            == func.coalesce(
                # A round names its task in the details; a reopen is the
                # event of the task itself.
                AuditEventRow.details["assignment_id"].astext,
                AuditEventRow.target_id,
            ),
        )
        .where(
            AuditEventRow.project_id == pid,
            AuditEventRow.action.in_(
                [
                    "assignment.reopen",
                    "assignment.reopen_undone",
                    "round.create",
                    "text_change.typo_fix_carry",
                    "translation.correction_requested",
                    "translation.correction_reason_added",
                ]
            ),
            AuditEventRow.target_type.in_(["assignment", "work_round"]),
            AssignmentRow.project_id == pid,
            AssignmentRow.document_id.in_(documents),
        )
        .order_by(AuditEventRow.id)
    ).all()
    # Issue 464: the lead paused or released the text. The audit trail keeps
    # every pause and release (the text's settings only the pause in place).
    pauses = conn.execute(
        select(
            AuditEventRow.at,
            AuditEventRow.action,
            AuditEventRow.actor_user_id,
            AuditEventRow.details,
        )
        .where(
            AuditEventRow.project_id == pid,
            AuditEventRow.action.in_(["text.pause", "text.release"]),
            AuditEventRow.target_type == "text",
            AuditEventRow.target_id == f"{case_id} {language}",
        )
        .order_by(AuditEventRow.id)
    ).all()
    # Issue 597: each question to the lead on the row's tasks, and each
    # answer (``answer`` events of the question; a question is answered
    # once, a reopened one again).
    questions = conn.execute(
        select(
            ProblemReportRow.report_id,
            ProblemReportRow.reason,
            ProblemReportRow.reporter_id,
            ProblemReportRow.created_at,
            AssignmentRow.id.label("assignment_id"),
            AssignmentRow.task,
        )
        .join(AssignmentRow, AssignmentRow.id == ProblemReportRow.assignment_id)
        .where(
            ProblemReportRow.project_id == pid,
            ProblemReportRow.kind == "question",
            AssignmentRow.project_id == pid,
            AssignmentRow.document_id.in_(documents),
        )
        .order_by(ProblemReportRow.created_at, ProblemReportRow.report_id)
    ).all()
    answers = (
        conn.execute(
            select(
                ProblemReportEventRow.report_id,
                ProblemReportEventRow.actor_id,
                ProblemReportEventRow.details,
                ProblemReportEventRow.created_at,
            )
            .where(
                ProblemReportEventRow.report_id.in_(
                    [row.report_id for row in questions]
                ),
                ProblemReportEventRow.action == "answer",
            )
            .order_by(ProblemReportEventRow.created_at)
        ).all()
        if questions
        else []
    )
    from ontotator.storage.plan_tables import SubmissionEditorialCorrectionRow

    annotation_corrections = conn.execute(
        select(
            SubmissionEditorialCorrectionRow.submission_id,
            SubmissionEditorialCorrectionRow.previous_submission_id,
            SubmissionEditorialCorrectionRow.reason,
            SubmissionEditorialCorrectionRow.corrected_by,
            SubmissionEditorialCorrectionRow.corrected_at,
            SubmissionRow.mode,
            UserRow.id.label("author_user_id"),
        )
        .join(
            SubmissionRow,
            (SubmissionRow.project_id == SubmissionEditorialCorrectionRow.project_id)
            & (
                SubmissionRow.submission_id
                == SubmissionEditorialCorrectionRow.submission_id
            ),
        )
        .outerjoin(UserRow, UserRow.pseudonym == SubmissionRow.annotator_id)
        .where(
            SubmissionEditorialCorrectionRow.project_id == pid,
            SubmissionEditorialCorrectionRow.document_id.in_(documents),
        )
        .order_by(
            SubmissionEditorialCorrectionRow.corrected_at,
            SubmissionEditorialCorrectionRow.id,
        )
    ).all()
    people = person_refs(
        conn,
        {
            *(asked_row.reporter_id for asked_row in questions),
            *(answer.actor_id for answer in answers),
            *(row.actor_user_id for row in pauses if row.actor_user_id is not None),
            *(row.user_id for row in reassigned),
            *replacements.values(),
            *(
                row.payload.get("restored_by") or row.payload["actor_id"]
                for row in finals
            ),
            *(row.changed_by for row in modes),
            *(row.restored_by for row in modes if row.restored_by is not None),
            *(row.user_id for row in task_events),
            *(
                row.actor_user_id
                for row in task_events
                if row.actor_user_id is not None
            ),
            *(
                row.corrected_by
                for row in annotation_corrections
                if row.corrected_by is not None
            ),
            *(
                row.author_user_id
                for row in annotation_corrections
                if row.author_user_id is not None
            ),
        },
        viewer_id=viewer_user_id,
        viewer_is_lead=True,
        logins_of_project=pid,
    )

    def person(user_id: int | None) -> dict[str, Any] | None:
        ref = people.get(user_id) if user_id is not None else None
        return None if ref is None else ref.model_dump()

    changes: list[dict[str, Any]] = [
        {
            "kind": "reassigned",
            "at": row.at,
            "task": row.task,
            "from_person": people[row.user_id].model_dump(),
            "to_person": people[
                replacements[row.details["replacement_assignment_id"]]
            ].model_dump(),
        }
        for row in reassigned
    ]
    for row in modes:
        changes.append(
            {
                "kind": "mode_changed",
                "at": row.changed_at,
                "from_mode": row.from_mode,
                "to_mode": row.to_mode,
                "reason": row.reason,
                "by": person(row.changed_by),
            }
        )
        if row.restored_at is not None:
            changes.append(
                {
                    "kind": "mode_restored",
                    "at": row.restored_at,
                    "from_mode": row.to_mode,
                    "to_mode": row.from_mode,
                    "by": person(row.restored_by),
                }
            )
    for row in task_events:
        details = row.details or {}
        change = {
            "at": row.at,
            "task": row.task,
            "assignment_id": row.assignment_id,
            "by": person(row.actor_user_id),
            "to_person": person(row.user_id),
        }
        if row.action == "round.create":
            # A new round of work that was submitted before. The first round
            # is the ordinary start of a task, and a consolidation is not a
            # round of its annotations: neither is a change.
            ordinal = ordinals.get(row.target_id)
            if details.get("kind") == "consolidation" or (ordinal or 0) < 2:
                continue
            change |= {
                "kind": "round_started",
                "round_ordinal": ordinal,
                "reason": details.get("reason"),
            }
        elif row.action == "assignment.reopen":
            change |= {"kind": "reopened", "reason": details.get("reason")}
        elif row.action == "text_change.typo_fix_carry":
            # Issue 465: the annotation moved to a typo fix by itself.
            change |= {
                "kind": "carried_by_typo_fix",
                "from_version": details.get("from_version"),
                "to_version": details.get("to_version"),
            }
        elif row.action == "translation.correction_requested":
            # "Ask a reviewer to correct…", and each addition to its reason
            # (issue 483): the reason is stored only in the audit trail.
            change |= {"kind": "correction_requested", "reason": details.get("reason")}
        elif row.action == "translation.correction_reason_added":
            change |= {"kind": "correction_reason_added", "reason": details.get("note")}
        else:
            change["kind"] = "reopen_undone"
        changes.append(change)
    for row in pauses:
        changes.append(
            {
                "kind": "text_paused"
                if row.action == "text.pause"
                else "text_released",
                "at": row.at,
                "by": person(row.actor_user_id),
                "reason": (row.details or {}).get("reason"),
            }
        )
    asked = {row.report_id: row for row in questions}
    for asked_row in questions:
        changes.append(
            {
                "kind": "question_asked",
                "at": asked_row.created_at,
                "task": asked_row.task,
                "assignment_id": asked_row.assignment_id,
                "by": person(asked_row.reporter_id),
                "reason": report_title(asked_row.reason),
            }
        )
    for answer in answers:
        question = asked[answer.report_id]
        changes.append(
            {
                "kind": "question_answered",
                "at": answer.created_at,
                "task": question.task,
                "assignment_id": question.assignment_id,
                "by": person(answer.actor_id),
                "to_person": person(question.reporter_id),
                "reason": report_title(str((answer.details or {}).get("reason") or "")),
                "took_proposed_text": bool(
                    (answer.details or {}).get("took_proposed_text")
                ),
            }
        )
    for corr in annotation_corrections:
        changes.append(
            {
                "kind": "annotation_corrected",
                "at": corr.corrected_at,
                "task": "review" if corr.mode == "review" else "annotate",
                "by": person(corr.corrected_by),
                "to_person": person(corr.author_user_id),
                "reason": corr.reason,
            }
        )
    # The final result, event by event: the first choice (also the first
    # after a withdrawal), each replacement, each change that was undone. A
    # result confirmed again (its warnings acknowledged) is no change.
    current: str | None = None
    for row in finals:
        event = row.payload
        if event.get("withdrawn"):
            current = None
            changes.append(
                {
                    "kind": "final_withdrawn",
                    "at": row.created_at,
                    "from_person": person(event["actor_id"]),
                    "reason": event["reason"],
                }
            )
            continue
        if event.get("cleared"):
            changes.append(
                {
                    "kind": "final_restored",
                    "at": row.created_at,
                    "by": person(event.get("restored_by") or event["actor_id"]),
                    "from_result": results.get(current) if current else None,
                    "to_result": None,
                }
            )
            current = None
            continue
        chosen = str(event["submission_id"])
        if chosen == current:
            continue
        if event.get("via") == "lead_editorial_correction":
            current = chosen
            continue
        restored = bool(event.get("restored"))
        changes.append(
            {
                "kind": "final_restored"
                if restored
                else "final_chosen"
                if current is None
                else "final_changed",
                "at": row.created_at,
                "by": person(
                    event.get("restored_by") if restored else event["actor_id"]
                ),
                "from_result": results.get(current) if current else None,
                "to_result": results.get(chosen),
            }
        )
        current = chosen
    return sorted(changes, key=lambda change: change["at"])


def build_submissions(
    conn: Connection,
    key: str,
    pid: int,
    case_id: str,
    language: str,
    viewer_user_id: int,
) -> dict[str, Any]:
    """Submissions, rounds and open translation reviews of row (case, language)."""
    versions = _row_versions(conn, pid, case_id, language)
    if not versions:
        raise DomainError("CASE_NOT_FOUND")
    chains = rules.build_chains(versions)
    parallel = len(chains) > 1
    chain_name = {
        item.document_id: chain.name if parallel else None
        for chain in chains
        for item in chain.versions
    }
    number = {item.document_id: item.version for item in versions}
    documents = sorted(number)
    rule = conn.execute(
        select(ProjectRow.adjudicator_not_annotator).where(ProjectRow.id == pid)
    ).scalar_one()
    viewer = conn.execute(
        select(UserRow.pseudonym).where(UserRow.id == viewer_user_id)
    ).scalar_one()

    live = _live_rounds(conn, pid, documents)
    live_ids = {row.round_id for row in live}
    archived = _archived_rounds(
        conn, pid, set(documents), {row.round_id for row in live}
    )
    ordinals = round_ordinals(
        [(row.round_id, row.predecessor_round_id) for row in live]
        + [
            (rid, item["round"].get("predecessor_round_id"))
            for rid, item in archived.items()
        ]
    )
    # round_id -> (kind, state, latest_submission_id)
    round_facts: dict[str, tuple[str | None, str | None, str | None]] = {
        row.round_id: (row.kind, row.state, row.latest_submission_id) for row in live
    }
    archived_owner: dict[str, str] = {}
    for rid, item in archived.items():
        stored = item["round"]
        round_facts[rid] = (
            stored.get("kind"),
            stored.get("state"),
            stored.get("latest_submission_id"),
        )
        for sid in item.get("submission_ids", []):
            archived_owner.setdefault(sid, rid)

    # Issue 543: a typo-fix copy stands where the person's own submission
    # stood (the comparisons and consolidations take this order), right
    # after it; issue 575: it shows the time the person submitted.
    from ontotator.application.typo_fix_carry import submitted_times, typo_fix_moves

    found = _submissions(conn, pid, documents)
    from ontotator.application.annotation_editorial_corrections import (
        editorial_root_times,
    )

    moved = typo_fix_moves(conn, pid) if found else {}
    # Issue 688: a lead's editorial correction keeps the person's time too.
    submitted_at = submitted_times(
        moved,
        {row.submission_id: row.recorded_at for row in found},
        editorial_root_times(conn, pid, [row.submission_id for row in found]),
    )
    rows = sorted(
        found,
        key=lambda row: (
            submitted_at[row.submission_id],
            row.recorded_at,
            row.submission_id,
        ),
    )
    open_reviews = _open_translation_reviews(conn, pid, documents)
    people = lead_pseudonym_refs(
        conn,
        [
            *(row.annotator_id for row in rows),
            *(row.annotator_id for row in live),
            *(row.pseudonym for row in open_reviews),
        ],
        viewer_id=viewer_user_id,
        logins_of_project=pid,
    )
    owner = {
        row.submission_id: row.round_id or archived_owner.get(row.submission_id)
        for row in rows
    }
    held = Counter(rid for rid in owner.values() if rid is not None)
    for rid, item in archived.items():
        held[rid] = max(held[rid], len(item.get("submission_ids", [])))

    facts = (
        guideline_facts(conn, pid)
        if any(row.guideline_version is not None for row in rows)
        else {}
    )
    kept = _kept_automatically(
        conn,
        pid,
        {
            row.submission_id: owned
            for row in rows
            if (owned := owner[row.submission_id]) is not None
            and owned in live_ids
            and round_facts[owned][0] == "consolidation"
        },
    )
    from ontotator.application.annotation_editorial_corrections import (
        submission_editorial_corrections,
    )

    corrections = (
        submission_editorial_corrections(conn, pid, [row.submission_id for row in rows])
        if rows
        else {}
    )
    corr_people = (
        person_refs(
            conn,
            {
                c["corrected_by"]
                for c in corrections.values()
                if c["corrected_by"] is not None
            },
            viewer_id=viewer_user_id,
            viewer_is_lead=True,
            logins_of_project=pid,
        )
        if corrections
        else {}
    )
    submissions = []
    for row in rows:
        owned = owner[row.submission_id]
        kind, state, latest = round_facts.get(owned or "", (None, None, None))
        corr = corrections.get(row.submission_id)
        corr_ref = (
            corr_people.get(corr["corrected_by"])
            if corr is not None and corr["corrected_by"] is not None
            else None
        )
        submissions.append(
            {
                "submission_id": row.submission_id,
                "document_id": row.document_id,
                "version": number[row.document_id],
                "chain_name": chain_name[row.document_id],
                "author_label": row.annotator_id,
                "is_me": row.annotator_id == viewer,
                "recorded_at": submitted_at[row.submission_id],
                "mode": row.mode,
                "kind": submission_kind(kind, row.mode),
                "round_id": owned,
                "round_ordinal": ordinals.get(owned) if owned else None,
                "round_state": state,
                "is_latest_in_round": (
                    None
                    if owned is None or held[owned] <= 1
                    else row.submission_id == latest
                ),
                "finding_count": int(row.findings),
                "author": people[row.annotator_id],
                "guideline_version": row.guideline_version,
                "guideline_label": facts[row.guideline_version].label
                if row.guideline_version is not None
                else None,
                "guideline_withdrawn": row.guideline_version is not None
                and facts[row.guideline_version].withdrawn,
                "kept_automatically": kept.get(row.submission_id, 0),
                "moved_by_typo_fix": row.submission_id in moved,
                "proposals_seen_before": row.proposals_seen_before,
                "proposals_seen_at": row.proposals_seen_at,
                "editorial_correction": (
                    {
                        "previous_submission_id": corr["previous_submission_id"],
                        "reason": corr["reason"],
                        "corrected_at": corr["corrected_at"],
                        "corrected_by": corr_ref.model_dump() if corr_ref else None,
                        "corrected_by_label": corr["corrected_by_label"],
                        "operations_count": corr["operations_count"],
                    }
                    if corr is not None
                    else None
                ),
            }
        )

    rounds = [
        {
            "round_id": row.round_id,
            "assignment_id": row.assignment_id,
            "predecessor_round_id": row.predecessor_round_id,
            "document_id": row.document_id,
            "version": number[row.document_id],
            "chain_name": chain_name[row.document_id],
            "kind": row.kind,
            "mode": row.mode,
            "state": row.state,
            "author_label": row.annotator_id,
            "is_me": row.annotator_id == viewer,
            "round_ordinal": ordinals.get(row.round_id),
            "submitted": row.latest_submission_id is not None,
            "author": people[row.annotator_id],
        }
        for row in live
        if row.mode is not None
    ]
    reviews = [
        {
            "assignment_id": row.id,
            "document_id": row.document_id,
            "version": number[row.document_id],
            "chain_name": chain_name[row.document_id],
            "reviewer_label": row.pseudonym,
            "is_me": row.user_id == viewer_user_id,
            "reviewer": people[row.pseudonym],
        }
        for row in open_reviews
    ]
    return {
        "case_id": case_id,
        "language": language,
        "adjudicator_not_annotator": rule,
        "submissions": submissions,
        "rounds": rounds,
        "changes": _row_changes(
            conn,
            pid,
            documents,
            case_id,
            language,
            viewer_user_id,
            ordinals=ordinals,
            results={
                item["submission_id"]: {
                    "author": item["author"],
                    "consolidation": item["kind"] == "consolidation",
                }
                for item in submissions
            },
        ),
        "open_translation_reviews": reviews,
    }
