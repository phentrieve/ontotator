"""API routes for formal editorial correction of submitted annotations (issue 688)."""

from datetime import datetime
from typing import Annotated, Any, Literal, Self

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ontotator.api.encoded_routes import EncodedParameterRoute
from ontotator.api.identity import PrincipalDep
from ontotator.api.routes import get_ontology
from ontotator.application.annotation_editorial_corrections import (
    AnnotationEditorialCorrectionService,
)
from ontotator.auth.audit import Actor
from ontotator.domain.errors import DomainError

router = APIRouter(
    prefix="/api/v1",
    tags=["annotation-editorial-correction"],
    route_class=EncodedParameterRoute,
)


class AnnotationCorrectionSegment(BaseModel):
    """Zero-based Unicode codepoint interval [start, end)."""

    model_config = ConfigDict(extra="forbid")
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class SetSpanCorrectionOperation(BaseModel):
    """Replace the segments of one annotation's mention (copy-on-write if shared)."""

    model_config = ConfigDict(extra="forbid")
    op: Literal["set_span"]
    annotation_id: str = Field(min_length=1)
    segments: list[AnnotationCorrectionSegment] = Field(min_length=1, max_length=50)
    evidence_id: str | None = Field(default=None, min_length=1)


class LinkModifierCorrectionOperation(BaseModel):
    """Set text segments for an existing modifier on an annotation."""

    model_config = ConfigDict(extra="forbid")
    op: Literal["link_modifier"]
    annotation_id: str = Field(min_length=1)
    term_id: str = Field(min_length=1)
    segments: list[AnnotationCorrectionSegment] = Field(min_length=1, max_length=50)


class RemoveDuplicateCorrectionOperation(BaseModel):
    """Remove an annotation that is an exact duplicate of another remaining annotation."""

    model_config = ConfigDict(extra="forbid")
    op: Literal["remove_duplicate"]
    annotation_id: str = Field(min_length=1)


AnnotationCorrectionOperation = Annotated[
    SetSpanCorrectionOperation
    | LinkModifierCorrectionOperation
    | RemoveDuplicateCorrectionOperation,
    Field(discriminator="op"),
]


class AnnotationEditorialCorrectionPreviewRequest(BaseModel):
    """Dry run of formal editorial corrections on a submitted annotation.

    Without operations the dry run only lists the submission's annotations
    (``annotations``) and is not available for confirming."""

    model_config = ConfigDict(extra="forbid")
    operations: list[AnnotationCorrectionOperation] = Field(
        default_factory=list, max_length=200
    )
    allow_partial_words: bool = False


class AnnotationEditorialCorrectionRequest(BaseModel):
    """Confirm formal editorial corrections on a submitted annotation."""

    model_config = ConfigDict(extra="forbid")
    operations: list[AnnotationCorrectionOperation] = Field(
        min_length=1, max_length=200
    )
    reason: str = Field(min_length=1, max_length=2000)
    preview_token: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    allow_partial_words: bool = False

    @model_validator(mode="after")
    def _reason_non_empty(self) -> Self:
        if not self.reason.strip():
            raise ValueError("An editorial correction names its reason.")
        return self


class AnnotationCorrectionCheckView(BaseModel):
    code: str
    passed: bool
    message: str
    violations: list[dict[str, Any]] = Field(default_factory=list)


class AnnotationCorrectionModifierDiffView(BaseModel):
    term_id: str
    before_segments: list[AnnotationCorrectionSegment]
    after_segments: list[AnnotationCorrectionSegment]
    before_text: str | None = None
    after_text: str | None = None


class AnnotationCorrectionDiffView(BaseModel):
    annotation_id: str
    term_id: str
    kind: Literal[
        "span_changed",
        "modifier_linked",
        "span_and_modifier_changed",
        "duplicate_removed",
    ]
    before_segments: list[AnnotationCorrectionSegment]
    after_segments: list[AnnotationCorrectionSegment]
    before_text: str | None = None
    after_text: str | None = None
    modifiers: list[AnnotationCorrectionModifierDiffView] = Field(default_factory=list)
    duplicate_of: str | None = None
    evidence_copied: bool = False


class AnnotationCorrectionMentionView(BaseModel):
    evidence_id: str
    segments: list[AnnotationCorrectionSegment]


class AnnotationCorrectionModifierView(BaseModel):
    term_id: str
    term_label: str | None = None
    segments: list[AnnotationCorrectionSegment]
    # False: the modifier has no text segments yet (link_modifier sets them).
    linked: bool


class AnnotationCorrectionTargetView(BaseModel):
    """One annotation of the submission, without text: what operations name."""

    annotation_id: str
    layer_id: str
    term_id: str
    # The term's name in its ontology, else null.
    term_label: str | None = None
    mentions: list[AnnotationCorrectionMentionView]
    modifiers: list[AnnotationCorrectionModifierView]


class AnnotationCorrectionConsequencesView(BaseModel):
    final_selection_follows: bool
    agreement_unchanged: bool
    agreement_source_submission_id: str
    original_submission_preserved: bool


class AnnotationEditorialCorrectionPreview(BaseModel):
    """Dry-run result: availability, validation checks, per-annotation diff and consequences."""

    document_id: str
    submission_id: str
    case_id: str
    language: str
    version: int
    annotator_id: str
    mode: str
    submission_sha256: str
    preview_token: str
    available: bool
    reason: str | None
    allow_partial_words: bool
    checks: list[AnnotationCorrectionCheckView]
    changes: list[AnnotationCorrectionDiffView]
    # The submission's annotations before the operations (IDs, terms, offsets).
    annotations: list[AnnotationCorrectionTargetView] = Field(default_factory=list)
    consequences: AnnotationCorrectionConsequencesView


class AnnotationEditorialCorrectionResult(BaseModel):
    """Confirmed result of a formal editorial correction on a submitted annotation."""

    document_id: str
    case_id: str
    language: str
    version: int
    previous_submission_id: str
    submission_id: str
    correction_id: int
    reason: str
    corrected_at: datetime
    operations_count: int
    changes: list[AnnotationCorrectionDiffView]
    final_selection_followed: bool
    final_selection_revision: int | None
    agreement_source_submission_id: str


def _service(request: Request) -> AnnotationEditorialCorrectionService:
    return AnnotationEditorialCorrectionService(request.app.state.repo.db)


@router.post(
    "/projects/{key}/documents/{doc:path}/submissions/{submission_id:path}/editorial-correction/preview"
)
def preview_annotation_editorial_correction(
    key: str,
    doc: str,
    submission_id: str,
    body: AnnotationEditorialCorrectionPreviewRequest,
    request: Request,
    principal: PrincipalDep,
) -> AnnotationEditorialCorrectionPreview:
    """Issue 688, read only: dry run formal editorial corrections on a submitted annotation."""
    preview = _service(request).preview(
        Actor.user(principal.user_id, principal.username),
        key,
        doc,
        submission_id,
        operations=[op.model_dump() for op in body.operations],
        allow_partial_words=body.allow_partial_words,
    )
    _label_terms(request, key, preview["annotations"])
    return AnnotationEditorialCorrectionPreview.model_validate(preview)


def _label_terms(request: Request, key: str, annotations: list[dict[str, Any]]) -> None:
    """Fill ``term_label`` (the term's name, else null) of each listed annotation
    and modifier from the project's pinned ontology of its layer."""
    if not annotations:
        return
    repo, ontology = request.app.state.repo, get_ontology(request)
    labels: dict[tuple[str, str], str | None] = {}

    def label(layer_id: str, term_id: str) -> str | None:
        term = (layer_id, term_id)
        if term not in labels:
            try:
                status = ontology.for_package_layer(repo, key, layer_id).validate_term(
                    term_id
                )
                labels[term] = status.label or None
            except DomainError:  # an unknown layer: no label, the dry run stands
                labels[term] = None
        return labels[term]

    for item in annotations:
        item["term_label"] = label(item["layer_id"], item["term_id"])
        for modifier in item["modifiers"]:
            modifier["term_label"] = label(item["layer_id"], modifier["term_id"])


@router.post(
    "/projects/{key}/documents/{doc:path}/submissions/{submission_id:path}/editorial-correction"
)
def annotation_editorial_correction(
    key: str,
    doc: str,
    submission_id: str,
    body: AnnotationEditorialCorrectionRequest,
    request: Request,
    principal: PrincipalDep,
) -> AnnotationEditorialCorrectionResult:
    """Issue 688: confirm formal editorial corrections on a submitted annotation."""
    return AnnotationEditorialCorrectionResult.model_validate(
        _service(request).correct(
            Actor.user(principal.user_id, principal.username),
            key,
            doc,
            submission_id,
            operations=[op.model_dump() for op in body.operations],
            reason=body.reason,
            preview_token=body.preview_token,
            allow_partial_words=body.allow_partial_words,
        )
    )
