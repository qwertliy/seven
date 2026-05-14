"""add exam rule month day

Revision ID: 20260513_0038
Revises: 20260513_0037
Create Date: 2026-05-13
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260513_0038"
down_revision = "20260513_0037"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    columns = sa.inspect(connection).get_columns(table_name, schema="public")
    return any(column["name"] == column_name for column in columns)


def upgrade() -> None:
    """Add annual exam month-day to exam rule time nodes."""
    connection = op.get_bind()
    if not _column_exists(connection, "education_exam_rule_time_nodes", "exam_month_day"):
        op.add_column("education_exam_rule_time_nodes", sa.Column("exam_month_day", sa.String(5), nullable=True))
        op.create_index("ix_education_exam_rule_time_nodes_exam_month_day", "education_exam_rule_time_nodes", ["exam_month_day"])
    connection.execute(
        sa.text(
            """
            UPDATE education_exam_rule_time_nodes
            SET exam_month_day = node_code
            WHERE exam_month_day IS NULL
              AND node_code ~ '^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$'
            """
        )
    )
    apply_model_comments(Base.metadata)
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql("COMMENT ON COLUMN education_exam_rule_time_nodes.exam_month_day IS '年度考试日期（月-日）'")


def downgrade() -> None:
    """Remove annual exam month-day from exam rule time nodes."""
    connection = op.get_bind()
    if _column_exists(connection, "education_exam_rule_time_nodes", "exam_month_day"):
        op.drop_index("ix_education_exam_rule_time_nodes_exam_month_day", table_name="education_exam_rule_time_nodes")
        op.drop_column("education_exam_rule_time_nodes", "exam_month_day")
