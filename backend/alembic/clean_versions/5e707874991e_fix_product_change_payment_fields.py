"""fix product change payment fields

Revision ID: 5e707874991e
Revises: 3ef7d6244d05
Create Date: 2026-07-09 16:44:00.121778
"""
from alembic import op
import sqlalchemy as sa



revision = '5e707874991e'
down_revision = '3ef7d6244d05'
branch_labels = None
depends_on = None


PRODUCT_CHANGE_PAYMENT_COLUMNS = [
    ("deal_pay_method", sa.Column("deal_pay_method", sa.String(length=32), nullable=True, comment="产品变更补款支付方式")),
    ("payment_business_subject_id", sa.Column("payment_business_subject_id", sa.Integer(), nullable=True, comment="产品变更在线支付主体ID")),
    ("payment_business_subject_name", sa.Column("payment_business_subject_name", sa.String(length=128), nullable=True, comment="产品变更在线支付主体名称")),
    ("payment_business_subject_snapshot", sa.Column("payment_business_subject_snapshot", sa.JSON(), nullable=True, comment="产品变更在线支付主体快照")),
    ("receipt_account_id", sa.Column("receipt_account_id", sa.Integer(), nullable=True, comment="产品变更对公转账到账账户ID")),
    ("receipt_account_snapshot", sa.Column("receipt_account_snapshot", sa.JSON(), nullable=True, comment="产品变更对公转账到账账户快照")),
]

PRODUCT_CHANGE_PERMISSIONS = [
    ("crm:c-order:product-change-apply", "申请变更产品", 11),
    ("crm:c-order:product-change:list", "查看产品变更记录", 12),
    ("crm:c-order:product-change:detail", "查看产品变更详情", 13),
    ("crm:c-order:product-change:pay", "产品变更补款", 14),
    ("crm:c-order:product-change:process", "处理产品变更", 15),
]


def _column_names(connection) -> set[str]:
    """Return existing product-change application column names."""
    inspector = sa.inspect(connection)
    return {column["name"] for column in inspector.get_columns("c_order_product_change_applications")}


def _index_names(connection) -> set[str]:
    """Return existing product-change application index names."""
    inspector = sa.inspect(connection)
    return {index["name"] for index in inspector.get_indexes("c_order_product_change_applications")}


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_product_change_permission(connection, code: str, name: str, sort: int) -> None:
    """Create or update one C-order product-change operation permission."""
    parent_id = _permission_id(connection, "crm:c-deal:list")
    if parent_id is None:
        return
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
                    :parent_id, 'BUTTON', :code, :name, NULL, NULL, :sort,
                    'ACTIVE', false, 1, 1
                )
                RETURNING id
                """
            ),
            {"parent_id": parent_id, "code": code, "name": name, "sort": sort},
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = 'BUTTON',
                    name = :name,
                    path = NULL,
                    route_name = NULL,
                    sort = :sort,
                    status = 'ACTIVE',
                    updated_by = 1
                WHERE id = :id
                """
            ),
            {"parent_id": parent_id, "name": name, "sort": sort, "id": permission_id},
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
    existing_columns = _column_names(connection)
    for column_name, column in PRODUCT_CHANGE_PAYMENT_COLUMNS:
        if column_name not in existing_columns:
            op.add_column("c_order_product_change_applications", column)

    existing_indexes = _index_names(connection)
    if "ix_c_order_product_change_applications_payment_business_subject_id" not in existing_indexes:
        op.create_index(
            op.f("ix_c_order_product_change_applications_payment_business_subject_id"),
            "c_order_product_change_applications",
            ["payment_business_subject_id"],
            unique=False,
        )
    if "ix_c_order_product_change_applications_receipt_account_id" not in existing_indexes:
        op.create_index(
            op.f("ix_c_order_product_change_applications_receipt_account_id"),
            "c_order_product_change_applications",
            ["receipt_account_id"],
            unique=False,
        )

    for code, name, sort in PRODUCT_CHANGE_PERMISSIONS:
        _upsert_product_change_permission(connection, code, name, sort)


def downgrade() -> None:
    connection = op.get_bind()
    existing_indexes = _index_names(connection)
    if "ix_c_order_product_change_applications_receipt_account_id" in existing_indexes:
        op.drop_index(
            op.f("ix_c_order_product_change_applications_receipt_account_id"),
            table_name="c_order_product_change_applications",
        )
    if "ix_c_order_product_change_applications_payment_business_subject_id" in existing_indexes:
        op.drop_index(
            op.f("ix_c_order_product_change_applications_payment_business_subject_id"),
            table_name="c_order_product_change_applications",
        )

    existing_columns = _column_names(connection)
    for column_name, _column in reversed(PRODUCT_CHANGE_PAYMENT_COLUMNS):
        if column_name in existing_columns:
            op.drop_column("c_order_product_change_applications", column_name)
