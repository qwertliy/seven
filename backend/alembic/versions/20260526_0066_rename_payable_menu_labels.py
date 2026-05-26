"""rename payable menu labels

Revision ID: 20260526_0066
Revises: 20260526_0065
Create Date: 2026-05-26
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260526_0066"
down_revision = "20260526_0065"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Rename existing finance payable menu labels."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = CASE code
                WHEN 'finance:payable:menu' THEN '应付账款'
                WHEN 'finance:refund-application:menu' THEN '退费支出'
                ELSE name
            END,
                updated_by = 1
            WHERE code IN ('finance:payable:menu', 'finance:refund-application:menu')
              AND is_deleted = FALSE
            """
        )
    )


def downgrade() -> None:
    """Restore previous finance payable menu labels."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = CASE code
                WHEN 'finance:payable:menu' THEN '应出账款'
                WHEN 'finance:refund-application:menu' THEN '退费申请'
                ELSE name
            END,
                updated_by = 1
            WHERE code IN ('finance:payable:menu', 'finance:refund-application:menu')
              AND is_deleted = FALSE
            """
        )
    )
