"""deadlines table

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deadlines",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.Enum("payment_due", "objection", "cancellation", "response", "submit_document", "other",
                                  name="kind", native_enum=False, create_constraint=True, length=30), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("reminders_armed", sa.Boolean(), nullable=False),
        sa.Column("status", sa.Enum("open", "done", "dismissed", name="status", native_enum=False, create_constraint=True,
                                    length=20), server_default="open", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], name=op.f("fk_deadlines_document_id_documents"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deadlines")),
        sa.UniqueConstraint("document_id", "kind", "due_date", name=op.f("uq_deadlines_document_id_kind_due_date")),
    )
    op.create_index(op.f("ix_deadlines_document_id"), "deadlines", ["document_id"], unique=False)
    op.create_index(op.f("ix_deadlines_due_date"), "deadlines", ["due_date"], unique=False)
    op.create_index(op.f("ix_deadlines_status"), "deadlines", ["status"], unique=False)


def downgrade() -> None:
    op.drop_table("deadlines")
