"""add c deal pay refresh permission

Revision ID: 20260702_0125
Revises: 20260702_0124
Create Date: 2026-07-06
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260702_0125"
down_revision = "20260702_0124"
branch_labels = None
depends_on = None


def _permission_id_by_code(connection, code: str) -> int | None:
    """Fetch one non-deleted permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Seed C-end deal QR refresh permission."""
    connection = op.get_bind()
    parent_id = _permission_id_by_code(connection, "crm:c-deal:list")
    existing_id = _permission_id_by_code(connection, "crm:c-deal:pay-refresh")
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, 'BUTTON', 'crm:c-deal:pay-refresh', '刷新支付二维码', NULL, NULL, 4,
                    'ACTIVE', FALSE, 1, 1
                )
                RETURNING id
                """
            ),
            {"parent_id": parent_id},
        ).scalar_one()
    else:
        permission_id = existing_id
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = 'BUTTON',
                    name = '刷新支付二维码',
                    sort = 4,
                    status = 'ACTIVE',
                    is_deleted = FALSE,
                    updated_by = 1
                WHERE id = :id
                """
            ),
            {"id": existing_id, "parent_id": parent_id},
        )

    super_admin_role_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_roles
            WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE
            LIMIT 1
            """
        )
    ).scalar_one_or_none()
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


def downgrade() -> None:
    """Soft-delete C-end deal QR refresh permission."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET is_deleted = TRUE,
                status = 'DISABLED',
                updated_by = 1
            WHERE code = 'crm:c-deal:pay-refresh'
            """
        )
    )
