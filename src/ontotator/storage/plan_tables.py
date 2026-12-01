"""Work plans per language version, translation acceptances and discards."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from ontotator.storage.tables import SCHEMA, Base

_DOCUMENT_FK = (
    ["project_id", "document_id"],
    [f"{SCHEMA}.documents.project_id", f"{SCHEMA}.documents.document_id"],
)


class WorkPlanRow(Base):
    """The revision of one case's plan; a case without a row has revision 1."""

    __tablename__ = "work_plans"
    __table_args__ = (
        UniqueConstraint("project_id", "case_id"),
        CheckConstraint("revision >= 1", name="revision"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.projects.id")
    )
    case_id: Mapped[str]
    revision: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class WorkPlanFlagsRow(Base):
    """The Review and Annotate flags of one language version."""

    __tablename__ = "work_plan_rows"
    __table_args__ = (
        UniqueConstraint("project_id", "case_id", "language"),
        CheckConstraint(
            "annotation_mode IN ('proposals', 'scratch')", name="annotation_mode"
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.projects.id")
    )
    case_id: Mapped[str]
    language: Mapped[str]
    review: Mapped[bool]
    annotate: Mapped[bool]
    # False only for system rows under "Nothing planned" (plan not decided yet).
    decided: Mapped[bool]
    annotation_mode: Mapped[str | None]
    restored_revision: Mapped[int | None] = mapped_column(BigInteger)
    updated_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.users.id")
    )
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TranslationAcceptanceRow(Base):
    """Why a translation version counts as accepted (append-only)."""

    __tablename__ = "translation_acceptances"
    __table_args__ = (
        ForeignKeyConstraint(*_DOCUMENT_FK),
        CheckConstraint("source IN ('package', 'lead', 'override')", name="source"),
        CheckConstraint(
            "source = 'package' OR reason IS NOT NULL", name="reason_required"
        ),
        Index(
            "ix_translation_acceptances_project_document",
            "project_id",
            "document_id",
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.projects.id")
    )
    document_id: Mapped[str]
    source: Mapped[str]
    reason: Mapped[str | None]
    accepted_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.users.id")
    )
    accepted_at: Mapped[datetime] = mapped_column(server_default=func.now())
    upload_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.uploads.id")
    )
    # ``metadata`` is reserved on declarative classes.
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata", server_default=text("'{}'::jsonb")
    )


class DiscardedVariantRow(Base):
    """A discarded translation version (append-only; nothing is deleted)."""

    __tablename__ = "discarded_variants"
    __table_args__ = (
        ForeignKeyConstraint(*_DOCUMENT_FK),
        UniqueConstraint("project_id", "document_id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.projects.id")
    )
    document_id: Mapped[str]
    reason: Mapped[str]
    discarded_by: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.users.id")
    )
    discarded_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TranslationVersionUploadRow(Base):
    """A translation version a lead uploaded from the text card (issue 341 a).

    Append-only, one row per uploaded version: who uploaded it and how the
    text was made (``method``, with provider and model for a machine
    translation). The version itself is an ordinary ``correction`` of
    ``previous_document_id``.
    """

    __tablename__ = "translation_version_uploads"
    __table_args__ = (
        ForeignKeyConstraint(*_DOCUMENT_FK),
        ForeignKeyConstraint(
            ["project_id", "previous_document_id"],
            [f"{SCHEMA}.documents.project_id", f"{SCHEMA}.documents.document_id"],
        ),
        UniqueConstraint("project_id", "document_id"),
        CheckConstraint(
            "method IN ('machine_translation', 'human_translation',"
            " 'manual_correction')",
            name="method",
        ),
        CheckConstraint(
            "method <> 'machine_translation' OR provider IS NOT NULL",
            name="provider_required",
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.projects.id")
    )
    document_id: Mapped[str]
    previous_document_id: Mapped[str]
    method: Mapped[str]
    provider: Mapped[str | None]
    model: Mapped[str | None]
    made_on: Mapped[date | None]
    made_by: Mapped[str | None]
    note: Mapped[str | None]
    uploaded_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.users.id")
    )
    uploaded_at: Mapped[datetime] = mapped_column(server_default=func.now())


class EditorialCorrectionRow(Base):
    """A translation version made by a lead's editorial correction (issue 453).

    Append-only, one row per corrected version: who corrected it, when and
    why, and how many characters were inserted and deleted. The version
    itself is an ordinary ``correction`` of ``previous_document_id`` with
    that version's translation status.
    """

    __tablename__ = "translation_editorial_corrections"
    __table_args__ = (
        ForeignKeyConstraint(*_DOCUMENT_FK),
        ForeignKeyConstraint(
            ["project_id", "previous_document_id"],
            [f"{SCHEMA}.documents.project_id", f"{SCHEMA}.documents.document_id"],
        ),
        UniqueConstraint("project_id", "document_id"),
        CheckConstraint("btrim(reason) <> ''", name="reason_required"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.projects.id")
    )
    document_id: Mapped[str]
    previous_document_id: Mapped[str]
    reason: Mapped[str]
    inserted_characters: Mapped[int]
    deleted_characters: Mapped[int]
    corrected_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.users.id")
    )
    corrected_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SubmissionEditorialCorrectionRow(Base):
    """A submitted annotation version made by a lead's editorial correction (issue 688).

    Append-only, one row per corrected submission: names the new submission,
    the previous submission it corrects, the document, the lead, when and
    why, and the normalized formal operations applied. The original
    submission stays readable and continues to be used by agreement
    statistics.
    """

    __tablename__ = "submission_editorial_corrections"
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "submission_id"],
            [f"{SCHEMA}.submissions.project_id", f"{SCHEMA}.submissions.submission_id"],
        ),
        ForeignKeyConstraint(
            ["project_id", "previous_submission_id"],
            [f"{SCHEMA}.submissions.project_id", f"{SCHEMA}.submissions.submission_id"],
        ),
        ForeignKeyConstraint(*_DOCUMENT_FK),
        UniqueConstraint("project_id", "submission_id"),
        UniqueConstraint("project_id", "previous_submission_id"),
        CheckConstraint("btrim(reason) <> ''", name="reason_required"),
        CheckConstraint(
            "submission_id <> previous_submission_id", name="distinct_submissions"
        ),
        Index(
            "ix_submission_editorial_corrections_project_document",
            "project_id",
            "document_id",
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.projects.id")
    )
    submission_id: Mapped[str]
    previous_submission_id: Mapped[str]
    document_id: Mapped[str]
    reason: Mapped[str]
    operations: Mapped[list[Any]]
    corrected_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.users.id")
    )
    corrected_at: Mapped[datetime] = mapped_column(server_default=func.now())


class QueryDecisionRow(Base):
    """A lead's decision on a translation review submitted as a query (issue 483).

    Append-only, one row per decided review. ``kind``: ``reviewer_text`` (the
    reviewer's proposed text, as the lead confirmed it, became the next
    version, accepted) or ``unchanged`` (the queried version was accepted as
    it is). ``document_id`` is the version the lead decided on (the queried
    one, or its typo fix), ``accepted_document_id`` the version the decision
    accepted. ``answer`` is what the lead wrote to the reviewer; ``edited``
    says that the lead changed the reviewer's text before saving it.
    """

    __tablename__ = "translation_query_decisions"
    __table_args__ = (
        ForeignKeyConstraint(*_DOCUMENT_FK),
        ForeignKeyConstraint(
            ["project_id", "accepted_document_id"],
            [f"{SCHEMA}.documents.project_id", f"{SCHEMA}.documents.document_id"],
        ),
        UniqueConstraint("review_id"),
        CheckConstraint("kind IN ('reviewer_text', 'unchanged')", name="kind"),
        CheckConstraint(
            "kind <> 'unchanged' OR btrim(coalesce(answer, '')) <> ''",
            name="answer_required",
        ),
        Index(
            "ix_translation_query_decisions_project_accepted",
            "project_id",
            "accepted_document_id",
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.projects.id")
    )
    # The decided review (``translation_reviews.id``). No foreign key, as for
    # every reference to a review: the review history refuses TRUNCATE by its
    # own trigger, which a referencing table would pre-empt.
    review_id: Mapped[int] = mapped_column(BigInteger)
    document_id: Mapped[str]
    accepted_document_id: Mapped[str]
    kind: Mapped[str]
    answer: Mapped[str | None]
    edited: Mapped[bool] = mapped_column(server_default=text("false"))
    decided_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.users.id")
    )
    decided_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CorrectionReasonAdditionRow(Base):
    """A lead's addition to the reason of a correction request (issue 483).

    Append-only, one row per addition. ``assignment_id`` is the translation
    review the lead asked for with "Ask a reviewer to correct…", ``round_id``
    the round that request started: the addition belongs to that request and
    is not shown with a later one. The reason of the request itself stays in
    its audit event (``translation.correction_requested``) and never changes.
    """

    __tablename__ = "translation_correction_reason_additions"
    __table_args__ = (
        CheckConstraint("btrim(note) <> ''", name="note_required"),
        Index(
            "ix_translation_correction_reason_additions_assignment_id",
            "assignment_id",
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.projects.id")
    )
    assignment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.assignments.id")
    )
    # ``work_rounds.round_id`` of the request. No foreign key: the rounds
    # refuse TRUNCATE by their own trigger, which a referencing table would
    # pre-empt (as for ``QueryDecisionRow.review_id``).
    round_id: Mapped[str]
    note: Mapped[str]
    added_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.users.id")
    )
    added_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TextSettingRow(Base):
    """Per-text settings of a language version (issue 422).

    ``annotations_per_text`` replaces the project value for this text, as
    target and as limit; NULL follows the project value. Not tied to a text
    version: a corrected version keeps it.
    """

    __tablename__ = "text_settings"
    __table_args__ = (
        UniqueConstraint("project_id", "case_id", "language"),
        CheckConstraint("annotations_per_text >= 1", name="annotations_per_text"),
        CheckConstraint(
            "NOT paused OR (pause_reason IS NOT NULL AND paused_at IS NOT NULL)",
            name="pause",
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.projects.id")
    )
    case_id: Mapped[str]
    language: Mapped[str]
    annotations_per_text: Mapped[int | None]
    reason: Mapped[str | None]
    updated_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.users.id")
    )
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Lead pause (issue 464): the work on the text is paused, for every
    # version and every task, also one assigned later. After a release the
    # reason, the lead and the time stay as the record of the last pause.
    paused: Mapped[bool] = mapped_column(server_default=text("false"))
    pause_reason: Mapped[str | None]
    paused_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.users.id")
    )
    paused_at: Mapped[datetime | None]
