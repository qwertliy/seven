-- 生产数据修复：根据到账账户补齐 C 端老订单支付方式和支付主体
--
-- 场景：
--   历史 C 端订单已有到账账户 receipt_account_id，但 deal_pay_method 为空且 payment_business_subject_id 为空，
--   导致后续订单、流水、审批和财务展示缺失支付上下文。
--
-- 修复范围：
--   1. c_orders.is_deleted = false
--   2. c_orders.receipt_account_id IS NOT NULL
--   3. c_orders.deal_pay_method 为空字符串或 NULL
--   4. c_orders.payment_business_subject_id IS NULL
--
-- 到账账户 account_type 映射：
--   SCAN_PAY / SCAN / QR / QRCODE -> c_orders.deal_pay_method = 'SCAN_PAY'，中文含义“扫码支付”
--   ONLINE                         -> c_orders.deal_pay_method = 'ONLINE'，中文含义“在线支付”
--   BANK_TRANSFER / BANK / 空值     -> c_orders.deal_pay_method = 'BANK_TRANSFER'，中文含义“对公转账”
--
-- 执行建议：
--   1. 生产执行前先备份 c_orders、system_logs 或确认具备时间点恢复能力。
--   2. 在同一个 psql 会话中执行本 SQL。脚本会输出候选、可修复、跳过明细。
--   3. 如存在跳过记录，脚本会在 UPDATE 前抛错并回滚，需先处理跳过原因后再执行。
--   4. 执行后保留临时表用于本会话校验，退出会话后临时表自动清理。

BEGIN;

DROP TABLE IF EXISTS tmp_payment_context_params;
DROP TABLE IF EXISTS tmp_payment_context_candidates;
DROP TABLE IF EXISTS tmp_payment_context_targets;
DROP TABLE IF EXISTS tmp_payment_context_fixable;
DROP TABLE IF EXISTS tmp_payment_context_skipped;
DROP TABLE IF EXISTS tmp_payment_context_updated;

CREATE TEMP TABLE tmp_payment_context_params AS
SELECT
    ('BACKFILL_C_ORDER_PAYMENT_CONTEXT_' || to_char(clock_timestamp(), 'YYYYMMDDHH24MISSMS'))::varchar(96) AS batch_no,
    NULL::integer AS operator_id,
    '生产 SQL 修复'::varchar(64) AS operator_name,
    clock_timestamp() AS executed_at;

CREATE TEMP TABLE tmp_payment_context_candidates AS
SELECT
    o.id AS order_id,
    o.order_no,
    o.customer_id,
    o.customer_name,
    o.phone,
    o.amount,
    o.deal_pay_method AS old_deal_pay_method,
    o.payment_business_subject_id AS old_payment_business_subject_id,
    o.payment_business_subject_name AS old_payment_business_subject_name,
    o.payment_business_subject_snapshot AS old_payment_business_subject_snapshot,
    o.receipt_account_id,
    o.receipt_account_snapshot AS old_receipt_account_snapshot,
    o.legacy_payload AS old_legacy_payload,
    o.updated_by AS old_updated_by,
    o.updated_at AS old_updated_at
FROM c_orders o
WHERE o.is_deleted = false
  AND o.receipt_account_id IS NOT NULL
  AND NULLIF(btrim(COALESCE(o.deal_pay_method, '')), '') IS NULL
  AND o.payment_business_subject_id IS NULL;

CREATE TEMP TABLE tmp_payment_context_targets AS
SELECT
    c.*,
    ra.id AS account_id,
    ra.account_name,
    ra.bank_name,
    ra.account_no,
    ra.account_no_masked,
    ra.account_type AS raw_account_type,
    upper(NULLIF(btrim(COALESCE(ra.account_type, '')), '')) AS normalized_account_type,
    ra.business_subject_id AS account_business_subject_id,
    ra.business_subject_name AS account_business_subject_name,
    ra.business_subject_snapshot AS account_business_subject_snapshot,
    bs.id AS subject_id,
    bs.subject_code,
    bs.subject_name,
    bs.short_name,
    bs.seller_tax_no,
    bs.default_tax_rate,
    bs.goods_code,
    bs.normal_invoice_type_code,
    bs.special_invoice_type_code,
    bs.seller_address,
    bs.seller_phone,
    bs.seller_bank_name,
    bs.seller_bank_account,
    bs.status AS subject_status,
    bs.is_deleted AS subject_is_deleted,
    CASE
        WHEN upper(NULLIF(btrim(COALESCE(ra.account_type, '')), '')) IN ('SCAN_PAY', 'SCAN', 'QR', 'QRCODE') THEN 'SCAN_PAY'
        WHEN upper(NULLIF(btrim(COALESCE(ra.account_type, '')), '')) = 'ONLINE' THEN 'ONLINE'
        WHEN upper(NULLIF(btrim(COALESCE(ra.account_type, '')), '')) IN ('BANK_TRANSFER', 'BANK') THEN 'BANK_TRANSFER'
        WHEN NULLIF(btrim(COALESCE(ra.account_type, '')), '') IS NULL THEN 'BANK_TRANSFER'
        ELSE NULL
    END AS new_deal_pay_method,
    CASE
        WHEN upper(NULLIF(btrim(COALESCE(ra.account_type, '')), '')) IN ('SCAN_PAY', 'SCAN', 'QR', 'QRCODE') THEN '扫码支付'
        WHEN upper(NULLIF(btrim(COALESCE(ra.account_type, '')), '')) = 'ONLINE' THEN '在线支付'
        WHEN upper(NULLIF(btrim(COALESCE(ra.account_type, '')), '')) IN ('BANK_TRANSFER', 'BANK') THEN '对公转账'
        WHEN NULLIF(btrim(COALESCE(ra.account_type, '')), '') IS NULL THEN '对公转账'
        ELSE NULL
    END AS new_deal_pay_method_label,
    ra.business_subject_id AS new_payment_business_subject_id,
    COALESCE(
        NULLIF(btrim(ra.business_subject_name), ''),
        bs.subject_name,
        NULLIF(btrim(ra.business_subject_snapshot::jsonb ->> 'subjectName'), '')
    ) AS new_payment_business_subject_name,
    CASE
        WHEN bs.id IS NOT NULL THEN jsonb_strip_nulls(jsonb_build_object(
            'id', bs.id,
            'subjectCode', bs.subject_code,
            'subjectName', bs.subject_name,
            'shortName', bs.short_name,
            'sellerTaxNo', bs.seller_tax_no,
            'defaultTaxRate', COALESCE(bs.default_tax_rate, 0)::float,
            'goodsCode', bs.goods_code,
            'normalInvoiceTypeCode', bs.normal_invoice_type_code,
            'specialInvoiceTypeCode', bs.special_invoice_type_code,
            'sellerAddress', bs.seller_address,
            'sellerPhone', bs.seller_phone,
            'sellerBankName', bs.seller_bank_name,
            'sellerBankAccount', bs.seller_bank_account
        ))
        WHEN ra.business_subject_snapshot IS NOT NULL
             AND ra.business_subject_snapshot::text NOT IN ('null', '{}') THEN ra.business_subject_snapshot::jsonb
        ELSE NULL
    END AS new_payment_business_subject_snapshot,
    jsonb_strip_nulls(jsonb_build_object(
        'id', ra.id,
        'accountName', ra.account_name,
        'bankName', ra.bank_name,
        'accountNoMasked',
            CASE
                WHEN NULLIF(btrim(ra.account_no_masked), '') IS NOT NULL THEN ra.account_no_masked
                WHEN NULLIF(btrim(ra.account_no), '') IS NULL THEN NULL
                WHEN length(btrim(ra.account_no)) <= 2 THEN repeat('*', length(btrim(ra.account_no)))
                WHEN length(btrim(ra.account_no)) <= 8 THEN
                    left(btrim(ra.account_no), 1)
                        || repeat('*', greatest(length(btrim(ra.account_no)) - 2, 0))
                        || right(btrim(ra.account_no), 1)
                ELSE
                    left(btrim(ra.account_no), 4)
                        || repeat('*', greatest(length(btrim(ra.account_no)) - 8, 0))
                        || right(btrim(ra.account_no), 4)
            END,
        'accountType', ra.account_type,
        'businessSubjectId', ra.business_subject_id,
        'businessSubjectName', COALESCE(
            NULLIF(btrim(ra.business_subject_name), ''),
            bs.subject_name,
            NULLIF(btrim(ra.business_subject_snapshot::jsonb ->> 'subjectName'), '')
        ),
        'businessSubjectSnapshot',
            CASE
                WHEN bs.id IS NOT NULL THEN jsonb_strip_nulls(jsonb_build_object(
                    'id', bs.id,
                    'subjectCode', bs.subject_code,
                    'subjectName', bs.subject_name,
                    'shortName', bs.short_name,
                    'sellerTaxNo', bs.seller_tax_no,
                    'defaultTaxRate', COALESCE(bs.default_tax_rate, 0)::float,
                    'goodsCode', bs.goods_code,
                    'normalInvoiceTypeCode', bs.normal_invoice_type_code,
                    'specialInvoiceTypeCode', bs.special_invoice_type_code,
                    'sellerAddress', bs.seller_address,
                    'sellerPhone', bs.seller_phone,
                    'sellerBankName', bs.seller_bank_name,
                    'sellerBankAccount', bs.seller_bank_account
                ))
                WHEN ra.business_subject_snapshot IS NOT NULL
                     AND ra.business_subject_snapshot::text NOT IN ('null', '{}') THEN ra.business_subject_snapshot::jsonb
                ELSE NULL
            END
    )) AS new_receipt_account_snapshot
FROM tmp_payment_context_candidates c
LEFT JOIN system_receipt_accounts ra
    ON ra.id = c.receipt_account_id
   AND ra.is_deleted = false
LEFT JOIN system_business_subjects bs
    ON bs.id = ra.business_subject_id
   AND bs.is_deleted = false;

CREATE TEMP TABLE tmp_payment_context_fixable AS
SELECT *
FROM tmp_payment_context_targets
WHERE account_id IS NOT NULL
  AND new_deal_pay_method IS NOT NULL
  AND new_payment_business_subject_id IS NOT NULL
  AND new_payment_business_subject_name IS NOT NULL
  AND new_payment_business_subject_snapshot IS NOT NULL;

CREATE TEMP TABLE tmp_payment_context_skipped AS
SELECT
    t.order_id,
    t.order_no,
    t.receipt_account_id,
    t.raw_account_type,
    t.normalized_account_type,
    t.account_business_subject_id,
    t.account_business_subject_name,
    CASE
        WHEN t.account_id IS NULL THEN '到账账户不存在或已删除'
        WHEN t.new_deal_pay_method IS NULL THEN '到账账户类型无法映射支付方式'
        WHEN t.new_payment_business_subject_id IS NULL THEN '到账账户未配置经营主体'
        WHEN t.new_payment_business_subject_name IS NULL THEN '到账账户经营主体名称为空'
        WHEN t.new_payment_business_subject_snapshot IS NULL AND t.subject_id IS NULL THEN '到账账户经营主体不存在或已删除，且账户快照为空'
        WHEN t.new_payment_business_subject_snapshot IS NULL THEN '到账账户经营主体快照为空'
        ELSE '未知原因'
    END AS skip_reason
FROM tmp_payment_context_targets t
WHERE NOT EXISTS (
    SELECT 1
    FROM tmp_payment_context_fixable f
    WHERE f.order_id = t.order_id
);

-- 预览 1：候选、可修复、跳过数量
SELECT
    (SELECT batch_no FROM tmp_payment_context_params) AS batch_no,
    (SELECT COUNT(*) FROM tmp_payment_context_candidates) AS candidate_count,
    (SELECT COUNT(*) FROM tmp_payment_context_fixable) AS fixable_count,
    (SELECT COUNT(*) FROM tmp_payment_context_skipped) AS skipped_count;

-- 预览 2：可修复明细
SELECT
    order_id,
    order_no,
    receipt_account_id,
    account_name,
    raw_account_type,
    new_deal_pay_method,
    new_deal_pay_method_label,
    new_payment_business_subject_id,
    new_payment_business_subject_name
FROM tmp_payment_context_fixable
ORDER BY order_id;

-- 预览 3：跳过明细。若这里有数据，下面 DO 块会中断事务。
SELECT *
FROM tmp_payment_context_skipped
ORDER BY order_id;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM tmp_payment_context_skipped) THEN
        RAISE EXCEPTION '存在无法自动修复的订单，请先处理 tmp_payment_context_skipped 后重试';
    END IF;
END $$;

CREATE TEMP TABLE tmp_payment_context_updated AS
WITH updated AS (
    UPDATE c_orders o
    SET
        deal_pay_method = target.new_deal_pay_method,
        payment_business_subject_id = target.new_payment_business_subject_id,
        payment_business_subject_name = target.new_payment_business_subject_name,
        payment_business_subject_snapshot = target.new_payment_business_subject_snapshot::json,
        receipt_account_snapshot = CASE
            WHEN o.receipt_account_snapshot IS NULL
                 OR o.receipt_account_snapshot::text IN ('null', '{}') THEN target.new_receipt_account_snapshot::json
            ELSE o.receipt_account_snapshot
        END,
        updated_by = COALESCE((SELECT operator_id FROM tmp_payment_context_params), o.updated_by),
        updated_at = (SELECT executed_at FROM tmp_payment_context_params),
        legacy_payload = (
            jsonb_set(
                jsonb_set(
                    jsonb_set(
                        COALESCE(o.legacy_payload::jsonb, '{}'::jsonb),
                        '{paymentContextBackfilledBy}',
                        to_jsonb('2026-07-13_backfill_c_order_payment_context_from_receipt_account.sql'::text),
                        true
                    ),
                    '{paymentContextBackfillBatchNo}',
                    to_jsonb((SELECT batch_no FROM tmp_payment_context_params)),
                    true
                ),
                '{repairHistory}',
                CASE
                    WHEN jsonb_typeof(COALESCE(o.legacy_payload::jsonb, '{}'::jsonb) -> 'repairHistory') = 'array'
                        THEN COALESCE(o.legacy_payload::jsonb, '{}'::jsonb) -> 'repairHistory'
                    ELSE '[]'::jsonb
                END
                    || jsonb_build_array(jsonb_strip_nulls(jsonb_build_object(
                        'batchNo', (SELECT batch_no FROM tmp_payment_context_params),
                        'script', '2026-07-13_backfill_c_order_payment_context_from_receipt_account.sql',
                        'repairedAt', to_char((SELECT executed_at FROM tmp_payment_context_params), 'YYYY-MM-DD"T"HH24:MI:SSOF'),
                        'repairType', 'BACKFILL_PAYMENT_CONTEXT_FROM_RECEIPT_ACCOUNT',
                        'oldDealPayMethod', target.old_deal_pay_method,
                        'newDealPayMethod', target.new_deal_pay_method,
                        'newDealPayMethodLabel', target.new_deal_pay_method_label,
                        'receiptAccountId', target.receipt_account_id,
                        'receiptAccountType', target.raw_account_type,
                        'oldPaymentBusinessSubjectId', target.old_payment_business_subject_id,
                        'newPaymentBusinessSubjectId', target.new_payment_business_subject_id,
                        'newPaymentBusinessSubjectName', target.new_payment_business_subject_name
                    ))),
                true
            )
        )::json
    FROM tmp_payment_context_fixable target
    WHERE o.id = target.order_id
    RETURNING
        o.id AS order_id,
        o.order_no,
        target.receipt_account_id,
        target.raw_account_type,
        target.new_deal_pay_method,
        target.new_deal_pay_method_label,
        target.new_payment_business_subject_id,
        target.new_payment_business_subject_name
)
SELECT *
FROM updated;

INSERT INTO system_logs (
    request_id,
    module,
    action,
    operator_id,
    operator_name,
    target_type,
    target_id,
    result_code,
    result_message,
    ip,
    user_agent,
    duration_ms,
    created_at,
    updated_at,
    module_name,
    operation_type,
    content,
    target_name,
    request_method,
    request_path,
    request_params,
    diff_data,
    success,
    status_code,
    is_sensitive,
    source
)
SELECT
    p.batch_no AS request_id,
    'crm' AS module,
    'crm:c-order:repair-payment-context' AS action,
    p.operator_id,
    p.operator_name,
    'c_orders' AS target_type,
    p.batch_no AS target_id,
    'SUCCESS' AS result_code,
    '执行成功' AS result_message,
    NULL AS ip,
    'psql' AS user_agent,
    NULL AS duration_ms,
    p.executed_at AS created_at,
    p.executed_at AS updated_at,
    'CRM管理' AS module_name,
    'UPDATE' AS operation_type,
    ('老订单支付方式和支付主体修复，共修复 '
        || (SELECT COUNT(*) FROM tmp_payment_context_updated)
        || ' 单，跳过 '
        || (SELECT COUNT(*) FROM tmp_payment_context_skipped)
        || ' 单') AS content,
    'C端订单支付上下文批量修复' AS target_name,
    'SQL' AS request_method,
    'migration-docs/data-fixes/2026-07-13_backfill_c_order_payment_context_from_receipt_account.sql' AS request_path,
    jsonb_build_object(
        'batchNo', p.batch_no,
        'candidateCount', (SELECT COUNT(*) FROM tmp_payment_context_candidates),
        'fixableCount', (SELECT COUNT(*) FROM tmp_payment_context_fixable),
        'skippedCount', (SELECT COUNT(*) FROM tmp_payment_context_skipped),
        'mapping', jsonb_build_object(
            'SCAN_PAY/SCAN/QR/QRCODE', 'SCAN_PAY/扫码支付',
            'ONLINE', 'ONLINE/在线支付',
            'BANK_TRANSFER/BANK/BLANK', 'BANK_TRANSFER/对公转账'
        )
    )::text AS request_params,
    jsonb_build_object(
        'batchNo', p.batch_no,
        'repairedOrders', COALESCE((
            SELECT jsonb_agg(to_jsonb(u) ORDER BY u.order_id)
            FROM tmp_payment_context_updated u
        ), '[]'::jsonb),
        'skippedOrders', COALESCE((
            SELECT jsonb_agg(to_jsonb(s) ORDER BY s.order_id)
            FROM tmp_payment_context_skipped s
        ), '[]'::jsonb)
    )::text AS diff_data,
    true AS success,
    200 AS status_code,
    false AS is_sensitive,
    'SQL' AS source
FROM tmp_payment_context_params p;

COMMIT;

-- 校验 1：本批次实际更新记录
SELECT
    o.id AS order_id,
    o.order_no,
    o.deal_pay_method,
    CASE o.deal_pay_method
        WHEN 'SCAN_PAY' THEN '扫码支付'
        WHEN 'ONLINE' THEN '在线支付'
        WHEN 'BANK_TRANSFER' THEN '对公转账'
        ELSE o.deal_pay_method
    END AS deal_pay_method_label,
    o.payment_business_subject_id,
    o.payment_business_subject_name,
    o.receipt_account_id,
    o.updated_at,
    o.legacy_payload ->> 'paymentContextBackfillBatchNo' AS batch_no
FROM c_orders o
WHERE o.legacy_payload ->> 'paymentContextBackfillBatchNo' = (
    SELECT batch_no FROM tmp_payment_context_params
)
ORDER BY o.id;

-- 校验 2：本批次按支付方式统计
SELECT
    o.deal_pay_method,
    CASE o.deal_pay_method
        WHEN 'SCAN_PAY' THEN '扫码支付'
        WHEN 'ONLINE' THEN '在线支付'
        WHEN 'BANK_TRANSFER' THEN '对公转账'
        ELSE o.deal_pay_method
    END AS deal_pay_method_label,
    COUNT(*) AS order_count
FROM c_orders o
WHERE o.legacy_payload ->> 'paymentContextBackfillBatchNo' = (
    SELECT batch_no FROM tmp_payment_context_params
)
GROUP BY o.deal_pay_method
ORDER BY o.deal_pay_method;

-- 校验 3：剩余符合初始范围但仍未补齐的订单数量
SELECT COUNT(*) AS remaining_default_candidate_count
FROM c_orders o
WHERE o.is_deleted = false
  AND o.receipt_account_id IS NOT NULL
  AND NULLIF(btrim(COALESCE(o.deal_pay_method, '')), '') IS NULL
  AND o.payment_business_subject_id IS NULL;

-- 校验 4：本批次操作日志
SELECT
    id,
    request_id,
    module,
    action,
    operation_type,
    content,
    success,
    source,
    created_at
FROM system_logs
WHERE request_id = (SELECT batch_no FROM tmp_payment_context_params)
ORDER BY id DESC;
