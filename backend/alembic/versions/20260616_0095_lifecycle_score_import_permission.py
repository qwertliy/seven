"""add lifecycle score import permission

Revision ID: 20260616_0095
Revises: 20260615_0094
Create Date: 2026-06-16
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260616_0095"
down_revision = "20260615_0094"
branch_labels = None
depends_on = None


PERMISSION_CODE = "education:lifecycle:score:import"
PARENT_CODE = "education:lifecycle:menu"


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Seed lifecycle score import permission and backfill existing lifecycle roles."""
    connection = op.get_bind()
    parent_id = _permission_id(connection, PARENT_CODE)
    if parent_id is None:
        return
    permission_id = _permission_id(connection, PERMISSION_CODE)
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, 'BUTTON', :code, '导入考试成绩', NULL, NULL, 6,
                    'ACTIVE', false, 1, 1
                )
                RETURNING id
                """
            ),
            {"parent_id": parent_id, "code": PERMISSION_CODE},
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = 'BUTTON',
                    name = '导入考试成绩',
                    path = NULL,
                    route_name = NULL,
                    sort = 6,
                    status = 'ACTIVE',
                    updated_by = 1
                WHERE id = :id
                """
            ),
            {"parent_id": parent_id, "id": permission_id},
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


def downgrade() -> None:
    """Remove lifecycle score import permission seeded by this migration."""
    connection = op.get_bind()
    permission_id = _permission_id(connection, PERMISSION_CODE)
    if permission_id is None:
        return
    connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
    connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = true, updated_by = 1 WHERE id = :permission_id"), {"permission_id": permission_id})
