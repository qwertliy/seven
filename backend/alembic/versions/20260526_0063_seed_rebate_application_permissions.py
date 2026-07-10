"""seed rebate application permissions

Revision ID: 20260526_0063
Revises: 20260525_0062
Create Date: 2026-05-26
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260526_0063"
down_revision = "20260525_0062"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("finance:rebate-application:detail", "查看返费支出详情", "BUTTON", None, None, "finance:rebate-application:menu", 1),
    ("finance:rebate-application:create", "新增返费支出", "BUTTON", None, None, "finance:rebate-application:menu", 2),
    ("finance:rebate-application:submit", "提交返费审批", "BUTTON", None, None, "finance:rebate-application:menu", 3),
    ("finance:rebate-application:pay", "确认返费付款", "BUTTON", None, None, "finance:rebate-application:menu", 4),
    ("finance:rebate-application:export", "导出返费支出", "BUTTON", None, None, "finance:rebate-application:menu", 5),
    ("crm:c-deal:rebate-apply", "申请返费", "BUTTON", None, None, "crm:c-deal:list", 9),
)


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one active permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(
    connection,
    code: str,
    name: str,
    permission_type: str,
    path: str | None,
    route_name: str | None,
    parent_code: str | None,
    sort: int,
) -> int:
    """Insert or update one permission and return its id."""
    parent_id = _permission_id_by_code(connection, parent_code)
    existing_id = _permission_id_by_code(connection, code)
    payload = {
        "code": code,
        "name": name,
        "type": permission_type,
        "path": path,
        "route_name": route_name,
        "parent_id": parent_id,
        "sort": sort,
    }
    if existing_id is None:
        columns = {column["name"] for column in sa.inspect(connection).get_columns("unified_permissions", schema="public")}
        if "is_system" in columns:
            return connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions
                        (code, name, type, path, route_name, parent_id, sort, status, is_system, is_deleted, created_by, updated_by)
                    VALUES
                        (:code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', TRUE, FALSE, 1, 1)
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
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
            WHERE id = :permission_id
            """
        ),
        {**payload, "permission_id": existing_id},
    )
    return existing_id


def upgrade() -> None:
    """Seed rebate application permissions and grant them to super admin."""
    connection = op.get_bind()
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    for permission in PERMISSIONS:
        permission_id = _seed_permission(connection, *permission)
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
    """Remove seeded rebate application permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
