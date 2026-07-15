"""add my invoice reissue permission

Revision ID: c3f24c2f9a2f
Revises: 5c3164cf946b
Create Date: 2026-07-14 16:49:20.253442
"""
from alembic import op
import sqlalchemy as sa


revision = 'c3f24c2f9a2f'
down_revision = '5c3164cf946b'
branch_labels = None
depends_on = None


PERMISSION_CODE = "invoice:my-invoice:reissue"
PARENT_CODE = "invoice:my-invoice:menu"


def upgrade() -> None:
    """Add the my-invoice reissue button permission idempotently."""
    connection = op.get_bind()
    parent_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": PARENT_CODE},
    ).scalar_one_or_none()
    if parent_id is None:
        return
    permission_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": PERMISSION_CODE},
    ).scalar_one_or_none()
    if permission_id is None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, 'BUTTON', :code, '重开发票', NULL, NULL, 3,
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
                    name = '重开发票',
                    path = NULL,
                    route_name = NULL,
                    sort = 3,
                    status = 'ACTIVE',
                    is_deleted = false,
                    updated_by = 1
                WHERE id = :id
                """
            ),
            {"parent_id": parent_id, "id": permission_id},
        )
    reissue_permission_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": PERMISSION_CODE},
    ).scalar_one_or_none()
    if reissue_permission_id is None:
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by, updated_by)
            SELECT role_id, :reissue_permission_id, 1, 1
            FROM unified_role_permissions
            WHERE permission_id = :parent_id
            ON CONFLICT DO NOTHING
            """
        ),
        {"parent_id": parent_id, "reissue_permission_id": reissue_permission_id},
    )


def downgrade() -> None:
    """Soft-delete the my-invoice reissue button permission."""
    connection = op.get_bind()
    permission_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": PERMISSION_CODE},
    ).scalar_one_or_none()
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
