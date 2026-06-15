"""add business report action permissions

Revision ID: 20260615_0095
Revises: 20260615_0094
Create Date: 2026-06-15 16:20:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260615_0095"
down_revision = "20260615_0094"
branch_labels = None
depends_on = None


PERMISSIONS = [
    {
        "code": "crm:business-report:export",
        "name": "导出招生看板",
        "type": "BUTTON",
        "path": None,
        "route_name": None,
        "parent_code": "crm:business-report:menu",
        "sort": 2,
    },
    {
        "code": "crm:business-report:work-type-setting",
        "name": "设置统计工种",
        "type": "BUTTON",
        "path": None,
        "route_name": None,
        "parent_code": "crm:business-report:menu",
        "sort": 3,
    },
]


def _seed_permission(item: dict[str, object]) -> None:
    """Seed one permission and grant it to super admin."""
    connection = op.get_bind()
    parent_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": item["parent_code"]},
    ).scalar_one_or_none()
    permission_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": item["code"]},
    ).scalar_one_or_none()
    values = {**item, "parent_id": parent_id}
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                VALUES (:code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', false, 1, 1)
                RETURNING id
                """
            ),
            values,
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = :name, type = :type, path = :path, route_name = :route_name,
                    parent_id = :parent_id, sort = :sort, status = 'ACTIVE', is_deleted = false, updated_by = 1
                WHERE id = :id
                """
            ),
            {**values, "id": permission_id},
        )

    super_role_id = connection.execute(sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' LIMIT 1")).scalar_one_or_none()
    if super_role_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT :role_id, :permission_id, 1
                WHERE NOT EXISTS (
                    SELECT 1 FROM unified_role_permissions WHERE role_id = :role_id AND permission_id = :permission_id
                )
                """
            ),
            {"role_id": super_role_id, "permission_id": permission_id},
        )


def upgrade() -> None:
    """Seed business report action permissions."""
    for item in PERMISSIONS:
        _seed_permission(item)


def downgrade() -> None:
    """Disable business report action permissions."""
    connection = op.get_bind()
    for item in PERMISSIONS:
        connection.execute(
            sa.text("UPDATE unified_permissions SET is_deleted = true, updated_by = 1 WHERE code = :code"),
            {"code": item["code"]},
        )
