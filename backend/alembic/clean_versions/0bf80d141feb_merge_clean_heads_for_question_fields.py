"""merge clean heads for question fields

Revision ID: 0bf80d141feb
Revises: 70f913b46399, 9df88b46d67d, b57e327f3c96, dbda43a6885d
Create Date: 2026-07-23 10:22:16.055757
"""
from alembic import op
import sqlalchemy as sa



revision = '0bf80d141feb'
down_revision = ('70f913b46399', '9df88b46d67d', 'b57e327f3c96', 'dbda43a6885d')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
