-- 修复历史台账“已考未收”应收已生成，但订单仍为已支付的问题。
-- 影响范围：仅历史台账导入生成的未结清已考未收应收账款，且订单当前仍为 PAID 的订单。
-- 执行前核查：
WITH legacy_receivables AS (
    SELECT
        order_id,
        SUM(outstanding_amount)::numeric(18, 2) AS outstanding_amount,
        COUNT(*) AS receivable_count
    FROM finance_receivables
    WHERE is_deleted = FALSE
      AND COALESCE(outstanding_amount, 0) > 0
      AND remark = '历史台账已考未收应收账款'
      AND source_snapshot ->> 'legacyImportBatchNo' LIKE 'LEGACYPAY%'
    GROUP BY order_id
),
affected AS (
    SELECT
        o.id,
        o.order_no,
        o.amount AS old_amount,
        o.paid_amount,
        o.unpaid_amount AS old_unpaid_amount,
        o.receivable_amount AS old_receivable_amount,
        o.payment_status AS old_payment_status,
        o.status AS old_status,
        r.outstanding_amount,
        (COALESCE(o.paid_amount, 0) + r.outstanding_amount)::numeric(18, 2) AS fixed_amount,
        r.receivable_count
    FROM c_orders o
    JOIN legacy_receivables r ON r.order_id = o.id
    WHERE o.is_deleted = FALSE
      AND o.payment_status = 'PAID'
      AND COALESCE(o.paid_amount, 0) > 0
      AND r.outstanding_amount > 0
)
SELECT *
FROM affected
ORDER BY order_no;

BEGIN;

WITH legacy_receivables AS (
    SELECT
        order_id,
        SUM(outstanding_amount)::numeric(18, 2) AS outstanding_amount
    FROM finance_receivables
    WHERE is_deleted = FALSE
      AND COALESCE(outstanding_amount, 0) > 0
      AND remark = '历史台账已考未收应收账款'
      AND source_snapshot ->> 'legacyImportBatchNo' LIKE 'LEGACYPAY%'
    GROUP BY order_id
),
affected AS (
    SELECT
        o.id,
        o.order_no,
        COALESCE(o.paid_amount, 0)::numeric(18, 2) AS paid_amount,
        r.outstanding_amount,
        (COALESCE(o.paid_amount, 0) + r.outstanding_amount)::numeric(18, 2) AS fixed_amount
    FROM c_orders o
    JOIN legacy_receivables r ON r.order_id = o.id
    WHERE o.is_deleted = FALSE
      AND o.payment_status = 'PAID'
      AND COALESCE(o.paid_amount, 0) > 0
      AND r.outstanding_amount > 0
)
UPDATE c_orders o
SET
    amount = a.fixed_amount,
    unpaid_amount = a.outstanding_amount,
    receivable_amount = a.outstanding_amount,
    payment_status = 'PARTIAL',
    status = 'PARTIAL_PAID',
    service_first = TRUE,
    service_first_approval_status = COALESCE(o.service_first_approval_status, 'APPROVED'),
    service_first_approved_at = COALESCE(o.service_first_approved_at, now()),
    service_first_reason = COALESCE(NULLIF(o.service_first_reason, ''), '历史台账已考未收补录数据修正'),
    updated_by = 1,
    updated_at = now()
FROM affected a
WHERE o.id = a.id;

WITH legacy_receivables AS (
    SELECT
        order_id,
        SUM(outstanding_amount)::numeric(18, 2) AS outstanding_amount
    FROM finance_receivables
    WHERE is_deleted = FALSE
      AND COALESCE(outstanding_amount, 0) > 0
      AND remark = '历史台账已考未收应收账款'
      AND source_snapshot ->> 'legacyImportBatchNo' LIKE 'LEGACYPAY%'
    GROUP BY order_id
),
affected AS (
    SELECT
        o.id,
        COALESCE(o.paid_amount, 0)::numeric(18, 2) AS paid_amount,
        r.outstanding_amount,
        (COALESCE(o.paid_amount, 0) + r.outstanding_amount)::numeric(18, 2) AS fixed_amount
    FROM c_orders o
    JOIN legacy_receivables r ON r.order_id = o.id
    WHERE o.is_deleted = FALSE
      AND o.payment_status = 'PARTIAL'
      AND o.status = 'PARTIAL_PAID'
      AND COALESCE(o.paid_amount, 0) > 0
      AND r.outstanding_amount > 0
)
UPDATE c_order_fee_items item
SET
    amount = a.fixed_amount,
    paid_amount = a.paid_amount,
    snapshot_json = jsonb_set(
        COALESCE(item.snapshot_json, '{}'::json)::jsonb,
        '{target}',
        jsonb_build_object(
            'amount', to_char(a.fixed_amount, 'FM999999999999990.00'),
            'paidAmount', to_char(a.paid_amount, 'FM999999999999990.00'),
            'unpaidAmount', to_char(a.outstanding_amount, 'FM999999999999990.00'),
            'paymentStatus', 'PARTIAL',
            'status', 'PARTIAL_PAID'
        ),
        TRUE
    )::json,
    updated_by = 1,
    updated_at = now()
FROM affected a
WHERE item.order_id = a.id
  AND item.is_deleted = FALSE
  AND item.component_type = 'COURSE_FEE'
  AND item.snapshot_json ->> 'source' = 'legacy_payment_ledger';

COMMIT;

-- 执行后校验：应返回 0。
WITH legacy_receivables AS (
    SELECT order_id, SUM(outstanding_amount)::numeric(18, 2) AS outstanding_amount
    FROM finance_receivables
    WHERE is_deleted = FALSE
      AND COALESCE(outstanding_amount, 0) > 0
      AND remark = '历史台账已考未收应收账款'
      AND source_snapshot ->> 'legacyImportBatchNo' LIKE 'LEGACYPAY%'
    GROUP BY order_id
)
SELECT COUNT(*) AS remaining_paid_orders_with_exam_unpaid_receivable
FROM c_orders o
JOIN legacy_receivables r ON r.order_id = o.id
WHERE o.is_deleted = FALSE
  AND o.payment_status = 'PAID'
  AND r.outstanding_amount > 0;

-- 单号抽查：DD016587 应为 amount=1000、paid_amount=600、unpaid_amount=400、payment_status=PARTIAL、status=PARTIAL_PAID。
SELECT
    o.order_no,
    o.amount,
    o.paid_amount,
    o.unpaid_amount,
    o.receivable_amount,
    o.payment_status,
    o.status,
    o.service_first,
    item.amount AS course_fee_amount,
    item.paid_amount AS course_fee_paid_amount
FROM c_orders o
LEFT JOIN c_order_fee_items item
    ON item.order_id = o.id
   AND item.is_deleted = FALSE
   AND item.component_type = 'COURSE_FEE'
WHERE o.order_no = 'DD016587'
  AND o.is_deleted = FALSE;
