"""fix exam score unique key to include round number

Revision ID: 20260513_0042
Revises: 20260513_0041
Create Date: 2026-05-13
"""

from alembic import op
import sqlalchemy as sa


revision = "20260513_0042"
down_revision = "20260513_0041"
branch_labels = None
depends_on = None


def _unique_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one unique constraint already exists."""
    return constraint_name in {constraint["name"] for constraint in sa.inspect(connection).get_unique_constraints(table_name, schema="public")}


def upgrade() -> None:
    """Expand legacy exam score unique key with round number."""
    connection = op.get_bind()
    if _unique_exists(connection, "education_exam_scores", "uq_education_exam_scores_legacy_attempt_subject"):
        op.drop_constraint("uq_education_exam_scores_legacy_attempt_subject", "education_exam_scores", type_="unique")
    op.create_unique_constraint(
        "uq_education_exam_scores_legacy_attempt_subject",
        "education_exam_scores",
        ["legacy_exam_id", "order_id", "round_no", "attempt_no", "subject_type"],
    )


def downgrade() -> None:
    """Restore the previous legacy exam score unique key."""
    connection = op.get_bind()
    if _unique_exists(connection, "education_exam_scores", "uq_education_exam_scores_legacy_attempt_subject"):
        op.drop_constraint("uq_education_exam_scores_legacy_attempt_subject", "education_exam_scores", type_="unique")
    op.create_unique_constraint(
        "uq_education_exam_scores_legacy_attempt_subject",
        "education_exam_scores",
        ["legacy_exam_id", "order_id", "attempt_no", "subject_type"],
    )
