"""seed exam rule view permission

Revision ID: 20260625_0114
Revises: 20260625_0113
Create Date: 2026-06-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260625_0114"
down_revision = "20260625_0113"
branch_labels = None
depends_on = None


def _permission_id_by_code(connection, code: str) -> int | None:
    """Fetch one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(connection) -> int | None:
    """Insert or update the exam rule view permission."""
    parent_id = _permission_id_by_code(connection, "education:exam-rule:menu")
    if parent_id is None:
        return None
    existing_id = _permission_id_by_code(connection, "education:exam-rule:view")
    payload = {
        "code": "education:exam-rule:view",
        "name": "查看考试规则",
        "type": "BUTTON",
        "path": None,
        "route_name": None,
        "parent_id": parent_id,
        "sort": 1,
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


def _grant_compatible_roles(connection, permission_id: int) -> None:
    """Grant view permission to roles that already own exam rule entry permissions."""
    source_ids = [
        item
        for item in (
            _permission_id_by_code(connection, "education:exam-rule:menu"),
            _permission_id_by_code(connection, "education:exam-rule:detail"),
            _permission_id_by_code(connection, "education:exam-rule:create"),
            _permission_id_by_code(connection, "education:exam-rule:update"),
        )
        if item is not None
    ]
    if source_ids:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT DISTINCT role_id, :permission_id, COALESCE(created_by, 1)
                FROM unified_role_permissions
                WHERE permission_id = ANY(:source_ids)
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"permission_id": permission_id, "source_ids": source_ids},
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


def upgrade() -> None:
    """Seed exam rule view permission and backfill compatible role grants."""
    connection = op.get_bind()
    permission_id = _seed_permission(connection)
    if permission_id is not None:
        _grant_compatible_roles(connection, permission_id)


def downgrade() -> None:
    """Keep seeded permissions in place on downgrade."""
    return
