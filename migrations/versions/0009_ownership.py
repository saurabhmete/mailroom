"""documents.user_id and notifications.user_id (owner). Nullable for now: rows created before accounts existed have
no owner until `python -m mailroom adopt-orphans <user>` assigns them; a later migration makes the columns NOT NULL.

Revision ID: 0009
Revises: 0008
"""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("documents", "notifications"):
        op.add_column(table, sa.Column("user_id", sa.UUID(), nullable=True))
        op.create_foreign_key(op.f(f"fk_{table}_user_id_users"), table, "users", ["user_id"], ["id"], ondelete="CASCADE")
        op.create_index(op.f(f"ix_{table}_user_id"), table, ["user_id"], unique=False)


def downgrade() -> None:
    for table in ("notifications", "documents"):
        op.drop_index(op.f(f"ix_{table}_user_id"), table_name=table)
        op.drop_constraint(op.f(f"fk_{table}_user_id_users"), table, type_="foreignkey")
        op.drop_column(table, "user_id")
