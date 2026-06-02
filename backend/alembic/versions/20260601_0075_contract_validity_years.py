"""contract validity years

Revision ID: 20260601_0075
Revises: 20260529_0074
Create Date: 2026-06-01
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260601_0075"
down_revision = "20260529_0074"
branch_labels = None
depends_on = None


def _sql_literal(value: str) -> str:
    """Return one SQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for changed tables."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql" or "contracts" not in Base.metadata.tables:
        return
    table = Base.metadata.tables["contracts"]
    quoted_table = connection.dialect.identifier_preparer.quote("contracts")
    if table.comment:
        connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
    for column in table.columns:
        if column.comment and _column_exists(connection, "contracts", column.name):
            quoted_column = connection.dialect.identifier_preparer.quote(column.name)
            connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def upgrade() -> None:
    """Add contract validity year setting."""
    connection = op.get_bind()
    if not _column_exists(connection, "contracts", "validity_years"):
        op.add_column("contracts", sa.Column("validity_years", sa.Integer(), nullable=True))
    _apply_comments(connection)


def downgrade() -> None:
    """Remove contract validity year setting."""
    connection = op.get_bind()
    if _column_exists(connection, "contracts", "validity_years"):
        op.drop_column("contracts", "validity_years")
