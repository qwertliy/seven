"""add view permissions and compat mapping

Revision ID: 20260615_0094
Revises: 20260615_0093
Create Date: 2026-06-15
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260615_0094"
down_revision = "20260615_0093"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("approval:instance:view", "审批实例查看", "BUTTON", None, None, "approval:instance", 1),
    ("finance:fund-ledger:view", "资金流水查看", "BUTTON", None, None, "finance:fund-ledger:menu", 1),
    ("finance:receivable:view", "应收账款查看", "BUTTON", None, None, "finance:receivable:menu", 1),
    ("finance:refund-application:view", "退费支出查看", "BUTTON", None, None, "finance:refund-application:menu", 1),
    ("finance:rebate-application:view", "返费支出查看", "BUTTON", None, None, "finance:rebate-application:menu", 1),
    ("finance:appraisal-fee-application:view", "鉴定费支出查看", "BUTTON", None, None, "finance:appraisal-fee-application:menu", 1),
    ("finance:supplier-expense-application:view", "供应商支出申请查看", "BUTTON", None, None, "finance:supplier-expense-application:menu", 1),
    ("finance:supplier-expense:view", "供应商支出查看", "BUTTON", None, None, "finance:supplier-expense:menu", 1),
    ("finance:invoice-application:view", "开票申请查看", "BUTTON", None, None, "finance:invoice-application:menu", 1),
    ("system:order-channel:view", "渠道管理查看", "BUTTON", None, None, "system:order-channel:menu", 1),
    ("system:supplier:view", "供应商管理查看", "BUTTON", None, None, "system:supplier:menu", 1),
]


LEGACY_PARENT_MAPPING = {
    "approval:instance:view": "approval:center",
    "finance:fund-ledger:view": "finance:fund:menu",
    "finance:receivable:view": "finance:fund:menu",
    "finance:refund-application:view": "finance:payable:menu",
    "finance:rebate-application:view": "finance:payable:menu",
    "finance:appraisal-fee-application:view": "finance:payable:menu",
    "finance:supplier-expense-application:view": "finance:payable:menu",
    "finance:supplier-expense:view": "finance:payable:menu",
    "finance:invoice-application:view": "finance:fund:menu",
    "system:order-channel:view": None,
    "system:supplier:view": "system:menu",
}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one active permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(connection, code: str, name: str, permission_type: str, path: str | None, route_name: str | None, parent_code: str | None, sort: int) -> int:
    """Insert or update one permission and return its id."""
    parent_id = _permission_id_by_code(connection, parent_code)
    existing_id = _permission_id_by_code(connection, code)
    payload = {
        "code": code,
        "name": name,
        "type": permission_type,
        "path": path,
        "route_name": route_name,
        "parent_id": parent_id,
        "sort": sort,
    }
    if existing_id is None:
        return connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions
                    (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                VALUES
                    (:code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', FALSE, 1, 1)
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = :name,
                type = :type,
                path = :path,
                route_name = :route_name,
                parent_id = :parent_id,
                sort = :sort,
                status = 'ACTIVE',
                is_deleted = FALSE,
                updated_by = 1
            WHERE id = :id
            """
        ),
        {**payload, "id": existing_id},
    )
    return existing_id


def upgrade() -> None:
    """Seed the new view permissions and grant them to super admin."""
    connection = op.get_bind()
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    for permission in PERMISSIONS:
        permission_id = _seed_permission(connection, *permission)
        if super_admin_role_id is not None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    VALUES (:role_id, :permission_id, 1)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": super_admin_role_id, "permission_id": permission_id},
            )

    for legacy_code, new_code in {
        "approval:instance": "approval:instance:view",
        "finance:fund-ledger:menu": "finance:fund-ledger:view",
        "finance:receivable:menu": "finance:receivable:view",
        "finance:refund-application:menu": "finance:refund-application:view",
        "finance:rebate-application:menu": "finance:rebate-application:view",
        "finance:appraisal-fee-application:menu": "finance:appraisal-fee-application:view",
        "finance:supplier-expense:menu": "finance:supplier-expense:view",
        "finance:supplier-expense-application:menu": "finance:supplier-expense-application:view",
        "finance:invoice-application:menu": "finance:invoice-application:view",
        "system:order-channel:menu": "system:order-channel:view",
        "system:supplier:menu": "system:supplier:view",
    }.items():
        legacy_id = _permission_id_by_code(connection, legacy_code)
        new_id = _permission_id_by_code(connection, new_code)
        if legacy_id is None or new_id is None:
            continue
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT role_id, :new_permission_id, created_by
                FROM unified_role_permissions
                WHERE permission_id = :legacy_permission_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"legacy_permission_id": legacy_id, "new_permission_id": new_id},
        )


def downgrade() -> None:
    """Remove the seeded view permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
