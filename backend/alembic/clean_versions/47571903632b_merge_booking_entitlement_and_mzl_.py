"""merge booking entitlement and mzl migrations

Revision ID: 47571903632b
Revises: 1dbce5d90e67, f833d69d2f61
Create Date: 2026-07-09 11:22:55.511495
"""
from alembic import op
import sqlalchemy as sa



revision = '47571903632b'
down_revision = ('1dbce5d90e67', 'f833d69d2f61')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
