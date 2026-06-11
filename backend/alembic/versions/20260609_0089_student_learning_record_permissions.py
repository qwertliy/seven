"""seed student learning record permissions

Revision ID: 20260609_0089
Revises: 20260609_0088
Create Date: 2026-06-09
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260609_0089"
down_revision = "20260609_0088"
branch_labels = None
depends_on = None


PERMISSIONS = [
    (
        "education:student-learning-record:menu",
        "学习记录",
        "MENU",
        "/education/student-learning-records",
        "StudentLearningRecord",
        "education:student:group",
        3,
    ),
    (
        "education:student-learning-record:detail",
        "查看学习明细",
        "BUTTON",
        None,
        None,
        "education:student-learning-record:menu",
        1,
    ),
    (
        "education:student-learning-record:template",
        "下载导入模板",
        "BUTTON",
        None,
        None,
        "education:student-learning-record:menu",
        2,
    ),
    (
        "education:student-learning-record:import",
        "导入匹配学员",
        "BUTTON",
        None,
        None,
        "education:student-learning-record:menu",
        3,
    ),
    (
        "education:student-learning-record:export",
        "导出学习统计",
        "BUTTON",
        None,
        None,
        "education:student-learning-record:menu",
        4,
    ),
]


def _permission_id_by_code(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(connection, code: str, name: str, type_: str, path: str | None, route_name: str | None, parent_code: str | None, sort: int) -> int:
    """Insert or update one permission and return its id."""
    parent_id = _permission_id_by_code(connection, parent_code) if parent_code else None
    permission_id = _permission_id_by_code(connection, code)
    payload = {
        "code": code,
        "name": name,
        "type": type_,
        "path": path,
        "route_name": route_name,
        "parent_id": parent_id,
        "sort": sort,
        "permission_id": permission_id,
    }
    if permission_id is None:
        return connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', FALSE, 1, 1
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = :name,
                type = :type,
                path = :path,
                route_name = :route_name,
                parent_id = :parent_id,
                sort = :sort,
                status = 'ACTIVE',
                is_deleted = FALSE,
                updated_by = 1
            WHERE id = :permission_id
            """
        ),
        payload,
    )
    return int(permission_id)


def upgrade() -> None:
    """Seed student learning record permissions."""
    connection = op.get_bind()
    super_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    for permission in PERMISSIONS:
        permission_id = _seed_permission(connection, *permission)
        if super_role_id is not None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    VALUES (:role_id, :permission_id, 1)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": super_role_id, "permission_id": permission_id},
            )


def downgrade() -> None:
    """Soft-delete student learning record permissions."""
    connection = op.get_bind()
    for code, *_rest in PERMISSIONS:
        connection.execute(
            sa.text("UPDATE unified_permissions SET is_deleted = TRUE, status = 'DISABLED', updated_by = 1 WHERE code = :code"),
            {"code": code},
        )

