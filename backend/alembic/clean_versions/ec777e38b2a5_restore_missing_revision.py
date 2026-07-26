"""restore a missing clean migration revision as a compatibility bridge.

The development database already records this revision, while the local clean
migration directory did not contain its historical file.  The original
migration body cannot be recovered from the repository, so this bridge keeps
the existing database revision addressable without replaying unknown DDL.
"""

revision = "ec777e38b2a5"
down_revision = "0bf80d141feb"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Keep the restored historical revision as a no-op compatibility bridge."""


def downgrade() -> None:
    """Keep the restored historical revision as a no-op compatibility bridge."""
