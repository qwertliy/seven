"""seed ai phone message export permission

Revision ID: 20260625_0116
Revises: 20260625_0115
Create Date: 2026-06-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260625_0116"
down_revision = "20260625_0115"
branch_labels = None
depends_on = None


PERMISSION = (
    "ai-phone:message:export",
    "导出AI消息",
    "BUTTON",
    None,
    None,
    "ai-phone:message:menu",
    6,
)


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one active permission id by code."""
    if not code:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Seed AI phone message export permission."""
    connection = op.get_bind()
    code, name, permission_type, path, route_name, parent_code, sort = PERMISSION
    parent_id = _permission_id_by_code(connection, parent_code)
    existing_id = _permission_id_by_code(connection, code)
    payload = {
        "parent_id": parent_id,
        "type": permission_type,
        "code": code,
        "name": name,
        "path": path,
        "route_name": route_name,
        "sort": sort,
    }
    if existing_id is None:
        permission_id = connection.execute(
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
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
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
        permission_id = existing_id

    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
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
    """Remove AI phone message export permission."""
    connection = op.get_bind()
    permission_id = _permission_id_by_code(connection, PERMISSION[0])
    if permission_id is None:
        return
    connection.execute(
        sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
        {"permission_id": permission_id},
    )
    connection.execute(
        sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"),
        {"permission_id": permission_id},
    )
