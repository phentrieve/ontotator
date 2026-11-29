"""Issue 602: a submission records whether its author had seen the proposals.

Anne checks the tool proposals of c1 and submits. The lead changes the text
to "from scratch" (her work is discarded) and assigns her and Tom again. Her
new annotation from scratch records that she had read the proposals, with
the time of her first read; Tom's records that he had not. The submission
history and the Documents submissions show it.
"""

from __future__ import annotations

from typing import Any

from proposal_check_support import BASE, client, proposal_env
from sqlalchemy import select
from test_annotation_mode_change_workspaces import change
from test_consolidation_tool_proposals import HEAVY, Workspace

from ontotator.storage.overview_tables import ProposalReadRow
from ontotator.storage.tables import SubmissionRow, UserRow


def submitted(tmp_path: Any) -> Any:
    """Anne checked c1 from proposals and submitted (room for three people)."""
    env = proposal_env(tmp_path, per_text=3)
    anne = Workspace(env, "anno")
    for target in anne.targets:
        anne.decide(target, "confirmed")
    env.submission = anne.submit()
    return env


def reads(env: Any) -> dict[tuple[str, str], tuple[str, Any]]:
    with env.db.transaction() as conn:
        rows = conn.execute(
            select(
                UserRow.username,
                ProposalReadRow.document_id,
                ProposalReadRow.via,
                ProposalReadRow.first_read_at,
            ).join(UserRow, UserRow.id == ProposalReadRow.user_id)
        ).all()
    return {(r.username, r.document_id): (r.via, r.first_read_at) for r in rows}


def fact(env: Any, submission_id: str) -> tuple[Any, Any]:
    with env.db.transaction() as conn:
        row = conn.execute(
            select(
                SubmissionRow.proposals_seen_before, SubmissionRow.proposals_seen_at
            ).where(SubmissionRow.submission_id == submission_id)
        ).one()
    return row.proposals_seen_before, row.proposals_seen_at


def scratch_submission(env: Any, username: str) -> str:
    work = Workspace(env, username)
    assert work.targets == []  # no proposals from scratch
    work.create(f"{username}-heavy", HEAVY, HEAVY + len("schwere"), assertion="present")
    return work.submit()


def test_a_scratch_submission_records_an_earlier_proposal_check(tmp_path):
    env = submitted(tmp_path)
    first = reads(env)
    assert set(first) == {("anno", env.c1)}
    assert first["anno", env.c1][0] == "proposal_check"
    # Her own proposal check had the proposals too.
    assert fact(env, env.submission) == (True, first["anno", env.c1][1])

    change(env, "scratch")
    anne = scratch_submission(env, "anno")
    tom = scratch_submission(env, "tom")
    assert fact(env, anne) == (True, first["anno", env.c1][1])
    assert fact(env, tom) == (False, None)
    # Annotating from scratch reads no proposals.
    assert set(reads(env)) == {("anno", env.c1)}

    listed = env.lead.get(f"{BASE}/document-rows/c1/en/submissions").json()
    by_id = {s["submission_id"]: s for s in listed["submissions"]}
    assert by_id[anne]["proposals_seen_before"] is True
    assert by_id[anne]["proposals_seen_at"] is not None
    assert by_id[tom]["proposals_seen_before"] is False
    assert by_id[tom]["proposals_seen_at"] is None

    history = client(env, "anno").get(f"{BASE}/documents/{env.c1}/submissions")
    assert history.status_code == 200, history.text
    [own] = [s for s in history.json() if s["submission_id"] == anne]
    assert own["proposals_seen_before"] is True


def test_a_read_only_view_of_the_proposals_is_recorded(tmp_path):
    env = submitted(tmp_path)
    layers = env.lead.get(f"{BASE}/documents/{env.c1}/layers").json()["entries"]
    [proposals] = [e for e in layers if e["kind"] == "proposals"]
    assert ("leader", env.c1) not in reads(env)  # the list names no proposal
    shown = env.lead.get(
        f"{BASE}/documents/{env.c1}/annotation-versions/proposals/"
        f"{proposals['ref']['id']}"
    )
    assert shown.status_code == 200, shown.text
    via, at = reads(env)["leader", env.c1]
    assert via == "read_only"
    # Reading again keeps the first time.
    env.lead.get(
        f"{BASE}/documents/{env.c1}/annotation-versions/proposals/"
        f"{proposals['ref']['id']}"
    )
    assert reads(env)["leader", env.c1] == ("read_only", at)


def test_proposal_reads_are_append_only(tmp_path):
    import pytest
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    env = submitted(tmp_path)
    with pytest.raises(DBAPIError), env.db.transaction() as conn:
        conn.execute(text("UPDATE ontotator.proposal_reads SET via = 'read_only'"))


def test_the_mode_change_preview_names_who_has_seen_the_proposals(tmp_path):
    """The single and the bulk dry run of a change to "from scratch" name
    the people who were given the text's proposals; to "from proposals"
    they name nobody."""
    env = submitted(tmp_path)
    preview = env.lead.post(
        f"{BASE}/annotation-mode-changes/preview",
        json={"case_id": "c1", "language": "en", "mode": "scratch"},
    )
    assert preview.status_code == 200, preview.text
    [seen] = preview.json()["proposals_seen"]
    assert seen["person"]["display_name"] == "Anne Notator"
    assert seen["first_read_at"]

    bulk = env.lead.post(
        f"{BASE}/annotation-mode-changes/bulk",
        json={
            "rows": [{"case_id": "c1", "language": "en"}],
            "mode": "scratch",
            "preview": True,
        },
    ).json()
    assert bulk["proposals_seen_count"] == 1
    [changing] = bulk["changes"]
    assert [s["person"]["display_name"] for s in changing["proposals_seen"]] == [
        "Anne Notator"
    ]
    summary = env.lead.post(
        f"{BASE}/annotation-mode-changes/bulk",
        json={
            "rows": [{"case_id": "c1", "language": "en"}],
            "mode": "scratch",
            "preview": True,
            "summary_only": True,
        },
    ).json()
    assert summary["proposals_seen_count"] == 1 and summary["changes"] == []
    # A change to "from proposals" names nobody (here: already so, skipped).
    same = env.lead.post(
        f"{BASE}/annotation-mode-changes/bulk",
        json={
            "rows": [{"case_id": "c1", "language": "en"}],
            "mode": "proposals",
            "preview": True,
        },
    ).json()
    assert same["proposals_seen_count"] == 0
