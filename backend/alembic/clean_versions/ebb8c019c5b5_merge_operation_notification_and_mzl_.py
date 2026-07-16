"""merge operation notification and mzl clean heads

Revision ID: ebb8c019c5b5
Revises: 4b6336fd26a5, 7cf2a37a1a2c
Create Date: 2026-07-15 17:38:19.301297
"""
from alembic import op
import sqlalchemy as sa



revision = 'ebb8c019c5b5'
down_revision = ('4b6336fd26a5', '7cf2a37a1a2c')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
