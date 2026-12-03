"""The findings a submission results in, with the decision each one answers.

In review-like modes (review, proposal check) a confirmed or uncertain
proposal is held as the proposal snapshot itself: the same annotation id and
version as ``ReviewDecision.target``. A lead's editorial correction (#688)
gives the corrected snapshot the same annotation id and a *new* version and
never re-points the decision. Submissions stored before #706 may moreover
hold both versions of one id (the target and the corrected copy), or a
corrected copy next to a proposal the reopened task then rejected or
replaced. The one rule every reader shares (#705, #706, #707):

* a snapshot under the id of a confirmed or uncertain target is that
  decision's result, whatever its version (a corrected copy);
* the target's own version is dropped when the submission also holds a copy;
* a snapshot under the id of a rejected or changed target is no finding,
  unless it is that decision's replacement (a replacement may keep the id);
* a ``changed`` decision's result is its replacement.

Pure: nothing is read or stored. Outside review-like modes the snapshots are
the findings as they are.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from ontotator.domain.annotations import AnnotationSnapshot
from ontotator.domain.review import ReviewDecision
from ontotator.domain.scopes import is_review_like
from ontotator.domain.workspace import Submission

__all__ = [
    "ResultingFinding",
    "ResultingFindings",
    "resulting_findings",
    "resulting_findings_of",
]

KEPT = frozenset({"confirmed", "uncertain"})


@dataclass(frozen=True)
class ResultingFinding:
    """One finding and the decisions whose result it is (none: an own finding)."""

    snapshot: AnnotationSnapshot
    decisions: tuple[ReviewDecision, ...] = ()

    @property
    def annotation_id(self) -> str:
        return self.snapshot.annotation.annotation_id

    @property
    def kept(self) -> ReviewDecision | None:
        """The confirmed or uncertain decision this finding is the result of."""
        return next((d for d in self.decisions if d.outcome in KEPT), None)

    @property
    def corrected(self) -> bool:
        """A corrected copy: the result of a confirmed or uncertain decision
        under a version other than the decision's target."""
        kept = self.kept
        return kept is not None and kept.target.version != self.snapshot.version

    @property
    def unresolved(self) -> bool:
        return any(d.outcome == "uncertain" for d in self.decisions)

    @property
    def unresolved_note(self) -> str | None:
        return next(
            (d.note for d in reversed(self.decisions) if d.outcome == "uncertain"),
            None,
        )


@dataclass(frozen=True)
class ResultingFindings:
    """``findings`` in the order of the submission's snapshots; ``missing``:
    the confirmed or uncertain decisions whose result the submission does
    not hold (a draft, or a submission stored without its targets; the T1
    export adds the proposal for them)."""

    findings: tuple[ResultingFinding, ...]
    missing: tuple[ReviewDecision, ...] = ()

    @property
    def snapshots(self) -> list[AnnotationSnapshot]:
        return [item.snapshot for item in self.findings]

    def result_of(self, decision: ReviewDecision) -> AnnotationSnapshot | None:
        """The finding that answers ``decision`` (None: rejected, or missing)."""
        for item in self.findings:
            if any(d is decision for d in item.decisions):
                return item.snapshot
        return None

    def corrected_copy(self, decision: ReviewDecision) -> AnnotationSnapshot | None:
        """The corrected copy answering a confirmed or uncertain ``decision``."""
        found = self.result_of(decision)
        if (
            found is None
            or decision.outcome not in KEPT
            or found.version == decision.target.version
        ):
            return None
        return found


def resulting_findings_of(
    snapshots: Sequence[AnnotationSnapshot],
    decisions: Iterable[ReviewDecision],
    *,
    review_like: bool = True,
) -> ResultingFindings:
    """The resulting findings of ``snapshots`` under ``decisions`` (module rule)."""
    decided = list(decisions)
    if not review_like:
        # No proposal targets: a decision only flags the exact snapshot.
        by_ref: dict[tuple[str, str], list[ReviewDecision]] = {}
        for decision in decided:
            if decision.outcome in KEPT:
                key = (decision.target.annotation_id, decision.target.version)
                by_ref.setdefault(key, []).append(decision)
        return ResultingFindings(
            tuple(
                ResultingFinding(
                    s, tuple(by_ref.get((s.annotation.annotation_id, s.version), ()))
                )
                for s in snapshots
            )
        )
    kept_targets = {
        (d.target.annotation_id, d.target.version) for d in decided if d.outcome in KEPT
    }
    copy_ids = {
        s.annotation.annotation_id
        for s in snapshots
        if (s.annotation.annotation_id, s.version) not in kept_targets
    }
    replacements = {
        (d.replacement.annotation_id, d.replacement.version)
        for d in decided
        if d.replacement is not None
    }
    dropped_ids = {
        d.target.annotation_id for d in decided if d.outcome in {"rejected", "changed"}
    }
    kept = [
        s
        for s in snapshots
        if (
            (s.annotation.annotation_id, s.version) not in kept_targets
            or s.annotation.annotation_id not in copy_ids
        )
        and (
            s.annotation.annotation_id not in dropped_ids
            or (s.annotation.annotation_id, s.version) in replacements
        )
    ]
    # The last snapshot under an id answers a decision on that id (as the
    # T1 export has always read it).
    position_by_id = {s.annotation.annotation_id: i for i, s in enumerate(kept)}
    position_by_ref = {
        (s.annotation.annotation_id, s.version): i for i, s in enumerate(kept)
    }
    answering: dict[int, list[ReviewDecision]] = {}
    missing: list[ReviewDecision] = []
    for decision in decided:
        if decision.outcome in KEPT:
            position = position_by_id.get(decision.target.annotation_id)
        elif decision.replacement is not None:
            position = position_by_ref.get(
                (decision.replacement.annotation_id, decision.replacement.version)
            )
        else:
            continue  # rejected: no result
        if position is None:
            if decision.outcome in KEPT:
                missing.append(decision)
            continue
        answering.setdefault(position, []).append(decision)
    return ResultingFindings(
        tuple(
            ResultingFinding(s, tuple(answering.get(i, ()))) for i, s in enumerate(kept)
        ),
        tuple(missing),
    )


def resulting_findings(submission: Submission) -> ResultingFindings:
    """``resulting_findings_of`` a stored submission (by its mode)."""
    return resulting_findings_of(
        submission.snapshots,
        submission.decisions,
        review_like=is_review_like(submission.origin_key.mode),
    )
