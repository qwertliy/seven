"""add channel fields to c orders

Revision ID: 20260522_0049
Revises: 20260522_0048
Create Date: 2026-05-22
"""

from alembic import op
import sqlalchemy as sa

revision = "20260522_0049"
down_revision = "20260522_0048"
branch_labels = None
depends_on = None


NEW_COLUMNS = (
    ("channel_id", sa.Column("channel_id", sa.Integer(), nullable=True)),
    ("channel_name_snapshot", sa.Column("channel_name_snapshot", sa.String(length=128), nullable=True)),
    ("channel_type_snapshot", sa.Column("channel_type_snapshot", sa.String(length=32), nullable=True)),
    ("channel_assigned_at", sa.Column("channel_assigned_at", sa.DateTime(timezone=True), nullable=True)),
    ("channel_assigned_by", sa.Column("channel_assigned_by", sa.Integer(), nullable=True)),
)


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _apply_column_comment(connection, table_name: str, column_name: str, comment: str) -> None:
    """Apply one PostgreSQL column comment when the column exists."""
    if connection.dialect.name != "postgresql":
        return
    if not _column_exists(connection, table_name, column_name):
        return
    quoted_table = connection.dialect.identifier_preparer.quote(table_name)
    quoted_column = connection.dialect.identifier_preparer.quote(column_name)
    escaped = comment.replace("'", "''")
    connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS '{escaped}'")


def upgrade() -> None:
    """Add channel-related columns to c_orders for rebate and channel management."""
    connection = op.get_bind()
    for column_name, column in NEW_COLUMNS:
        if not _column_exists(connection, "c_orders", column_name):
            op.add_column("c_orders", column)
    if not sa.inspect(connection).get_indexes("c_orders", schema="public") or "ix_c_orders_channel_id" not in {index["name"] for index in sa.inspect(connection).get_indexes("c_orders", schema="public")}:
        op.create_index("ix_c_orders_channel_id", "c_orders", ["channel_id"])
    if "c_orders" in sa.inspect(connection).get_table_names(schema="public") and _column_exists(connection, "c_orders", "channel_id"):
        fk_names = {fk["name"] for fk in sa.inspect(connection).get_foreign_keys("c_orders", schema="public")}
        if "c_orders_channel_id_fkey" not in fk_names:
            op.create_foreign_key("c_orders_channel_id_fkey", "c_orders", "system_order_channels", ["channel_id"], ["id"])

    _apply_column_comment(connection, "c_orders", "channel_id", "渠道ID")
    _apply_column_comment(connection, "c_orders", "channel_name_snapshot", "渠道名称快照")
    _apply_column_comment(connection, "c_orders", "channel_type_snapshot", "渠道类型快照")
    _apply_column_comment(connection, "c_orders", "channel_assigned_at", "渠道分配时间")
    _apply_column_comment(connection, "c_orders", "channel_assigned_by", "渠道分配人ID")


def downgrade() -> None:
    """Remove channel-related columns from c_orders."""
    connection = op.get_bind()
    fk_names = {fk["name"] for fk in sa.inspect(connection).get_foreign_keys("c_orders", schema="public")}
    if "c_orders_channel_id_fkey" in fk_names:
        op.drop_constraint("c_orders_channel_id_fkey", "c_orders", type_="foreignkey")
    index_names = {index["name"] for index in sa.inspect(connection).get_indexes("c_orders", schema="public")}
    if "ix_c_orders_channel_id" in index_names:
        op.drop_index("ix_c_orders_channel_id", table_name="c_orders")
    for column_name, _column in reversed(NEW_COLUMNS):
        if _column_exists(connection, "c_orders", column_name):
            op.drop_column("c_orders", column_name)
