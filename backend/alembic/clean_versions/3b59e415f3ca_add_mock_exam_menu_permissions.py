"""add mock exam menu permissions

Revision ID: 3b59e415f3ca
Revises: 8cff39dfa7fa
Create Date: 2026-07-17 16:39:13.099543
"""
import sqlalchemy as sa
from alembic import op



revision = '3b59e415f3ca'
down_revision = '8cff39dfa7fa'
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("product:menu", "课程管理", "MENU", None, None, None, 40),
    ("education:mock-exam:group", "模拟考试", "MENU", None, None, "product:menu", 30),
    (
        "education:mock-exam-task:menu",
        "考试列表",
        "MENU",
        "/education/mock-exams/tasks",
        "MockExamTaskList",
        "education:mock-exam:group",
        1,
    ),
    (
        "education:mock-exam-scene:menu",
        "场景管理",
        "MENU",
        "/education/mock-exams/scenes",
        "MockExamSceneList",
        "education:mock-exam:group",
        2,
    ),
    ("education:mock-exam-task:view", "查看考试列表", "BUTTON", None, None, "education:mock-exam-task:menu", 0),
    ("education:mock-exam-task:detail", "查看模考任务详情", "BUTTON", None, None, "education:mock-exam-task:menu", 1),
    ("education:mock-exam-task:score", "查看模考成绩", "BUTTON", None, None, "education:mock-exam-task:menu", 2),
    ("education:mock-exam-task:review", "复核模考评分", "BUTTON", None, None, "education:mock-exam-task:menu", 3),
    ("education:mock-exam-task:open-pad", "打开PAD模考", "BUTTON", None, None, "education:mock-exam-task:menu", 4),
    ("education:mock-exam-scene:view", "查看场景管理", "BUTTON", None, None, "education:mock-exam-scene:menu", 0),
    ("education:mock-exam-scene:detail", "查看场景详情", "BUTTON", None, None, "education:mock-exam-scene:menu", 1),
    ("education:mock-exam-scene:create", "新建场景", "BUTTON", None, None, "education:mock-exam-scene:menu", 2),
    ("education:mock-exam-scene:update", "编辑场景", "BUTTON", None, None, "education:mock-exam-scene:menu", 3),
    ("education:mock-exam-scene:import", "导入场景素材", "BUTTON", None, None, "education:mock-exam-scene:menu", 4),
    ("education:mock-exam-scene:pad-preview", "PAD预览场景", "BUTTON", None, None, "education:mock-exam-scene:menu", 5),
]


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_permission(
    connection,
    code: str,
    name: str,
    permission_type: str,
    path: str | None,
    route_name: str | None,
    parent_code: str | None,
    sort: int,
) -> int | None:
    """Create or update one permission row idempotently."""
    parent_id = _permission_id(connection, parent_code) if parent_code else None
    if parent_code and parent_id is None:
        return None
    permission_id = _permission_id(connection, code)
    if permission_id is None:
        return connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, :permission_type, :code, :name, :path, :route_name, :sort,
                    'ACTIVE', false, 1, 1
                )
                RETURNING id
                """
            ),
            {
                "parent_id": parent_id,
                "permission_type": permission_type,
                "code": code,
                "name": name,
                "path": path,
                "route_name": route_name,
                "sort": sort,
            },
        ).scalar_one()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET parent_id = :parent_id,
                type = :permission_type,
                name = :name,
                path = :path,
                route_name = :route_name,
                sort = :sort,
                status = 'ACTIVE',
                is_deleted = false,
                updated_by = 1
            WHERE id = :permission_id
            """
        ),
        {
            "parent_id": parent_id,
            "permission_type": permission_type,
            "name": name,
            "path": path,
            "route_name": route_name,
            "sort": sort,
            "permission_id": permission_id,
        },
    )
    return permission_id


def _grant_roles_from_parent(connection, permission_id: int | None, parent_code: str | None) -> None:
    """Grant permission to roles that already own its parent permission."""
    if permission_id is None or parent_code is None:
        return
    parent_id = _permission_id(connection, parent_code)
    if parent_id is None:
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :permission_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :parent_id
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        ),
        {"parent_id": parent_id, "permission_id": permission_id},
    )


def _grant_view_from_menu(connection, menu_code: str, view_code: str) -> None:
    """Grant a view permission to roles that already own the related menu."""
    view_id = _permission_id(connection, view_code)
    menu_id = _permission_id(connection, menu_code)
    if view_id is None or menu_id is None:
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :view_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :menu_id
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        ),
        {"menu_id": menu_id, "view_id": view_id},
    )


def upgrade() -> None:
    """Seed mock exam menu and operation permissions."""
    connection = op.get_bind()
    created: list[tuple[int | None, str | None]] = []
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        permission_id = _upsert_permission(connection, code, name, permission_type, path, route_name, parent_code, sort)
        created.append((permission_id, parent_code))
    for permission_id, parent_code in created:
        _grant_roles_from_parent(connection, permission_id, parent_code)
    _grant_view_from_menu(connection, "education:mock-exam-task:menu", "education:mock-exam-task:view")
    _grant_view_from_menu(connection, "education:mock-exam-scene:menu", "education:mock-exam-scene:view")


def downgrade() -> None:
    """Disable mock exam permissions added by this migration."""
    connection = op.get_bind()
    for code, _name, _type, _path, _route_name, _parent_code, _sort in reversed(PERMISSIONS):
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
            sa.text("UPDATE unified_permissions SET is_deleted = true, status = 'DISABLED', updated_by = 1 WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )
