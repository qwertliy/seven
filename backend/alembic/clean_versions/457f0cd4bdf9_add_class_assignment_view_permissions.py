"""add class assignment view permissions

Revision ID: 457f0cd4bdf9
Revises: e4fbc6386758
Create Date: 2026-07-14 16:13:20.887672
"""
import sqlalchemy as sa
from alembic import op



revision = "457f0cd4bdf9"
down_revision = "e4fbc6386758"
branch_labels = None
depends_on = None


VIEW_PERMISSIONS = [
    ("education:class-assignment:pending:view", "待分班管理", 1),
    ("education:class-assignment:pending-confirm:view", "待确认管理", 2),
    ("education:class-assignment:assigned:view", "已分班记录", 3),
]


def _permission_id(connection, code: str) -> int | None:
    """Return an active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_view_permissions(connection) -> list[int]:
    """Create class-assignment view permissions below the existing menu."""
    parent_id = _permission_id(connection, "education:class-assignment:menu")
    if parent_id is None:
        return []
    permission_ids: list[int] = []
    for code, name, sort in VIEW_PERMISSIONS:
        permission_id = _permission_id(connection, code)
        if permission_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (
                        parent_id, type, code, name, path, route_name, sort,
                        status, is_deleted, created_by, updated_by
                    )
                    VALUES (:parent_id, 'VIEW', :code, :name, NULL, NULL, :sort, 'ACTIVE', false, 1, 1)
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
                    SET parent_id = :parent_id, type = 'VIEW', name = :name, path = NULL, route_name = NULL,
                        sort = :sort, status = 'ACTIVE', is_deleted = false, updated_by = 1
                    WHERE id = :permission_id
                    """
                ),
                {"parent_id": parent_id, "name": name, "sort": sort, "permission_id": permission_id},
            )
        permission_ids.append(permission_id)
    return permission_ids


def _grant_existing_menu_roles(connection, permission_ids: list[int]) -> None:
    """Preserve existing class-assignment access for all roles assigned the menu."""
    source_permission_id = _permission_id(connection, "education:class-assignment:menu")
    if source_permission_id is None:
        return
    for permission_id in permission_ids:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT role_id, :permission_id, 1
                FROM unified_role_permissions
                WHERE permission_id = :source_permission_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"source_permission_id": source_permission_id, "permission_id": permission_id},
        )


def upgrade() -> None:
    """Add independently configurable class-assignment views."""
    connection = op.get_bind()
    _grant_existing_menu_roles(connection, _upsert_view_permissions(connection))


def downgrade() -> None:
    """Disable the view permissions while preserving historical assignments."""
    connection = op.get_bind()
    for code, _, _ in VIEW_PERMISSIONS:
        permission_id = _permission_id(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(
            sa.text("UPDATE unified_permissions SET is_deleted = true, status = 'DISABLED', updated_by = 1 WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )
