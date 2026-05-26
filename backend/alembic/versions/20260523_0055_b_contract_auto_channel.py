"""b contract auto channel

Revision ID: 20260523_0055
Revises: 20260523_0054
Create Date: 2026-05-23
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260523_0055"
down_revision = "20260523_0054"
branch_labels = None
depends_on = None


def _sql_literal(value: str) -> str:
    """Return one SQL string literal for PostgreSQL COMMENT statements."""
    return "'" + value.replace("'", "''") + "'"


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists in public schema."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists in public schema."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _apply_comments(connection) -> None:
    """Apply centralized Chinese table and column comments."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    if not _table_exists(connection, "contract_products"):
        return
    table = Base.metadata.tables["contract_products"]
    quoted_table = connection.dialect.identifier_preparer.quote("contract_products")
    if table.comment:
        connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
    for column in table.columns:
        if column.comment:
            quoted_column = connection.dialect.identifier_preparer.quote(column.name)
            connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def upgrade() -> None:
    """Create B-end contract product rows for auto channel sync."""
    connection = op.get_bind()
    if not _table_exists(connection, "contract_products"):
        op.create_table(
            "contract_products",
            sa.Column("contract_id", sa.Integer(), nullable=False),
            sa.Column("product_id", sa.Integer(), nullable=False),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=False),
            sa.Column("contract_price", sa.Numeric(18, 2), nullable=True),
            sa.Column("channel_base_price", sa.Numeric(18, 2), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=True),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["contract_id"], ["contracts.id"], name="fk_contract_products_contract_id_contracts"),
            sa.ForeignKeyConstraint(["product_id"], ["course_products.id"], name="fk_contract_products_product_id_course_products"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("contract_id", "product_id", name="uq_contract_products_contract_product"),
        )
    if not _index_exists(connection, "contract_products", "ix_contract_products_contract_id"):
        op.create_index("ix_contract_products_contract_id", "contract_products", ["contract_id"])
    if not _index_exists(connection, "contract_products", "ix_contract_products_product_id"):
        op.create_index("ix_contract_products_product_id", "contract_products", ["product_id"])
    _apply_comments(connection)


def downgrade() -> None:
    """Drop B-end contract product rows."""
    connection = op.get_bind()
    if _table_exists(connection, "contract_products"):
        op.drop_table("contract_products")
