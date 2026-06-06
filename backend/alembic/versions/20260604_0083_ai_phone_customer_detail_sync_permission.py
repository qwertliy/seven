"""add ai phone customer detail sync permission

Revision ID: 20260604_0083
Revises: 20260604_0082
Create Date: 2026-06-04
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260604_0083"
down_revision = "20260604_0082"
branch_labels = None
depends_on = None


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Return one active permission id by code."""
    if not code:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(connection, code: str, name: str, parent_code: str, sort: int) -> None:
    """Insert or update one permission and grant it to super admin."""
    parent_id = _permission_id_by_code(connection, parent_code)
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
    """Seed detail repair permission for AI phone customers."""
    connection = op.get_bind()
    _seed_permission(
        connection,
        "crm:ai-phone-customer-lead:sync-detail",
        "详情补齐AI手机客户",
        "crm:ai-phone-customer-lead:menu",
        8,
    )
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET sort = 9, updated_by = 1
            WHERE code = 'crm:ai-phone-customer-lead:sync-log' AND is_deleted = FALSE
            """
        )
    )


def downgrade() -> None:
    """Remove detail repair permission."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            DELETE FROM unified_role_permissions
            WHERE permission_id IN (
                SELECT id FROM unified_permissions
                WHERE code = 'crm:ai-phone-customer-lead:sync-detail'
            )
            """
        )
    )
    connection.execute(
        sa.text("DELETE FROM unified_permissions WHERE code = 'crm:ai-phone-customer-lead:sync-detail'")
    )
