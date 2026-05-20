"""compatibility marker for c order refund applications

Revision ID: 20260519_0044
Revises: 20260519_0043
Create Date: 2026-05-19
"""


revision = "20260519_0044"
down_revision = "20260519_0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Keep migration chain aligned with the upstream jh-edu branch."""


def downgrade() -> None:
    """Keep migration chain aligned with the upstream jh-edu branch."""
