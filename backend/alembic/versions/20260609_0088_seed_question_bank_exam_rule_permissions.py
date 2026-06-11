"""seed question bank random exam rule permissions

Revision ID: 20260609_0088
Revises: 20260608_0087
Create Date: 2026-06-09
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260609_0088"
down_revision = "20260608_0087"
branch_labels = None
depends_on = None


PERMISSIONS = [
    (
        "education:question-bank:exam-rule:menu",
        "随机组卷规则",
        "MENU",
        "/education/exam-paper-rules",
        "ExamPaperRuleList",
        "education:question-bank:menu",
        15,
    ),
    (
        "education:question-bank:exam-rule:create",
        "新增随机组卷规则",
        "BUTTON",
        None,
        None,
        "education:question-bank:exam-rule:menu",
        1,
    ),
    (
        "education:question-bank:exam-rule:update",
        "编辑随机组卷规则",
        "BUTTON",
        None,
        None,
        "education:question-bank:exam-rule:menu",
        2,
    ),
    (
        "education:question-bank:exam-rule:delete",
        "删除随机组卷规则",
        "BUTTON",
        None,
        None,
        "education:question-bank:exam-rule:menu",
        3,
    ),
]


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Return one active permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(
    connection,
    code: str,
    name: str,
    type_: str,
    path: str | None,
    route_name: str | None,
    parent_code: str | None,
    sort: int,
) -> int:
    """Insert or update one permission and return its id."""
    parent_id = _permission_id_by_code(connection, parent_code)
    existing_id = _permission_id_by_code(connection, code)
    payload = {
        "id": existing_id,
        "parent_id": parent_id,
        "code": code,
        "name": name,
        "type": type_,
        "path": path,
        "route_name": route_name,
        "sort": sort,
    }
    if existing_id is None:
        return connection.execute(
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
    return existing_id


def _grant_to_super_admin(connection, permission_id: int) -> None:
    """Grant one permission to the super admin role if present."""
    role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if role_id is None:
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            VALUES (:role_id, :permission_id, 1)
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        ),
        {"role_id": role_id, "permission_id": permission_id},
    )


def upgrade() -> None:
    """Seed random exam rule management permissions."""
    connection = op.get_bind()
    for permission in PERMISSIONS:
        permission_id = _seed_permission(connection, *permission)
        _grant_to_super_admin(connection, permission_id)


def downgrade() -> None:
    """Remove random exam rule management permissions."""
    connection = op.get_bind()
    for code, *_rest in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :id"), {"id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :id"), {"id": permission_id})
