"""Project archives with questions to the lead and old Query reviews (issue 597).

A question is a problem report of kind ``question`` with its quote and the
asker's proposed wording, its answer events and, when it pauses the task, a
task hold. A review submitted as Query before questions replaced it stays a
stored review, decided or still waiting for the lead. All of it travels with
the archive: the target reads the same records, and the open work goes on
there (the lead answers a pausing question, decides an old query).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from browser_lead_workflow_scenarios import (
    QUERY_RATIONALE,
    QUESTION_PROPOSED,
    QUESTION_QUOTE,
    QUESTION_TEXT,
    queried_translation_for_lead,
    question_for_lead,
)
from fastapi.testclient import TestClient
from sqlalchemy import select
from t1_fixtures import OPERATOR
from test_project_archive import _account, _counts, _db, _export
from test_project_archive import servers as servers
from test_task_questions import ANSWER, People

from ontotator.application.query_decisions import QueryDecisionService
from ontotator.auth.audit import Actor
from ontotator.exchange import archive as project_archive
from ontotator.storage.tables import (
    AssignmentRow,
    ProjectRow,
    TranslationReviewRow,
    UserRow,
)
from ontotator.storage.workflow_tables import (
    ProblemReportEventRow,
    ProblemReportRow,
    ProblemReportStateRow,
    TaskHoldRow,
    TaskHoldStateRow,
)

PAUSING = "Does the dose refer to the day or to one dose? I wait for you."


def _map_people(
    source: TestClient, target: TestClient, built: dict[str, Any], names: list[str]
) -> dict[str, Any]:
    """``names`` exist on the target with the same e-mail and pseudonym; the
    scenario as seen on the target, where they log in under their name."""
    accounts = source.app.state.accounts  # type: ignore[attr-defined]
    for name in names:
        email = f"{name}@example.org"
        accounts.update_profile(Actor.cli(), built["users"][name], email=email)
        _account(target, name, email, pseudonym=built["pseudonyms"][name])
    return {**built, "users": {name: name for name in names}}


def _questions(client: TestClient, key: str) -> list[tuple[Any, ...]]:
    """Each question with its parts, state, events and holds, named by text
    and pseudonym instead of the database's own ids."""
    with _db(client).snapshot() as conn:
        pid = conn.execute(
            select(ProjectRow.id).where(ProjectRow.project_key == key)
        ).scalar_one()
        pseudonym = dict(conn.execute(select(UserRow.id, UserRow.pseudonym)).all())
        document = dict(
            conn.execute(
                select(AssignmentRow.id, AssignmentRow.document_id).where(
                    AssignmentRow.project_id == pid
                )
            ).all()
        )
        reports = conn.execute(
            select(
                ProblemReportRow.report_id,
                ProblemReportRow.kind,
                ProblemReportRow.reason,
                ProblemReportRow.quote,
                ProblemReportRow.proposed_text,
                ProblemReportRow.created_at,
                ProblemReportRow.reporter_id,
                ProblemReportRow.assignment_id,
                ProblemReportStateRow.state,
                ProblemReportStateRow.resolution,
                ProblemReportStateRow.reporter_seen_at,
            )
            .join(
                ProblemReportStateRow,
                ProblemReportStateRow.report_id == ProblemReportRow.report_id,
            )
            .where(ProblemReportRow.project_id == pid)
            .order_by(ProblemReportRow.created_at)
        ).all()
        found = []
        for report in reports:
            events = conn.execute(
                select(
                    ProblemReportEventRow.action,
                    ProblemReportEventRow.actor_id,
                    ProblemReportEventRow.details,
                    ProblemReportEventRow.created_at,
                )
                .where(ProblemReportEventRow.report_id == report.report_id)
                .order_by(ProblemReportEventRow.created_at)
            ).all()
            holds = conn.execute(
                select(
                    TaskHoldRow.assignment_id,
                    TaskHoldRow.reason,
                    TaskHoldRow.created_at,
                    TaskHoldStateRow.active,
                    TaskHoldStateRow.release_action,
                )
                .join(TaskHoldStateRow, TaskHoldStateRow.hold_id == TaskHoldRow.hold_id)
                .where(TaskHoldRow.report_id == report.report_id)
            ).all()
            found.append(
                (
                    report.report_id,
                    report.kind,
                    report.reason,
                    report.quote,
                    report.proposed_text,
                    report.created_at,
                    pseudonym[report.reporter_id],
                    document[report.assignment_id],
                    report.state,
                    report.resolution,
                    report.reporter_seen_at,
                    [
                        (
                            e.action,
                            pseudonym[e.actor_id],
                            sorted(
                                (k, v)
                                for k, v in e.details.items()
                                if k != "assignment_ids"
                            ),
                            [document[a] for a in e.details.get("assignment_ids", [])],
                            e.created_at,
                        )
                        for e in events
                    ],
                    [
                        (
                            document[h.assignment_id],
                            h.reason,
                            h.created_at,
                            h.active,
                            h.release_action,
                        )
                        for h in holds
                    ],
                )
            )
        return found


def _query_reviews(client: TestClient, key: str) -> list[tuple[Any, ...]]:
    with _db(client).snapshot() as conn:
        return sorted(
            conn.execute(
                select(
                    TranslationReviewRow.document_id,
                    TranslationReviewRow.decision,
                    TranslationReviewRow.rationale,
                    TranslationReviewRow.proposed_text,
                    TranslationReviewRow.reviewer_pseudonym,
                    TranslationReviewRow.created_at,
                )
                .join(ProjectRow, ProjectRow.id == TranslationReviewRow.project_id)
                .where(
                    ProjectRow.project_key == key,
                    TranslationReviewRow.decision == "query",
                )
            ).tuples()
        )


def test_questions_answers_holds_and_a_decided_query_round_trip(
    servers: tuple[TestClient, TestClient], tmp_path: Path
) -> None:
    source, target = servers
    built = question_for_lead(source.app)  # type: ignore[arg-type]
    key = built["project"]
    cases = built["cases"]
    asking = People(source, built, cases["ask"])
    # Ana asks again on case-0101, pausing her task, and the lead answers
    # her question on case-0102, taking her wording into the review.
    paused = asking.ask(cases["ask"], pause=True, reason=PAUSING, quote="dose")
    assert paused.status_code == 200, paused.text
    (asked,) = [
        q
        for q in asking.questions(state="open")
        if q["report_id"] == built["report_id"]
    ]
    assert asking.answer(asked, take_proposed_text=True).status_code == 200
    assert QUESTION_PROPOSED in asking.draft_text(cases["asked"])
    on_target = _map_people(source, target, built, ["lead", "ana"])
    data = _export(source, key, tmp_path)

    result = project_archive.import_archive(_db(target), OPERATOR, data)

    assert result["verification"]["ok"], result["verification"]
    assert _counts(_db(target), key) == _counts(_db(source), key)
    copied = _questions(target, key)
    assert copied == _questions(source, key)
    by_reason = {q[2]: q for q in copied}
    answered, pausing = by_reason[QUESTION_TEXT], by_reason[PAUSING]
    assert answered[1:5] == (
        "question",
        QUESTION_TEXT,
        QUESTION_QUOTE,
        QUESTION_PROPOSED,
    )
    assert answered[8] == "resolved"
    assert [e[0] for e in answered[11]] == ["answer"]
    answer = dict(answered[11][0][2])
    assert (answer["reason"], answer["took_proposed_text"]) == (ANSWER, True)
    assert answered[12] == []
    assert pausing[1:5] == ("question", PAUSING, "dose", None)
    assert pausing[8] == "open"
    assert [(h[0], h[3]) for h in pausing[12]] == [(f"{cases['ask']}~de~v1", True)]
    # The old Query review and the lead's decision on it are there too.
    assert [r[1] for r in _query_reviews(target, key)] == ["query"]
    assert _query_reviews(target, key) == _query_reviews(source, key)

    # On the target, the asker reads the answer, the lead the open question,
    # and the lead's answer releases the pause.
    there = People(target, on_target, cases["ask"])
    assert there.task(cases["ask"])["held"] is True
    assert QUESTION_PROPOSED in there.draft_text(cases["asked"])
    (still_open,) = there.questions(state="open")
    assert (still_open["reason"], still_open["pauses"]) == (PAUSING, True)
    assert there.answer(still_open).status_code == 200
    assert there.task(cases["ask"])["held"] is False


def test_an_undecided_query_is_decided_after_the_import(
    servers: tuple[TestClient, TestClient], tmp_path: Path
) -> None:
    """Old queries stay decidable: the lead decides one on the target."""
    source, target = servers
    built = queried_translation_for_lead(source.app)  # type: ignore[arg-type]
    key = built["project"]
    _map_people(source, target, built, ["lead", "ana"])
    data = _export(source, key, tmp_path)

    result = project_archive.import_archive(_db(target), OPERATOR, data)

    assert result["verification"]["ok"], result["verification"]
    assert _counts(_db(target), key) == _counts(_db(source), key)
    reviews = _query_reviews(target, key)
    assert reviews == _query_reviews(source, key) and len(reviews) == 2
    lead = target.app.state.accounts.get_by_username("lead")  # type: ignore[attr-defined]
    actor = Actor.user(lead.id, lead.username)
    decisions = QueryDecisionService(_db(target), target.app.state.jobs)  # type: ignore[attr-defined]
    document_id = f"{built['cases']['answer_only']}~de~v1"
    preview = decisions.preview(actor, key, document_id)
    assert preview["available"], preview
    assert preview["review"]["rationale"] == QUERY_RATIONALE
    saved = decisions.decide(
        actor,
        key,
        document_id,
        kind="unchanged",
        expected_text_sha256=preview["text_sha256"],
        expected_review_id=preview["review"]["id"],
        answer="The short form is meant.",
    )
    assert saved["kind"] == "unchanged"
    assert not decisions.preview(actor, key, document_id)["available"]
