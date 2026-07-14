"""add payment config receipt account

Revision ID: 5c3164cf946b
Revises: e4fbc6386758
Create Date: 2026-07-14 12:08:35.776840
"""
from alembic import op
import sqlalchemy as sa


revision = '5c3164cf946b'
down_revision = 'e4fbc6386758'
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether a table column already exists."""
    inspector = sa.inspect(connection)
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether an index already exists on a table."""
    inspector = sa.inspect(connection)
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def _fk_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether a foreign key already exists on a table."""
    inspector = sa.inspect(connection)
    return any(fk["name"] == fk_name for fk in inspector.get_foreign_keys(table_name))


def _set_column_comment(connection, table_name: str, column_name: str, comment: str) -> None:
    """Apply one PostgreSQL column comment safely."""
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    quoted_table = preparer.quote(table_name)
    quoted_column = preparer.quote(column_name)
    escaped_comment = comment.replace("'", "''")
    connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS '{escaped_comment}'")


def _backfill_payment_config_receipt_accounts(connection) -> None:
    """Backfill existing payment configs with active subject receipt accounts."""
    if connection.dialect.name != "postgresql":
        return
    connection.exec_driver_sql(
        """
        WITH ranked_accounts AS (
            SELECT
                ra.*,
                row_number() OVER (
                    PARTITION BY ra.business_subject_id
                    ORDER BY ra.is_default DESC, ra.created_at DESC NULLS LAST, ra.id DESC
                ) AS rn
            FROM system_receipt_accounts ra
            WHERE ra.is_deleted IS FALSE
              AND ra.status = 'ACTIVE'
              AND ra.business_subject_id IS NOT NULL
        )
        UPDATE system_payment_channel_configs cfg
        SET
            receipt_account_id = ranked.id,
            receipt_account_snapshot = json_build_object(
                'id', ranked.id,
                'businessSubjectId', ranked.business_subject_id,
                'businessSubjectName', ranked.business_subject_name,
                'accountName', ranked.account_name,
                'bankName', ranked.bank_name,
                'accountNoMasked', ranked.account_no_masked,
                'accountType', ranked.account_type
            )
        FROM ranked_accounts ranked
        WHERE ranked.rn = 1
          AND cfg.business_subject_id = ranked.business_subject_id
          AND cfg.is_deleted IS FALSE
          AND cfg.receipt_account_id IS NULL
        """
    )


def upgrade() -> None:
    connection = op.get_bind()
    table_name = "system_payment_channel_configs"
    if not _column_exists(connection, table_name, "receipt_account_id"):
        op.add_column(
            table_name,
            sa.Column("receipt_account_id", sa.Integer(), nullable=True, comment="关联收款账户ID"),
        )
    else:
        _set_column_comment(connection, table_name, "receipt_account_id", "关联收款账户ID")
    if not _column_exists(connection, table_name, "receipt_account_snapshot"):
        op.add_column(
            table_name,
            sa.Column("receipt_account_snapshot", sa.JSON(), nullable=True, comment="关联收款账户快照"),
        )
    else:
        _set_column_comment(connection, table_name, "receipt_account_snapshot", "关联收款账户快照")
    if not _index_exists(connection, table_name, "ix_system_payment_channel_configs_receipt_account_id"):
        op.create_index(
            "ix_system_payment_channel_configs_receipt_account_id",
            table_name,
            ["receipt_account_id"],
        )
    if not _fk_exists(connection, table_name, "system_payment_channel_configs_receipt_account_id_fkey"):
        op.create_foreign_key(
            "system_payment_channel_configs_receipt_account_id_fkey",
            table_name,
            "system_receipt_accounts",
            ["receipt_account_id"],
            ["id"],
        )
    _backfill_payment_config_receipt_accounts(connection)


def downgrade() -> None:
    connection = op.get_bind()
    table_name = "system_payment_channel_configs"
    if _fk_exists(connection, table_name, "system_payment_channel_configs_receipt_account_id_fkey"):
        op.drop_constraint("system_payment_channel_configs_receipt_account_id_fkey", table_name, type_="foreignkey")
    if _index_exists(connection, table_name, "ix_system_payment_channel_configs_receipt_account_id"):
        op.drop_index("ix_system_payment_channel_configs_receipt_account_id", table_name=table_name)
    if _column_exists(connection, table_name, "receipt_account_snapshot"):
        op.drop_column(table_name, "receipt_account_snapshot")
    if _column_exists(connection, table_name, "receipt_account_id"):
        op.drop_column(table_name, "receipt_account_id")
