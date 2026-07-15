"""add service first attachment files

Revision ID: 4d1648b10dec
Revises: 5c3164cf946b
Create Date: 2026-07-14 14:45:49.881332
"""
from alembic import op
import sqlalchemy as sa


revision = '4d1648b10dec'
down_revision = '5c3164cf946b'
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether a table column already exists."""
    inspector = sa.inspect(connection)
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def _set_column_comment(connection, table_name: str, column_name: str, comment: str) -> None:
    """Apply one PostgreSQL column comment safely."""
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    quoted_table = preparer.quote(table_name)
    quoted_column = preparer.quote(column_name)
    escaped_comment = comment.replace("'", "''")
    connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS '{escaped_comment}'")


def upgrade() -> None:
    connection = op.get_bind()
    table_name = "c_orders"
    column_name = "service_first_attachment_files"
    column_comment = "先服务后收费申请附件"
    if not _column_exists(connection, table_name, column_name):
        op.add_column(
            table_name,
            sa.Column(column_name, sa.JSON(), nullable=True, comment=column_comment),
        )
    else:
        _set_column_comment(connection, table_name, column_name, column_comment)


def downgrade() -> None:
    connection = op.get_bind()
    table_name = "c_orders"
    column_name = "service_first_attachment_files"
    if _column_exists(connection, table_name, column_name):
        op.drop_column(table_name, column_name)
