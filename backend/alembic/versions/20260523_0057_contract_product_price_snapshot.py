"""contract product price snapshot

Revision ID: 20260523_0057
Revises: 20260523_0056
Create Date: 2026-05-23
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260523_0057"
down_revision = "20260523_0056"
branch_labels = None
depends_on = None


def _sql_literal(value: str) -> str:
    """Return one SQL string literal for PostgreSQL COMMENT statements."""
    return "'" + value.replace("'", "''") + "'"


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for contract product price snapshot."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    table = Base.metadata.tables["contract_products"]
    column = table.columns["product_price"]
    quoted_table = connection.dialect.identifier_preparer.quote("contract_products")
    quoted_column = connection.dialect.identifier_preparer.quote("product_price")
    if column.comment:
        connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def upgrade() -> None:
    """Add product price snapshot to B-end contract products."""
    connection = op.get_bind()
    if not _column_exists(connection, "contract_products", "product_price"):
        op.add_column("contract_products", sa.Column("product_price", sa.Numeric(18, 2), nullable=True))
    _apply_comments(connection)


def downgrade() -> None:
    """Remove product price snapshot from B-end contract products."""
    connection = op.get_bind()
    if _column_exists(connection, "contract_products", "product_price"):
        op.drop_column("contract_products", "product_price")
