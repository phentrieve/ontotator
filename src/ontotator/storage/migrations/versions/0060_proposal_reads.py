"""Who had seen the tool proposals of a text before a submission (issue 602).

Purely additive: one new, empty, append-only table ``proposal_reads`` and two
nullable columns of ``submissions``.

``proposal_reads`` holds one row per person and text version: the first time
the server gave that person the version's tool proposals (proposal check,
consolidation or a read-only view). A later read adds nothing.

``submissions.proposals_seen_before`` and ``submissions.proposals_seen_at``
say, for a submission made from now on, whether its author had been given the
proposals of any version of the text (same case and language) before the
submission, and when first. Both stay NULL for every existing row and for an
imported submission: nobody recorded those reads, so the fact is unknown, not
false. Adding a nullable column without a default does not touch the rows of
the append-only ``submissions``.

Follows 0059 (link templates for term codes).
"""

import sqlalchemy as sa
from alembic import op

revision = "0060"
down_revision = "0059"
branch_labels = None
depends_on = None
SCHEMA = "ontotator"
APP_ROLE = "ontotator_app"
TABLE = "proposal_reads"
CHECK = "ck_submissions_proposals_seen_at"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column(
            "project_id",
            sa.BigInteger(),
            sa.ForeignKey(f"{SCHEMA}.projects.id"),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey(f"{SCHEMA}.users.id"),
            primary_key=True,
        ),
        sa.Column("document_id", sa.Text(), primary_key=True),
        sa.Column("via", sa.Text(), nullable=False),
        sa.Column(
            "first_read_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "document_id"],
            [f"{SCHEMA}.documents.project_id", f"{SCHEMA}.documents.document_id"],
        ),
        sa.CheckConstraint(
            "via IN ('proposal_check', 'consolidation', 'read_only')", name="via"
        ),
        schema=SCHEMA,
    )
    op.execute(f"GRANT SELECT, INSERT ON {SCHEMA}.{TABLE} TO {APP_ROLE}")
    op.execute(
        f"CREATE TRIGGER {TABLE}_append_only BEFORE UPDATE OR DELETE ON"
        f" {SCHEMA}.{TABLE} FOR EACH ROW EXECUTE FUNCTION"
        f" {SCHEMA}.forbid_history_change()"
    )
    op.execute(
        f"CREATE TRIGGER {TABLE}_no_truncate BEFORE TRUNCATE ON {SCHEMA}.{TABLE}"
        f" FOR EACH STATEMENT EXECUTE FUNCTION {SCHEMA}.forbid_history_change()"
    )
    op.add_column(
        "submissions",
        sa.Column("proposals_seen_before", sa.Boolean(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "submissions",
        sa.Column("proposals_seen_at", sa.DateTime(timezone=True), nullable=True),
        schema=SCHEMA,
    )
    op.create_check_constraint(
        op.f(CHECK),
        "submissions",
        "(proposals_seen_at IS NOT NULL) = coalesce(proposals_seen_before, false)",
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_constraint(CHECK, "submissions", schema=SCHEMA)
    op.drop_column("submissions", "proposals_seen_at", schema=SCHEMA)
    op.drop_column("submissions", "proposals_seen_before", schema=SCHEMA)
    op.drop_table(TABLE, schema=SCHEMA)
