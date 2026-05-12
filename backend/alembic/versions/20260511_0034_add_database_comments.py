"""add database comments

Revision ID: 20260511_0034
Revises: 20260509_0033
Create Date: 2026-05-11
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260511_0034"
down_revision = "20260509_0033"
branch_labels = None
depends_on = None


def _literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _qualified_name(preparer, table_name: str, schema: str | None = None) -> str:
    quoted_table = preparer.quote(table_name)
    if not schema:
        return quoted_table
    return f"{preparer.quote_schema(schema)}.{quoted_table}"


def _set_table_comment(connection, table_name: str, comment: str | None, schema: str | None = None) -> None:
    preparer = connection.dialect.identifier_preparer
    qualified_name = _qualified_name(preparer, table_name, schema=schema)
    comment_sql = "NULL" if comment is None else _literal(comment)
    connection.exec_driver_sql(f"COMMENT ON TABLE {qualified_name} IS {comment_sql}")


def _set_column_comment(
    connection,
    table_name: str,
    column_name: str,
    comment: str | None,
    schema: str | None = None,
) -> None:
    preparer = connection.dialect.identifier_preparer
    qualified_name = _qualified_name(preparer, table_name, schema=schema)
    quoted_column = preparer.quote(column_name)
    comment_sql = "NULL" if comment is None else _literal(comment)
    connection.exec_driver_sql(f"COMMENT ON COLUMN {qualified_name}.{quoted_column} IS {comment_sql}")


def _iter_existing_model_columns(connection, schema: str | None = None):
    inspector = sa.inspect(connection)
    existing_tables = set(inspector.get_table_names(schema=schema))
    for table_name, table in sorted(Base.metadata.tables.items()):
        if table_name not in existing_tables:
            continue
        existing_columns = {column["name"] for column in inspector.get_columns(table_name, schema=schema)}
        yield table_name, table, existing_columns


def upgrade() -> None:
    """Add table and column comments to existing database objects."""
    apply_model_comments(Base.metadata)
    connection = op.get_bind()
    if connection.dialect.name != "postgresql":
        return

    for table_name, table, existing_columns in _iter_existing_model_columns(connection):
        if table.comment:
            _set_table_comment(connection, table_name, table.comment)
        for column in table.columns:
            if column.name in existing_columns and column.comment:
                _set_column_comment(connection, table_name, column.name, column.comment)


def downgrade() -> None:
    """Remove comments added by this migration from existing database objects."""
    apply_model_comments(Base.metadata)
    connection = op.get_bind()
    if connection.dialect.name != "postgresql":
        return

    for table_name, table, existing_columns in _iter_existing_model_columns(connection):
        for column in table.columns:
            if column.name in existing_columns and column.comment:
                _set_column_comment(connection, table_name, column.name, None)
        if table.comment:
            _set_table_comment(connection, table_name, None)
