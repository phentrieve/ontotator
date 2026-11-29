"""Questions to the lead (issue 553, rollout step 3 of issue 597).

A question is a problem report of kind ``question``: the asker writes it at
one of their own tasks, optionally with the passage it is about (``quote``)
and, in a translation review, their wording for that passage
(``proposed_text``). It pauses the task only if the asker chooses so. The
lead answers it; with ``take_proposed_text`` the server puts the wording into
the asker's open translation review draft, in the same step.

``ask_lead`` is for the asker, ``list_questions`` for both (a lead sees every
question of the project, anyone else their own) and ``answer_question`` for
the lead. Translation reviews are no longer submitted as a query; a review
submitted as one earlier is still decided with decide_translation_query.

The passage and the wording are text of the document: answers carry them
only when this MCP server runs with ``ONTOTATOR_MCP_READ_CONTENT=1``. The
question and the answer are the people's own words, as the reason of a
problem report, and always returned.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from ontotator_mcp.client import OntotatorClient, project_path, seg
from ontotator_mcp.errors import OntotatorError
from ontotator_mcp.tooling import NOT_A_CASE_ID, listing, person, register
from ontotator_mcp.tools_monitoring import REPORT_CONTENT
from ontotator_mcp.tools_translation_decisions import (
    PREVIEW_TOKEN,
    change_summary,
    decision_token,
)

Project = Annotated[str, Field(description="Project key, e.g. 'ward-7'.")]
Confirm = Annotated[
    bool, Field(description="False: dry run, changes nothing. True: apply.")
]
# The server's limit of the passage and of the wording (QUOTE_LIMIT).
PASSAGE_LIMIT = 2000
# What a short question names besides its parts; the order of the answer.
QUESTION_FIELDS = (
    "report_id",
    "case_id",
    "language",
    "document_id",
    "task",
    "assignment_id",
    "state",
    "revision",
    "pauses",
    "held_assignment_ids",
    "created_at",
)


def question_summary(report: dict[str, Any], *, read_content: bool) -> dict[str, Any]:
    """One question in the short form the tools return.

    'question' is what the asker wrote, 'asked_by' and 'answered_by' are
    people as every tool names them; 'has_quote' and 'has_proposed_text'
    say whether the parts exist, the parts themselves come only with the
    content opt-in.
    """
    found: dict[str, Any] = {key: report.get(key) for key in QUESTION_FIELDS}
    found |= {
        "question": report.get("reason"),
        "asked_by": person(report.get("reporter")),
        "has_quote": bool(report.get("quote")),
        "has_proposed_text": bool(report.get("proposed_text")),
        "answer": report.get("answer"),
        "answered_at": report.get("answered_at"),
        "answered_by": person(report.get("answered_by")),
        "took_proposed_text": bool(report.get("took_proposed_text")),
    }
    if read_content:
        found |= {key: report.get(key) for key in REPORT_CONTENT}
    return found


def register_questions(
    server: MCPServer, api: OntotatorClient, *, read_content: bool
) -> None:
    @register(server, scopes=("read", "project-admin"), effect="additive")
    async def ask_lead(
        assignment_id: Annotated[
            int,
            Field(description="Your own open task (list_my_tasks, 'id')."),
        ],
        question: Annotated[
            str,
            Field(
                min_length=1,
                max_length=4000,
                description="Your question; only you and the project's leads read it.",
            ),
        ],
        quote: Annotated[
            str | None,
            Field(
                max_length=PASSAGE_LIMIT,
                description=(
                    "Optional: the passage of the text you ask about, copied"
                    " exactly (in a translation review: from the translation)."
                ),
            ),
        ] = None,
        proposed_text: Annotated[
            str | None,
            Field(
                max_length=PASSAGE_LIMIT,
                description=(
                    "Optional, translation review only, with quote: your"
                    " wording for that passage. The lead can put it into your"
                    " text when answering (answer_question, take_proposed_text)."
                ),
            ),
        ] = None,
        pause: Annotated[
            bool,
            Field(
                description=(
                    "Pause your task until the lead answers. Off by default:"
                    " the task stays open and you can go on working."
                )
            ),
        ] = False,
        confirm: Confirm = False,
    ) -> dict[str, Any]:
        """Ask the project's lead a question about one of your own tasks, after a dry run.

        For a doubt about the text or the guideline; the answer appears at
        the task in the web interface and in list_questions. A text that
        cannot be worked on is a problem report instead, which the web
        interface files (Report a text problem). Translation reviews are no
        longer submitted as a query: ask here and decide the review
        yourself. The dry run names the task and what the question would
        do; with confirm it is sent. The passage and the wording are not
        echoed back unless this MCP server runs with
        ONTOTATOR_MCP_READ_CONTENT=1.
        """
        said = question.strip()
        if not said:
            raise OntotatorError("Write the question; nothing was done.")
        passage = quote if quote and quote.strip() else None
        wording = proposed_text if proposed_text and proposed_text.strip() else None
        if wording is not None and passage is None:
            raise OntotatorError(
                "proposed_text replaces a passage: pass the passage as quote"
                " too. Nothing was done."
            )
        if wording is not None and wording == passage:
            wording = None
        task: dict[str, Any] = await api.get(
            f"/api/v1/assignments/{seg(assignment_id)}"
        )
        if wording is not None and task.get("task") != "translation_review":
            raise OntotatorError(
                "proposed_text is for a translation review only: in an"
                " annotation or a consolidation, ask with quote alone. Nothing"
                " was done."
            )
        plan = {
            "task": {
                key: task.get(key)
                for key in (
                    "id",
                    "project_key",
                    "document_id",
                    "task",
                    "status",
                    "held",
                    "workflow_revision",
                )
            },
            "question": said,
            "has_quote": passage is not None,
            "has_proposed_text": wording is not None,
            "pause": pause,
            "would": (
                "Send the question and pause your task until the lead answers."
                if pause
                else "Send the question; your task stays open."
            ),
        }
        if not confirm:
            return {"applied": False, "plan": plan}
        asked: dict[str, Any] = await api.post(
            f"/api/v1/assignments/{seg(assignment_id)}/problem-reports",
            {
                "request_id": str(uuid.uuid4()),
                "expected_workflow_revision": task.get("workflow_revision") or 0,
                "round_id": task.get("active_round_id"),
                "submission_id": None,
                "reason": said,
                "kind": "question",
                "quote": passage,
                "proposed_text": wording,
                "pause": pause,
            },
        )
        return {
            "applied": True,
            "plan": plan,
            "question": question_summary(asked, read_content=read_content),
        }

    @register(server, scopes="read", effect="read")
    async def list_questions(
        project: Project,
        state: Annotated[
            Literal["open", "resolved", "withdrawn"] | None,
            Field(
                description=(
                    "'open' (default): not answered yet. 'resolved': answered."
                    " 'withdrawn': taken back by the asker. None: all."
                )
            ),
        ] = "open",
        document_id: Annotated[
            str | None,
            Field(description="Only questions on this text version." + NOT_A_CASE_ID),
        ] = None,
        limit: Annotated[int, Field(ge=1, le=500)] = 100,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> dict[str, Any]:
        """Questions to the lead in the project, newest first.

        A lead sees every question, anyone else their own. Each names the
        task and text, the asker, the question, whether it paused the task,
        and once answered the answer, who answered and whether the proposed
        wording was taken. 'has_quote' and 'has_proposed_text' say whether
        the question quotes a passage and proposes a wording; the passage
        and the wording ('quote', 'proposed_text') are returned only when
        this MCP server runs with ONTOTATOR_MCP_READ_CONTENT=1. Problem
        reports are listed by list_problem_reports. The questions are in
        'items'; page with limit and offset while 'count' equals limit.
        """
        params: dict[str, Any] = {
            "kind": "question",
            "document_id": document_id,
            "limit": limit,
            "offset": offset,
        }
        if state is not None:
            params["state"] = state
        listed: list[dict[str, Any]] = await api.get(
            project_path(project, "problem-reports"), **params
        )
        return listing(
            [question_summary(item, read_content=read_content) for item in listed]
        )

    @register(server, scopes=("read", "project-admin"), effect="changes")
    async def answer_question(
        report_id: Annotated[
            str, Field(min_length=1, description="report_id from list_questions.")
        ],
        answer: Annotated[
            str,
            Field(
                min_length=1,
                max_length=4000,
                description="Your answer; the asker reads it at their task.",
            ),
        ],
        take_proposed_text: Annotated[
            bool,
            Field(
                description=(
                    "Also put the asker's proposed wording in place of the"
                    " quoted passage in their open translation review. The"
                    " passage must occur exactly once in their text; the"
                    " reviewer still decides and submits the review."
                )
            ),
        ] = False,
        preview_token: Annotated[
            str | None,
            Field(
                description=(
                    "With confirm and take_proposed_text: the preview_token of"
                    " the dry run, so exactly the wording shown is the one taken."
                )
            ),
        ] = None,
        confirm: Confirm = False,
    ) -> dict[str, Any]:
        """Answer a question to the lead, as the lead, after a dry run.

        The answer closes the question and releases the asker's pause, if
        the question paused their task. With take_proposed_text the asker's
        wording replaces the quoted passage in their open translation
        review draft in the same step, so nobody retypes it; then confirm
        with the dry run's preview_token. The dry run shows the question
        and, for take_proposed_text, how many passages and characters the
        wording changes against the quote (the passages only when this MCP
        server runs with ONTOTATOR_MCP_READ_CONTENT=1). Refused when the
        passage is no longer in the reviewer's text exactly once
        (quote_not_found) or the review is no longer open (no_open_review):
        answer without take_proposed_text then. A problem report that is
        not a question is decided with act_on_problem_report. A translation
        review submitted as a query before is decided with
        decide_translation_query.
        """
        said = answer.strip()
        if not said:
            raise OntotatorError("Write the answer; nothing was done.")
        base = f"/api/v1/problem-reports/{seg(report_id)}"
        report: dict[str, Any] = await api.get(base)
        plan: dict[str, Any] = {
            "question": question_summary(report, read_content=read_content),
            "answer": said,
            "take_proposed_text": take_proposed_text,
        }
        reason = None
        if report.get("kind") != "question":
            reason = "not_a_question"
            plan["hint"] = (
                "This is a problem report, not a question: decide it with"
                " act_on_problem_report."
            )
        elif report.get("state") != "open":
            reason = "not_open"
            plan["hint"] = (
                "The question is no longer open (answered or withdrawn);"
                " list_questions with state 'resolved' shows the answer."
            )
        elif take_proposed_text and not report.get("proposed_text"):
            reason = "no_proposed_text"
            plan["hint"] = (
                "The question proposes no wording: answer without take_proposed_text."
            )
        plan["available"] = reason is None
        if reason is not None:
            plan["reason"] = reason
        token = None
        if reason is None and take_proposed_text:
            plan["change"] = change_summary(
                str(report.get("quote") or ""),
                str(report.get("proposed_text") or ""),
                read_content=read_content,
            )
            plan["would"] = (
                "Answer, release the asker's pause if there is one, and put the"
                " proposed wording in place of the quoted passage in their open"
                " translation review."
            )
            token = decision_token(
                report_id,
                report.get("revision"),
                report.get("quote"),
                report.get("proposed_text"),
                said,
            )
        elif reason is None:
            plan["would"] = "Answer and release the asker's pause if there is one."
        if not confirm:
            dry: dict[str, Any] = {"applied": False, "plan": plan}
            if take_proposed_text:
                dry["preview_token"] = token
            return dry
        if reason is not None:
            return {
                "applied": False,
                "note": f"The question cannot be answered here ({reason});"
                " nothing was changed.",
                "plan": plan,
            }
        if take_proposed_text:
            if preview_token is None:
                raise OntotatorError(
                    "Run the dry run first and pass its preview_token with"
                    " confirm. Nothing was done."
                )
            if not PREVIEW_TOKEN.fullmatch(preview_token):
                raise OntotatorError(
                    "This preview_token is not one a dry run returned (it is"
                    " cut or mistyped); nothing was changed. Pass the"
                    " preview_token of the last dry run exactly as it was"
                    " returned."
                )
            if preview_token != token:
                return {
                    "applied": False,
                    "note": "The question or an argument changed since the dry"
                    " run; nothing was changed. Check this new dry run and"
                    " confirm with its preview_token.",
                    "plan": plan,
                    "preview_token": token,
                }
        done: dict[str, Any] = await api.post(
            f"{base}/actions",
            {
                "request_id": str(uuid.uuid4()),
                "expected_revision": report["revision"],
                "action": "answer",
                "reason": said,
                "assignment_ids": [],
                "take_proposed_text": take_proposed_text,
            },
        )
        return {
            "applied": True,
            "plan": plan,
            "question": question_summary(done, read_content=read_content),
        }
