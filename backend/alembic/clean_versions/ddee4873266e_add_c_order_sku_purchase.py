"""add c order sku purchase

Revision ID: ddee4873266e
Revises: d86d547ec9a9
Create Date: 2026-07-13 11:16:09.535724
"""
from alembic import op
import sqlalchemy as sa


revision = 'ddee4873266e'
down_revision = 'd86d547ec9a9'
branch_labels = None
depends_on = None


C_ORDER_SKU_ITEM_COLUMNS = [
    ("id", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, comment="ID")),
    ("order_id", sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=False, comment="订单ID")),
    ("sku_id", sa.Column("sku_id", sa.Integer(), sa.ForeignKey("course_skus.id"), nullable=False, comment="SKU ID")),
    ("sku_code_snapshot", sa.Column("sku_code_snapshot", sa.String(length=64), nullable=False, comment="SKU编码快照")),
    ("sku_name_snapshot", sa.Column("sku_name_snapshot", sa.String(length=100), nullable=False, comment="SKU名称快照")),
    ("category_snapshot", sa.Column("category_snapshot", sa.String(length=32), nullable=False, comment="SKU品类快照")),
    ("certificate_id", sa.Column("certificate_id", sa.Integer(), sa.ForeignKey("certificates.id"), nullable=True, comment="证书ID")),
    ("certificate_name_snapshot", sa.Column("certificate_name_snapshot", sa.String(length=200), nullable=True, comment="证书名称快照")),
    ("delivery_template_snapshot", sa.Column("delivery_template_snapshot", sa.String(length=32), nullable=True, comment="交付模板快照")),
    ("activation_rule_type_snapshot", sa.Column("activation_rule_type_snapshot", sa.String(length=32), nullable=True, comment="开通规则类型快照")),
    ("activation_rule_snapshot", sa.Column("activation_rule_snapshot", sa.JSON(), nullable=True, comment="开通规则配置快照")),
    ("resource_refs_snapshot", sa.Column("resource_refs_snapshot", sa.JSON(), nullable=True, comment="资源引用快照")),
    ("quantity", sa.Column("quantity", sa.Integer(), nullable=False, server_default="1", comment="数量")),
    ("unit_price", sa.Column("unit_price", sa.Numeric(18, 2), nullable=False, comment="单价")),
    ("amount", sa.Column("amount", sa.Numeric(18, 2), nullable=False, comment="应收金额")),
    ("paid_amount", sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False, server_default="0", comment="已付金额")),
    ("refunded_amount", sa.Column("refunded_amount", sa.Numeric(18, 2), nullable=False, server_default="0", comment="已退金额")),
    ("entitlement_status", sa.Column("entitlement_status", sa.String(length=32), nullable=False, server_default="PENDING", comment="权益状态")),
    ("activated_at", sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True, comment="权益开通时间")),
    ("status", sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态")),
    ("snapshot_json", sa.Column("snapshot_json", sa.JSON(), nullable=True, comment="扩展快照")),
    ("owner_id", sa.Column("owner_id", sa.Integer(), nullable=True, comment="负责人ID")),
    ("is_deleted", sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否删除")),
    ("created_at", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True, comment="创建时间")),
    ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True, comment="更新时间")),
    ("created_by", sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID")),
    ("updated_by", sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID")),
    ("remark", sa.Column("remark", sa.Text(), nullable=True, comment="备注")),
]

C_ORDER_SKU_ITEM_COMMENTS = {
    "order_id": "订单ID",
    "sku_id": "SKU ID",
    "sku_code_snapshot": "SKU编码快照",
    "sku_name_snapshot": "SKU名称快照",
    "category_snapshot": "SKU品类快照",
    "certificate_id": "证书ID",
    "certificate_name_snapshot": "证书名称快照",
    "delivery_template_snapshot": "交付模板快照",
    "activation_rule_type_snapshot": "开通规则类型快照",
    "activation_rule_snapshot": "开通规则配置快照",
    "resource_refs_snapshot": "资源引用快照",
    "quantity": "数量",
    "unit_price": "单价",
    "amount": "应收金额",
    "paid_amount": "已付金额",
    "refunded_amount": "已退金额",
    "entitlement_status": "权益状态",
    "activated_at": "权益开通时间",
    "status": "状态",
    "snapshot_json": "扩展快照",
    "owner_id": "负责人ID",
    "is_deleted": "是否删除",
    "created_at": "创建时间",
    "updated_at": "更新时间",
    "created_by": "创建人ID",
    "updated_by": "更新人ID",
    "remark": "备注",
}


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table already exists."""
    return sa.inspect(connection).has_table(table_name)


def _column_names(connection, table_name: str) -> set[str]:
    """Return existing column names for one table."""
    if not _table_exists(connection, table_name):
        return set()
    return {column["name"] for column in sa.inspect(connection).get_columns(table_name)}


def _index_names(connection, table_name: str) -> set[str]:
    """Return existing index names for one table."""
    if not _table_exists(connection, table_name):
        return set()
    return {index["name"] for index in sa.inspect(connection).get_indexes(table_name)}


def _quote_comment(value: str) -> str:
    """Return a safely quoted SQL string literal for comments."""
    return "'" + value.replace("'", "''") + "'"


def _set_comment(connection, sql: str) -> None:
    """Apply one PostgreSQL comment statement when supported."""
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text(sql))


def _ensure_comments(connection) -> None:
    """Ensure table and column comments for c_order_sku_items."""
    _set_comment(
        connection,
        f"COMMENT ON TABLE c_order_sku_items IS {_quote_comment('订单SKU明细快照表')}",
    )
    for column_name, comment in C_ORDER_SKU_ITEM_COMMENTS.items():
        _set_comment(
            connection,
            f"COMMENT ON COLUMN c_order_sku_items.{column_name} IS {_quote_comment(comment)}",
        )


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_sku_purchase_permission(connection) -> None:
    """Create or update standalone SKU purchase operation permission."""
    parent_id = _permission_id(connection, "crm:c-deal:list")
    if parent_id is None:
        return
    code = "crm:c-order:sku-purchase:create"
    permission_id = _permission_id(connection, code)
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, 'BUTTON', :code, '创建SKU单购订单', NULL, NULL, 20,
                    'ACTIVE', false, 1, 1
                )
                RETURNING id
                """
            ),
            {"parent_id": parent_id, "code": code},
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = 'BUTTON',
                    name = '创建SKU单购订单',
                    path = NULL,
                    route_name = NULL,
                    sort = 20,
                    status = 'ACTIVE',
                    is_deleted = false,
                    updated_by = 1
                WHERE id = :id
                """
            ),
            {"parent_id": parent_id, "id": permission_id},
        )
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :permission_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :parent_id
              AND NOT EXISTS (
                SELECT 1
                FROM unified_role_permissions existing
                WHERE existing.role_id = unified_role_permissions.role_id
                  AND existing.permission_id = :permission_id
              )
            """
        ),
        {"parent_id": parent_id, "permission_id": permission_id},
    )


def upgrade() -> None:
    connection = op.get_bind()
    if not _table_exists(connection, "c_order_sku_items"):
        op.create_table(
            "c_order_sku_items",
            *[column for _, column in C_ORDER_SKU_ITEM_COLUMNS],
            comment="订单SKU明细快照表",
        )
    else:
        existing_columns = _column_names(connection, "c_order_sku_items")
        for column_name, column in C_ORDER_SKU_ITEM_COLUMNS:
            if column_name not in existing_columns:
                op.add_column("c_order_sku_items", column)
    existing_indexes = _index_names(connection, "c_order_sku_items")
    indexes = [
        ("ix_c_order_sku_items_order_id", ["order_id"]),
        ("ix_c_order_sku_items_sku_id", ["sku_id"]),
        ("ix_c_order_sku_items_certificate_id", ["certificate_id"]),
        ("ix_c_order_sku_items_owner_id", ["owner_id"]),
    ]
    for index_name, columns in indexes:
        if index_name not in existing_indexes:
            op.create_index(index_name, "c_order_sku_items", columns, unique=False)
    if "uq_c_order_sku_items_order_sku_active" not in existing_indexes:
        op.create_index(
            "uq_c_order_sku_items_order_sku_active",
            "c_order_sku_items",
            ["order_id", "sku_id"],
            unique=True,
            postgresql_where=sa.text("is_deleted IS false"),
            sqlite_where=sa.text("is_deleted = 0"),
        )
    _ensure_comments(connection)
    _upsert_sku_purchase_permission(connection)


def downgrade() -> None:
    connection = op.get_bind()
    permission_id = _permission_id(connection, "crm:c-order:sku-purchase:create")
    if permission_id is not None:
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(
            sa.text("UPDATE unified_permissions SET is_deleted = true, status = 'DISABLED', updated_by = 1 WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )
    if _table_exists(connection, "c_order_sku_items"):
        op.drop_table("c_order_sku_items")
