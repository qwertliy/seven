"""merge fund ledger and work type migrations

Revision ID: c3bdd097bd76
Revises: be3045f457ff, bcec61bd90cf
Create Date: 2026-07-12 10:59:49.083357
"""
from alembic import op
import sqlalchemy as sa



revision = 'c3bdd097bd76'
down_revision = ('be3045f457ff', 'bcec61bd90cf')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
