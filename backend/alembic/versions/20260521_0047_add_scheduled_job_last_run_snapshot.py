"""add scheduled job last run snapshot compatibility column

Revision ID: 20260521_0047
Revises: 20260520_0046
Create Date: 2026-05-21
"""

from alembic import op
import sqlalchemy as sa

revision = "20260521_0047"
down_revision = "20260520_0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add missing scheduled job snapshot column for partial local databases."""
    if not _column_exists("scheduled_jobs", "last_run_snapshot"):
        op.add_column("scheduled_jobs", sa.Column("last_run_snapshot", sa.JSON(), nullable=True))
        op.execute(sa.text("UPDATE scheduled_jobs SET last_run_snapshot = '{}'::json WHERE last_run_snapshot IS NULL"))


def downgrade() -> None:
    """Remove scheduled job snapshot column."""
    if _column_exists("scheduled_jobs", "last_run_snapshot"):
        op.drop_column("scheduled_jobs", "last_run_snapshot")


def _column_exists(table_name: str, column_name: str) -> bool:
    """Return whether one column exists in current database."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))
