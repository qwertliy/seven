"""add operation notification delete permission

Revision ID: 4b96458278f8
Revises: ebb8c019c5b5
Create Date: 2026-07-16 09:41:56.179559
"""
from alembic import op
import sqlalchemy as sa



revision = '4b96458278f8'
down_revision = 'ebb8c019c5b5'
branch_labels = None
depends_on = None


PERMISSION_CODE = "operation:notification:delete"
PARENT_CODE = "operation:notification:menu"
SOURCE_CODE = "operation:notification:update"


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Add delete permission and grant it to existing notification editors."""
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
                ) VALUES (
                    :parent_id, 'BUTTON', :code, '删除消息通知', NULL, NULL, 4,
                    'ACTIVE', false, 1, 1
                ) RETURNING id
                """
            ),
            {"parent_id": parent_id, "code": PERMISSION_CODE},
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id, type = 'BUTTON', name = '删除消息通知',
                    path = NULL, route_name = NULL, sort = 4,
                    status = 'ACTIVE', is_deleted = false, updated_by = 1
                WHERE id = :permission_id
                """
            ),
            {"parent_id": parent_id, "permission_id": permission_id},
        )

    source_id = _permission_id(connection, SOURCE_CODE)
    if source_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT role_id, :permission_id, 1
                FROM unified_role_permissions
                WHERE permission_id = :source_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"source_id": source_id, "permission_id": permission_id},
        )


def downgrade() -> None:
    """Disable the notification delete permission and remove role grants."""
    connection = op.get_bind()
    permission_id = _permission_id(connection, PERMISSION_CODE)
    if permission_id is None:
        return
    connection.execute(
        sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
        {"permission_id": permission_id},
    )
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET status = 'DISABLED', is_deleted = true, updated_by = 1
            WHERE id = :permission_id
            """
        ),
        {"permission_id": permission_id},
    )
