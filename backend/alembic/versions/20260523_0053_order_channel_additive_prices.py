"""order channel additive prices

Revision ID: 20260523_0053
Revises: 20260523_0052
Create Date: 2026-05-23
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260523_0053"
down_revision = "20260523_0052"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("system:order-channel:request-history", "查看渠道审核记录", "BUTTON", None, None, "system:order-channel:menu", 7),
)


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed channel request history permission."""
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {
            "parent_id": parent_id,
            "type": permission_type,
            "code": code,
            "name": name,
            "path": path,
            "route_name": route_name,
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
            permission_id = existing_id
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
                        updated_by = 1,
                        updated_at = NOW()
                    WHERE id = :permission_id
                    """
                ),
                {**payload, "permission_id": permission_id},
            )
        if super_admin_role_id:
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


def upgrade() -> None:
    """Drop obsolete channel flags/sort and add request history permission."""
    connection = op.get_bind()
    for column_name in ("is_special", "requires_transfer_screenshot", "sort"):
        if _column_exists(connection, "system_order_channels", column_name):
            op.drop_column("system_order_channels", column_name)
    _seed_permissions(connection)


def downgrade() -> None:
    """Restore obsolete channel columns and remove request history permission."""
    connection = op.get_bind()
    if not _column_exists(connection, "system_order_channels", "is_special"):
        op.add_column("system_order_channels", sa.Column("is_special", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    if not _column_exists(connection, "system_order_channels", "requires_transfer_screenshot"):
        op.add_column("system_order_channels", sa.Column("requires_transfer_screenshot", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    if not _column_exists(connection, "system_order_channels", "sort"):
        op.add_column("system_order_channels", sa.Column("sort", sa.Integer(), nullable=False, server_default="0"))
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
