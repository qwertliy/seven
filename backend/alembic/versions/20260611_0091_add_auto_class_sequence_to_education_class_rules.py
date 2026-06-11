"""add auto class sequence to education class rules

Revision ID: 20260611_0091
Revises: 20260611_0090_add_user_wechat_profile
Create Date: 2026-06-11 09:10:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260611_0091"
down_revision = "20260611_0090_add_user_wechat_profile"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    return any(column["name"] == column_name for column in sa.inspect(connection).get_columns(table_name, schema="public"))


def upgrade() -> None:
    """Add automatic class sequence for class rules."""
    connection = op.get_bind()
    if _table_exists(connection, "education_class_rules") and not _column_exists(connection, "education_class_rules", "auto_class_sequence"):
        op.add_column(
            "education_class_rules",
            sa.Column("auto_class_sequence", sa.Integer(), nullable=False, server_default="0", comment="自动班级序号"),
        )
        op.execute("UPDATE education_class_rules SET auto_class_sequence = 0 WHERE auto_class_sequence IS NULL")
        op.alter_column("education_class_rules", "auto_class_sequence", server_default=None)


def downgrade() -> None:
    """Remove automatic class sequence from class rules."""
    connection = op.get_bind()
    if _table_exists(connection, "education_class_rules") and _column_exists(connection, "education_class_rules", "auto_class_sequence"):
        op.drop_column("education_class_rules", "auto_class_sequence")
