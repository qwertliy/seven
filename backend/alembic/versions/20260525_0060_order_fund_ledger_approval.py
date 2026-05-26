"""order fund ledger confirmation approval

Revision ID: 20260525_0060
Revises: 20260525_0059
Create Date: 2026-05-25
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260525_0060"
down_revision = "20260525_0059"
branch_labels = None
depends_on = None


def _sql_literal(value: str) -> str:
    """Return one SQL string literal for PostgreSQL COMMENT statements."""
    return "'" + value.replace("'", "''") + "'"


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists in public schema."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _fk_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one FK exists in public schema."""
    return fk_name in {fk["name"] for fk in sa.inspect(connection).get_foreign_keys(table_name, schema="public")}


def _seed_order_fund_ledger_approval_definition(connection) -> None:
    """Seed the approval definition for order fund-ledger confirmation."""
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = 'CRM_C_ORDER_FUND_LEDGER_APPROVAL' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions (code, name, biz_type, category, status, is_deleted, created_by, updated_by)
                VALUES ('CRM_C_ORDER_FUND_LEDGER_APPROVAL', '订单流水确认审批', 'crm_c_order_fund_ledger', 'finance', 'ACTIVE', FALSE, 1, 1)
                RETURNING id
                """
            )
        ).scalar_one()
    dsl_json = {
        "meta": {"definitionCode": "CRM_C_ORDER_FUND_LEDGER_APPROVAL", "version": 1, "bizType": "crm_c_order_fund_ledger"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "approve_finance",
                "type": "approval",
                "name": "财务确认流水",
                "x": 280,
                "y": 120,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "ROLE", "roleCodes": ["SUPER_ADMIN"]},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {"key": "end_1", "type": "end", "name": "结束", "x": 520, "y": 120},
        ],
        "edges": [{"source": "start_1", "target": "approve_finance"}, {"source": "approve_finance", "target": "end_1"}],
        "variables": [
            {"field": "amount", "label": "成交金额", "type": "number", "required": True},
            {"field": "orderId", "label": "订单ID", "type": "number", "required": True},
            {"field": "fundLedgerId", "label": "资金流水ID", "type": "number", "required": True},
            {"field": "channelId", "label": "渠道ID", "type": "number", "required": False},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }
    version_id = connection.execute(
        sa.text("SELECT id FROM approval_definition_versions WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE LIMIT 1"),
        {"definition_id": definition_id},
    ).scalar_one_or_none()
    payload = {
        "definition_id": definition_id,
        "dsl_json": json.dumps(dsl_json, ensure_ascii=False),
        "variables_schema": json.dumps(dsl_json["variables"], ensure_ascii=False),
    }
    if version_id is None:
        version_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definition_versions
                    (definition_id, version_no, status, dsl_json, variables_schema, published_at, published_by, is_deleted, created_by, updated_by)
                VALUES
                    (:definition_id, 1, 'PUBLISHED', CAST(:dsl_json AS json), CAST(:variables_schema AS json), '2026-05-25T00:00:00+00:00', 1, FALSE, 1, 1)
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE approval_definition_versions
                SET status = 'PUBLISHED',
                    dsl_json = CAST(:dsl_json AS json),
                    variables_schema = CAST(:variables_schema AS json),
                    updated_by = 1
                WHERE id = :version_id
                """
            ),
            {**payload, "version_id": version_id},
        )
    connection.execute(
        sa.text("UPDATE approval_definitions SET current_version_id = :version_id, status = 'ACTIVE', updated_by = 1 WHERE id = :definition_id"),
        {"definition_id": definition_id, "version_id": version_id},
    )


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for added order fields."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    table_name = "c_orders"
    table = Base.metadata.tables[table_name]
    quoted_table = connection.dialect.identifier_preparer.quote(table_name)
    for column_name in (
        "fund_ledger_id",
        "fund_ledger_approval_status",
        "fund_ledger_approval_instance_id",
        "fund_ledger_snapshot",
    ):
        column = table.columns[column_name]
        if column.comment:
            quoted_column = connection.dialect.identifier_preparer.quote(column.name)
            connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def upgrade() -> None:
    """Add order fund-ledger approval fields and seed approval definition."""
    connection = op.get_bind()
    columns = (
        ("fund_ledger_id", sa.Column("fund_ledger_id", sa.Integer(), nullable=True)),
        ("fund_ledger_approval_status", sa.Column("fund_ledger_approval_status", sa.String(length=32), nullable=True)),
        ("fund_ledger_approval_instance_id", sa.Column("fund_ledger_approval_instance_id", sa.Integer(), nullable=True)),
        ("fund_ledger_snapshot", sa.Column("fund_ledger_snapshot", sa.JSON(), nullable=True)),
    )
    for column_name, column in columns:
        if not _column_exists(connection, "c_orders", column_name):
            op.add_column("c_orders", column)
    if not _index_exists(connection, "c_orders", "ix_c_orders_fund_ledger_id"):
        op.create_index("ix_c_orders_fund_ledger_id", "c_orders", ["fund_ledger_id"])
    if not _index_exists(connection, "c_orders", "ix_c_orders_fund_ledger_approval_status"):
        op.create_index("ix_c_orders_fund_ledger_approval_status", "c_orders", ["fund_ledger_approval_status"])
    if not _index_exists(connection, "c_orders", "ix_c_orders_fund_ledger_approval_instance_id"):
        op.create_index("ix_c_orders_fund_ledger_approval_instance_id", "c_orders", ["fund_ledger_approval_instance_id"])
    if not _fk_exists(connection, "c_orders", "c_orders_fund_ledger_id_fkey"):
        op.create_foreign_key("c_orders_fund_ledger_id_fkey", "c_orders", "finance_fund_ledgers", ["fund_ledger_id"], ["id"])
    if not _fk_exists(connection, "c_orders", "c_orders_fund_ledger_approval_instance_id_fkey"):
        op.create_foreign_key(
            "c_orders_fund_ledger_approval_instance_id_fkey",
            "c_orders",
            "approval_instances",
            ["fund_ledger_approval_instance_id"],
            ["id"],
        )
    _seed_order_fund_ledger_approval_definition(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Rollback order fund-ledger approval fields."""
    connection = op.get_bind()
    if _fk_exists(connection, "c_orders", "c_orders_fund_ledger_approval_instance_id_fkey"):
        op.drop_constraint("c_orders_fund_ledger_approval_instance_id_fkey", "c_orders", type_="foreignkey")
    if _fk_exists(connection, "c_orders", "c_orders_fund_ledger_id_fkey"):
        op.drop_constraint("c_orders_fund_ledger_id_fkey", "c_orders", type_="foreignkey")
    for index_name in (
        "ix_c_orders_fund_ledger_approval_instance_id",
        "ix_c_orders_fund_ledger_approval_status",
        "ix_c_orders_fund_ledger_id",
    ):
        if _index_exists(connection, "c_orders", index_name):
            op.drop_index(index_name, table_name="c_orders")
    for column_name in (
        "fund_ledger_snapshot",
        "fund_ledger_approval_instance_id",
        "fund_ledger_approval_status",
        "fund_ledger_id",
    ):
        if _column_exists(connection, "c_orders", column_name):
            op.drop_column("c_orders", column_name)
