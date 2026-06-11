"""add ai phone customer lead write permissions

Revision ID: 20260605_0086
Revises: 20260604_0085
Create Date: 2026-06-05
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260605_0086"
down_revision = "20260604_0085"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("crm:ai-phone-customer-lead:update", "编辑AI手机客户", 13),
    ("crm:ai-phone-customer-lead:delete", "删除AI手机客户", 14),
]


def _permission_id_by_code(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(connection, code: str, name: str, sort: int) -> None:
    """Insert or update one button permission and grant it to super admin."""
    parent_id = _permission_id_by_code(connection, "crm:ai-phone-customer-lead:menu")
    existing_id = _permission_id_by_code(connection, code)
    payload = {"id": existing_id, "parent_id": parent_id, "code": code, "name": name, "sort": sort}
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (:parent_id, 'BUTTON', :code, :name, :sort, 'ACTIVE', FALSE, 1, 1)
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        permission_id = existing_id
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = 'BUTTON',
                    name = :name,
                    sort = :sort,
                    status = 'ACTIVE',
                    updated_by = 1
                WHERE id = :id
                """
            ),
            payload,
        )

    role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if role_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                VALUES (:role_id, :permission_id, 1)
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"role_id": role_id, "permission_id": permission_id},
        )


def upgrade() -> None:
    """Seed AI phone customer lead write permissions."""
    connection = op.get_bind()
    for code, name, sort in PERMISSIONS:
        _seed_permission(connection, code, name, sort)


def downgrade() -> None:
    """Remove AI phone customer lead write permissions."""
    connection = op.get_bind()
    for code, _name, _sort in PERMISSIONS:
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE code = :code"), {"code": code})
