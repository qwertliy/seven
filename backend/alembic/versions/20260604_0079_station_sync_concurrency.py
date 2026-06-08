"""set station sync scheduled jobs concurrency

Revision ID: 20260604_0079
Revises: 20260602_0078
Create Date: 2026-06-04
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260604_0079"
down_revision = "20260602_0078"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Set all fire operator station sync jobs to five-way concurrency."""
    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET max_concurrency = 5,
                updated_at = CURRENT_TIMESTAMP
            WHERE handler_key = 'fire_operator_station_sync'
            """
        )
    )


def downgrade() -> None:
    """Restore fire operator station sync jobs to single concurrency."""
    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET max_concurrency = 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE handler_key = 'fire_operator_station_sync'
            """
        )
    )
