"""link c deals to course products

Revision ID: 20260501_0022
Revises: 20260501_0021
Create Date: 2026-05-01
"""

from alembic import op
import sqlalchemy as sa


revision = "20260501_0022"
down_revision = "20260501_0021"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in the public schema."""
    inspector = sa.inspect(connection)
    return column_name in {
        column["name"] for column in inspector.get_columns(table_name, schema="public")
    }


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists in the public schema."""
    inspector = sa.inspect(connection)
    return index_name in {
        index["name"] for index in inspector.get_indexes(table_name, schema="public")
    }


def _foreign_key_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one foreign key exists in the public schema."""
    inspector = sa.inspect(connection)
    return fk_name in {
        fk["name"] for fk in inspector.get_foreign_keys(table_name, schema="public")
    }


def upgrade() -> None:
    """Add product package relation fields to C-end orders and contracts."""
    connection = op.get_bind()
    if not _column_exists(connection, "c_orders", "product_id"):
        op.add_column("c_orders", sa.Column("product_id", sa.Integer(), nullable=True))
    if not _index_exists(connection, "c_orders", "ix_c_orders_product_id"):
        op.create_index("ix_c_orders_product_id", "c_orders", ["product_id"])
    if not _foreign_key_exists(connection, "c_orders", "fk_c_orders_product_id_course_products"):
        op.create_foreign_key(
            "fk_c_orders_product_id_course_products",
            "c_orders",
            "course_products",
            ["product_id"],
            ["id"],
        )

    if not _column_exists(connection, "c_contracts", "product_id"):
        op.add_column("c_contracts", sa.Column("product_id", sa.Integer(), nullable=True))
    if not _index_exists(connection, "c_contracts", "ix_c_contracts_product_id"):
        op.create_index("ix_c_contracts_product_id", "c_contracts", ["product_id"])
    if not _foreign_key_exists(connection, "c_contracts", "fk_c_contracts_product_id_course_products"):
        op.create_foreign_key(
            "fk_c_contracts_product_id_course_products",
            "c_contracts",
            "course_products",
            ["product_id"],
            ["id"],
        )


def downgrade() -> None:
    """Remove product package relation fields from C-end orders and contracts."""
    connection = op.get_bind()
    if _foreign_key_exists(connection, "c_contracts", "fk_c_contracts_product_id_course_products"):
        op.drop_constraint("fk_c_contracts_product_id_course_products", "c_contracts", type_="foreignkey")
    if _index_exists(connection, "c_contracts", "ix_c_contracts_product_id"):
        op.drop_index("ix_c_contracts_product_id", table_name="c_contracts")
    if _column_exists(connection, "c_contracts", "product_id"):
        op.drop_column("c_contracts", "product_id")

    if _foreign_key_exists(connection, "c_orders", "fk_c_orders_product_id_course_products"):
        op.drop_constraint("fk_c_orders_product_id_course_products", "c_orders", type_="foreignkey")
    if _index_exists(connection, "c_orders", "ix_c_orders_product_id"):
        op.drop_index("ix_c_orders_product_id", table_name="c_orders")
    if _column_exists(connection, "c_orders", "product_id"):
        op.drop_column("c_orders", "product_id")
