"""add ai assistant action pending permissions

Revision ID: 33948ef0ebe0
Revises: e8c9050e5b14
Create Date: 2026-07-16 09:56:08.066007
"""
from alembic import op
import sqlalchemy as sa


revision = '33948ef0ebe0'
down_revision = 'e8c9050e5b14'
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("ai:assistant:menu", "AI助理", "MENU", None, "AiAssistant", None, 31),
    (
        "ai:action-pending:menu",
        "待确认动作",
        "MENU",
        "/ai/action-pending",
        "AiActionPending",
        "ai:assistant:menu",
        1,
    ),
    ("ai:action-pending:view", "查看待确认动作", "VIEW", None, None, "ai:action-pending:menu", 1),
    ("ai:action-pending:confirm", "确认执行待确认动作", "BUTTON", None, None, "ai:action-pending:menu", 2),
    ("ai:action-pending:reject", "驳回待确认动作", "BUTTON", None, None, "ai:action-pending:menu", 3),
    ("ai:action-pending:transfer", "转人工处理待确认动作", "BUTTON", None, None, "ai:action-pending:menu", 4),
    ("ai:action-pending:approve", "发起待确认动作审批", "BUTTON", None, None, "ai:action-pending:menu", 5),
)


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_permissions(connection) -> dict[str, int]:
    """Upsert AI assistant permission nodes and preserve the menu tree."""
    permission_ids: dict[str, int] = {}
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = permission_ids.get(parent_code) if parent_code else None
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


def _grant_existing_operation_roles(connection, permission_ids: dict[str, int]) -> None:
    """Grant AI assistant permissions to roles that already own operation management."""
    source_permission_id = _permission_id(connection, "operation:management:menu")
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
    """Seed AI assistant pending action permissions idempotently."""
    connection = op.get_bind()
    _grant_existing_operation_roles(connection, _upsert_permissions(connection))


def downgrade() -> None:
    """Soft-delete AI assistant pending action permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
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
