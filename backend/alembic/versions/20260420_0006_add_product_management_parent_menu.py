"""add product management parent menu

Revision ID: 20260420_0006
Revises: 20260420_0005
Create Date: 2026-04-20 16:05:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260420_0006"
down_revision = "20260420_0005"
branch_labels = None
depends_on = None


PRODUCT_PERMISSION = (
    "product:menu",
    "产品管理",
    "MENU",
    None,
    None,
    None,
    40,
)

CHILD_PERMISSION_CODES = (
    "certificate:menu",
    "certificate-basic-config:menu",
)


def _permission_id_by_code(connection, code: str) -> int | None:
    """Fetch a non-deleted permission id by code."""
    return connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_permissions
            WHERE code = :code AND is_deleted = FALSE
            """
        ),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Create the product management parent menu and reparent certificate menus."""
    connection = op.get_bind()
    code, name, permission_type, path, route_name, _, sort = PRODUCT_PERMISSION
    product_permission_id = _permission_id_by_code(connection, code)

    payload = {
        "code": code,
        "name": name,
        "type": permission_type,
        "path": path,
        "route_name": route_name,
        "sort": sort,
    }
    if product_permission_id is None:
        product_permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    NULL, :type, :code, :name, :path, :route_name, :sort,
                    'ACTIVE', FALSE, 1, 1
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        payload["id"] = product_permission_id
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = NULL,
                    type = :type,
                    name = :name,
                    path = :path,
                    route_name = :route_name,
                    sort = :sort,
                    status = 'ACTIVE',
                    is_deleted = FALSE,
                    updated_by = 1
                WHERE id = :id
                """
            ),
            payload,
        )

    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET parent_id = :parent_id,
                updated_by = 1
            WHERE code IN :codes
              AND is_deleted = FALSE
            """
        ).bindparams(sa.bindparam("codes", expanding=True)),
        {"parent_id": product_permission_id, "codes": list(CHILD_PERMISSION_CODES)},
    )

    super_admin_role_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_roles
            WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE
            LIMIT 1
            """
        )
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
            {"role_id": super_admin_role_id, "permission_id": product_permission_id},
        )


def downgrade() -> None:
    """Restore certificate menus to top level and remove the product parent menu."""
    connection = op.get_bind()
    product_permission_id = _permission_id_by_code(connection, PRODUCT_PERMISSION[0])

    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET parent_id = NULL,
                updated_by = 1
            WHERE code IN :codes
              AND is_deleted = FALSE
            """
        ).bindparams(sa.bindparam("codes", expanding=True)),
        {"codes": list(CHILD_PERMISSION_CODES)},
    )

    if product_permission_id is None:
        return

    connection.execute(
        sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
        {"permission_id": product_permission_id},
    )
    connection.execute(
        sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"),
        {"permission_id": product_permission_id},
    )
