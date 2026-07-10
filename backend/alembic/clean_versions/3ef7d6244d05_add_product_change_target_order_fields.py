"""add product change target order fields

Revision ID: 3ef7d6244d05
Revises: f833d69d2f61
Create Date: 2026-07-09 15:14:07.515670
"""
from alembic import op
import sqlalchemy as sa


revision = '3ef7d6244d05'
down_revision = 'f833d69d2f61'
branch_labels = None
depends_on = None


PRODUCT_CHANGE_COLUMNS = [
    ("target_order_id", sa.Column("target_order_id", sa.Integer(), nullable=True, comment="产品变更生成的新订单ID")),
    ("target_order_no", sa.Column("target_order_no", sa.String(length=64), nullable=True, comment="产品变更生成的新订单编号")),
    ("applied_mode", sa.Column("applied_mode", sa.String(length=32), nullable=True, comment="产品变更生效模式")),
]


def _column_names(connection) -> set[str]:
    """Return existing product-change application column names."""
    inspector = sa.inspect(connection)
    return {column["name"] for column in inspector.get_columns("c_order_product_change_applications")}


def _index_names(connection) -> set[str]:
    """Return existing product-change application index names."""
    inspector = sa.inspect(connection)
    return {index["name"] for index in inspector.get_indexes("c_order_product_change_applications")}


def _foreign_key_names(connection) -> set[str]:
    """Return existing product-change application foreign key names."""
    inspector = sa.inspect(connection)
    return {foreign_key["name"] for foreign_key in inspector.get_foreign_keys("c_order_product_change_applications")}


def _set_column_comment(connection, table_name: str, column_name: str, comment: str) -> None:
    """Apply a PostgreSQL column comment safely."""
    preparer = connection.dialect.identifier_preparer
    quoted_table = preparer.quote(table_name)
    quoted_column = preparer.quote(column_name)
    escaped_comment = comment.replace("'", "''")
    connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS '{escaped_comment}'")


def upgrade() -> None:
    connection = op.get_bind()
    existing_columns = _column_names(connection)
    for column_name, column in PRODUCT_CHANGE_COLUMNS:
        if column_name not in existing_columns:
            op.add_column("c_order_product_change_applications", column)
        elif column.comment:
            _set_column_comment(connection, "c_order_product_change_applications", column_name, column.comment)

    existing_indexes = _index_names(connection)
    if "ix_c_order_product_change_applications_target_order_id" not in existing_indexes:
        op.create_index(
            op.f("ix_c_order_product_change_applications_target_order_id"),
            "c_order_product_change_applications",
            ["target_order_id"],
            unique=False,
        )

    existing_foreign_keys = _foreign_key_names(connection)
    if "fk_c_order_product_change_applications_target_order_id_c_orders" not in existing_foreign_keys:
        op.create_foreign_key(
            "fk_c_order_product_change_applications_target_order_id_c_orders",
            "c_order_product_change_applications",
            "c_orders",
            ["target_order_id"],
            ["id"],
        )


def downgrade() -> None:
    connection = op.get_bind()
    if "fk_c_order_product_change_applications_target_order_id_c_orders" in _foreign_key_names(connection):
        op.drop_constraint(
            "fk_c_order_product_change_applications_target_order_id_c_orders",
            "c_order_product_change_applications",
            type_="foreignkey",
        )
    if "ix_c_order_product_change_applications_target_order_id" in _index_names(connection):
        op.drop_index(
            op.f("ix_c_order_product_change_applications_target_order_id"),
            table_name="c_order_product_change_applications",
        )

    existing_columns = _column_names(connection)
    for column_name, _column in reversed(PRODUCT_CHANGE_COLUMNS):
        if column_name in existing_columns:
            op.drop_column("c_order_product_change_applications", column_name)
