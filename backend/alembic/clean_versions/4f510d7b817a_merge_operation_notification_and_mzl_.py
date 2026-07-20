"""merge operation notification and mzl clean heads

Revision ID: 4f510d7b817a
Revises: 4b6336fd26a5, 7cf2a37a1a2c
Create Date: 2026-07-17 15:55:40.595133
"""
revision = '4f510d7b817a'
down_revision = ('4b6336fd26a5', '7cf2a37a1a2c')
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Merge the operation notification and mzl migration branches."""
    pass


def downgrade() -> None:
    """Split the merged branches without changing schema objects."""
    pass
