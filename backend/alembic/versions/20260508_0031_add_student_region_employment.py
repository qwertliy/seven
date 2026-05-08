"""add student employment field

Revision ID: 20260508_0031
Revises: 20260508_0030
Create Date: 2026-05-08
"""

from alembic import op
import sqlalchemy as sa


revision = "20260508_0031"
down_revision = "20260508_0030"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists in the public schema."""
    inspector = sa.inspect(connection)
    return column_name in {column["name"] for column in inspector.get_columns(table_name, schema="public")}


def upgrade() -> None:
    """Add student employment field and remove duplicated structured region field."""
    connection = op.get_bind()
    if _column_exists(connection, "students", "student_region_type"):
        op.drop_column("students", "student_region_type")
    if not _column_exists(connection, "students", "is_employed"):
        op.add_column("students", sa.Column("is_employed", sa.Boolean(), nullable=True))


def downgrade() -> None:
    """Drop student employment field and keep legacy region unchanged."""
    connection = op.get_bind()
    if _column_exists(connection, "students", "is_employed"):
        op.drop_column("students", "is_employed")
    if _column_exists(connection, "students", "student_region_type"):
        op.drop_column("students", "student_region_type")
