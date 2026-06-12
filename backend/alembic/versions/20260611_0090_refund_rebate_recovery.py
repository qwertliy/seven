"""add refund rebate recovery fields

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
    """Return whether a table column exists."""
    return any(column["name"] == column_name for column in sa.inspect(connection).get_columns(table_name))


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether a table index exists."""
    return any(index["name"] == index_name for index in sa.inspect(connection).get_indexes(table_name))


def _fk_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether a foreign key exists."""
    return any(fk.get("name") == fk_name for fk in sa.inspect(connection).get_foreign_keys(table_name))


def _set_column_comment(connection, table_name: str, column_name: str, comment: str) -> None:
    """Set a PostgreSQL column comment when supported."""
    if connection.dialect.name != "postgresql":
        return
    op.execute(sa.text(f'COMMENT ON COLUMN "{table_name}"."{column_name}" IS :comment').bindparams(comment=comment))


def upgrade() -> None:
    """Add rebate recovery tracking fields to refund applications."""
    connection = op.get_bind()
    if not _column_exists(connection, "finance_refund_applications", "unable_recover_rebate"):
        op.add_column(
            "finance_refund_applications",
            sa.Column("unable_recover_rebate", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        )
    if not _column_exists(connection, "finance_refund_applications", "unable_recover_rebate_files"):
        op.add_column("finance_refund_applications", sa.Column("unable_recover_rebate_files", sa.JSON(), nullable=True))
    if not _column_exists(connection, "finance_refund_applications", "rebate_recovery_receivable_id"):
        op.add_column("finance_refund_applications", sa.Column("rebate_recovery_receivable_id", sa.Integer(), nullable=True))
    if not _index_exists(connection, "finance_refund_applications", "ix_finance_refund_applications_rebate_recovery_receivable_id"):
        op.create_index(
            "ix_finance_refund_applications_rebate_recovery_receivable_id",
            "finance_refund_applications",
            ["rebate_recovery_receivable_id"],
        )
    if not _fk_exists(connection, "finance_refund_applications", "finance_refund_applications_rebate_recovery_receivable_id_fkey"):
        op.create_foreign_key(
            "finance_refund_applications_rebate_recovery_receivable_id_fkey",
            "finance_refund_applications",
            "finance_receivables",
            ["rebate_recovery_receivable_id"],
            ["id"],
        )
    _set_column_comment(connection, "finance_refund_applications", "unable_recover_rebate", "是否无法追回反费")
    _set_column_comment(connection, "finance_refund_applications", "unable_recover_rebate_files", "无法追回反费特殊说明文件")
    _set_column_comment(connection, "finance_refund_applications", "rebate_recovery_receivable_id", "反费追回应收ID")


def downgrade() -> None:
    """Remove rebate recovery tracking fields from refund applications."""
    connection = op.get_bind()
    if _fk_exists(connection, "finance_refund_applications", "finance_refund_applications_rebate_recovery_receivable_id_fkey"):
        op.drop_constraint(
            "finance_refund_applications_rebate_recovery_receivable_id_fkey",
            "finance_refund_applications",
            type_="foreignkey",
        )
    if _index_exists(connection, "finance_refund_applications", "ix_finance_refund_applications_rebate_recovery_receivable_id"):
        op.drop_index("ix_finance_refund_applications_rebate_recovery_receivable_id", table_name="finance_refund_applications")
    for column_name in ("rebate_recovery_receivable_id", "unable_recover_rebate_files", "unable_recover_rebate"):
        if _column_exists(connection, "finance_refund_applications", column_name):
            op.drop_column("finance_refund_applications", column_name)
