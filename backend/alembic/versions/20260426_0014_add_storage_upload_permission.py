"""add storage upload permission

Revision ID: 20260426_0014
Revises: 20260426_0013
Create Date: 2026-04-26 18:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260426_0014"
down_revision = "20260426_0013"
branch_labels = None
depends_on = None


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch a non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_permissions
            WHERE code = :code AND is_deleted = FALSE
            """
        ),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Seed storage upload permission for shared file uploads."""
    connection = op.get_bind()
    parent_id = _permission_id_by_code(connection, "crm:b-enterprise")
    existing_id = _permission_id_by_code(connection, "storage:upload")
    payload = {
        "code": "storage:upload",
        "name": "文件上传",
        "type": "BUTTON",
        "parent_id": parent_id,
        "sort": 11,
    }
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (:parent_id, :type, :code, :name, :sort, 'ACTIVE', FALSE, 1, 1)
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
    """Remove storage upload permission."""
    connection = op.get_bind()
    permission_id = _permission_id_by_code(connection, "storage:upload")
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
