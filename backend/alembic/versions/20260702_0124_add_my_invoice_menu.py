"""add my invoice menu

Revision ID: 20260702_0124
Revises: 20260702_0123
Create Date: 2026-07-02
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260702_0124"
down_revision = "20260702_0123"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("invoice:management:menu", "发票管理", "MENU", None, None, None, 33),
    ("invoice:my-invoice:menu", "我的发票", "MENU", "/invoices/my-invoices", "FinanceMyInvoices", "invoice:management:menu", 1),
    ("invoice:my-invoice:view", "查看我的发票", "BUTTON", None, None, "invoice:my-invoice:menu", 1),
    ("invoice:my-invoice:detail", "查看我的发票详情", "BUTTON", None, None, "invoice:my-invoice:menu", 2),
]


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


def _grant_to_all_roles(connection, permission_ids: list[int]) -> None:
    """Grant these shared invoice permissions to every active role."""
    role_ids = [
        row[0]
        for row in connection.execute(
            sa.text("SELECT id FROM unified_roles WHERE is_deleted = FALSE")
        ).all()
    ]
    for role_id in role_ids:
        for permission_id in permission_ids:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    VALUES (:role_id, :permission_id, 1)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": role_id, "permission_id": permission_id},
            )


def upgrade() -> None:
    """Seed the invoice management menu and my invoice permissions."""
    connection = op.get_bind()
    permission_ids = [_seed_permission(connection, *permission) for permission in PERMISSIONS]
    _grant_to_all_roles(connection, permission_ids)


def downgrade() -> None:
    """Remove my invoice permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
