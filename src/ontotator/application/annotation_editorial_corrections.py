"""Formal editorial correction of a submitted annotation by a lead (issue 688).

A lead checking submitted work can fix small formal errors without reopening
the task:

- ``set_span``: replace the segments of one annotation's mention (copy-on-write
  when the underlying ``EvidenceMention`` is shared with another annotation).
- ``link_modifier``: set the text segments of an existing modifier on an
  annotation.
- ``remove_duplicate``: remove an annotation that is an exact duplicate of
  another annotation remaining in the same submission.

Changing a term, changing axis values, adding a finding or adding/removing a
modifier term is out of scope.

Confirming stores a new immutable ``SubmissionRow`` (``draft_revision + 1``) in
the same work round and records an append-only row in
``submission_editorial_corrections``. The original submission stays readable
and continues to be used by the project's agreement statistics (GET /agreement,
agreement.csv); the text's final panel compares the current, corrected
version. If the final selection currently points to the corrected submission,
it follows to the new submission and raises the acknowledgeable cause
``SELECTED_ANNOTATION_CORRECTED``.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

from sqlalchemy import Connection, delete, func, insert, select, update

from ontotator.application.document_row_panel import project_profile
from ontotator.application.workflow_warnings import state_digest
from ontotator.auth.audit import Actor, record_audit
from ontotator.domain.agreement import with_defaults
from ontotator.domain.annotations import (
    Annotation,
    AnnotationRef,
    AnnotationSnapshot,
    Modifier,
    snapshot,
)
from ontotator.domain.canonical import canonical_hash
from ontotator.domain.documents import (
    Document,
    EvidenceMention,
    EvidenceRef,
    EvidenceSnapshot,
    Segment,
)
from ontotator.domain.errors import AccessDenied, DomainError, project_not_found
from ontotator.domain.profiles import TaskProfile
from ontotator.domain.project_rules import ProjectRules
from ontotator.domain.workspace import Submission
from ontotator.storage.database import Database
from ontotator.storage.final_tables import FinalSelectionEventRow, FinalSelectionRow
from ontotator.storage.live_submissions import live_submission
from ontotator.storage.plan_tables import (
    DiscardedVariantRow,
    SubmissionEditorialCorrectionRow,
)
from ontotator.storage.repository import (
    Repository,
    _lock_id,
    restored_draft_annotations,
)
from ontotator.storage.tables import (
    AssignmentRow,
    DocumentRow,
    DraftAnnotationRow,
    DraftEvidenceRow,
    DraftRow,
    ProjectMembershipRow,
    ProjectRow,
    ReviewDecisionRow,
    SubmissionRow,
    UserRow,
)
from ontotator.storage.workflow_tables import (
    RoundInputRow,
    RoundSubmissionBindingRow,
    WorkRoundRow,
    WorkRoundStateRow,
)

REFUSED = "ANNOTATION_EDITORIAL_CORRECTION_NOT_AVAILABLE"
AUDIT_ACTION = "submission.editorial_correction"
VIA = "lead_editorial_correction"


def _is_word_char(ch: str) -> bool:
    """Unicode letter, number or mark — matches ``frontend/src/editor/spanExclusion.ts``."""
    return unicodedata.category(ch)[0] in ("L", "N", "M")


def _splits_word(text: str, seg: Segment) -> bool:
    if (
        seg.start > 0
        and _is_word_char(text[seg.start - 1])
        and _is_word_char(text[seg.start])
    ):
        return True
    return (
        seg.end < len(text)
        and _is_word_char(text[seg.end - 1])
        and _is_word_char(text[seg.end])
    )


def _segments_overlap(a: Segment, b: Segment) -> bool:
    return a.start < b.end and a.end > b.start


def _overlaps_or_touches(segment: Segment, start: int, end: int) -> bool:
    """``segment`` shares text with [start, end) or begins/ends right at it."""
    return segment.start <= end and segment.end >= start


def _snippet(text: str, segments: Sequence[Segment]) -> str | None:
    if not segments:
        return None
    return " … ".join(text[s.start : s.end] for s in segments)


def _segment_dicts(segments: Sequence[Segment]) -> list[dict[str, int]]:
    return [{"start": s.start, "end": s.end} for s in segments]


def _normalize_operations(
    operations: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for raw in operations:
        op = str(raw["op"])
        if op == "set_span":
            segs = sorted(
                [
                    {"start": int(s["start"]), "end": int(s["end"])}
                    for s in raw["segments"]
                ],
                key=lambda s: (s["start"], s["end"]),
            )
            entry: dict[str, Any] = {
                "op": "set_span",
                "annotation_id": str(raw["annotation_id"]),
                "segments": segs,
            }
            if raw.get("evidence_id") is not None:
                entry["evidence_id"] = str(raw["evidence_id"])
            normalized.append(entry)
        elif op == "link_modifier":
            segs = sorted(
                [
                    {"start": int(s["start"]), "end": int(s["end"])}
                    for s in raw["segments"]
                ],
                key=lambda s: (s["start"], s["end"]),
            )
            normalized.append(
                {
                    "op": "link_modifier",
                    "annotation_id": str(raw["annotation_id"]),
                    "term_id": str(raw["term_id"]),
                    "segments": segs,
                }
            )
        elif op == "remove_duplicate":
            normalized.append(
                {
                    "op": "remove_duplicate",
                    "annotation_id": str(raw["annotation_id"]),
                }
            )
        else:
            raise DomainError(REFUSED, {"reason": "unsupported_operation", "op": op})
    return normalized


def _current_snapshots(submission: Submission) -> list[AnnotationSnapshot]:
    """The snapshots of ``submission``, each annotation id once.

    A correction of a confirmed or unresolved proposal keeps the proposal's
    annotation id and gives it a new version, while the review decision still
    names the proposal's version. A submission stored before #706 may hold
    both under one id: the corrected copy is the decision's result and wins,
    as in the export (``exchange.t1.submission_to_unit``). A copy left next
    to a proposal that was then rejected or replaced is not a finding.
    """
    replacements = {
        (d.replacement.annotation_id, d.replacement.version)
        for d in submission.decisions
        if d.replacement is not None
    }
    dropped = {
        d.target.annotation_id
        for d in submission.decisions
        if d.outcome in ("rejected", "changed")
    }
    kept_targets = {
        (d.target.annotation_id, d.target.version)
        for d in submission.decisions
        if d.outcome in ("confirmed", "uncertain")
    }
    copy_ids = {
        s.annotation.annotation_id
        for s in submission.snapshots
        if (s.annotation.annotation_id, s.version) not in kept_targets
    }
    return [
        s
        for s in submission.snapshots
        if (
            s.annotation.annotation_id not in copy_ids
            or (s.annotation.annotation_id, s.version) not in kept_targets
        )
        and (
            s.annotation.annotation_id not in dropped
            or (s.annotation.annotation_id, s.version) in replacements
        )
    ]


def _duplicate_signature(
    snap: AnnotationSnapshot,
    defaults: Mapping[str, Mapping[str, str]],
    uncertain_ids: set[str],
) -> tuple[Any, ...]:
    ann = snap.annotation
    axes = tuple(
        sorted(with_defaults(ann.axes_values, defaults.get(ann.layer_id, {})).items())
    )
    modifiers = tuple(
        (m.term_id, tuple((s.start, s.end) for s in m.segments)) for m in ann.modifiers
    )
    mentions = tuple(
        sorted(
            (
                tuple((s.start, s.end) for s in ev.mention.segments),
                tuple((c.start, c.end) for c in ev.mention.cue_segments),
            )
            for ev in snap.evidence
        )
    )
    # By id: a corrected copy of an unresolved proposal stays unresolved.
    unresolved = ann.annotation_id in uncertain_ids
    return (
        ann.layer_id,
        ann.type_id,
        ann.term_id,
        axes,
        modifiers,
        (ann.note or "").strip(),
        mentions,
        unresolved,
    )


def _validate_raw_segments(
    text: str, raw_segments: Sequence[Mapping[str, Any]]
) -> tuple[list[Segment] | None, list[dict[str, Any]]]:
    """Validate segment intervals against ``text``; returns ``(segments, violations)``."""
    violations: list[dict[str, Any]] = []
    if not raw_segments:
        violations.append(
            {"code": "empty_segments", "message": "At least one segment is required."}
        )
        return None, violations
    text_len = len(text)
    parsed: list[Segment] = []
    for raw in raw_segments:
        start = int(raw["start"])
        end = int(raw["end"])
        if start < 0 or end <= start or end > text_len:
            violations.append(
                {
                    "code": "segment_out_of_bounds",
                    "start": start,
                    "end": end,
                    "text_length": text_len,
                    "message": f"Segment [{start}, {end}) is invalid for text of length {text_len}.",
                }
            )
            continue
        if not text[start:end].strip():
            violations.append(
                {
                    "code": "segment_whitespace_only",
                    "start": start,
                    "end": end,
                    "message": f"Segment [{start}, {end}) contains only whitespace.",
                }
            )
            continue
        parsed.append(Segment(start=start, end=end))
    if violations:
        return None, violations
    ordered = sorted(parsed, key=lambda s: (s.start, s.end))
    for left, right in pairwise(ordered):
        if left.end > right.start:
            violations.append(
                {
                    "code": "segments_overlap",
                    "left": {"start": left.start, "end": left.end},
                    "right": {"start": right.start, "end": right.end},
                    "message": f"Segments [{left.start}, {left.end}) and [{right.start}, {right.end}) overlap.",
                }
            )
    if violations:
        return None, violations
    return ordered, []


@dataclass
class _Plan:
    project_id: int
    project_key: str
    document: Document
    case_id: str
    language: str
    version: int
    submission_row: Mapping[Any, Any]
    submission: Submission
    submission_sha256: str
    round_id: str | None
    assignment_id: int | None
    final_selection: Mapping[Any, Any] | None
    agreement_root_id: str
    availability_reason: str | None
    normalized_ops: list[dict[str, Any]]
    allow_partial_words: bool
    checks: list[dict[str, Any]]
    changes: list[dict[str, Any]]
    new_snapshots: list[AnnotationSnapshot]
    new_evidence: list[EvidenceSnapshot]
    updated_decisions: list[Any]
    updated_round_input_resolutions: list[Any]
    changed: bool
    preview_token: str
    annotations: list[dict[str, Any]]

    @property
    def checks_passed(self) -> bool:
        return all(check["passed"] for check in self.checks)

    @property
    def reason(self) -> str | None:
        if self.availability_reason is not None:
            return self.availability_reason
        if not self.normalized_ops:
            return "operations_required"
        if not self.checks_passed:
            return "validation_failed"
        if not self.changed:
            return "unchanged"
        return None

    @property
    def available(self) -> bool:
        return self.reason is None

    def preview_view(self) -> dict[str, Any]:
        return {
            "document_id": self.document.document_id,
            "submission_id": self.submission.submission_id,
            "case_id": self.case_id,
            "language": self.language,
            "version": self.version,
            "annotator_id": self.submission.origin_key.annotator_id,
            "mode": self.submission.origin_key.mode,
            "submission_sha256": self.submission_sha256,
            "preview_token": self.preview_token,
            "available": self.available,
            "reason": self.reason,
            "allow_partial_words": self.allow_partial_words,
            "checks": self.checks,
            "changes": self.changes,
            # Issue 688 follow-up: what operations can name, without text.
            "annotations": self.annotations,
            "consequences": {
                "final_selection_follows": self.final_selection is not None,
                "agreement_unchanged": True,
                "agreement_source_submission_id": self.agreement_root_id,
                "original_submission_preserved": True,
            },
        }


class AnnotationEditorialCorrectionService:
    """Dry-run and confirm formal editorial corrections on submitted annotations."""

    def __init__(self, db: Database):
        self.db = db

    @staticmethod
    def _authorize(
        conn: Connection, actor: Actor, project_key: str, *, exclusive: bool
    ) -> Mapping[Any, Any]:
        conn.execute(
            select(func.pg_advisory_xact_lock_shared(_lock_id("members", project_key)))
        )
        lock = (
            func.pg_advisory_xact_lock
            if exclusive
            else func.pg_advisory_xact_lock_shared
        )
        conn.execute(select(lock(_lock_id("project", project_key))))
        project = (
            conn.execute(
                select(ProjectRow).where(ProjectRow.project_key == project_key)
            )
            .mappings()
            .one_or_none()
        )
        if project is None:
            raise project_not_found(project_key)
        if actor.user_id is None:
            raise AccessDenied("NOT_ALLOWED", "Only a project lead can do this.")
        roles = set(
            conn.execute(
                select(ProjectMembershipRow.role).where(
                    ProjectMembershipRow.project_id == project["id"],
                    ProjectMembershipRow.user_id == actor.user_id,
                )
            ).scalars()
        )
        if "lead" not in roles:
            raise AccessDenied("NOT_ALLOWED", "Only a project lead can do this.")
        return project

    @staticmethod
    def _availability(
        conn: Connection,
        pid: int,
        document_id: str,
        submission_row: Mapping[Any, Any],
        submission: Submission,
    ) -> tuple[str | None, str | None, int | None]:
        """Return ``(refusal_reason, round_id, assignment_id)``."""
        sid = submission.submission_id
        # Discarded submission (mode change)?
        is_live = conn.execute(
            select(SubmissionRow.submission_id).where(
                SubmissionRow.project_id == pid,
                SubmissionRow.submission_id == sid,
                live_submission(),
            )
        ).first()
        if is_live is None:
            return "discarded", None, None

        # Discarded document version?
        discarded_doc = conn.execute(
            select(DiscardedVariantRow.document_id).where(
                DiscardedVariantRow.project_id == pid,
                DiscardedVariantRow.document_id == document_id,
            )
        ).first()
        if discarded_doc is not None:
            return "document_discarded", None, None

        # Already corrected once?
        already = conn.execute(
            select(SubmissionEditorialCorrectionRow.submission_id).where(
                SubmissionEditorialCorrectionRow.project_id == pid,
                SubmissionEditorialCorrectionRow.previous_submission_id == sid,
            )
        ).first()
        if already is not None:
            return "not_latest", None, None

        # Check round binding & assignment state
        bound = (
            conn.execute(
                select(
                    WorkRoundRow.round_id,
                    WorkRoundRow.assignment_id,
                    WorkRoundStateRow.state,
                    WorkRoundStateRow.latest_submission_id,
                )
                .join(
                    RoundSubmissionBindingRow,
                    (RoundSubmissionBindingRow.project_id == WorkRoundRow.project_id)
                    & (RoundSubmissionBindingRow.round_id == WorkRoundRow.round_id),
                )
                .join(
                    WorkRoundStateRow,
                    WorkRoundStateRow.round_id == WorkRoundRow.round_id,
                )
                .where(
                    RoundSubmissionBindingRow.project_id == pid,
                    RoundSubmissionBindingRow.submission_id == sid,
                )
            )
            .mappings()
            .first()
        )
        round_id: str | None = bound["round_id"] if bound is not None else None
        assignment_id: int | None = (
            int(bound["assignment_id"]) if bound is not None else None
        )

        if bound is not None:
            assignment = (
                conn.execute(
                    select(
                        AssignmentRow.id,
                        AssignmentRow.status,
                        AssignmentRow.revoked_at,
                        AssignmentRow.active_round_id,
                        AssignmentRow.last_submission_id,
                    ).where(AssignmentRow.id == bound["assignment_id"])
                )
                .mappings()
                .one_or_none()
            )
            if assignment is None or assignment["revoked_at"] is not None:
                return "task_revoked", round_id, assignment_id
            if assignment["status"] == "reopened":
                return "task_reopened", round_id, assignment_id
            if assignment["status"] != "submitted":
                return "task_open", round_id, assignment_id
            if bound["state"] == "editable":
                return "task_open", round_id, assignment_id
            if bound["state"] != "submitted":
                return "not_latest", round_id, assignment_id
            if (
                bound["latest_submission_id"] != sid
                or assignment["active_round_id"] != bound["round_id"]
                or assignment["last_submission_id"] != sid
            ):
                return "not_latest", round_id, assignment_id
        else:
            # Legacy submission without a work round binding.
            task = "review" if submission.origin_key.mode == "review" else "annotate"
            user_id = conn.execute(
                select(UserRow.id).where(
                    UserRow.pseudonym == submission.origin_key.annotator_id
                )
            ).scalar_one_or_none()
            if user_id is not None:
                assignment = (
                    conn.execute(
                        select(
                            AssignmentRow.id,
                            AssignmentRow.status,
                            AssignmentRow.revoked_at,
                            AssignmentRow.last_submission_id,
                        )
                        .where(
                            AssignmentRow.project_id == pid,
                            AssignmentRow.document_id == document_id,
                            AssignmentRow.user_id == user_id,
                            AssignmentRow.task == task,
                            AssignmentRow.revoked_at.is_(None),
                        )
                        .order_by(AssignmentRow.id.desc())
                        .limit(1)
                    )
                    .mappings()
                    .first()
                )
                if assignment is not None:
                    assignment_id = int(assignment["id"])
                    if assignment["status"] == "reopened":
                        return "task_reopened", None, assignment_id
                    if assignment["status"] != "submitted":
                        return "task_open", None, assignment_id
                    if (
                        assignment["last_submission_id"] is not None
                        and assignment["last_submission_id"] != sid
                    ):
                        return "not_latest", None, assignment_id
            # Also ensure no newer live submission exists for the exact same origin_key.
            newer_rev = conn.execute(
                select(SubmissionRow.submission_id).where(
                    SubmissionRow.project_id == pid,
                    SubmissionRow.origin_key == submission_row["origin_key"],
                    SubmissionRow.draft_revision > submission.draft_revision,
                    live_submission(),
                )
            ).first()
            if newer_rev is not None:
                return "not_latest", None, assignment_id

        # Check if any open consolidation (or other open round) currently consumes this submission.
        open_downstream = (
            conn.execute(
                select(WorkRoundRow.kind)
                .join(
                    RoundInputRow,
                    (RoundInputRow.project_id == WorkRoundRow.project_id)
                    & (RoundInputRow.round_id == WorkRoundRow.round_id),
                )
                .join(
                    WorkRoundStateRow,
                    WorkRoundStateRow.round_id == WorkRoundRow.round_id,
                )
                .join(AssignmentRow, AssignmentRow.id == WorkRoundRow.assignment_id)
                .where(
                    RoundInputRow.project_id == pid,
                    RoundInputRow.source_submission_id == sid,
                    WorkRoundStateRow.state == "editable",
                    AssignmentRow.revoked_at.is_(None),
                    AssignmentRow.status != "submitted",
                )
            )
            .scalars()
            .all()
        )
        if open_downstream:
            if "consolidation" in open_downstream:
                return "consolidation_open", round_id, assignment_id
            return "downstream_round_open", round_id, assignment_id

        return None, round_id, assignment_id

    @staticmethod
    def _evaluate(
        document: Document,
        profile: TaskProfile,
        defaults: Mapping[str, Mapping[str, str]],
        rules: ProjectRules,
        submission: Submission,
        normalized_ops: list[dict[str, Any]],
        *,
        allow_partial_words: bool,
    ) -> tuple[
        list[dict[str, Any]],
        list[dict[str, Any]],
        list[AnnotationSnapshot],
        list[EvidenceSnapshot],
        list[Any],
        list[Any],
        bool,
    ]:
        """Apply operations sequentially in memory and run all validation checks."""
        text = document.text
        current_snapshots = _current_snapshots(submission)
        orig_order = list(
            dict.fromkeys(snap.annotation.annotation_id for snap in current_snapshots)
        )
        orig_by_id: dict[str, AnnotationSnapshot] = {
            snap.annotation.annotation_id: snap for snap in current_snapshots
        }
        working_order = list(orig_order)
        working_by_id: dict[str, AnnotationSnapshot] = dict(orig_by_id)

        # Confirmed/uncertain decision targets cannot be deleted by
        # remove_duplicate. By annotation id: a corrected copy (set_span,
        # link_modifier, in this or an earlier correction) keeps the id under
        # a new version and is still the decision's result; removing it would
        # bring the uncorrected proposal back in the export.
        protected_ids: set[str] = {
            d.target.annotation_id
            for d in submission.decisions
            if d.outcome in ("confirmed", "uncertain")
        }
        uncertain_ids: set[str] = set()
        for d in submission.decisions:
            if d.outcome == "uncertain":
                uncertain_ids.add(d.target.annotation_id)
                if d.replacement is not None:
                    uncertain_ids.add(d.replacement.annotation_id)

        op_violations: list[dict[str, Any]] = []
        bounds_violations: list[dict[str, Any]] = []
        contiguous_violations: list[dict[str, Any]] = []
        word_boundary_violations: list[dict[str, Any]] = []
        modifier_overlap_violations: list[dict[str, Any]] = []
        moved_span_violations: list[dict[str, Any]] = []

        span_edited: dict[str, str] = {}  # annotation_id -> resulting evidence_id
        evidence_copied_ids: set[str] = set()
        modifiers_edited: dict[str, set[str]] = {}  # annotation_id -> set[term_id]
        removed_duplicates: dict[str, str] = {}  # removed_id -> kept_id

        used_evidence_ids: set[str] = {
            ev.mention.evidence_id
            for snap in submission.snapshots
            for ev in snap.evidence
        }

        for index, op in enumerate(normalized_ops):
            kind = op["op"]
            aid = op["annotation_id"]
            current = working_by_id.get(aid)
            if current is None:
                valid_ids = list(working_order)
                op_violations.append(
                    {
                        "index": index,
                        "op": kind,
                        "annotation_id": aid,
                        "code": "annotation_not_found",
                        "valid_annotation_ids": valid_ids,
                        "message": (
                            f"Annotation '{aid}' was not found in the submission."
                            " Its annotations are: "
                            + (", ".join(valid_ids) if valid_ids else "none")
                            + "."
                        ),
                    }
                )
                continue

            if kind == "set_span":
                segs, seg_issues = _validate_raw_segments(text, op["segments"])
                if seg_issues or segs is None:
                    for issue in seg_issues:
                        bounds_violations.append(
                            {
                                "index": index,
                                "op": kind,
                                "annotation_id": aid,
                                **issue,
                            }
                        )
                    continue
                if not current.evidence:
                    op_violations.append(
                        {
                            "index": index,
                            "op": kind,
                            "annotation_id": aid,
                            "code": "spanless_annotation",
                            "message": f"Annotation '{aid}' has no mention span to edit.",
                        }
                    )
                    continue
                target_ev_id = op.get("evidence_id")
                if target_ev_id is None:
                    if len(current.evidence) > 1:
                        op_violations.append(
                            {
                                "index": index,
                                "op": kind,
                                "annotation_id": aid,
                                "code": "ambiguous_evidence",
                                "message": f"Annotation '{aid}' has multiple mentions; specify evidence_id.",
                            }
                        )
                        continue
                    target_ev = current.evidence[0]
                else:
                    matched_ev = [
                        e
                        for e in current.evidence
                        if e.mention.evidence_id == target_ev_id
                    ]
                    if not matched_ev:
                        op_violations.append(
                            {
                                "index": index,
                                "op": kind,
                                "annotation_id": aid,
                                "evidence_id": target_ev_id,
                                "code": "evidence_not_found",
                                "message": f"Mention '{target_ev_id}' was not found on annotation '{aid}'.",
                            }
                        )
                        continue
                    target_ev = matched_ev[0]

                # A boundary fix keeps the finding where it is: the new
                # mention overlaps or touches the old one (from its first to
                # its last segment). Moving a finding to another passage
                # changes its content and belongs in a reopened task.
                old_segments = target_ev.mention.segments
                if old_segments:
                    old_start = min(seg.start for seg in old_segments)
                    old_end = max(seg.end for seg in old_segments)
                    if not any(
                        _overlaps_or_touches(seg, old_start, old_end) for seg in segs
                    ):
                        moved_span_violations.append(
                            {
                                "index": index,
                                "op": kind,
                                "annotation_id": aid,
                                "evidence_id": target_ev.mention.evidence_id,
                                "code": "span_moved",
                                "old_span": {"start": old_start, "end": old_end},
                                "segments": _segment_dicts(segs),
                                "message": (
                                    f"The new mention of '{aid}' neither overlaps nor"
                                    f" touches its mention [{old_start}, {old_end})."
                                    " Moving a finding to another passage is not a"
                                    " formal correction: reopen the task instead."
                                ),
                            }
                        )
                        continue

                # Copy-on-write if another remaining annotation shares this evidence_id.
                old_ev_id = target_ev.mention.evidence_id
                shared = any(
                    other_id != aid
                    and any(
                        ref.evidence_id == old_ev_id
                        for ref in other_snap.annotation.evidence_refs
                    )
                    for other_id, other_snap in working_by_id.items()
                )
                if shared:
                    seed = {
                        "source": old_ev_id,
                        "annotation_id": aid,
                        "segments": _segment_dicts(segs),
                    }
                    candidate = f"ev-{canonical_hash(seed)[:12]}"
                    counter = 1
                    while candidate in used_evidence_ids:
                        candidate = f"ev-{canonical_hash({**seed, 'n': counter})[:12]}"
                        counter += 1
                    new_ev_id = candidate
                    used_evidence_ids.add(new_ev_id)
                    evidence_copied_ids.add(aid)
                else:
                    new_ev_id = old_ev_id

                new_mention = EvidenceMention(
                    evidence_id=new_ev_id,
                    segments=segs,
                    cue_segments=list(target_ev.mention.cue_segments),
                )
                new_ev_snap = EvidenceSnapshot.create(new_mention, document)
                new_evidence_list = [
                    new_ev_snap
                    if (
                        ev.mention.evidence_id == target_ev.mention.evidence_id
                        and ev.version == target_ev.version
                    )
                    else ev
                    for ev in current.evidence
                ]
                new_refs = [
                    EvidenceRef(evidence_id=new_ev_id, version=new_ev_snap.version)
                    if (
                        ref.evidence_id == target_ev.mention.evidence_id
                        and ref.version == target_ev.version
                    )
                    else ref
                    for ref in current.annotation.evidence_refs
                ]
                new_ann = Annotation.model_validate(
                    current.annotation.model_copy(
                        update={"evidence_refs": new_refs}
                    ).model_dump()
                )
                working_by_id[aid] = snapshot(
                    new_ann, new_evidence_list, document, profile
                )
                span_edited[aid] = new_ev_id

            elif kind == "link_modifier":
                segs, seg_issues = _validate_raw_segments(text, op["segments"])
                if seg_issues or segs is None:
                    for issue in seg_issues:
                        bounds_violations.append(
                            {
                                "index": index,
                                "op": kind,
                                "annotation_id": aid,
                                "term_id": op["term_id"],
                                **issue,
                            }
                        )
                    continue
                term_id = op["term_id"]
                existing_mod = next(
                    (m for m in current.annotation.modifiers if m.term_id == term_id),
                    None,
                )
                if existing_mod is None:
                    op_violations.append(
                        {
                            "index": index,
                            "op": kind,
                            "annotation_id": aid,
                            "term_id": term_id,
                            "code": "modifier_not_found",
                            "message": (
                                f"Annotation '{aid}' does not have modifier '{term_id}'."
                                " Adding new modifiers is outside formal editorial correction."
                            ),
                        }
                    )
                    continue
                new_mods = [
                    Modifier(term_id=term_id, segments=segs)
                    if m.term_id == term_id
                    else m
                    for m in current.annotation.modifiers
                ]
                new_ann = Annotation.model_validate(
                    current.annotation.model_copy(
                        update={"modifiers": new_mods}
                    ).model_dump()
                )
                working_by_id[aid] = snapshot(
                    new_ann, list(current.evidence), document, profile
                )
                modifiers_edited.setdefault(aid, set()).add(term_id)

            elif kind == "remove_duplicate":
                if aid in protected_ids:
                    op_violations.append(
                        {
                            "index": index,
                            "op": kind,
                            "annotation_id": aid,
                            "code": "cannot_remove_decision_target",
                            "message": (
                                f"Annotation '{aid}' is a proposal-check decision target;"
                                " remove the other duplicate instead."
                            ),
                        }
                    )
                    continue
                sig = _duplicate_signature(current, defaults, uncertain_ids)
                twin_id = next(
                    (
                        other_id
                        for other_id in working_order
                        if other_id != aid
                        and other_id in working_by_id
                        and _duplicate_signature(
                            working_by_id[other_id], defaults, uncertain_ids
                        )
                        == sig
                    ),
                    None,
                )
                if twin_id is None:
                    op_violations.append(
                        {
                            "index": index,
                            "op": kind,
                            "annotation_id": aid,
                            "code": "not_a_duplicate",
                            "message": (
                                f"Annotation '{aid}' has no remaining exact duplicate in this submission."
                            ),
                        }
                    )
                    continue
                del working_by_id[aid]
                working_order.remove(aid)
                removed_duplicates[aid] = twin_id
                span_edited.pop(aid, None)
                modifiers_edited.pop(aid, None)

        # Resulting-state checks evaluated after all operations in sequence.
        touched_ids = [
            aid
            for aid in working_order
            if aid in span_edited or aid in modifiers_edited
        ]
        for aid in touched_ids:
            snap = working_by_id[aid]
            ann = snap.annotation
            edited_ev_id = span_edited.get(aid)
            if edited_ev_id is not None:
                ev = next(
                    (e for e in snap.evidence if e.mention.evidence_id == edited_ev_id),
                    None,
                )
                if ev is not None:
                    if rules.contiguous_mentions_only and len(ev.mention.segments) > 1:
                        contiguous_violations.append(
                            {
                                "annotation_id": aid,
                                "evidence_id": edited_ev_id,
                                "code": "discontinuous_mention",
                                "message": (
                                    f"Annotation '{aid}' has a discontinuous mention,"
                                    " which this project disallows."
                                ),
                            }
                        )
                    if not allow_partial_words:
                        for seg in ev.mention.segments:
                            if _splits_word(text, seg):
                                word_boundary_violations.append(
                                    {
                                        "annotation_id": aid,
                                        "target": "mention",
                                        "start": seg.start,
                                        "end": seg.end,
                                        "code": "partial_word",
                                        "message": (
                                            f"Mention segment [{seg.start}, {seg.end}) of '{aid}'"
                                            " splits a word; pass allow_partial_words=true if intended."
                                        ),
                                    }
                                )
            for term_id in sorted(modifiers_edited.get(aid, ())):
                mod = next((m for m in ann.modifiers if m.term_id == term_id), None)
                if mod is not None and not allow_partial_words:
                    for seg in mod.segments:
                        if _splits_word(text, seg):
                            word_boundary_violations.append(
                                {
                                    "annotation_id": aid,
                                    "target": "modifier",
                                    "term_id": term_id,
                                    "start": seg.start,
                                    "end": seg.end,
                                    "code": "partial_word",
                                    "message": (
                                        f"Modifier '{term_id}' segment [{seg.start}, {seg.end}) of '{aid}'"
                                        " splits a word; pass allow_partial_words=true if intended."
                                    ),
                                }
                            )
            # Modifier segments must lie completely outside the term's mention segments.
            mention_segments = [
                seg for ev in snap.evidence for seg in ev.mention.segments
            ]
            for mod in ann.modifiers:
                for mseg in mod.segments:
                    for tseg in mention_segments:
                        if _segments_overlap(mseg, tseg):
                            modifier_overlap_violations.append(
                                {
                                    "annotation_id": aid,
                                    "term_id": mod.term_id,
                                    "modifier_segment": {
                                        "start": mseg.start,
                                        "end": mseg.end,
                                    },
                                    "mention_segment": {
                                        "start": tseg.start,
                                        "end": tseg.end,
                                    },
                                    "code": "modifier_overlaps_term_span",
                                    "message": (
                                        f"Modifier '{mod.term_id}' segment [{mseg.start}, {mseg.end})"
                                        f" overlaps mention segment [{tseg.start}, {tseg.end}) of '{aid}'."
                                    ),
                                }
                            )

        checks = [
            {
                "code": "operations_valid",
                "passed": not op_violations,
                "message": (
                    "All operations target existing annotations/modifiers and valid duplicates."
                    if not op_violations
                    else f"{len(op_violations)} operation(s) failed validation."
                ),
                "violations": op_violations,
            },
            {
                "code": "segments_in_bounds",
                "passed": not bounds_violations,
                "message": (
                    "All segments are in bounds, non-overlapping and non-empty."
                    if not bounds_violations
                    else f"{len(bounds_violations)} segment error(s) found."
                ),
                "violations": bounds_violations,
            },
            {
                "code": "contiguous_mentions",
                "passed": not contiguous_violations,
                "message": (
                    "Mention continuity respects the project rule."
                    if not contiguous_violations
                    else f"{len(contiguous_violations)} discontinuous mention(s) violate project rules."
                ),
                "violations": contiguous_violations,
            },
            {
                "code": "word_boundaries",
                "passed": not word_boundary_violations,
                "message": (
                    "Partial words explicitly allowed."
                    if allow_partial_words
                    else (
                        "All edited segments align with word boundaries."
                        if not word_boundary_violations
                        else f"{len(word_boundary_violations)} segment(s) split a word."
                    )
                ),
                "violations": word_boundary_violations,
            },
            {
                "code": "span_stays_in_place",
                "passed": not moved_span_violations,
                "message": (
                    "Every new mention overlaps or touches the mention it replaces."
                    if not moved_span_violations
                    else (
                        f"{len(moved_span_violations)} mention(s) would move to"
                        " another passage; reopen the task to move a finding."
                    )
                ),
                "violations": moved_span_violations,
            },
            {
                "code": "modifier_outside_term_span",
                "passed": not modifier_overlap_violations,
                "message": (
                    "All modifier segments lie outside their annotation's mention span."
                    if not modifier_overlap_violations
                    else f"{len(modifier_overlap_violations)} modifier segment(s) overlap the term span."
                ),
                "violations": modifier_overlap_violations,
            },
        ]

        # Build per-affected-annotation diff
        changes: list[dict[str, Any]] = []
        for aid in orig_order:
            before = orig_by_id[aid]
            if aid in removed_duplicates:
                before_segs = [s for ev in before.evidence for s in ev.mention.segments]
                changes.append(
                    {
                        "annotation_id": aid,
                        "term_id": before.annotation.term_id,
                        "kind": "duplicate_removed",
                        "before_segments": _segment_dicts(before_segs),
                        "after_segments": [],
                        "before_text": _snippet(text, before_segs),
                        "after_text": None,
                        "modifiers": [],
                        "duplicate_of": removed_duplicates[aid],
                        "evidence_copied": False,
                    }
                )
                continue
            after = working_by_id[aid]
            if after.version == before.version:
                continue
            before_segs = [s for ev in before.evidence for s in ev.mention.segments]
            after_segs = [s for ev in after.evidence for s in ev.mention.segments]
            span_changed = _segment_dicts(before_segs) != _segment_dicts(after_segs)
            before_mods = {m.term_id: m.segments for m in before.annotation.modifiers}
            after_mods = {m.term_id: m.segments for m in after.annotation.modifiers}
            mod_diffs: list[dict[str, Any]] = []
            for term_id in sorted(set(before_mods) | set(after_mods)):
                b_segs = before_mods.get(term_id, [])
                a_segs = after_mods.get(term_id, [])
                if _segment_dicts(b_segs) != _segment_dicts(a_segs):
                    mod_diffs.append(
                        {
                            "term_id": term_id,
                            "before_segments": _segment_dicts(b_segs),
                            "after_segments": _segment_dicts(a_segs),
                            "before_text": _snippet(text, b_segs),
                            "after_text": _snippet(text, a_segs),
                        }
                    )
            if span_changed and mod_diffs:
                diff_kind = "span_and_modifier_changed"
            elif span_changed:
                diff_kind = "span_changed"
            else:
                diff_kind = "modifier_linked"
            changes.append(
                {
                    "annotation_id": aid,
                    "term_id": after.annotation.term_id,
                    "kind": diff_kind,
                    "before_segments": _segment_dicts(before_segs),
                    "after_segments": _segment_dicts(after_segs),
                    "before_text": _snippet(text, before_segs),
                    "after_text": _snippet(text, after_segs),
                    "modifiers": mod_diffs,
                    "duplicate_of": None,
                    "evidence_copied": aid in evidence_copied_ids,
                }
            )

        new_snapshots = [working_by_id[aid] for aid in working_order]
        new_evidence_map: dict[tuple[str, str], EvidenceSnapshot] = {
            (ev.mention.evidence_id, ev.version): ev
            for snap in new_snapshots
            for ev in snap.evidence
        }
        new_evidence = list(new_evidence_map.values())

        # Re-point decisions and round_input_resolutions referencing changed/removed snapshots.
        ref_map: dict[tuple[str, str], AnnotationRef] = {}
        for aid, before in orig_by_id.items():
            if aid in removed_duplicates:
                kept = removed_duplicates[aid]
                # Follow transitive removal chains if any.
                while kept in removed_duplicates:
                    kept = removed_duplicates[kept]
                kept_snap = working_by_id[kept]
                ref_map[(aid, before.version)] = AnnotationRef(
                    annotation_id=kept, version=kept_snap.version
                )
            elif working_by_id[aid].version != before.version:
                ref_map[(aid, before.version)] = AnnotationRef(
                    annotation_id=aid, version=working_by_id[aid].version
                )

        updated_decisions = []
        for decision in submission.decisions:
            if decision.replacement is not None:
                key = (decision.replacement.annotation_id, decision.replacement.version)
                if key in ref_map:
                    decision = decision.model_copy(update={"replacement": ref_map[key]})
            updated_decisions.append(decision)

        updated_resolutions = []
        for resolution in submission.round_input_resolutions:
            if resolution.annotation_ref is not None:
                key = (
                    resolution.annotation_ref.annotation_id,
                    resolution.annotation_ref.version,
                )
                if key in ref_map:
                    resolution = resolution.model_copy(
                        update={"annotation_ref": ref_map[key]}
                    )
            updated_resolutions.append(resolution)

        # Compared with the submission's current state: dropping the stale
        # proposal version of a legacy submission alone is no correction.
        changed = [(s.annotation.annotation_id, s.version) for s in new_snapshots] != [
            (s.annotation.annotation_id, s.version) for s in current_snapshots
        ]
        return (
            checks,
            changes,
            new_snapshots,
            new_evidence,
            updated_decisions,
            updated_resolutions,
            changed,
        )

    def _plan(
        self,
        conn: Connection,
        actor: Actor,
        project_key: str,
        document_id: str,
        submission_id: str,
        operations: Sequence[Mapping[str, Any]],
        *,
        allow_partial_words: bool,
        exclusive: bool,
    ) -> _Plan:
        project = self._authorize(conn, actor, project_key, exclusive=exclusive)
        pid = int(project["id"])
        doc_row = (
            conn.execute(
                select(
                    DocumentRow.document_id,
                    DocumentRow.text,
                    DocumentRow.language,
                    DocumentRow.text_sha256,
                    DocumentRow.case_id,
                    DocumentRow.version,
                ).where(
                    DocumentRow.project_id == pid,
                    DocumentRow.document_id == document_id,
                )
            )
            .mappings()
            .one_or_none()
        )
        if doc_row is None:
            raise DomainError("DOCUMENT_NOT_FOUND")

        sub_row = (
            conn.execute(
                select(SubmissionRow).where(
                    SubmissionRow.project_id == pid,
                    SubmissionRow.document_id == document_id,
                    SubmissionRow.submission_id == submission_id,
                )
            )
            .mappings()
            .one_or_none()
        )
        if sub_row is None:
            raise DomainError("VERSION_NOT_FOUND")

        document = Document(
            document_id=doc_row["document_id"],
            text=doc_row["text"],
            language=doc_row["language"],
            text_sha256=doc_row["text_sha256"],
        )
        submission = Submission.model_validate(sub_row["payload"])
        submission_sha256 = state_digest(submission.model_dump(mode="json"))
        profile, defaults = project_profile(conn, pid)
        rules = ProjectRules.of(
            conn.execute(
                select(
                    ProjectRow.contiguous_mentions_only,
                    ProjectRow.allow_spanless_findings,
                    ProjectRow.require_spanless_note,
                    ProjectRow.require_chosen_axes,
                    ProjectRow.creation_defaults,
                    ProjectRow.annotation_policy_revision,
                    ProjectRow.hidden_axis_values,
                ).where(ProjectRow.id == pid)
            ).one()
        )

        availability_reason, round_id, assignment_id = self._availability(
            conn, pid, document_id, sub_row, submission
        )
        normalized_ops = _normalize_operations(operations)

        final_query = select(FinalSelectionRow).where(
            FinalSelectionRow.project_id == pid,
            FinalSelectionRow.case_id == doc_row["case_id"],
            FinalSelectionRow.language == doc_row["language"],
            FinalSelectionRow.submission_id == submission_id,
        )
        if exclusive:
            final_query = final_query.with_for_update()
        final_selection = conn.execute(final_query).mappings().first()

        roots = editorial_correction_roots(conn, pid)
        agreement_root_id = roots.get(submission_id, submission_id)

        (
            checks,
            changes,
            new_snapshots,
            new_evidence,
            updated_decisions,
            updated_resolutions,
            changed,
        ) = self._evaluate(
            document,
            profile,
            defaults,
            rules,
            submission,
            normalized_ops,
            allow_partial_words=allow_partial_words,
        )

        token_payload = {
            "project_key": project_key,
            "document_id": document_id,
            "submission_id": submission_id,
            "submission_sha256": submission_sha256,
            "allow_partial_words": allow_partial_words,
            "operations": normalized_ops,
            "final_revision": (
                int(final_selection["revision"]) if final_selection is not None else 0
            ),
            "availability_reason": availability_reason,
        }
        preview_token = f"sha256:{state_digest(token_payload)}"

        return _Plan(
            project_id=pid,
            project_key=project_key,
            document=document,
            case_id=doc_row["case_id"],
            language=doc_row["language"],
            version=int(doc_row["version"]),
            submission_row=sub_row,
            submission=submission,
            submission_sha256=submission_sha256,
            round_id=round_id,
            assignment_id=assignment_id,
            final_selection=final_selection,
            agreement_root_id=agreement_root_id,
            availability_reason=availability_reason,
            normalized_ops=normalized_ops,
            allow_partial_words=allow_partial_words,
            checks=checks,
            changes=changes,
            new_snapshots=new_snapshots,
            new_evidence=new_evidence,
            updated_decisions=updated_decisions,
            updated_round_input_resolutions=updated_resolutions,
            changed=changed,
            preview_token=preview_token,
            annotations=annotation_targets(submission),
        )

    def preview(
        self,
        actor: Actor,
        project_key: str,
        document_id: str,
        submission_id: str,
        *,
        operations: Sequence[Mapping[str, Any]],
        allow_partial_words: bool = False,
    ) -> dict[str, Any]:
        """Dry run: evaluate preconditions, checks, per-annotation diff and consequences."""
        with self.db.transaction() as conn:
            plan = self._plan(
                conn,
                actor,
                project_key,
                document_id,
                submission_id,
                operations,
                allow_partial_words=allow_partial_words,
                exclusive=False,
            )
            return plan.preview_view()

    def correct(
        self,
        actor: Actor,
        project_key: str,
        document_id: str,
        submission_id: str,
        *,
        operations: Sequence[Mapping[str, Any]],
        reason: str,
        preview_token: str,
        allow_partial_words: bool = False,
    ) -> dict[str, Any]:
        """Confirm and persist the formal editorial correction as a new immutable submission."""
        why = reason.strip()
        if not why:
            raise DomainError(REFUSED, {"reason": "reason_required"})
        with self.db.transaction() as conn:
            plan = self._plan(
                conn,
                actor,
                project_key,
                document_id,
                submission_id,
                operations,
                allow_partial_words=allow_partial_words,
                exclusive=True,
            )
            if preview_token != plan.preview_token:
                raise DomainError("PREVIEW_STALE", {"preview": plan.preview_view()})
            if not plan.available:
                raise DomainError(
                    REFUSED,
                    {"reason": plan.reason, "checks": plan.checks},
                )

            pid = plan.project_id
            prev_sub = plan.submission
            prev_row = plan.submission_row
            local_key = str(prev_row["local_key"])
            now = datetime.now(UTC)

            # Check existing draft row so draft_revision never collides on a later reopen.
            draft_row = (
                conn.execute(
                    select(DraftRow.id, DraftRow.revision).where(
                        DraftRow.project_id == pid,
                        DraftRow.draft_key == local_key,
                    )
                )
                .mappings()
                .first()
            )
            base_revision = max(
                prev_sub.draft_revision,
                int(draft_row["revision"]) if draft_row is not None else 0,
            )
            next_revision = base_revision + 1

            # Persist new content-addressed snapshots.
            Repository._insert_snapshots(
                conn, pid, plan.new_snapshots, plan.new_evidence
            )

            id_content: dict[str, Any] = {
                "key": prev_sub.origin_key.model_dump(),
                "scope": prev_sub.scope.model_dump() if prev_sub.scope else None,
                "targets": prev_sub.targets.model_dump(),
                "draft_revision": next_revision,
                "snapshots": [
                    (s.annotation.annotation_id, s.version) for s in plan.new_snapshots
                ],
                "decisions": [
                    d.model_dump(mode="json") for d in plan.updated_decisions
                ],
                "input_manifest_sha256": prev_sub.input_manifest_sha256,
                "round_input_resolutions": [
                    r.model_dump(mode="json")
                    for r in plan.updated_round_input_resolutions
                ],
                "editorial_correction_of": submission_id,
                "operations": plan.normalized_ops,
            }
            new_submission_id = f"sub-{canonical_hash(id_content)[:16]}"
            new_sub = Submission(
                format_version=prev_sub.format_version,
                input_manifest_sha256=prev_sub.input_manifest_sha256,
                submission_id=new_submission_id,
                origin_key=prev_sub.origin_key,
                scope=prev_sub.scope,
                targets=prev_sub.targets,
                draft_revision=next_revision,
                snapshots=plan.new_snapshots,
                decisions=plan.updated_decisions,
                reanchor_inputs=list(prev_sub.reanchor_inputs),
                reanchor_resolutions=list(prev_sub.reanchor_resolutions),
                round_input_resolutions=plan.updated_round_input_resolutions,
                checked_layer_ids=list(prev_sub.checked_layer_ids),
                document_checked=prev_sub.document_checked,
                # The annotator's submission time stays theirs: the correction
                # time is recorded in submission_editorial_corrections.
                created_at=prev_sub.created_at,
            )

            Repository._insert_submission(
                conn,
                pid,
                new_sub,
                local_key=local_key,
                imported=False,
                last_edit_event_id=None,
                guideline_version=prev_row["guideline_version"],
                proposals_seen=(
                    prev_row["proposals_seen_before"],
                    prev_row["proposals_seen_at"],
                ),
            )

            # Sync the backing mutable draft if present so a future reopen starts
            # from the corrected state and submits at next_revision + 1.
            if draft_row is not None:
                draft_id = int(draft_row["id"])
                conn.execute(
                    update(DraftRow)
                    .where(DraftRow.id == draft_id)
                    .values(
                        revision=next_revision,
                        round_input_resolutions=[
                            r.model_dump(mode="json")
                            for r in plan.updated_round_input_resolutions
                        ],
                        updated_at=now,
                    )
                )
                conn.execute(
                    delete(DraftAnnotationRow).where(
                        DraftAnnotationRow.draft_id == draft_id
                    )
                )
                conn.execute(
                    delete(DraftEvidenceRow).where(
                        DraftEvidenceRow.draft_id == draft_id
                    )
                )
                conn.execute(
                    delete(ReviewDecisionRow).where(
                        ReviewDecisionRow.draft_id == draft_id
                    )
                )
                # As a reopen restores it (#707): a corrected copy of a
                # confirmed or unresolved proposal is the proposal's copy.
                restored = restored_draft_annotations(new_sub)
                restored_evidence = [ev for a in restored for ev in a.evidence]
                Repository._insert_snapshots(conn, pid, restored, restored_evidence)
                Repository._write_draft_content(
                    conn,
                    draft_id,
                    restored,
                    restored_evidence,
                    plan.updated_decisions,
                )

            # Bind to the same round and advance assignment pointers.
            if plan.round_id is not None:
                conn.execute(
                    insert(RoundSubmissionBindingRow).values(
                        project_id=pid,
                        round_id=plan.round_id,
                        submission_id=new_submission_id,
                    )
                )
                conn.execute(
                    update(WorkRoundStateRow)
                    .where(WorkRoundStateRow.round_id == plan.round_id)
                    .values(
                        state="submitted",
                        latest_submission_id=new_submission_id,
                        revision=WorkRoundStateRow.revision + 1,
                    )
                )
            if plan.assignment_id is not None:
                conn.execute(
                    update(AssignmentRow)
                    .where(AssignmentRow.id == plan.assignment_id)
                    .values(
                        last_submission_id=new_submission_id,
                        workflow_revision=AssignmentRow.workflow_revision + 1,
                    )
                )

            correction_id = int(
                conn.execute(
                    insert(SubmissionEditorialCorrectionRow)
                    .values(
                        project_id=pid,
                        submission_id=new_submission_id,
                        previous_submission_id=submission_id,
                        document_id=document_id,
                        reason=why,
                        operations=plan.normalized_ops,
                        corrected_by=actor.user_id,
                        corrected_at=now,
                    )
                    .returning(SubmissionEditorialCorrectionRow.id)
                ).scalar_one()
            )

            # Final result follows the corrected submission and raises an
            # acknowledgeable SELECTED_ANNOTATION_CORRECTED cause.
            final_followed = False
            final_revision: int | None = None
            if plan.final_selection is not None:
                old_final = plan.final_selection
                final_followed = True
                final_revision = int(old_final["revision"]) + 1
                slot = (
                    FinalSelectionRow.project_id == pid,
                    FinalSelectionRow.case_id == plan.case_id,
                    FinalSelectionRow.language == plan.language,
                )
                conn.execute(
                    update(FinalSelectionRow)
                    .where(*slot)
                    .values(
                        submission_id=new_submission_id,
                        revision=final_revision,
                        actor_id=actor.user_id,
                        updated_at=now,
                    )
                )
                final_event = {
                    "case_id": plan.case_id,
                    "language": plan.language,
                    "document_id": document_id,
                    "submission_id": new_submission_id,
                    "previous_submission_id": submission_id,
                    "revision": final_revision,
                    "actor_id": actor.user_id,
                    "acknowledged_cause_ids": list(old_final["acknowledged_cause_ids"]),
                    "selected_at": old_final["selected_at"].isoformat(),
                    "adjudicator_not_annotator": bool(
                        old_final["adjudicator_not_annotator"]
                    ),
                    "via": VIA,
                    "reason": why,
                }
                conn.execute(
                    insert(FinalSelectionEventRow).values(
                        project_id=pid, payload=final_event
                    )
                )
                record_audit(
                    conn,
                    actor,
                    "project.final_selection",
                    target_type="project",
                    target_id=project_key,
                    project_id=pid,
                    details=final_event,
                    at=now,
                )

            audit_details: dict[str, Any] = {
                "via": VIA,
                "document_id": document_id,
                "case_id": plan.case_id,
                "language": plan.language,
                "version": plan.version,
                "previous_submission_id": submission_id,
                "new_submission_id": new_submission_id,
                "correction_id": correction_id,
                "reason": why,
                "operations": plan.normalized_ops,
                "operations_count": len(plan.normalized_ops),
                "allow_partial_words": allow_partial_words,
                "final_selection_followed": final_followed,
            }
            if plan.assignment_id is not None:
                audit_details["assignment_id"] = plan.assignment_id
            if plan.round_id is not None:
                audit_details["round_id"] = plan.round_id
            record_audit(
                conn,
                actor,
                AUDIT_ACTION,
                target_type="submission",
                target_id=new_submission_id,
                project_id=pid,
                details=audit_details,
                at=now,
            )

            return {
                "document_id": document_id,
                "case_id": plan.case_id,
                "language": plan.language,
                "version": plan.version,
                "previous_submission_id": submission_id,
                "submission_id": new_submission_id,
                "correction_id": correction_id,
                "reason": why,
                "corrected_at": now,
                "operations_count": len(plan.normalized_ops),
                "changes": plan.changes,
                "final_selection_followed": final_followed,
                "final_selection_revision": final_revision,
                "agreement_source_submission_id": plan.agreement_root_id,
            }


def editorial_correction_roots(conn: Connection, pid: int) -> dict[str, str]:
    """Corrected submission_id -> root pre-editorial-correction submission_id.

    Follows chains (sub3 -> sub2 -> sub1) so agreement statistics always
    resolve any editorially corrected submission back to the annotator's
    original pre-correction submission.
    """
    edges: dict[str, str] = dict(
        conn.execute(
            select(
                SubmissionEditorialCorrectionRow.submission_id,
                SubmissionEditorialCorrectionRow.previous_submission_id,
            ).where(SubmissionEditorialCorrectionRow.project_id == pid)
        )
        .tuples()
        .all()
    )
    roots: dict[str, str] = {}
    for sid in edges:
        current = sid
        seen: set[str] = set()
        while current in edges and current not in seen:
            seen.add(current)
            current = edges[current]
        if current != sid:
            roots[sid] = current
    return roots


def superseded_by_editorial_correction(conn: Connection, pid: int) -> set[str]:
    """Every submission_id that has been replaced by an editorial correction."""
    return set(
        conn.execute(
            select(SubmissionEditorialCorrectionRow.previous_submission_id).where(
                SubmissionEditorialCorrectionRow.project_id == pid
            )
        ).scalars()
    )


def submission_editorial_corrections(
    conn: Connection,
    pid: int,
    submission_ids: Iterable[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Editorial correction record per corrected submission_id (issue 688)."""
    query = (
        select(
            SubmissionEditorialCorrectionRow.submission_id,
            SubmissionEditorialCorrectionRow.previous_submission_id,
            SubmissionEditorialCorrectionRow.document_id,
            SubmissionEditorialCorrectionRow.reason,
            SubmissionEditorialCorrectionRow.operations,
            SubmissionEditorialCorrectionRow.corrected_by,
            SubmissionEditorialCorrectionRow.corrected_at,
            UserRow.display_name,
            UserRow.pseudonym,
        )
        .outerjoin(UserRow, UserRow.id == SubmissionEditorialCorrectionRow.corrected_by)
        .where(SubmissionEditorialCorrectionRow.project_id == pid)
    )
    if submission_ids is not None:
        wanted = sorted(set(submission_ids))
        if not wanted:
            return {}
        query = query.where(SubmissionEditorialCorrectionRow.submission_id.in_(wanted))
    result: dict[str, dict[str, Any]] = {}
    for row in conn.execute(query).mappings():
        ops = row["operations"] or []
        label = (row["display_name"] or "").strip() or row["pseudonym"]
        result[row["submission_id"]] = {
            "previous_submission_id": row["previous_submission_id"],
            "document_id": row["document_id"],
            "reason": row["reason"],
            "operations": ops,
            "operations_count": len(ops),
            "corrected_by": row["corrected_by"],
            "corrected_by_label": label,
            "corrected_by_pseudonym": row["pseudonym"],
            "corrected_at": row["corrected_at"],
        }
    return result


def annotation_targets(submission: Submission) -> list[dict[str, Any]]:
    """What correction operations can name in ``submission``, without text.

    Per annotation its ID, layer and term, each mention's ``evidence_id`` and
    offsets, and each modifier with its offsets and whether it is linked to
    text. Offsets and IDs are no document text, so a client without content
    access can still pick the annotation to correct.
    """
    return [
        {
            "annotation_id": snap.annotation.annotation_id,
            "layer_id": snap.annotation.layer_id,
            "term_id": snap.annotation.term_id,
            "mentions": [
                {
                    "evidence_id": ev.mention.evidence_id,
                    "segments": _segment_dicts(ev.mention.segments),
                }
                for ev in snap.evidence
            ],
            "modifiers": [
                {
                    "term_id": mod.term_id,
                    "segments": _segment_dicts(mod.segments),
                    "linked": bool(mod.segments),
                }
                for mod in snap.annotation.modifiers
            ],
        }
        for snap in _current_snapshots(submission)
    ]


def editorial_root_times(
    conn: Connection,
    pid: int,
    submission_ids: Iterable[str],
    column: Any = SubmissionRow.recorded_at,
) -> dict[str, tuple[str, Any]]:
    """Each editorially corrected submission among ``submission_ids`` -> the
    annotator's own submission it stands for and that submission's time.

    A corrected copy is the annotator's work: every view shows the time they
    submitted it (``column``, ``recorded_at`` by default), and the correction
    with its own time apart (``submission_editorial_corrections``).
    """
    wanted = set(submission_ids)
    if not wanted:
        return {}
    roots = {
        sid: root
        for sid, root in editorial_correction_roots(conn, pid).items()
        if sid in wanted
    }
    if not roots:
        return {}
    times = dict(
        conn.execute(
            select(SubmissionRow.submission_id, column).where(
                SubmissionRow.project_id == pid,
                SubmissionRow.submission_id.in_(sorted(set(roots.values()))),
            )
        )
        .tuples()
        .all()
    )
    return {sid: (root, times[root]) for sid, root in roots.items() if root in times}
