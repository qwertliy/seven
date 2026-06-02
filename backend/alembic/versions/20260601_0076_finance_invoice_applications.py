"""finance invoice applications

Revision ID: 20260601_0076
Revises: 20260601_0075
Create Date: 2026-06-01
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260601_0076"
down_revision = "20260601_0075"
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


def _create_index_if_missing(connection, index_name: str, table_name: str, columns: list[str]) -> None:
    """Create one index when it is missing."""
    if not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for invoice objects."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    table_names = [
        "contract_entities",
        "finance_invoice_approval_requests",
        "finance_invoice_approval_request_items",
        "finance_invoice_applications",
        "finance_invoice_application_items",
        "finance_invoice_adjustment_records",
    ]
    for table_name in table_names:
        if table_name not in Base.metadata.tables or not _table_exists(connection, table_name):
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if column.comment and _column_exists(connection, table_name, column.name):
                connection.exec_driver_sql(
                    f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
                )


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Return one active permission id by code."""
    if not code:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed invoice permissions."""
    permissions = [
        ("finance:invoice-application:menu", "开票申请", "MENU", "/finance/invoice-applications", "FinanceInvoiceApplications", "finance:fund:menu", 20),
        ("finance:invoice-application:detail", "查看开票申请", "BUTTON", None, None, "finance:invoice-application:menu", 1),
        ("finance:invoice-application:issue", "确认开票", "BUTTON", None, None, "finance:invoice-application:menu", 2),
        ("finance:invoice-application:export", "导出开票台账", "BUTTON", None, None, "finance:invoice-application:menu", 3),
        ("finance:invoice-application:red-flush", "红冲发票", "BUTTON", None, None, "finance:invoice-application:menu", 4),
        ("finance:invoice-application:void", "作废发票", "BUTTON", None, None, "finance:invoice-application:menu", 5),
        ("crm:c-deal:invoice-apply", "成交订单申请开票", "BUTTON", None, None, "crm:c-deal:list", 20),
        ("crm:c-deal:invoice-apply-batch", "成交订单批量开票", "BUTTON", None, None, "crm:c-deal:list", 21),
        ("crm:contract:invoice-apply", "渠道合同统一开票", "BUTTON", None, None, "crm:contract", 20),
    ]
    for code, name, permission_type, path, route_name, parent_code, sort in permissions:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {
            "id": existing_id,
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
                    INSERT INTO unified_permissions (
                        parent_id, type, code, name, path, route_name, sort,
                        status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :parent_id, :type, :code, :name, :path, :route_name, :sort,
                        'ACTIVE', FALSE, 1, 1
                    )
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
                    SET parent_id = :parent_id,
                        type = :type,
                        name = :name,
                        path = :path,
                        route_name = :route_name,
                        sort = :sort,
                        status = 'ACTIVE',
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )
        super_admin_role_id = connection.execute(
            sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
        ).scalar_one_or_none()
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


def _invoice_approval_dsl() -> dict:
    """Return the default invoice approval DSL with advance invoice branch."""
    return {
        "meta": {"definitionCode": "FINANCE_INVOICE_APPROVAL", "version": 1, "bizType": "finance_invoice"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "branch_advance",
                "type": "condition",
                "name": "是否提前开票",
                "x": 260,
                "y": 120,
                "branches": [
                    {
                        "id": "advance_yes",
                        "name": "提前开票",
                        "targetNodeKey": "approve_advance",
                        "conditionGroup": {
                            "logic": "AND",
                            "items": [{"field": "advanceInvoice", "operator": "IS_TRUE"}],
                        },
                    },
                    {
                        "id": "advance_default",
                        "name": "普通开票",
                        "targetNodeKey": "approve_normal",
                        "isDefault": True,
                    },
                ],
            },
            {
                "key": "approve_normal",
                "type": "approval",
                "name": "普通开票审批",
                "x": 480,
                "y": 60,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "ROLE", "roleCodes": ["SUPER_ADMIN"]},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {
                "key": "approve_advance",
                "type": "approval",
                "name": "提前开票审批",
                "x": 480,
                "y": 200,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "ROLE", "roleCodes": ["SUPER_ADMIN"]},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {"key": "end_1", "type": "end", "name": "结束", "x": 740, "y": 120},
        ],
        "edges": [
            {"source": "start_1", "target": "branch_advance"},
            {"source": "branch_advance", "target": "approve_advance"},
            {"source": "branch_advance", "target": "approve_normal"},
            {"source": "approve_normal", "target": "end_1"},
            {"source": "approve_advance", "target": "end_1"},
        ],
        "variables": [
            {"field": "requestNo", "label": "申请单号", "type": "string", "required": True},
            {"field": "sourceNo", "label": "来源单号", "type": "string", "required": False},
            {"field": "requestedAmount", "label": "本次申请金额", "type": "number", "required": True},
            {"field": "advanceInvoice", "label": "是否提前开票", "type": "boolean", "required": True},
            {"field": "advanceAmount", "label": "提前开票金额", "type": "number", "required": False},
            {"field": "sourceType", "label": "来源类型", "type": "string", "required": True},
            {"field": "applicationMode", "label": "申请模式", "type": "string", "required": True},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }


def _seed_invoice_approval_definition(connection) -> None:
    """Insert or update the invoice approval definition."""
    dsl_json = _invoice_approval_dsl()
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = 'FINANCE_INVOICE_APPROVAL' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions
                    (code, name, biz_type, category, status, is_deleted, created_by, updated_by)
                VALUES
                    ('FINANCE_INVOICE_APPROVAL', '开票审批', 'finance_invoice', 'finance', 'ACTIVE', FALSE, 1, 1)
                RETURNING id
                """
            )
        ).scalar_one()
    version_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM approval_definition_versions
            WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE
            LIMIT 1
            """
        ),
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
                    (:definition_id, 1, 'PUBLISHED', CAST(:dsl_json AS json), CAST(:variables_schema AS json), '2026-06-01T00:00:00+08:00', 1, FALSE, 1, 1)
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
        sa.text(
            """
            UPDATE approval_definitions
            SET name = '开票审批',
                biz_type = 'finance_invoice',
                category = 'finance',
                status = 'ACTIVE',
                current_version_id = :version_id,
                updated_by = 1
            WHERE id = :definition_id
            """
        ),
        {"definition_id": definition_id, "version_id": version_id},
    )


def upgrade() -> None:
    """Create finance invoice objects."""
    connection = op.get_bind()
    contract_entity_columns = [
        ("invoice_title", sa.String(length=200)),
        ("invoice_tax_no", sa.String(length=64)),
        ("invoice_address", sa.String(length=300)),
        ("invoice_phone", sa.String(length=64)),
        ("invoice_bank_name", sa.String(length=200)),
        ("invoice_bank_account", sa.String(length=128)),
    ]
    for column_name, column_type in contract_entity_columns:
        if not _column_exists(connection, "contract_entities", column_name):
            op.add_column("contract_entities", sa.Column(column_name, column_type, nullable=True))
    if not _table_exists(connection, "finance_invoice_approval_requests"):
        op.create_table(
            "finance_invoice_approval_requests",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("request_no", sa.String(length=64), nullable=False),
            sa.Column("application_mode", sa.String(length=32), nullable=False),
            sa.Column("batch_invoice_mode", sa.String(length=32), nullable=True),
            sa.Column("source_type", sa.String(length=32), nullable=False),
            sa.Column("source_table", sa.String(length=64), nullable=True),
            sa.Column("source_id", sa.Integer(), nullable=True),
            sa.Column("source_no", sa.String(length=64), nullable=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=True),
            sa.Column("contract_id", sa.Integer(), sa.ForeignKey("contracts.id"), nullable=True),
            sa.Column("fund_ledger_id", sa.Integer(), sa.ForeignKey("finance_fund_ledgers.id"), nullable=True),
            sa.Column("enterprise_id", sa.Integer(), sa.ForeignKey("enterprise_customers.id"), nullable=True),
            sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("invoice_title", sa.String(length=200), nullable=False),
            sa.Column("title_type", sa.String(length=32), nullable=False, server_default="PERSONAL"),
            sa.Column("tax_no", sa.String(length=64), nullable=True),
            sa.Column("invoice_type", sa.String(length=32), nullable=False),
            sa.Column("buyer_address", sa.String(length=300), nullable=True),
            sa.Column("buyer_phone", sa.String(length=64), nullable=True),
            sa.Column("buyer_bank_name", sa.String(length=200), nullable=True),
            sa.Column("buyer_bank_account", sa.String(length=128), nullable=True),
            sa.Column("buyer_email", sa.String(length=200), nullable=True),
            sa.Column("buyer_mobile", sa.String(length=64), nullable=True),
            sa.Column("invoice_subject_id", sa.Integer(), sa.ForeignKey("contract_entities.id"), nullable=True),
            sa.Column("invoice_subject_name", sa.String(length=200), nullable=True),
            sa.Column("seller_tax_no_snapshot", sa.String(length=64), nullable=True),
            sa.Column("seller_address_snapshot", sa.String(length=300), nullable=True),
            sa.Column("seller_phone_snapshot", sa.String(length=64), nullable=True),
            sa.Column("seller_bank_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("seller_bank_account_snapshot", sa.String(length=128), nullable=True),
            sa.Column("received_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("issued_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("approving_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("available_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("requested_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("advance_invoice", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("advance_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("advance_reason", sa.Text(), nullable=True),
            sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("approval_instance_id", sa.Integer(), sa.ForeignKey("approval_instances.id"), nullable=True),
            sa.Column("application_id", sa.Integer(), nullable=True),
            sa.Column("applicant_id", sa.Integer(), nullable=True),
            sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("converted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.UniqueConstraint("request_no", name="uq_finance_invoice_approval_requests_no"),
        )
    if not _table_exists(connection, "finance_invoice_approval_request_items"):
        op.create_table(
            "finance_invoice_approval_request_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("request_id", sa.Integer(), sa.ForeignKey("finance_invoice_approval_requests.id"), nullable=False),
            sa.Column("item_type", sa.String(length=32), nullable=False),
            sa.Column("source_table", sa.String(length=64), nullable=True),
            sa.Column("source_id", sa.Integer(), nullable=True),
            sa.Column("source_no", sa.String(length=64), nullable=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=True),
            sa.Column("order_no", sa.String(length=64), nullable=True),
            sa.Column("contract_id", sa.Integer(), sa.ForeignKey("contracts.id"), nullable=True),
            sa.Column("contract_no", sa.String(length=64), nullable=True),
            sa.Column("fund_ledger_id", sa.Integer(), sa.ForeignKey("finance_fund_ledgers.id"), nullable=True),
            sa.Column("ledger_no", sa.String(length=64), nullable=True),
            sa.Column("allocation_id", sa.Integer(), sa.ForeignKey("finance_fund_ledger_allocations.id"), nullable=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("student_name_snapshot", sa.String(length=128), nullable=True),
            sa.Column("phone_snapshot", sa.String(length=32), nullable=True),
            sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=True),
            sa.Column("customer_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("enterprise_id", sa.Integer(), sa.ForeignKey("enterprise_customers.id"), nullable=True),
            sa.Column("enterprise_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("course_products.id"), nullable=True),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("received_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("issued_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("approving_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("available_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("requested_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
        )
    if not _table_exists(connection, "finance_invoice_applications"):
        op.create_table(
            "finance_invoice_applications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("application_no", sa.String(length=64), nullable=False),
            sa.Column("request_id", sa.Integer(), sa.ForeignKey("finance_invoice_approval_requests.id"), nullable=False),
            sa.Column("approval_instance_id", sa.Integer(), sa.ForeignKey("approval_instances.id"), nullable=True),
            sa.Column("application_mode", sa.String(length=32), nullable=False),
            sa.Column("batch_invoice_mode", sa.String(length=32), nullable=True),
            sa.Column("source_type", sa.String(length=32), nullable=False),
            sa.Column("source_table", sa.String(length=64), nullable=True),
            sa.Column("source_id", sa.Integer(), nullable=True),
            sa.Column("source_no", sa.String(length=64), nullable=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=True),
            sa.Column("contract_id", sa.Integer(), sa.ForeignKey("contracts.id"), nullable=True),
            sa.Column("fund_ledger_id", sa.Integer(), sa.ForeignKey("finance_fund_ledgers.id"), nullable=True),
            sa.Column("enterprise_id", sa.Integer(), sa.ForeignKey("enterprise_customers.id"), nullable=True),
            sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("invoice_title", sa.String(length=200), nullable=False),
            sa.Column("title_type", sa.String(length=32), nullable=False, server_default="PERSONAL"),
            sa.Column("tax_no", sa.String(length=64), nullable=True),
            sa.Column("invoice_type", sa.String(length=32), nullable=False),
            sa.Column("buyer_address", sa.String(length=300), nullable=True),
            sa.Column("buyer_phone", sa.String(length=64), nullable=True),
            sa.Column("buyer_bank_name", sa.String(length=200), nullable=True),
            sa.Column("buyer_bank_account", sa.String(length=128), nullable=True),
            sa.Column("buyer_email", sa.String(length=200), nullable=True),
            sa.Column("buyer_mobile", sa.String(length=64), nullable=True),
            sa.Column("invoice_subject_id", sa.Integer(), sa.ForeignKey("contract_entities.id"), nullable=True),
            sa.Column("invoice_subject_name", sa.String(length=200), nullable=True),
            sa.Column("seller_tax_no_snapshot", sa.String(length=64), nullable=True),
            sa.Column("seller_address_snapshot", sa.String(length=300), nullable=True),
            sa.Column("seller_phone_snapshot", sa.String(length=64), nullable=True),
            sa.Column("seller_bank_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("seller_bank_account_snapshot", sa.String(length=128), nullable=True),
            sa.Column("invoice_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("issued_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING_ISSUE"),
            sa.Column("invoice_no", sa.String(length=128), nullable=True),
            sa.Column("invoice_code", sa.String(length=128), nullable=True),
            sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("issuer_id", sa.Integer(), nullable=True),
            sa.Column("invoice_files", sa.JSON(), nullable=True),
            sa.Column("red_flushed_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("red_flush_status", sa.String(length=32), nullable=True),
            sa.Column("red_flush_reason", sa.Text(), nullable=True),
            sa.Column("red_flush_invoice_no", sa.String(length=128), nullable=True),
            sa.Column("red_flush_files", sa.JSON(), nullable=True),
            sa.Column("red_flushed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("red_flushed_by", sa.Integer(), nullable=True),
            sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("void_reason", sa.Text(), nullable=True),
            sa.Column("voided_by", sa.Integer(), nullable=True),
            sa.Column("exception_reason", sa.Text(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.UniqueConstraint("application_no", name="uq_finance_invoice_applications_no"),
        )
    if not _table_exists(connection, "finance_invoice_application_items"):
        op.create_table(
            "finance_invoice_application_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("application_id", sa.Integer(), sa.ForeignKey("finance_invoice_applications.id"), nullable=False),
            sa.Column("request_item_id", sa.Integer(), sa.ForeignKey("finance_invoice_approval_request_items.id"), nullable=True),
            sa.Column("item_type", sa.String(length=32), nullable=False),
            sa.Column("source_table", sa.String(length=64), nullable=True),
            sa.Column("source_id", sa.Integer(), nullable=True),
            sa.Column("source_no", sa.String(length=64), nullable=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=True),
            sa.Column("order_no", sa.String(length=64), nullable=True),
            sa.Column("contract_id", sa.Integer(), sa.ForeignKey("contracts.id"), nullable=True),
            sa.Column("contract_no", sa.String(length=64), nullable=True),
            sa.Column("fund_ledger_id", sa.Integer(), sa.ForeignKey("finance_fund_ledgers.id"), nullable=True),
            sa.Column("ledger_no", sa.String(length=64), nullable=True),
            sa.Column("allocation_id", sa.Integer(), sa.ForeignKey("finance_fund_ledger_allocations.id"), nullable=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("student_name_snapshot", sa.String(length=128), nullable=True),
            sa.Column("phone_snapshot", sa.String(length=32), nullable=True),
            sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=True),
            sa.Column("customer_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("enterprise_id", sa.Integer(), sa.ForeignKey("enterprise_customers.id"), nullable=True),
            sa.Column("enterprise_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("course_products.id"), nullable=True),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("invoice_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("issued_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("red_flushed_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
        )
    if not _table_exists(connection, "finance_invoice_adjustment_records"):
        op.create_table(
            "finance_invoice_adjustment_records",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("application_id", sa.Integer(), sa.ForeignKey("finance_invoice_applications.id"), nullable=False),
            sa.Column("adjustment_no", sa.String(length=64), nullable=False),
            sa.Column("adjustment_type", sa.String(length=32), nullable=False),
            sa.Column("trigger_type", sa.String(length=32), nullable=False, server_default="MANUAL"),
            sa.Column("trigger_source_table", sa.String(length=64), nullable=True),
            sa.Column("trigger_source_id", sa.Integer(), nullable=True),
            sa.Column("trigger_source_no", sa.String(length=64), nullable=True),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("original_invoice_no", sa.String(length=128), nullable=True),
            sa.Column("adjustment_invoice_no", sa.String(length=128), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("files", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="DONE"),
            sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("processed_by", sa.Integer(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.UniqueConstraint("adjustment_no", name="uq_finance_invoice_adjustment_records_no"),
        )
    for table_name, indexes in {
        "finance_invoice_approval_requests": [
            ("ix_finance_invoice_approval_requests_status", ["approval_status"]),
            ("ix_finance_invoice_approval_requests_source", ["source_type", "source_id"]),
            ("ix_finance_invoice_approval_requests_order", ["order_id"]),
            ("ix_finance_invoice_approval_requests_contract", ["contract_id"]),
            ("ix_finance_invoice_approval_requests_owner", ["owner_id"]),
        ],
        "finance_invoice_approval_request_items": [
            ("ix_finance_invoice_approval_request_items_request", ["request_id"]),
            ("ix_finance_invoice_approval_request_items_order", ["order_id"]),
            ("ix_finance_invoice_approval_request_items_allocation", ["allocation_id"]),
        ],
        "finance_invoice_applications": [
            ("ix_finance_invoice_applications_status", ["status"]),
            ("ix_finance_invoice_applications_source", ["source_type", "source_id"]),
            ("ix_finance_invoice_applications_order", ["order_id"]),
            ("ix_finance_invoice_applications_contract", ["contract_id"]),
            ("ix_finance_invoice_applications_owner", ["owner_id"]),
        ],
        "finance_invoice_application_items": [
            ("ix_finance_invoice_application_items_application", ["application_id"]),
            ("ix_finance_invoice_application_items_order", ["order_id"]),
            ("ix_finance_invoice_application_items_allocation", ["allocation_id"]),
        ],
        "finance_invoice_adjustment_records": [
            ("ix_finance_invoice_adjustment_records_application", ["application_id"]),
            ("ix_finance_invoice_adjustment_records_trigger", ["trigger_type", "trigger_source_id"]),
        ],
    }.items():
        for index_name, columns in indexes:
            _create_index_if_missing(connection, index_name, table_name, columns)
    _seed_permissions(connection)
    _seed_invoice_approval_definition(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Drop finance invoice objects."""
    connection = op.get_bind()
    for table_name in [
        "finance_invoice_adjustment_records",
        "finance_invoice_application_items",
        "finance_invoice_applications",
        "finance_invoice_approval_request_items",
        "finance_invoice_approval_requests",
    ]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
    for column_name in [
        "invoice_title",
        "invoice_tax_no",
        "invoice_address",
        "invoice_phone",
        "invoice_bank_name",
        "invoice_bank_account",
    ]:
        if _column_exists(connection, "contract_entities", column_name):
            op.drop_column("contract_entities", column_name)
    connection.execute(
        sa.text("UPDATE approval_definitions SET status = 'DISABLED', is_deleted = TRUE, updated_by = 1 WHERE code = 'FINANCE_INVOICE_APPROVAL'")
    )
