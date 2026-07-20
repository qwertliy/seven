"""add mock exam task create permission

Revision ID: 9eca40567bfa
Revises: 20ad66d11d5f
Create Date: 2026-07-20 09:06:59.510866
"""
from alembic import op
import sqlalchemy as sa



revision = '9eca40567bfa'
down_revision = '20ad66d11d5f'
branch_labels = None
depends_on = None


PERMISSION = (
    "education:mock-exam-task:create",
    "新建模考",
    "BUTTON",
    "education:mock-exam-task:menu",
    5,
)


def _permission_id(connection, code: str) -> int | None:
    """Return a permission id by code, including soft-deleted rows."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_permission(connection) -> int | None:
    """Create or reactivate the mock exam create permission idempotently."""
    code, name, permission_type, parent_code, sort = PERMISSION
    parent_id = _permission_id(connection, parent_code)
    if parent_id is None:
        return None

    permission_id = _permission_id(connection, code)
    if permission_id is None:
        return connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                ) VALUES (
                    :parent_id, :permission_type, :code, :name, NULL, NULL, :sort,
                    'ACTIVE', false, 1, 1
                )
                RETURNING id
                """
            ),
            {
                "parent_id": parent_id,
                "permission_type": permission_type,
                "code": code,
                "name": name,
                "sort": sort,
            },
        ).scalar_one()

    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET parent_id = :parent_id,
                type = :permission_type,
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
        {
            "parent_id": parent_id,
            "permission_type": permission_type,
            "name": name,
            "sort": sort,
            "permission_id": permission_id,
        },
    )
    return permission_id


def _grant_to_parent_roles(connection, permission_id: int | None) -> None:
    """Grant the permission to roles that already have the task menu."""
    if permission_id is None:
        return
    parent_id = _permission_id(connection, PERMISSION[3])
    if parent_id is None:
        return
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


def upgrade() -> None:
    """Seed the mock exam task create permission and align existing roles."""
    connection = op.get_bind()
    _grant_to_parent_roles(connection, _upsert_permission(connection))


def downgrade() -> None:
    """Soft-delete the permission and remove its role assignments."""
    connection = op.get_bind()
    permission_id = _permission_id(connection, PERMISSION[0])
    if permission_id is None:
        return
    connection.execute(
        sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
        {"permission_id": permission_id},
    )
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET status = 'DISABLED', is_deleted = true, updated_by = 1
            WHERE id = :permission_id
            """
        ),
        {"permission_id": permission_id},
    )
