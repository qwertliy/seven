"""add hanlian academy sync result flags

Revision ID: 20260624_0111
Revises: 20260610_0090
Create Date: 2026-06-24
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260624_0111"
down_revision = "20260610_0090"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one public table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def upgrade() -> None:
    """Add sync result flags for Hanlian Academy paid-order sync records."""
    connection = op.get_bind()
    if not _table_exists(connection, "hanlian_academy_student_sync_records"):
        return
    with op.batch_alter_table("hanlian_academy_student_sync_records") as batch:
        batch.add_column(sa.Column("student_sync_success", sa.Boolean(), nullable=True, comment="学员信息是否同步成功"))
        batch.add_column(sa.Column("product_sync_success", sa.Boolean(), nullable=True, comment="产品信息是否同步成功"))


def downgrade() -> None:
    """Remove sync result flags for Hanlian Academy paid-order sync records."""
    connection = op.get_bind()
    if not _table_exists(connection, "hanlian_academy_student_sync_records"):
        return
    with op.batch_alter_table("hanlian_academy_student_sync_records") as batch:
        batch.drop_column("product_sync_success")
        batch.drop_column("student_sync_success")
