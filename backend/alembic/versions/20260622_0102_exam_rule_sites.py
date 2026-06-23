"""exam rule sites

Revision ID: 20260622_0102
Revises: 20260617_0101
Create Date: 2026-06-22
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260622_0102"
down_revision = "20260617_0101"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    if not _table_exists(connection, table_name):
        return False
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _constraint_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one unique constraint exists."""
    if not _table_exists(connection, table_name):
        return False
    return constraint_name in {constraint["name"] for constraint in sa.inspect(connection).get_unique_constraints(table_name, schema="public")}


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection) -> None:
    """Apply centralized comments for the exam rule site table."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql" or not _table_exists(connection, "education_exam_rule_sites"):
        return
    table = Base.metadata.tables["education_exam_rule_sites"]
    preparer = connection.dialect.identifier_preparer
    quoted_table = preparer.quote("education_exam_rule_sites")
    if table.comment:
        connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
    for column in table.columns:
        if column.comment:
            connection.exec_driver_sql(
                f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
            )


def upgrade() -> None:
    """Create exam rule site configuration table."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_exam_rule_sites"):
        op.create_table(
            "education_exam_rule_sites",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("rule_id", sa.Integer(), nullable=False),
            sa.Column("site_name", sa.String(length=255), nullable=False),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["rule_id"], ["education_exam_rules.id"], name="fk_education_exam_rule_sites_rule_id"),
            sa.UniqueConstraint("rule_id", "site_name", name="uq_education_exam_rule_sites_name"),
        )
    if not _index_exists(connection, "education_exam_rule_sites", "ix_education_exam_rule_sites_rule_id"):
        op.create_index("ix_education_exam_rule_sites_rule_id", "education_exam_rule_sites", ["rule_id"])
    if not _index_exists(connection, "education_exam_rule_sites", "ix_education_exam_rule_sites_is_deleted"):
        op.create_index("ix_education_exam_rule_sites_is_deleted", "education_exam_rule_sites", ["is_deleted"])
    if not _constraint_exists(connection, "education_exam_rule_sites", "uq_education_exam_rule_sites_name"):
        op.create_unique_constraint("uq_education_exam_rule_sites_name", "education_exam_rule_sites", ["rule_id", "site_name"])
    _apply_comments(connection)


def downgrade() -> None:
    """Drop exam rule site configuration table."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_exam_rule_sites"):
        return
    if _index_exists(connection, "education_exam_rule_sites", "ix_education_exam_rule_sites_is_deleted"):
        op.drop_index("ix_education_exam_rule_sites_is_deleted", table_name="education_exam_rule_sites")
    if _index_exists(connection, "education_exam_rule_sites", "ix_education_exam_rule_sites_rule_id"):
        op.drop_index("ix_education_exam_rule_sites_rule_id", table_name="education_exam_rule_sites")
    op.drop_table("education_exam_rule_sites")
