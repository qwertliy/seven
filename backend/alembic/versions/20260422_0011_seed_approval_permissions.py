"""seed approval permissions

Revision ID: 20260422_0011
Revises: 20260422_0010
Create Date: 2026-04-22 23:55:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260422_0011"
down_revision = "20260422_0010"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("approval:center", "审批中心", "MENU", None, None, None, 35),
    (
        "approval:definition",
        "审批定义",
        "MENU",
        "/approval/definitions",
        "ApprovalDefinitions",
        "approval:center",
        36,
    ),
    (
        "approval:instance",
        "审批实例",
        "MENU",
        "/approval/instances",
        "ApprovalInstances",
        "approval:center",
        37,
    ),
    (
        "approval:todo",
        "我的待办",
        "MENU",
        "/approval/todo",
        "ApprovalTodo",
        "approval:center",
        38,
    ),
    (
        "approval:done",
        "我的已办",
        "MENU",
        "/approval/done",
        "ApprovalDone",
        "approval:center",
        39,
    ),
    (
        "approval:cc",
        "抄送我的",
        "MENU",
        "/approval/cc",
        "ApprovalCc",
        "approval:center",
        40,
    ),
    (
        "approval:definition:create",
        "新增审批定义",
        "BUTTON",
        None,
        None,
        "approval:definition",
        1,
    ),
    (
        "approval:definition:update",
        "编辑审批定义",
        "BUTTON",
        None,
        None,
        "approval:definition",
        2,
    ),
    (
        "approval:definition:publish",
        "发布审批定义",
        "BUTTON",
        None,
        None,
        "approval:definition",
        3,
    ),
    ("approval:task", "查看审批任务", "BUTTON", None, None, "approval:instance", 1),
    ("approval:task:approve", "审批通过", "BUTTON", None, None, "approval:instance", 2),
    ("approval:task:reject", "审批驳回", "BUTTON", None, None, "approval:instance", 3),
    ("approval:task:transfer", "审批转交", "BUTTON", None, None, "approval:instance", 4),
    (
        "approval:instance:cancel",
        "撤回审批实例",
        "BUTTON",
        None,
        None,
        "approval:instance",
        5,
    ),
]


def _permission_id_by_code(connection, code: str) -> int | None:
    """Fetch a non-deleted permission id by code."""
    return connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_permissions
            WHERE code = :code AND is_deleted = FALSE
            """
        ),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Seed approval menu and button permissions and grant them to super admin."""
    connection = op.get_bind()
    super_admin_role_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_roles
            WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE
            LIMIT 1
            """
        )
    ).scalar_one_or_none()

    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code) if parent_code else None
        existing_id = _permission_id_by_code(connection, code)
        payload = {
            "code": code,
            "name": name,
            "type": permission_type,
            "path": path,
            "route_name": route_name,
            "parent_id": parent_id,
            "sort": sort,
        }
        if existing_id is None:
            permission_id = connection.execute(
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
        else:
            payload["id"] = existing_id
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
            permission_id = existing_id

        if super_admin_role_id is not None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    VALUES (:role_id, :permission_id, 1)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": super_admin_role_id, "permission_id": permission_id},
            )


def downgrade() -> None:
    """Remove approval permissions seeded by this migration."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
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
