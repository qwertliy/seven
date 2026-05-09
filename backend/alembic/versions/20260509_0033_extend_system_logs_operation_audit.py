"""extend system logs for operation audit

Revision ID: 20260509_0033
Revises: 20260508_0032
Create Date: 2026-05-09
"""

from alembic import op
import sqlalchemy as sa


revision = "20260509_0033"
down_revision = "20260508_0032"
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
    """Add operation audit fields and indexes to system logs."""
    connection = op.get_bind()
    columns = [
        ("module_name", sa.Column("module_name", sa.String(length=64), nullable=True)),
        ("operation_type", sa.Column("operation_type", sa.String(length=32), nullable=True)),
        ("content", sa.Column("content", sa.String(length=512), nullable=True)),
        ("target_name", sa.Column("target_name", sa.String(length=128), nullable=True)),
        ("request_method", sa.Column("request_method", sa.String(length=16), nullable=True)),
        ("request_path", sa.Column("request_path", sa.String(length=255), nullable=True)),
        ("request_params", sa.Column("request_params", sa.Text(), nullable=True)),
        ("diff_data", sa.Column("diff_data", sa.Text(), nullable=True)),
        ("success", sa.Column("success", sa.Boolean(), nullable=True)),
        ("status_code", sa.Column("status_code", sa.Integer(), nullable=True)),
        ("is_sensitive", sa.Column("is_sensitive", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("source", sa.Column("source", sa.String(length=32), nullable=True)),
    ]
    for column_name, column in columns:
        if not _column_exists(connection, "system_logs", column_name):
            op.add_column("system_logs", column)

    indexes = [
        ("ix_system_logs_operator_created", ["operator_id", "created_at"]),
        ("ix_system_logs_module_operation_created", ["module", "operation_type", "created_at"]),
        ("ix_system_logs_target_created", ["target_type", "target_id", "created_at"]),
        ("ix_system_logs_success_created", ["success", "created_at"]),
        ("ix_system_logs_sensitive_created", ["is_sensitive", "created_at"]),
    ]
    for index_name, columns in indexes:
        if not _index_exists(connection, "system_logs", index_name):
            op.create_index(index_name, "system_logs", columns)


def downgrade() -> None:
    """Remove operation audit fields and indexes from system logs."""
    connection = op.get_bind()
    for index_name in [
        "ix_system_logs_sensitive_created",
        "ix_system_logs_success_created",
        "ix_system_logs_target_created",
        "ix_system_logs_module_operation_created",
        "ix_system_logs_operator_created",
    ]:
        if _index_exists(connection, "system_logs", index_name):
            op.drop_index(index_name, table_name="system_logs")

    for column_name in [
        "source",
        "is_sensitive",
        "status_code",
        "success",
        "diff_data",
        "request_params",
        "request_path",
        "request_method",
        "target_name",
        "content",
        "operation_type",
        "module_name",
    ]:
        if _column_exists(connection, "system_logs", column_name):
            op.drop_column("system_logs", column_name)
