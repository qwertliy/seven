"""add course product base price

Revision ID: 20260611_0090
Revises: 20260609_0089
Create Date: 2026-06-11
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260611_0090"
down_revision = "20260609_0089"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def upgrade() -> None:
    """Add product base price and backfill from sale price when missing."""
    connection = op.get_bind()
    if not _column_exists(connection, "course_products", "base_price"):
        op.add_column("course_products", sa.Column("base_price", sa.Numeric(12, 2), nullable=True, comment="底价"))
    op.execute(
        sa.text(
            """
            UPDATE course_products
            SET base_price = sale_price
            WHERE base_price IS NULL
              AND sale_price IS NOT NULL
              AND is_deleted = FALSE
            """
        )
    )


def downgrade() -> None:
    """Drop product base price."""
    connection = op.get_bind()
    if _column_exists(connection, "course_products", "base_price"):
        op.drop_column("course_products", "base_price")
