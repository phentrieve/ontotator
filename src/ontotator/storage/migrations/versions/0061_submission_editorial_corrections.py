"""Record editorial corrections of submitted annotations by a lead (issue 688).

Purely additive: one new, empty, append-only table
``submission_editorial_corrections``, one row per submitted annotation
version a lead made by a formal editorial correction (span boundary fix,
linking an existing modifier, removing an exact duplicate). It names the
new submission, the submission it corrects, the document, the lead, when
and why, and the normalized operations applied. The corrected submission
itself is an ordinary immutable row of ``submissions``; the original stays
readable and continues to be used by agreement statistics.

No existing table, column or row changes. Follows 0060 (proposal reads).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0061"
down_revision = "0060"
branch_labels = None
depends_on = None
SCHEMA = "ontotator"
APP_ROLE = "ontotator_app"
TABLE = "submission_editorial_corrections"
SUBMISSIONS = [
    f"{SCHEMA}.submissions.project_id",
    f"{SCHEMA}.submissions.submission_id",
]
DOCUMENTS = [f"{SCHEMA}.documents.project_id", f"{SCHEMA}.documents.document_id"]


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "project_id",
            sa.BigInteger(),
            sa.ForeignKey(f"{SCHEMA}.projects.id"),
            nullable=False,
        ),
        sa.Column("submission_id", sa.Text(), nullable=False),
        sa.Column("previous_submission_id", sa.Text(), nullable=False),
        sa.Column("document_id", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("operations", JSONB(), nullable=False),
        sa.Column(
            "corrected_by",
            sa.BigInteger(),
            sa.ForeignKey(f"{SCHEMA}.users.id"),
            nullable=True,
        ),
        sa.Column(
            "corrected_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["project_id", "submission_id"], SUBMISSIONS),
        sa.ForeignKeyConstraint(["project_id", "previous_submission_id"], SUBMISSIONS),
        sa.ForeignKeyConstraint(["project_id", "document_id"], DOCUMENTS),
        sa.UniqueConstraint("project_id", "submission_id"),
        sa.UniqueConstraint("project_id", "previous_submission_id"),
        sa.CheckConstraint("btrim(reason) <> ''", name="reason_required"),
        sa.CheckConstraint(
            "submission_id <> previous_submission_id", name="distinct_submissions"
        ),
        schema=SCHEMA,
    )
    op.create_index(
        f"ix_{TABLE}_project_document",
        TABLE,
        ["project_id", "document_id"],
        schema=SCHEMA,
    )
    op.execute(f"GRANT SELECT, INSERT ON {SCHEMA}.{TABLE} TO {APP_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {SCHEMA}.{TABLE}_id_seq TO {APP_ROLE}")
    op.execute(
        f"CREATE TRIGGER {TABLE}_append_only BEFORE UPDATE OR DELETE ON"
        f" {SCHEMA}.{TABLE} FOR EACH ROW EXECUTE FUNCTION"
        f" {SCHEMA}.forbid_history_change()"
    )
    op.execute(
        f"CREATE TRIGGER {TABLE}_no_truncate BEFORE TRUNCATE ON {SCHEMA}.{TABLE}"
        f" FOR EACH STATEMENT EXECUTE FUNCTION {SCHEMA}.forbid_history_change()"
    )


def downgrade() -> None:
    op.drop_table(TABLE, schema=SCHEMA)
