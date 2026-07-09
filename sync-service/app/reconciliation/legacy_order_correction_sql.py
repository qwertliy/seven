from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


ORDER_TYPE_LABELS = {
    "FREE_SERVICE": "免费服务",
    "SERVICE_FIRST": "先服务后收费",
}


@dataclass(frozen=True)
class LegacyOrderCorrectionSqlOptions:
    """Options used to generate legacy order correction SQL."""

    order_no: str
    order_type: str
    operator_id: int = 1
    reason: str | None = None


def generate_legacy_order_correction_sql(options: LegacyOrderCorrectionSqlOptions) -> str:
    """Generate PostgreSQL SQL for correcting one migrated legacy order."""
    order_no = _normalize_order_no(options.order_no)
    order_type = _normalize_order_type(options.order_type)
    operator_id = int(options.operator_id)
    reason = _normalize_reason(options.reason, order_type)
    if order_type == "FREE_SERVICE":
        return _free_service_sql(order_no=order_no, operator_id=operator_id, reason=reason)
    if order_type == "SERVICE_FIRST":
        return _service_first_sql(order_no=order_no, operator_id=operator_id, reason=reason)
    raise ValueError(f"Unsupported order type: {order_type}")


def _normalize_order_no(order_no: str) -> str:
    """Return a validated order number."""
    normalized = str(order_no or "").strip()
    if not normalized:
        raise ValueError("订单号不能为空")
    return normalized


def _normalize_order_type(order_type: str) -> str:
    """Return the canonical correction order type."""
    normalized = str(order_type or "").strip().upper().replace("-", "_")
    aliases = {
        "FREE": "FREE_SERVICE",
        "FREE_SERVICE": "FREE_SERVICE",
        "MIANFEI": "FREE_SERVICE",
        "免费服务": "FREE_SERVICE",
        "SERVICE_FIRST": "SERVICE_FIRST",
        "SERVICEFIRST": "SERVICE_FIRST",
        "先服务后收费": "SERVICE_FIRST",
    }
    if normalized not in aliases:
        supported = ", ".join(sorted(ORDER_TYPE_LABELS))
        raise ValueError(f"订单类型不支持：{order_type}，可选：{supported}")
    return aliases[normalized]


def _normalize_reason(reason: str | None, order_type: str) -> str:
    """Return a readable correction reason for remarks and snapshots."""
    normalized = str(reason or "").strip()
    if normalized:
        return normalized
    return f"旧系统迁移订单状态纠正：{ORDER_TYPE_LABELS[order_type]}"


def _sql_literal(value: str) -> str:
    """Return a safe PostgreSQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def _sql_header(order_no: str, order_type: str, reason: str) -> str:
    """Return the common SQL file header."""
    return f"""-- 旧系统迁移订单状态纠正 SQL
-- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}
-- 订单号：{order_no}
-- 订单类型：{ORDER_TYPE_LABELS[order_type]} ({order_type})
-- 修正原因：{reason}
-- 执行方式：psql -v ON_ERROR_STOP=1 -f <this.sql>
"""


def _free_service_sql(*, order_no: str, operator_id: int, reason: str) -> str:
    """Generate SQL that marks one migrated order as an approved free-service order."""
    order_no_literal = _sql_literal(order_no)
    reason_literal = _sql_literal(reason)
    return (
        _sql_header(order_no, "FREE_SERVICE", reason)
        + f"""
BEGIN;
SET LOCAL client_min_messages = warning;

CREATE TEMP TABLE tmp_legacy_order_correction_target AS
SELECT *
FROM c_orders
WHERE order_no = {order_no_literal}
  AND COALESCE(is_deleted, FALSE) = FALSE
FOR UPDATE;

DO $$
DECLARE
    target_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO target_count FROM tmp_legacy_order_correction_target;
    IF target_count = 0 THEN
        RAISE EXCEPTION '订单不存在或已删除：%', {order_no_literal};
    END IF;
    IF target_count > 1 THEN
        RAISE EXCEPTION '订单号匹配到多条订单：%', {order_no_literal};
    END IF;
END $$;

UPDATE c_payment_orders po
SET status = 'CLOSED',
    closed_at = COALESCE(po.closed_at, NOW()),
    updated_by = {operator_id},
    updated_at = NOW(),
    remark = CONCAT_WS('；', NULLIF(po.remark, ''), '旧系统迁移订单纠正为免费服务，关闭待支付单')
FROM tmp_legacy_order_correction_target o
WHERE po.order_id = o.id
  AND po.status IN ('INIT', 'QR_CREATED', 'WAIT_PAY');

UPDATE finance_receivables fr
SET is_deleted = TRUE,
    closed_at = COALESCE(fr.closed_at, NOW()),
    close_reason = {reason_literal},
    updated_by = {operator_id},
    updated_at = NOW()
FROM tmp_legacy_order_correction_target o
WHERE fr.source_table = 'c_orders'
  AND fr.source_id = o.id
  AND COALESCE(fr.is_deleted, FALSE) = FALSE;

UPDATE c_orders co
SET amount = 0,
    paid_amount = 0,
    receivable_amount = 0,
    unpaid_amount = 0,
    payment_status = 'FREE_SERVICE',
    status = 'FREE_SERVICE',
    deal_pay_method = 'FREE_SERVICE',
    free_service_approval_status = 'APPROVED',
    free_service_approval_instance_id = NULL,
    service_first = FALSE,
    service_first_approval_status = NULL,
    service_first_approval_instance_id = NULL,
    service_first_approved_at = NULL,
    service_first_reason = NULL,
    expire_at = NULL,
    updated_by = {operator_id},
    updated_at = NOW(),
    remark = CONCAT_WS('；', NULLIF(co.remark, ''), {reason_literal})
FROM tmp_legacy_order_correction_target target
WHERE co.id = target.id;

SELECT
    co.id,
    co.order_no,
    co.amount,
    co.paid_amount,
    co.receivable_amount,
    co.unpaid_amount,
    co.payment_status,
    co.status,
    co.free_service_approval_status,
    co.service_first,
    co.service_first_approval_status
FROM c_orders co
JOIN tmp_legacy_order_correction_target target ON target.id = co.id;

COMMIT;
"""
    )


def _service_first_sql(*, order_no: str, operator_id: int, reason: str) -> str:
    """Generate SQL that marks one migrated order as approved service-first."""
    order_no_literal = _sql_literal(order_no)
    reason_literal = _sql_literal(reason)
    return (
        _sql_header(order_no, "SERVICE_FIRST", reason)
        + f"""
BEGIN;
SET LOCAL client_min_messages = warning;

CREATE TEMP TABLE tmp_legacy_order_correction_target AS
SELECT *
FROM c_orders
WHERE order_no = {order_no_literal}
  AND COALESCE(is_deleted, FALSE) = FALSE
FOR UPDATE;

DO $$
DECLARE
    target_count INTEGER;
    target_amount NUMERIC(18, 2);
    target_paid_amount NUMERIC(18, 2);
BEGIN
    SELECT COUNT(*) INTO target_count FROM tmp_legacy_order_correction_target;
    IF target_count = 0 THEN
        RAISE EXCEPTION '订单不存在或已删除：%', {order_no_literal};
    END IF;
    IF target_count > 1 THEN
        RAISE EXCEPTION '订单号匹配到多条订单：%', {order_no_literal};
    END IF;

    SELECT COALESCE(amount, 0), COALESCE(paid_amount, 0)
    INTO target_amount, target_paid_amount
    FROM tmp_legacy_order_correction_target
    LIMIT 1;
    IF target_amount <= 0 THEN
        RAISE EXCEPTION '先服务后收费订单金额必须大于 0，当前订单 % 金额为 %', {order_no_literal}, target_amount;
    END IF;
    IF target_paid_amount >= target_amount THEN
        RAISE EXCEPTION '当前订单 % 已收金额已覆盖订单金额，不应纠正为先服务后收费', {order_no_literal};
    END IF;
END $$;

UPDATE c_payment_orders po
SET status = 'CLOSED',
    closed_at = COALESCE(po.closed_at, NOW()),
    updated_by = {operator_id},
    updated_at = NOW(),
    remark = CONCAT_WS('；', NULLIF(po.remark, ''), '旧系统迁移订单纠正为先服务后收费，关闭待支付单')
FROM tmp_legacy_order_correction_target o
WHERE po.order_id = o.id
  AND po.status IN ('INIT', 'QR_CREATED', 'WAIT_PAY');

UPDATE c_orders co
SET receivable_amount = co.amount,
    unpaid_amount = GREATEST(COALESCE(co.amount, 0) - COALESCE(co.paid_amount, 0), 0),
    payment_status = CASE
        WHEN COALESCE(co.paid_amount, 0) <= 0 THEN 'UNPAID'
        ELSE 'PARTIAL'
    END,
    status = 'EFFECTIVE_PENDING_PAYMENT',
    service_first = TRUE,
    service_first_approval_status = 'APPROVED',
    service_first_approval_instance_id = NULL,
    service_first_approved_at = NOW(),
    service_first_reason = {reason_literal},
    free_service_approval_status = NULL,
    free_service_approval_instance_id = NULL,
    expire_at = NULL,
    updated_by = {operator_id},
    updated_at = NOW(),
    remark = CONCAT_WS('；', NULLIF(co.remark, ''), {reason_literal})
FROM tmp_legacy_order_correction_target target
WHERE co.id = target.id;

WITH target AS (
    SELECT co.*
    FROM c_orders co
    JOIN tmp_legacy_order_correction_target t ON t.id = co.id
),
payload AS (
    SELECT
        target.id AS order_id,
        'FR' || TO_CHAR(NOW(), 'YYYYMMDD') ||
        LPAD(
            (
                COALESCE(
                    (
                        SELECT MAX(CAST(RIGHT(receivable_no, 4) AS INTEGER))
                        FROM finance_receivables
                        WHERE receivable_no LIKE 'FR' || TO_CHAR(NOW(), 'YYYYMMDD') || '____'
                          AND RIGHT(receivable_no, 4) ~ '^[0-9]{{4}}$'
                    ),
                    0
                ) + 1
            )::TEXT,
            4,
            '0'
        ) AS receivable_no,
        target.order_no,
        target.customer_name,
        target.phone,
        target.product_name,
        target.amount,
        COALESCE(target.paid_amount, 0) AS paid_amount,
        GREATEST(COALESCE(target.amount, 0) - COALESCE(target.paid_amount, 0), 0) AS outstanding_amount,
        target.student_id,
        target.customer_id,
        target.owner_id,
        target.deal_pay_method,
        target.service_first_reason
    FROM target
)
INSERT INTO finance_receivables (
    receivable_no,
    receivable_type,
    source_table,
    source_id,
    source_no,
    payer_type,
    payer_id,
    payer_name,
    student_id,
    customer_id,
    order_id,
    total_amount,
    received_amount,
    outstanding_amount,
    status,
    owner_id,
    source_snapshot,
    payment_method,
    approval_instance_id,
    is_deleted,
    created_by,
    updated_by,
    remark,
    created_at,
    updated_at
)
SELECT
    payload.receivable_no,
    'C_ORDER',
    'c_orders',
    payload.order_id,
    payload.order_no,
    CASE WHEN payload.student_id IS NULL THEN 'CUSTOMER' ELSE 'STUDENT' END,
    COALESCE(payload.student_id, payload.customer_id),
    payload.customer_name,
    payload.student_id,
    payload.customer_id,
    payload.order_id,
    payload.amount,
    payload.paid_amount,
    payload.outstanding_amount,
    CASE
        WHEN payload.outstanding_amount <= 0 THEN 'RECEIVED'
        WHEN payload.paid_amount > 0 THEN 'PARTIAL_RECEIVED'
        ELSE 'PENDING'
    END,
    payload.owner_id,
    JSONB_BUILD_OBJECT(
        'orderNo', payload.order_no,
        'studentName', payload.customer_name,
        'phone', payload.phone,
        'productName', payload.product_name,
        'amount', payload.amount,
        'paidAmount', payload.paid_amount,
        'dealPayMethod', payload.deal_pay_method,
        'serviceFirstApprovalInstanceId', NULL,
        'serviceFirstReason', payload.service_first_reason
    ),
    payload.deal_pay_method,
    NULL,
    FALSE,
    {operator_id},
    {operator_id},
    payload.service_first_reason,
    NOW(),
    NOW()
FROM payload
WHERE NOT EXISTS (
    SELECT 1
    FROM finance_receivables fr
    WHERE fr.source_table = 'c_orders'
      AND fr.source_id = payload.order_id
      AND COALESCE(fr.is_deleted, FALSE) = FALSE
);

UPDATE finance_receivables fr
SET source_no = payload.order_no,
    payer_type = CASE WHEN payload.student_id IS NULL THEN 'CUSTOMER' ELSE 'STUDENT' END,
    payer_id = COALESCE(payload.student_id, payload.customer_id),
    payer_name = payload.customer_name,
    student_id = payload.student_id,
    customer_id = payload.customer_id,
    order_id = payload.order_id,
    total_amount = payload.amount,
    received_amount = payload.paid_amount,
    outstanding_amount = payload.outstanding_amount,
    status = CASE
        WHEN payload.outstanding_amount <= 0 THEN 'RECEIVED'
        WHEN payload.paid_amount > 0 THEN 'PARTIAL_RECEIVED'
        ELSE 'PENDING'
    END,
    owner_id = payload.owner_id,
    source_snapshot = JSONB_BUILD_OBJECT(
        'orderNo', payload.order_no,
        'studentName', payload.customer_name,
        'phone', payload.phone,
        'productName', payload.product_name,
        'amount', payload.amount,
        'paidAmount', payload.paid_amount,
        'dealPayMethod', payload.deal_pay_method,
        'serviceFirstApprovalInstanceId', NULL,
        'serviceFirstReason', payload.service_first_reason
    ),
    payment_method = payload.deal_pay_method,
    approval_instance_id = NULL,
    updated_by = {operator_id},
    updated_at = NOW(),
    remark = payload.service_first_reason
FROM (
    SELECT
        co.id AS order_id,
        co.order_no,
        co.customer_name,
        co.phone,
        co.product_name,
        co.amount,
        COALESCE(co.paid_amount, 0) AS paid_amount,
        GREATEST(COALESCE(co.amount, 0) - COALESCE(co.paid_amount, 0), 0) AS outstanding_amount,
        co.student_id,
        co.customer_id,
        co.owner_id,
        co.deal_pay_method,
        co.service_first_reason
    FROM c_orders co
    JOIN tmp_legacy_order_correction_target target ON target.id = co.id
) payload
WHERE fr.source_table = 'c_orders'
  AND fr.source_id = payload.order_id
  AND COALESCE(fr.is_deleted, FALSE) = FALSE;

SELECT
    co.id,
    co.order_no,
    co.amount,
    co.paid_amount,
    co.receivable_amount,
    co.unpaid_amount,
    co.payment_status,
    co.status,
    co.service_first,
    co.service_first_approval_status,
    co.service_first_approved_at,
    fr.receivable_no,
    fr.total_amount AS receivable_total_amount,
    fr.received_amount AS receivable_received_amount,
    fr.outstanding_amount AS receivable_outstanding_amount,
    fr.status AS receivable_status
FROM c_orders co
JOIN tmp_legacy_order_correction_target target ON target.id = co.id
LEFT JOIN finance_receivables fr
    ON fr.source_table = 'c_orders'
   AND fr.source_id = co.id
   AND COALESCE(fr.is_deleted, FALSE) = FALSE;

COMMIT;
"""
    )
