"""add schedule sign windows

Revision ID: 20260525_0053
Revises: 20260525_0052
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260525_0053"
down_revision = "20260525_0052"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    return any(column["name"] == column_name for column in sa.inspect(connection).get_columns(table_name, schema="public"))


def upgrade() -> None:
    """Add configurable schedule sign-in time windows."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_schedules"):
        return
    columns = [
        ("morning_sign_start_time", "07:30:00", "上午签到开始时间"),
        ("morning_sign_end_time", "12:00:00", "上午签到结束时间"),
        ("afternoon_sign_start_time", "12:01:00", "下午签到开始时间"),
        ("afternoon_sign_end_time", "19:00:00", "下午签到结束时间"),
    ]
    for name, default, comment in columns:
        if not _column_exists(connection, "education_schedules", name):
            op.add_column(
                "education_schedules",
                sa.Column(name, sa.Time(), nullable=False, server_default=sa.text(f"'{default}'"), comment=comment),
            )


def downgrade() -> None:
    """Remove configurable schedule sign-in time windows."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_schedules"):
        return
    for name in [
        "afternoon_sign_end_time",
        "afternoon_sign_start_time",
        "morning_sign_end_time",
        "morning_sign_start_time",
    ]:
        if _column_exists(connection, "education_schedules", name):
            op.drop_column("education_schedules", name)
