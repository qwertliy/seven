"""add fire operator sync history permission

Revision ID: 20260522_0048
Revises: 20260522_0047b
Create Date: 2026-05-22
"""

from alembic import op
import sqlalchemy as sa

revision = "20260522_0048"
down_revision = "20260522_0047b"
branch_labels = None
depends_on = None


PERMISSION = {
    "code": "education:lifecycle:fire-operator:sync-history",
    "name": "查看同步记录",
    "type": "BUTTON",
    "parent_code": "education:lifecycle:fire-operator:menu",
    "sort": 15,
}


def upgrade() -> None:
    """Seed fire operator sync history permission."""
    connection = op.get_bind()
    parent_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": PERMISSION["parent_code"]},
    ).scalar_one_or_none()
    existing_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": PERMISSION["code"]},
    ).scalar_one_or_none()
    payload = {
        "parent_id": parent_id,
        "type": PERMISSION["type"],
        "code": PERMISSION["code"],
        "name": PERMISSION["name"],
        "sort": PERMISSION["sort"],
    }
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (parent_id, type, code, name, sort, status, is_deleted, created_by, updated_by)
                VALUES (:parent_id, :type, :code, :name, :sort, 'ACTIVE', FALSE, 1, 1)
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
                SET parent_id = :parent_id, type = :type, name = :name, sort = :sort, status = 'ACTIVE', is_deleted = FALSE, updated_by = 1
                WHERE id = :id
                """
            ),
            payload,
        )
        permission_id = existing_id
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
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
    """Soft delete fire operator sync history permission."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET is_deleted = TRUE, status = 'DISABLED', updated_by = 1
            WHERE code = :code
            """
        ),
        {"code": PERMISSION["code"]},
    )
