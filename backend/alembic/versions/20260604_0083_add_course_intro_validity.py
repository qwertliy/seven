"""add course intro and validity fields

Revision ID: 20260604_0083
Revises: 20260604_0082
Create Date: 2026-06-04 18:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260604_0083"
down_revision = "20260604_0082"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    return any(column["name"] == column_name for column in sa.inspect(connection).get_columns(table_name, schema="public"))


def upgrade() -> None:
    """Add course detail fields used by course center pages."""
    connection = op.get_bind()
    if not _column_exists(connection, "education_courses", "course_intro"):
        op.add_column("education_courses", sa.Column("course_intro", sa.Text(), nullable=True, comment="课程简介"))
    if not _column_exists(connection, "education_courses", "validity_days"):
        op.add_column("education_courses", sa.Column("validity_days", sa.Integer(), nullable=True, comment="有效期天数"))


def downgrade() -> None:
    """Remove course detail fields."""
    connection = op.get_bind()
    if _column_exists(connection, "education_courses", "validity_days"):
        op.drop_column("education_courses", "validity_days")
    if _column_exists(connection, "education_courses", "course_intro"):
        op.drop_column("education_courses", "course_intro")
