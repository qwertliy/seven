"""remove storage upload permission requirement

Revision ID: f833d69d2f61
Revises: f41ddb9ae589
Create Date: 2026-07-08 16:18:09.088939
"""
from alembic import op
import sqlalchemy as sa


revision = 'f833d69d2f61'
down_revision = 'f41ddb9ae589'
branch_labels = None
depends_on = None


PERMISSION_CODE = "storage:upload"


def _permission_id(connection) -> int | None:
    """Return the storage upload permission id if it exists."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": PERMISSION_CODE},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Remove the standalone storage upload permission from permission center."""
    connection = op.get_bind()
    permission_id = _permission_id(connection)
    if permission_id is None:
        return
    connection.execute(
        sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
        {"permission_id": permission_id},
    )
    connection.execute(
        sa.text("UPDATE unified_permissions SET is_deleted = true, status = 'INACTIVE', updated_by = 1 WHERE id = :permission_id"),
        {"permission_id": permission_id},
    )


def downgrade() -> None:
    """Restore the old storage upload button permission if this migration is rolled back."""
    connection = op.get_bind()
    parent_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'crm:b-enterprise' AND is_deleted = false LIMIT 1")
    ).scalar_one_or_none()
    if parent_id is None:
        return
    permission_id = _permission_id(connection)
    if permission_id is None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, 'BUTTON', :code, '文件上传', NULL, NULL, 11,
                    'ACTIVE', false, 1, 1
                )
                """
            ),
            {"parent_id": parent_id, "code": PERMISSION_CODE},
        )
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = 'BUTTON',
                    name = '文件上传',
                    path = NULL,
                    route_name = NULL,
                    sort = 11,
                    status = 'ACTIVE',
                    is_deleted = false,
                    updated_by = 1
                WHERE id = :id
                """
            ),
            {"parent_id": parent_id, "id": permission_id},
        )
