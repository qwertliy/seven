"""add teaching plan student delete permission

Revision ID: f41ddb9ae589
Revises: 9e714e259ed0
Create Date: 2026-07-08 15:30:59.945832
"""
from alembic import op
import sqlalchemy as sa


revision = 'f41ddb9ae589'
down_revision = '9e714e259ed0'
branch_labels = None
depends_on = None


PERMISSIONS = [
    (
        "education:teaching-plan:delete-student",
        "移除上课学员",
        "education:teaching-plan:menu",
        "education:teaching-plan:pull-students",
        6,
    ),
    (
        "education:teaching-service-plan:delete-student",
        "移除上课学员",
        "education:teaching-service-plan:menu",
        "education:teaching-service-plan:pull-students",
        6,
    ),
]


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_button_permission(connection, code: str, name: str, parent_code: str, source_code: str, sort: int) -> None:
    """Create or update one teaching plan student delete button permission."""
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
    """Seed teaching plan student delete permissions."""
    connection = op.get_bind()
    for code, name, parent_code, source_code, sort in PERMISSIONS:
        _upsert_button_permission(connection, code, name, parent_code, source_code, sort)


def downgrade() -> None:
    """Soft-delete teaching plan student delete permissions."""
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
