"""add mock exam management permissions

Revision ID: 7b8f85e50f86
Revises: b13064214eea
Create Date: 2026-07-17 16:20:52.492886
"""
from alembic import op
import sqlalchemy as sa


revision = '7b8f85e50f86'
down_revision = 'b13064214eea'
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("product:menu", "课程管理", "MENU", None, None, None, 40),
    ("education:mock-exam:group", "模拟考试", "MENU", None, None, "product:menu", 30),
    (
        "education:mock-exam-score:menu",
        "成绩管理",
        "MENU",
        "/education/mock-exams/scores",
        "MockExamScore",
        "education:mock-exam:group",
        1,
    ),
    (
        "education:mock-exam-review:menu",
        "AI评分复核",
        "MENU",
        "/education/mock-exams/review",
        "MockExamReview",
        "education:mock-exam:group",
        2,
    ),
    ("education:mock-exam-score:view", "查看模拟考试成绩", "VIEW", None, None, "education:mock-exam-score:menu", 1),
    ("education:mock-exam-score:export", "导出模拟考试成绩", "BUTTON", None, None, "education:mock-exam-score:menu", 2),
    ("education:mock-exam-review:view", "查看AI评分复核", "VIEW", None, None, "education:mock-exam-review:menu", 1),
    ("education:mock-exam-review:review", "保存AI评分复核", "BUTTON", None, None, "education:mock-exam-review:menu", 2),
)


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_permissions(connection) -> dict[str, int]:
    """Upsert mock exam menu and operation permissions idempotently."""
    permission_ids: dict[str, int] = {}
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = None
        if parent_code:
            parent_id = permission_ids.get(parent_code) or _permission_id(connection, parent_code)

        permission_id = _permission_id(connection, code)
        values = {
            "parent_id": parent_id,
            "type": permission_type,
            "code": code,
            "name": name,
            "path": path,
            "route_name": route_name,
            "sort": sort,
        }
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
                    )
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
                    SET parent_id = :parent_id, type = :type, name = :name,
                        path = :path, route_name = :route_name, sort = :sort,
                        status = 'ACTIVE', is_deleted = false, updated_by = 1
                    WHERE code = :code
                    """
                ),
                values,
            )
        permission_ids[code] = int(permission_id)
    return permission_ids


def _grant_existing_product_roles(connection, permission_ids: dict[str, int]) -> None:
    """Grant mock exam permissions to roles that already own the course management menu."""
    source_permission_id = _permission_id(connection, "product:menu")
    if source_permission_id is None:
        return

    for permission_id in permission_ids.values():
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT role_id, :permission_id, 1
                FROM unified_role_permissions
                WHERE permission_id = :source_permission_id
                ON CONFLICT DO NOTHING
                """
            ),
            {"permission_id": permission_id, "source_permission_id": source_permission_id},
        )


def upgrade() -> None:
    """Seed mock exam permissions and align the course management menu label."""
    connection = op.get_bind()
    _grant_existing_product_roles(connection, _upsert_permissions(connection))


def downgrade() -> None:
    """Soft-delete mock exam permissions and leave existing course menu intact."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        if code == "product:menu":
            continue
        permission_id = _permission_id(connection, code)
        if permission_id is None:
            continue
        connection.execute(
            sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = NULL, status = 'DISABLED', is_deleted = true, updated_by = 1
                WHERE id = :permission_id
                """
            ),
            {"permission_id": permission_id},
        )
