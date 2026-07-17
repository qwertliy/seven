"""merge operation management heads

Revision ID: ebb8c019c5b5
Revises: 4b6336fd26a5, 778c0beb5436
Create Date: 2026-07-15 11:45:00

This file restores the merge revision already executed on jh_edu_dev.
"""

revision = "ebb8c019c5b5"
down_revision = ("4b6336fd26a5", "778c0beb5436")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Merge operation management migration branches without schema changes."""
    pass


def downgrade() -> None:
    """Split the merged branches without changing schema objects."""
    pass
