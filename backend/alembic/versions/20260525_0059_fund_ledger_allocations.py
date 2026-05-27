"""fund ledger allocations

Revision ID: 20260525_0059
Revises: 20260525_0058
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260525_0059"
down_revision = "20260525_0058"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("finance:fund-ledger:detail", "查看资金流水详情", "BUTTON", None, None, "finance:fund-ledger:menu", 1),
    ("finance:fund-ledger:create-income", "添加收款流水", "BUTTON", None, None, "finance:fund-ledger:menu", 2),
    ("finance:fund-ledger:allocate", "分配资金流水", "BUTTON", None, None, "finance:fund-ledger:menu", 3),
    ("crm:contract:receive-payment", "合同关联渠道流水", "BUTTON", None, None, "crm:contract", 9),
)


def _sql_literal(value: str) -> str:
    """Return one SQL string literal for PostgreSQL COMMENT statements."""
    return "'" + value.replace("'", "''") + "'"


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed fund ledger allocation permissions and grant them to super admin."""
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {
            "parent_id": parent_id,
            "type": permission_type,
            "code": code,
            "name": name,
            "path": path,
            "route_name": route_name,
            "sort": sort,
        }
        if existing_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (parent_id, type, code, name, path, route_name, sort, status, created_by, updated_by)
                    VALUES (:parent_id, :type, :code, :name, :path, :route_name, :sort, 'ACTIVE', 1, 1)
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
        else:
            permission_id = existing_id
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET parent_id = :parent_id, type = :type, name = :name, path = :path,
                        route_name = :route_name, sort = :sort, status = 'ACTIVE', updated_by = 1
                    WHERE id = :permission_id
                    """
                ),
                {**payload, "permission_id": permission_id},
            )
        if super_admin_role_id is not None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    VALUES (:role_id, :permission_id, 1)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": super_admin_role_id, "permission_id": permission_id},
            )


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for allocation table."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    table_name = "finance_fund_ledger_allocations"
    if table_name not in sa.inspect(connection).get_table_names(schema="public"):
        return
    table = Base.metadata.tables[table_name]
    quoted_table = connection.dialect.identifier_preparer.quote(table_name)
    if table.comment:
        connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
    for column in table.columns:
        if column.comment:
            quoted_column = connection.dialect.identifier_preparer.quote(column.name)
            connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def upgrade() -> None:
    """Create fund ledger allocation table and related permissions."""
    connection = op.get_bind()
    if not sa.inspect(connection).has_table("finance_fund_ledger_allocations"):
        op.create_table(
            "finance_fund_ledger_allocations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("fund_ledger_id", sa.Integer(), nullable=False),
            sa.Column("target_type", sa.String(length=32), nullable=False),
            sa.Column("target_id", sa.Integer(), nullable=False),
            sa.Column("target_no", sa.String(length=64), nullable=True),
            sa.Column("allocated_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("allocated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("allocated_by", sa.Integer(), nullable=True),
            sa.Column("allocation_source_type", sa.String(length=64), nullable=False, server_default="DIRECT"),
            sa.Column("allocation_source_id", sa.Integer(), nullable=True),
            sa.Column("ledger_amount_snapshot", sa.Numeric(18, 2), nullable=True),
            sa.Column("ledger_unsettled_before", sa.Numeric(18, 2), nullable=True),
            sa.Column("ledger_unsettled_after", sa.Numeric(18, 2), nullable=True),
            sa.Column("target_outstanding_before", sa.Numeric(18, 2), nullable=True),
            sa.Column("target_outstanding_after", sa.Numeric(18, 2), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["fund_ledger_id"], ["finance_fund_ledgers.id"]),
            sa.UniqueConstraint(
                "fund_ledger_id",
                "target_type",
                "target_id",
                "allocation_source_type",
                "allocation_source_id",
                name="uq_finance_fund_ledger_allocations_source",
            ),
        )
        op.create_index("ix_finance_fund_ledger_allocations_fund_ledger_id", "finance_fund_ledger_allocations", ["fund_ledger_id"])
        op.create_index("ix_finance_fund_ledger_allocations_target_type", "finance_fund_ledger_allocations", ["target_type"])
        op.create_index("ix_finance_fund_ledger_allocations_target_id", "finance_fund_ledger_allocations", ["target_id"])
        op.create_index("ix_finance_fund_ledger_allocations_allocated_by", "finance_fund_ledger_allocations", ["allocated_by"])
        op.create_index("ix_finance_fund_ledger_allocations_allocation_source_type", "finance_fund_ledger_allocations", ["allocation_source_type"])
        op.create_index("ix_finance_fund_ledger_allocations_allocation_source_id", "finance_fund_ledger_allocations", ["allocation_source_id"])
        op.create_index("ix_finance_fund_ledger_allocations_owner_id", "finance_fund_ledger_allocations", ["owner_id"])
    _seed_permissions(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Rollback fund ledger allocations."""
    connection = op.get_bind()
    if sa.inspect(connection).has_table("finance_fund_ledger_allocations"):
        op.drop_table("finance_fund_ledger_allocations")
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
