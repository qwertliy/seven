"""drop duplicated student region type field

Revision ID: 20260508_0032
Revises: 20260508_0031
Create Date: 2026-05-08
"""

from alembic import op
import sqlalchemy as sa


revision = "20260508_0032"
down_revision = "20260508_0031"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists in the public schema."""
    inspector = sa.inspect(connection)
    return column_name in {column["name"] for column in inspector.get_columns(table_name, schema="public")}


def upgrade() -> None:
    """Drop duplicated structured student region field and keep legacy region."""
    connection = op.get_bind()
    if _column_exists(connection, "students", "student_region_type"):
        op.drop_column("students", "student_region_type")


def downgrade() -> None:
    """Restore duplicated structured student region field for rollback."""
    connection = op.get_bind()
    if not _column_exists(connection, "students", "student_region_type"):
        op.add_column("students", sa.Column("student_region_type", sa.String(length=32), nullable=True))
