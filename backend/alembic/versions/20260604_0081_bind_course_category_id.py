"""bind education courses to category id

Revision ID: 20260604_0081
Revises: 20260604_0080
Create Date: 2026-06-04 15:35:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260604_0081"
down_revision = "20260604_0080"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    return any(column["name"] == column_name for column in sa.inspect(connection).get_columns(table_name, schema="public"))


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    return any(index["name"] == index_name for index in sa.inspect(connection).get_indexes(table_name, schema="public"))


def _foreign_key_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one foreign key exists."""
    return any(fk["name"] == fk_name for fk in sa.inspect(connection).get_foreign_keys(table_name, schema="public"))


def _ensure_category_ids(connection) -> None:
    """Backfill category ids from existing course category names."""
    missing_names = connection.execute(
        sa.text(
            """
            SELECT DISTINCT c.category_name
            FROM education_courses c
            LEFT JOIN education_course_categories cat
              ON cat.category_name = c.category_name AND cat.is_deleted = false
            WHERE c.is_deleted = false
              AND c.category_name IS NOT NULL
              AND c.category_name <> ''
              AND cat.id IS NULL
            """
        )
    ).scalars().all()
    for index, name in enumerate(missing_names, start=1):
        connection.execute(
            sa.text(
                """
                INSERT INTO education_course_categories (
                    category_code, category_name, icon_key, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (:category_code, :category_name, 'fire', :sort, 'ACTIVE', false, 1, 1)
                """
            ),
            {"category_code": f"FLMIG{index:06d}", "category_name": name, "sort": 1000 + index},
        )
    connection.execute(
        sa.text(
            """
            UPDATE education_courses c
            SET category_id = cat.id
            FROM education_course_categories cat
            WHERE c.category_id IS NULL
              AND c.category_name = cat.category_name
              AND cat.is_deleted = false
            """
        )
    )


def upgrade() -> None:
    """Add category id relation to education courses."""
    connection = op.get_bind()
    if not _column_exists(connection, "education_courses", "category_id"):
        op.add_column("education_courses", sa.Column("category_id", sa.Integer(), nullable=True, comment="课程分类ID"))
    _ensure_category_ids(connection)
    if not _index_exists(connection, "education_courses", "ix_education_courses_category_id"):
        op.create_index("ix_education_courses_category_id", "education_courses", ["category_id"])
    if not _foreign_key_exists(connection, "education_courses", "fk_education_courses_category_id"):
        op.create_foreign_key(
            "fk_education_courses_category_id",
            "education_courses",
            "education_course_categories",
            ["category_id"],
            ["id"],
        )


def downgrade() -> None:
    """Remove category id relation from education courses."""
    connection = op.get_bind()
    if _foreign_key_exists(connection, "education_courses", "fk_education_courses_category_id"):
        op.drop_constraint("fk_education_courses_category_id", "education_courses", type_="foreignkey")
    if _index_exists(connection, "education_courses", "ix_education_courses_category_id"):
        op.drop_index("ix_education_courses_category_id", table_name="education_courses")
    if _column_exists(connection, "education_courses", "category_id"):
        op.drop_column("education_courses", "category_id")
