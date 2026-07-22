"""add student pad permission

Revision ID: dbda43a6885d
Revises: 9eca40567bfa
Create Date: 2026-07-21 11:34:08.060999
"""
import sqlalchemy as sa
from alembic import op



revision = "dbda43a6885d"
down_revision = "9eca40567bfa"
branch_labels = None
depends_on = None


PERMISSION_CODE = "education:mock-exam-pad:student-view"
PARENT_CODE = "education:mock-exam-pad:menu"
SOURCE_PERMISSION_CODE = "education:mock-exam-pad:view"


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by its stable code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Seed the student PAD view permission and grant it to compatible roles."""
    connection = op.get_bind()
    parent_id = _permission_id(connection, PARENT_CODE)
    if parent_id is None:
        return

    permission_id = _permission_id(connection, PERMISSION_CODE)
    values = {
        "parent_id": parent_id,
        "code": PERMISSION_CODE,
        "name": "查看学员PAD模考",
        "sort": 3,
    }
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                ) VALUES (
                    :parent_id, 'BUTTON', :code, :name, NULL, NULL, :sort,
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
                    type = 'BUTTON',
                    name = :name,
                    path = NULL,
                    route_name = NULL,
                    sort = :sort,
                    status = 'ACTIVE',
                    is_deleted = false,
                    updated_by = 1
                WHERE code = :code
                """
            ),
            values,
        )

    source_id = _permission_id(connection, SOURCE_PERMISSION_CODE)
    if source_id is None:
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :permission_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :source_id
            ON CONFLICT DO NOTHING
            """
        ),
        {"source_id": source_id, "permission_id": int(permission_id)},
    )


def downgrade() -> None:
    """Remove the student PAD permission and its role assignments."""
    connection = op.get_bind()
    permission_id = _permission_id(connection, PERMISSION_CODE)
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
