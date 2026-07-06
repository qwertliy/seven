"""rename approval instance menu

Revision ID: 20260702_0123
Revises: 20260701_0122
Create Date: 2026-07-02
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260702_0123"
down_revision = "20260701_0122"
branch_labels = None
depends_on = None


RENAMED_PERMISSIONS = {
    "approval:instance": ("审批实例", "我的审批"),
    "approval:instance:view": ("查看审批实例", "查看我的审批"),
    "approval:instance:cancel": ("撤回审批实例", "撤回我的审批"),
}


def _rename_permissions(target_index: int) -> None:
    """Update approval instance permission display names."""
    connection = op.get_bind()
    for code, names in RENAMED_PERMISSIONS.items():
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = :name,
                    updated_by = 1
                WHERE code = :code
                  AND is_deleted = FALSE
                """
            ),
            {"code": code, "name": names[target_index]},
        )


def upgrade() -> None:
    """Rename the approval instance menu and related permissions."""
    _rename_permissions(1)


def downgrade() -> None:
    """Restore the previous approval instance menu and permission names."""
    _rename_permissions(0)
