"""add practice question bank status permission

Revision ID: 40d1275ea4c2
Revises: 1d9fe63964fa
Create Date: 2026-07-21 09:12:12.385573
"""
from alembic import op
import sqlalchemy as sa



revision = '40d1275ea4c2'
down_revision = '1d9fe63964fa'
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("education:practice-question-bank:update-status", "停用/启用题库", "BUTTON", None, None, "education:practice-question-bank:menu", 3),
)


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Add practice question bank status permission idempotently."""
    connection = op.get_bind()
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = _permission_id(connection, parent_code) if parent_code else None
        existing_id = _permission_id(connection, code)
        values = {
            "parent_id": parent_id,
            "type": permission_type,
            "code": code,
            "name": name,
            "path": path,
            "route_name": route_name,
            "sort": sort,
        }
        if existing_id is None:
            existing_id = connection.execute(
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
                    SET parent_id = :parent_id,
                        type = :type,
                        name = :name,
                        path = :path,
                        route_name = :route_name,
                        sort = :sort,
                        status = 'ACTIVE',
                        is_deleted = false,
                        updated_by = 1
                    WHERE code = :code
                    """
                ),
                values,
            )
        source_menu_id = _permission_id(connection, "education:question-bank:menu")
        if source_menu_id is None or existing_id is None:
            continue
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT role_id, :permission_id, 1
                FROM unified_role_permissions
                WHERE permission_id = :source_menu_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"source_menu_id": source_menu_id, "permission_id": int(existing_id)},
        )


def downgrade() -> None:
    """Remove practice question bank status permission."""
    connection = op.get_bind()
    permission_id = _permission_id(connection, "education:practice-question-bank:update-status")
    if permission_id is None:
        return
    connection.execute(
        sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
        {"permission_id": permission_id},
    )
    connection.execute(
        sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"),
        {"permission_id": permission_id},
    )
