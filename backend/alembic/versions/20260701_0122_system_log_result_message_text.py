"""alter system log result message to text

Revision ID: 20260701_0122
Revises: 20260630_0121
Create Date: 2026-07-01
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260701_0122"
down_revision = "20260630_0121"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Allow system operation logs to keep complete result messages."""
    with op.batch_alter_table("system_logs") as batch:
        batch.alter_column(
            "result_message",
            existing_type=sa.String(length=255),
            type_=sa.Text(),
            existing_nullable=True,
            existing_comment="结果消息",
            comment="结果消息",
        )


def downgrade() -> None:
    """Restore result messages to the previous 255-character limit."""
    with op.batch_alter_table("system_logs") as batch:
        batch.alter_column(
            "result_message",
            existing_type=sa.Text(),
            type_=sa.String(length=255),
            existing_nullable=True,
            existing_comment="结果消息",
            comment="结果消息",
        )
