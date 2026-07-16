"""merge clean heads before ai assistant permissions

Revision ID: e8c9050e5b14
Revises: 4b6336fd26a5, 778c0beb5436
Create Date: 2026-07-16 09:53:12.259526
"""
from alembic import op
import sqlalchemy as sa



revision = 'e8c9050e5b14'
down_revision = ('4b6336fd26a5', '778c0beb5436')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
