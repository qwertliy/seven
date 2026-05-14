"""finalize order dimension for education exam data

Revision ID: 20260513_0040
Revises: 20260513_0039
Create Date: 2026-05-13
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260513_0040"
down_revision = "20260513_0039"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column already exists."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index already exists."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _unique_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one unique constraint already exists."""
    return constraint_name in {constraint["name"] for constraint in sa.inspect(connection).get_unique_constraints(table_name, schema="public")}


def _fk_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one foreign key already exists."""
    return constraint_name in {constraint["name"] for constraint in sa.inspect(connection).get_foreign_keys(table_name, schema="public")}


def upgrade() -> None:
    """Finalize unique key for order-dimension exam facts."""
    connection = op.get_bind()
    if _unique_exists(connection, "education_exam_scores", "uq_education_exam_scores_legacy_attempt_subject"):
        op.drop_constraint("uq_education_exam_scores_legacy_attempt_subject", "education_exam_scores", type_="unique")
    op.create_unique_constraint(
        "uq_education_exam_scores_legacy_attempt_subject",
        "education_exam_scores",
        ["legacy_exam_id", "order_id", "round_no", "attempt_no", "subject_type"],
    )
    apply_model_comments(Base.metadata)


def downgrade() -> None:
    """Restore previous order-dimension unique key."""
    connection = op.get_bind()
    if _unique_exists(connection, "education_exam_scores", "uq_education_exam_scores_legacy_attempt_subject"):
        op.drop_constraint("uq_education_exam_scores_legacy_attempt_subject", "education_exam_scores", type_="unique")
    op.create_unique_constraint(
        "uq_education_exam_scores_legacy_attempt_subject",
        "education_exam_scores",
        ["legacy_exam_id", "order_id", "attempt_no", "subject_type"],
    )
