"""restore missing c-order revision chain compatibility

Revision ID: 20260622_0103
Revises: 20260617_0101
Create Date: 2026-06-22
"""

from __future__ import annotations

from alembic import op

revision = "20260622_0103"
down_revision = "20260617_0101"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Keep the revision chain compatible with deployed databases."""
    op.execute("SELECT 1")


def downgrade() -> None:
    """No-op compatibility revision."""
    op.execute("SELECT 1")
