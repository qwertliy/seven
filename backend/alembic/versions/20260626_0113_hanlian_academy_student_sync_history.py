"""allow hanlian academy sync history to keep every attempt

Revision ID: 20260626_0113
Revises: 20260624_0112
Create Date: 2026-06-26
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260626_0113"
down_revision = "20260624_0112"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one public table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def upgrade() -> None:
    """Drop the unique constraint so every sync attempt can be stored as a new row."""
    connection = op.get_bind()
    if not _table_exists(connection, "hanlian_academy_student_sync_records"):
        return
    with op.batch_alter_table("hanlian_academy_student_sync_records") as batch:
        batch.drop_constraint("uq_hanlian_academy_student_sync_order_scene", type_="unique")


def downgrade() -> None:
    """Restore the unique constraint for old single-row behavior."""
    connection = op.get_bind()
    if not _table_exists(connection, "hanlian_academy_student_sync_records"):
        return
    with op.batch_alter_table("hanlian_academy_student_sync_records") as batch:
        batch.create_unique_constraint("uq_hanlian_academy_student_sync_order_scene", ["order_id", "sync_scene"])
