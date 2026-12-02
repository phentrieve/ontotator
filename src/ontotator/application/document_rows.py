"""Lead-only Documents read model. Shared project lock; causes from final_causes.

``load_facts`` reads everything the Documents table needs on the caller's
connection, one statement per fact, after ``authorize_final_results`` took the
shared project lock. ``document_row_page`` and ``document_row_submissions``
build the responses from these facts.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import Connection, and_, exists, func, select, union_all
from sqlalchemy.dialects.postgresql import JSONB

from ontotator.application import document_row_panel, documents_visits
from ontotator.application.annotation_modes import SUBMISSION_MODES
from ontotator.application.consolidation import consolidation_progress
from ontotator.application.document_row_page import (
    build_page_with_context,
    case_ids,
    needs_decision,
)
from ontotator.application.document_row_reports import load_row_reports
from ontotator.application.document_row_submissions import (
    FlaggedConsolidation,
    build_submissions,
    fill_consolidation_flags,
    lead_pseudonym_refs,
    load_consolidation_flags,
)
from ontotator.application.final_causes import (
    authorize_final_results,
    derive_final_state,
    latest_review_decisions,
)
from ontotator.application.people import person_refs
from ontotator.application.typo_fix_carry import (
    TypoFixMove,
    submission_order_times,
    typo_fix_moves,
)
from ontotator.application.typography_counts import typography_hint_counts
from ontotator.auth.audit import Actor
from ontotator.authz.policy import Access
from ontotator.authz.scoped import ScopedRepository
from ontotator.domain import document_rows as rules
from ontotator.domain.annotation_modes import AnnotationMode
from ontotator.domain.next_steps import Stage, StepCode
from ontotator.domain.profiles import TaskProfile
from ontotator.domain.review import ReviewDecision
from ontotator.domain.scopes import build_scope
from ontotator.domain.work_plans import PlanFlags, RowKey
from ontotator.domain.workspace import WorkspaceKey
from ontotator.storage import work_plan_store
from ontotator.storage.database import Database
from ontotator.storage.final_tables import FinalSelectionRow
from ontotator.storage.live_submissions import live_submission, live_submission_ref
from ontotator.storage.mode_change_tables import (
    AnnotationModeChangeRow,
    DiscardedSubmissionRow,
)
from ontotator.storage.overview_tables import TextChangeResolutionRow
from ontotator.storage.plan_tables import (
    DiscardedVariantRow,
    EditorialCorrectionRow,
    QueryDecisionRow,
    TranslationAcceptanceRow,
    TranslationVersionUploadRow,
    WorkPlanFlagsRow,
)
from ontotator.storage.proposal_queries import (
    newest_proposal_counts,
    review_item_documents,
)
from ontotator.storage.repository import Repository, _key_str
from ontotator.storage.tables import (
    AnnotationSnapshotRow,
    AssignmentRow,
    AuditEventRow,
    DocumentRow,
    DraftRow,
    ProjectRow,
    ProposalAnnotationRow,
    ProposalSetRow,
    ReviewDecisionRow,
    SubmissionRow,
    TranslationReviewDraftRow,
    TranslationReviewRow,
    UserRow,
)
from ontotator.storage.text_change_carries import carry_lapsed
from ontotator.storage.text_pause import TextPause, paused_texts
from ontotator.storage.text_settings import per_text_overrides
from ontotator.storage.workflow_tables import (
    ProblemReportEventRow,
    ProblemReportRow,
    ProblemReportStateRow,
    ReviewObligationResolutionRow,
    RoundSubmissionBindingRow,
    TaskHoldRow,
    TaskHoldStateRow,
    WorkRoundRow,
    WorkRoundStateRow,
)

PAGE_SIZE = rules.PAGE_SIZE  # re-export for existing callers
Decision = Literal[
    "all", "report-or-pause", "confirm-final", "translation", "missing-final"
]
# No segment: the All tab (every row, in plan or not; spec VD7).
Segment = Literal["decision", "assign", "progress", "done"]
# ``not_in_plan`` = flags off (undecided rows included); ``not_decided`` =
# undecided rows only (VD3).
PlanFilter = Literal[
    "review", "annotate", "review_and_annotate", "not_in_plan", "not_decided"
]
Sort = Literal["case", "-case", "import", "activity", "-activity"]
MAX_RETAIN = 200
EXCERPT_LENGTH = 120


FinalFilter = Literal["missing", "none", "any"]
Paused = Literal["yes", "no"]
ProposalFilter = Literal["with", "without"]
REPEATABLE = (
    "language",
    "origin",
    "step",
    "stage",
    "plan",
    "review_state",
    "annotation_state",
    "final_state",
    "waiting_on",
    "flags",
    "proposals",
)


def _values(value: Any) -> tuple[Any, ...]:
    """A repeatable filter as a tuple: ``None`` -> (), one value -> (value,)."""
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(dict.fromkeys(value))


@dataclass(frozen=True)
class RowQuery:
    """Documents filters (follow-up spec FD10, documents overview facets).

    ``language``, ``origin``, ``step``, ``stage``, ``plan``, the stage states
    and ``waiting_on`` are repeatable: OR within one filter, AND across
    filters; empty means no filter. A single string is accepted as one value.
    """

    language: tuple[str, ...] = ()
    status: str | None = None  # unassigned|open|in_progress|submitted|reopened|held
    # Part of the case ID, external ID or document ID in any case, or the text
    # label form "case-104 de" / "case-104 · de" (spec VD11).
    q: str | None = None
    origin: tuple[str, ...] = ()  # VariantOrigin values of the row's versions
    translation_status: str | None = None  # adds accepted_without_review
    decision: Decision | None = None
    # "missing": no final result (any row); "none": Annotate on, no final
    # result; "any": the row has a final result.
    final: FinalFilter | None = None
    case: str | None = None
    page: int = 1
    segment: Segment | None = None  # bar segment of the row's next step
    step: tuple[StepCode, ...] = ()  # any of the row's steps
    stage: tuple[Stage, ...] = ()  # stage of the row's next step
    owner: str | None = None  # "me" or a pseudonym (owner of the next step)
    # Pseudonym with work on the row: any task, open or submitted, not revoked.
    assignee: str | None = None
    # Show selected: only these texts; empty = no such filter.
    selected: frozenset[RowKey] = frozenset()
    # Exclusive per row: review / annotate = only that flag on,
    # review_and_annotate = both, not_in_plan = neither (effective flags).
    plan: tuple[PlanFilter, ...] = ()
    # "yes": the row has a held annotate or review task; "no": it has none.
    paused: Paused | None = None
    # Facets of the documents overview: stage cell states and Waiting on
    # ("me" or a pseudonym).
    review_state: tuple[str, ...] = ()
    annotation_state: tuple[str, ...] = ()
    final_state: tuple[str, ...] = ()
    waiting_on: tuple[str, ...] = ()
    # Acceptance fixes X5: "guidelines_unclear" = a flagged finding in the
    # submitted consolidation of the row's current version.
    flags: tuple[str, ...] = ()
    # Facet "Tool proposals" (spec 2026-10-23 §2b): the newest proposal set of
    # the row's target document has proposals ("with") or none ("without").
    proposals: tuple[ProposalFilter, ...] = ()
    sort: Sort = "case"
    # "{case_id}:{language}" keys kept visible this visit (Task 5.9). A key
    # splits at the last ":" (case ids may contain ":"; language codes do not).
    retain: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in REPEATABLE:
            object.__setattr__(self, name, _values(getattr(self, name)))
        if self.decision is not None and self.final is not None:
            raise ValueError("decision and final are mutually exclusive")
        if self.decision is not None and self.segment is not None:
            raise ValueError("decision and segment are mutually exclusive")
        if self.page < 1:
            raise ValueError("page starts at 1")
        if len(self.retain) > MAX_RETAIN:
            raise ValueError("too many retained rows")


@dataclass(frozen=True)
class RoundFact:
    round_id: str
    assignment_id: int
    predecessor_round_id: str | None
    document_id: str
    kind: str | None
    mode: str | None
    state: str
    latest_submission_id: str | None
    author_pseudonym: str
    # Issue 337: the proposal set the round started from (None: not recorded,
    # a round from scratch or on seed proposals).
    proposal_set_id: int | None = None


@dataclass(frozen=True)
class ProposalSetFact:
    """An imported tool proposal set on one document (issue 337)."""

    set_id: int
    document_id: str
    imported_at: datetime
    tool: str | None
    tool_version: str | None
    proposal_count: int


@dataclass(frozen=True)
class SubmissionFact:
    submission_id: str
    document_id: str
    annotator_id: str
    recorded_at: datetime
    mode: str
    round_id: str | None


@dataclass(frozen=True)
class ReportFact:
    report_id: str
    assignment_id: int | None
    excerpt: str
    reporter_label: str
    created_at: datetime
    task_state: Literal["paused", "resumed"]
    reporter_id: int | None = None
    # Issue 597: "question" (Ask the lead). Only a question that pauses its
    # asker's task (an open ``TASK_ON_HOLD`` cause) becomes a step.
    kind: Literal["problem", "question"] = "problem"


@dataclass(frozen=True)
class ReviewRecord:
    """The latest translation review decision of a version."""

    reviewer_id: int
    decided_at: datetime
    decision: str


@dataclass(frozen=True)
class ResolutionFact:
    """A ``text_change_resolutions`` row (documents overview V5)."""

    assignment_id: int | None
    submission_id: str | None
    resolution: str
    from_document_id: str
    to_document_id: str
    # A carry whose task was withdrawn or removed without a submission
    # (issue 461): it settles nothing any more, the submission can be
    # carried again.
    lapsed: bool = False
    decided_at: datetime | None = None


@dataclass(frozen=True)
class SourceObligationFact:
    """An unresolved ``SOURCE_UPDATE_UNREVIEWED`` obligation (unfiltered)."""

    cause_id: str
    cause_revision: int
    old_source_document_id: str


@dataclass(frozen=True)
class RowFacts:
    project_key: str
    viewer_user_id: int
    viewer_pseudonym: str
    adjudicator_not_annotator: bool  # current project rule
    versions: list[rules.Version]
    accepted_without_review: frozenset[str]  # document ids
    assignments: list[rules.AssignmentFact]  # revoked included
    rounds: list[RoundFact]
    submission_counts: dict[str, int]  # document_id -> count
    selected_submissions: dict[str, SubmissionFact]  # submission_id -> fact
    # (assignment_id, document_id, reviewer pseudonym)
    open_translation_reviews: list[tuple[int, str, str]]
    reports: dict[str, ReportFact]  # report_id -> fact
    final_state: dict[str, Any]  # derive_final_state output
    # (case, language) -> final selection row + selected_by (pseudonym)
    selections: dict[tuple[str, str], dict[str, Any]]
    last_activity: dict[str, datetime]  # document_id -> latest
    selection_activity: dict[
        tuple[str, str], datetime
    ]  # (case, language) -> updated_at
    # (case, language) -> every problem report of the row, newest first
    row_reports: dict[tuple[str, str], list[dict[str, Any]]] = field(
        default_factory=dict
    )
    # (case, language) -> every question to the lead of the row (issue 597)
    row_questions: dict[tuple[str, str], list[dict[str, Any]]] = field(
        default_factory=dict
    )
    # Work plan: effective flags per row, stored plan revision per case (a
    # case missing here has revision 1) and discard record per document.
    plan: dict[RowKey, PlanFlags] = field(default_factory=dict)
    revisions: dict[str, int] = field(default_factory=dict)
    discarded: dict[str, dict[str, Any]] = field(default_factory=dict)
    # document id -> newest acceptance record (``work_plan_store.acceptances``)
    acceptances: dict[str, dict[str, Any]] = field(default_factory=dict)
    # document id -> upload record of a version uploaded from the text card
    # (issue 341 a, ``version_uploads.uploads``)
    uploads: dict[str, dict[str, Any]] = field(default_factory=dict)
    # document id -> record of the editorial correction that made the
    # version (issue 453, ``editorial_corrections.editorial_corrections``)
    editorial_corrections: dict[str, dict[str, Any]] = field(default_factory=dict)
    # document id -> the lead's decision on a query that accepted the version
    # (issue 483, ``query_decisions.query_decisions``)
    query_decisions: dict[str, dict[str, Any]] = field(default_factory=dict)
    annotations_per_text: int = 1
    rule_on: bool = True  # annotate_accepted_translations_only
    # user id -> PersonRefView fields (lead viewer: display names included)
    people: dict[int, dict[str, Any]] = field(default_factory=dict)
    # pseudonym -> PersonRefView fields (authors of the selected submissions)
    people_by_pseudonym: dict[str, dict[str, Any]] = field(default_factory=dict)
    # pseudonym -> user id of the selected submissions' authors (Final cell)
    author_ids: dict[str, int] = field(default_factory=dict)
    # False only for undecided rows (VD3): the stored plan row is not decided
    # and the project currently imports with "Nothing planned". Rows missing
    # here are decided.
    decided: dict[RowKey, bool] = field(default_factory=dict)
    # document id -> latest translation review (Review cell people and time)
    latest_reviews: dict[str, ReviewRecord] = field(default_factory=dict)
    # assignment id -> reason of the correction request of its active round
    # (Review "re_review" line 2, D26)
    correction_reasons: dict[int, str] = field(default_factory=dict)
    # assignment id -> that request: reason, requested_at and the lead's
    # additions (issue 483; the reviewer row of the text card)
    correction_requests: dict[int, dict[str, Any]] = field(default_factory=dict)
    # assignment id -> finding count of its last submission
    findings: dict[int, int] = field(default_factory=dict)
    # (case, language) -> newest event on the row not caused by the viewer
    # (NEW, spec "New-item signal"); the viewer's stored visit baseline
    # (None before the first visit: nothing is NEW).
    others_activity: dict[tuple[str, str], datetime] = field(default_factory=dict)
    baseline_at: datetime | None = None
    # Text changes (V5): every text-change resolution of the project, in
    # decision order; last submission per submitted annotate assignment
    # (rule 3b); unresolved source-change obligations per translation
    # document, oldest source step first (rule 6a), unfiltered, because
    # ``derive_final_state`` keeps them only for chains with a final or work.
    resolutions: list[ResolutionFact] = field(default_factory=list)
    last_submissions: dict[int, str] = field(default_factory=dict)
    source_obligations: dict[str, tuple[SourceObligationFact, ...]] = field(
        default_factory=dict
    )
    # document id -> its latest submitted consolidation if that one passes
    # the "guidelines unclear" pre-check (``load_consolidation_flags``).
    consolidation_flags: dict[str, FlaggedConsolidation] = field(default_factory=dict)
    # Annotation mode facts (spec 2026-10-23 §1, plan "Pure rule"): proposals
    # of the newest proposal set per document; the project setting; the plan
    # overrides per row; annotation submissions per document as
    # (recorded_at, annotation mode), oldest first.
    proposal_counts: dict[str, int] = field(default_factory=dict)
    # The same on the editable layers: the targets a carry of work from
    # proposals needs (``work_rounds.target_proposals``, #414).
    carry_proposal_counts: dict[str, int] = field(default_factory=dict)
    # Issue 650: documents whose re-anchored proposals wait for a check
    # (needs-review items), on any layer and on the editable layers. Work
    # from proposals goes there as it goes to proposals; counts leave them out.
    review_items: frozenset[str] = frozenset()
    carry_review_items: frozenset[str] = frozenset()
    project_mode: AnnotationMode = "proposals"
    mode_overrides: dict[RowKey, AnnotationMode] = field(default_factory=dict)
    annotation_submissions: dict[str, list[tuple[datetime, AnnotationMode]]] = field(
        default_factory=dict
    )
    # Submissions discarded by an annotation-mode change, per document (#109).
    discarded_counts: dict[str, int] = field(default_factory=dict)
    # Texts with an unrestored annotation-mode change: it may have revoked
    # unsubmitted assignments only, so no submission counts as discarded.
    mode_changes: frozenset[RowKey] = frozenset()
    # Issue 422: texts whose "Annotations per text" overrides the project's.
    per_text_overrides: dict[tuple[str, str], int] = field(default_factory=dict)
    # Issue 464: texts a lead paused, with the reason, the lead and the time.
    lead_pauses: dict[tuple[str, str], TextPause] = field(default_factory=dict)
    # Issue 337: the newest imported proposal set per document and the facts
    # of these sets and of the sets the rounds started from.
    newest_sets: dict[str, int] = field(default_factory=dict)
    proposal_sets: dict[int, ProposalSetFact] = field(default_factory=dict)
    # Issue 484: typography hints of the newest version of each chain that
    # has any (document id -> count); computed, never stored.
    typography_hints: dict[str, int] = field(default_factory=dict)
    # Issue 543: the tasks a typo fix made for moved annotations, by task.
    typo_fix_moves: dict[int, TypoFixMove] = field(default_factory=dict)
    # Issue 545: assignment id -> when its translation review was last
    # submitted (the History line's time).
    review_submitted_at: dict[int, datetime] = field(default_factory=dict)

    def per_text(self, key: tuple[str, str]) -> int:
        """The effective "Annotations per text" of the text ``key`` (issue 422)."""
        return self.per_text_overrides.get(key, self.annotations_per_text)


def load_last_activity(
    conn: Connection, pid: int
) -> tuple[dict[str, datetime], dict[tuple[str, str], datetime]]:
    """Latest activity per document and final-selection change per row.

    Sources are those of the spec section "Last activity". Imports are not
    activity, and ``documents`` has no creation time.
    """
    sources = union_all(
        select(
            AssignmentRow.document_id.label("document_id"),
            func.greatest(
                AssignmentRow.created_at,
                AssignmentRow.updated_at,
                AssignmentRow.revoked_at,
            ).label("at"),
        ).where(AssignmentRow.project_id == pid),
        select(DraftRow.document_id, DraftRow.updated_at).where(
            DraftRow.project_id == pid
        ),
        select(AssignmentRow.document_id, TranslationReviewDraftRow.updated_at)
        .join(
            AssignmentRow, AssignmentRow.id == TranslationReviewDraftRow.assignment_id
        )
        .where(AssignmentRow.project_id == pid),
        select(WorkRoundRow.document_id, WorkRoundRow.created_at).where(
            WorkRoundRow.project_id == pid
        ),
        select(SubmissionRow.document_id, SubmissionRow.recorded_at).where(
            SubmissionRow.project_id == pid
        ),
        select(TranslationReviewRow.document_id, TranslationReviewRow.created_at).where(
            TranslationReviewRow.project_id == pid
        ),
        select(
            ReviewObligationResolutionRow.payload["cause"]["document_id"].astext,
            ReviewObligationResolutionRow.created_at,
        ).where(ReviewObligationResolutionRow.project_id == pid),
        select(AssignmentRow.document_id, ProblemReportRow.created_at)
        .join(AssignmentRow, AssignmentRow.id == ProblemReportRow.assignment_id)
        .where(ProblemReportRow.project_id == pid),
        select(AssignmentRow.document_id, TaskHoldRow.created_at)
        .join(AssignmentRow, AssignmentRow.id == TaskHoldRow.assignment_id)
        .where(TaskHoldRow.project_id == pid),
        select(AssignmentRow.document_id, ProblemReportEventRow.created_at)
        .join(
            ProblemReportRow,
            ProblemReportRow.report_id == ProblemReportEventRow.report_id,
        )
        .join(AssignmentRow, AssignmentRow.id == ProblemReportRow.assignment_id)
        .where(ProblemReportEventRow.project_id == pid),
        # Issue 545: what a lead did to the text's versions - a version
        # accepted, fixed ("Fix typos…"), uploaded or discarded, and a
        # decision on a query (on the queried and on the accepted version).
        # An acceptance that came with the package is an import, no activity.
        select(
            TranslationAcceptanceRow.document_id, TranslationAcceptanceRow.accepted_at
        ).where(
            TranslationAcceptanceRow.project_id == pid,
            TranslationAcceptanceRow.source != "package",
        ),
        select(
            EditorialCorrectionRow.document_id, EditorialCorrectionRow.corrected_at
        ).where(EditorialCorrectionRow.project_id == pid),
        select(
            TranslationVersionUploadRow.document_id,
            TranslationVersionUploadRow.uploaded_at,
        ).where(TranslationVersionUploadRow.project_id == pid),
        select(DiscardedVariantRow.document_id, DiscardedVariantRow.discarded_at).where(
            DiscardedVariantRow.project_id == pid
        ),
        select(QueryDecisionRow.document_id, QueryDecisionRow.decided_at).where(
            QueryDecisionRow.project_id == pid
        ),
        select(
            QueryDecisionRow.accepted_document_id, QueryDecisionRow.decided_at
        ).where(QueryDecisionRow.project_id == pid),
    ).subquery()
    documents = {
        row.document_id: row.at
        for row in conn.execute(
            select(sources.c.document_id, func.max(sources.c.at).label("at"))
            .where(sources.c.document_id.is_not(None), sources.c.at.is_not(None))
            .group_by(sources.c.document_id)
        )
    }
    selections = {
        (row.case_id, row.language): row.updated_at
        for row in conn.execute(
            select(
                FinalSelectionRow.case_id,
                FinalSelectionRow.language,
                FinalSelectionRow.updated_at,
            ).where(FinalSelectionRow.project_id == pid)
        )
    }
    return documents, selections


# Audit actions that change a version's review state (lead overrides).
_STATUS_ACTIONS = ("variant.status_override", "translation.accept_external_review")


def load_others_activity(
    conn: Connection, pid: int, viewer_user_id: int
) -> dict[tuple[str, str], datetime]:
    """Newest event per row not caused by ``viewer_user_id`` (spec VD6).

    Events: import (``work_plan.import`` rows), correction and review decision
    (``translation_reviews``, lead status overrides), submission, problem
    report, hold, assignment or revocation by someone else, and text-change
    resolutions (``decided_by`` NULL = system carry, V8). An event without an
    actor (system, imported submission) is never the viewer's.
    """
    submitter = (
        select(UserRow.id)
        .where(UserRow.pseudonym == SubmissionRow.annotator_id)
        .scalar_subquery()
    )
    by_document = union_all(
        select(
            AssignmentRow.document_id.label("document_id"),
            AssignmentRow.created_at.label("at"),
            AssignmentRow.created_by.label("actor"),
        ).where(AssignmentRow.project_id == pid),
        select(
            AssignmentRow.document_id,
            AssignmentRow.revoked_at,
            AssignmentRow.revoked_by,
        ).where(AssignmentRow.project_id == pid, AssignmentRow.revoked_at.is_not(None)),
        select(SubmissionRow.document_id, SubmissionRow.recorded_at, submitter).where(
            SubmissionRow.project_id == pid
        ),
        select(
            TranslationReviewRow.document_id,
            TranslationReviewRow.created_at,
            TranslationReviewRow.reviewer_user_id,
        ).where(TranslationReviewRow.project_id == pid),
        select(
            AuditEventRow.target_id, AuditEventRow.at, AuditEventRow.actor_user_id
        ).where(
            AuditEventRow.project_id == pid,
            AuditEventRow.target_type == "document",
            AuditEventRow.action.in_(_STATUS_ACTIONS),
        ),
        select(
            AssignmentRow.document_id,
            ProblemReportRow.created_at,
            ProblemReportRow.reporter_id,
        )
        .join(AssignmentRow, AssignmentRow.id == ProblemReportRow.assignment_id)
        .where(ProblemReportRow.project_id == pid),
        select(
            AssignmentRow.document_id, TaskHoldRow.created_at, TaskHoldRow.created_by
        )
        .join(AssignmentRow, AssignmentRow.id == TaskHoldRow.assignment_id)
        .where(TaskHoldRow.project_id == pid),
        select(
            TextChangeResolutionRow.to_document_id,
            TextChangeResolutionRow.decided_at,
            TextChangeResolutionRow.decided_by,
        ).where(TextChangeResolutionRow.project_id == pid),
    ).subquery()
    imports = (
        select(
            AuditEventRow.at.label("at"),
            AuditEventRow.actor_user_id.label("actor"),
            func.jsonb_array_elements(AuditEventRow.details["rows"], type_=JSONB).label(
                "item"
            ),
        )
        .where(
            AuditEventRow.project_id == pid,
            AuditEventRow.action == "work_plan.import",
        )
        .subquery()
    )
    events = union_all(
        select(
            DocumentRow.case_id.label("case_id"),
            DocumentRow.language.label("language"),
            by_document.c.at.label("at"),
            by_document.c.actor.label("actor"),
        ).join(
            by_document,
            and_(
                DocumentRow.project_id == pid,
                DocumentRow.document_id == by_document.c.document_id,
            ),
        ),
        select(
            imports.c.item["case_id"].astext,
            imports.c.item["language"].astext,
            imports.c.at,
            imports.c.actor,
        ),
    ).subquery()
    return {
        (row.case_id, row.language): row.at
        for row in conn.execute(
            select(
                events.c.case_id, events.c.language, func.max(events.c.at).label("at")
            )
            .where(
                events.c.at.is_not(None),
                events.c.actor.is_distinct_from(viewer_user_id),
            )
            .group_by(events.c.case_id, events.c.language)
        )
    }


def _versions(conn: Connection, pid: int) -> list[rules.Version]:
    decisions = latest_review_decisions(conn, pid)
    typo_fixes = work_plan_store.counted_typo_fixes(conn, pid)
    return [
        rules.Version(
            document_id=row.document_id,
            case_id=row.case_id,
            language=row.language,
            external_id=row.external_id,
            version=row.version,
            origin=row.origin,
            derived_from=row.derived_from,
            translation=row.translation,
            translation_status=row.translation_status,
            position=row.position,
            latest_decision=decisions.get(row.document_id),
            typo_fix_counts=row.document_id in typo_fixes,
        )
        for row in conn.execute(
            select(
                DocumentRow.document_id,
                DocumentRow.case_id,
                DocumentRow.language,
                DocumentRow.external_id,
                DocumentRow.version,
                DocumentRow.origin,
                DocumentRow.derived_from,
                DocumentRow.translation,
                DocumentRow.translation_status,
                DocumentRow.position,
            )
            .where(DocumentRow.project_id == pid)
            .order_by(DocumentRow.position.nulls_last(), DocumentRow.document_id)
        )
    ]


def _accepted_without_review(conn: Connection, pid: int) -> frozenset[str]:
    """Accepted documents whose latest status writer is a manual override.

    Same rule as the document projection: free-text reasons and the absence
    of a review cannot establish manual acceptance.
    """
    latest = (
        select(AuditEventRow.target_id, AuditEventRow.action)
        .join(
            DocumentRow,
            and_(
                DocumentRow.project_id == AuditEventRow.project_id,
                DocumentRow.document_id == AuditEventRow.target_id,
            ),
        )
        .where(
            AuditEventRow.project_id == pid,
            AuditEventRow.target_type == "document",
            AuditEventRow.action.in_(["variant.status_override", "translation.review"]),
            DocumentRow.translation_status == "accepted",
        )
        .distinct(AuditEventRow.target_id)
        .order_by(AuditEventRow.target_id, AuditEventRow.id.desc())
    )
    return frozenset(
        row.target_id
        for row in conn.execute(latest)
        if row.action == "variant.status_override"
    )


def _assignments(conn: Connection, pid: int) -> list[rules.AssignmentFact]:
    confirmed = frozenset(
        conn.execute(
            select(AuditEventRow.target_id).where(
                AuditEventRow.project_id == pid,
                AuditEventRow.target_type == "assignment",
                AuditEventRow.action == "assignment.unreviewed_translation",
            )
        ).scalars()
    )
    paused = paused_texts(conn, pid)

    def by_lead(row: Any) -> bool:
        return row.status != "submitted" and (row.case_id, row.language) in paused

    return [
        rules.AssignmentFact(
            assignment_id=row.id,
            document_id=row.document_id,
            task=row.task,
            status=row.status,
            held=row.held or by_lead(row),
            lead_paused=by_lead(row),
            report_held=row.held,
            revoked=row.revoked_at is not None,
            pseudonym=row.pseudonym,
            user_id=row.user_id,
            active_round_id=row.active_round_id,
            lead_correction=row.lead_correction,
            created_at=row.created_at,
            created_by=row.created_by,
            annotation_mode=row.annotation_mode,
            submitted_work=row.last_submission_id is not None and row.live_submission,
            unreviewed_translation=str(row.id) in confirmed,
            saved_since_reopen=row.started_at is not None,
        )
        for row in conn.execute(
            select(
                AssignmentRow.id,
                AssignmentRow.document_id,
                AssignmentRow.task,
                AssignmentRow.status,
                AssignmentRow.held,
                AssignmentRow.revoked_at,
                AssignmentRow.user_id,
                AssignmentRow.active_round_id,
                AssignmentRow.lead_correction,
                AssignmentRow.created_at,
                AssignmentRow.created_by,
                AssignmentRow.annotation_mode,
                AssignmentRow.started_at,
                AssignmentRow.last_submission_id,
                live_submission_ref(
                    AssignmentRow.project_id, AssignmentRow.last_submission_id
                ).label("live_submission"),
                UserRow.pseudonym,
                DocumentRow.case_id,
                DocumentRow.language,
            )
            .join(UserRow, UserRow.id == AssignmentRow.user_id)
            .join(
                DocumentRow,
                and_(
                    DocumentRow.project_id == AssignmentRow.project_id,
                    DocumentRow.document_id == AssignmentRow.document_id,
                ),
            )
            .where(AssignmentRow.project_id == pid)
            .order_by(AssignmentRow.id)
        )
    ]


def _rounds(conn: Connection, pid: int) -> list[RoundFact]:
    return [
        RoundFact(
            round_id=row.round_id,
            assignment_id=row.assignment_id,
            predecessor_round_id=row.predecessor_round_id,
            document_id=row.document_id,
            kind=row.kind,
            mode=row.mode,
            state=row.state,
            latest_submission_id=row.latest_submission_id,
            author_pseudonym=row.annotator_id,
            proposal_set_id=row.proposal_set_id,
        )
        for row in conn.execute(
            select(
                WorkRoundRow.proposal_set_id,
                WorkRoundRow.round_id,
                WorkRoundRow.assignment_id,
                WorkRoundRow.predecessor_round_id,
                WorkRoundRow.document_id,
                WorkRoundRow.kind,
                WorkRoundRow.mode,
                WorkRoundRow.annotator_id,
                WorkRoundStateRow.state,
                WorkRoundStateRow.latest_submission_id,
            )
            .join(
                WorkRoundStateRow, WorkRoundStateRow.round_id == WorkRoundRow.round_id
            )
            .where(WorkRoundRow.project_id == pid)
            .order_by(WorkRoundRow.created_at, WorkRoundRow.round_id)
        )
    ]


def _tool(actors: Sequence[Any]) -> tuple[str | None, str | None]:
    """Name and version of the set's first tool actor."""
    for actor in actors:
        if isinstance(actor, dict) and actor.get("kind") == "tool":
            return actor.get("name"), actor.get("version")
    return None, None


def _proposal_set_facts(conn: Connection, pid: int, *, summary: bool) -> dict[str, Any]:
    """``newest_sets`` and ``proposal_sets`` of ``RowFacts`` (issue 337).

    The newest set of a document is the one its proposals rank first
    (``proposal_queries``): the highest set id; seed proposals have none.
    """
    if summary:
        return {}
    newest = {
        row.document_id: row.set_id
        for row in conn.execute(
            select(
                AnnotationSnapshotRow.document_id,
                func.max(ProposalAnnotationRow.proposal_set_id).label("set_id"),
            )
            .join(
                AnnotationSnapshotRow,
                and_(
                    ProposalAnnotationRow.project_id
                    == AnnotationSnapshotRow.project_id,
                    ProposalAnnotationRow.annotation_id
                    == AnnotationSnapshotRow.annotation_id,
                    ProposalAnnotationRow.version == AnnotationSnapshotRow.version,
                ),
            )
            .where(ProposalAnnotationRow.project_id == pid)
            .group_by(AnnotationSnapshotRow.document_id)
        )
        if row.set_id is not None
    }
    used = conn.execute(
        select(WorkRoundRow.proposal_set_id)
        .where(
            WorkRoundRow.project_id == pid,
            WorkRoundRow.proposal_set_id.is_not(None),
        )
        .distinct()
    ).scalars()
    ids = sorted({*newest.values(), *used})
    if not ids:
        return {"newest_sets": newest}
    counts = dict(
        conn.execute(
            select(ProposalAnnotationRow.proposal_set_id, func.count())
            .where(
                ProposalAnnotationRow.project_id == pid,
                ProposalAnnotationRow.proposal_set_id.in_(ids),
            )
            .group_by(ProposalAnnotationRow.proposal_set_id)
        )
        .tuples()
        .all()
    )
    sets = {}
    for row in conn.execute(
        select(
            ProposalSetRow.id,
            ProposalSetRow.document_id,
            ProposalSetRow.imported_at,
            ProposalSetRow.actors,
        ).where(ProposalSetRow.project_id == pid, ProposalSetRow.id.in_(ids))
    ):
        tool, version = _tool(row.actors)
        sets[row.id] = ProposalSetFact(
            set_id=row.id,
            document_id=row.document_id,
            imported_at=row.imported_at,
            tool=tool,
            tool_version=version,
            proposal_count=counts.get(row.id, 0),
        )
    return {"newest_sets": newest, "proposal_sets": sets}


def _submission_counts(conn: Connection, pid: int) -> dict[str, int]:
    return {
        row.document_id: row.total
        for row in conn.execute(
            select(SubmissionRow.document_id, func.count().label("total"))
            .where(SubmissionRow.project_id == pid, live_submission())
            .group_by(SubmissionRow.document_id)
        )
    }


def _selected_submissions(conn: Connection, pid: int) -> dict[str, SubmissionFact]:
    """The final results' submissions; a typo-fix copy with the time the
    person submitted (issue 575)."""
    named = select(FinalSelectionRow.submission_id).where(
        FinalSelectionRow.project_id == pid
    )
    rows = conn.execute(
        select(
            SubmissionRow.submission_id,
            SubmissionRow.document_id,
            SubmissionRow.annotator_id,
            SubmissionRow.recorded_at,
            SubmissionRow.mode,
            RoundSubmissionBindingRow.round_id,
        )
        .outerjoin(
            RoundSubmissionBindingRow,
            and_(
                RoundSubmissionBindingRow.project_id == SubmissionRow.project_id,
                RoundSubmissionBindingRow.submission_id == SubmissionRow.submission_id,
            ),
        )
        .where(
            SubmissionRow.project_id == pid,
            SubmissionRow.submission_id.in_(named),
        )
    ).all()
    submitted_at = submission_order_times(
        conn, pid, {row.submission_id: row.recorded_at for row in rows}
    )
    return {
        row.submission_id: SubmissionFact(
            submission_id=row.submission_id,
            document_id=row.document_id,
            annotator_id=row.annotator_id,
            recorded_at=submitted_at[row.submission_id],
            mode=row.mode,
            round_id=row.round_id,
        )
        for row in rows
    }


def _open_translation_reviews(conn: Connection, pid: int) -> list[tuple[int, str, str]]:
    return [
        (row.id, row.document_id, row.pseudonym)
        for row in conn.execute(
            select(AssignmentRow.id, AssignmentRow.document_id, UserRow.pseudonym)
            .join(UserRow, UserRow.id == AssignmentRow.user_id)
            .where(
                AssignmentRow.project_id == pid,
                AssignmentRow.task == "translation_review",
                AssignmentRow.revoked_at.is_(None),
                AssignmentRow.status != "submitted",
            )
            .order_by(AssignmentRow.id)
        )
    ]


def _reports(conn: Connection, pid: int) -> dict[str, ReportFact]:
    """Every report of the project; text is visible because the viewer leads."""
    paused = (
        exists()
        .where(
            TaskHoldRow.assignment_id == ProblemReportRow.assignment_id,
            TaskHoldStateRow.hold_id == TaskHoldRow.hold_id,
            TaskHoldStateRow.active.is_(True),
        )
        .label("paused")
    )
    return {
        row.report_id: ReportFact(
            report_id=row.report_id,
            assignment_id=row.assignment_id,
            excerpt=row.reason[:EXCERPT_LENGTH],
            reporter_label=row.pseudonym,
            created_at=row.created_at,
            task_state="paused" if row.paused else "resumed",
            reporter_id=row.reporter_id,
            kind=row.kind,
        )
        for row in conn.execute(
            select(
                ProblemReportRow.report_id,
                ProblemReportRow.assignment_id,
                ProblemReportRow.reason,
                ProblemReportRow.created_at,
                ProblemReportRow.reporter_id,
                ProblemReportRow.kind,
                UserRow.pseudonym,
                paused,
            )
            .join(
                ProblemReportStateRow,
                ProblemReportStateRow.report_id == ProblemReportRow.report_id,
            )
            .join(UserRow, UserRow.id == ProblemReportRow.reporter_id)
            # Issue 553: questions to the lead are not text problems; they
            # come along with their kind (issue 597), and only an
            # OPEN_PROBLEM_REPORT cause, never a question, names a report.
            .where(ProblemReportRow.project_id == pid)
        )
    }


def _selections(conn: Connection, pid: int) -> dict[tuple[str, str], dict[str, Any]]:
    return {
        (row["case_id"], row["language"]): dict(row)
        for row in conn.execute(
            select(FinalSelectionRow, UserRow.pseudonym.label("selected_by"))
            .join(UserRow, UserRow.id == FinalSelectionRow.actor_id)
            .where(FinalSelectionRow.project_id == pid)
        ).mappings()
    }


def _decided(conn: Connection, pid: int) -> dict[RowKey, bool]:
    """Undecided rows (VD3): stored ``decided`` false under "Nothing planned"."""
    import_plan = conn.execute(
        select(ProjectRow.import_plan).where(ProjectRow.id == pid)
    ).scalar_one()
    if import_plan != "nothing":
        return {}
    return {
        key: False
        for key, decided in work_plan_store.decided_rows(conn, pid).items()
        if not decided
    }


def _latest_reviews(conn: Connection, pid: int) -> dict[str, ReviewRecord]:
    return {
        row.document_id: ReviewRecord(
            reviewer_id=row.reviewer_user_id,
            decided_at=row.created_at,
            decision=row.decision,
        )
        for row in conn.execute(
            select(
                TranslationReviewRow.document_id,
                TranslationReviewRow.reviewer_user_id,
                TranslationReviewRow.created_at,
                TranslationReviewRow.decision,
            )
            .where(TranslationReviewRow.project_id == pid)
            .distinct(TranslationReviewRow.document_id)
            .order_by(
                TranslationReviewRow.document_id,
                TranslationReviewRow.created_at.desc(),
                TranslationReviewRow.id.desc(),
            )
        )
    }


def _review_submitted_at(conn: Connection, pid: int) -> dict[int, datetime]:
    """Per translation review task: when its newest review was submitted."""
    return {
        int(row.assignment_id): row.created_at
        for row in conn.execute(
            select(TranslationReviewRow.assignment_id, TranslationReviewRow.created_at)
            .where(TranslationReviewRow.project_id == pid)
            .distinct(TranslationReviewRow.assignment_id)
            .order_by(
                TranslationReviewRow.assignment_id,
                TranslationReviewRow.created_at.desc(),
                TranslationReviewRow.id.desc(),
            )
        )
    }


def _correction_requests(
    conn: Connection, pid: int, assignments: list[rules.AssignmentFact]
) -> dict[int, dict[str, Any]]:
    """Each correction request (``translation.correction_requested``) whose
    round is still the assignment's active round: its reason, when it was
    sent and the lead's additions to the reason (issue 483), oldest first,
    with ``added_by`` as a user id."""
    from ontotator.assignments.service import correction_reason_additions

    active = {
        str(item.assignment_id): item.active_round_id
        for item in assignments
        if item.task == "translation_review" and item.active_round_id is not None
    }
    requests: dict[int, dict[str, Any]] = {}
    for row in conn.execute(
        select(AuditEventRow.target_id, AuditEventRow.at, AuditEventRow.details)
        .where(
            AuditEventRow.project_id == pid,
            AuditEventRow.action == "translation.correction_requested",
            AuditEventRow.target_type == "assignment",
        )
        .order_by(AuditEventRow.id)
    ):
        details = row.details or {}
        round_id = active.get(row.target_id)
        if round_id is not None and details.get("round_id") == round_id:
            requests[int(row.target_id)] = {
                "reason": str(details.get("reason") or ""),
                "requested_at": row.at,
                "additions": [],
            }
    additions = correction_reason_additions(
        conn, {aid: active[str(aid)] for aid in requests}
    )
    for aid, items in additions.items():
        requests[aid]["additions"] = [
            {"note": note, "added_at": at, "added_by": by} for at, note, by in items
        ]
    return requests


def _findings(conn: Connection, pid: int) -> dict[int, int]:
    """Finding count of the last submission of each submitted annotate
    assignment (the only ones the Annotation cell reads; restricting the
    join keeps the payloads of other tasks undetoasted)."""
    return {
        row.id: int(row.findings)
        for row in conn.execute(
            select(
                AssignmentRow.id,
                func.coalesce(
                    func.jsonb_array_length(SubmissionRow.payload["snapshots"]), 0
                ).label("findings"),
            )
            .join(
                SubmissionRow,
                and_(
                    SubmissionRow.project_id == AssignmentRow.project_id,
                    SubmissionRow.submission_id == AssignmentRow.last_submission_id,
                ),
            )
            .where(
                AssignmentRow.project_id == pid,
                AssignmentRow.task == "annotate",
                AssignmentRow.status == "submitted",
                AssignmentRow.held.is_(False),
                AssignmentRow.revoked_at.is_(None),
                live_submission(),
            )
        )
    }


def _resolutions(conn: Connection, pid: int) -> list[ResolutionFact]:
    return [
        ResolutionFact(
            assignment_id=row.assignment_id,
            submission_id=row.submission_id,
            resolution=row.resolution,
            from_document_id=row.from_document_id,
            to_document_id=row.to_document_id,
            lapsed=row.lapsed,
            decided_at=row.decided_at,
        )
        for row in conn.execute(
            select(
                TextChangeResolutionRow.assignment_id,
                TextChangeResolutionRow.submission_id,
                TextChangeResolutionRow.resolution,
                TextChangeResolutionRow.from_document_id,
                TextChangeResolutionRow.to_document_id,
                carry_lapsed().label("lapsed"),
                TextChangeResolutionRow.decided_at,
            )
            .where(TextChangeResolutionRow.project_id == pid)
            .order_by(TextChangeResolutionRow.id)
        )
    ]


def _last_submissions(conn: Connection, pid: int) -> dict[int, str]:
    """Last submission of each submitted annotate assignment (rule 3b)."""
    return {
        row.id: row.last_submission_id
        for row in conn.execute(
            select(AssignmentRow.id, AssignmentRow.last_submission_id).where(
                AssignmentRow.project_id == pid,
                AssignmentRow.task == "annotate",
                AssignmentRow.status == "submitted",
                AssignmentRow.last_submission_id.is_not(None),
                live_submission_ref(
                    AssignmentRow.project_id, AssignmentRow.last_submission_id
                ),
            )
        )
    }


def _source_obligations(
    causes: Iterable[Mapping[str, Any]],
) -> dict[str, tuple[SourceObligationFact, ...]]:
    result: dict[str, list[SourceObligationFact]] = {}
    for cause in causes:
        if cause["code"] != "SOURCE_UPDATE_UNREVIEWED":
            continue
        result.setdefault(cause["document_id"], []).append(
            SourceObligationFact(
                cause_id=cause["cause_id"],
                cause_revision=cause.get("cause_revision", 1),
                old_source_document_id=cause["old_source_document_id"],
            )
        )
    return {document_id: tuple(items) for document_id, items in result.items()}


def _mode_overrides(conn: Connection, pid: int) -> dict[RowKey, AnnotationMode]:
    """Per-row annotation mode overrides of the work plan (NULL = project)."""
    return {
        RowKey(row.case_id, row.language): row.annotation_mode
        for row in conn.execute(
            select(
                WorkPlanFlagsRow.case_id,
                WorkPlanFlagsRow.language,
                WorkPlanFlagsRow.annotation_mode,
            ).where(
                WorkPlanFlagsRow.project_id == pid,
                WorkPlanFlagsRow.annotation_mode.is_not(None),
            )
        )
    }


def _annotation_submissions(
    conn: Connection, pid: int
) -> dict[str, list[tuple[datetime, AnnotationMode]]]:
    """Annotation submissions per document as (recorded_at, annotation mode),
    oldest first; with or without an assignment (plan "Pure rule" 1)."""
    found: dict[str, list[tuple[datetime, AnnotationMode]]] = {}
    for row in conn.execute(
        select(SubmissionRow.document_id, SubmissionRow.recorded_at, SubmissionRow.mode)
        .where(
            SubmissionRow.project_id == pid,
            SubmissionRow.mode.in_(list(SUBMISSION_MODES)),
            live_submission(),
        )
        .order_by(SubmissionRow.recorded_at)
    ):
        found.setdefault(row.document_id, []).append(
            (row.recorded_at, SUBMISSION_MODES[row.mode])
        )
    return found


def _discarded_counts(conn: Connection, pid: int) -> dict[str, int]:
    """Discarded submissions per document (a mode change, restorable)."""
    return {
        row.document_id: int(row.total)
        for row in conn.execute(
            select(SubmissionRow.document_id, func.count().label("total"))
            .join(
                DiscardedSubmissionRow,
                and_(
                    DiscardedSubmissionRow.project_id == SubmissionRow.project_id,
                    DiscardedSubmissionRow.submission_id == SubmissionRow.submission_id,
                ),
            )
            .where(SubmissionRow.project_id == pid)
            .group_by(SubmissionRow.document_id)
        )
    }


def _unrestored_mode_changes(conn: Connection, pid: int) -> frozenset[RowKey]:
    """Texts whose annotation-mode change is not restored yet (restorable or
    not; the card asks for the details)."""
    return frozenset(
        RowKey(row.case_id, row.language)
        for row in conn.execute(
            select(AnnotationModeChangeRow.case_id, AnnotationModeChangeRow.language)
            .where(
                AnnotationModeChangeRow.project_id == pid,
                AnnotationModeChangeRow.restored_at.is_(None),
            )
            .distinct()
        )
    )


def _draft_decisions(conn: Connection, pid: int, round_id: str) -> list[ReviewDecision]:
    """The decisions of the round's live draft, read like
    ``consolidation._draft``: nothing decided while no draft exists (a read
    never creates one)."""
    key = conn.execute(
        select(WorkRoundRow.workspace_key).where(
            WorkRoundRow.project_id == pid, WorkRoundRow.round_id == round_id
        )
    ).scalar_one_or_none()
    if key is None:
        return []
    return [
        ReviewDecision.model_validate(payload)
        for payload in conn.execute(
            select(ReviewDecisionRow.payload)
            .join(DraftRow, DraftRow.id == ReviewDecisionRow.draft_id)
            .where(
                DraftRow.project_id == pid,
                DraftRow.draft_key == _key_str(WorkspaceKey.model_validate(key)),
            )
            .order_by(ReviewDecisionRow.position)
        ).scalars()
    ]


def fill_consolidation_progress(
    conn: Connection, pid: int, facts: RowFacts, page: Mapping[str, Any]
) -> None:
    """``consolidation_progress`` of the page's shown rows whose active work
    holds an editable consolidation round. Runs after paging, so only shown
    rows cost queries."""
    rounds = {item.round_id: item for item in facts.rounds}
    active_round = {a.assignment_id: a.active_round_id for a in facts.assignments}
    for group in page["groups"]:
        for row in group["rows"]:
            round_id = next(
                (
                    found
                    for item in row["work"]
                    if item["task"] == "review"
                    and (found := active_round.get(item["assignment_id"])) in rounds
                    and rounds[found].kind == "consolidation"
                    and rounds[found].state == "editable"
                ),
                None,
            )
            if round_id is None:
                continue
            open_count, total = consolidation_progress(
                conn, pid, round_id, _draft_decisions(conn, pid, round_id)
            )
            row["consolidation_progress"] = {
                "round_id": round_id,
                "open": open_count,
                "total": total,
            }


def _user_ids(conn: Connection, pseudonyms: Iterable[str]) -> dict[str, int]:
    """User id per pseudonym (pseudonyms without an account are left out)."""
    wanted = sorted(set(pseudonyms))
    if not wanted:
        return {}
    return {
        row.pseudonym: row.id
        for row in conn.execute(
            select(UserRow.pseudonym, UserRow.id).where(UserRow.pseudonym.in_(wanted))
        )
    }


FactScope = Literal["page", "panel", "summary"]


def load_facts(
    conn: Connection,
    repo: Repository,
    key: str,
    pid: int,
    viewer_user_id: int,
    *,
    scope: FactScope = "page",
) -> RowFacts:
    """All facts of project ``key`` on ``conn``; the caller has authorized it.

    ``scope`` "panel" (the final panel: steps, issues, notes and the Final
    cell) skips the facts only other cells and the NEW signal show: findings,
    others' activity, latest reviews and correction reasons. "summary" (the
    navigation counter: steps only) also skips people and problem-report
    details.
    """
    lean = scope != "page"
    summary = scope == "summary"
    project = conn.execute(
        select(
            ProjectRow.adjudicator_not_annotator,
            ProjectRow.annotate_accepted_translations_only,
            ProjectRow.annotations_per_text,
            ProjectRow.tool_proposal_mode,
            ProjectRow.task_profile,
        ).where(ProjectRow.id == pid)
    ).one()
    viewer = conn.execute(
        select(UserRow.pseudonym).where(UserRow.id == viewer_user_id)
    ).scalar_one()
    last_activity, selection_activity = load_last_activity(conn, pid)
    plan = work_plan_store.effective_plan(conn, pid)
    discarded = work_plan_store.discarded(conn, pid)
    acceptances = work_plan_store.acceptances(conn, pid)
    # Imported here: the upload service builds on the workflow services.
    from ontotator.application.version_uploads import uploads as load_uploads

    uploads = {} if summary else load_uploads(conn, pid)
    from ontotator.application.editorial_corrections import (
        editorial_corrections as load_editorial,
    )

    editorial = {} if summary else load_editorial(conn, pid)
    from ontotator.application.query_decisions import (
        query_decisions as load_query_decisions,
    )

    decided_queries = {} if summary else load_query_decisions(conn, pid)
    versions = _versions(conn, pid)
    assignments = _assignments(conn, pid)
    reports = _reports(conn, pid)
    selected = _selected_submissions(conn, pid)
    latest_reviews = {} if lean else _latest_reviews(conn, pid)
    author_ids = _user_ids(conn, (item.annotator_id for item in selected.values()))
    lead_pauses = paused_texts(conn, pid)
    correction_requests = {} if lean else _correction_requests(conn, pid, assignments)
    moves = (
        {}
        if summary
        else {move.assignment_id: move for move in typo_fix_moves(conn, pid).values()}
    )
    people = (
        {}
        if summary
        else person_refs(
            conn,
            [
                viewer_user_id,
                *(item.user_id for item in assignments),
                *(item.created_by for item in assignments if item.created_by),
                *(
                    move.first_assigned_by
                    for move in moves.values()
                    if move.first_assigned_by is not None
                ),
                *(item.reporter_id for item in reports.values() if item.reporter_id),
                *(
                    item["accepted_by"]
                    for item in acceptances.values()
                    if item["accepted_by"]
                ),
                *(item["discarded_by"] for item in discarded.values()),
                *(
                    item["uploaded_by"]
                    for item in uploads.values()
                    if item["uploaded_by"]
                ),
                *(
                    item["corrected_by"]
                    for item in editorial.values()
                    if item["corrected_by"]
                ),
                *(
                    item["decided_by"]
                    for item in decided_queries.values()
                    if item["decided_by"]
                ),
                *(item.reviewer_id for item in latest_reviews.values()),
                *author_ids.values(),
                *(item.paused_by for item in lead_pauses.values() if item.paused_by),
                *(
                    addition["added_by"]
                    for request in correction_requests.values()
                    for addition in request["additions"]
                    if addition["added_by"]
                ),
            ],
            viewer_id=viewer_user_id,
            viewer_is_lead=True,  # Documents is lead-only
            logins_of_project=pid,
        )
    )
    people_fields = {uid: ref.model_dump() for uid, ref in people.items()}
    # Read once: the final state and the source obligations share them.
    causes = repo.workflow_causes_in(conn, key, pid)
    editable = build_scope(
        TaskProfile.model_validate(project.task_profile), "proposal_check"
    ).editable_layer_ids
    return RowFacts(
        project_key=key,
        viewer_user_id=viewer_user_id,
        viewer_pseudonym=viewer,
        adjudicator_not_annotator=project.adjudicator_not_annotator,
        versions=versions,
        accepted_without_review=_accepted_without_review(conn, pid),
        assignments=assignments,
        rounds=_rounds(conn, pid),
        submission_counts=_submission_counts(conn, pid),
        selected_submissions=selected,
        open_translation_reviews=_open_translation_reviews(conn, pid),
        reports=reports,
        final_state=derive_final_state(
            conn,
            repo,
            key,
            pid,
            plan=plan,
            discarded=frozenset(discarded),
            causes=causes,
        ),
        selections=_selections(conn, pid),
        last_activity=last_activity,
        selection_activity=selection_activity,
        row_reports={}
        if summary
        else load_row_reports(
            conn, pid, {(v.case_id, v.language) for v in versions}, people_fields
        ),
        row_questions={}
        if summary
        else load_row_reports(
            conn,
            pid,
            {(v.case_id, v.language) for v in versions},
            people_fields,
            kind="question",
        ),
        plan=plan,
        revisions=work_plan_store.project_revisions(conn, pid),
        discarded=discarded,
        acceptances=acceptances,
        uploads=uploads,
        editorial_corrections=editorial,
        query_decisions=decided_queries,
        annotations_per_text=project.annotations_per_text,
        rule_on=project.annotate_accepted_translations_only,
        people=people_fields,
        people_by_pseudonym={}
        if summary
        else lead_pseudonym_refs(
            conn,
            (item.annotator_id for item in selected.values()),
            viewer_id=viewer_user_id,
            logins_of_project=pid,
        ),
        author_ids=author_ids,
        decided=_decided(conn, pid),
        latest_reviews=latest_reviews,
        correction_reasons={
            aid: request["reason"] for aid, request in correction_requests.items()
        },
        correction_requests=correction_requests,
        findings={} if lean else _findings(conn, pid),
        others_activity={} if lean else load_others_activity(conn, pid, viewer_user_id),
        baseline_at=None
        if lean
        else documents_visits.baseline(conn, viewer_user_id, pid),
        resolutions=_resolutions(conn, pid),
        last_submissions=_last_submissions(conn, pid),
        source_obligations=_source_obligations(causes),
        consolidation_flags={} if lean else load_consolidation_flags(conn, pid),
        proposal_counts=newest_proposal_counts(conn, pid),
        carry_proposal_counts=newest_proposal_counts(conn, pid, editable),
        review_items=review_item_documents(conn, pid),
        carry_review_items=review_item_documents(conn, pid, editable),
        project_mode=project.tool_proposal_mode,
        mode_overrides=_mode_overrides(conn, pid),
        annotation_submissions=_annotation_submissions(conn, pid),
        discarded_counts=_discarded_counts(conn, pid),
        mode_changes=_unrestored_mode_changes(conn, pid),
        per_text_overrides=per_text_overrides(conn, pid),
        lead_pauses=lead_pauses,
        **_proposal_set_facts(conn, pid, summary=summary),
        typography_hints={}
        if lean
        else typography_hint_counts(
            conn,
            pid,
            (chain.newest.document_id for chain in rules.build_chains(versions)),
        ),
        typo_fix_moves=moves,
        review_submitted_at={} if summary else _review_submitted_at(conn, pid),
    )


class DocumentRowsService:
    def __init__(self, db: Database, actor: Actor, access: Access):
        self.db, self.actor, self.access = db, actor, access
        self.repo = ScopedRepository(db, access, actor)

    def page(self, key: str, query: RowQuery) -> dict[str, Any]:
        with self.db.transaction() as conn:
            pid = authorize_final_results(conn, self.actor, key, exclusive=False)
            facts = load_facts(conn, self.repo, key, pid, self.access.user_id)
            page, ctx = build_page_with_context(facts, query)
            # Final label rule and "k of n match" for the shown rows only
            # (after paging).
            document_row_panel.fill_agreement(conn, pid, ctx, page)
            fill_consolidation_flags(conn, pid, facts.consolidation_flags, page)
            fill_consolidation_progress(conn, pid, facts, page)
            return page

    def case_ids(self, key: str, query: RowQuery) -> dict[str, Any]:
        """Case IDs matching ``query`` in list order (header checkbox)."""
        with self.db.transaction() as conn:
            pid = authorize_final_results(conn, self.actor, key, exclusive=False)
            facts = load_facts(conn, self.repo, key, pid, self.access.user_id)
            ids, total, truncated = case_ids(facts, query)
            return {"case_ids": ids, "total": total, "truncated": truncated}

    def visit(self, key: str, now: datetime | None = None) -> dict[str, Any]:
        """Record an opening of Documents (lead only); returns the baseline.

        ``now`` defaults to the database's transaction time, the clock of
        every event NEW compares with.
        """
        with self.db.transaction() as conn:
            pid = authorize_final_results(conn, self.actor, key, exclusive=False)
            if now is None:
                now = conn.execute(select(func.now())).scalar_one()
            assert now is not None
            baseline_at = documents_visits.record_visit(
                conn, self.access.user_id, pid, now
            )
            return {"baseline_at": baseline_at}

    def summary(self, key: str) -> dict[str, Any]:
        """Navigation counter: rows that need the lead's decision (V10)."""
        with self.db.transaction() as conn:
            pid = authorize_final_results(conn, self.actor, key, exclusive=False)
            facts = load_facts(
                conn, self.repo, key, pid, self.access.user_id, scope="summary"
            )
            return {"needs_decision": needs_decision(facts)}

    def submissions(self, key: str, case_id: str, language: str) -> dict[str, Any]:
        with self.db.transaction() as conn:
            pid = authorize_final_results(conn, self.actor, key, exclusive=False)
            return build_submissions(
                conn, key, pid, case_id, language, self.access.user_id
            )

    def final_panel(self, key: str, case_id: str, language: str) -> dict[str, Any]:
        """Final-result panel of one row (lead only, shared project lock)."""
        with self.db.transaction() as conn:
            pid = authorize_final_results(conn, self.actor, key, exclusive=False)
            facts = load_facts(
                conn, self.repo, key, pid, self.access.user_id, scope="panel"
            )
            return document_row_panel.final_panel(conn, facts, key, case_id, language)
