"""merge zqs and jsk clean heads

Revision ID: f90844b673e6
Revises: 38dcb2cce300, b3b73d129fff
Create Date: 2026-07-15 09:42:59.618324
"""
revision = 'f90844b673e6'
down_revision = ('38dcb2cce300', 'b3b73d129fff')
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Merge the zqs and jsk clean migration branches."""
    pass


def downgrade() -> None:
    """Split the merged migration branches without changing schema data."""
    pass
