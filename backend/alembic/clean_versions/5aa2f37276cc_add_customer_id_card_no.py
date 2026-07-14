"""add customer id card no

Revision ID: 5aa2f37276cc
Revises: f833d69d2f61
Create Date: 2026-07-10 10:31:33.612905
"""
from alembic import op
import sqlalchemy as sa


revision = '5aa2f37276cc'
down_revision = 'f833d69d2f61'
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether a table column already exists."""
    inspector = sa.inspect(connection)
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether an index already exists on a table."""
    inspector = sa.inspect(connection)
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def _set_column_comment(connection, table_name: str, column_name: str, comment: str) -> None:
    """Apply a PostgreSQL column comment safely."""
    preparer = connection.dialect.identifier_preparer
    quoted_table = preparer.quote(table_name)
    quoted_column = preparer.quote(column_name)
    escaped_comment = comment.replace("'", "''")
    connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS '{escaped_comment}'")


def upgrade() -> None:
    connection = op.get_bind()
    if not _column_exists(connection, "customers", "id_card_no"):
        op.add_column(
            "customers",
            sa.Column("id_card_no", sa.String(length=32), nullable=True, comment="身份证号"),
        )
    else:
        _set_column_comment(connection, "customers", "id_card_no", "身份证号")
    if not _index_exists(connection, "customers", "ix_customers_id_card_no"):
        op.create_index("ix_customers_id_card_no", "customers", ["id_card_no"])


def downgrade() -> None:
    connection = op.get_bind()
    if _index_exists(connection, "customers", "ix_customers_id_card_no"):
        op.drop_index("ix_customers_id_card_no", table_name="customers")
    if _column_exists(connection, "customers", "id_card_no"):
        op.drop_column("customers", "id_card_no")
