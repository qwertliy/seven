"""add certificate short names

Revision ID: 20260526_0054
Revises: 20260525_0053
Create Date: 2026-05-26
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260526_0054"
down_revision = "20260525_0053"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    return any(column["name"] == column_name for column in sa.inspect(connection).get_columns(table_name, schema="public"))


def _add_short_name_column(connection, table_name: str) -> None:
    """Add certificate short name column when it is missing."""
    if _table_exists(connection, table_name) and not _column_exists(connection, table_name, "certificate_short_name"):
        op.add_column(table_name, sa.Column("certificate_short_name", sa.String(length=64), nullable=True, comment="证书简称"))


def upgrade() -> None:
    """Add certificate short name fields and backfill existing rows."""
    connection = op.get_bind()
    for table_name in ["certificates", "education_schedules", "education_auto_schedule_rules"]:
        _add_short_name_column(connection, table_name)

    if _table_exists(connection, "certificates"):
        op.execute(
            """
            UPDATE certificates
            SET certificate_short_name = LEFT(BTRIM(certificate_name), 12)
            WHERE certificate_short_name IS NULL OR BTRIM(certificate_short_name) = ''
            """
        )
    if _table_exists(connection, "education_schedules"):
        op.execute(
            """
            UPDATE education_schedules
            SET certificate_short_name = COALESCE(
                NULLIF(SPLIT_PART(course_name, '-', 1), ''),
                LEFT(BTRIM(course_name), 12)
            )
            WHERE certificate_short_name IS NULL OR BTRIM(certificate_short_name) = ''
            """
        )
    if _table_exists(connection, "education_auto_schedule_rules"):
        op.execute(
            """
            UPDATE education_auto_schedule_rules
            SET certificate_short_name = COALESCE(
                NULLIF(SPLIT_PART(course_name, '-', 1), ''),
                LEFT(BTRIM(course_name), 12)
            )
            WHERE certificate_short_name IS NULL OR BTRIM(certificate_short_name) = ''
            """
        )


def downgrade() -> None:
    """Remove certificate short name fields."""
    connection = op.get_bind()
    for table_name in ["education_auto_schedule_rules", "education_schedules", "certificates"]:
        if _table_exists(connection, table_name) and _column_exists(connection, table_name, "certificate_short_name"):
            op.drop_column(table_name, "certificate_short_name")
