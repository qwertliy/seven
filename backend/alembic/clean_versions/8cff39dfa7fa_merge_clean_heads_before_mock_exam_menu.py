"""merge clean heads before mock exam menu

Revision ID: 8cff39dfa7fa
Revises: b13064214eea, e3a6346030b2
Create Date: 2026-07-17 16:38:31.924491
"""
from alembic import op
import sqlalchemy as sa



revision = '8cff39dfa7fa'
down_revision = ('b13064214eea', 'e3a6346030b2')
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Merge clean heads before mock exam menu."""
    pass


def downgrade() -> None:
    """Split the merged clean heads."""
    pass
