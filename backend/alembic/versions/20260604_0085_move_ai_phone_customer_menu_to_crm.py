"""move ai phone customer menu to crm customer lead

Revision ID: 20260604_0085
Revises: 20260604_0083
Create Date: 2026-06-04
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260604_0085"
down_revision = "20260604_0083"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Move AI phone customer menu under CRM customer lead and rename it."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = 'AI手机客户',
                parent_id = (
                    SELECT id FROM unified_permissions
                    WHERE code = 'crm:ai-phone-customer-lead:menu' AND is_deleted = FALSE
                    LIMIT 1
                ),
                sort = 3,
                updated_by = 1
            WHERE code = 'ai-phone:customer:menu' AND is_deleted = FALSE
            """
        )
    )


def downgrade() -> None:
    """Move AI phone customer menu back under AI phone root."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = 'AI客户管理',
                parent_id = (
                    SELECT id FROM unified_permissions
                    WHERE code = 'ai-phone:menu' AND is_deleted = FALSE
                    LIMIT 1
                ),
                sort = 3,
                updated_by = 1
            WHERE code = 'ai-phone:customer:menu' AND is_deleted = FALSE
            """
        )
    )
