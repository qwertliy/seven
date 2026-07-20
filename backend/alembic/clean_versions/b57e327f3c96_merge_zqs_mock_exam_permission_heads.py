"""merge zqs mock exam permission heads

Revision ID: b57e327f3c96
Revises: 9eca40567bfa, daa6296ae40c
Create Date: 2026-07-20 18:20:00.000000
"""

revision = "b57e327f3c96"
down_revision = ("9eca40567bfa", "daa6296ae40c")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Merge mock exam permission heads without schema changes."""
    pass


def downgrade() -> None:
    """Split merged mock exam permission heads."""
    pass
