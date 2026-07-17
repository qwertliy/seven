"""merge mock exam permission migrations

Revision ID: daa6296ae40c
Revises: 3b59e415f3ca, 7b8f85e50f86
Create Date: 2026-07-17 17:40:38.859362
"""
from alembic import op
import sqlalchemy as sa



revision = 'daa6296ae40c'
down_revision = ('3b59e415f3ca', '7b8f85e50f86')
branch_labels = None
depends_on = None

MENU_FIXES = (
    ("education:mock-exam-task:menu", "考试列表", "/education/mock-exams/tasks", "MockExamTaskList", 1),
    ("education:mock-exam-scene:menu", "场景管理", "/education/mock-exams/scenes", "MockExamSceneList", 2),
    ("education:mock-exam-score:menu", "成绩管理", "/education/mock-exams/scores", "MockExamScore", 3),
    ("education:mock-exam-review:menu", "AI评分复核", "/education/mock-exams/review", "MockExamReview", 4),
)


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _align_mock_exam_permissions(connection) -> None:
    """Align mock exam permission parent, route, and display order after branch merge."""
    product_id = _permission_id(connection, "product:menu")
    group_id = _permission_id(connection, "education:mock-exam:group")
    if product_id is not None:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = '课程管理',
                    type = 'MENU',
                    parent_id = NULL,
                    sort = 40,
                    status = 'ACTIVE',
                    is_deleted = false,
                    updated_by = 1
                WHERE id = :product_id
                """
            ),
            {"product_id": product_id},
        )

    if group_id is not None:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = '模拟考试',
                    type = 'MENU',
                    path = NULL,
                    route_name = NULL,
                    parent_id = :product_id,
                    sort = 30,
                    status = 'ACTIVE',
                    is_deleted = false,
                    updated_by = 1
                WHERE id = :group_id
                """
            ),
            {"group_id": group_id, "product_id": product_id},
        )

    for code, name, path, route_name, sort in MENU_FIXES:
        menu_id = _permission_id(connection, code)
        if menu_id is None:
            continue
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = :name,
                    type = 'MENU',
                    path = :path,
                    route_name = :route_name,
                    parent_id = :group_id,
                    sort = :sort,
                    status = 'ACTIVE',
                    is_deleted = false,
                    updated_by = 1
                WHERE id = :menu_id
                """
            ),
            {
                "menu_id": menu_id,
                "name": name,
                "path": path,
                "route_name": route_name,
                "group_id": group_id,
                "sort": sort,
            },
        )


def upgrade() -> None:
    """Merge both mock exam permission branches and normalize menu order."""
    _align_mock_exam_permissions(op.get_bind())


def downgrade() -> None:
    """Keep seeded mock exam permissions intact when splitting migration branches."""
    pass
