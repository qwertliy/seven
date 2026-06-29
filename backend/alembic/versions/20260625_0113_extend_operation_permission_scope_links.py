"""extend operation permission scope relation fields

Revision ID: 20260625_0113
Revises: 20260624_0112
Create Date: 2026-06-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260625_0113"
down_revision = "20260624_0112"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add related user field mapping to operation scope rules."""
    op.add_column(
        "operation_permission_rules",
        sa.Column("related_user_fields", sa.JSON(), nullable=True, comment="相关用户ID字段列表"),
    )
    op.add_column(
        "operation_permission_rules",
        sa.Column("default_user_field", sa.String(length=64), nullable=True, comment="默认用户ID字段"),
    )


def downgrade() -> None:
    """Remove related user field mapping from operation scope rules."""
    op.drop_column("operation_permission_rules", "default_user_field")
    op.drop_column("operation_permission_rules", "related_user_fields")
