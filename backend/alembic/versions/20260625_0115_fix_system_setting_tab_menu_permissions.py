"""fix system setting tab menu permissions

Revision ID: 20260625_0115
Revises: 20260625_0114
Create Date: 2026-06-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260625_0115"
down_revision = "20260625_0114"
branch_labels = None
depends_on = None


PERMISSIONS = [
    (
        "education:student-material:menu",
        "学员资料",
        "MENU",
        "/settings?tab=student-material",
        "StudentMaterialSettings",
        "settings:crm-lead-rule",
        20,
    ),
    (
        "education:exam-rule:menu",
        "考试规则",
        "MENU",
        "/settings?tab=exam-rule",
        "ExamRuleSettings",
        "settings:crm-lead-rule",
        30,
    ),
]


def _permission_id_by_code(connection, code: str) -> int | None:
    """Fetch one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Move setting-tab permissions into the visible menu tree."""
    connection = op.get_bind()
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        permission_id = _permission_id_by_code(connection, code)
        parent_id = _permission_id_by_code(connection, parent_code)
        if permission_id is None or parent_id is None:
            continue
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
            {
                "permission_id": permission_id,
                "name": name,
                "type": permission_type,
                "path": path,
                "route_name": route_name,
                "parent_id": parent_id,
                "sort": sort,
            },
        )


def downgrade() -> None:
    """Keep corrected permission tree metadata in place on downgrade."""
    return
