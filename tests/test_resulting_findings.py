"""The findings a submission results in (#707): a lead's corrected copy of a
confirmed or unresolved proposal (#688, same id, new version) is that
decision's result; the proposal's version next to it (stored before #706)
and a copy left next to a rejected or replaced proposal are none."""

from __future__ import annotations

import hashlib

from t1_fixtures import TEXT, hpo_profile

from ontotator.domain.annotations import (
    ActorRef,
    Annotation,
    AnnotationRef,
    AnnotationSnapshot,
    Provenance,
    snapshot,
)
from ontotator.domain.documents import (
    Document,
    EvidenceMention,
    EvidenceRef,
    EvidenceSnapshot,
    Segment,
)
from ontotator.domain.resulting_findings import (
    resulting_findings,
    resulting_findings_of,
)
from ontotator.domain.review import ReviewDecision, ReviewTargetSet
from ontotator.domain.work_rounds import unresolved_note
from ontotator.domain.workspace import Submission, WorkspaceKey

DOCUMENT = Document(
    document_id="doc-rf",
    text=TEXT,
    language="de",
    text_sha256=hashlib.sha256(TEXT.encode("utf-8")).hexdigest(),
)
WORD = TEXT.index("Krampfanfälle")
WHOLE = (WORD, WORD + len("Krampfanfälle"))
TRIMMED = (WORD, WORD + len("Krampf"))


def _snap(
    annotation_id: str, span: tuple[int, int], *, kind: str = "tool"
) -> AnnotationSnapshot:
    evidence = EvidenceSnapshot.create(
        EvidenceMention(
            evidence_id=f"{annotation_id}-e",
            segments=[Segment(start=span[0], end=span[1])],
        ),
        DOCUMENT,
    )
    annotation = Annotation(
        annotation_id=annotation_id,
        document_id=DOCUMENT.document_id,
        layer_id="hpo",
        type_id="phenotype",
        term_id="HP:0001250",
        axes_values={"assertion": "present"},
        evidence_refs=[
            EvidenceRef(
                evidence_id=evidence.mention.evidence_id, version=evidence.version
            )
        ],
        provenance=Provenance(
            actor=ActorRef(actor_id="tool-x" if kind == "tool" else "anno", kind=kind),  # type: ignore[arg-type]
            method="automatic" if kind == "tool" else "manual",
        ),
    )
    return snapshot(annotation, [evidence], DOCUMENT, hpo_profile())


def _ref(item: AnnotationSnapshot) -> AnnotationRef:
    return AnnotationRef(
        annotation_id=item.annotation.annotation_id, version=item.version
    )


def _decision(
    target: AnnotationSnapshot,
    outcome: str,
    *,
    replacement: AnnotationSnapshot | None = None,
    note: str | None = None,
) -> ReviewDecision:
    return ReviewDecision(
        decision_id=f"d-{target.annotation.annotation_id}-{outcome}",
        target=_ref(target),
        outcome=outcome,  # type: ignore[arg-type]
        replacement=_ref(replacement) if replacement is not None else None,
        note=note,
        reviewer_id="anno",
    )


PROPOSAL = _snap("p1", WHOLE)
COPY = _snap("p1", TRIMMED)  # the lead's correction: same id, new version
OWN = _snap("own-1", WHOLE, kind="human")


def _ids(found) -> list[tuple[str, str]]:
    return [(s.annotation.annotation_id, s.version) for s in found.snapshots]


def test_the_copy_wins_over_the_proposal_version_next_to_it():
    assert COPY.version != PROPOSAL.version
    confirmed = _decision(PROPOSAL, "confirmed")
    found = resulting_findings_of([PROPOSAL, COPY, OWN], [confirmed])
    assert _ids(found) == [("p1", COPY.version), ("own-1", OWN.version)]
    copy, own = found.findings
    assert copy.kept is confirmed and copy.corrected and not copy.unresolved
    assert own.decisions == () and not own.corrected
    assert found.missing == ()
    assert found.corrected_copy(confirmed) == COPY


def test_a_copy_alone_answers_its_decision():
    confirmed = _decision(PROPOSAL, "confirmed")
    found = resulting_findings_of([COPY], [confirmed])
    assert _ids(found) == [("p1", COPY.version)]
    assert found.result_of(confirmed) == COPY
    assert found.findings[0].corrected


def test_an_uncorrected_target_is_its_own_result():
    confirmed = _decision(PROPOSAL, "confirmed")
    found = resulting_findings_of([PROPOSAL], [confirmed])
    assert _ids(found) == [("p1", PROPOSAL.version)]
    assert not found.findings[0].corrected
    assert found.corrected_copy(confirmed) is None


def test_a_decision_without_its_result_is_missing():
    confirmed = _decision(PROPOSAL, "confirmed")
    found = resulting_findings_of([OWN], [confirmed])
    assert found.missing == (confirmed,)
    assert found.result_of(confirmed) is None


def test_a_stray_copy_next_to_a_rejected_proposal_is_no_finding():
    found = resulting_findings_of([COPY, OWN], [_decision(PROPOSAL, "rejected")])
    assert _ids(found) == [("own-1", OWN.version)]


def test_a_stray_copy_next_to_a_replaced_proposal_is_no_finding():
    replacement = _snap("r1", TRIMMED, kind="human")
    changed = _decision(PROPOSAL, "changed", replacement=replacement)
    found = resulting_findings_of([COPY, replacement], [changed])
    assert _ids(found) == [("r1", replacement.version)]
    assert found.findings[0].decisions == (changed,)
    assert not found.findings[0].corrected


def test_a_replacement_that_keeps_the_target_id_survives():
    changed = _decision(PROPOSAL, "changed", replacement=COPY)
    found = resulting_findings_of([COPY], [changed])
    assert _ids(found) == [("p1", COPY.version)]
    assert found.result_of(changed) == COPY
    assert found.corrected_copy(changed) is None


def test_an_uncertain_copy_keeps_its_flag_and_note():
    uncertain = _decision(PROPOSAL, "uncertain", note="Which seizure type?")
    for held in ([COPY], [PROPOSAL, COPY]):
        found = resulting_findings_of(held, [uncertain])
        [item] = found.findings
        assert item.snapshot == COPY
        assert item.unresolved and item.unresolved_note == "Which seizure type?"
        assert item.corrected


def test_outside_review_modes_the_snapshots_stay_as_they_are():
    rejected = _decision(PROPOSAL, "rejected")
    found = resulting_findings_of([PROPOSAL, COPY], [rejected], review_like=False)
    assert _ids(found) == [("p1", PROPOSAL.version), ("p1", COPY.version)]


def test_a_stored_submission_is_read_by_its_mode():
    confirmed = _decision(PROPOSAL, "confirmed")

    def stored(mode: str) -> Submission:
        targets = ReviewTargetSet.create([_ref(PROPOSAL)])
        return Submission(
            submission_id=f"s-{mode}",
            origin_key=WorkspaceKey(
                project_key="proj",
                document_id=DOCUMENT.document_id,
                annotator_id="anno",
                mode=mode,  # type: ignore[arg-type]
                target_set_id=targets.target_set_id,
            ),
            targets=targets,
            draft_revision=1,
            snapshots=[PROPOSAL, COPY],
            decisions=[confirmed],
            created_at="2026-12-03T10:00:00Z",
        )

    assert _ids(resulting_findings(stored("proposal_check"))) == [("p1", COPY.version)]
    assert len(resulting_findings(stored("independent")).findings) == 2


def test_a_round_input_from_an_uncertain_copy_keeps_the_note():
    """Round inputs and their reads (``unresolved_note``) match the
    Unresolved decision by annotation id, so the corrected copy's input
    keeps the note (#707)."""
    uncertain = _decision(PROPOSAL, "uncertain", note="Which seizure type?")
    decisions = [uncertain.model_dump(mode="json")]
    source = {"annotation_id": "p1", "version": COPY.version}
    assert unresolved_note(source, decisions) == "Which seizure type?"
    assert unresolved_note({"annotation_id": "p2", "version": "x"}, decisions) is None


def test_a_copy_left_next_to_a_rejected_or_replaced_proposal_is_not_restored():
    """#707: a submission stored before #706 may keep a lead's corrected copy
    next to a proposal that the reopened task then rejected or replaced. A
    reopened draft and the editorial correction leave it out; a replacement
    and the annotator's own findings stay."""
    from ontotator.application.annotation_editorial_corrections import (
        _current_snapshots,
    )
    from ontotator.storage.repository import restored_draft_annotations

    replacement = _snap("own-2", TRIMMED, kind="human")
    for outcome, extra in (("rejected", []), ("changed", [replacement])):
        decision = _decision(
            PROPOSAL,
            outcome,
            replacement=replacement if outcome == "changed" else None,
        )
        targets = ReviewTargetSet.create([_ref(PROPOSAL)])
        submission = Submission(
            submission_id=f"s-{outcome}",
            origin_key=WorkspaceKey(
                project_key="proj",
                document_id=DOCUMENT.document_id,
                annotator_id="anno",
                mode="proposal_check",
                target_set_id=targets.target_set_id,
            ),
            targets=targets,
            draft_revision=1,
            snapshots=[COPY, OWN, *extra],
            decisions=[decision],
            created_at="2026-12-03T10:00:00Z",
        )
        expected = [OWN.annotation.annotation_id] + [
            s.annotation.annotation_id for s in extra
        ]
        restored = [
            s.annotation.annotation_id for s in restored_draft_annotations(submission)
        ]
        current = [s.annotation.annotation_id for s in _current_snapshots(submission)]
        assert restored == expected, outcome
        assert current == expected, outcome
