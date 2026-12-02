"""Bulk accept of the only submission for texts without a final result (#687)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
from auth_harness import logged_in
from sqlalchemy import insert, select, update
from test_bulk_final_actions import rows
from test_final_panel_api import submit_findings
from test_final_withdraw_and_accept_agreeing import _audits, _finals, _statements
from work_plan_support import BASE, assign, doc, plan_env, select_final

from ontotator.domain.review import ReviewTargetSet
from ontotator.domain.workspace import Submission, WorkspaceKey
from ontotator.storage.final_tables import (
    ExportSelectionSnapshotRow,
    FinalSelectionEventRow,
)
from ontotator.storage.guideline_tables import (
    GuidelineVersionRow,
    GuidelineWithdrawalRow,
)
from ontotator.storage.repository import _key_str
from ontotator.storage.tables import (
    AssignmentRow,
    ProjectRow,
    UserRow,
)
from ontotator.storage.workflow_tables import ProblemReportRow, ProblemReportStateRow

pytest_plugins = ("test_work_rounds",)

ACCEPT_SINGLE = f"{BASE}/final-selections/accept-single"
UNDO = f"{BASE}/final-selections/bulk-change/undo"


@pytest.fixture
def env(tmp_path):
    return plan_env(tmp_path)


def _submit(
    env: Any,
    case: str,
    user: str,
    sid: str,
    *,
    language: str = "en",
    guideline_version: int | None = None,
) -> int:
    target = doc(case, language)
    aid = assign(env, target, user, "annotate")
    if guideline_version is None:
        submit_findings(env, aid, sid, [])
        return aid
    repo = env.app.state.repo
    with env.db.transaction() as conn:
        pseudonym = conn.execute(
            select(UserRow.pseudonym).where(UserRow.username == user)
        ).scalar_one()
        key = WorkspaceKey(
            project_key="proj",
            document_id=target,
            annotator_id=pseudonym,
            mode="independent",
            target_set_id="targets-0",
        )
        record = Submission(
            submission_id=sid,
            origin_key=key,
            targets=ReviewTargetSet.create([]),
            draft_revision=1,
            snapshots=[],
            decisions=[],
            created_at="2026-10-16T10:00:00Z",
        )
        repo._insert_submission(
            conn,
            env.pid,
            record,
            local_key=_key_str(key),
            imported=False,
            guideline_version=guideline_version,
        )
        conn.execute(
            update(AssignmentRow)
            .where(AssignmentRow.id == aid)
            .values(status="submitted", last_submission_id=sid)
        )
    return aid


def _preview(env: Any, **body: Any) -> dict[str, Any]:
    response = env.lead.post(ACCEPT_SINGLE, json={"preview": True, **body})
    assert response.status_code == 200, response.text
    return dict(response.json())


def _apply(env: Any, **body: Any) -> dict[str, Any]:
    token = _preview(env, **body)["preview_token"]
    response = env.lead.post(ACCEPT_SINGLE, json={"preview_token": token, **body})
    assert response.status_code == 200, response.text
    return dict(response.json())


def _skips(body: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(s["case_id"], s["language"], s["reason"]) for s in body["skipped"]]


def _user_id(env: Any, username: str) -> int:
    with env.db.transaction() as conn:
        return int(
            conn.execute(
                select(UserRow.id).where(UserRow.username == username)
            ).scalar_one()
        )


def _add_guideline(
    env: Any, version: int, *, label: str | None = None, withdrawn: bool = False
) -> None:
    lead_id = _user_id(env, "leader")
    with env.db.transaction() as conn:
        conn.execute(
            insert(GuidelineVersionRow).values(
                project_id=env.pid,
                version=version,
                kind="markdown",
                body_sha256=f"{version:064x}",
                size_bytes=10,
                created_by=lead_id,
                created_by_label="leader",
                label=label,
            )
        )
        if withdrawn:
            conn.execute(
                insert(GuidelineWithdrawalRow).values(
                    project_id=env.pid,
                    version=version,
                    reason="Withdrawn",
                    withdrawn_by=lead_id,
                    withdrawn_by_label="leader",
                )
            )


def _withdraw_guideline(env: Any, version: int) -> None:
    lead_id = _user_id(env, "leader")
    with env.db.transaction() as conn:
        conn.execute(
            insert(GuidelineWithdrawalRow).values(
                project_id=env.pid,
                version=version,
                reason="Withdrawn",
                withdrawn_by=lead_id,
                withdrawn_by_label="leader",
            )
        )


def test_preview_apply_breakdown_and_audit(env):
    _add_guideline(env, 1, label="1.0")
    _submit(env, "c1", "anno", "c1-a", guideline_version=1)
    _withdraw_guideline(env, 1)
    _add_guideline(env, 2, label="2.0")
    _submit(env, "c2", "anno2", "c2-a", guideline_version=2)

    body = _preview(env, rows=rows(("c1", "en"), ("c2", "en"), ("nope", "en")))
    assert body["applied"] is False
    assert body["undo"] is None
    assert (body["texts"], body["accept_count"], body["skipped_count"]) == (2, 2, 0)
    assert body["unknown_rows"] == [{"case_id": "nope", "language": "en"}]
    assert [item["submission_id"] for item in body["accepted"]] == ["c1-a", "c2-a"]
    assert body["current_guideline_version"] == 2
    assert body["current_guideline_label"] == "2.0"

    c1_item, c2_item = body["accepted"]
    assert c1_item["person"]["username"] == "anno"
    assert c1_item["person"]["display_name"] == "Anne Notator"
    assert (
        c1_item["guideline_version"],
        c1_item["guideline_label"],
        c1_item["guideline_withdrawn"],
        c1_item["guideline_outdated"],
    ) == (1, "1.0", True, True)
    assert (
        c2_item["guideline_version"],
        c2_item["guideline_label"],
        c2_item["guideline_withdrawn"],
        c2_item["guideline_outdated"],
    ) == (2, "2.0", False, False)

    assert [(a["person"]["username"], a["count"]) for a in body["by_annotator"]] == [
        ("anno", 1),
        ("anno2", 1),
    ]
    assert body["by_guideline_version"] == [
        {
            "version": 2,
            "label": "2.0",
            "withdrawn": False,
            "outdated": False,
            "count": 1,
        },
        {
            "version": 1,
            "label": "1.0",
            "withdrawn": True,
            "outdated": True,
            "count": 1,
        },
    ]

    # summary_only gives counts and the exact same preview_token.
    short = _preview(
        env,
        rows=rows(("c1", "en"), ("c2", "en"), ("nope", "en")),
        summary_only=True,
    )
    assert short["preview_token"] == body["preview_token"]
    assert (short["accept_count"], short["skipped_count"]) == (2, 0)
    assert (short["accepted"], short["skipped"], short["by_annotator"]) == ([], [], [])
    assert short["unknown_rows"] == [{"case_id": "nope", "language": "en"}]

    # Preview writes nothing.
    assert _finals(env) == {}

    applied = env.lead.post(
        ACCEPT_SINGLE,
        json={
            "rows": rows(("c1", "en"), ("c2", "en"), ("nope", "en")),
            "preview_token": body["preview_token"],
        },
    )
    assert applied.status_code == 200, applied.text
    done = applied.json()
    assert done["applied"] is True
    assert done["accept_count"] == 2
    assert done["undo"] is not None
    expires = datetime.fromisoformat(done["undo"]["expires_at"])
    left = expires - datetime.now(expires.tzinfo)
    assert timedelta(minutes=59) < left <= timedelta(minutes=60)
    assert _finals(env) == {("c1", "en"): ("c1-a", 1), ("c2", "en"): ("c2-a", 1)}

    audits = _audits(env, "project.final_selection")
    assert [(a["case_id"], a["submission_id"], a.get("via")) for a in audits] == [
        ("c1", "c1-a", "bulk_accept_single"),
        ("c2", "c2-a", "bulk_accept_single"),
    ]

    # Applying again with nothing qualifying returns undo=None.
    after = _apply(env, rows=rows(("c1", "en"), ("c2", "en")))
    assert after["applied"] is True
    assert after["accept_count"] == 0
    assert after["undo"] is None
    assert after["skipped_by_reason"] == {"has_final": 2}


def test_skip_reasons_cover_all_blockers(env):
    # c1 en: already final -> has_final
    _submit(env, "c1", "anno", "c1-a")
    select_final(env, doc("c1", "en"), "c1-a")
    # c2 en: two submissions -> several_submissions
    _submit(env, "c2", "anno", "c2-a")
    _submit(env, "c2", "anno2", "c2-b")
    # c1 fr: annotate is off in plan -> not_in_plan
    body = _preview(env, rows=rows(("c1", "en"), ("c2", "en"), ("c1", "fr")))
    assert body["accept_count"] == 0
    assert _skips(body) == [
        ("c1", "en", "has_final"),
        ("c2", "en", "several_submissions"),
        ("c1", "fr", "not_in_plan"),
    ]
    assert body["skipped_by_reason"] == {
        "has_final": 1,
        "not_in_plan": 1,
        "several_submissions": 1,
    }
    assert all(s["message"] for s in body["skipped"])
    assert body["own_results_excluded"] is False


def test_open_work_held_task_lead_pause_nothing_submitted_and_open_report(env):
    # c1 en: nothing submitted yet -> nothing_submitted
    assert _skips(_preview(env, rows=rows(("c1", "en")))) == [
        ("c1", "en", "nothing_submitted")
    ]

    # c1 en: one submitted + one open task -> open_work
    aid1 = _submit(env, "c1", "anno", "c1-a")
    open_aid = assign(env, doc("c1", "en"), "anno2", "annotate")
    assert _skips(_preview(env, rows=rows(("c1", "en")))) == [("c1", "en", "open_work")]

    # Revoke the open task, then hold the submitted one -> still open_work
    with env.db.transaction() as conn:
        conn.execute(
            update(AssignmentRow)
            .where(AssignmentRow.id == open_aid)
            .values(revoked_at=datetime.now().astimezone())
        )
        conn.execute(
            update(AssignmentRow).where(AssignmentRow.id == aid1).values(held=True)
        )
    assert _skips(_preview(env, rows=rows(("c1", "en")))) == [("c1", "en", "open_work")]

    # Unhold, then add an open problem report -> open_report
    with env.db.transaction() as conn:
        conn.execute(
            update(AssignmentRow).where(AssignmentRow.id == aid1).values(held=False)
        )
        conn.execute(
            insert(ProblemReportRow).values(
                report_id="rep-1",
                project_id=env.pid,
                assignment_id=aid1,
                reporter_id=_user_id(env, "anno"),
                reason="Corrupted text",
                created_at=datetime.now().astimezone(),
                kind="problem",
            )
        )
        conn.execute(
            insert(ProblemReportStateRow).values(
                report_id="rep-1",
                state="open",
                revision=1,
            )
        )
    assert _skips(_preview(env, rows=rows(("c1", "en")))) == [
        ("c1", "en", "open_report")
    ]

    # Resolve the report -> now qualifies!
    with env.db.transaction() as conn:
        conn.execute(
            update(ProblemReportStateRow)
            .where(ProblemReportStateRow.report_id == "rep-1")
            .values(state="resolved")
        )
    ready = _preview(env, rows=rows(("c1", "en")))
    assert ready["accept_count"] == 1

    # Pause the text as lead -> skipped with its own reason (acceptance of main dada6b5c)
    paused = env.lead.post(
        f"{BASE}/text-pauses/pause",
        json={"rows": rows(("c1", "en")), "preview": True, "reason": "Checking"},
    )
    assert paused.status_code == 200, paused.text
    env.lead.post(
        f"{BASE}/text-pauses/pause",
        json={
            "rows": rows(("c1", "en")),
            "preview_token": paused.json()["preview_token"],
            "reason": "Checking",
        },
    )
    paused_preview = _preview(env, rows=rows(("c1", "en")))
    assert _skips(paused_preview) == [("c1", "en", "paused_by_lead")]
    assert paused_preview["skipped"][0]["message"] == (
        "Paused by a lead: release the text first."
    )


def test_own_result_is_skipped_when_project_forbids_it(env):
    with env.db.transaction() as conn:
        conn.execute(
            update(ProjectRow)
            .where(ProjectRow.id == env.pid)
            .values(adjudicator_not_annotator=True)
        )
    _submit(env, "c1", "leader", "c1-lead")
    _submit(env, "c2", "anno", "c2-a")
    body = _preview(env, rows=rows(("c1", "en"), ("c2", "en")))
    assert [t["case_id"] for t in body["accepted"]] == ["c2"]
    assert _skips(body) == [("c1", "en", "own_result")]
    # The dialog names the exclusion in its rule (acceptance of main dada6b5c).
    assert body["own_results_excluded"] is True


def test_annotators_filter_by_username_and_pseudonym_and_unknown(env):
    _submit(env, "c1", "anno", "c1-a")
    _submit(env, "c2", "anno2", "c2-a")
    with env.db.transaction() as conn:
        anno2_pseudo = conn.execute(
            select(UserRow.pseudonym).where(UserRow.username == "anno2")
        ).scalar_one()

    # Filter by username
    by_user = _preview(env, case_ids=["c1", "c2"], annotators=["anno", "ghost"])
    assert [t["case_id"] for t in by_user["accepted"]] == ["c1"]
    assert by_user["unknown_annotators"] == ["ghost"]
    assert ("c2", "en", "other_annotator") in _skips(by_user)

    # Filter by pseudonym
    by_pseudo = _preview(
        env, rows=rows(("c1", "en"), ("c2", "en")), annotators=[anno2_pseudo]
    )
    assert [t["case_id"] for t in by_pseudo["accepted"]] == ["c2"]
    assert by_pseudo["unknown_annotators"] == []
    assert _skips(by_pseudo) == [("c1", "en", "other_annotator")]

    # Token covers annotators filter: applying with a different filter is stale
    stale = env.lead.post(
        ACCEPT_SINGLE,
        json={
            "rows": rows(("c1", "en"), ("c2", "en")),
            "annotators": ["anno"],
            "preview_token": by_pseudo["preview_token"],
        },
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "PREVIEW_STALE"


def test_selection_modes_whole_project_case_ids_and_validation(env):
    _submit(env, "c1", "anno", "c1-a")
    _submit(env, "c2", "anno2", "c2-a")

    # Whole project (no rows or case_ids)
    whole = _preview(env)
    assert [t["case_id"] for t in whole["accepted"]] == ["c1", "c2"]
    assert whole["unknown_case_ids"] == []
    assert whole["unknown_rows"] == []

    # case_ids with unknown
    by_cases = _preview(env, case_ids=["c1", "missing-case"])
    assert [t["case_id"] for t in by_cases["accepted"]] == ["c1"]
    assert by_cases["unknown_case_ids"] == ["missing-case"]

    # Validation errors
    assert env.lead.post(ACCEPT_SINGLE, json={}).status_code == 422
    assert (
        env.lead.post(
            ACCEPT_SINGLE,
            json={"preview": True, "rows": rows(("c1", "en")), "case_ids": ["c1"]},
        ).status_code
        == 422
    )
    assert (
        env.lead.post(ACCEPT_SINGLE, json={"preview": True, "rows": []}).status_code
        == 422
    )
    assert (
        env.lead.post(
            ACCEPT_SINGLE, json={"preview": True, "annotators": []}
        ).status_code
        == 422
    )


def test_stale_token_applies_nothing_and_returns_fresh_preview(env):
    _submit(env, "c1", "anno", "c1-a")
    _submit(env, "c2", "anno2", "c2-a")
    selection = rows(("c1", "en"), ("c2", "en"))
    token = _preview(env, rows=selection)["preview_token"]

    # Meanwhile a second submission arrives on c1
    _submit(env, "c1", "anno2", "c1-b")

    stale = env.lead.post(
        ACCEPT_SINGLE, json={"rows": selection, "preview_token": token}
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "PREVIEW_STALE"
    fresh = stale.json()["details"]["preview"]
    assert [t["case_id"] for t in fresh["accepted"]] == ["c2"]
    assert _skips(fresh) == [("c1", "en", "several_submissions")]
    # All or nothing: c2 was NOT accepted.
    assert _finals(env) == {}

    done = env.lead.post(
        ACCEPT_SINGLE,
        json={"rows": selection, "preview_token": fresh["preview_token"]},
    )
    assert done.status_code == 200, done.text
    assert _finals(env) == {("c2", "en"): ("c2-a", 1)}


def test_consolidation_is_skipped(rounds):
    from test_final_panel_api import _row_of, _submit_consolidation
    from test_work_rounds import create_consolidation_fixture

    from ontotator.application.final_results import FinalResultService
    from ontotator.domain.work_plans import RowKey

    repo, ontology, reviewer, result, _sources, access, actor = (
        create_consolidation_fixture(rounds)
    )
    key = tuple(_row_of(repo, "doc-1"))
    _submit_consolidation(ontology, reviewer, result)
    finals = FinalResultService(repo.db, actor, access)
    found = finals.accept_single(
        "pkg-1", preview=True, preview_token=None, rows=[RowKey(*key)]
    )
    assert found["accept_count"] == 0
    assert [s["reason"] for s in found["skipped"]] == ["consolidation"]


def test_undo_deletes_finals_preserves_history_and_audits(env):
    _submit(env, "c1", "anno", "c1-a")
    _submit(env, "c2", "anno2", "c2-a")
    applied = _apply(env, rows=rows(("c1", "en"), ("c2", "en")))
    undo_id = applied["undo"]["id"]

    # Preview of undo
    preview_res = env.lead.post(UNDO, json={"undo_id": undo_id, "preview": True})
    assert preview_res.status_code == 200, preview_res.text
    preview_body = preview_res.json()
    assert preview_body["applied"] is False
    assert (
        preview_body["texts"],
        preview_body["restore_count"],
        preview_body["blocked_count"],
    ) == (2, 2, 0)
    assert preview_body["exports_since"] == 0
    assert preview_body["restores"] == [
        {
            "case_id": "c1",
            "language": "en",
            "document_id": None,
            "submission_id": None,
            "version": None,
            "from_document_id": doc("c1", "en"),
            "from_submission_id": "c1-a",
            "from_version": 1,
            "selected_by": None,
            "selected_at": None,
        },
        {
            "case_id": "c2",
            "language": "en",
            "document_id": None,
            "submission_id": None,
            "version": None,
            "from_document_id": doc("c2", "en"),
            "from_submission_id": "c2-a",
            "from_version": 1,
            "selected_by": None,
            "selected_at": None,
        },
    ]
    # Preview changes nothing
    assert len(_finals(env)) == 2

    # Record an export snapshot before undo to verify exports_since does not block
    with env.db.transaction() as conn:
        conn.execute(
            insert(ExportSelectionSnapshotRow).values(
                snapshot_id="snap-single-1",
                project_id=env.pid,
                requester_id=_user_id(env, "leader"),
                request_id="req-single-1",
                sha256="0" * 64,
                payload={"selections": []},
            )
        )

    # Apply undo
    undone = env.lead.post(UNDO, json={"undo_id": undo_id})
    assert undone.status_code == 200, undone.text
    assert undone.json()["applied"] is True
    assert undone.json()["exports_since"] == 1
    assert undone.json()["restore_count"] == 2
    # Both FinalSelectionRows are deleted
    assert _finals(env) == {}

    # Audits recorded with via: bulk_accept_single_undo
    audits = _audits(env, "project.final_selection")
    assert [(a["case_id"], a["submission_id"], a.get("via")) for a in audits] == [
        ("c1", "c1-a", "bulk_accept_single"),
        ("c2", "c2-a", "bulk_accept_single"),
        ("c1", "c1-a", "bulk_accept_single_undo"),
        ("c2", "c2-a", "bulk_accept_single_undo"),
    ]
    assert all(a["cleared"] is True and a["undo_of"] == undo_id for a in audits[-2:])

    # FinalSelectionEventRow moved revision on to 2
    with env.db.transaction() as conn:
        events = [
            payload
            for payload in conn.execute(
                select(FinalSelectionEventRow.payload).order_by(
                    FinalSelectionEventRow.id
                )
            ).scalars()
            if payload.get("cleared")
        ]
    assert [(e["case_id"], e["revision"]) for e in events] == [("c1", 2), ("c2", 2)]

    # Text card History works seamlessly and names final_chosen then final_restored (to_result=None)
    history = env.lead.get(f"{BASE}/document-rows/c1/en/submissions")
    assert history.status_code == 200, history.text
    changes = history.json()["changes"]
    assert [c["kind"] for c in changes] == ["final_chosen", "final_restored"]
    assert changes[1]["by"]["is_me"] is True
    assert changes[1]["from_result"]["author"]["display_name"] == "Anne Notator"
    assert changes[1]["to_result"] is None

    # Cannot undo twice
    twice = env.lead.post(UNDO, json={"undo_id": undo_id})
    assert twice.status_code == 409
    assert twice.json()["details"] == {"reason": "already_undone"}

    # Accepting again afterwards continues revision monotonically (revision 3)
    again = _apply(env, rows=rows(("c1", "en")))
    assert again["accept_count"] == 1
    assert _finals(env) == {("c1", "en"): ("c1-a", 3)}
    # History sees the new acceptance as final_chosen again
    history_after = env.lead.get(f"{BASE}/document-rows/c1/en/submissions").json()
    assert [c["kind"] for c in history_after["changes"]] == [
        "final_chosen",
        "final_restored",
        "final_chosen",
    ]


def test_undo_is_refused_if_text_changed_since(env):
    _submit(env, "c1", "anno", "c1-a")
    _submit(env, "c2", "anno2", "c2-a")
    applied = _apply(env, rows=rows(("c1", "en"), ("c2", "en")))
    undo_id = applied["undo"]["id"]

    # Withdraw c1's final meanwhile -> blocks the whole undo
    withdrawn = env.lead.post(
        f"{BASE}/final-selections/withdraw",
        json={
            "case_id": "c1",
            "language": "en",
            "expected_revision": 1,
            "reason": "Re-annotate",
        },
    )
    assert withdrawn.status_code == 200, withdrawn.text

    refused = env.lead.post(UNDO, json={"undo_id": undo_id})
    assert refused.status_code == 409
    assert refused.json()["code"] == "BULK_UNDO_STALE"
    preview = refused.json()["details"]["preview"]
    assert [b["case_id"] for b in preview["blocked"]] == ["c1"]
    assert [b["reason"] for b in preview["blocked"]] == ["final"]
    # All or nothing: c2 still has its final result
    assert _finals(env) == {("c2", "en"): ("c2-a", 1)}


def test_permissions_and_query_count(env):
    _submit(env, "c1", "anno", "c1-a")
    annotator = logged_in(
        env.app, "anno", projects={"proj": ["annotator"]}, assignments=[]
    )
    assert (
        annotator.post(
            ACCEPT_SINGLE, json={"rows": rows(("c1", "en")), "preview": True}
        ).status_code
        == 403
    )
    outsider = logged_in(env.app, "outsider", assignments=[])
    assert (
        outsider.post(
            ACCEPT_SINGLE, json={"rows": rows(("c1", "en")), "preview": True}
        ).status_code
        == 404
    )

    # Constant query count for preview and undo preview regardless of text count
    one_preview = _statements(
        env,
        lambda: env.lead.post(
            ACCEPT_SINGLE,
            json={"rows": rows(("c1", "en"), ("c2", "en")), "preview": True},
        ),
    )
    _submit(env, "c2", "anno2", "c2-a")
    two_preview = _statements(
        env,
        lambda: env.lead.post(
            ACCEPT_SINGLE,
            json={"rows": rows(("c1", "en"), ("c2", "en")), "preview": True},
        ),
    )
    assert two_preview == one_preview

    applied_one = _apply(env, rows=rows(("c1", "en")))
    one_undo = _statements(
        env,
        lambda: env.lead.post(
            UNDO, json={"undo_id": applied_one["undo"]["id"], "preview": True}
        ),
    )
    assert (
        env.lead.post(UNDO, json={"undo_id": applied_one["undo"]["id"]}).status_code
        == 200
    )
    applied_two = _apply(env, rows=rows(("c1", "en"), ("c2", "en")))
    two_undo = _statements(
        env,
        lambda: env.lead.post(
            UNDO, json={"undo_id": applied_two["undo"]["id"], "preview": True}
        ),
    )
    assert two_undo == one_undo
