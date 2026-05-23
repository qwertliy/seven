"""add finance fund management

Revision ID: 20260522_0047
Revises: 20260521_0046
Create Date: 2026-05-22
"""

from alembic import op
import sqlalchemy as sa
import json

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260522_0047"
down_revision = "20260521_0046"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("finance:menu", "财务管理", "MENU", "/finance", None, None, 32),
    ("finance:fund:menu", "资金管理", "MENU", "/finance/funds", None, "finance:menu", 10),
    ("finance:fund-ledger:menu", "资金流水", "MENU", "/finance/funds/ledgers", "FinanceFundLedgers", "finance:fund:menu", 1),
    ("finance:receivable:menu", "应收账款", "MENU", "/finance/funds/receivables", "FinanceReceivables", "finance:fund:menu", 2),
    ("finance:payable:menu", "应出账款", "MENU", "/finance/payables", None, "finance:menu", 11),
    ("finance:refund-application:menu", "退费申请", "MENU", "/finance/payables/refund-applications", "FinanceRefundApplications", "finance:payable:menu", 1),
    ("finance:rebate-application:menu", "返费支出", "MENU", "/finance/payables/rebate-applications", None, "finance:payable:menu", 2),
    ("finance:appraisal-fee-application:menu", "鉴定费支出", "MENU", "/finance/payables/appraisal-fee-applications", None, "finance:payable:menu", 3),
    ("finance:refund-application:detail", "查看退费申请详情", "BUTTON", None, None, "finance:refund-application:menu", 1),
    ("finance:refund-application:process", "处理退费申请", "BUTTON", None, None, "finance:refund-application:menu", 2),
    ("finance:refund-application:export", "导出退费申请", "BUTTON", None, None, "finance:refund-application:menu", 3),
    ("finance:rebate-application:detail", "查看返费支出详情", "BUTTON", None, None, "finance:rebate-application:menu", 1),
    ("finance:rebate-application:create", "新增返费支出", "BUTTON", None, None, "finance:rebate-application:menu", 2),
    ("finance:rebate-application:submit", "提交返费审批", "BUTTON", None, None, "finance:rebate-application:menu", 3),
    ("finance:rebate-application:pay", "处理返费付款", "BUTTON", None, None, "finance:rebate-application:menu", 4),
    ("finance:rebate-application:export", "导出返费支出", "BUTTON", None, None, "finance:rebate-application:menu", 5),
    ("finance:appraisal-fee-application:detail", "查看鉴定费支出详情", "BUTTON", None, None, "finance:appraisal-fee-application:menu", 1),
    ("finance:fund-ledger:detail", "查看资金流水详情", "BUTTON", None, None, "finance:fund-ledger:menu", 1),
    ("finance:fund-ledger:match", "匹配资金流水", "BUTTON", None, None, "finance:fund-ledger:menu", 2),
    ("finance:fund-ledger:process", "处理资金流水", "BUTTON", None, None, "finance:fund-ledger:menu", 3),
    ("finance:fund-ledger:export", "导出资金流水", "BUTTON", None, None, "finance:fund-ledger:menu", 4),
    ("finance:receivable:detail", "查看应收详情", "BUTTON", None, None, "finance:receivable:menu", 1),
    ("finance:receivable:create", "新增应收", "BUTTON", None, None, "finance:receivable:menu", 2),
    ("finance:receivable:update", "编辑应收", "BUTTON", None, None, "finance:receivable:menu", 3),
    ("finance:receivable:collect", "催收应收", "BUTTON", None, None, "finance:receivable:menu", 4),
    ("finance:receivable:close", "关闭应收", "BUTTON", None, None, "finance:receivable:menu", 5),
    ("finance:receivable:export", "导出应收", "BUTTON", None, None, "finance:receivable:menu", 6),
    ("system:order-channel:menu", "渠道管理", "MENU", "/system/order-channels", "SystemOrderChannels", None, 91),
    ("system:order-channel:create", "新增渠道", "BUTTON", None, None, "system:order-channel:menu", 1),
    ("system:order-channel:update", "编辑渠道", "BUTTON", None, None, "system:order-channel:menu", 2),
    ("system:order-channel:price", "配置渠道底价", "BUTTON", None, None, "system:order-channel:menu", 3),
    ("system:order-channel:disable", "删除渠道", "BUTTON", None, None, "system:order-channel:menu", 4),
    ("crm:c-deal:channel-update", "修改订单渠道", "BUTTON", None, None, "crm:c-deal:list", 8),
    ("crm:c-deal:rebate-apply", "提交返费", "BUTTON", None, None, "crm:c-deal:list", 9),
]


def _sql_literal(value: str | None) -> str:
    if value is None:
        return "NULL"
    return "'" + value.replace("'", "''") + "'"


def _permission_id_by_code(connection, code: str | None) -> int | None:
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {"parent_id": parent_id, "type": permission_type, "code": code, "name": name, "path": path, "route_name": route_name, "sort": sort}
        if existing_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (parent_id, type, code, name, path, route_name, sort, status, is_deleted, created_by, updated_by)
                    VALUES (:parent_id, :type, :code, :name, :path, :route_name, :sort, 'ACTIVE', FALSE, 1, 1)
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
        else:
            permission_id = existing_id
            payload["id"] = existing_id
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
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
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


def _seed_system_order_channel(connection) -> None:
    """Seed one built-in special channel."""
    existing_id = connection.execute(
        sa.text("SELECT id FROM system_order_channels WHERE channel_code = 'SPECIAL' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if existing_id is None:
        connection.execute(
            sa.text(
                """
                INSERT INTO system_order_channels
                    (channel_code, channel_name, channel_type, is_system, status, sort, remark, is_deleted, created_by, updated_by)
                VALUES
                    ('SPECIAL', '特殊渠道', 'SPECIAL', TRUE, 'ACTIVE', 0, '系统内置特殊渠道', FALSE, 1, 1)
                """
            )
        )


def _seed_finance_rebate_approval_definition(connection) -> None:
    """Seed the approval definition for rebate expense."""
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = 'FINANCE_REBATE_APPROVAL' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions (code, name, biz_type, category, status, created_by, updated_by)
                VALUES ('FINANCE_REBATE_APPROVAL', '返费支出审批', 'finance_rebate', 'finance', 'ACTIVE', 1, 1)
                RETURNING id
                """
            )
        ).scalar_one()
    version_id = connection.execute(
        sa.text(
            "SELECT id FROM approval_definition_versions WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE LIMIT 1"
        ),
        {"definition_id": definition_id},
    ).scalar_one_or_none()
    dsl_json = {
        "meta": {"definitionCode": "FINANCE_REBATE_APPROVAL", "version": 1, "bizType": "finance_rebate"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "approve_manager",
                "type": "approval",
                "name": "返费审批",
                "x": 280,
                "y": 120,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "DIRECT_MANAGER"},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {"key": "end_1", "type": "end", "name": "结束", "x": 500, "y": 120},
        ],
        "edges": [{"source": "start_1", "target": "approve_manager"}, {"source": "approve_manager", "target": "end_1"}],
        "variables": [
            {"field": "rebateAmount", "label": "返费金额", "type": "number", "required": True},
            {"field": "applicationNo", "label": "申请单号", "type": "string", "required": True},
            {"field": "orderCount", "label": "订单数", "type": "number", "required": True},
            {"field": "periodMonth", "label": "结算月份", "type": "string", "required": True},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }
    if version_id is None:
        connection.execute(
            sa.text(
                """
                INSERT INTO approval_definition_versions
                    (definition_id, version_no, status, dsl_json, variables_schema, published_at, published_by, created_by, updated_by)
                VALUES
                    (:definition_id, 1, 'PUBLISHED', CAST(:dsl_json AS json), CAST(:variables_schema AS json), '2026-05-22T00:00:00+00:00', 1, 1, 1)
                """
            ),
            {
                "definition_id": definition_id,
                "dsl_json": json.dumps(dsl_json, ensure_ascii=False),
                "variables_schema": json.dumps(dsl_json["variables"], ensure_ascii=False),
            },
        )
    connection.execute(
        sa.text(
            """
            UPDATE approval_definition_versions
            SET status = 'PUBLISHED',
                dsl_json = CAST(:dsl_json AS json),
                variables_schema = CAST(:variables_schema AS json),
                updated_by = 1
            WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE
            """
        ),
        {
            "definition_id": definition_id,
            "dsl_json": json.dumps(dsl_json, ensure_ascii=False),
            "variables_schema": json.dumps(dsl_json["variables"], ensure_ascii=False),
        },
    )
    connection.execute(
        sa.text(
            """
            UPDATE approval_definitions
            SET current_version_id = (
                SELECT id FROM approval_definition_versions
                WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE
                LIMIT 1
            ),
                status = 'ACTIVE',
                updated_by = 1
            WHERE id = :definition_id
            """
        ),
        {"definition_id": definition_id},
    )


def upgrade() -> None:
    connection = op.get_bind()

    if not sa.inspect(connection).has_table("finance_fund_ledgers"):
        op.create_table(
            "finance_fund_ledgers",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("ledger_no", sa.String(length=64), nullable=False),
            sa.Column("direction", sa.String(length=16), nullable=False),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("biz_type", sa.String(length=64), nullable=True),
            sa.Column("source_table", sa.String(length=64), nullable=True),
            sa.Column("source_id", sa.Integer(), nullable=True),
            sa.Column("source_no", sa.String(length=64), nullable=True),
            sa.Column("counterparty_type", sa.String(length=32), nullable=True),
            sa.Column("counterparty_id", sa.Integer(), nullable=True),
            sa.Column("counterparty_name", sa.String(length=200), nullable=True),
            sa.Column("student_id", sa.Integer(), nullable=True),
            sa.Column("customer_id", sa.Integer(), nullable=True),
            sa.Column("enterprise_id", sa.Integer(), nullable=True),
            sa.Column("order_id", sa.Integer(), nullable=True),
            sa.Column("contract_id", sa.Integer(), nullable=True),
            sa.Column("pay_method", sa.String(length=32), nullable=True),
            sa.Column("pay_channel", sa.String(length=64), nullable=True),
            sa.Column("account_name", sa.String(length=128), nullable=True),
            sa.Column("account_no_masked", sa.String(length=64), nullable=True),
            sa.Column("transaction_no", sa.String(length=128), nullable=True),
            sa.Column("match_status", sa.String(length=32), nullable=False, server_default="UNMATCHED"),
            sa.Column("confirm_status", sa.String(length=32), nullable=False, server_default="PENDING"),
            sa.Column("settled_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("unsettled_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("reversal_of_id", sa.Integer(), nullable=True),
            sa.Column("raw_payload", sa.JSON(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["enterprise_id"], ["enterprise_customers.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["contract_id"], ["c_contracts.id"]),
            sa.UniqueConstraint("ledger_no", name="uq_finance_fund_ledgers_ledger_no"),
        )

    if not sa.inspect(connection).has_table("finance_refund_applications"):
        op.create_table(
            "finance_refund_applications",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("application_no", sa.String(length=64), nullable=False),
            sa.Column("refund_biz_type", sa.String(length=32), nullable=True),
            sa.Column("order_id", sa.Integer(), nullable=True),
            sa.Column("order_no", sa.String(length=64), nullable=True),
            sa.Column("student_id", sa.Integer(), nullable=True),
            sa.Column("customer_id", sa.Integer(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("refund_source_type", sa.String(length=32), nullable=False),
            sa.Column("refund_method", sa.String(length=32), nullable=False),
            sa.Column("refund_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("refundable_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("refund_sku_items", sa.JSON(), nullable=True),
            sa.Column("refund_reason", sa.Text(), nullable=False),
            sa.Column("convert_to_refund_student", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("refund_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("payment_status", sa.String(length=32), nullable=False, server_default="PENDING_PAYMENT"),
            sa.Column("approval_instance_id", sa.Integer(), nullable=True),
            sa.Column("payment_order_id", sa.Integer(), nullable=True),
            sa.Column("payment_refund_id", sa.Integer(), nullable=True),
            sa.Column("fund_ledger_id", sa.Integer(), nullable=True),
            sa.Column("finance_processed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finance_processor_id", sa.Integer(), nullable=True),
            sa.Column("finance_remark", sa.Text(), nullable=True),
            sa.Column("failure_reason", sa.Text(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["approval_instance_id"], ["approval_instances.id"]),
            sa.ForeignKeyConstraint(["fund_ledger_id"], ["finance_fund_ledgers.id"]),
            sa.UniqueConstraint("application_no", name="uq_finance_refund_applications_no"),
        )

    if connection.dialect.name == "postgresql" and connection.execute(
        sa.text("SELECT to_regclass('public.c_order_refund_applications')")
    ).scalar_one_or_none():
        connection.execute(
            sa.text(
                """
                INSERT INTO finance_refund_applications (
                    id, application_no, refund_biz_type, order_id, order_no, student_id, customer_id, owner_id,
                    refund_source_type, refund_method, refund_amount, refundable_amount, paid_amount, refund_sku_items,
                    refund_reason, convert_to_refund_student, approval_status, refund_status, payment_status,
                    approval_instance_id, payment_order_id, payment_refund_id, fund_ledger_id, finance_processed_at,
                    finance_processor_id, finance_remark, failure_reason, source_snapshot, is_deleted, created_by,
                    updated_by, remark, created_at, updated_at
                )
                SELECT
                    old.id, old.application_no, 'C_ORDER', old.order_id, old.order_no, old.student_id, old.customer_id, old.owner_id,
                    old.refund_source_type, old.refund_method, old.refund_amount, old.refundable_amount, old.paid_amount, old.refund_sku_items,
                    old.refund_reason, old.convert_to_refund_student, old.approval_status, old.refund_status,
                    CASE
                        WHEN old.refund_status = 'REFUND_SUCCESS' THEN 'PAID'
                        WHEN old.refund_status = 'REFUNDING' THEN 'PAYING'
                        WHEN old.refund_status = 'REFUND_FAILED' THEN 'PAY_FAILED'
                        WHEN old.refund_status = 'CANCELLED' THEN 'CANCELLED'
                        ELSE 'PENDING_PAYMENT'
                    END,
                    old.approval_instance_id, old.payment_order_id, old.payment_refund_id, NULL,
                    NULLIF(old.finance_processed_at, '')::timestamptz,
                    old.finance_processor_id, old.finance_remark, old.failure_reason,
                    json_build_object('migratedFrom', 'c_order_refund_applications'),
                    old.is_deleted, old.created_by, old.updated_by, old.remark, old.created_at, old.updated_at
                FROM c_order_refund_applications old
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM finance_refund_applications current
                    WHERE current.application_no = old.application_no
                )
                """
            )
        )
        connection.execute(
            sa.text(
                """
                SELECT setval(
                    pg_get_serial_sequence('finance_refund_applications', 'id'),
                    COALESCE((SELECT MAX(id) FROM finance_refund_applications), 1),
                    true
                )
                """
            )
        )
        op.drop_table("c_order_refund_applications")

    if not sa.inspect(connection).has_table("finance_receivables"):
        op.create_table(
            "finance_receivables",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("receivable_no", sa.String(length=64), nullable=False),
            sa.Column("receivable_type", sa.String(length=32), nullable=False),
            sa.Column("source_table", sa.String(length=64), nullable=True),
            sa.Column("source_id", sa.Integer(), nullable=True),
            sa.Column("source_no", sa.String(length=64), nullable=True),
            sa.Column("payer_type", sa.String(length=32), nullable=True),
            sa.Column("payer_id", sa.Integer(), nullable=True),
            sa.Column("payer_name", sa.String(length=200), nullable=True),
            sa.Column("student_id", sa.Integer(), nullable=True),
            sa.Column("customer_id", sa.Integer(), nullable=True),
            sa.Column("enterprise_id", sa.Integer(), nullable=True),
            sa.Column("order_id", sa.Integer(), nullable=True),
            sa.Column("contract_id", sa.Integer(), nullable=True),
            sa.Column("total_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("received_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("outstanding_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("due_date", sa.String(length=32), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
            sa.Column("last_received_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("close_reason", sa.Text(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["enterprise_id"], ["enterprise_customers.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["contract_id"], ["c_contracts.id"]),
            sa.UniqueConstraint("receivable_no", name="uq_finance_receivables_receivable_no"),
        )

    if not sa.inspect(connection).has_table("finance_rebate_applications"):
        op.create_table(
            "finance_rebate_applications",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("application_no", sa.String(length=64), nullable=False),
            sa.Column("rebate_type", sa.String(length=32), nullable=True),
            sa.Column("source_biz_type", sa.String(length=64), nullable=True),
            sa.Column("source_table", sa.String(length=64), nullable=True),
            sa.Column("source_id", sa.Integer(), nullable=True),
            sa.Column("source_no", sa.String(length=64), nullable=True),
            sa.Column("student_id", sa.Integer(), nullable=True),
            sa.Column("customer_id", sa.Integer(), nullable=True),
            sa.Column("enterprise_id", sa.Integer(), nullable=True),
            sa.Column("order_id", sa.Integer(), nullable=True),
            sa.Column("contract_id", sa.Integer(), nullable=True),
            sa.Column("payee_type", sa.String(length=32), nullable=True),
            sa.Column("payee_id", sa.Integer(), nullable=True),
            sa.Column("payee_name", sa.String(length=200), nullable=True),
            sa.Column("payee_account_snapshot", sa.JSON(), nullable=True),
            sa.Column("base_amount", sa.Numeric(18, 2), nullable=True),
            sa.Column("rebate_rate", sa.Numeric(8, 4), nullable=True),
            sa.Column("rebate_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("rebate_reason", sa.Text(), nullable=True),
            sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("refund_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("payment_status", sa.String(length=32), nullable=False, server_default="PENDING_PAYMENT"),
            sa.Column("approval_instance_id", sa.Integer(), nullable=True),
            sa.Column("payment_order_id", sa.Integer(), nullable=True),
            sa.Column("payment_refund_id", sa.Integer(), nullable=True),
            sa.Column("fund_ledger_id", sa.Integer(), nullable=True),
            sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("processor_id", sa.Integer(), nullable=True),
            sa.Column("failure_reason", sa.Text(), nullable=True),
            sa.Column("finance_processed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finance_processor_id", sa.Integer(), nullable=True),
            sa.Column("finance_remark", sa.Text(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["enterprise_id"], ["enterprise_customers.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["contract_id"], ["c_contracts.id"]),
            sa.ForeignKeyConstraint(["approval_instance_id"], ["approval_instances.id"]),
            sa.ForeignKeyConstraint(["fund_ledger_id"], ["finance_fund_ledgers.id"]),
            sa.UniqueConstraint("application_no", name="uq_finance_rebate_applications_no"),
        )

    if not sa.inspect(connection).has_table("finance_rebate_application_items"):
        op.create_table(
            "finance_rebate_application_items",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("application_id", sa.Integer(), nullable=False),
            sa.Column("order_id", sa.Integer(), nullable=False),
            sa.Column("order_no", sa.String(length=64), nullable=False),
            sa.Column("student_id", sa.Integer(), nullable=True),
            sa.Column("customer_id", sa.Integer(), nullable=True),
            sa.Column("student_name_snapshot", sa.String(length=128), nullable=True),
            sa.Column("phone_snapshot", sa.String(length=32), nullable=True),
            sa.Column("product_id", sa.Integer(), nullable=True),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("order_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("channel_id", sa.Integer(), nullable=True),
            sa.Column("channel_name_snapshot", sa.String(length=128), nullable=True),
            sa.Column("channel_type_snapshot", sa.String(length=32), nullable=True),
            sa.Column("channel_base_price_snapshot", sa.Numeric(18, 2), nullable=True),
            sa.Column("default_rebate_amount", sa.Numeric(18, 2), nullable=True),
            sa.Column("rebate_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("amount_modified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("amount_remark", sa.Text(), nullable=True),
            sa.Column("invoice_files", sa.JSON(), nullable=True),
            sa.Column("transfer_screenshot_files", sa.JSON(), nullable=True),
            sa.Column("validation_status", sa.String(length=32), nullable=False, server_default="PENDING"),
            sa.Column("validation_message", sa.Text(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["application_id"], ["finance_rebate_applications.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
            sa.ForeignKeyConstraint(["channel_id"], ["system_order_channels.id"]),
        )

    if not sa.inspect(connection).has_table("system_order_channels"):
        op.create_table(
            "system_order_channels",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("channel_code", sa.String(length=64), nullable=False),
            sa.Column("channel_name", sa.String(length=128), nullable=False),
            sa.Column("channel_type", sa.String(length=32), nullable=False, server_default="NORMAL"),
            sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.UniqueConstraint("channel_code", name="uq_system_order_channels_channel_code"),
        )

    if not sa.inspect(connection).has_table("system_order_channel_product_prices"):
        op.create_table(
            "system_order_channel_product_prices",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("channel_id", sa.Integer(), nullable=False),
            sa.Column("product_id", sa.Integer(), nullable=False),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=False),
            sa.Column("base_price", sa.Numeric(18, 2), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["channel_id"], ["system_order_channels.id"]),
            sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
            sa.UniqueConstraint("channel_id", "product_id", name="uq_system_order_channel_product_prices_channel_product"),
        )

    if not sa.inspect(connection).has_table("finance_appraisal_fee_applications"):
        op.create_table(
            "finance_appraisal_fee_applications",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("application_no", sa.String(length=64), nullable=False),
            sa.Column("fee_type", sa.String(length=32), nullable=True),
            sa.Column("student_id", sa.Integer(), nullable=True),
            sa.Column("student_name", sa.String(length=64), nullable=True),
            sa.Column("student_phone", sa.String(length=32), nullable=True),
            sa.Column("order_id", sa.Integer(), nullable=True),
            sa.Column("order_no", sa.String(length=64), nullable=True),
            sa.Column("refund_biz_type", sa.String(length=32), nullable=True),
            sa.Column("certificate_id", sa.Integer(), nullable=True),
            sa.Column("certificate_name", sa.String(length=200), nullable=True),
            sa.Column("appraisal_org_id", sa.Integer(), nullable=True),
            sa.Column("appraisal_org_name", sa.String(length=200), nullable=True),
            sa.Column("payee_type", sa.String(length=32), nullable=True),
            sa.Column("payee_id", sa.Integer(), nullable=True),
            sa.Column("payee_name", sa.String(length=200), nullable=True),
            sa.Column("payee_account_snapshot", sa.JSON(), nullable=True),
            sa.Column("fee_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("apply_reason", sa.Text(), nullable=True),
            sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("payment_status", sa.String(length=32), nullable=False, server_default="PENDING_PAYMENT"),
            sa.Column("approval_instance_id", sa.Integer(), nullable=True),
            sa.Column("fund_ledger_id", sa.Integer(), nullable=True),
            sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("processor_id", sa.Integer(), nullable=True),
            sa.Column("failure_reason", sa.Text(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"]),
            sa.ForeignKeyConstraint(["approval_instance_id"], ["approval_instances.id"]),
            sa.ForeignKeyConstraint(["fund_ledger_id"], ["finance_fund_ledgers.id"]),
            sa.UniqueConstraint("application_no", name="uq_finance_appraisal_fee_applications_no"),
        )

    apply_model_comments(Base.metadata)
    if connection.dialect.name == "postgresql":
        inspector = sa.inspect(connection)
        for table_name in (
            "finance_fund_ledgers",
            "finance_receivables",
            "finance_refund_applications",
            "finance_rebate_applications",
            "finance_rebate_application_items",
            "finance_appraisal_fee_applications",
            "system_order_channels",
            "system_order_channel_product_prices",
        ):
            table = Base.metadata.tables[table_name]
            if table.comment:
                quoted_table = connection.dialect.identifier_preparer.quote(table_name)
                connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
            if not inspector.has_table(table_name, schema="public"):
                continue
            existing_columns = {column["name"] for column in inspector.get_columns(table_name, schema="public")}
            for column in table.columns:
                if column.name in existing_columns and column.comment:
                    quoted_table = connection.dialect.identifier_preparer.quote(table_name)
                    quoted_column = connection.dialect.identifier_preparer.quote(column.name)
                    connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")

    _seed_permissions(connection)
    _seed_system_order_channel(connection)
    _seed_finance_rebate_approval_definition(connection)


def downgrade() -> None:
    connection = op.get_bind()
    for code, *_ in PERMISSIONS:
        connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = TRUE, status = 'DISABLED', updated_by = 1 WHERE code = :code"), {"code": code})
    for table_name in (
        "finance_appraisal_fee_applications",
        "finance_rebate_application_items",
        "finance_rebate_applications",
        "finance_receivables",
        "finance_fund_ledgers",
        "system_order_channel_product_prices",
        "system_order_channels",
    ):
        if sa.inspect(connection).has_table(table_name):
            op.drop_table(table_name)
    if connection.dialect.name == "postgresql" and sa.inspect(connection).has_table("finance_refund_applications"):
        op.rename_table("finance_refund_applications", "c_order_refund_applications")
