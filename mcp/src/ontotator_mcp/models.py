"""Structured tool arguments, mirroring request bodies of the Ontotator API."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _member_role(value: str) -> str:
    """'consolidator' is the web interface's name of the 'adjudicator' role."""
    return "adjudicator" if value == "consolidator" else value


# A project role; 'consolidator' (the name on the web interface and in
# `ontotator admin projects add-member`) is taken for 'adjudicator' (#629).
MemberRole = Annotated[
    Literal["lead", "annotator", "adjudicator", "consolidator"],
    AfterValidator(_member_role),
]
ROLE_NOTE = "'adjudicator' is the Consolidator role; 'consolidator' is accepted for it."


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Pin(_Model):
    """One pinned ontology release (``ProjectPin``)."""

    ontology_id: str = Field(description="Ontology ID of the task profile, e.g. 'HP'.")
    sha256: str = Field(
        description="SHA-256 of the uploaded release file (list_ontologies)."
    )
    allowed_roots: list[str] = Field(
        default_factory=list,
        description="Terms below which findings are allowed; empty allows every term.",
    )
    t1_profile: Literal["generic", "hpo-phenotype"] = "generic"


class AssignmentRow(_Model):
    """One text version for one person (``AssignmentRowRequest``)."""

    document_id: str = Field(
        description=(
            "Text version ID (document_id from list_texts). A case ID is not a"
            " document_id."
        )
    )
    username: str = Field(description="Login name of a project member (list_people).")


class TextRef(_Model):
    """One text: a case and a language (``RowRefView``)."""

    case_id: str
    language: str


class PlanChoice(_Model):
    """Work plan flags for one language of an import (``PlanChoice``)."""

    review: bool | None = Field(
        default=None, description="Translation review on or off; None for sources."
    )
    annotate: bool


class CasePlanChoice(PlanChoice):
    """Work plan flags for one text of an import (``CasePlanChoice``)."""

    case_id: str
    language: str


class ExternalReview(_Model):
    """Translations reviewed outside Ontotator, accepted as they are."""

    languages: list[str] = Field(min_length=1)
    reason: str = Field(min_length=1, max_length=2000)


class NewUser(_Model):
    """One account to create (``CreateUserRequest``)."""

    username: str = Field(min_length=1, max_length=256, description="Login name.")
    display_name: str = Field(min_length=1)
    email: str | None = None
    languages: list[str] = Field(
        default_factory=list, description="Working languages, e.g. ['en','de']."
    )
    qualification: str | None = Field(
        default=None,
        max_length=200,
        description="Needed for translation reviewers, e.g. 'MD, native speaker'.",
    )
    roles: list[MemberRole] = Field(
        default_factory=list,
        description=f"Roles in the tool's project; empty means annotator. {ROLE_NOTE}",
    )


class Replacement(_Model):
    """One passage of a text and what replaces it (``EditorialReplacement``)."""

    old: str = Field(
        min_length=1,
        description="The passage as it stands; it must occur exactly once in the text.",
    )
    new: str = Field(description="What replaces it (empty: the passage is removed).")


class TextSegment(_Model):
    """Zero-based Unicode code point interval [start, end)."""

    start: int = Field(
        ge=0, description="Start offset (inclusive, Unicode code points)."
    )
    end: int = Field(gt=0, description="End offset (exclusive, Unicode code points).")


class SetSpanOp(_Model):
    """Replace the text segments of one annotation's mention."""

    op: Literal["set_span"]
    annotation_id: str = Field(
        min_length=1, description="Annotation ID in the submission."
    )
    segments: list[TextSegment] = Field(
        min_length=1, description="New ordered, non-overlapping text segments."
    )
    evidence_id: str | None = Field(
        default=None,
        min_length=1,
        description="Mention ID to edit when the annotation has multiple mentions.",
    )


class LinkModifierOp(_Model):
    """Set text segments for an existing modifier of an annotation."""

    op: Literal["link_modifier"]
    annotation_id: str = Field(
        min_length=1, description="Annotation ID in the submission."
    )
    term_id: str = Field(
        min_length=1, description="CURIE of an existing modifier on the annotation."
    )
    segments: list[TextSegment] = Field(
        min_length=1,
        description="Text segments for the modifier, outside the term's mention span.",
    )


class RemoveDuplicateOp(_Model):
    """Remove an annotation that is an exact duplicate of another remaining annotation."""

    op: Literal["remove_duplicate"]
    annotation_id: str = Field(
        min_length=1,
        description="Annotation ID of the duplicate finding to remove.",
    )


AnnotationCorrectionOp = Annotated[
    SetSpanOp | LinkModifierOp | RemoveDuplicateOp,
    Field(discriminator="op"),
]
