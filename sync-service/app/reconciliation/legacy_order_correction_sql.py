from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation


ORDER_TYPE_LABELS = {
    "FREE_SERVICE": "免费服务",
    "SERVICE_FIRST": "先服务后收费",
}
APPRAISAL_FEE_AMOUNT = Decimal("295.00")


@dataclass(frozen=True)
class LegacyOrderCorrectionSqlOptions:
    """Options used to generate legacy order correction SQL."""

    order_no: str
    order_type: str
    operator_id: int = 1
    reason: str | None = None
    deal_amount: Decimal | str | int | float | None = None
    include_appraisal_fee: bool = True


def generate_legacy_order_correction_sql(options: LegacyOrderCorrectionSqlOptions) -> str:
    """Generate PostgreSQL SQL for correcting one migrated legacy order."""
    order_no = _normalize_order_no(options.order_no)
    order_type = _normalize_order_type(options.order_type)
    operator_id = int(options.operator_id)
    reason = _normalize_reason(options.reason, order_type)
    deal_amount = _normalize_amount(options.deal_amount)
    include_appraisal_fee = bool(options.include_appraisal_fee)
    if order_type == "FREE_SERVICE":
        return _free_service_sql(order_no=order_no, operator_id=operator_id, reason=reason)
    if order_type == "SERVICE_FIRST":
        return _service_first_sql(
            order_no=order_no,
            operator_id=operator_id,
            reason=reason,
            deal_amount=deal_amount,
            include_appraisal_fee=include_appraisal_fee,
        )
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


def _normalize_amount(value: Decimal | str | int | float | None) -> Decimal | None:
    """Return a normalized positive money amount, or None when not provided."""
    if value is None or value == "":
        return None
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"成交金额格式不正确：{value}") from exc
    if amount <= 0:
        raise ValueError("成交金额必须大于 0")
    return amount


def _sql_literal(value: str) -> str:
    """Return a safe PostgreSQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def _sql_decimal(value: Decimal | None) -> str:
    """Return a PostgreSQL numeric literal."""
    if value is None:
        return "NULL::NUMERIC(18, 2)"
    return f"{value:.2f}::NUMERIC(18, 2)"


def _sql_bool(value: bool) -> str:
    """Return a PostgreSQL boolean literal."""
    return "TRUE" if value else "FALSE"


def _sql_header(
    order_no: str,
    order_type: str,
    reason: str,
    *,
    deal_amount: Decimal | None = None,
    include_appraisal_fee: bool | None = None,
) -> str:
    """Return the common SQL file header."""
    deal_amount_line = f"-- 成交金额：{deal_amount:.2f}\n" if deal_amount is not None else ""
    appraisal_line = (
        f"-- 生成鉴定费明细：{'是' if include_appraisal_fee else '否'}\n"
        if include_appraisal_fee is not None
        else ""
    )
    fee_item_line = (
        f"-- 默认费用项：培训费；鉴定费金额默认 {APPRAISAL_FEE_AMOUNT:.2f} 元，可通过参数关闭鉴定费明细\n"
        if order_type == "SERVICE_FIRST"
        else "-- 默认费用项：免费服务会关闭本工具生成的默认纠正费用项明细\n"
    )
    return f"""-- 旧系统迁移订单状态纠正 SQL
-- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}
-- 订单号：{order_no}
-- 订单类型：{ORDER_TYPE_LABELS[order_type]} ({order_type})
{deal_amount_line}{appraisal_line}{fee_item_line}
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
    revenue_amount = 0,
    commission_base_amount = 0,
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

UPDATE c_order_fee_items fi
SET is_deleted = TRUE,
    updated_by = {operator_id},
    updated_at = NOW(),
    remark = CONCAT_WS('；', NULLIF(fi.remark, ''), '旧系统迁移订单纠正为免费服务，关闭默认纠正费用项明细')
FROM tmp_legacy_order_correction_target target
WHERE fi.order_id = target.id
  AND COALESCE(fi.is_deleted, FALSE) = FALSE
  AND fi.component_code IN (
      'LEGACYCORRECTCOURSE' || target.id::TEXT,
      'LEGACYCORRECTAPPRAISAL' || target.id::TEXT
  );

SELECT
    co.id,
    co.order_no,
    co.amount,
    co.paid_amount,
    co.revenue_amount,
    co.commission_base_amount,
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


def _service_first_sql(
    *,
    order_no: str,
    operator_id: int,
    reason: str,
    deal_amount: Decimal | None,
    include_appraisal_fee: bool,
) -> str:
    """Generate SQL that marks one migrated order as approved service-first."""
    order_no_literal = _sql_literal(order_no)
    reason_literal = _sql_literal(reason)
    deal_amount_literal = _sql_decimal(deal_amount)
    include_appraisal_fee_literal = _sql_bool(include_appraisal_fee)
    appraisal_fee_literal = _sql_decimal(APPRAISAL_FEE_AMOUNT)
    return (
        _sql_header(
            order_no,
            "SERVICE_FIRST",
            reason,
            deal_amount=deal_amount,
            include_appraisal_fee=include_appraisal_fee,
        )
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

    SELECT COALESCE({deal_amount_literal}, COALESCE(amount, 0)), COALESCE(paid_amount, 0)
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
SET amount = COALESCE({deal_amount_literal}, COALESCE(co.amount, 0)),
    receivable_amount = COALESCE({deal_amount_literal}, COALESCE(co.amount, 0)),
    unpaid_amount = GREATEST(COALESCE({deal_amount_literal}, COALESCE(co.amount, 0)) - COALESCE(co.paid_amount, 0), 0),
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

UPDATE c_order_fee_items fi
SET is_deleted = TRUE,
    updated_by = {operator_id},
    updated_at = NOW(),
    remark = CONCAT_WS('；', NULLIF(fi.remark, ''), '旧系统迁移订单纠正生成费用项明细，关闭历史回填默认培训费')
FROM tmp_legacy_order_correction_target target
WHERE fi.order_id = target.id
  AND COALESCE(fi.is_deleted, FALSE) = FALSE
  AND fi.component_code LIKE 'OF%'
  AND fi.component_type = 'COURSE_FEE'
  AND fi.component_name = '培训费'
  AND fi.snapshot_json ->> 'source' = 'historicalBackfill';

WITH target AS (
    SELECT
        co.id AS order_id,
        co.product_id,
        co.owner_id,
        COALESCE(co.amount, 0) AS deal_amount,
        COALESCE(co.paid_amount, 0) AS paid_amount
    FROM c_orders co
    JOIN tmp_legacy_order_correction_target t ON t.id = co.id
),
amounts AS (
    SELECT
        target.*,
        CASE
            WHEN {include_appraisal_fee_literal} THEN LEAST({appraisal_fee_literal}, target.deal_amount)
            ELSE 0::NUMERIC(18, 2)
        END AS appraisal_amount
    FROM target
),
split_amounts AS (
    SELECT
        amounts.*,
        GREATEST(amounts.deal_amount - amounts.appraisal_amount, 0) AS training_amount
    FROM amounts
),
candidate_fee_items AS (
    SELECT
        order_id,
        product_id,
        owner_id,
        'LEGACYCORRECTCOURSE' || order_id::TEXT AS component_code,
        '培训费' AS component_name,
        'COURSE_FEE' AS component_type,
        training_amount AS amount,
        LEAST(paid_amount, training_amount) AS paid_amount,
        TRUE AS revenue_included,
        TRUE AS commission_included,
        TRUE AS refundable,
        FALSE AS payable_required,
        'NONE' AS payable_type,
        'NONE' AS payable_status,
        1 AS payout_limit,
        JSONB_BUILD_OBJECT(
            'source', 'legacyOrderCorrection',
            'orderType', 'SERVICE_FIRST',
            'componentName', '培训费',
            'dealAmount', deal_amount,
            'includeAppraisalFee', {include_appraisal_fee_literal}
        ) AS snapshot_json
    FROM split_amounts
    WHERE training_amount > 0
    UNION ALL
    SELECT
        order_id,
        product_id,
        owner_id,
        'LEGACYCORRECTAPPRAISAL' || order_id::TEXT AS component_code,
        '鉴定费' AS component_name,
        'APPRAISAL_FEE' AS component_type,
        appraisal_amount AS amount,
        LEAST(GREATEST(paid_amount - training_amount, 0), appraisal_amount) AS paid_amount,
        FALSE AS revenue_included,
        FALSE AS commission_included,
        TRUE AS refundable,
        TRUE AS payable_required,
        'APPRAISAL_FEE' AS payable_type,
        'PENDING' AS payable_status,
        1 AS payout_limit,
        JSONB_BUILD_OBJECT(
            'source', 'legacyOrderCorrection',
            'orderType', 'SERVICE_FIRST',
            'componentName', '鉴定费',
            'dealAmount', deal_amount,
            'defaultAppraisalFeeAmount', {appraisal_fee_literal},
            'includeAppraisalFee', {include_appraisal_fee_literal}
        ) AS snapshot_json
    FROM split_amounts
    WHERE appraisal_amount > 0
),
existing_fee_items AS (
    SELECT DISTINCT ON (fi.component_code)
        fi.id,
        fi.component_code
    FROM c_order_fee_items fi
    JOIN target ON target.order_id = fi.order_id
    WHERE fi.component_code IN (
        'LEGACYCORRECTCOURSE' || target.order_id::TEXT,
        'LEGACYCORRECTAPPRAISAL' || target.order_id::TEXT
    )
    ORDER BY fi.component_code, COALESCE(fi.is_deleted, FALSE), fi.id DESC
),
disabled AS (
    UPDATE c_order_fee_items fi
    SET is_deleted = TRUE,
        updated_by = {operator_id},
        updated_at = NOW(),
        remark = CONCAT_WS('；', NULLIF(fi.remark, ''), '旧系统迁移订单纠正费用项明细重算后关闭')
    FROM target
    WHERE fi.order_id = target.order_id
      AND fi.component_code IN (
          'LEGACYCORRECTCOURSE' || target.order_id::TEXT,
          'LEGACYCORRECTAPPRAISAL' || target.order_id::TEXT
      )
      AND (
          NOT EXISTS (
              SELECT 1
              FROM candidate_fee_items candidate
              WHERE candidate.component_code = fi.component_code
          )
          OR NOT EXISTS (
              SELECT 1
              FROM existing_fee_items existing
              WHERE existing.id = fi.id
          )
      )
    RETURNING fi.id
),
updated AS (
    UPDATE c_order_fee_items fi
    SET product_id = candidate.product_id,
        source_component_id = NULL,
        component_name = candidate.component_name,
        component_type = candidate.component_type,
        amount = candidate.amount,
        paid_amount = candidate.paid_amount,
        refunded_amount = 0,
        revenue_included = candidate.revenue_included,
        commission_included = candidate.commission_included,
        refundable = candidate.refundable,
        payable_required = candidate.payable_required,
        payable_type = candidate.payable_type,
        payable_status = candidate.payable_status,
        payable_biz_type = NULL,
        payable_biz_id = NULL,
        payout_limit = candidate.payout_limit,
        payout_count = 0,
        payout_status = 'NONE',
        last_appraisal_application_id = NULL,
        last_paid_at = NULL,
        payee_type = NULL,
        payee_id = NULL,
        payee_name = NULL,
        payee_snapshot = NULL,
        snapshot_json = candidate.snapshot_json,
        owner_id = candidate.owner_id,
        is_deleted = FALSE,
        updated_by = {operator_id},
        updated_at = NOW(),
        remark = {reason_literal}
    FROM candidate_fee_items candidate
    JOIN existing_fee_items existing ON existing.component_code = candidate.component_code
    WHERE fi.id = existing.id
    RETURNING fi.component_code
)
INSERT INTO c_order_fee_items (
    order_id,
    product_id,
    source_component_id,
    component_code,
    component_name,
    component_type,
    amount,
    paid_amount,
    refunded_amount,
    revenue_included,
    commission_included,
    refundable,
    payable_required,
    payable_type,
    payable_status,
    payout_limit,
    payout_count,
    payout_status,
    owner_id,
    snapshot_json,
    is_deleted,
    created_by,
    updated_by,
    remark,
    created_at,
    updated_at
)
SELECT
    candidate.order_id,
    candidate.product_id,
    NULL,
    candidate.component_code,
    candidate.component_name,
    candidate.component_type,
    candidate.amount,
    candidate.paid_amount,
    0,
    candidate.revenue_included,
    candidate.commission_included,
    candidate.refundable,
    candidate.payable_required,
    candidate.payable_type,
    candidate.payable_status,
    candidate.payout_limit,
    0,
    'NONE',
    candidate.owner_id,
    candidate.snapshot_json,
    FALSE,
    {operator_id},
    {operator_id},
    {reason_literal},
    NOW(),
    NOW()
FROM candidate_fee_items candidate
WHERE NOT EXISTS (
    SELECT 1
    FROM existing_fee_items existing
    WHERE existing.component_code = candidate.component_code
);

WITH fee_stats AS (
    SELECT
        order_id,
        COALESCE(SUM(CASE WHEN revenue_included THEN amount ELSE 0 END), 0) AS revenue_amount,
        COALESCE(SUM(CASE WHEN commission_included THEN amount ELSE 0 END), 0) AS commission_base_amount
    FROM c_order_fee_items
    WHERE order_id IN (SELECT id FROM tmp_legacy_order_correction_target)
      AND COALESCE(is_deleted, FALSE) = FALSE
    GROUP BY order_id
)
UPDATE c_orders co
SET revenue_amount = COALESCE(fee_stats.revenue_amount, 0),
    commission_base_amount = COALESCE(fee_stats.commission_base_amount, 0),
    updated_by = {operator_id},
    updated_at = NOW()
FROM fee_stats
WHERE co.id = fee_stats.order_id;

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
    co.revenue_amount,
    co.commission_base_amount,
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
    fr.status AS receivable_status,
    COALESCE(
        JSONB_AGG(
            JSONB_BUILD_OBJECT(
                'componentCode', fi.component_code,
                'componentName', fi.component_name,
                'componentType', fi.component_type,
                'amount', fi.amount,
                'paidAmount', fi.paid_amount,
                'payableRequired', fi.payable_required,
                'payableStatus', fi.payable_status
            )
            ORDER BY fi.id
        ) FILTER (WHERE fi.id IS NOT NULL),
        '[]'::JSONB
    ) AS fee_items
FROM c_orders co
JOIN tmp_legacy_order_correction_target target ON target.id = co.id
LEFT JOIN finance_receivables fr
    ON fr.source_table = 'c_orders'
   AND fr.source_id = co.id
   AND COALESCE(fr.is_deleted, FALSE) = FALSE
LEFT JOIN c_order_fee_items fi
    ON fi.order_id = co.id
   AND COALESCE(fi.is_deleted, FALSE) = FALSE
GROUP BY
    co.id,
    co.order_no,
    co.amount,
    co.paid_amount,
    co.revenue_amount,
    co.commission_base_amount,
    co.receivable_amount,
    co.unpaid_amount,
    co.payment_status,
    co.status,
    co.service_first,
    co.service_first_approval_status,
    co.service_first_approved_at,
    fr.receivable_no,
    fr.total_amount,
    fr.received_amount,
    fr.outstanding_amount,
    fr.status;

COMMIT;
"""
    )
