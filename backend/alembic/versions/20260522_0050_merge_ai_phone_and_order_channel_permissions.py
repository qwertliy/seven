"""merge ai phone branch and seed order channel permissions

Revision ID: 20260522_0050
Revises: 20260522_0049, 20260514_0044
Create Date: 2026-05-22
"""

from alembic import op
import sqlalchemy as sa


revision = "20260522_0050"
down_revision = ("20260522_0049", "20260514_0044")
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("system:order-channel:menu", "渠道管理", "MENU", "/system/order-channels", "SystemOrderChannels", None, 91),
    ("system:order-channel:create", "新增渠道", "BUTTON", None, None, "system:order-channel:menu", 1),
    ("system:order-channel:update", "编辑渠道", "BUTTON", None, None, "system:order-channel:menu", 2),
    ("system:order-channel:price", "配置渠道底价", "BUTTON", None, None, "system:order-channel:menu", 3),
    ("system:order-channel:disable", "删除渠道", "BUTTON", None, None, "system:order-channel:menu", 4),
)


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed channel management permissions and grant them to super admin."""
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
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


def upgrade() -> None:
    """Merge branches and ensure order channel permissions exist."""
    _seed_permissions(op.get_bind())


def downgrade() -> None:
    """Remove seeded order channel permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
