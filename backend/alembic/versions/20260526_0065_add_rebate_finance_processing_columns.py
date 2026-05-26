"""add rebate finance processing columns

Revision ID: 20260526_0065
Revises: 20260526_0064
Create Date: 2026-05-26
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.comments import apply_model_comments
from app.db.base import Base


revision = "20260526_0065"
down_revision = "20260526_0064"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in the public schema."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _sql_literal(value: str) -> str:
    """Quote one string literal for COMMENT statements."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for rebate finance processing fields."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    table = Base.metadata.tables.get("finance_rebate_applications")
    if table is None:
        return
    preparer = connection.dialect.identifier_preparer
    quoted_table = preparer.quote("finance_rebate_applications")
    for column_name in ("finance_processed_at", "finance_processor_id", "finance_remark"):
        column = table.columns.get(column_name)
        if column is not None and column.comment:
            quoted_column = preparer.quote(column_name)
            connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def upgrade() -> None:
    """Add missing finance processing columns for rebate applications."""
    connection = op.get_bind()
    if not sa.inspect(connection).has_table("finance_rebate_applications", schema="public"):
        return
    columns = (
        ("finance_processed_at", sa.Column("finance_processed_at", sa.DateTime(timezone=True), nullable=True)),
        ("finance_processor_id", sa.Column("finance_processor_id", sa.Integer(), nullable=True)),
        ("finance_remark", sa.Column("finance_remark", sa.Text(), nullable=True)),
    )
    for column_name, column in columns:
        if not _column_exists(connection, "finance_rebate_applications", column_name):
            op.add_column("finance_rebate_applications", column)
    _apply_comments(connection)


def downgrade() -> None:
    """Drop rebate finance processing columns."""
    connection = op.get_bind()
    if not sa.inspect(connection).has_table("finance_rebate_applications", schema="public"):
        return
    for column_name in ("finance_remark", "finance_processor_id", "finance_processed_at"):
        if _column_exists(connection, "finance_rebate_applications", column_name):
            op.drop_column("finance_rebate_applications", column_name)
