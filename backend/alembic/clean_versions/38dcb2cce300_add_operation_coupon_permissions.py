"""add operation coupon permissions

Revision ID: 38dcb2cce300
Revises: 7c88e95313c0
Create Date: 2026-07-15 11:12:08

This revision restores a migration that was executed on the shared
jh_edu_dev database but was missing from the clean migration directory.
"""
from alembic import op
import sqlalchemy as sa


revision = "38dcb2cce300"
down_revision = "7c88e95313c0"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("operation:management:menu", "运营管理", "MENU", None, None, None, 70),
    (
        "operation:coupon:menu",
        "优惠券",
        "MENU",
        "/operation/coupons",
        "OperationCoupons",
        "operation:management:menu",
        20,
    ),
    (
        "operation:coupon:list",
        "查看优惠券列表",
        "BUTTON",
        "/api/admin/operation/coupons",
        None,
        "operation:coupon:menu",
        10,
    ),
)


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Restore operation coupon permissions idempotently."""
    connection = op.get_bind()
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


def downgrade() -> None:
    """Remove the restored operation coupon permission nodes."""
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
            sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )
