"""add student portal profile fields

Revision ID: 5d6153151936
Revises: b3b73d129fff
Create Date: 2026-07-14 15:01:11.646815
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "5d6153151936"
down_revision = "b3b73d129fff"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("students")}
    if "avatar" not in columns:
        op.add_column("students", sa.Column("avatar", sa.String(length=255), nullable=True, comment="头像地址"))
    if "email" not in columns:
        op.add_column("students", sa.Column("email", sa.String(length=128), nullable=True, comment="邮箱"))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("students")}
    if "email" in columns:
        op.drop_column("students", "email")
    if "avatar" in columns:
        op.drop_column("students", "avatar")
