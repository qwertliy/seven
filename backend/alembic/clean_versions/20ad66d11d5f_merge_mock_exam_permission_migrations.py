"""merge mock exam permission migrations

Revision ID: 20ad66d11d5f
Revises: 3b59e415f3ca, 7b8f85e50f86, bc9e1c02250b
Create Date: 2026-07-20 08:26:03.404840
"""

revision = '20ad66d11d5f'
down_revision = ('3b59e415f3ca', '7b8f85e50f86', 'bc9e1c02250b')
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Merge mock exam permission migration branches without schema changes."""
    pass


def downgrade() -> None:
    """Split the merged mock exam permission branches."""
    pass
