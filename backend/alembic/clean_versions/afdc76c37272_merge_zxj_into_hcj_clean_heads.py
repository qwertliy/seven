"""merge zxj into hcj clean heads

Revision ID: afdc76c37272
Revises: 4b6336fd26a5, 778c0beb5436
Create Date: 2026-07-15 17:27:24.513781
"""
from alembic import op
import sqlalchemy as sa



revision = 'afdc76c37272'
down_revision = ('4b6336fd26a5', '778c0beb5436')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
