"""seed ai assistant request queue permissions

Revision ID: 0f05466e31f4
Revises: 2eae0c9231fb
Create Date: 2026-07-16 11:35:49.382391
"""
from alembic import op
import sqlalchemy as sa


revision = '0f05466e31f4'
down_revision = '2eae0c9231fb'
branch_labels = None
depends_on = None


PERMISSIONS = [
    {
        "code": "ai-assistant:management:menu",
        "name": "AI助理",
        "type": "MENU",
        "parent_code": None,
        "path": None,
        "component": None,
        "icon": "bot",
        "method": None,
        "route_name": None,
        "sort": 82,
    },
    {
        "code": "ai-assistant:request-queue:menu",
        "name": "AI请求队列",
        "type": "MENU",
        "parent_code": "ai-assistant:management:menu",
        "path": "/ai-assistant/request-queue",
        "component": "aiAssistant/RequestQueuePage",
        "icon": "robot",
        "method": None,
        "route_name": "AiAssistantRequestQueue",
        "sort": 10,
    },
    {
        "code": "ai-assistant:request-queue:view",
        "name": "查看AI请求队列",
        "type": "VIEW",
        "parent_code": "ai-assistant:request-queue:menu",
        "path": "/ai-assistant/request-queue",
        "component": None,
        "icon": None,
        "method": "GET",
        "route_name": None,
        "sort": 10,
    },
    {
        "code": "ai-assistant:request-queue:process",
        "name": "处理AI请求",
        "type": "BUTTON",
        "parent_code": "ai-assistant:request-queue:menu",
        "path": None,
        "component": None,
        "icon": None,
        "method": None,
        "route_name": None,
        "sort": 20,
    },
    {
        "code": "ai-assistant:request-queue:export",
        "name": "导出AI请求队列",
        "type": "BUTTON",
        "parent_code": "ai-assistant:request-queue:menu",
        "path": None,
        "component": None,
        "icon": None,
        "method": None,
        "route_name": None,
        "sort": 30,
    },
    {
        "code": "ai-assistant:request-queue:knowledge-config",
        "name": "配置AI知识源",
        "type": "BUTTON",
        "parent_code": "ai-assistant:request-queue:menu",
        "path": None,
        "component": None,
        "icon": None,
        "method": None,
        "route_name": None,
        "sort": 40,
    },
]


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_permissions
            WHERE code = :code AND is_deleted = false
            LIMIT 1
            """
        ),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_permission(connection, item: dict) -> int:
    """Create or update one AI assistant permission node idempotently."""
    parent_id = _permission_id(connection, item["parent_code"]) if item["parent_code"] else None
    permission_id = _permission_id(connection, item["code"])
    payload = {
        "parent_id": parent_id,
        "type": item["type"],
        "code": item["code"],
        "name": item["name"],
        "path": item["path"],
        "component": item["component"],
        "icon": item["icon"],
        "method": item["method"],
        "route_name": item["route_name"],
        "sort": item["sort"],
    }
    if permission_id is None:
        return connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, component, icon, method,
                    route_name, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, :type, :code, :name, :path, :component, :icon, :method,
                    :route_name, :sort, 'ACTIVE', false, 1, 1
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
                component = :component,
                icon = :icon,
                method = :method,
                route_name = :route_name,
                sort = :sort,
                status = 'ACTIVE',
                is_deleted = false,
                updated_by = 1
            WHERE id = :permission_id
            """
        ),
        {**payload, "permission_id": permission_id},
    )
    return permission_id


def _grant_from_permission(connection, source_code: str, target_id: int) -> None:
    """Grant target permission to roles already owning a source permission."""
    source_id = _permission_id(connection, source_code)
    if source_id is None:
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :target_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :source_id
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        ),
        {"source_id": source_id, "target_id": target_id},
    )


def upgrade() -> None:
    connection = op.get_bind()
    for item in PERMISSIONS:
        permission_id = _upsert_permission(connection, item)
        parent_code = item["parent_code"]
        if parent_code:
            _grant_from_permission(connection, parent_code, permission_id)
        else:
            _grant_from_permission(connection, "dashboard:view", permission_id)


def downgrade() -> None:
    connection = op.get_bind()
    for item in reversed(PERMISSIONS):
        permission_id = _permission_id(connection, item["code"])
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
                SET is_deleted = true,
                    status = 'DISABLED',
                    updated_by = 1
                WHERE id = :permission_id
                """
            ),
            {"permission_id": permission_id},
        )
