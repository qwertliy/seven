"""add feishu sync fields for approval center

Revision ID: 20260423_0012
Revises: 20260422_0011
Create Date: 2026-04-23 12:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260423_0012"
down_revision = "20260422_0011"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    inspector = sa.inspect(connection)
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def upgrade() -> None:
    """Add Feishu sync helper fields."""
    connection = op.get_bind()

    if not _column_exists(connection, "approval_definitions", "feishu_approval_code"):
        op.add_column("approval_definitions", sa.Column("feishu_approval_code", sa.String(length=128), nullable=True))

    if not _column_exists(connection, "approval_instances", "feishu_instance_link"):
        op.add_column("approval_instances", sa.Column("feishu_instance_link", sa.String(length=512), nullable=True))


def downgrade() -> None:
    """Drop Feishu sync helper fields."""
    connection = op.get_bind()

    if _column_exists(connection, "approval_instances", "feishu_instance_link"):
        op.drop_column("approval_instances", "feishu_instance_link")

    if _column_exists(connection, "approval_definitions", "feishu_approval_code"):
        op.drop_column("approval_definitions", "feishu_approval_code")
