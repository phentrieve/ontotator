"""Questions to the lead (issue 597, step 3): ask_lead, list_questions and
answer_question. Each changing tool sends nothing without confirm; the
passage and the wording come back only with the content opt-in."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Any

import httpx
import pytest
from conftest import ToolFailed, call
from fake_api import FakeApi, refusal
from mcp import Client
from shapes import build

from ontotator_mcp.config import Settings
from ontotator_mcp.server import build_server

pytestmark = pytest.mark.anyio

P = "/api/v1/projects/{key}"
TASK = "/api/v1/assignments/{assignment_id}"
REPORT = "/api/v1/problem-reports/{report_id}"
WRITES = ("POST", "PUT", "PATCH")
QUOTE, WORDING = "hypotonia", "muscular hypotonia"


def _writes(fake: FakeApi) -> list[tuple[str, str]]:
    return [(c.method, c.template) for c in fake.calls if c.method in WRITES]


def _task(task: str = "translation_review") -> dict[str, Any]:
    return build(
        "AssignmentView",
        id=3,
        document_id="c-de-v1",
        task=task,
        status="in_progress",
        workflow_revision=5,
        active_round_id=None,
        held=False,
    )


def _question(**fields: Any) -> dict[str, Any]:
    person = build("PersonRefView", username="ana", display_name="Ana", pseudonym="A1")
    return build(
        "ProblemReportView",
        **{
            "report_id": "q1",
            "kind": "question",
            "state": "open",
            "revision": 2,
            "reason": "Is the short form meant?",
            "quote": QUOTE,
            "proposed_text": WORDING,
            "reporter": person,
            "answer": None,
            "answered_by": None,
            "took_proposed_text": False,
            **fields,
        },
    )


@pytest.fixture
async def content_client(fake: FakeApi, settings: Settings) -> AsyncIterator[Client]:
    server = build_server(
        replace(settings, read_content=True), transport=httpx.MockTransport(fake)
    )
    async with Client(server) as client:
        yield client


async def test_ask_lead_is_a_dry_run_until_confirmed(
    fake: FakeApi, mcp_client: Client
) -> None:
    fake.on("GET", TASK, _task())
    fake.on("POST", f"{TASK}/problem-reports", _question(revision=1))
    args: dict[str, Any] = {
        "assignment_id": 3,
        "question": "  Is the short form meant? ",
        "quote": QUOTE,
        "proposed_text": WORDING,
    }
    dry = await call(mcp_client, "ask_lead", args)
    assert dry["applied"] is False and _writes(fake) == []
    assert dry["plan"]["has_quote"] and dry["plan"]["has_proposed_text"]
    assert dry["plan"]["would"] == "Send the question; your task stays open."
    assert dry["selection"] == "assignment_id 3"
    done = await call(mcp_client, "ask_lead", args | {"confirm": True})
    [sent] = fake.calls_to("POST", f"{TASK}/problem-reports")
    body = sent.json()
    assert body["kind"] == "question" and body["reason"] == "Is the short form meant?"
    assert (body["quote"], body["proposed_text"]) == (QUOTE, WORDING)
    assert body["pause"] is False and body["expected_workflow_revision"] == 5
    assert done["applied"] is True and done["question"]["report_id"] == "q1"
    # The default server does not echo the passage or the wording.
    assert "quote" not in done["question"] and "proposed_text" not in done["question"]


async def test_ask_lead_can_pause_and_refuses_a_wording_without_a_passage(
    fake: FakeApi, mcp_client: Client
) -> None:
    fake.on("GET", TASK, _task("annotate"))
    dry = await call(
        mcp_client, "ask_lead", {"assignment_id": 3, "question": "Q", "pause": True}
    )
    assert "pause your task" in dry["plan"]["would"]
    with pytest.raises(ToolFailed, match="pass the passage as quote"):
        await call(
            mcp_client,
            "ask_lead",
            {"assignment_id": 3, "question": "Q", "proposed_text": WORDING},
        )
    with pytest.raises(ToolFailed, match="translation review only"):
        await call(
            mcp_client,
            "ask_lead",
            {
                "assignment_id": 3,
                "question": "Q",
                "quote": QUOTE,
                "proposed_text": WORDING,
            },
        )
    assert _writes(fake) == []


async def test_list_questions_asks_for_questions_and_hides_the_passages(
    fake: FakeApi, mcp_client: Client, content_client: Client
) -> None:
    fake.on("GET", f"{P}/problem-reports", [_question()])
    listed = await call(mcp_client, "list_questions", {"project": "p"})
    [sent] = fake.calls_to("GET", f"{P}/problem-reports")
    assert sent.request.url.params["kind"] == "question"
    assert sent.request.url.params["state"] == "open"
    [item] = listed["items"]
    assert item["question"] == "Is the short form meant?"
    assert item["asked_by"] == {
        "username": "ana",
        "display_name": "Ana",
        "pseudonym": "A1",
    }
    assert item["has_quote"] and item["has_proposed_text"]
    assert "quote" not in item and "proposed_text" not in item
    fake.calls.clear()
    everything = await call(
        content_client, "list_questions", {"project": "p", "state": None}
    )
    [sent] = fake.calls_to("GET", f"{P}/problem-reports")
    assert "state" not in sent.request.url.params
    [item] = everything["items"]
    assert (item["quote"], item["proposed_text"]) == (QUOTE, WORDING)


async def test_answer_question_takes_the_wording_with_the_dry_runs_token(
    fake: FakeApi, content_client: Client
) -> None:
    fake.on("GET", REPORT, _question())
    fake.on(
        "POST",
        f"{REPORT}/actions",
        _question(state="resolved", answer="Yes.", took_proposed_text=True),
    )
    args: dict[str, Any] = {
        "report_id": "q1",
        "answer": "Yes.",
        "take_proposed_text": True,
    }
    dry = await call(content_client, "answer_question", args)
    assert dry["applied"] is False and dry["plan"]["available"] is True
    assert dry["plan"]["change"]["passages_changed"] == 1
    assert dry["plan"]["change"]["diff"][0]["new_text"] == "muscular "
    token = dry["preview_token"]
    assert token.startswith("sha256:") and _writes(fake) == []
    with pytest.raises(ToolFailed, match="pass its preview_token"):
        await call(content_client, "answer_question", args | {"confirm": True})
    stale = await call(
        content_client,
        "answer_question",
        args | {"answer": "No.", "confirm": True, "preview_token": token},
    )
    assert stale["applied"] is False and _writes(fake) == []
    done = await call(
        content_client,
        "answer_question",
        args | {"confirm": True, "preview_token": token},
    )
    [sent] = fake.calls_to("POST", f"{REPORT}/actions")
    assert sent.json() | {"request_id": None} == {
        "request_id": None,
        "expected_revision": 2,
        "action": "answer",
        "reason": "Yes.",
        "assignment_ids": [],
        "take_proposed_text": True,
    }
    assert done["applied"] is True and done["question"]["took_proposed_text"]


async def test_answer_question_without_the_wording_needs_no_token(
    fake: FakeApi, mcp_client: Client
) -> None:
    fake.on("GET", REPORT, _question(proposed_text=None))
    args: dict[str, Any] = {"report_id": "q1", "answer": "Yes."}
    dry = await call(mcp_client, "answer_question", args)
    assert "preview_token" not in dry and "change" not in dry["plan"]
    refused = await call(
        mcp_client, "answer_question", args | {"take_proposed_text": True}
    )
    assert refused["plan"]["reason"] == "no_proposed_text"
    await call(mcp_client, "answer_question", args | {"confirm": True})
    [sent] = fake.calls_to("POST", f"{REPORT}/actions")
    assert sent.json()["take_proposed_text"] is False


@pytest.mark.parametrize(
    ("report", "reason"),
    [({"kind": "problem"}, "not_a_question"), ({"state": "resolved"}, "not_open")],
)
async def test_answer_question_refuses_what_is_not_an_open_question(
    fake: FakeApi, mcp_client: Client, report: dict[str, Any], reason: str
) -> None:
    fake.on("GET", REPORT, _question(**report))
    done = await call(
        mcp_client,
        "answer_question",
        {"report_id": "q1", "answer": "Yes.", "confirm": True},
    )
    assert done["applied"] is False and done["plan"]["reason"] == reason
    assert _writes(fake) == []


async def test_a_moved_passage_says_to_answer_without_the_wording(
    fake: FakeApi, content_client: Client
) -> None:
    fake.on("GET", REPORT, _question())
    fake.on(
        "POST",
        f"{REPORT}/actions",
        refusal(409, "QUESTION_ANSWER_NOT_AVAILABLE", {"reason": "quote_not_found"}),
    )
    args: dict[str, Any] = {
        "report_id": "q1",
        "answer": "Yes.",
        "take_proposed_text": True,
    }
    dry = await call(content_client, "answer_question", args)
    with pytest.raises(ToolFailed, match="without take_proposed_text"):
        await call(
            content_client,
            "answer_question",
            args | {"confirm": True, "preview_token": dry["preview_token"]},
        )
