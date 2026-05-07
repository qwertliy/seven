"""add course product class rule id

Revision ID: 20260507_0024
Revises: 20260501_0023
Create Date: 2026-05-07
"""

from alembic import op
import sqlalchemy as sa


revision = "20260507_0024"
down_revision = "20260501_0023"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    inspector = sa.inspect(connection)
    return column_name in {column["name"] for column in inspector.get_columns(table_name)}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one table index exists."""
    inspector = sa.inspect(connection)
    return index_name in {index["name"] for index in inspector.get_indexes(table_name)}


def upgrade() -> None:
    """Add legacy class rule id to course products."""
    connection = op.get_bind()
    if not _column_exists(connection, "course_products", "class_rule_id"):
        op.add_column("course_products", sa.Column("class_rule_id", sa.Integer(), nullable=True))
    if not _index_exists(connection, "course_products", "ix_course_products_class_rule_id"):
        op.create_index("ix_course_products_class_rule_id", "course_products", ["class_rule_id"])


def downgrade() -> None:
    """Remove legacy class rule id from course products."""
    connection = op.get_bind()
    if _index_exists(connection, "course_products", "ix_course_products_class_rule_id"):
        op.drop_index("ix_course_products_class_rule_id", table_name="course_products")
    if _column_exists(connection, "course_products", "class_rule_id"):
        op.drop_column("course_products", "class_rule_id")
