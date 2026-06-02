"""channel contract entities

Revision ID: 20260529_0074
Revises: 20260529_0073
Create Date: 2026-05-29
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260529_0074"
down_revision = "20260529_0073"
branch_labels = None
depends_on = None


def _sql_literal(value: str) -> str:
    """Return one SQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    if not _table_exists(connection, table_name):
        return False
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _fk_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one foreign key exists."""
    if not _table_exists(connection, table_name):
        return False
    return fk_name in {fk["name"] for fk in sa.inspect(connection).get_foreign_keys(table_name, schema="public")}


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for changed tables."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    for table_name in ["contract_entities", "contracts", "system_order_channels", "system_order_channel_product_prices"]:
        if not _table_exists(connection, table_name) or table_name not in Base.metadata.tables:
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = connection.dialect.identifier_preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if column.comment and _column_exists(connection, table_name, column.name):
                quoted_column = connection.dialect.identifier_preparer.quote(column.name)
                connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def upgrade() -> None:
    """Create contract entities and link contracts/channels to them."""
    connection = op.get_bind()
    if not _table_exists(connection, "contract_entities"):
        op.create_table(
            "contract_entities",
            sa.Column("entity_code", sa.String(length=64), nullable=False),
            sa.Column("entity_type", sa.String(length=32), nullable=False),
            sa.Column("entity_name", sa.String(length=200), nullable=False),
            sa.Column("enterprise_id", sa.Integer(), nullable=True),
            sa.Column("person_name", sa.String(length=64), nullable=True),
            sa.Column("person_phone", sa.String(length=32), nullable=True),
            sa.Column("person_id_type", sa.String(length=32), nullable=True),
            sa.Column("person_id_no", sa.String(length=64), nullable=True),
            sa.Column("organization_name", sa.String(length=200), nullable=True),
            sa.Column("organization_credit_code", sa.String(length=64), nullable=True),
            sa.Column("contact_name", sa.String(length=64), nullable=True),
            sa.Column("contact_phone", sa.String(length=32), nullable=True),
            sa.Column("source_type", sa.String(length=32), nullable=False, server_default="CRM_CONTRACT"),
            sa.Column("source_id", sa.Integer(), nullable=True),
            sa.Column("legacy_channel_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["enterprise_id"], ["enterprise_customers.id"], name="fk_contract_entities_enterprise_id_enterprise_customers"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("entity_code", name="uq_contract_entities_entity_code"),
        )
    for index_name, columns in [
        ("ix_contract_entities_entity_type", ["entity_type"]),
        ("ix_contract_entities_enterprise_id", ["enterprise_id"]),
        ("ix_contract_entities_person_phone", ["person_phone"]),
        ("ix_contract_entities_organization_credit_code", ["organization_credit_code"]),
        ("ix_contract_entities_source_id", ["source_id"]),
        ("ix_contract_entities_legacy_channel_id", ["legacy_channel_id"]),
        ("ix_contract_entities_owner_id", ["owner_id"]),
    ]:
        if not _index_exists(connection, "contract_entities", index_name):
            op.create_index(index_name, "contract_entities", columns)

    for column_name, column in [
        ("entity_id", sa.Column("entity_id", sa.Integer(), nullable=True)),
        ("contract_subject_type", sa.Column("contract_subject_type", sa.String(length=32), nullable=True)),
        ("entity_name_snapshot", sa.Column("entity_name_snapshot", sa.String(length=200), nullable=True)),
        ("entity_contact_snapshot", sa.Column("entity_contact_snapshot", sa.JSON(), nullable=True)),
    ]:
        if not _column_exists(connection, "contracts", column_name):
            op.add_column("contracts", column)
    if not _index_exists(connection, "contracts", "ix_contracts_entity_id"):
        op.create_index("ix_contracts_entity_id", "contracts", ["entity_id"])
    if not _index_exists(connection, "contracts", "ix_contracts_contract_subject_type"):
        op.create_index("ix_contracts_contract_subject_type", "contracts", ["contract_subject_type"])
    if not _fk_exists(connection, "contracts", "fk_contracts_entity_id_contract_entities"):
        op.create_foreign_key("fk_contracts_entity_id_contract_entities", "contracts", "contract_entities", ["entity_id"], ["id"])

    if not _column_exists(connection, "system_order_channels", "entity_id"):
        op.add_column("system_order_channels", sa.Column("entity_id", sa.Integer(), nullable=True))
    if not _index_exists(connection, "system_order_channels", "ix_system_order_channels_entity_id"):
        op.create_index("ix_system_order_channels_entity_id", "system_order_channels", ["entity_id"])
    if not _fk_exists(connection, "system_order_channels", "fk_system_order_channels_entity_id_contract_entities"):
        op.create_foreign_key("fk_system_order_channels_entity_id_contract_entities", "system_order_channels", "contract_entities", ["entity_id"], ["id"])

    for column_name, column in [
        ("entity_id", sa.Column("entity_id", sa.Integer(), nullable=True)),
        ("contract_id", sa.Column("contract_id", sa.Integer(), nullable=True)),
        ("contract_product_id", sa.Column("contract_product_id", sa.Integer(), nullable=True)),
    ]:
        if not _column_exists(connection, "system_order_channel_product_prices", column_name):
            op.add_column("system_order_channel_product_prices", column)
    for index_name, columns in [
        ("ix_system_order_channel_product_prices_entity_id", ["entity_id"]),
        ("ix_system_order_channel_product_prices_contract_id", ["contract_id"]),
        ("ix_system_order_channel_product_prices_contract_product_id", ["contract_product_id"]),
    ]:
        if not _index_exists(connection, "system_order_channel_product_prices", index_name):
            op.create_index(index_name, "system_order_channel_product_prices", columns)
    for fk_name, local_cols, remote_table, remote_cols in [
        ("fk_channel_product_prices_entity_id_contract_entities", ["entity_id"], "contract_entities", ["id"]),
        ("fk_channel_product_prices_contract_id_contracts", ["contract_id"], "contracts", ["id"]),
        ("fk_channel_product_prices_contract_product_id_contract_products", ["contract_product_id"], "contract_products", ["id"]),
    ]:
        if not _fk_exists(connection, "system_order_channel_product_prices", fk_name):
            op.create_foreign_key(fk_name, "system_order_channel_product_prices", remote_table, local_cols, remote_cols)

    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = '渠道合同'
            WHERE code = 'crm:contract'
            """
        )
    )
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = 'C端合同'
            WHERE code = 'crm:c-contract:list'
            """
        )
    )
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET status = 'DISABLED'
            WHERE code IN (
                'system:order-channel:create',
                'system:order-channel:update',
                'system:order-channel:delete',
                'system:order-channel:disable',
                'system:order-channel:price',
                'system:order-channel:submit-approval',
                'system:order-channel:price-approval'
            )
            """
        )
    )
    _apply_comments(connection)


def downgrade() -> None:
    """Drop contract entity links."""
    connection = op.get_bind()
    for fk_name in [
        "fk_channel_product_prices_contract_product_id_contract_products",
        "fk_channel_product_prices_contract_id_contracts",
        "fk_channel_product_prices_entity_id_contract_entities",
    ]:
        if _fk_exists(connection, "system_order_channel_product_prices", fk_name):
            op.drop_constraint(fk_name, "system_order_channel_product_prices", type_="foreignkey")
    for column_name in ["contract_product_id", "contract_id", "entity_id"]:
        if _column_exists(connection, "system_order_channel_product_prices", column_name):
            op.drop_column("system_order_channel_product_prices", column_name)
    if _fk_exists(connection, "system_order_channels", "fk_system_order_channels_entity_id_contract_entities"):
        op.drop_constraint("fk_system_order_channels_entity_id_contract_entities", "system_order_channels", type_="foreignkey")
    if _column_exists(connection, "system_order_channels", "entity_id"):
        op.drop_column("system_order_channels", "entity_id")
    if _fk_exists(connection, "contracts", "fk_contracts_entity_id_contract_entities"):
        op.drop_constraint("fk_contracts_entity_id_contract_entities", "contracts", type_="foreignkey")
    for column_name in ["entity_contact_snapshot", "entity_name_snapshot", "contract_subject_type", "entity_id"]:
        if _column_exists(connection, "contracts", column_name):
            op.drop_column("contracts", column_name)
    if _table_exists(connection, "contract_entities"):
        op.drop_table("contract_entities")
