"""add product change discount and risk snapshots

Revision ID: 20260529_0073
Revises: 20260528_0072
Create Date: 2026-05-29
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260529_0073"
down_revision = "20260528_0072"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection, table_name: str) -> None:
    """Apply centralized comments for changed table."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    table = Base.metadata.tables[table_name]
    quoted_table = preparer.quote(table_name)
    for column in table.columns:
        if _column_exists(connection, table_name, column.name) and column.comment:
            connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}")


def upgrade() -> None:
    """Add discount and risk snapshot columns to product change applications."""
    connection = op.get_bind()
    table_name = "c_order_product_change_applications"
    columns = [
        ("extra_payment_before_discount", sa.Column("extra_payment_before_discount", sa.Numeric(18, 2), nullable=False, server_default="0")),
        ("discount_amount", sa.Column("discount_amount", sa.Numeric(18, 2), nullable=False, server_default="0")),
        ("discount_reason", sa.Column("discount_reason", sa.Text(), nullable=True)),
        ("discount_snapshot", sa.Column("discount_snapshot", sa.JSON(), nullable=True)),
        ("risk_flags", sa.Column("risk_flags", sa.JSON(), nullable=True)),
        ("risk_snapshot", sa.Column("risk_snapshot", sa.JSON(), nullable=True)),
    ]
    for column_name, column in columns:
        if not _column_exists(connection, table_name, column_name):
            op.add_column(table_name, column)
    if connection.dialect.name == "postgresql":
        op.execute("UPDATE c_order_product_change_applications SET extra_payment_before_discount = extra_payment_amount WHERE extra_payment_before_discount = 0")
    _apply_comments(connection, table_name)


def downgrade() -> None:
    """Remove discount and risk snapshot columns."""
    connection = op.get_bind()
    table_name = "c_order_product_change_applications"
    for column_name in (
        "risk_snapshot",
        "risk_flags",
        "discount_snapshot",
        "discount_reason",
        "discount_amount",
        "extra_payment_before_discount",
    ):
        if _column_exists(connection, table_name, column_name):
            op.drop_column(table_name, column_name)
