"""drop derived education lifecycle tables

Revision ID: 20260513_0041
Revises: 20260513_0040
Create Date: 2026-05-13
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260513_0041"
down_revision = "20260513_0040"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column already exists."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _drop_constraint_if_exists(connection, table_name: str, constraint_name: str, constraint_type: str) -> None:
    """Drop one table constraint when it exists."""
    inspector = sa.inspect(connection)
    if constraint_type == "foreignkey":
        names = {constraint["name"] for constraint in inspector.get_foreign_keys(table_name, schema="public")}
    elif constraint_type == "unique":
        names = {constraint["name"] for constraint in inspector.get_unique_constraints(table_name, schema="public")}
    else:
        names = set()
    if constraint_name in names:
        op.drop_constraint(constraint_name, table_name, type_=constraint_type)


def _drop_index_if_exists(connection, table_name: str, index_name: str) -> None:
    """Drop one index when it exists."""
    names = {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}
    if index_name in names:
        op.drop_index(index_name, table_name=table_name)


def _ensure_order_column(connection, table_name: str) -> None:
    """Add order_id column and backfill it from lifecycle records when possible."""
    if not _column_exists(connection, table_name, "order_id"):
        op.add_column(table_name, sa.Column("order_id", sa.Integer(), nullable=True, comment="订单ID"))
    if _table_exists(connection, "education_lifecycle_records") and _column_exists(connection, table_name, "lifecycle_id"):
        connection.execute(
            sa.text(
                f"""
                UPDATE {table_name} target
                SET order_id = source.order_id
                FROM education_lifecycle_records source
                WHERE target.order_id IS NULL AND target.lifecycle_id = source.id
                """
            )
        )
    _drop_index_if_exists(connection, table_name, f"ix_{table_name}_order_id")
    op.create_index(f"ix_{table_name}_order_id", table_name, ["order_id"])


def upgrade() -> None:
    """Remove lifecycle cache tables and switch fully to order-based facts."""
    connection = op.get_bind()

    if _table_exists(connection, "student_material_submissions"):
        _ensure_order_column(connection, "student_material_submissions")
        _drop_constraint_if_exists(connection, "student_material_submissions", "uq_student_material_submissions_field", "unique")
        if not any(
            constraint["name"] == "uq_student_material_submissions_order_field"
            for constraint in sa.inspect(connection).get_unique_constraints("student_material_submissions", schema="public")
        ):
            op.create_unique_constraint(
                "uq_student_material_submissions_order_field",
                "student_material_submissions",
                ["order_id", "field_id"],
            )
        _drop_index_if_exists(connection, "student_material_submissions", "ix_student_material_submissions_lifecycle_id")
        if _column_exists(connection, "student_material_submissions", "lifecycle_id"):
            op.drop_column("student_material_submissions", "lifecycle_id")

    for table_name in ["education_exam_arrangements", "education_exam_scores", "education_sync_tasks"]:
        if _table_exists(connection, table_name):
            _ensure_order_column(connection, table_name)
            _drop_index_if_exists(connection, table_name, f"ix_{table_name}_lifecycle_id")
            if _column_exists(connection, table_name, "lifecycle_id"):
                op.drop_column(table_name, "lifecycle_id")

    if _table_exists(connection, "education_lifecycle_node_logs"):
        op.drop_table("education_lifecycle_node_logs")
    if _table_exists(connection, "education_lifecycle_records"):
        op.drop_table("education_lifecycle_records")

    apply_model_comments(Base.metadata)


def downgrade() -> None:
    """Lifecycle cache tables are intentionally removed and not recreated."""
    raise RuntimeError("20260513_0041 downgrade is not supported")
