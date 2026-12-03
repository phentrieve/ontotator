"""A task reopened after a lead's correction of a decided proposal (#707).

A lead's span correction (#688) of a confirmed or unresolved machine proposal
keeps the proposal's annotation id under a new version. Reopening the task
restores that copy as the proposal's adopted copy: one item that carries the
correction, whatever the annotator does with it next.
"""

from __future__ import annotations

import io
import json
import zipfile
from types import SimpleNamespace
from typing import Any

import pytest
from test_proposal_check_export import proposal_env_for_reopen

from ontotator.domain.annotations import AnnotationRef


def _decide(env, workspace: str, revision: int, tag: str, payload: dict) -> int:
    return int(_decided(env, workspace, revision, tag, payload)["revision"])


def _decided(env, workspace: str, revision: int, tag: str, payload: dict) -> dict:
    """The draft after a decision."""
    from proposal_check_support import client

    decided = client(env, "anno").post(
        f"/api/v1/workspaces/{workspace}/decisions",
        json={"mutation_id": tag, "expected_revision": revision, "payload": payload},
    )
    assert decided.status_code == 200, decided.text
    return dict(decided.json())


def _command(env, workspace: str, revision: int, tag: str, payload: dict) -> dict:
    """The draft after an editor command."""
    from proposal_check_support import client

    done = client(env, "anno").post(
        f"/api/v1/workspaces/{workspace}/commands",
        json={"mutation_id": tag, "expected_revision": revision, "payload": payload},
    )
    assert done.status_code == 200, done.text
    return dict(done.json())


def _submit(env, workspace: str, revision: int, tag: str) -> tuple[str, list[dict]]:
    """Submit, acknowledging warnings as the editor does; the id and warnings."""
    from proposal_check_support import client

    payload: dict = {"document_checked": True}
    warnings: list[dict] = []
    for attempt in (tag, f"{tag}-ack"):
        submitted = client(env, "anno").post(
            f"/api/v1/workspaces/{workspace}/submit",
            json={
                "mutation_id": attempt,
                "expected_revision": revision,
                "payload": payload,
            },
        )
        if submitted.json().get("code") != "AXIS_CONFIRMATION_WARNING":
            break
        details = submitted.json()["details"]
        warnings = details["warnings"]
        payload["warning_acknowledgement"] = details["acknowledgement"]
    assert submitted.status_code == 200, submitted.text
    return str(submitted.json()["submission_id"]), warnings


def _first_check(env, task_id: int, first_outcome: str) -> str:
    """Decide the first target with ``first_outcome``, confirm the rest, submit."""
    from proposal_check_support import open_task

    opened = open_task(env, "anno", task_id)
    workspace = opened["workspace_id"]
    revision = opened["view"]["draft"]["revision"]
    for n, target in enumerate(opened["view"]["targets"]["targets"]):
        outcome = first_outcome if n == 0 else "confirmed"
        revision = _decide(
            env,
            workspace,
            revision,
            f"c{n}",
            {
                "target": target,
                "outcome": outcome,
                "note": "unsure" if outcome == "uncertain" else None,
            },
        )
    return _submit(env, workspace, revision, "submit-first")[0]


def _correct(env, submission_id: str, annotation_id: str, end: int, tag: str) -> None:
    """The lead trims the span of ``annotation_id`` to end at ``end``."""
    from sqlalchemy import select

    from ontotator.application.annotation_editorial_corrections import (
        AnnotationEditorialCorrectionService,
    )
    from ontotator.auth.audit import Actor
    from ontotator.storage.tables import UserRow

    submission = env.app.state.repo.get_submission(submission_id, "proj")
    (evidence,) = next(
        s.evidence
        for s in submission.snapshots
        if s.annotation.annotation_id == annotation_id
    )
    (segment,) = evidence.mention.segments
    with env.db.transaction() as conn:
        lead_id = conn.execute(
            select(UserRow.id).where(UserRow.username == "leader")
        ).scalar_one()
    lead = Actor.user(int(lead_id), "leader")
    ops = [
        {
            "op": "set_span",
            "annotation_id": annotation_id,
            "segments": [{"start": segment.start, "end": end}],
        }
    ]
    svc = AnnotationEditorialCorrectionService(env.db)
    plan = svc.preview(
        lead, "proj", env.c1, submission_id, operations=ops, allow_partial_words=True
    )
    assert plan["available"] is True, plan
    svc.correct(
        lead,
        "proj",
        env.c1,
        submission_id,
        operations=ops,
        reason=f"Trim the span ({tag})",
        preview_token=plan["preview_token"],
        allow_partial_words=True,
    )


def _reopen(env, task_id: int) -> dict[str, Any]:
    from proposal_check_support import open_task

    from ontotator.assignments.service import AssignmentService
    from ontotator.auth.audit import Actor

    AssignmentService(env.db).reopen(Actor.cli(), task_id, reason="Check again")
    return open_task(env, "anno", task_id)


def _corrected_task(tmp_path, first_outcome: str = "confirmed") -> SimpleNamespace:
    """A proposal check whose first target a lead trimmed, reopened."""
    from proposal_check_support import assign

    env = proposal_env_for_reopen(tmp_path)
    task = assign(env, env.c1, "anno")
    first = _first_check(env, task["id"], first_outcome)
    submission = env.app.state.repo.get_submission(first, "proj")
    target = submission.decisions[0].target
    (evidence,) = next(
        s.evidence
        for s in submission.snapshots
        if s.annotation.annotation_id == target.annotation_id
    )
    (segment,) = evidence.mention.segments
    _correct(env, first, target.annotation_id, segment.end - 1, "first")
    opened = _reopen(env, task["id"])
    return SimpleNamespace(
        env=env,
        task=task,
        target=target,
        segment=segment,
        workspace=opened["workspace_id"],
        revision=opened["view"]["draft"]["revision"],
        draft=opened["view"]["draft"],
    )


def _copies(draft: dict, target: AnnotationRef) -> list[dict]:
    return [
        a
        for a in draft["annotations"]
        if a["annotation"]["annotation_id"] == target.annotation_id
    ]


def _export(env) -> dict[str, Any]:
    """Run the annotations export; the exported annotations by id."""
    from auth_harness import ORIGIN
    from proposal_check_support import BASE

    queued = env.lead.post(f"{BASE}/exports", json={"kind": "t1"}, headers=ORIGIN)
    assert queued.status_code in (200, 202), queued.text
    jobs = env.app.state.jobs
    job_id = queued.json()["job_id"]
    result = jobs.run(jobs.claim(job_id, "reopen-test"), "reopen-test")
    assert result.status == "succeeded", result.error
    downloaded = env.lead.get(f"/api/v1/jobs/{job_id}/download")
    assert downloaded.status_code == 200, downloaded.text
    archive = zipfile.ZipFile(io.BytesIO(downloaded.content))
    exported: dict[str, Any] = {}
    for name in archive.namelist():
        if not name.endswith(".json"):
            continue
        data = json.loads(archive.read(name))
        for found in _annotations_in(data):
            exported.setdefault(found["annotation_id"], []).append(found)
    return exported


def _annotations_in(data: Any) -> list[dict]:
    """Every annotation dictionary of an export file, at any depth."""
    if isinstance(data, list):
        return [a for item in data for a in _annotations_in(item)]
    if not isinstance(data, dict):
        return []
    if "annotation_id" in data and "term_id" in data and "provenance" in data:
        return [data]
    return [a for value in data.values() for a in _annotations_in(value)]


def _assert_trimmed(snapshot, target: AnnotationRef, end: int) -> None:
    assert snapshot.annotation.annotation_id == target.annotation_id
    assert snapshot.version != target.version
    assert snapshot.evidence[0].mention.segments[0].end == end


def _resubmitted(case, revision: int, tag: str = "again"):
    again, warnings = _submit(case.env, case.workspace, revision, tag)
    submission = case.env.app.state.repo.get_submission(again, "proj")
    ids = [s.annotation.annotation_id for s in submission.snapshots]
    assert len(ids) == len(set(ids)), ids
    return again, submission, warnings


@pytest.mark.parametrize("first_outcome", ["confirmed", "uncertain"])
def test_reopen_restores_the_corrected_copy_as_the_proposals_copy(
    tmp_path, first_outcome
):
    case = _corrected_task(tmp_path, first_outcome)
    target = case.target
    (copy,) = _copies(case.draft, target)
    assert copy["version"] != target.version
    assert (
        f"{target.annotation_id}:{target.version}"
        in (copy["annotation"]["provenance"]["source_refs"])
    )
    # Neither a confirmed nor an unresolved proposal comes back as an annotation.
    targets = {
        (t["annotation_id"], t["version"]) for t in case.draft["targets"]["targets"]
    }
    assert not [
        a
        for a in case.draft["annotations"]
        if (a["annotation"]["annotation_id"], a["version"]) in targets
    ]
    (decision,) = [
        d
        for d in case.draft["decisions"]
        if d["target"]["annotation_id"] == target.annotation_id
    ]
    assert decision["outcome"] == first_outcome


def test_keeping_a_corrected_confirmed_copy_submits_it_once_without_axis_warning(
    tmp_path,
):
    case = _corrected_task(tmp_path)
    _, submission, warnings = _resubmitted(case, case.revision)
    (copy,) = [
        s
        for s in submission.snapshots
        if s.annotation.annotation_id == case.target.annotation_id
    ]
    _assert_trimmed(copy, case.target, case.segment.end - 1)
    assert copy.annotation.axes_defaulted, "the defaults stay recorded"
    assert not [
        w for w in warnings if w["annotation_id"] == case.target.annotation_id
    ], warnings
    (decision,) = [d for d in submission.decisions if d.target == case.target]
    assert decision.outcome == "confirmed"
    _export(case.env)


def test_confirming_again_keeps_the_corrected_copy(tmp_path):
    case = _corrected_task(tmp_path)
    revision = _decide(
        case.env,
        case.workspace,
        case.revision,
        "confirm-again",
        {"target": case.target.model_dump(), "outcome": "confirmed", "note": None},
    )
    _, submission, _ = _resubmitted(case, revision)
    (copy,) = [
        s
        for s in submission.snapshots
        if s.annotation.annotation_id == case.target.annotation_id
    ]
    _assert_trimmed(copy, case.target, case.segment.end - 1)


def test_rejecting_a_corrected_proposal_discards_the_copy(tmp_path):
    case = _corrected_task(tmp_path)
    draft = _decided(
        case.env,
        case.workspace,
        case.revision,
        "reject",
        {"target": case.target.model_dump(), "outcome": "rejected", "note": None},
    )
    assert not _copies(draft, case.target)
    revision = draft["revision"]
    _, submission, _ = _resubmitted(case, revision)
    ids = {s.annotation.annotation_id for s in submission.snapshots}
    assert case.target.annotation_id not in ids
    exported = _export(case.env)
    assert case.target.annotation_id not in exported


@pytest.mark.parametrize("replacement", ["new copy", "corrected copy"])
def test_edit_and_replace_of_a_corrected_proposal(tmp_path, replacement):
    """Edit & Replace with a fresh copy, or with the corrected copy itself (the
    editor opens the corrected copy): the replacement is the only finding."""
    case = _corrected_task(tmp_path)
    target = case.target
    start = case.segment.start
    if replacement == "new copy":
        draft = _command(
            case.env,
            case.workspace,
            case.revision,
            "adopt",
            {
                "command": "create_annotation",
                "annotation_id": "ann-replacement",
                "evidence_id": "ev-replacement",
                "layer_id": "hpo",
                "type_id": _type_id(case),
                "term_id": "HP:0001250",
                "axes_values": {
                    "assertion": "present",
                    "experiencer": "patient",
                    "temporality": "current",
                },
                "chosen_axis_ids": ["assertion", "experiencer", "temporality"],
                "segments": [{"start": start, "end": case.segment.end - 2}],
                "source_annotation_id": target.annotation_id,
                "source_version": target.version,
            },
        )
        rep_id = "ann-replacement"
    else:
        rep_id = target.annotation_id
        draft = _command(
            case.env,
            case.workspace,
            case.revision,
            "note",
            {
                "command": "set_annotation_note",
                "annotation_id": rep_id,
                "note": "Checked the trimmed span",
            },
        )
    rep = next(
        a for a in draft["annotations"] if a["annotation"]["annotation_id"] == rep_id
    )
    revision = _decide(
        case.env,
        case.workspace,
        draft["revision"],
        "replace",
        {
            "target": target.model_dump(),
            "outcome": "changed",
            "replacement": {"annotation_id": rep_id, "version": rep["version"]},
            "note": None,
        },
    )
    _, submission, _ = _resubmitted(case, revision)
    ids = [s.annotation.annotation_id for s in submission.snapshots]
    assert rep_id in ids
    if replacement == "new copy":
        assert target.annotation_id not in ids
    else:
        (copy,) = [
            s for s in submission.snapshots if s.annotation.annotation_id == rep_id
        ]
        _assert_trimmed(copy, target, case.segment.end - 1)
        assert copy.annotation.note == "Checked the trimmed span"
    exported = _export(case.env)
    assert rep_id in exported


@pytest.mark.parametrize("first_outcome", ["confirmed", "uncertain"])
def test_an_unresolved_corrected_proposal_keeps_its_flag(tmp_path, first_outcome):
    """Marked unresolved after the reopen, or unresolved from the start (gap 8):
    the corrected copy carries the flag and the note."""
    case = _corrected_task(tmp_path, first_outcome)
    revision = case.revision
    if first_outcome == "confirmed":
        revision = _decide(
            case.env,
            case.workspace,
            revision,
            "unsure",
            {
                "target": case.target.model_dump(),
                "outcome": "uncertain",
                "note": "trimmed, still unsure",
            },
        )
    note = "unsure" if first_outcome == "uncertain" else "trimmed, still unsure"
    _, submission, _ = _resubmitted(case, revision)
    (copy,) = [
        s
        for s in submission.snapshots
        if s.annotation.annotation_id == case.target.annotation_id
    ]
    _assert_trimmed(copy, case.target, case.segment.end - 1)
    (decision,) = [d for d in submission.decisions if d.target == case.target]
    assert (decision.outcome, decision.note) == ("uncertain", note)
    (exported,) = _export(case.env)[case.target.annotation_id]
    assert exported["review_resolution"]["outcome"] == "uncertain"
    assert exported["review_resolution"]["note"] == note


def test_deleting_the_corrected_copy_leaves_the_proposal_open(tmp_path):
    """Deleting the copy discards the correction: the proposal is undecided
    again, so the uncorrected proposal never comes back unnoticed."""
    case = _corrected_task(tmp_path)
    draft = _command(
        case.env,
        case.workspace,
        case.revision,
        "delete",
        {
            "command": "delete_draft_annotation",
            "annotation_id": case.target.annotation_id,
        },
    )
    assert case.target.model_dump() not in [d["target"] for d in draft["decisions"]]
    revision = draft["revision"]
    from proposal_check_support import client

    refused = client(case.env, "anno").post(
        f"/api/v1/workspaces/{case.workspace}/submit",
        json={
            "mutation_id": "submit-open",
            "expected_revision": revision,
            "payload": {"document_checked": True},
        },
    )
    assert refused.status_code >= 400, refused.text
    revision = _decide(
        case.env,
        case.workspace,
        revision,
        "confirm-original",
        {"target": case.target.model_dump(), "outcome": "confirmed", "note": None},
    )
    _, submission, _ = _resubmitted(case, revision)
    (kept,) = [
        s
        for s in submission.snapshots
        if s.annotation.annotation_id == case.target.annotation_id
    ]
    assert kept.version == case.target.version
    _export(case.env)


def test_a_second_correction_after_the_resubmission(tmp_path):
    case = _corrected_task(tmp_path)
    again, _, _ = _resubmitted(case, case.revision)
    _correct(case.env, again, case.target.annotation_id, case.segment.end - 2, "second")
    opened = _reopen(case.env, case.task["id"])
    (copy,) = _copies(opened["view"]["draft"], case.target)
    assert copy["evidence"][0]["mention"]["segments"][0]["end"] == case.segment.end - 2
    case.workspace = opened["workspace_id"]
    _, submission, warnings = _resubmitted(
        case, opened["view"]["draft"]["revision"], "third"
    )
    (snap,) = [
        s
        for s in submission.snapshots
        if s.annotation.annotation_id == case.target.annotation_id
    ]
    _assert_trimmed(snap, case.target, case.segment.end - 2)
    assert not [
        w for w in warnings if w["annotation_id"] == case.target.annotation_id
    ], warnings
    _export(case.env)


def _type_id(case) -> str:
    return next(a["annotation"]["type_id"] for a in _copies(case.draft, case.target))
