"""fund ledger channel relation

Revision ID: 20260525_0061
Revises: 20260525_0060
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260525_0061"
down_revision = "20260525_0060"
branch_labels = None
depends_on = None


def _sql_literal(value: str) -> str:
    """Return one SQL string literal for PostgreSQL COMMENT statements."""
    return "'" + value.replace("'", "''") + "'"


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists in public schema."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _fk_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one foreign key exists in public schema."""
    return fk_name in {fk["name"] for fk in sa.inspect(connection).get_foreign_keys(table_name, schema="public")}


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for the new channel field."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    table_name = "finance_fund_ledgers"
    table = Base.metadata.tables[table_name]
    column = table.columns["channel_id"]
    if not column.comment:
        return
    quoted_table = connection.dialect.identifier_preparer.quote(table_name)
    quoted_column = connection.dialect.identifier_preparer.quote("channel_id")
    connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def upgrade() -> None:
    """Add channel relation to fund ledgers."""
    connection = op.get_bind()
    if not _column_exists(connection, "finance_fund_ledgers", "channel_id"):
        op.add_column("finance_fund_ledgers", sa.Column("channel_id", sa.Integer(), nullable=True))
    if not _index_exists(connection, "finance_fund_ledgers", "ix_finance_fund_ledgers_channel_id"):
        op.create_index("ix_finance_fund_ledgers_channel_id", "finance_fund_ledgers", ["channel_id"])
    if not _fk_exists(connection, "finance_fund_ledgers", "finance_fund_ledgers_channel_id_fkey"):
        op.create_foreign_key(
            "finance_fund_ledgers_channel_id_fkey",
            "finance_fund_ledgers",
            "system_order_channels",
            ["channel_id"],
            ["id"],
        )
    _apply_comments(connection)


def downgrade() -> None:
    """Rollback fund ledger channel relation."""
    connection = op.get_bind()
    if _fk_exists(connection, "finance_fund_ledgers", "finance_fund_ledgers_channel_id_fkey"):
        op.drop_constraint("finance_fund_ledgers_channel_id_fkey", "finance_fund_ledgers", type_="foreignkey")
    if _index_exists(connection, "finance_fund_ledgers", "ix_finance_fund_ledgers_channel_id"):
        op.drop_index("ix_finance_fund_ledgers_channel_id", table_name="finance_fund_ledgers")
    if _column_exists(connection, "finance_fund_ledgers", "channel_id"):
        op.drop_column("finance_fund_ledgers", "channel_id")
