"""add original invoice number to refund applications

Revision ID: 20260615_0100
Revises: 20260611_0091
Create Date: 2026-06-15
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260615_0100"
down_revision = "20260611_0091"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for refund application objects."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    table_name = "finance_refund_applications"
    if table_name not in Base.metadata.tables or not _table_exists(connection, table_name):
        return
    table = Base.metadata.tables[table_name]
    quoted_table = preparer.quote(table_name)
    def _sql_literal(value: str | None) -> str:
        return "NULL" if value is None else "'" + value.replace("'", "''") + "'"
    if table.comment:
        connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
    for column in table.columns:
        if column.comment and _column_exists(connection, table_name, column.name):
            connection.exec_driver_sql(
                f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
            )


def upgrade() -> None:
    """Add original invoice number to refund applications."""
    connection = op.get_bind()
    if not _column_exists(connection, "finance_refund_applications", "original_invoice_no"):
        op.add_column("finance_refund_applications", sa.Column("original_invoice_no", sa.String(length=128), nullable=True))
    if connection.dialect.name == "postgresql":
        op.execute(sa.text("COMMENT ON COLUMN finance_refund_applications.original_invoice_no IS '原始发票号码'"))
    _apply_comments(connection)


def downgrade() -> None:
    """Remove original invoice number from refund applications."""
    connection = op.get_bind()
    if _column_exists(connection, "finance_refund_applications", "original_invoice_no"):
        op.drop_column("finance_refund_applications", "original_invoice_no")
