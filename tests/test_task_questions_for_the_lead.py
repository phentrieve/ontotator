"""The lead sees questions in the usual places (issue 597, rollout step 2).

A question that pauses its asker's task is a decision on Documents
("Answer question…", category report-or-pause); a question that does not
pause holds nothing up and stays out of the decision count. The row lists
its questions for the text card's notice, History names each question and
its answer, and My tasks says "Answer from the lead" until the asker has
read the answer.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_browser_lead_workflow_fixture import client as client
from test_browser_lead_workflow_fixture import lead_rows, scenario
from test_task_questions import ANSWER, People


@pytest.fixture
def built(client: TestClient) -> dict[str, Any]:
    return scenario(client, "QUESTION_FOR_LEAD")


def _people(client: TestClient, built: dict[str, Any]) -> People:
    return People(client, built, built["cases"]["ask"])


def _row(client: TestClient, built: dict[str, Any], case: str) -> dict[str, Any]:
    return lead_rows(client, built)[1][(case, "de")]


def _codes(row: dict[str, Any]) -> list[str]:
    return [step["code"] for step in row["steps"]]


def test_a_question_that_does_not_pause_is_listed_but_no_decision(
    client: TestClient, built: dict[str, Any]
) -> None:
    """The scenario's question on case-0102 does not pause."""
    case = built["cases"]["asked"]
    bar, rows = lead_rows(client, built)
    row = rows[(case, "de")]
    assert "answer_question" not in _codes(row)
    assert "report-or-pause" not in row["categories"]
    assert row["problem_reports"] == []
    (question,) = row["questions"]
    assert question["report_id"] == built["report_id"]
    assert question["state"] == "open" and question["active_hold_count"] == 0
    assert question["title"].startswith("The source says hypotonia.")
    assert question["reporter"]["pseudonym"] == built["pseudonyms"]["ana"]
    assert bar["report_or_pause"] == 0


def test_a_question_that_pauses_is_the_lead_s_next_step_until_answered(
    client: TestClient, built: dict[str, Any]
) -> None:
    p = _people(client, built)
    case = built["cases"]["ask"]
    bar_before, _rows = lead_rows(client, built)
    asked = p.ask(case, pause=True)
    assert asked.status_code == 200, asked.text
    body = asked.json()

    bar, rows = lead_rows(client, built)
    row = rows[(case, "de")]
    step = row["next_step"]
    assert step["code"] == "answer_question"
    assert (step["kind"], step["action"]) == ("decision", "answer_question")
    assert step["report_id"] == body["report_id"]
    assert step["assignment_id"] == p.task(case)["id"]
    assert step["owner"]["kind"] == "you"
    assert "paused" in step["badges"]
    assert step["detail"]["task_paused"] is True
    assert step["detail"]["excerpt"] == body["reason"]
    assert "report-or-pause" in row["categories"]
    # Not a text problem: no report, no "Resume task…".
    assert row["problem_reports"] == []
    assert "decide_report" not in _codes(row) and "resume_task" not in _codes(row)
    # The review cell says who paused it.
    assert row["stages"]["review"]["state"] == "paused"
    assert bar["report_or_pause"] == bar_before["report_or_pause"] + 1
    assert bar["needs_decision"] == bar_before["needs_decision"] + 1
    asked_entry = next(
        q for q in row["questions"] if q["report_id"] == body["report_id"]
    )
    assert asked_entry["active_hold_count"] == 1

    # The answer releases the pause, and the step goes.
    assert p.answer(body).status_code == 200
    bar, rows = lead_rows(client, built)
    row = rows[(case, "de")]
    assert "answer_question" not in _codes(row)
    assert "report-or-pause" not in row["categories"]
    assert bar["needs_decision"] == bar_before["needs_decision"]
    answered = next(q for q in row["questions"] if q["report_id"] == body["report_id"])
    assert (answered["state"], answered["active_hold_count"]) == ("resolved", 0)


def test_a_resumed_question_is_no_longer_a_decision(
    client: TestClient, built: dict[str, Any]
) -> None:
    p = _people(client, built)
    case = built["cases"]["ask"]
    body = p.ask(case, pause=True).json()
    resumed = client.post(
        f"/api/v1/problem-reports/{body['report_id']}/actions",
        json={
            "request_id": f"resume-{body['report_id']}",
            "expected_revision": body["revision"],
            "action": "resume",
            "reason": "I can go on with the rest.",
            "assignment_ids": [p.task(case)["id"]],
        },
        headers=p.login("ana"),
    )
    assert resumed.status_code == 200, resumed.text
    row = _row(client, built, case)
    assert "answer_question" not in _codes(row)
    assert "resume_task" not in _codes(row)


def test_history_names_each_question_and_its_answer(
    client: TestClient, built: dict[str, Any]
) -> None:
    p = _people(client, built)
    case = built["cases"]["asked"]
    question = p.questions(state="open")[0]
    assert p.answer(question, take_proposed_text=True).status_code == 200
    p.login("lead")
    found = client.get(f"{p.base}/document-rows/{case}/de/submissions")
    assert found.status_code == 200, found.text
    changes = [
        c
        for c in found.json()["changes"]
        if c["kind"] in ("question_asked", "question_answered")
    ]
    assert [c["kind"] for c in changes] == ["question_asked", "question_answered"]
    asked, answered = changes
    assert asked["task"] == "translation_review"
    assert asked["by"]["pseudonym"] == built["pseudonyms"]["ana"]
    assert asked["reason"] == question["reason"]
    assert answered["by"]["is_me"] is True
    assert answered["to_person"]["pseudonym"] == built["pseudonyms"]["ana"]
    assert answered["reason"] == ANSWER
    assert answered["took_proposed_text"] is True
    assert answered["assignment_id"] == asked["assignment_id"]


def test_my_tasks_says_answer_from_the_lead_until_the_answer_is_read(
    client: TestClient, built: dict[str, Any]
) -> None:
    p = _people(client, built)
    case = built["cases"]["asked"]
    task_id = p.task(case)["id"]

    def mine() -> dict[str, Any]:
        p.login("ana")
        tasks = client.get("/api/v1/me/tasks")
        assert tasks.status_code == 200, tasks.text
        found: dict[str, Any] = next(
            t for t in tasks.json() if t["assignment_id"] == task_id
        )
        return found

    assert mine()["question_answered"] is False
    question = p.questions(state="open")[0]
    assert p.answer(question).status_code == 200
    task = mine()
    # A question is no report: the report badge stays off.
    assert (task["question_answered"], task["report_answered"]) == (True, False)
    # The asker reads the answer in the task.
    seen = client.post(
        f"/api/v1/problem-reports/{question['report_id']}/seen", headers=p.login("ana")
    )
    assert seen.status_code == 200, seen.text
    assert mine()["question_answered"] is False
