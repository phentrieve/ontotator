"""Formal editorial correction of a submitted annotation by a lead (issue 688)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from auth_harness import ORIGIN, logged_in
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError
from test_consolidation_resolve_api import build_round
from test_final_panel_api import SEIZURE, STATUS, finding, span_of, submit_findings
from test_final_tables import final_archive, rows
from work_plan_support import BASE, assign, doc, plan_env, select_final

from ontotator.application.annotation_editorial_corrections import (
    AUDIT_ACTION,
    VIA,
    AnnotationEditorialCorrectionService,
)
from ontotator.assignments.service import AssignmentService
from ontotator.auth.audit import Actor
from ontotator.domain.annotations import (
    ActorRef,
    Annotation,
    AnnotationRef,
    Modifier,
    Provenance,
    snapshot,
)
from ontotator.domain.documents import (
    EvidenceMention,
    EvidenceRef,
    EvidenceSnapshot,
    Segment,
)
from ontotator.domain.errors import AccessDenied, DomainError
from ontotator.domain.review import ReviewDecision, ReviewTargetSet
from ontotator.domain.workspace import Submission, WorkspaceKey
from ontotator.storage.final_tables import FinalSelectionEventRow, FinalSelectionRow
from ontotator.storage.plan_tables import SubmissionEditorialCorrectionRow
from ontotator.storage.repository import _key_str
from ontotator.storage.tables import (
    AssignmentRow,
    AuditEventRow,
    DraftRow,
    ProjectRow,
    UserRow,
)
from ontotator.storage.workflow_tables import (
    RoundSubmissionBindingRow,
    WorkRoundRow,
    WorkRoundStateRow,
)

# Severity modifier in the test ontology (Severe = HP:0012828, or any valid CURIE)
SEVERE = "HP:0012828"


def _lead_actor(env: Any) -> Actor:
    from ontotator.storage.tables import ProjectMembershipRow

    with env.db.transaction() as conn:
        row = conn.execute(
            select(UserRow.id, UserRow.username)
            .join(ProjectMembershipRow, ProjectMembershipRow.user_id == UserRow.id)
            .where(
                ProjectMembershipRow.project_id == env.pid,
                ProjectMembershipRow.role == "lead",
            )
            .limit(1)
        ).one()
    return Actor.user(int(row.id), row.username)


def _annotator_actor(env: Any, username: str = "ana") -> Actor:
    with env.db.transaction() as conn:
        user_id = conn.execute(
            select(UserRow.id).where(UserRow.username == username)
        ).scalar_one()
    return Actor.user(int(user_id), username)


def _submit_custom(
    env: Any,
    assignment_id: int,
    sid: str,
    annotations_spec: list[dict[str, Any]],
    *,
    shared_evidence: dict[str, list[tuple[int, int]]] | None = None,
    mode: str = "independent",
    decisions: list[ReviewDecision] | None = None,
    targets: list[AnnotationRef] | None = None,
) -> tuple[str, list[Any]]:
    """Create a real submitted work round + submission + backing draft."""
    repo = env.app.state.repo
    with env.db.transaction() as conn:
        row = conn.execute(
            select(AssignmentRow.document_id, UserRow.pseudonym)
            .join(UserRow, UserRow.id == AssignmentRow.user_id)
            .where(AssignmentRow.id == assignment_id)
        ).one()
    document = repo.get_document("proj", row.document_id)
    profile = repo.get_task_profile("proj")

    ev_by_id: dict[str, EvidenceSnapshot] = {}
    for ev_id, seg_tuples in (shared_evidence or {}).items():
        mention = EvidenceMention(
            evidence_id=ev_id,
            segments=[Segment(start=s, end=e) for s, e in seg_tuples],
        )
        ev_by_id[ev_id] = EvidenceSnapshot.create(mention, document)

    snaps = []
    all_ev: list[EvidenceSnapshot] = list(ev_by_id.values())
    for item in annotations_spec:
        ev_list: list[EvidenceSnapshot] = []
        if "evidence_id" in item and item["evidence_id"] in ev_by_id:
            ev_list.append(ev_by_id[item["evidence_id"]])
        elif item.get("segments"):
            ev_id = item.get("evidence_id") or f"ev-{item['id']}"
            mention = EvidenceMention(
                evidence_id=ev_id,
                segments=[Segment(start=s, end=e) for s, e in item["segments"]],
            )
            ev_snap = EvidenceSnapshot.create(mention, document)
            ev_list.append(ev_snap)
            all_ev.append(ev_snap)
        axes = {"assertion": "present", "experiencer": "patient"} | item.get("axes", {})
        mods = [
            Modifier(
                term_id=m["term_id"],
                segments=[Segment(start=s, end=e) for s, e in m.get("segments", [])],
            )
            for m in item.get("modifiers", [])
        ]
        ann = Annotation(
            annotation_id=item["id"],
            document_id=row.document_id,
            layer_id="hpo",
            type_id="phenotype",
            term_id=item["term"],
            axes_values=axes,
            note=item.get("note"),
            modifiers=mods,
            evidence_refs=[
                EvidenceRef(evidence_id=e.mention.evidence_id, version=e.version)
                for e in ev_list
            ],
            provenance=Provenance(
                actor=ActorRef(actor_id=row.pseudonym, kind="human"),
                method="manual",
            ),
        )
        snaps.append(snapshot(ann, ev_list, document, profile))

    round_id = f"round-{sid}"
    target_set = ReviewTargetSet.create(targets or [])
    key = WorkspaceKey(
        project_key="proj",
        document_id=row.document_id,
        annotator_id=row.pseudonym,
        mode=mode,  # type: ignore[arg-type]
        target_set_id=target_set.target_set_id,
        format_version="ontotator-workspace-key/v3",
        round_id=round_id,
    )
    key_str = _key_str(key)
    record = Submission(
        format_version="ontotator-submission/v3",
        input_manifest_sha256="0" * 64,
        submission_id=sid,
        origin_key=key,
        targets=target_set,
        draft_revision=1,
        snapshots=snaps,
        decisions=decisions or [],
        checked_layer_ids=["hpo"],
        document_checked=True,
        created_at="2026-10-16T10:00:00Z",
    )
    with env.db.transaction() as conn:
        from sqlalchemy import insert

        repo._insert_snapshots(conn, env.pid, snaps, all_ev)
        conn.execute(
            insert(WorkRoundRow).values(
                round_id=round_id,
                project_id=env.pid,
                assignment_id=assignment_id,
                document_id=row.document_id,
                kind="ordinary",
                mode=mode,
                annotator_id=row.pseudonym,
                input_submission_ids=[],
                workspace_key=key.model_dump(),
                input_manifest_sha256="0" * 64,
                created_at=datetime.now(UTC),
            )
        )
        conn.execute(
            insert(WorkRoundStateRow).values(
                round_id=round_id,
                state="editable",
                latest_submission_id=None,
                revision=1,
            )
        )
        conn.execute(
            update(AssignmentRow)
            .where(AssignmentRow.id == assignment_id)
            .values(active_round_id=round_id)
        )
        draft = repo._open_draft(conn, key, None)
        conn.execute(
            update(DraftRow)
            .where(DraftRow.project_id == env.pid, DraftRow.draft_key == key_str)
            .values(revision=1)
        )
        draft_id = conn.execute(
            select(DraftRow.id).where(
                DraftRow.project_id == env.pid, DraftRow.draft_key == key_str
            )
        ).scalar_one()
        repo._write_draft_content(conn, draft_id, snaps, all_ev, decisions or [])
        repo._insert_submission(
            conn, env.pid, record, local_key=key_str, imported=False
        )
        conn.execute(
            insert(RoundSubmissionBindingRow).values(
                project_id=env.pid,
                round_id=round_id,
                submission_id=sid,
            )
        )
        conn.execute(
            update(WorkRoundStateRow)
            .where(WorkRoundStateRow.round_id == round_id)
            .values(
                state="submitted",
                latest_submission_id=sid,
                revision=2,
            )
        )
        conn.execute(
            update(AssignmentRow)
            .where(AssignmentRow.id == assignment_id)
            .values(
                status="submitted",
                active_round_id=round_id,
                last_submission_id=sid,
                workflow_revision=1,
            )
        )
    assert draft is not None
    return sid, snaps


def test_combined_set_span_and_link_modifier_with_word_boundary_and_overlap_checks(
    tmp_path,
):
    env = plan_env(tmp_path)
    document_id = doc("c1", "en")
    # Text contains "Neonatalzeit" and "Seit 2 Monaten" (or similar German/English clinical text)
    text = env.app.state.repo.get_document("proj", document_id).text
    words = [w for w in text.split() if len(w) >= 4]
    first, second = words[0].strip(".,;:"), words[1].strip(".,;:")
    s1 = text.index(first)
    s2 = text.index(second, s1 + len(first))
    combined = (s1, s2 + len(second))
    first_span = (s1, s1 + len(first))
    second_span = (s2, s2 + len(second))

    aid = assign(env, document_id, "ana", "annotate")
    sid, _ = _submit_custom(
        env,
        aid,
        "sub-mod-1",
        [
            {
                "id": "a1",
                "term": SEIZURE,
                "segments": [combined],
                "modifiers": [{"term_id": SEVERE, "segments": []}],
            }
        ],
    )
    svc = AnnotationEditorialCorrectionService(env.db)
    lead = _lead_actor(env)

    # 1. Non-lead is refused with AccessDenied("NOT_ALLOWED").
    with pytest.raises(AccessDenied) as denied:
        svc.preview(
            _annotator_actor(env, "ana"),
            "proj",
            document_id,
            sid,
            operations=[
                {
                    "op": "set_span",
                    "annotation_id": "a1",
                    "segments": [{"start": second_span[0], "end": second_span[1]}],
                }
            ],
        )
    assert denied.value.code == "NOT_ALLOWED"

    # 2. Linking modifier WITHOUT excluding it from the term span fails modifier_outside_term_span.
    overlap_plan = svc.preview(
        lead,
        "proj",
        document_id,
        sid,
        operations=[
            {
                "op": "link_modifier",
                "annotation_id": "a1",
                "term_id": SEVERE,
                "segments": [{"start": first_span[0], "end": first_span[1]}],
            }
        ],
    )
    assert overlap_plan["available"] is False
    assert overlap_plan["reason"] == "validation_failed"
    overlap_check = next(
        c for c in overlap_plan["checks"] if c["code"] == "modifier_outside_term_span"
    )
    assert overlap_check["passed"] is False

    # 3. Partial word segment is refused unless allow_partial_words=True.
    partial_ops = [
        {
            "op": "set_span",
            "annotation_id": "a1",
            "segments": [{"start": second_span[0] + 1, "end": second_span[1]}],
        }
    ]
    partial_plan = svc.preview(
        lead,
        "proj",
        document_id,
        sid,
        operations=partial_ops,
        allow_partial_words=False,
    )
    assert partial_plan["available"] is False
    wb_check = next(c for c in partial_plan["checks"] if c["code"] == "word_boundaries")
    assert wb_check["passed"] is False
    allowed_partial = svc.preview(
        lead, "proj", document_id, sid, operations=partial_ops, allow_partial_words=True
    )
    assert allowed_partial["available"] is True

    # 4. Adding a modifier term that does not exist on the annotation is refused.
    unknown_mod_plan = svc.preview(
        lead,
        "proj",
        document_id,
        sid,
        operations=[
            {
                "op": "link_modifier",
                "annotation_id": "a1",
                "term_id": "HP:0012825",
                "segments": [{"start": first_span[0], "end": first_span[1]}],
            }
        ],
    )
    assert unknown_mod_plan["available"] is False
    op_check = next(
        c for c in unknown_mod_plan["checks"] if c["code"] == "operations_valid"
    )
    assert op_check["violations"][0]["code"] == "modifier_not_found"

    # 5. Combined link_modifier + set_span (in either order) succeeds!
    ops = [
        {
            "op": "link_modifier",
            "annotation_id": "a1",
            "term_id": SEVERE,
            "segments": [{"start": first_span[0], "end": first_span[1]}],
        },
        {
            "op": "set_span",
            "annotation_id": "a1",
            "segments": [{"start": second_span[0], "end": second_span[1]}],
        },
    ]
    plan = svc.preview(lead, "proj", document_id, sid, operations=ops)
    assert plan["available"] is True
    assert plan["reason"] is None
    assert plan["changes"][0]["kind"] == "span_and_modifier_changed"
    assert plan["changes"][0]["before_text"] == text[combined[0] : combined[1]]
    assert plan["changes"][0]["after_text"] == text[second_span[0] : second_span[1]]
    assert (
        plan["changes"][0]["modifiers"][0]["after_text"]
        == text[first_span[0] : first_span[1]]
    )

    # 6. Stale preview_token is refused with PREVIEW_STALE.
    with pytest.raises(DomainError) as stale:
        svc.correct(
            lead,
            "proj",
            document_id,
            sid,
            operations=ops,
            reason="Fix modifier span",
            preview_token="sha256:" + "f" * 64,
        )
    assert stale.value.code == "PREVIEW_STALE"

    # 7. Confirm with matching preview_token stores a new immutable submission,
    # append-only correction row, audit event, and updates assignment + draft!
    done = svc.correct(
        lead,
        "proj",
        document_id,
        sid,
        operations=ops,
        reason="Exclude modifier word from term span and link modifier",
        preview_token=plan["preview_token"],
    )
    new_sid = done["submission_id"]
    assert new_sid != sid
    assert done["previous_submission_id"] == sid
    assert done["operations_count"] == 2
    assert done["final_selection_followed"] is False

    # Original submission stays readable, new submission has draft_revision == 2.
    orig_sub = env.app.state.repo.get_submission(sid, "proj")
    new_sub = env.app.state.repo.get_submission(new_sid, "proj")
    assert orig_sub is not None and new_sub is not None
    assert new_sub.draft_revision == orig_sub.draft_revision + 1
    assert new_sub.snapshots[0].evidence[0].mention.segments == [
        Segment(start=second_span[0], end=second_span[1])
    ]
    assert new_sub.snapshots[0].annotation.modifiers[0].segments == [
        Segment(start=first_span[0], end=first_span[1])
    ]

    # Audit event and append-only table enforcement.
    with env.db.transaction() as conn:
        audit = (
            conn.execute(
                select(AuditEventRow).where(
                    AuditEventRow.project_id == env.pid,
                    AuditEventRow.action == AUDIT_ACTION,
                )
            )
            .mappings()
            .one()
        )
        assert audit["details"]["via"] == VIA
        assert audit["details"]["previous_submission_id"] == sid
        assert audit["details"]["new_submission_id"] == new_sid
        assert audit["details"]["assignment_id"] == aid

    with pytest.raises(DBAPIError), env.db.transaction() as conn:
        conn.execute(
            delete(SubmissionEditorialCorrectionRow).where(
                SubmissionEditorialCorrectionRow.project_id == env.pid
            )
        )

    # Re-correcting the now-superseded original submission is refused as not_latest.
    superseded = svc.preview(lead, "proj", document_id, sid, operations=ops)
    assert superseded["available"] is False
    assert superseded["reason"] == "not_latest"

    # Work export (t1_export_content) does not double-count original + corrected!
    exported = env.app.state.repo.t1_export_content("proj")
    sids = [s.submission_id for s in exported.submissions]
    assert sids == [new_sid]


def test_copy_on_write_shared_evidence_and_contiguous_rule(tmp_path):
    env = plan_env(tmp_path)
    document_id = doc("c1", "en")
    text = env.app.state.repo.get_document("proj", document_id).text
    words = [w.strip(".,;:") for w in text.split() if len(w.strip(".,;:")) >= 3]
    p0 = text.index(words[0])
    p1 = text.index(words[1], p0 + len(words[0]))
    p2 = text.index(words[2], p1 + len(words[1]))
    shared_span = (p0, p1 + len(words[1]))

    aid = assign(env, document_id, "ana", "annotate")
    sid, _ = _submit_custom(
        env,
        aid,
        "sub-cow-1",
        [
            {"id": "a1", "term": SEIZURE, "evidence_id": "ev-shared"},
            {"id": "a2", "term": STATUS, "evidence_id": "ev-shared"},
        ],
        shared_evidence={"ev-shared": [shared_span]},
    )
    svc = AnnotationEditorialCorrectionService(env.db)
    lead = _lead_actor(env)

    # Enable contiguous_mentions_only and verify discontinuous set_span is rejected.
    with env.db.transaction() as conn:
        conn.execute(
            update(ProjectRow)
            .where(ProjectRow.id == env.pid)
            .values(contiguous_mentions_only=True)
        )
    gap_ops = [
        {
            "op": "set_span",
            "annotation_id": "a1",
            "segments": [
                {"start": p0, "end": p0 + len(words[0])},
                {"start": p2, "end": p2 + len(words[2])},
            ],
        }
    ]
    disallowed = svc.preview(lead, "proj", document_id, sid, operations=gap_ops)
    assert disallowed["available"] is False
    assert any(
        c["code"] == "contiguous_mentions" and not c["passed"]
        for c in disallowed["checks"]
    )

    # Disable contiguous_mentions_only; copy-on-write forks ev-shared for a1 only!
    with env.db.transaction() as conn:
        conn.execute(
            update(ProjectRow)
            .where(ProjectRow.id == env.pid)
            .values(contiguous_mentions_only=False)
        )
    plan = svc.preview(lead, "proj", document_id, sid, operations=gap_ops)
    assert plan["available"] is True
    assert plan["changes"][0]["evidence_copied"] is True
    done = svc.correct(
        lead,
        "proj",
        document_id,
        sid,
        operations=gap_ops,
        reason="Add gap to a1 only",
        preview_token=plan["preview_token"],
    )
    new_sub = env.app.state.repo.get_submission(done["submission_id"], "proj")
    assert new_sub is not None
    by_id = {s.annotation.annotation_id: s for s in new_sub.snapshots}
    assert by_id["a2"].evidence[0].mention.evidence_id == "ev-shared"
    assert by_id["a2"].evidence[0].mention.segments == [
        Segment(start=shared_span[0], end=shared_span[1])
    ]
    assert by_id["a1"].evidence[0].mention.evidence_id != "ev-shared"
    assert len(by_id["a1"].evidence[0].mention.segments) == 2


def test_remove_duplicate_refuses_non_duplicate_and_both_halves(tmp_path):
    env = plan_env(tmp_path)
    document_id = doc("c1", "en")
    span = span_of(env, document_id, "Neonatalzeit")
    aid = assign(env, document_id, "ana", "annotate")
    sid, _ = _submit_custom(
        env,
        aid,
        "sub-dup-1",
        [
            {
                "id": "d1",
                "term": SEIZURE,
                "segments": [span],
                "axes": {"temporality": "current"},
            },
            {
                "id": "d2",
                "term": SEIZURE,
                "segments": [span],
                "axes": {"temporality": "current"},
            },
            {
                "id": "other",
                "term": SEIZURE,
                "segments": [span],
                "axes": {"temporality": "historical"},
            },
        ],
    )
    svc = AnnotationEditorialCorrectionService(env.db)
    lead = _lead_actor(env)

    # Removing a non-duplicate fails.
    bad = svc.preview(
        lead,
        "proj",
        document_id,
        sid,
        operations=[{"op": "remove_duplicate", "annotation_id": "other"}],
    )
    assert bad["available"] is False

    # Removing BOTH halves of a duplicate pair fails on the second op!
    both = svc.preview(
        lead,
        "proj",
        document_id,
        sid,
        operations=[
            {"op": "remove_duplicate", "annotation_id": "d1"},
            {"op": "remove_duplicate", "annotation_id": "d2"},
        ],
    )
    assert both["available"] is False
    op_check = next(c for c in both["checks"] if c["code"] == "operations_valid")
    assert op_check["violations"][0]["code"] == "not_a_duplicate"
    assert op_check["violations"][0]["annotation_id"] == "d2"

    # Removing ONE half succeeds and names the surviving twin.
    one_op = [{"op": "remove_duplicate", "annotation_id": "d2"}]
    plan = svc.preview(lead, "proj", document_id, sid, operations=one_op)
    assert plan["available"] is True
    assert plan["changes"][0]["kind"] == "duplicate_removed"
    assert plan["changes"][0]["duplicate_of"] == "d1"
    done = svc.correct(
        lead,
        "proj",
        document_id,
        sid,
        operations=one_op,
        reason="Remove exact duplicate finding",
        preview_token=plan["preview_token"],
    )
    new_sub = env.app.state.repo.get_submission(done["submission_id"], "proj")
    assert new_sub is not None
    assert [s.annotation.annotation_id for s in new_sub.snapshots] == ["d1", "other"]


def test_preconditions_refuse_open_reopened_revoked_and_consolidation_open(tmp_path):
    ns = build_round(tmp_path)
    env = ns.env
    svc = AnnotationEditorialCorrectionService(env.db)
    lead = _lead_actor(env)
    c1 = doc("c1", "en")
    c2 = doc("c2", "en")

    # Consolidation on c1 is open and consumes one of the submissions on c1.
    from ontotator.storage.workflow_tables import RoundInputRow

    with env.db.transaction() as conn:
        consumed_sid = conn.execute(
            select(RoundInputRow.source_submission_id)
            .where(
                RoundInputRow.project_id == env.pid,
                RoundInputRow.source_submission_id.is_not(None),
            )
            .limit(1)
        ).scalar_one()
    span = span_of(env, c1, "Neonatalzeit")
    sub_a = env.app.state.repo.get_submission(consumed_sid, "proj")
    assert sub_a is not None
    ann_id = sub_a.snapshots[0].annotation.annotation_id
    cons_plan = svc.preview(
        lead,
        "proj",
        c1,
        consumed_sid,
        operations=[
            {
                "op": "set_span",
                "annotation_id": ann_id,
                "segments": [{"start": span[0], "end": span[1]}],
            }
        ],
    )
    assert cons_plan["available"] is False
    assert cons_plan["reason"] == "consolidation_open"

    # Reopened task on c2 is refused with task_reopened.
    aid = assign(env, c2, "ana", "annotate")
    span2 = span_of(env, c2, "Neonatalzeit")
    sid, _ = _submit_custom(
        env,
        aid,
        "sub-pre-1",
        [{"id": "a1", "term": SEIZURE, "segments": [span2]}],
    )
    AssignmentService(env.db).reopen(lead, aid, reason="Check span")
    reopened_plan = svc.preview(
        lead,
        "proj",
        c2,
        sid,
        operations=[
            {
                "op": "set_span",
                "annotation_id": "a1",
                "segments": [{"start": span2[0], "end": span2[1]}],
            }
        ],
    )
    assert reopened_plan["available"] is False
    assert reopened_plan["reason"] == "task_reopened"

    # Open (status='open') task is refused with task_open.
    with env.db.transaction() as conn:
        conn.execute(
            update(AssignmentRow).where(AssignmentRow.id == aid).values(status="open")
        )
    open_plan = svc.preview(
        lead,
        "proj",
        c2,
        sid,
        operations=[
            {
                "op": "set_span",
                "annotation_id": "a1",
                "segments": [{"start": span2[0], "end": span2[1]}],
            }
        ],
    )
    assert open_plan["available"] is False
    assert open_plan["reason"] == "task_open"

    # Revoked task is refused with task_revoked.
    AssignmentService(env.db).revoke(lead, aid, reason="Withdrawn")
    revoked_plan = svc.preview(
        lead,
        "proj",
        c2,
        sid,
        operations=[
            {
                "op": "set_span",
                "annotation_id": "a1",
                "segments": [{"start": span2[0], "end": span2[1]}],
            }
        ],
    )
    assert revoked_plan["available"] is False
    assert revoked_plan["reason"] == "task_revoked"


def test_final_result_follows_agreement_keeps_original_and_histories_show_reason(
    tmp_path,
):
    env = plan_env(tmp_path)
    c2 = doc("c2", "en")
    text = env.app.state.repo.get_document("proj", c2).text
    period = span_of(env, c2, "Neonatalzeit")
    since = span_of(env, c2, "Seit 2")
    # Ana initially marks a wider span that doesn't match Ben's exact mention strictly.
    wider = (
        (period[0], period[1] + 1)
        if period[1] < len(text) and text[period[1]] == "."
        else (since[0], since[1] + 1)
    )

    ana_aid = assign(env, c2, "ana", "annotate")
    ben_aid = assign(env, c2, "ben", "annotate")
    ana_sid, _ = _submit_custom(
        env,
        ana_aid,
        "sub-c2-ana-orig",
        [
            {
                "id": "x1",
                "term": SEIZURE,
                "segments": [wider],
                "axes": {"temporality": "current"},
            }
        ],
    )
    submit_findings(
        env,
        ben_aid,
        "sub-c2-ben-orig",
        [finding("y1", SEIZURE, period, temporality="current")],
    )
    select_final(env, c2, ana_sid)

    # Agreement BEFORE editorial correction.
    before_agreement = env.lead.get(f"{BASE}/agreement").json()
    assert len(before_agreement["pairs"]) == 1
    assert before_agreement["pairs"][0]["submission_a"] == ana_sid
    before_strict = before_agreement["pairs"][0]["mention_strict_f1"]

    # Lead trims Ana's span via HTTP routes (preview + confirm) to match `period` exactly.
    url = f"{BASE}/documents/{c2}/submissions/{ana_sid}/editorial-correction"
    ops = [
        {
            "op": "set_span",
            "annotation_id": "x1",
            "segments": [{"start": period[0], "end": period[1]}],
        }
    ]
    preview_res = env.lead.post(
        f"{url}/preview",
        json={"operations": ops},
        headers=ORIGIN,
    )
    assert preview_res.status_code == 200, preview_res.text
    plan = preview_res.json()
    assert plan["available"] is True
    assert plan["consequences"]["final_selection_follows"] is True
    assert plan["consequences"]["agreement_unchanged"] is True
    assert plan["consequences"]["agreement_source_submission_id"] == ana_sid

    confirm_res = env.lead.post(
        url,
        json={
            "operations": ops,
            "reason": "Trim trailing punctuation",
            "preview_token": plan["preview_token"],
        },
        headers=ORIGIN,
    )
    assert confirm_res.status_code == 200, confirm_res.text
    done = confirm_res.json()
    new_sid = done["submission_id"]
    assert done["final_selection_followed"] is True

    # FinalSelectionRow followed to new_sid, FinalSelectionEventRow recorded via.
    with env.db.transaction() as conn:
        final_row = (
            conn.execute(
                select(FinalSelectionRow).where(
                    FinalSelectionRow.project_id == env.pid,
                    FinalSelectionRow.case_id == "c2",
                    FinalSelectionRow.language == "en",
                )
            )
            .mappings()
            .one()
        )
        assert final_row["submission_id"] == new_sid
        events = (
            conn.execute(
                select(FinalSelectionEventRow.payload)
                .where(FinalSelectionEventRow.project_id == env.pid)
                .order_by(FinalSelectionEventRow.id)
            )
            .scalars()
            .all()
        )
        assert events[-1]["via"] == VIA
        assert events[-1]["submission_id"] == new_sid

    # Preflight raises SELECTED_ANNOTATION_CORRECTED (and NO SELECTED_NEWER_RESULT / SELECTED_RESULT_REVISED).
    preflight = env.lead.post(f"{BASE}/exports/final/preflight", headers=ORIGIN).json()
    codes = [w["code"] for w in preflight["warnings"]]
    assert "SELECTED_ANNOTATION_CORRECTED" in codes
    assert "SELECTED_NEWER_RESULT" not in codes
    assert "SELECTED_RESULT_REVISED" not in codes
    cause_id = next(
        w["cause_id"]
        for w in preflight["warnings"]
        if w["code"] == "SELECTED_ANNOTATION_CORRECTED"
    )
    assert cause_id == f"SELECTED_ANNOTATION_CORRECTED:{new_sid}"

    # Agreement API STILL uses original ana_sid (strict F1 unchanged)!
    after_agreement = env.lead.get(f"{BASE}/agreement").json()
    assert len(after_agreement["pairs"]) == 1
    assert after_agreement["pairs"][0]["submission_a"] == ana_sid
    assert after_agreement["pairs"][0]["mention_strict_f1"] == before_strict

    # Final export archive: findings.csv selected row has the CORRECTED submission,
    # while agreement.csv uses the ORIGINAL submission!
    archive = final_archive(env, "editorial-export-check")
    agreement_rows = rows(archive.read("agreement.csv"))
    assert len(agreement_rows) == 1
    assert agreement_rows[0]["submission_a"] == ana_sid
    finding_rows = rows(archive.read("findings.csv"))
    selected_findings = [r for r in finding_rows if r["row_type"] == "selected"]
    assert len(selected_findings) == 1
    assert selected_findings[0]["submission_id"] == new_sid
    assert selected_findings[0]["mentions"] == f"{period[0]}-{period[1]}"

    # Lead can acknowledge SELECTED_ANNOTATION_CORRECTED by confirming the final selection.
    ack_res = env.lead.put(
        f"{BASE}/final-selections",
        json={
            "document_id": c2,
            "submission_id": new_sid,
            "expected_revision": done["final_selection_revision"],
            "acknowledged_cause_ids": [cause_id],
        },
        headers=ORIGIN,
    )
    assert ack_res.status_code == 200, ack_res.text
    after_ack = env.lead.post(f"{BASE}/exports/final/preflight", headers=ORIGIN).json()
    assert [w["code"] for w in after_ack["warnings"] if w["case_id"] == "c2"] == []

    # Annotator sees editorial correction & reason in My tasks, My submissions, and submission history.
    with logged_in(env.app, "ana") as ana_client:
        my_tasks = ana_client.get("/api/v1/me/tasks").json()
        ana_task = next(t for t in my_tasks if t["assignment_id"] == ana_aid)
        assert ana_task["editorial_correction_reason"] == "Trim trailing punctuation"
        assert ana_task["editorial_corrected_at"] is not None
        assert ana_task["editorial_correction_operations_count"] == 1

        my_subs = ana_client.get(f"/api/v1/assignments/{ana_aid}/submissions").json()
        corrected_entry = next(s for s in my_subs if s["submission_id"] == new_sid)
        assert (
            corrected_entry["editorial_correction"]["reason"]
            == "Trim trailing punctuation"
        )
        assert (
            corrected_entry["editorial_correction"]["previous_submission_id"] == ana_sid
        )

        history = ana_client.get(f"{BASE}/documents/{c2}/submissions").json()
        hist_entry = next(s for s in history if s["submission_id"] == new_sid)
        assert (
            hist_entry["editorial_correction"]["reason"] == "Trim trailing punctuation"
        )
        # Original submission is also still readable!
        orig_detail = ana_client.get(f"{BASE}/documents/{c2}/submissions/{ana_sid}")
        assert orig_detail.status_code == 200

    # Lead sees editorial correction in row submissions and row changes.
    row_subs = env.lead.get(f"{BASE}/document-rows/c2/en/submissions").json()
    lead_sub = next(s for s in row_subs["submissions"] if s["submission_id"] == new_sid)
    assert lead_sub["editorial_correction"]["reason"] == "Trim trailing punctuation"
    assert any(
        c["kind"] == "annotation_corrected"
        and c["reason"] == "Trim trailing punctuation"
        for c in row_subs["changes"]
    )
    # No spurious final_changed from result of Ana to result of Ana!
    assert not any(c["kind"] == "final_changed" for c in row_subs["changes"])


def test_proposal_check_updates_review_decision_replacement(tmp_path):
    env = plan_env(tmp_path)
    c1 = doc("c1", "en")
    text = env.app.state.repo.get_document("proj", c1).text
    words = [w.strip(".,;:") for w in text.split() if len(w.strip(".,;:")) >= 4]
    s1 = text.index(words[0])
    s2 = text.index(words[1], s1 + len(words[0]))
    wide = (s1, s2 + len(words[1]))
    narrow = (s2, s2 + len(words[1]))

    aid = assign(env, c1, "ana", "annotate")
    # First build the snapshot to know its exact version for the ReviewDecision replacement.
    document = env.app.state.repo.get_document("proj", c1)
    profile = env.app.state.repo.get_task_profile("proj")
    with env.db.transaction() as conn:
        pseudonym = conn.execute(
            select(UserRow.pseudonym).where(UserRow.username == "ana")
        ).scalar_one()
    ev = EvidenceSnapshot.create(
        EvidenceMention(
            evidence_id="ev-p1", segments=[Segment(start=wide[0], end=wide[1])]
        ),
        document,
    )
    ann = Annotation(
        annotation_id="p1",
        document_id=c1,
        layer_id="hpo",
        type_id="phenotype",
        term_id=SEIZURE,
        axes_values={"assertion": "present", "experiencer": "patient"},
        evidence_refs=[EvidenceRef(evidence_id="ev-p1", version=ev.version)],
        provenance=Provenance(
            actor=ActorRef(actor_id=pseudonym, kind="human"), method="manual"
        ),
    )
    snap = snapshot(ann, [ev], document, profile)
    target_ref = AnnotationRef(annotation_id="tool-1", version="a" * 64)
    decision = ReviewDecision(
        decision_id="dec-1",
        target=target_ref,
        outcome="changed",
        replacement=AnnotationRef(annotation_id="p1", version=snap.version),
        reviewer_id=pseudonym,
    )
    sid, _ = _submit_custom(
        env,
        aid,
        "sub-pc-1",
        [{"id": "p1", "term": SEIZURE, "segments": [wide], "evidence_id": "ev-p1"}],
        mode="proposal_check",
        decisions=[decision],
        targets=[target_ref],
    )
    svc = AnnotationEditorialCorrectionService(env.db)
    lead = _lead_actor(env)
    ops = [
        {
            "op": "set_span",
            "annotation_id": "p1",
            "segments": [{"start": narrow[0], "end": narrow[1]}],
        }
    ]
    plan = svc.preview(lead, "proj", c1, sid, operations=ops)
    assert plan["available"] is True
    done = svc.correct(
        lead,
        "proj",
        c1,
        sid,
        operations=ops,
        reason="Trim proposal check span",
        preview_token=plan["preview_token"],
    )
    new_sub = env.app.state.repo.get_submission(done["submission_id"], "proj")
    assert new_sub is not None
    new_snap = new_sub.snapshots[0]
    assert new_snap.version != snap.version
    assert new_sub.decisions[0].replacement == AnnotationRef(
        annotation_id="p1", version=new_snap.version
    )


# --- Acceptance follow-ups of 0.18 candidate (main dada6b5c) ----------------- #


def test_choosing_a_corrected_submission_keeps_times_counts_and_exports_it(
    tmp_path,
):
    """Choosing an already corrected submission raises no cause; every view
    keeps the annotator's submission time and names the correction apart;
    My tasks counts the corrections; index.csv names the correction."""
    env = plan_env(tmp_path)
    c2 = doc("c2", "en")
    period = span_of(env, c2, "Neonatalzeit")
    wider = (period[0], period[1] + 1)
    ana_aid = assign(env, c2, "ana", "annotate")
    ana_sid, _ = _submit_custom(
        env,
        ana_aid,
        "sub-c2-ana-times",
        [{"id": "x1", "term": SEIZURE, "segments": [wider]}],
    )
    svc = AnnotationEditorialCorrectionService(env.db)
    lead = _lead_actor(env)

    def correct(sid: str, segment: tuple[int, int], reason: str) -> str:
        ops = [
            {
                "op": "set_span",
                "annotation_id": "x1",
                "segments": [{"start": segment[0], "end": segment[1]}],
            }
        ]
        plan = svc.preview(
            lead, "proj", c2, sid, operations=ops, allow_partial_words=True
        )
        assert plan["available"] is True, plan
        done = svc.correct(
            lead,
            "proj",
            c2,
            sid,
            operations=ops,
            reason=reason,
            preview_token=plan["preview_token"],
            allow_partial_words=True,
        )
        return str(done["submission_id"])

    first = correct(ana_sid, period, "Trim the full stop")
    second = correct(first, (period[0], period[1] - 1), "Trim one more letter")

    # Point 1: the final result chosen after the corrections raises no cause.
    select_final(env, c2, second)
    preflight = env.lead.post(f"{BASE}/exports/final/preflight", headers=ORIGIN).json()
    assert "SELECTED_ANNOTATION_CORRECTED" not in [
        w["code"] for w in preflight["warnings"]
    ]

    with env.db.transaction() as conn:
        from ontotator.storage.tables import SubmissionRow

        times = dict(
            conn.execute(
                select(SubmissionRow.submission_id, SubmissionRow.created_at).where(
                    SubmissionRow.project_id == env.pid
                )
            )
            .tuples()
            .all()
        )
        recorded = dict(
            conn.execute(
                select(SubmissionRow.submission_id, SubmissionRow.recorded_at).where(
                    SubmissionRow.project_id == env.pid
                )
            )
            .tuples()
            .all()
        )
        updated = conn.execute(
            select(AssignmentRow.updated_at).where(AssignmentRow.id == ana_aid)
        ).scalar_one()
    # Point 2: the copies keep the annotator's submission time.
    assert times[first] == times[second] == times[ana_sid]
    assert updated < recorded[second]

    with logged_in(env.app, "ana") as ana_client:
        history = ana_client.get(f"{BASE}/documents/{c2}/submissions").json()
        assert [h["submission_id"] for h in history] == [second, first, ana_sid]
        assert len({h["created_at"] for h in history}) == 1
        assert history[0]["editorial_correction"]["reason"] == "Trim one more letter"
        assert history[2]["editorial_correction"] is None

        refs = ana_client.get(f"{BASE}/documents/{c2}/annotation-versions").json()
        own = [r for r in refs if r["kind"] == "own"]
        assert [r["id"] for r in own] == [second, first, ana_sid]
        assert len({r["created_at"] for r in own}) == 1
        assert own[0]["corrected_at"] is not None
        assert own[2]["corrected_at"] is None

        # Point 6: My tasks counts both corrections and names the last one.
        task = next(
            t
            for t in ana_client.get("/api/v1/me/tasks").json()
            if t["assignment_id"] == ana_aid
        )
        assert task["editorial_correction_count"] == 2
        assert task["editorial_correction_reason"] == "Trim one more letter"

    row_subs = env.lead.get(f"{BASE}/document-rows/c2/en/submissions").json()
    by_id = {s["submission_id"]: s for s in row_subs["submissions"]}
    assert (
        by_id[second]["recorded_at"]
        == by_id[first]["recorded_at"]
        == by_id[ana_sid]["recorded_at"]
    )
    assert [s["submission_id"] for s in row_subs["submissions"]] == [
        ana_sid,
        first,
        second,
    ]
    panel = env.lead.get(f"{BASE}/document-rows/c2/en/final-panel").json()
    chosen = next(s for s in panel["submissions"] if s["submission_id"] == second)
    assert chosen["recorded_at"] == by_id[ana_sid]["recorded_at"]
    assert chosen["editorial_correction"]["reason"] == "Trim one more letter"

    lead_refs = env.lead.get(f"{BASE}/documents/{c2}/annotation-versions").json()
    lead_times = {r["id"]: r for r in lead_refs if r["kind"] == "submission"}
    assert lead_times[second]["created_at"] == lead_times[ana_sid]["created_at"]
    assert lead_times[second]["corrected_at"] is not None

    # Point 2: the final export names the correction; submitted_at stays.
    archive = final_archive(env, "editorial-times-check")
    index = {r["submission_id"]: r for r in rows(archive.read("index.csv"))}
    selected = index[second]
    assert selected["row_type"] == "selected"
    expected = recorded[ana_sid].astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    assert selected["submitted_at"] == expected
    assert selected["corrected_at"]
    assert selected["corrected_by"] == _lead_pseudonym(env)
    assert selected["correction_reason"] == "Trim one more letter"
    readme = archive.read("README.txt").decode("utf-8")
    assert "corrected_at, corrected_by and correction_reason" in readme


def _lead_pseudonym(env: Any) -> str:
    lead = _lead_actor(env)
    with env.db.transaction() as conn:
        return str(
            conn.execute(
                select(UserRow.pseudonym).where(UserRow.id == lead.user_id)
            ).scalar_one()
        )


def test_correction_after_choosing_still_raises_the_cause(tmp_path):
    """The cause stays for a correction made after the final result was chosen."""
    env = plan_env(tmp_path)
    c2 = doc("c2", "en")
    period = span_of(env, c2, "Neonatalzeit")
    ana_aid = assign(env, c2, "ana", "annotate")
    ana_sid, _ = _submit_custom(
        env,
        ana_aid,
        "sub-c2-ana-after",
        [{"id": "x1", "term": SEIZURE, "segments": [(period[0], period[1] + 1)]}],
    )
    select_final(env, c2, ana_sid)
    svc = AnnotationEditorialCorrectionService(env.db)
    lead = _lead_actor(env)
    ops = [
        {
            "op": "set_span",
            "annotation_id": "x1",
            "segments": [{"start": period[0], "end": period[1]}],
        }
    ]
    plan = svc.preview(lead, "proj", c2, ana_sid, operations=ops)
    done = svc.correct(
        lead,
        "proj",
        c2,
        ana_sid,
        operations=ops,
        reason="Trim",
        preview_token=plan["preview_token"],
    )
    preflight = env.lead.post(f"{BASE}/exports/final/preflight", headers=ORIGIN).json()
    assert [
        w["cause_id"]
        for w in preflight["warnings"]
        if w["code"] == "SELECTED_ANNOTATION_CORRECTED"
    ] == [f"SELECTED_ANNOTATION_CORRECTED:{done['submission_id']}"]


def test_dry_run_lists_annotations_refuses_moves_and_names_valid_ids(tmp_path):
    env = plan_env(tmp_path)
    c2 = doc("c2", "en")
    period = span_of(env, c2, "Neonatalzeit")
    since = span_of(env, c2, "Seit 2")
    ana_aid = assign(env, c2, "ana", "annotate")
    ana_sid, _ = _submit_custom(
        env,
        ana_aid,
        "sub-c2-ana-list",
        [
            {
                "id": "x1",
                "term": SEIZURE,
                "segments": [period],
                "modifiers": [{"term_id": SEVERE, "segments": []}],
            }
        ],
    )
    url = f"{BASE}/documents/{c2}/submissions/{ana_sid}/editorial-correction/preview"

    # Without operations: the annotations, no text, nothing to confirm.
    listed = env.lead.post(url, json={}, headers=ORIGIN)
    assert listed.status_code == 200, listed.text
    plan = listed.json()
    assert plan["available"] is False
    assert plan["reason"] == "operations_required"
    assert plan["annotations"] == [
        {
            "annotation_id": "x1",
            "layer_id": "hpo",
            "term_id": SEIZURE,
            "term_label": plan["annotations"][0]["term_label"],
            "mentions": [
                {
                    "evidence_id": "ev-x1",
                    "segments": [{"start": period[0], "end": period[1]}],
                }
            ],
            "modifiers": [
                {
                    "term_id": SEVERE,
                    "term_label": plan["annotations"][0]["modifiers"][0]["term_label"],
                    "segments": [],
                    "linked": False,
                }
            ],
        }
    ]
    assert plan["annotations"][0]["term_label"]

    # Point 7: moving the finding to an unrelated passage is refused.
    moved = env.lead.post(
        url,
        json={
            "operations": [
                {
                    "op": "set_span",
                    "annotation_id": "x1",
                    "segments": [{"start": since[0], "end": since[1]}],
                }
            ]
        },
        headers=ORIGIN,
    ).json()
    assert moved["available"] is False
    check = next(c for c in moved["checks"] if c["code"] == "span_stays_in_place")
    assert check["passed"] is False
    assert check["violations"][0]["code"] == "span_moved"
    assert "reopen the task" in check["violations"][0]["message"]

    # A wrong annotation_id names the valid ones.
    wrong = env.lead.post(
        url,
        json={"operations": [{"op": "remove_duplicate", "annotation_id": "nope"}]},
        headers=ORIGIN,
    ).json()
    violation = next(c for c in wrong["checks"] if c["code"] == "operations_valid")[
        "violations"
    ][0]
    assert violation["code"] == "annotation_not_found"
    assert violation["valid_annotation_ids"] == ["x1"]
    assert "x1" in violation["message"]


# --- #707: corrected copies of confirmed/unresolved proposals ---------------- #


def _two_word_spans(
    env: Any, document_id: str
) -> tuple[tuple[int, int], tuple[int, int]]:
    """A two-word span and its second word, both on word boundaries."""
    text = env.app.state.repo.get_document("proj", document_id).text
    words = [w.strip(".,;:") for w in text.split() if len(w.strip(".,;:")) >= 4]
    s1 = text.index(words[0])
    s2 = text.index(words[1], s1 + len(words[0]))
    return (s1, s2 + len(words[1])), (s2, s2 + len(words[1]))


def _spec_version(env: Any, document_id: str, item: dict[str, Any]) -> str:
    """The snapshot version ``_submit_custom`` gives ``item`` (ana's work)."""
    repo = env.app.state.repo
    document = repo.get_document("proj", document_id)
    with env.db.transaction() as conn:
        pseudonym = conn.execute(
            select(UserRow.pseudonym).where(UserRow.username == "ana")
        ).scalar_one()
    ev = EvidenceSnapshot.create(
        EvidenceMention(
            evidence_id=item.get("evidence_id") or f"ev-{item['id']}",
            segments=[Segment(start=s, end=e) for s, e in item["segments"]],
        ),
        document,
    )
    ann = Annotation(
        annotation_id=item["id"],
        document_id=document_id,
        layer_id="hpo",
        type_id="phenotype",
        term_id=item["term"],
        axes_values={"assertion": "present", "experiencer": "patient"},
        evidence_refs=[
            EvidenceRef(evidence_id=ev.mention.evidence_id, version=ev.version)
        ],
        provenance=Provenance(
            actor=ActorRef(actor_id=pseudonym, kind="human"), method="manual"
        ),
    )
    return snapshot(ann, [ev], document, repo.get_task_profile("proj")).version


def _proposal_check_submission(
    env: Any,
    document_id: str,
    sid: str,
    outcome: str,
    specs: list[dict[str, Any]],
) -> str:
    """Submit ``specs`` in proposal check; the first one is the proposal the
    decision ``outcome`` names (target = its snapshot itself)."""
    target = AnnotationRef(
        annotation_id=specs[0]["id"],
        version=_spec_version(env, document_id, specs[0]),
    )
    decision = ReviewDecision(
        decision_id=f"dec-{sid}",
        target=target,
        outcome=outcome,  # type: ignore[arg-type]
        reviewer_id="R-ana",
    )
    aid = assign(env, document_id, "ana", "annotate")
    _submit_custom(
        env,
        aid,
        sid,
        specs,
        mode="proposal_check",
        decisions=[decision],
        targets=[target],
    )
    return target.version


def _op_violations(plan: dict[str, Any]) -> list[dict[str, Any]]:
    return next(c for c in plan["checks"] if c["code"] == "operations_valid")[
        "violations"
    ]


def test_corrected_copy_of_a_confirmed_proposal_cannot_be_removed(tmp_path):
    """#707 gap 3: after set_span (same request or an earlier correction) the
    confirmed proposal's copy is still the decision's result."""
    env = plan_env(tmp_path)
    c1 = doc("c1", "en")
    wide, narrow = _two_word_spans(env, c1)
    _proposal_check_submission(
        env,
        c1,
        "sub-707-conf",
        "confirmed",
        [
            {"id": "p1", "term": SEIZURE, "segments": [wide]},
            {"id": "d1", "term": SEIZURE, "segments": [narrow]},
        ],
    )
    svc = AnnotationEditorialCorrectionService(env.db)
    lead = _lead_actor(env)
    trim = {
        "op": "set_span",
        "annotation_id": "p1",
        "segments": [{"start": narrow[0], "end": narrow[1]}],
    }
    remove = {"op": "remove_duplicate", "annotation_id": "p1"}

    # One request: trim, then remove the trimmed copy.
    same = svc.preview(lead, "proj", c1, "sub-707-conf", operations=[trim, remove])
    assert same["available"] is False
    assert [v["code"] for v in _op_violations(same)] == [
        "cannot_remove_decision_target"
    ]

    # Two corrections: trim first, then remove the copy.
    plan = svc.preview(lead, "proj", c1, "sub-707-conf", operations=[trim])
    done = svc.correct(
        lead,
        "proj",
        c1,
        "sub-707-conf",
        operations=[trim],
        reason="Trim span",
        preview_token=plan["preview_token"],
    )
    later = svc.preview(lead, "proj", c1, done["submission_id"], operations=[remove])
    assert later["available"] is False
    assert [v["code"] for v in _op_violations(later)] == [
        "cannot_remove_decision_target"
    ]
    # The other half of the pair can still go.
    other = svc.preview(
        lead,
        "proj",
        c1,
        done["submission_id"],
        operations=[{"op": "remove_duplicate", "annotation_id": "d1"}],
    )
    assert other["available"] is True
    assert other["changes"][0]["duplicate_of"] == "p1"


def test_corrected_copy_of_an_unresolved_proposal_stays_unresolved(tmp_path):
    """#707 gap 4: a trimmed unresolved proposal is no duplicate of a resolved
    finding with the same content, in one request or a later correction."""
    env = plan_env(tmp_path)
    c1 = doc("c1", "en")
    wide, narrow = _two_word_spans(env, c1)
    _proposal_check_submission(
        env,
        c1,
        "sub-707-unc",
        "uncertain",
        [
            {"id": "p1", "term": SEIZURE, "segments": [wide]},
            {"id": "d1", "term": SEIZURE, "segments": [narrow]},
        ],
    )
    svc = AnnotationEditorialCorrectionService(env.db)
    lead = _lead_actor(env)
    trim = {
        "op": "set_span",
        "annotation_id": "p1",
        "segments": [{"start": narrow[0], "end": narrow[1]}],
    }
    remove = {"op": "remove_duplicate", "annotation_id": "d1"}

    same = svc.preview(lead, "proj", c1, "sub-707-unc", operations=[trim, remove])
    assert same["available"] is False
    assert [v["code"] for v in _op_violations(same)] == ["not_a_duplicate"]

    plan = svc.preview(lead, "proj", c1, "sub-707-unc", operations=[trim])
    done = svc.correct(
        lead,
        "proj",
        c1,
        "sub-707-unc",
        operations=[trim],
        reason="Trim span",
        preview_token=plan["preview_token"],
    )
    later = svc.preview(lead, "proj", c1, done["submission_id"], operations=[remove])
    assert later["available"] is False
    assert [v["code"] for v in _op_violations(later)] == ["not_a_duplicate"]


def test_legacy_submission_with_both_versions_is_corrected_to_one_per_id(tmp_path):
    """#707 gap 7: a submission stored before #706 holds the confirmed
    proposal's version next to its corrected copy. A further correction lists
    and stores each id once; the copy wins and the decision keeps its target."""
    env = plan_env(tmp_path)
    c1 = doc("c1", "en")
    wide, narrow = _two_word_spans(env, c1)
    copy_spec = {"id": "p1", "term": SEIZURE, "segments": [narrow]}
    target_version = _proposal_check_submission(
        env,
        c1,
        "sub-707-legacy",
        "confirmed",
        [
            {"id": "p1", "term": SEIZURE, "segments": [wide]},
            copy_spec,
            {"id": "x1", "term": STATUS, "segments": [wide]},
        ],
    )
    copy_version = _spec_version(env, c1, copy_spec)
    assert copy_version != target_version
    svc = AnnotationEditorialCorrectionService(env.db)
    lead = _lead_actor(env)
    ops = [
        {
            "op": "set_span",
            "annotation_id": "x1",
            "segments": [{"start": narrow[0], "end": narrow[1]}],
        }
    ]
    plan = svc.preview(lead, "proj", c1, "sub-707-legacy", operations=ops)
    assert plan["available"] is True, plan["checks"]
    assert [a["annotation_id"] for a in plan["annotations"]] == ["p1", "x1"]
    assert plan["annotations"][0]["mentions"][0]["segments"] == [
        {"start": narrow[0], "end": narrow[1]}
    ]
    assert [c["annotation_id"] for c in plan["changes"]] == ["x1"]
    done = svc.correct(
        lead,
        "proj",
        c1,
        "sub-707-legacy",
        operations=ops,
        reason="Trim span",
        preview_token=plan["preview_token"],
    )
    new_sub = env.app.state.repo.get_submission(done["submission_id"], "proj")
    assert new_sub is not None
    assert [s.annotation.annotation_id for s in new_sub.snapshots] == ["p1", "x1"]
    assert new_sub.snapshots[0].version == copy_version
    assert new_sub.decisions[0].target.version == target_version

    # A repeat correction of the corrected copy itself still works.
    widen = [
        {
            "op": "set_span",
            "annotation_id": "p1",
            "segments": [{"start": wide[0], "end": wide[1]}],
        }
    ]
    again = svc.preview(lead, "proj", c1, done["submission_id"], operations=widen)
    assert again["available"] is True, again["checks"]
    assert again["changes"][0]["annotation_id"] == "p1"
