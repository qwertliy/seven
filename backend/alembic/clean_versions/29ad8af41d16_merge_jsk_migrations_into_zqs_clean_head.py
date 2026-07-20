"""merge jsk migrations into zqs clean head

Revision ID: 29ad8af41d16
Revises: 14023b902dcf, b13064214eea, e3a6346030b2
Create Date: 2026-07-17 15:57:11.598448
"""
revision = '29ad8af41d16'
down_revision = ('14023b902dcf', 'b13064214eea', 'e3a6346030b2')
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Merge the jsk migrations into the zqs clean migration head."""
    pass


def downgrade() -> None:
    """Split the merged branches without changing schema objects."""
    pass
