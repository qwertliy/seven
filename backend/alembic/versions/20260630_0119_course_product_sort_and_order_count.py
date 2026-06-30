"""add course product sort order

Revision ID: 20260630_0119
Revises: 20260625_0115
Create Date: 2026-06-30
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260630_0119"
down_revision = "20260625_0115"
branch_labels = None
depends_on = None


PERMISSION = {
    "code": "product:package:sort",
    "name": "产品排序",
    "type": "BUTTON",
    "path": None,
    "route_name": None,
    "parent_code": "product:package:menu",
    "sort": 8,
}


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one public table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists on a table."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_sort_permission(connection) -> int | None:
    """Insert or update the product sort permission."""
    if not _table_exists(connection, "unified_permissions"):
        return None
    parent_id = _permission_id_by_code(connection, PERMISSION["parent_code"])
    existing_id = _permission_id_by_code(connection, PERMISSION["code"])
    payload = {
        "code": PERMISSION["code"],
        "name": PERMISSION["name"],
        "type": PERMISSION["type"],
        "path": PERMISSION["path"],
        "route_name": PERMISSION["route_name"],
        "parent_id": parent_id,
        "sort": PERMISSION["sort"],
    }
    if existing_id is None:
        return connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions
                    (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                VALUES
                    (:code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', FALSE, 1, 1)
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = :name,
                type = :type,
                path = :path,
                route_name = :route_name,
                parent_id = :parent_id,
                sort = :sort,
                status = 'ACTIVE',
                is_deleted = FALSE,
                updated_by = 1
            WHERE id = :id
            """
        ),
        {**payload, "id": existing_id},
    )
    return existing_id


def _grant_sort_permission(connection, permission_id: int) -> None:
    """Grant product sort permission to compatible existing roles."""
    if not _table_exists(connection, "unified_role_permissions"):
        return
    update_permission_id = _permission_id_by_code(connection, "product:package:update")
    if update_permission_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT DISTINCT role_id, :permission_id, COALESCE(created_by, 1)
                FROM unified_role_permissions
                WHERE permission_id = :update_permission_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"permission_id": permission_id, "update_permission_id": update_permission_id},
        )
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
    if _table_exists(connection, "operation_permission_rules") and update_permission_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO operation_permission_rules
                    (role_id, permission_id, scope_type, scope_value, status, created_by, updated_by)
                SELECT role_id, :permission_id, scope_type, scope_value, status, COALESCE(created_by, 1), COALESCE(updated_by, 1)
                FROM operation_permission_rules
                WHERE permission_id = :update_permission_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"permission_id": permission_id, "update_permission_id": update_permission_id},
        )
    if _table_exists(connection, "operation_permission_rules") and super_admin_role_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO operation_permission_rules
                    (role_id, permission_id, scope_type, scope_value, status, created_by, updated_by)
                VALUES
                    (:role_id, :permission_id, 'ALL', NULL, 'ACTIVE', 1, 1)
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"role_id": super_admin_role_id, "permission_id": permission_id},
        )


def upgrade() -> None:
    """Add product display sort order and permission seed."""
    connection = op.get_bind()
    if _table_exists(connection, "course_products"):
        if not _column_exists(connection, "course_products", "sort_order"):
            op.add_column(
                "course_products",
                sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0", comment="排序"),
            )
        if not _index_exists(connection, "course_products", "ix_course_products_sort_order"):
            op.create_index("ix_course_products_sort_order", "course_products", ["sort_order"])
        op.execute("COMMENT ON COLUMN course_products.sort_order IS '排序'")
    permission_id = _seed_sort_permission(connection)
    if permission_id is not None:
        _grant_sort_permission(connection, permission_id)


def downgrade() -> None:
    """Remove product display sort order."""
    connection = op.get_bind()
    if _table_exists(connection, "course_products"):
        if _index_exists(connection, "course_products", "ix_course_products_sort_order"):
            op.drop_index("ix_course_products_sort_order", table_name="course_products")
        if _column_exists(connection, "course_products", "sort_order"):
            op.drop_column("course_products", "sort_order")
