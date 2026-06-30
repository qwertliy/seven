"""limit order fee component uniqueness to active rows

Revision ID: 20260630_0118
Revises: 20260626_0113
Create Date: 2026-06-30
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260630_0118"
down_revision = "20260626_0113"
branch_labels = None
depends_on = None


CONSTRAINT_NAME = "uq_c_order_fee_items_order_component"


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one public table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _constraint_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one unique constraint exists on a table."""
    constraints = sa.inspect(connection).get_unique_constraints(table_name, schema="public")
    return any(item.get("name") == constraint_name for item in constraints)


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists on a table."""
    indexes = sa.inspect(connection).get_indexes(table_name, schema="public")
    return any(item.get("name") == index_name for item in indexes)


def upgrade() -> None:
    """Allow soft-deleted order fee items to keep historical component IDs."""
    connection = op.get_bind()
    if not _table_exists(connection, "c_order_fee_items"):
        return
    if _constraint_exists(connection, "c_order_fee_items", CONSTRAINT_NAME):
        with op.batch_alter_table("c_order_fee_items") as batch:
            batch.drop_constraint(CONSTRAINT_NAME, type_="unique")
    if not _index_exists(connection, "c_order_fee_items", CONSTRAINT_NAME):
        op.create_index(
            CONSTRAINT_NAME,
            "c_order_fee_items",
            ["order_id", "source_component_id"],
            unique=True,
            postgresql_where=sa.text("is_deleted IS FALSE AND source_component_id IS NOT NULL"),
        )


def downgrade() -> None:
    """Restore old uniqueness across historical and active order fee items."""
    connection = op.get_bind()
    if not _table_exists(connection, "c_order_fee_items"):
        return
    if _index_exists(connection, "c_order_fee_items", CONSTRAINT_NAME):
        op.drop_index(CONSTRAINT_NAME, table_name="c_order_fee_items")
    if not _constraint_exists(connection, "c_order_fee_items", CONSTRAINT_NAME):
        with op.batch_alter_table("c_order_fee_items") as batch:
            batch.create_unique_constraint(CONSTRAINT_NAME, ["order_id", "source_component_id"])
