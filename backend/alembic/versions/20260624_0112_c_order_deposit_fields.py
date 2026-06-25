"""add c order deposit payment fields

Revision ID: 20260624_0112
Revises: 20260624_0111
Create Date: 2026-06-24
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260624_0112"
down_revision = "20260624_0111"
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


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def upgrade() -> None:
    """Add deposit-related columns to C-order table."""
    connection = op.get_bind()
    if not _table_exists(connection, "c_orders"):
        return
    inspector = sa.inspect(connection)
    existing_columns = {column["name"] for column in inspector.get_columns("c_orders", schema="public")}
    if "deposit_enabled" not in existing_columns:
        op.add_column("c_orders", sa.Column("deposit_enabled", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否启用定金支付"))
    if "deposit_amount" not in existing_columns:
        op.add_column("c_orders", sa.Column("deposit_amount", sa.Numeric(18, 2), nullable=True, comment="定金金额"))
    if connection.dialect.name == "postgresql":
        op.execute("ALTER TABLE c_orders ALTER COLUMN deposit_enabled DROP DEFAULT")
        quoted_table = connection.dialect.identifier_preparer.quote("c_orders")
        op.execute(f"COMMENT ON COLUMN {quoted_table}.deposit_enabled IS {_sql_literal('是否启用定金支付')}")
        op.execute(f"COMMENT ON COLUMN {quoted_table}.deposit_amount IS {_sql_literal('定金金额')}")


def downgrade() -> None:
    """Remove deposit-related columns from C-order table."""
    connection = op.get_bind()
    if not _table_exists(connection, "c_orders"):
        return
    if _column_exists(connection, "c_orders", "deposit_amount"):
        op.drop_column("c_orders", "deposit_amount")
    if _column_exists(connection, "c_orders", "deposit_enabled"):
        op.drop_column("c_orders", "deposit_enabled")
