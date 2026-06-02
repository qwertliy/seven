"""exam rule subject soft delete

Revision ID: 20260528_0071
Revises: 20260527_0070
Create Date: 2026-05-28
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260528_0071"
down_revision = "20260527_0070"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    if not _table_exists(connection, table_name):
        return False
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection) -> None:
    """Apply centralized comments for changed exam rule subject columns."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql" or not _table_exists(connection, "education_exam_rule_subjects"):
        return
    table = Base.metadata.tables["education_exam_rule_subjects"]
    preparer = connection.dialect.identifier_preparer
    quoted_table = preparer.quote("education_exam_rule_subjects")
    for column in table.columns:
        if not _column_exists(connection, "education_exam_rule_subjects", column.name) or not column.comment:
            continue
        connection.exec_driver_sql(
            f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
        )


def upgrade() -> None:
    """Add soft-delete support to exam rule subjects."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_exam_rule_subjects"):
        return
    if not _column_exists(connection, "education_exam_rule_subjects", "is_deleted"):
        op.add_column(
            "education_exam_rule_subjects",
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.alter_column("education_exam_rule_subjects", "is_deleted", server_default=None)
    if not _index_exists(connection, "education_exam_rule_subjects", "ix_education_exam_rule_subjects_is_deleted"):
        op.create_index("ix_education_exam_rule_subjects_is_deleted", "education_exam_rule_subjects", ["is_deleted"])
    _apply_comments(connection)


def downgrade() -> None:
    """Remove soft-delete support from exam rule subjects."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_exam_rule_subjects"):
        return
    if _index_exists(connection, "education_exam_rule_subjects", "ix_education_exam_rule_subjects_is_deleted"):
        op.drop_index("ix_education_exam_rule_subjects_is_deleted", table_name="education_exam_rule_subjects")
    if _column_exists(connection, "education_exam_rule_subjects", "is_deleted"):
        op.drop_column("education_exam_rule_subjects", "is_deleted")
