"""rename fund ledger link permission

Revision ID: be3045f457ff
Revises: 92e0d125166a
Create Date: 2026-07-12 09:46:47.797085
"""
from alembic import op
import sqlalchemy as sa



revision = 'be3045f457ff'
down_revision = '92e0d125166a'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = '关联订单流水'
            WHERE code = 'crm:c-deal:fund-ledger-apply'
              AND name IS DISTINCT FROM '关联订单流水'
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = '提交订单流水确认审批'
            WHERE code = 'crm:c-deal:fund-ledger-apply'
              AND name IS DISTINCT FROM '提交订单流水确认审批'
            """
        )
    )
