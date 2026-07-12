"""add role user pull permissions

Revision ID: 92ce03b6f69a
Revises: 92e0d125166a
Create Date: 2026-07-12 10:13:21.616835
"""
from alembic import op
import sqlalchemy as sa


revision = '92ce03b6f69a'
down_revision = '92e0d125166a'
branch_labels = None
depends_on = None


ROLE_USER_PERMISSIONS = [
    ("auth:role:view-users", "查看角色用户", "auth:permission", "auth:role:update", 6),
    ("auth:role:pull-users", "拉取用户", "auth:permission", "auth:role:update", 7),
]


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar()


def _upsert_button_permission(connection, code: str, name: str, parent_code: str, source_code: str, sort: int) -> None:
    """Create or update one role-user button permission idempotently."""
    parent_id = _permission_id(connection, parent_code)
    if parent_id is None:
        return
    source_id = _permission_id(connection, source_code)
    permission_id = _permission_id(connection, code)
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, component, icon, method,
                    route_name, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, 'BUTTON', :code, :name, NULL, NULL, NULL, NULL,
                    NULL, :sort, 'ACTIVE', false, 1, 1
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
                    is_deleted = false,
                    updated_by = 1
                WHERE id = :permission_id
                """
            ),
            {"parent_id": parent_id, "name": name, "sort": sort, "permission_id": permission_id},
        )

    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :permission_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :parent_id
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        ),
        {"parent_id": parent_id, "permission_id": permission_id},
    )
    if source_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT role_id, :permission_id, 1
                FROM unified_role_permissions
                WHERE permission_id = :source_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"source_id": source_id, "permission_id": permission_id},
        )


def upgrade() -> None:
    connection = op.get_bind()
    for code, name, parent_code, source_code, sort in ROLE_USER_PERMISSIONS:
        _upsert_button_permission(connection, code, name, parent_code, source_code, sort)


def downgrade() -> None:
    connection = op.get_bind()
    for code, _name, _parent_code, _source_code, _sort in ROLE_USER_PERMISSIONS:
        permission_id = _permission_id(connection, code)
        if permission_id is None:
            continue
        connection.execute(
            sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(
            sa.text("UPDATE unified_permissions SET is_deleted = true, status = 'DISABLED', updated_by = 1 WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )
