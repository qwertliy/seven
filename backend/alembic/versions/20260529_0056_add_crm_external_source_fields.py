"""add crm external source fields

Revision ID: 20260529_0056
Revises: 20260528_0055
Create Date: 2026-05-29 00:56:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260529_0056"
down_revision = "20260528_0055"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    inspector = sa.inspect(connection)
    return column_name in {column["name"] for column in inspector.get_columns(table_name)}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    inspector = sa.inspect(connection)
    return index_name in {index["name"] for index in inspector.get_indexes(table_name)}


def upgrade() -> None:
    """Add external idempotency fields for AI phone CRM delivery."""
    connection = op.get_bind()
    if not _column_exists(connection, "customers", "external_source"):
        op.add_column("customers", sa.Column("external_source", sa.String(length=64), nullable=True, comment="第三方来源"))
    if not _column_exists(connection, "customers", "external_id"):
        op.add_column("customers", sa.Column("external_id", sa.String(length=128), nullable=True, comment="第三方记录ID"))
    if not _column_exists(connection, "follow_records", "external_source"):
        op.add_column("follow_records", sa.Column("external_source", sa.String(length=64), nullable=True, comment="第三方来源"))
    if not _column_exists(connection, "follow_records", "external_id"):
        op.add_column("follow_records", sa.Column("external_id", sa.String(length=128), nullable=True, comment="第三方记录ID"))
    if not _column_exists(connection, "follow_records", "external_payload"):
        op.add_column("follow_records", sa.Column("external_payload", sa.JSON(), nullable=True, comment="第三方原始载荷"))

    for table_name in ("customers", "follow_records"):
        if not _index_exists(connection, table_name, f"ix_{table_name}_external_source"):
            op.create_index(f"ix_{table_name}_external_source", table_name, ["external_source"])
        if not _index_exists(connection, table_name, f"ix_{table_name}_external_id"):
            op.create_index(f"ix_{table_name}_external_id", table_name, ["external_id"])

    if not _index_exists(connection, "customers", "ux_customers_external_source_id"):
        op.create_index(
            "ux_customers_external_source_id",
            "customers",
            ["external_source", "external_id"],
            unique=True,
            postgresql_where=sa.text("external_source IS NOT NULL AND external_id IS NOT NULL"),
        )
    if not _index_exists(connection, "follow_records", "ux_follow_records_external_source_id"):
        op.create_index(
            "ux_follow_records_external_source_id",
            "follow_records",
            ["external_source", "external_id"],
            unique=True,
            postgresql_where=sa.text("external_source IS NOT NULL AND external_id IS NOT NULL"),
        )
    _seed_permission(connection)


def downgrade() -> None:
    """Remove external idempotency fields for AI phone CRM delivery."""
    connection = op.get_bind()
    for table_name, index_name in (
        ("follow_records", "ux_follow_records_external_source_id"),
        ("customers", "ux_customers_external_source_id"),
        ("follow_records", "ix_follow_records_external_id"),
        ("follow_records", "ix_follow_records_external_source"),
        ("customers", "ix_customers_external_id"),
        ("customers", "ix_customers_external_source"),
    ):
        if _index_exists(connection, table_name, index_name):
            op.drop_index(index_name, table_name=table_name)
    for table_name, column_name in (
        ("follow_records", "external_payload"),
        ("follow_records", "external_id"),
        ("follow_records", "external_source"),
        ("customers", "external_id"),
        ("customers", "external_source"),
    ):
        if _column_exists(connection, table_name, column_name):
            op.drop_column(table_name, column_name)


def _seed_permission(connection) -> None:
    """Seed the AI customer CRM delivery permission."""
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_permissions (
                code, name, type, path, route_name,
                parent_id, sort, status, created_by, updated_by, created_at, updated_at
            )
            VALUES (
                'ai-phone:customer:sync-crm', '同步AI客户到CRM', 'BUTTON', NULL, NULL,
                (SELECT id FROM unified_permissions WHERE code = 'ai-phone:customer:menu' LIMIT 1),
                3, 'ACTIVE', 1, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            )
            ON CONFLICT (code) DO UPDATE
            SET name = EXCLUDED.name,
                type = EXCLUDED.type,
                parent_id = EXCLUDED.parent_id,
                sort = EXCLUDED.sort,
                status = 'ACTIVE',
                updated_at = CURRENT_TIMESTAMP
            """
        )
    )
