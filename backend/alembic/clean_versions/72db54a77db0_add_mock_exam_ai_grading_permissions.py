"""add mock exam ai grading permissions

Revision ID: 72db54a77db0
Revises: 29ad8af41d16
Create Date: 2026-07-17 16:39:37.611835
"""
from alembic import op
import sqlalchemy as sa


revision = "72db54a77db0"
down_revision = "29ad8af41d16"
branch_labels = None
depends_on = None


PERMISSIONS = (
    (
        "education:mock-exam:group",
        "模拟考试",
        "MENU",
        None,
        None,
        "product:menu",
        30,
    ),
    (
        "education:mock-exam-pad:menu",
        "老师PAD模考",
        "MENU",
        "/education/mock-exams/teacher-pad",
        "MockExamTeacherPad",
        "education:mock-exam:group",
        2,
    ),
    (
        "education:mock-exam-pad:view",
        "查看老师PAD模考",
        "BUTTON",
        None,
        None,
        "education:mock-exam-pad:menu",
        1,
    ),
    (
        "education:mock-exam-pad:score",
        "保存模考评分",
        "BUTTON",
        None,
        None,
        "education:mock-exam-pad:menu",
        2,
    ),
    (
        "education:mock-exam:ai-grading-rule:menu",
        "AI评分规则",
        "MENU",
        "/education/mock-exams/ai-grading-rules",
        "MockExamAiGradingRule",
        "education:mock-exam:group",
        6,
    ),
    (
        "education:mock-exam:ai-grading-rule:view",
        "查看AI评分规则",
        "BUTTON",
        None,
        None,
        "education:mock-exam:ai-grading-rule:menu",
        1,
    ),
    (
        "education:mock-exam:ai-grading-rule:update",
        "修改AI评分规则",
        "BUTTON",
        None,
        None,
        "education:mock-exam:ai-grading-rule:menu",
        2,
    ),
)

ROLE_GRANT_PAIRS = (
    ("education:exam:menu", "education:mock-exam:group"),
    ("education:mock-exam:group", "education:mock-exam-pad:menu"),
    ("education:exam-score:menu", "education:mock-exam-pad:view"),
    ("education:exam-score:update", "education:mock-exam-pad:score"),
    ("education:mock-exam-pad:menu", "education:mock-exam:group"),
    ("education:mock-exam:group", "education:mock-exam:ai-grading-rule:menu"),
    ("education:mock-exam:ai-grading-rule:menu", "education:mock-exam:ai-grading-rule:view"),
    ("education:exam-rule:update", "education:mock-exam:ai-grading-rule:update"),
)


def _permission_id(connection, code: str) -> int | None:
    """Return one active or historical permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_permission(connection, permission: tuple) -> int | None:
    """Insert or align one permission node without duplicating existing rows."""
    code, name, permission_type, path, route_name, parent_code, sort = permission
    parent_id = _permission_id(connection, parent_code) if parent_code else None
    if parent_code and parent_id is None:
        return None
    values = {
        "parent_id": parent_id,
        "type": permission_type,
        "code": code,
        "name": name,
        "path": path,
        "route_name": route_name,
        "sort": sort,
    }
    permission_id = _permission_id(connection, code)
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                ) VALUES (
                    :parent_id, :type, :code, :name, :path, :route_name, :sort,
                    'ACTIVE', false, 1, 1
                ) RETURNING id
                """
            ),
            values,
        ).scalar_one()
    else:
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
                    is_deleted = false,
                    updated_by = 1
                WHERE code = :code
                """
            ),
            values,
        )
    return int(permission_id)


def _grant_roles(connection, source_code: str, target_code: str) -> None:
    """Copy a source permission's existing role assignments to a target permission."""
    source_id = _permission_id(connection, source_code)
    target_id = _permission_id(connection, target_code)
    if source_id is None or target_id is None:
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :target_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :source_id
            ON CONFLICT DO NOTHING
            """
        ),
        {"source_id": source_id, "target_id": target_id},
    )


def upgrade() -> None:
    """Seed the AI grading menu, operation permissions, and compatible role grants."""
    connection = op.get_bind()
    for permission in PERMISSIONS:
        _upsert_permission(connection, permission)
    for source_code, target_code in ROLE_GRANT_PAIRS:
        _grant_roles(connection, source_code, target_code)


def downgrade() -> None:
    """Remove AI grading permissions while preserving the shared mock-exam group."""
    connection = op.get_bind()
    ai_codes = [permission[0] for permission in PERMISSIONS[4:]]
    for code in reversed(ai_codes):
        permission_id = _permission_id(connection, code)
        if permission_id is None:
            continue
        connection.execute(
            sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(
            sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )
