"""install the Procrastinate job-queue schema

Revision ID: 0002
Revises: 0001
"""
from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# The schema SQL is pinned in the repo (from procrastinate 3.12.0) so this migration builds the same
# tables whatever version is installed later. Upgrading Procrastinate = a new migration with its SQL.
SCHEMA = Path(__file__).resolve().parent.parent / "sql" / "procrastinate_3.12.0_schema.sql"


def upgrade() -> None:
    conn = op.get_bind().connection        # raw psycopg connection: the file holds many statements and $$ function bodies
    with conn.cursor() as cur:
        cur.execute(SCHEMA.read_text(encoding="utf-8"))


def downgrade() -> None:
    raise NotImplementedError("Dropping the queue schema would delete queued jobs; do it by hand if you really mean it.")
