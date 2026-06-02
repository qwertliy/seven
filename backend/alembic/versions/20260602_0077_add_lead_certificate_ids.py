"""add lead intended certificate ids

Revision ID: 20260602_0077
Revises: 20260602_0076
Create Date: 2026-06-02
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260602_0077"
down_revision = "20260602_0076"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether a table column exists."""
    inspector = sa.inspect(connection)
    return column_name in {
        column["name"] for column in inspector.get_columns(table_name, schema="public")
    }


def upgrade() -> None:
    """Add the multi-select intended certificate field for C-end leads."""
    connection = op.get_bind()
    if not _column_exists(connection, "leads", "certificate_ids"):
        op.add_column("leads", sa.Column("certificate_ids", sa.JSON(), nullable=True, comment="意向证书ID列表"))
    op.execute(
        """
        UPDATE leads
        SET certificate_ids = json_build_array(certificate_id)
        WHERE certificate_id IS NOT NULL
          AND certificate_ids IS NULL
        """
    )
    apply_model_comments(connection, Base)


def downgrade() -> None:
    """Remove the multi-select intended certificate field."""
    connection = op.get_bind()
    if _column_exists(connection, "leads", "certificate_ids"):
        op.drop_column("leads", "certificate_ids")
