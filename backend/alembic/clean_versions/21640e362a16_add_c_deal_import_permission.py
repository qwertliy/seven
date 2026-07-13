"""add c deal import permission

Revision ID: 21640e362a16
Revises: d86d547ec9a9
Create Date: 2026-07-13 10:31:36.913404
"""
from alembic import op
import sqlalchemy as sa



revision = '21640e362a16'
down_revision = 'd86d547ec9a9'
branch_labels = None
depends_on = None


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_c_deal_import_permission(connection) -> None:
    """Create or update the C-end deal import permission idempotently."""
    parent_id = _permission_id(connection, "crm:c-deal:list")
    source_id = _permission_id(connection, "crm:c-deal:create")
    if parent_id is None:
        return
    permission_id = _permission_id(connection, "crm:c-deal:import")
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, 'BUTTON', 'crm:c-deal:import', '导入成交', NULL, NULL, 2,
                    'ACTIVE', false, 1, 1
                )
                RETURNING id
                """
            ),
            {"parent_id": parent_id},
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = 'BUTTON',
                    name = '导入成交',
                    path = NULL,
                    route_name = NULL,
                    sort = 2,
                    status = 'ACTIVE',
                    updated_by = 1
                WHERE id = :permission_id
                """
            ),
            {"parent_id": parent_id, "permission_id": permission_id},
        )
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


def upgrade() -> None:
    connection = op.get_bind()
    _upsert_c_deal_import_permission(connection)


def downgrade() -> None:
    connection = op.get_bind()
    permission_id = _permission_id(connection, "crm:c-deal:import")
    if permission_id is None:
        return
    connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
    connection.execute(
        sa.text("UPDATE unified_permissions SET is_deleted = true, status = 'DISABLED', updated_by = 1 WHERE id = :permission_id"),
        {"permission_id": permission_id},
    )
