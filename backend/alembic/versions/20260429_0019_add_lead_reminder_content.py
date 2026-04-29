"""add lead reminder content

Revision ID: 20260429_0019
Revises: 20260429_0018
Create Date: 2026-04-29
"""

from alembic import op
import sqlalchemy as sa


revision = "20260429_0019"
down_revision = "20260429_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("leads")}
    if "reminder_content" not in columns:
        op.add_column("leads", sa.Column("reminder_content", sa.Text(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("leads")}
    if "reminder_content" in columns:
        op.drop_column("leads", "reminder_content")
