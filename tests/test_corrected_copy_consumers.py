"""Readers of stored submissions after a lead's correction of a confirmed or
unresolved machine proposal (#688, #707): the final panel's agreement, its
findings (``findings_of``) and the text-change carry read the corrected copy
as the decision's result, also in submissions stored before #706 that hold
the proposal's version next to the copy."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select, update
from test_final_panel_api import panel, span_of, submit_findings
from work_plan_support import assign, doc, plan_env

from ontotator.application.document_row_panel import findings_of
from ontotator.domain.annotations import (
    ActorRef,
    Annotation,
    AnnotationRef,
    AnnotationSnapshot,
    Provenance,
    snapshot,
)
from ontotator.domain.documents import (
    EvidenceMention,
    EvidenceRef,
    EvidenceSnapshot,
    Segment,
)
from ontotator.domain.review import ReviewDecision, ReviewTargetSet
from ontotator.domain.workspace import Submission, WorkspaceKey
from ontotator.storage.repository import _key_str
from ontotator.storage.tables import AssignmentRow, UserRow

SEIZURE = "HP:0001250"


@pytest.fixture
def env(tmp_path):
    return plan_env(tmp_path)


def _snap(env: Any, document_id: str, aid: str, span: tuple[int, int]) -> Any:
    repo = env.app.state.repo
    document = repo.get_document("proj", document_id)
    evidence = EvidenceSnapshot.create(
        EvidenceMention(
            evidence_id=f"ev-{aid}", segments=[Segment(start=span[0], end=span[1])]
        ),
        document,
    )
    annotation = Annotation(
        annotation_id=aid,
        document_id=document_id,
        layer_id="hpo",
        type_id="phenotype",
        term_id=SEIZURE,
        axes_values={"assertion": "present", "experiencer": "patient"},
        evidence_refs=[
            EvidenceRef(
                evidence_id=evidence.mention.evidence_id, version=evidence.version
            )
        ],
        provenance=Provenance(
            actor=ActorRef(actor_id="tool-x", kind="tool"), method="automatic"
        ),
    )
    return snapshot(annotation, [evidence], document, repo.get_task_profile("proj"))


def _legacy_check(
    env: Any,
    assignment_id: int,
    sid: str,
    snapshots: list[AnnotationSnapshot],
    decisions: list[tuple[AnnotationSnapshot, str, str | None]],
) -> Submission:
    """Store a proposal check as it was stored before #706 (no submit path)."""
    repo = env.app.state.repo
    with env.db.transaction() as conn:
        row = conn.execute(
            select(AssignmentRow.document_id, UserRow.pseudonym)
            .join(UserRow, UserRow.id == AssignmentRow.user_id)
            .where(AssignmentRow.id == assignment_id)
        ).one()
    refs = [
        AnnotationRef(annotation_id=t.annotation.annotation_id, version=t.version)
        for t, _, _ in decisions
    ]
    targets = ReviewTargetSet.create(refs)
    key = WorkspaceKey(
        project_key="proj",
        document_id=row.document_id,
        annotator_id=row.pseudonym,
        mode="proposal_check",
        target_set_id=targets.target_set_id,
    )
    record = Submission(
        submission_id=sid,
        origin_key=key,
        targets=targets,
        draft_revision=1,
        snapshots=snapshots,
        decisions=[
            ReviewDecision(
                decision_id=f"{sid}-{n}",
                target=ref,
                outcome=outcome,  # type: ignore[arg-type]
                note=note,
                reviewer_id=row.pseudonym,
            )
            for n, (ref, (_, outcome, note)) in enumerate(
                zip(refs, decisions, strict=True)
            )
        ],
        created_at="2026-12-03T10:00:00Z",
    )
    with env.db.transaction() as conn:
        repo._insert_submission(
            conn, env.pid, record, local_key=_key_str(key), imported=False
        )
        conn.execute(
            update(AssignmentRow)
            .where(AssignmentRow.id == assignment_id)
            .values(status="submitted", last_submission_id=sid)
        )
    return record


def test_agreement_counts_a_legacy_corrected_proposal_once(env):
    """s1 confirmed proposal p1, a lead trimmed its span, and the reopened
    task stored both versions (before #706). The final panel compares the
    copy only: one finding, matching s2's finding on the trimmed span."""
    target = doc("c1", "en")
    whole = span_of(env, target, "Krampfanfälle")
    trimmed = (whole[0], whole[0] + len("Krampf"))
    proposal = _snap(env, target, "p1", whole)
    copy = _snap(env, target, "p1", trimmed)
    assert copy.version != proposal.version
    _legacy_check(
        env,
        assign(env, target, "anno", "annotate"),
        "s1",
        [proposal, copy],
        [(proposal, "confirmed", None)],
    )
    submit_findings(
        env,
        assign(env, target, "anno2", "annotate"),
        "s2",
        [{"id": "b1", "term": SEIZURE, "span": trimmed, "axes": {}}],
    )
    result = panel(env)
    assert result["agreement"]["total"] == 1, result["agreement"]
    assert result["agreement"]["matching"] == 1
    assert result["agreement"]["detail_differences"] == []
    subs = {s["submission_id"]: s for s in result["submissions"]}
    assert (subs["s1"]["only_here"], subs["s2"]["only_here"]) == (0, 0)


@pytest.mark.parametrize("held", ["copy", "both"])
def test_findings_of_keep_the_unresolved_flag_of_a_corrected_copy(env, held):
    target = doc("c1", "en")
    whole = span_of(env, target, "Krampfanfälle")
    proposal = _snap(env, target, "p1", whole)
    copy = _snap(env, target, "p1", (whole[0], whole[0] + len("Krampf")))
    stray = _snap(env, target, "p2", span_of(env, target, "Neonatalzeit"))
    rejected = _snap(env, target, "p2", span_of(env, target, "Neonatal"))
    record = _legacy_check(
        env,
        assign(env, target, "anno", "annotate"),
        "s1",
        [proposal, copy, stray] if held == "both" else [copy, stray],
        [
            (proposal, "uncertain", "Focal or generalised?"),
            (rejected, "rejected", None),
        ],
    )
    profile = env.app.state.repo.get_task_profile("proj")
    [finding] = findings_of(record, profile)
    assert finding.key == "p1" and finding.spans == ((whole[0], whole[0] + 6),)
    assert finding.unresolved is True
    assert finding.unresolved_note == "Focal or generalised?"
