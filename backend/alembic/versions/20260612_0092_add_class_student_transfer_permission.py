"""add class student transfer permission

Revision ID: 20260612_0092
Revises: 20260611_0091
Create Date: 2026-06-12 09:20:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260612_0092"
down_revision = "20260611_0091"
branch_labels = None
depends_on = None


PERMISSION = {
    "code": "education:class:student:transfer",
    "name": "转出班级学员",
    "type": "BUTTON",
    "path": None,
    "route_name": None,
    "parent_code": "education:class:menu",
    "sort": 5,
}


def upgrade() -> None:
    """Seed class student transfer permission and grant it to super admin."""
    connection = op.get_bind()
    parent_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": PERMISSION["parent_code"]},
    ).scalar_one_or_none()
    permission_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": PERMISSION["code"]},
    ).scalar_one_or_none()
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                VALUES (:code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', false, 1, 1)
                RETURNING id
                """
            ),
            {**PERMISSION, "parent_id": parent_id},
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
            {**PERMISSION, "parent_id": parent_id, "id": permission_id},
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


def downgrade() -> None:
    """Soft-delete class student transfer permission."""
    connection = op.get_bind()
    connection.execute(
        sa.text("UPDATE unified_permissions SET is_deleted = true, updated_by = 1 WHERE code = :code"),
        {"code": PERMISSION["code"]},
    )
