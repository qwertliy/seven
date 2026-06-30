"""align permission menu labels with sidebar

Revision ID: 20260615_0093
Revises: 20260612_0092
Create Date: 2026-06-15 18:30:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260615_0093"
down_revision = "20260612_0092"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Align stored permission menu labels with the sidebar navigation."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = '课程管理', updated_by = 1
            WHERE code = 'product:menu' AND is_deleted = false
            """
        )
    )


def downgrade() -> None:
    """Restore the previous product menu label."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = '产品管理', updated_by = 1
            WHERE code = 'product:menu' AND is_deleted = false
            """
        )
    )
