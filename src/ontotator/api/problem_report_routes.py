"""Owner reports and lead hold handling, scoped to exact assignments."""

from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from ontotator.api.identity import PrincipalDep
from ontotator.api.routes import get_access
from ontotator.application.problem_reports import (
    PauseCandidate,
    ProblemReportService,
    ProblemReportView,
    ReportAction,
)
from ontotator.auth.audit import Actor
from ontotator.domain.errors import AccessDenied
from ontotator.domain.problem_reports import ReportKind

router = APIRouter(prefix="/api/v1", tags=["problem-reports"])


class ProblemReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=1, max_length=128)
    expected_workflow_revision: int = Field(ge=0)
    round_id: str | None = None
    submission_id: str | None = None
    reason: str = Field(min_length=1)
    # Issue 553: "question" for Ask the lead. A question pauses only with
    # ``pause``; a problem report always pauses.
    kind: ReportKind = "problem"
    quote: str | None = None
    proposed_text: str | None = None
    pause: bool | None = None


class ProblemActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=1, max_length=128)
    expected_revision: int = Field(ge=1)
    action: ReportAction
    reason: str = Field(min_length=1)
    assignment_ids: list[int] = Field(default_factory=list)
    # Issue 553, with ``action: answer``: take the proposed wording.
    take_proposed_text: bool = False


@router.post("/assignments/{assignment_id}/problem-reports")
def report(
    assignment_id: int,
    body: ProblemReportRequest,
    request: Request,
    principal: PrincipalDep,
) -> ProblemReportView:
    # Issue 597: an API token only asks the lead; a text problem pauses work
    # and is reported in the browser.
    if principal.token is not None and body.kind != "question":
        raise AccessDenied(
            "TOKEN_NOT_ALLOWED",
            "A problem report needs a browser session; an API token can only"
            " ask the lead (kind 'question').",
        )
    return ProblemReportService(request.app.state.repo.db).report(
        get_access(request),
        Actor.user(principal.user_id, principal.username),
        assignment_id,
        **body.model_dump(),
    )


@router.get("/projects/{key}/problem-reports")
def reports(
    key: str,
    request: Request,
    principal: PrincipalDep,
    document_id: str | None = None,
    assignment_id: int | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    kind: ReportKind = "problem",
    state: Literal["open", "resolved", "withdrawn"] | None = None,
) -> list[ProblemReportView]:
    return ProblemReportService(request.app.state.repo.db).list(
        get_access(request),
        key,
        document_id,
        assignment_id,
        limit,
        offset,
        kind=kind,
        state=state,
    )


@router.get("/problem-reports/{report_id}")
def get_report(
    report_id: str, request: Request, principal: PrincipalDep
) -> ProblemReportView:
    return ProblemReportService(request.app.state.repo.db).get(
        get_access(request), report_id
    )


@router.post("/problem-reports/{report_id}/seen")
def mark_seen(
    report_id: str, request: Request, principal: PrincipalDep
) -> ProblemReportView:
    return ProblemReportService(request.app.state.repo.db).mark_seen(
        get_access(request), report_id
    )


@router.get("/problem-reports/{report_id}/pause-candidates")
def pause_candidates(
    report_id: str, request: Request, principal: PrincipalDep
) -> list[PauseCandidate]:
    return ProblemReportService(request.app.state.repo.db).pause_candidates(
        get_access(request), report_id
    )


@router.post("/problem-reports/{report_id}/actions")
def action(
    report_id: str,
    body: ProblemActionRequest,
    request: Request,
    principal: PrincipalDep,
) -> ProblemReportView:
    return ProblemReportService(request.app.state.repo.db).act(
        get_access(request),
        Actor.user(principal.user_id, principal.username),
        report_id,
        **body.model_dump(),
    )
