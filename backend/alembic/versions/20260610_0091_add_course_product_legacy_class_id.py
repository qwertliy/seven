"""add course product legacy class id

Revision ID: 20260610_0091
Revises: 20260610_0090
Create Date: 2026-06-10
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260610_0091"
down_revision = "20260610_0090"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name)}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one table index exists."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name)}


def upgrade() -> None:
    """Add old class_class id mapping to course products."""
    connection = op.get_bind()
    if not _column_exists(connection, "course_products", "legacy_class_id"):
        op.add_column(
            "course_products",
            sa.Column("legacy_class_id", sa.Integer(), nullable=True, comment="旧系统class_class_id"),
        )
    if not _index_exists(connection, "course_products", "ix_course_products_legacy_class_id"):
        op.create_index("ix_course_products_legacy_class_id", "course_products", ["legacy_class_id"])
    op.execute("COMMENT ON COLUMN course_products.legacy_class_id IS '旧系统class_class_id'")


def downgrade() -> None:
    """Remove old class_class id mapping from course products."""
    connection = op.get_bind()
    if _index_exists(connection, "course_products", "ix_course_products_legacy_class_id"):
        op.drop_index("ix_course_products_legacy_class_id", table_name="course_products")
    if _column_exists(connection, "course_products", "legacy_class_id"):
        op.drop_column("course_products", "legacy_class_id")
