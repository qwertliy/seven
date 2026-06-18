"""add teaching plan student import permission

Revision ID: 20260618_0101
Revises: 20260616_0095
Create Date: 2026-06-18
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260618_0101"
down_revision = "20260616_0095"
branch_labels = None
depends_on = None


PERMISSIONS = [
    (
        "education:teaching-plan:import-students",
        "导入上课学员",
        "education:teaching-plan:menu",
        "education:teaching-plan:pull-students",
        2,
    ),
    (
        "education:teaching-service-plan:import-students",
        "导入上课学员",
        "education:teaching-service-plan:menu",
        "education:teaching-service-plan:pull-students",
        2,
    ),
]


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_button_permission(connection, code: str, name: str, parent_code: str, source_code: str, sort: int) -> None:
    """Create or update one import button permission and copy parent role grants."""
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
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, 'BUTTON', :code, :name, NULL, NULL, :sort,
                    'ACTIVE', false, 1, 1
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
                    updated_by = 1
                WHERE id = :id
                """
            ),
            {"parent_id": parent_id, "name": name, "sort": sort, "id": permission_id},
        )
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :permission_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :parent_id
              AND NOT EXISTS (
                SELECT 1
                FROM unified_role_permissions existing
                WHERE existing.role_id = unified_role_permissions.role_id
                  AND existing.permission_id = :permission_id
              )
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
                  AND NOT EXISTS (
                    SELECT 1
                    FROM unified_role_permissions existing
                    WHERE existing.role_id = unified_role_permissions.role_id
                      AND existing.permission_id = :permission_id
                  )
                """
            ),
            {"source_id": source_id, "permission_id": permission_id},
        )


def upgrade() -> None:
    """Seed teaching plan student import permissions."""
    connection = op.get_bind()
    for code, name, parent_code, source_code, sort in PERMISSIONS:
        _upsert_button_permission(connection, code, name, parent_code, source_code, sort)


def downgrade() -> None:
    """Soft-delete teaching plan student import permissions."""
    connection = op.get_bind()
    for code, _name, _parent_code, _source_code, _sort in PERMISSIONS:
        permission_id = _permission_id(connection, code)
        if permission_id is None:
            continue
        connection.execute(
            sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(
            sa.text("UPDATE unified_permissions SET is_deleted = true, updated_by = 1 WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )
