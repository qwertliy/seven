"""add product change deal price

Revision ID: 20260603_0079
Revises: 20260602_0078
Create Date: 2026-06-03
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260603_0079"
down_revision = "20260602_0078"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection, table_name: str) -> None:
    """Apply centralized comments for changed table."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql" or not _table_exists(connection, table_name):
        return
    preparer = connection.dialect.identifier_preparer
    table = Base.metadata.tables[table_name]
    quoted_table = preparer.quote(table_name)
    for column in table.columns:
        if _column_exists(connection, table_name, column.name) and column.comment:
            connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}")


def upgrade() -> None:
    """Add deal price column to product change applications."""
    connection = op.get_bind()
    table_name = "c_order_product_change_applications"
    if not _column_exists(connection, table_name, "deal_price"):
        op.add_column(table_name, sa.Column("deal_price", sa.Numeric(18, 2), nullable=True))
    _apply_comments(connection, table_name)


def downgrade() -> None:
    """Remove deal price column."""
    connection = op.get_bind()
    table_name = "c_order_product_change_applications"
    if _column_exists(connection, table_name, "deal_price"):
        op.drop_column(table_name, "deal_price")
