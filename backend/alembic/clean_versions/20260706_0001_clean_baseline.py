"""clean baseline for the jh_edu_test schema

Revision ID: 20260706_0001
Revises: None
Create Date: 2026-07-06
"""

from __future__ import annotations

revision = "20260706_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Anchor the clean baseline chain for the existing shared test database."""


def downgrade() -> None:
    """No-op downgrade for the baseline anchor."""

