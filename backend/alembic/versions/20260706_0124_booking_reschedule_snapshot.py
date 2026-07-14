"""add booking reschedule snapshot

Revision ID: 20260706_0124
Revises: 20260703_0123
Create Date: 2026-07-06
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260706_0124"
down_revision = "20260703_0123"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether a table column exists in the current database."""
    return any(column["name"] == column_name for column in sa.inspect(connection).get_columns(table_name))


def upgrade() -> None:
    """Add reschedule snapshot JSON field to booking records."""
    connection = op.get_bind()
    if not _column_exists(connection, "education_booking_records", "reschedule_snapshot"):
        op.add_column(
            "education_booking_records",
            sa.Column("reschedule_snapshot", sa.JSON(), nullable=True, comment="改约前信息快照"),
        )


def downgrade() -> None:
    """Remove reschedule snapshot JSON field from booking records."""
    connection = op.get_bind()
    if _column_exists(connection, "education_booking_records", "reschedule_snapshot"):
        op.drop_column("education_booking_records", "reschedule_snapshot")
