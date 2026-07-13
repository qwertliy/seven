"""align sku purchase permission sort

Revision ID: d9c6bfd2e94f
Revises: ddee4873266e
Create Date: 2026-07-13 11:29:49.010657
"""
from alembic import op
import sqlalchemy as sa


revision = 'd9c6bfd2e94f'
down_revision = 'ddee4873266e'
branch_labels = None
depends_on = None


PERMISSION_SORTS = [
    ("crm:c-order:sku-purchase:create", "创建SKU单购订单", 20),
    ("crm:c-deal:invoice-apply", "成交订单申请开票", 21),
    ("crm:c-deal:invoice-apply-batch", "成交订单批量开票", 22),
    ("crm:c-deal:fund-ledger-apply", "关联订单流水", 23),
]


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _ensure_sku_purchase_permission(connection) -> None:
    """Ensure SKU purchase and adjacent C-deal permissions have stable sort order."""
    parent_id = _permission_id(connection, "crm:c-deal:list")
    if parent_id is None:
        return
    for code, name, sort in PERMISSION_SORTS:
        permission_id = _permission_id(connection, code)
        if permission_id is None and code == "crm:c-order:sku-purchase:create":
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
        elif permission_id is not None:
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET parent_id = :parent_id,
                        type = 'BUTTON',
                        name = :name,
                        sort = :sort,
                        status = 'ACTIVE',
                        is_deleted = false,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                {"parent_id": parent_id, "name": name, "sort": sort, "id": permission_id},
            )
        if permission_id is None:
            continue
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
    _ensure_sku_purchase_permission(op.get_bind())


def downgrade() -> None:
    connection = op.get_bind()
    previous_sorts = [
        ("crm:c-deal:invoice-apply", 20),
        ("crm:c-deal:invoice-apply-batch", 21),
        ("crm:c-deal:fund-ledger-apply", 22),
    ]
    for code, sort in previous_sorts:
        permission_id = _permission_id(connection, code)
        if permission_id is not None:
            connection.execute(
                sa.text("UPDATE unified_permissions SET sort = :sort, updated_by = 1 WHERE id = :id"),
                {"sort": sort, "id": permission_id},
            )
