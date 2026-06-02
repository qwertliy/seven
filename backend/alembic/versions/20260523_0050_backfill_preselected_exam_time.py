"""backfill preselected exam time from admission time

Revision ID: 20260523_0050
Revises: 20260523_0049
Create Date: 2026-05-23
"""

from alembic import op
import sqlalchemy as sa


revision = "20260523_0050"
down_revision = "20260523_0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Backfill legacy migrated arrangements with the same preselected and admission times."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE education_exam_arrangements
            SET preselected_exam_time = admission_exam_time,
                time_mismatch = FALSE
            WHERE preselected_exam_time IS NULL
              AND admission_exam_time IS NOT NULL
            """
        )
    )


def downgrade() -> None:
    """Keep repaired historical exam times on downgrade."""
    pass
