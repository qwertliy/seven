"""add product fee components and order fee items

Revision ID: 20260526_0068
Revises: 20260526_0067
Create Date: 2026-05-26
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260526_0068"
down_revision = "20260526_0067"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists in public schema."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists in public schema."""
    if not _table_exists(connection, table_name):
        return False
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _sql_literal(value: str) -> str:
    """Return one SQL string literal for PostgreSQL COMMENT statements."""
    return "'" + value.replace("'", "''") + "'"


def _create_index_if_missing(connection, index_name: str, table_name: str, columns: list[str]) -> None:
    """Create one index when it is not already present."""
    if not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for fee and order item tables."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    for table_name in ["course_product_fee_components", "c_order_fee_items", "c_orders"]:
        if table_name not in Base.metadata.tables or not _table_exists(connection, table_name):
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if not _column_exists(connection, table_name, column.name) or not column.comment:
                continue
            quoted_column = preparer.quote(column.name)
            connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def _seed_permission(connection) -> None:
    """Seed product fee component permission."""
    parent_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'product:package:menu' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    existing_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'product:fee-component:update' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    payload = {
        "parent_id": parent_id,
        "type": "BUTTON",
        "code": "product:fee-component:update",
        "name": "配置产品费用构成",
        "path": None,
        "route_name": None,
        "sort": 8,
    }
    if existing_id is None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, :type, :code, :name, :path, :route_name, :sort,
                    'ACTIVE', FALSE, 1, 1
                )
                """
            ),
            payload,
        )
    else:
        payload["id"] = existing_id
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = :type,
                    name = :name,
                    path = :path,
                    route_name = :route_name,
                    sort = :sort,
                    status = 'ACTIVE',
                    is_deleted = FALSE,
                    updated_by = 1
                WHERE id = :id
                """
            ),
            payload,
        )


def upgrade() -> None:
    """Create product fee component and order fee item tables."""
    connection = op.get_bind()

    if not _table_exists(connection, "course_product_fee_components"):
        op.create_table(
            "course_product_fee_components",
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("course_products.id"), nullable=False),
            sa.Column("component_code", sa.String(length=64), nullable=False),
            sa.Column("component_name", sa.String(length=100), nullable=False),
            sa.Column("component_type", sa.String(length=32), nullable=False),
            sa.Column("amount", sa.Numeric(18, 2), nullable=True),
            sa.Column("pricing_mode", sa.String(length=32), nullable=False, server_default="MANUAL"),
            sa.Column("revenue_included", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("commission_included", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("refundable", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("payable_required", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("payable_type", sa.String(length=32), nullable=False, server_default="NONE"),
            sa.Column("payee_type", sa.String(length=32), nullable=True),
            sa.Column("payee_id", sa.Integer(), nullable=True),
            sa.Column("payee_name", sa.String(length=200), nullable=True),
            sa.Column("payee_snapshot", sa.JSON(), nullable=True),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("component_code", name="uq_course_product_fee_components_code"),
        )

    if not _table_exists(connection, "c_order_fee_items"):
        op.create_table(
            "c_order_fee_items",
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=False),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("course_products.id"), nullable=True),
            sa.Column("source_component_id", sa.Integer(), sa.ForeignKey("course_product_fee_components.id"), nullable=True),
            sa.Column("component_code", sa.String(length=64), nullable=False),
            sa.Column("component_name", sa.String(length=100), nullable=False),
            sa.Column("component_type", sa.String(length=32), nullable=False),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("refunded_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("revenue_included", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("commission_included", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("refundable", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("payable_required", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("payable_type", sa.String(length=32), nullable=False, server_default="NONE"),
            sa.Column("payable_status", sa.String(length=32), nullable=False, server_default="NONE"),
            sa.Column("payable_biz_type", sa.String(length=64), nullable=True),
            sa.Column("payable_biz_id", sa.Integer(), nullable=True),
            sa.Column("payee_type", sa.String(length=32), nullable=True),
            sa.Column("payee_id", sa.Integer(), nullable=True),
            sa.Column("payee_name", sa.String(length=200), nullable=True),
            sa.Column("payee_snapshot", sa.JSON(), nullable=True),
            sa.Column("snapshot_json", sa.JSON(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("order_id", "source_component_id", name="uq_c_order_fee_items_order_component"),
        )

    if not _column_exists(connection, "c_orders", "revenue_amount"):
        op.add_column("c_orders", sa.Column("revenue_amount", sa.Numeric(18, 2), nullable=True))
    if not _column_exists(connection, "c_orders", "commission_base_amount"):
        op.add_column("c_orders", sa.Column("commission_base_amount", sa.Numeric(18, 2), nullable=True))

    for index_name, table_name, columns in [
        ("ix_course_product_fee_components_product_sort", "course_product_fee_components", ["product_id", "sort"]),
        ("ix_course_product_fee_components_component_type", "course_product_fee_components", ["component_type"]),
        ("ix_c_order_fee_items_order", "c_order_fee_items", ["order_id"]),
        ("ix_c_order_fee_items_component_type", "c_order_fee_items", ["component_type"]),
        ("ix_c_order_fee_items_payable_status", "c_order_fee_items", ["payable_status"]),
    ]:
        _create_index_if_missing(connection, index_name, table_name, columns)

    _seed_permission(connection)
    _apply_comments(connection)

    connection.execute(
        sa.text(
            """
            UPDATE course_product_fee_components
            SET component_code = 'FJ' || lpad(id::text, 6, '0')
            WHERE (component_code IS NULL OR component_code = '')
              AND is_deleted = FALSE
            """
        )
    )


def downgrade() -> None:
    """Drop fee component and order fee item tables."""
    connection = op.get_bind()
    connection.execute(
        sa.text("DELETE FROM unified_permissions WHERE code = 'product:fee-component:update'")
    )
    for table_name in ["c_order_fee_items", "course_product_fee_components"]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
    if _column_exists(connection, "c_orders", "commission_base_amount"):
        op.drop_column("c_orders", "commission_base_amount")
    if _column_exists(connection, "c_orders", "revenue_amount"):
        op.drop_column("c_orders", "revenue_amount")
