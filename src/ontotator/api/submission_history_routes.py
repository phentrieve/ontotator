"""Authorized immutable human history, independent of proposal-read rights."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import select

from ontotator.api.assignment_submission_routes import (
    SubmissionEditorialCorrectionView,
)
from ontotator.api.encoded_routes import EncodedParameterRoute
from ontotator.api.identity import PrincipalDep
from ontotator.api.variant_routes import _repo
from ontotator.application.consolidation_blinding import (
    Blinding,
    submission_blinding,
)
from ontotator.application.round_reads import (
    enrich_inputs,
    round_labels,
    round_source_text,
)
from ontotator.application.typo_fix_carry import submitted_times, typo_fix_moves
from ontotator.authz.visibility import current_access, require_case_text
from ontotator.authz.workflow import may_read_human_submission
from ontotator.domain.annotations import AnnotationSnapshot
from ontotator.domain.documents import EvidenceSnapshot
from ontotator.domain.errors import DomainError
from ontotator.domain.reanchor_resolution import (
    PendingReanchorRef,
    ReanchorResolution,
)
from ontotator.domain.review import ReviewDecision
from ontotator.domain.submission_labels import SubmissionKind, submission_kind
from ontotator.domain.work_rounds import (
    CARRY_ROUND_KINDS,
    RoundInputView,
    RoundSourceText,
)
from ontotator.domain.workspace import RoundInputResolution, Submission
from ontotator.storage.guidelines import guideline_facts
from ontotator.storage.live_submissions import live_submission
from ontotator.storage.repository import Repository
from ontotator.storage.tables import SubmissionRow
from ontotator.storage.workflow_tables import RoundSubmissionBindingRow

router = APIRouter(
    prefix="/api/v1/projects/{key}",
    tags=["submission-history"],
    route_class=EncodedParameterRoute,
)


class SubmissionHistorySummary(BaseModel):
    submission_id: str
    document_id: str
    author_label: str
    # Issue 470: a consolidator also reads the input submissions of their
    # round; only the reader's own are theirs ("(you)", a link to the viewer).
    is_me: bool = False
    created_at: datetime
    mode: str
    round_id: str | None = None
    # Issue 547 (U4-07): the round number and the kind as the lead's
    # submissions table names them ("Round 1", "Carried annotation").
    round_ordinal: int | None = None
    kind: SubmissionKind | None = None
    guideline_version: int | None = None
    # The project's own name of that version ("3.1"), if it has one.
    guideline_label: str | None = None
    guideline_withdrawn: bool = False
    # Issue 602: the author had been given the tool proposals of the text
    # before this submission (and when first); null is unknown (older work).
    proposals_seen_before: bool | None = None
    proposals_seen_at: datetime | None = None
    # Issue 688: set when a lead made a formal editorial correction to this submission.
    editorial_correction: SubmissionEditorialCorrectionView | None = None


class SubmissionHistoryDetail(BaseModel):
    summary: SubmissionHistorySummary
    annotations: list[AnnotationSnapshot]
    evidence: list[EvidenceSnapshot]
    decisions: list[ReviewDecision]
    checked_layer_ids: list[str] = []
    document_checked: bool = False
    reanchor_inputs: list[PendingReanchorRef] = []
    reanchor_resolutions: list[ReanchorResolution] = []
    round_inputs: list[RoundInputView] = []
    round_input_resolutions: list[RoundInputResolution] = []
    # Issue 421: the earlier text version the submission's carried round came
    # from ("Show changes since vN"); null unless carried from another version.
    carried_from: RoundSourceText | None = None


def _carried_from(
    repo: Repository, key: str, round_id: str | None
) -> RoundSourceText | None:
    """The source text of the submission's round. The reader may read the
    submission, so the round is read unscoped (a consolidator does not see
    another person's round, but sees the text the submission was made on)."""
    if round_id is None:
        return None
    try:
        return round_source_text(
            repo, key, Repository(repo.db).get_work_round(key, round_id)
        )
    except DomainError:
        return None


def _carried_inputs(
    repo: Repository, key: str, round_id: str | None
) -> list[RoundInputView]:
    """The carried inputs of a carry round, read through the caller's scope.

    A reader who may see the submission but not its round (no access rule is
    widened here) gets no inputs instead of an error.
    """
    if round_id is None:
        return []
    try:
        if repo.get_work_round(key, round_id).kind not in CARRY_ROUND_KINDS:
            return []
        return enrich_inputs(repo, key, repo.get_round_input_inventory(key, round_id))
    except DomainError:
        return []


def _history(
    request: Request, key: str, doc: str, sid: str | None = None
) -> list[SubmissionHistorySummary] | SubmissionHistoryDetail:
    repo = _repo(request)
    with repo.db.snapshot() as conn:
        pid = repo._require_project(conn, key)
        access = current_access(conn, repo.access, pid, key)
        require_case_text(conn, access, pid, key, doc)
        query = select(SubmissionRow).where(
            SubmissionRow.project_id == pid,
            SubmissionRow.document_id == doc,
            live_submission(),
        )
        if sid is not None:
            query = query.where(SubmissionRow.submission_id == sid)
        rows = (
            conn.execute(
                query.order_by(
                    SubmissionRow.created_at.desc(),
                    SubmissionRow.recorded_at.desc(),
                    SubmissionRow.submission_id.desc(),
                )
            )
            .mappings()
            .all()
        )
        rows = [
            row
            for row in rows
            if may_read_human_submission(conn, access, pid, key, row["submission_id"])
        ]
        bindings = {
            binding.submission_id: binding.round_id
            for binding in conn.execute(
                select(
                    RoundSubmissionBindingRow.submission_id,
                    RoundSubmissionBindingRow.round_id,
                ).where(
                    RoundSubmissionBindingRow.project_id == pid,
                    RoundSubmissionBindingRow.submission_id.in_(
                        [row["submission_id"] for row in rows]
                    ),
                )
            )
        }
        # Issue 302: an input submission a consolidator reads for their round
        # names "Annotator A", … instead of its author.
        blindings = {
            row["submission_id"]: submission_blinding(
                conn, access, pid, key, row["submission_id"], row["annotator_id"]
            )
            for row in rows
        }
        facts = (
            guideline_facts(conn, pid)
            if any(row["guideline_version"] is not None for row in rows)
            else {}
        )
        owners = {
            row["submission_id"]: bindings.get(row["submission_id"])
            or row["payload"].get("origin_key", {}).get("round_id")
            for row in rows
        }
        labels = round_labels(
            conn, pid, {rid for rid in owners.values() if rid is not None}
        )
        unnumbered: tuple[str | None, int | None] = (None, None)
        label_of = {
            sid: labels.get(rid, unnumbered) if rid else unnumbered
            for sid, rid in owners.items()
        }
        # Issue 575: a typo-fix copy is the person's own submission: their
        # submission time, and no carried findings (as in their editor).
        from ontotator.application.annotation_editorial_corrections import (
            editorial_root_times,
            submission_editorial_corrections,
        )

        moves = typo_fix_moves(conn, pid) if rows else {}
        # Issue 688: a lead's editorial correction keeps the person's time.
        submitted_at = submitted_times(
            moves,
            {row["submission_id"]: row["created_at"] for row in rows},
            editorial_root_times(
                conn,
                pid,
                [row["submission_id"] for row in rows],
                SubmissionRow.created_at,
            ),
        )

        corrections = (
            submission_editorial_corrections(
                conn, pid, [row["submission_id"] for row in rows]
            )
            if rows
            else {}
        )
        summaries = [
            SubmissionHistorySummary(
                submission_id=row["submission_id"],
                document_id=doc,
                author_label=_author(row, blindings[row["submission_id"]]),
                is_me=row["annotator_id"] == access.pseudonym,
                created_at=submitted_at[row["submission_id"]],
                mode=row["mode"],
                round_id=owners[row["submission_id"]],
                round_ordinal=label_of[row["submission_id"]][1],
                kind=submission_kind(label_of[row["submission_id"]][0], row["mode"]),
                guideline_version=row["guideline_version"],
                guideline_label=facts[row["guideline_version"]].label
                if row["guideline_version"] is not None
                else None,
                guideline_withdrawn=row["guideline_version"] is not None
                and facts[row["guideline_version"]].withdrawn,
                proposals_seen_before=row["proposals_seen_before"],
                proposals_seen_at=row["proposals_seen_at"],
                editorial_correction=(
                    SubmissionEditorialCorrectionView(
                        previous_submission_id=corr["previous_submission_id"],
                        reason=corr["reason"],
                        corrected_at=corr["corrected_at"],
                        corrected_by_label=(
                            None
                            if blindings[row["submission_id"]] is not None
                            else corr["corrected_by_label"]
                        ),
                        operations_count=corr["operations_count"],
                    )
                    if (corr := corrections.get(row["submission_id"])) is not None
                    else None
                ),
            )
            for row in rows
        ]
        if sid is None:
            # Newest first, as the rows; a copy stands where the person's
            # own submission stands.
            return sorted(
                summaries,
                key=lambda summary: summary.created_at,
                reverse=True,
            )
        if not rows:
            raise DomainError("VERSION_NOT_FOUND")
        submission = Submission.model_validate(rows[0]["payload"])
        evidence = {
            (e.mention.evidence_id, e.version): e
            for s in submission.snapshots
            for e in s.evidence
        }
    summary = summaries[0]
    blinding = blindings[summary.submission_id]
    round_inputs = (
        []
        if summary.submission_id in moves
        else _carried_inputs(repo, key, summary.round_id)
    )
    carried_from = _carried_from(repo, key, summary.round_id)
    if blinding is not None:
        return SubmissionHistoryDetail(
            summary=summary,
            annotations=blinding.snapshots(submission.snapshots),
            evidence=list(evidence.values()),
            decisions=[blinding.decision(d) for d in submission.decisions],
            checked_layer_ids=submission.checked_layer_ids,
            document_checked=submission.document_checked,
            reanchor_inputs=submission.reanchor_inputs,
            reanchor_resolutions=[
                blinding.reanchor(r) for r in submission.reanchor_resolutions
            ],
            round_inputs=[blinding.input_view(i) for i in round_inputs],
            round_input_resolutions=submission.round_input_resolutions,
            carried_from=carried_from,
        )
    return SubmissionHistoryDetail(
        summary=summary,
        annotations=submission.snapshots,
        evidence=list(evidence.values()),
        decisions=submission.decisions,
        checked_layer_ids=submission.checked_layer_ids,
        document_checked=submission.document_checked,
        reanchor_inputs=submission.reanchor_inputs,
        reanchor_resolutions=submission.reanchor_resolutions,
        round_inputs=round_inputs,
        round_input_resolutions=submission.round_input_resolutions,
        carried_from=carried_from,
    )


def _author(row: Any, blinding: Blinding | None) -> str:
    return blinding.label(row["annotator_id"]) if blinding else row["annotator_id"]


@router.get(
    "/documents/{doc:path}/submissions/{submission_id:path}",
    response_model=SubmissionHistoryDetail,
)
def get_submission_history(
    key: str, doc: str, submission_id: str, request: Request, principal: PrincipalDep
) -> SubmissionHistoryDetail:
    result = _history(request, key, doc, submission_id)
    assert isinstance(result, SubmissionHistoryDetail)
    return result


@router.get(
    "/documents/{doc:path}/submissions", response_model=list[SubmissionHistorySummary]
)
def list_submission_history(
    key: str, doc: str, request: Request, principal: PrincipalDep
) -> list[SubmissionHistorySummary]:
    result = _history(request, key, doc)
    assert isinstance(result, list)
    return result
