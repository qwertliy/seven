"""add refund application attachments

Revision ID: 9e714e259ed0
Revises: 20260706_0001
Create Date: 2026-07-08 11:09:25.706800
"""
from alembic import op
import sqlalchemy as sa



revision = '9e714e259ed0'
down_revision = '20260706_0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "finance_refund_applications",
        sa.Column("attachment_files", sa.JSON(), nullable=True, comment="退款申请附件"),
    )


def downgrade() -> None:
    op.drop_column("finance_refund_applications", "attachment_files")
