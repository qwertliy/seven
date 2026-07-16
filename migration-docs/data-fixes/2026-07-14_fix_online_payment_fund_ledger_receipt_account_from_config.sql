-- 数据修复：根据在线支付配置绑定的收款账户修正在线支付资金流水入账账户
--
-- 背景：
--   历史银联商务在线支付资金流水曾按支付主体默认收款账户入账。
--   当前已支持 system_payment_channel_configs.receipt_account_id 绑定入账收款账户，
--   本脚本用于把已生成的普通订单在线支付流水、批量尾款在线支付流水、产品变更补款在线支付流水
--   修正为支付单对应在线支付配置绑定的收款账户。
--
-- 使用方式：
--   1. 默认 apply_update = false，只生成候选和差异预览，不更新数据。
--   2. 确认 preview 结果无误后，执行时追加 -v apply_update=true 后重新执行。
--   3. 执行后核对 tmp_online_payment_ledger_updated 与最终校验查询。
--
-- 示例：
--   预览：
--     psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f migration-docs/data-fixes/2026-07-14_fix_online_payment_fund_ledger_receipt_account_from_config.sql
--   执行更新：
--     psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -v apply_update=true -f migration-docs/data-fixes/2026-07-14_fix_online_payment_fund_ledger_receipt_account_from_config.sql
--
-- 修复范围：
--   - finance_fund_ledgers.direction = 'INCOME'
--   - finance_fund_ledgers.pay_method = 'CHINAUMS_BILLS_QR'
--   - 普通 C 端订单收款：biz_type in ('C_ORDER_PAYMENT', 'C_ORDER_PAYMENT_DEPOSIT', 'C_ORDER_PAYMENT_TAIL')
--   - 产品变更补款：biz_type = 'PRODUCT_CHANGE_EXTRA_PAYMENT'
--   - 能匹配到已支付/已退款 c_payment_orders，且 payment_config_id 指向已绑定有效收款账户的在线支付配置
--
-- 不处理：
--   - 已删除流水
--   - 未匹配到支付单的流水
--   - 支付配置未绑定收款账户的流水
--   - 支付配置绑定账户已停用/删除/主体不一致的流水

\if :{?apply_update}
\else
\set apply_update false
\endif

DROP TABLE IF EXISTS tmp_online_payment_ledger_params;
DROP TABLE IF EXISTS tmp_online_payment_ledger_candidates;
DROP TABLE IF EXISTS tmp_online_payment_ledger_targets;
DROP TABLE IF EXISTS tmp_online_payment_ledger_updated;
DROP TABLE IF EXISTS tmp_online_payment_ledger_skipped_configs;

CREATE TEMP TABLE tmp_online_payment_ledger_params AS
SELECT
    :'apply_update'::boolean AS apply_update,
    now() AS executed_at,
    '2026-07-14_fix_online_payment_fund_ledger_receipt_account_from_config.sql'::text AS script_name;

CREATE TEMP TABLE tmp_online_payment_ledger_candidates AS
SELECT DISTINCT ON (fl.id)
    fl.id AS ledger_id,
    fl.ledger_no,
    fl.biz_type,
    fl.source_table,
    fl.source_id,
    fl.source_no,
    fl.order_id,
    fl.amount,
    fl.transaction_no,
    fl.account_name AS old_account_name,
    fl.account_no_masked AS old_account_no_masked,
    fl.raw_payload AS old_raw_payload,
    po.id AS payment_order_id,
    po.payment_no,
    po.target_type AS payment_target_type,
    po.target_id AS payment_target_id,
    po.payment_config_id,
    cfg.config_name AS payment_config_name,
    cfg.business_subject_id AS config_business_subject_id,
    cfg.receipt_account_id AS config_receipt_account_id,
    ra.id AS new_receipt_account_id,
    ra.account_name AS new_account_name,
    ra.account_no_masked AS new_account_no_masked,
    ra.account_type AS new_account_type,
    ra.business_subject_id AS new_business_subject_id,
    COALESCE(ra.business_subject_name, bs.subject_name, po.business_subject_name) AS new_business_subject_name
FROM finance_fund_ledgers fl
JOIN LATERAL (
    SELECT po_inner.*
    FROM c_payment_orders po_inner
    WHERE po_inner.provider = 'CHINAUMS'
      AND po_inner.status IN ('PAID', 'REFUNDED', 'PARTIAL_REFUNDED')
      AND po_inner.payment_config_id IS NOT NULL
      AND (
          (
              fl.biz_type IN ('C_ORDER_PAYMENT', 'C_ORDER_PAYMENT_DEPOSIT', 'C_ORDER_PAYMENT_TAIL')
              AND COALESCE(fl.order_id, CASE WHEN fl.source_table = 'c_orders' THEN fl.source_id END) = po_inner.order_id
              AND COALESCE(po_inner.target_type, 'C_ORDER') = 'C_ORDER'
              AND (
                  fl.transaction_no IS NULL
                  OR fl.transaction_no = po_inner.pay_seq_id
                  OR fl.transaction_no = po_inner.bill_no
              )
          )
          OR (
              fl.biz_type IN ('C_ORDER_PAYMENT', 'C_ORDER_PAYMENT_DEPOSIT', 'C_ORDER_PAYMENT_TAIL')
              AND po_inner.target_type = 'C_ORDER_BATCH'
              AND fl.order_id IS NOT NULL
              AND (
                  fl.transaction_no = COALESCE(po_inner.pay_seq_id, po_inner.bill_no) || '-' || fl.order_id::text
                  OR fl.transaction_no = po_inner.pay_seq_id
                  OR fl.transaction_no = po_inner.bill_no
              )
          )
          OR (
              fl.biz_type = 'PRODUCT_CHANGE_EXTRA_PAYMENT'
              AND fl.source_table = 'c_order_product_change_applications'
              AND po_inner.target_type = 'C_ORDER_PRODUCT_CHANGE'
              AND po_inner.target_id = fl.source_id
              AND (
                  fl.transaction_no IS NULL
                  OR fl.transaction_no = po_inner.pay_seq_id
                  OR fl.transaction_no = po_inner.bill_no
              )
          )
      )
    ORDER BY po_inner.paid_at DESC NULLS LAST, po_inner.updated_at DESC NULLS LAST, po_inner.id DESC
    LIMIT 1
) po ON TRUE
JOIN system_payment_channel_configs cfg
    ON cfg.id = po.payment_config_id
   AND cfg.is_deleted IS FALSE
JOIN system_receipt_accounts ra
    ON ra.id = cfg.receipt_account_id
   AND ra.is_deleted IS FALSE
   AND ra.status = 'ACTIVE'
   AND ra.business_subject_id = cfg.business_subject_id
LEFT JOIN system_business_subjects bs
    ON bs.id = ra.business_subject_id
   AND bs.is_deleted IS FALSE
WHERE fl.is_deleted IS FALSE
  AND fl.direction = 'INCOME'
  AND fl.pay_method = 'CHINAUMS_BILLS_QR'
  AND fl.biz_type IN (
      'C_ORDER_PAYMENT',
      'C_ORDER_PAYMENT_DEPOSIT',
      'C_ORDER_PAYMENT_TAIL',
      'PRODUCT_CHANGE_EXTRA_PAYMENT'
  )
ORDER BY fl.id, po.paid_at DESC NULLS LAST, po.updated_at DESC NULLS LAST, po.id DESC;

CREATE TEMP TABLE tmp_online_payment_ledger_targets AS
SELECT
    c.*,
    (
        COALESCE(c.old_raw_payload::jsonb, '{}'::jsonb)
        || jsonb_build_object(
            'receiptAccountId', c.new_receipt_account_id,
            'receiptAccountName', c.new_account_name,
            'businessSubjectId', c.new_business_subject_id,
            'businessSubjectName', c.new_business_subject_name,
            'accountType', c.new_account_type,
            'paymentConfigId', c.payment_config_id,
            'paymentConfigName', c.payment_config_name,
            'receiptAccountRepairedBy', (SELECT script_name FROM tmp_online_payment_ledger_params),
            'receiptAccountRepairedAt', to_char((SELECT executed_at FROM tmp_online_payment_ledger_params), 'YYYY-MM-DD"T"HH24:MI:SSOF')
        )
    )::json AS new_raw_payload
FROM tmp_online_payment_ledger_candidates c
WHERE c.old_account_name IS DISTINCT FROM c.new_account_name
   OR c.old_account_no_masked IS DISTINCT FROM c.new_account_no_masked
   OR COALESCE(c.old_raw_payload::jsonb ->> 'receiptAccountId', '') IS DISTINCT FROM c.new_receipt_account_id::text
   OR COALESCE(c.old_raw_payload::jsonb ->> 'receiptAccountName', '') IS DISTINCT FROM COALESCE(c.new_account_name, '')
   OR COALESCE(c.old_raw_payload::jsonb ->> 'businessSubjectId', '') IS DISTINCT FROM c.new_business_subject_id::text;

CREATE TEMP TABLE tmp_online_payment_ledger_skipped_configs AS
SELECT DISTINCT
    fl.id AS ledger_id,
    fl.ledger_no,
    fl.biz_type,
    fl.source_table,
    fl.source_id,
    fl.order_id,
    fl.transaction_no,
    po.id AS payment_order_id,
    po.payment_no,
    po.payment_config_id,
    cfg.config_name AS payment_config_name,
    cfg.receipt_account_id,
    CASE
        WHEN cfg.id IS NULL THEN '支付配置不存在或已删除'
        WHEN cfg.receipt_account_id IS NULL THEN '支付配置未绑定收款账户'
        WHEN ra.id IS NULL THEN '支付配置绑定的收款账户不存在、已删除或已停用'
        WHEN ra.business_subject_id IS DISTINCT FROM cfg.business_subject_id THEN '支付配置绑定的收款账户主体不一致'
        ELSE '未知原因'
    END AS skip_reason
FROM finance_fund_ledgers fl
JOIN LATERAL (
    SELECT po_inner.*
    FROM c_payment_orders po_inner
    WHERE po_inner.provider = 'CHINAUMS'
      AND po_inner.status IN ('PAID', 'REFUNDED', 'PARTIAL_REFUNDED')
      AND po_inner.payment_config_id IS NOT NULL
      AND (
          (
              fl.biz_type IN ('C_ORDER_PAYMENT', 'C_ORDER_PAYMENT_DEPOSIT', 'C_ORDER_PAYMENT_TAIL')
              AND COALESCE(fl.order_id, CASE WHEN fl.source_table = 'c_orders' THEN fl.source_id END) = po_inner.order_id
              AND COALESCE(po_inner.target_type, 'C_ORDER') = 'C_ORDER'
          )
          OR (
              fl.biz_type = 'PRODUCT_CHANGE_EXTRA_PAYMENT'
              AND fl.source_table = 'c_order_product_change_applications'
              AND po_inner.target_type = 'C_ORDER_PRODUCT_CHANGE'
              AND po_inner.target_id = fl.source_id
          )
      )
    ORDER BY po_inner.paid_at DESC NULLS LAST, po_inner.updated_at DESC NULLS LAST, po_inner.id DESC
    LIMIT 1
) po ON TRUE
LEFT JOIN system_payment_channel_configs cfg
    ON cfg.id = po.payment_config_id
   AND cfg.is_deleted IS FALSE
LEFT JOIN system_receipt_accounts ra
    ON ra.id = cfg.receipt_account_id
   AND ra.is_deleted IS FALSE
   AND ra.status = 'ACTIVE'
WHERE fl.is_deleted IS FALSE
  AND fl.direction = 'INCOME'
  AND fl.pay_method = 'CHINAUMS_BILLS_QR'
  AND fl.biz_type IN (
      'C_ORDER_PAYMENT',
      'C_ORDER_PAYMENT_DEPOSIT',
      'C_ORDER_PAYMENT_TAIL',
      'PRODUCT_CHANGE_EXTRA_PAYMENT'
  )
  AND (
      cfg.id IS NULL
      OR cfg.receipt_account_id IS NULL
      OR ra.id IS NULL
      OR ra.business_subject_id IS DISTINCT FROM cfg.business_subject_id
  );

SELECT
    (SELECT apply_update FROM tmp_online_payment_ledger_params) AS apply_update,
    (SELECT COUNT(*) FROM tmp_online_payment_ledger_candidates) AS matched_ledger_count,
    (SELECT COUNT(*) FROM tmp_online_payment_ledger_targets) AS need_update_count,
    (SELECT COUNT(*) FROM tmp_online_payment_ledger_skipped_configs) AS skipped_config_count;

SELECT
    ledger_id,
    ledger_no,
    biz_type,
    source_table,
    source_id,
    order_id,
    amount,
    transaction_no,
    payment_order_id,
    payment_no,
    payment_config_id,
    payment_config_name,
    old_account_name,
    old_account_no_masked,
    new_receipt_account_id,
    new_account_name,
    new_account_no_masked,
    new_business_subject_id,
    new_business_subject_name
FROM tmp_online_payment_ledger_targets
ORDER BY ledger_id
LIMIT 200;

SELECT *
FROM tmp_online_payment_ledger_skipped_configs
ORDER BY ledger_id
LIMIT 200;

CREATE TEMP TABLE tmp_online_payment_ledger_updated AS
WITH updated AS (
    UPDATE finance_fund_ledgers fl
    SET
        account_name = target.new_account_name,
        account_no_masked = target.new_account_no_masked,
        raw_payload = target.new_raw_payload,
        updated_at = (SELECT executed_at FROM tmp_online_payment_ledger_params),
        remark = CASE
            WHEN fl.remark IS NULL OR fl.remark = '' THEN '根据在线支付配置修正入账收款账户'
            WHEN fl.remark LIKE '%根据在线支付配置修正入账收款账户%' THEN fl.remark
            ELSE fl.remark || '；根据在线支付配置修正入账收款账户'
        END
    FROM tmp_online_payment_ledger_targets target
    WHERE (SELECT apply_update FROM tmp_online_payment_ledger_params) IS TRUE
      AND fl.id = target.ledger_id
    RETURNING
        fl.id AS ledger_id,
        fl.ledger_no,
        target.payment_order_id,
        target.payment_no,
        target.payment_config_id,
        target.old_account_name,
        target.old_account_no_masked,
        fl.account_name AS new_account_name,
        fl.account_no_masked AS new_account_no_masked,
        fl.raw_payload AS new_raw_payload
)
SELECT *
FROM updated;

SELECT COUNT(*) AS updated_count
FROM tmp_online_payment_ledger_updated;

SELECT *
FROM tmp_online_payment_ledger_updated
ORDER BY ledger_id
LIMIT 200;

SELECT
    ledger_no,
    account_name,
    account_no_masked,
    raw_payload ->> 'receiptAccountId' AS receipt_account_id,
    raw_payload ->> 'receiptAccountName' AS receipt_account_name,
    updated_at
FROM finance_fund_ledgers
WHERE ledger_no = 'FL202607070002';
