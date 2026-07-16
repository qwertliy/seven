-- 历史开票申请开票主体补齐
--
-- 场景：
--   部分旧开票申请 finance_invoice_applications 缺少 invoice_subject_id/name/snapshot，
--   导致开票列表无法展示“开票主体”；部分旧开票申请人也需要改为订单负责人。
--
-- 修复口径：
--   1. 从开票申请头 order_id、source_table/source_id，以及开票明细 order_id 反查成交订单 c_orders。
--   2. 优先从订单到账账户、订单关联旧流水到账账户反查主体；订单 payment_business_subject_id 作为补充来源。
--      历史回填只要求到账账户/主体未删除，不强制 ACTIVE，避免停用后的历史主体无法回填。
--   3. 使用唯一主体关联 system_business_subjects，重建开票主体字段和销方快照字段。
--   4. 仅自动修复能唯一确定一个订单主体的开票申请；多订单但主体一致可以修复。
--   5. 多个订单主体不一致、订单未配置主体、主体主数据不存在的记录不自动更新，脚本末尾会输出待人工处理清单。
--   6. 开票申请人取开票关联订单 owner_id；多订单负责人一致时自动更新，负责人不一致时只输出人工处理清单。
--
-- 执行建议：
--   在共享开发库复制出的临时库或最新共享开发库先执行并确认校验结果，再在目标库执行。

BEGIN;

CREATE TEMP TABLE tmp_invoice_subject_targets AS
SELECT
    fia.id,
    fia.application_no,
    fia.request_id,
    fia.order_id,
    fia.source_table,
    fia.source_id,
    fia.source_no,
    fia.fund_ledger_id,
    fia.invoice_subject_id,
    fia.invoice_subject_name,
    fia.invoice_subject_snapshot
FROM finance_invoice_applications fia
WHERE fia.is_deleted = FALSE
  AND (
      fia.invoice_subject_id IS NULL
      OR NULLIF(BTRIM(fia.invoice_subject_name), '') IS NULL
      OR fia.invoice_subject_snapshot IS NULL
      OR fia.invoice_subject_snapshot::text IN ('{}', 'null')
  );

CREATE TEMP TABLE tmp_invoice_order_candidates AS
SELECT DISTINCT
    target.id AS application_id,
    orders.id AS order_id,
    orders.order_no,
    orders.payment_business_subject_id AS subject_id
FROM tmp_invoice_subject_targets target
JOIN c_orders orders
  ON orders.id = target.order_id
 AND orders.is_deleted = FALSE
WHERE target.order_id IS NOT NULL

UNION

SELECT DISTINCT
    target.id AS application_id,
    orders.id AS order_id,
    orders.order_no,
    orders.payment_business_subject_id AS subject_id
FROM tmp_invoice_subject_targets target
JOIN c_orders orders
  ON orders.id = target.source_id
 AND orders.is_deleted = FALSE
WHERE target.source_id IS NOT NULL
  AND target.source_table = 'c_orders'

UNION

SELECT DISTINCT
    target.id AS application_id,
    orders.id AS order_id,
    orders.order_no,
    orders.payment_business_subject_id AS subject_id
FROM tmp_invoice_subject_targets target
JOIN finance_invoice_application_items item
  ON item.application_id = target.id
 AND item.is_deleted = FALSE
JOIN c_orders orders
  ON orders.id = item.order_id
 AND orders.is_deleted = FALSE
WHERE item.order_id IS NOT NULL;

CREATE TEMP TABLE tmp_invoice_applicant_order_candidates AS
SELECT DISTINCT
    fia.id AS application_id,
    fia.application_no,
    fia.request_id,
    orders.id AS order_id,
    orders.order_no,
    orders.owner_id
FROM finance_invoice_applications fia
JOIN c_orders orders
  ON orders.id = fia.order_id
 AND orders.is_deleted = FALSE
WHERE fia.is_deleted = FALSE
  AND fia.order_id IS NOT NULL

UNION

SELECT DISTINCT
    fia.id AS application_id,
    fia.application_no,
    fia.request_id,
    orders.id AS order_id,
    orders.order_no,
    orders.owner_id
FROM finance_invoice_applications fia
JOIN c_orders orders
  ON orders.id = fia.source_id
 AND orders.is_deleted = FALSE
WHERE fia.is_deleted = FALSE
  AND fia.source_id IS NOT NULL
  AND fia.source_table = 'c_orders'

UNION

SELECT DISTINCT
    fia.id AS application_id,
    fia.application_no,
    fia.request_id,
    orders.id AS order_id,
    orders.order_no,
    orders.owner_id
FROM finance_invoice_applications fia
JOIN finance_invoice_application_items item
  ON item.application_id = fia.id
 AND item.is_deleted = FALSE
JOIN c_orders orders
  ON orders.id = item.order_id
 AND orders.is_deleted = FALSE
WHERE fia.is_deleted = FALSE
  AND item.order_id IS NOT NULL;

CREATE TEMP TABLE tmp_invoice_request_owner_candidates AS
SELECT
    request_id,
    MIN(owner_id) AS owner_id,
    STRING_AGG(DISTINCT application_no, ', ' ORDER BY application_no) AS application_nos,
    STRING_AGG(DISTINCT order_no, ', ' ORDER BY order_no) AS order_nos
FROM tmp_invoice_applicant_order_candidates owner_candidate
WHERE request_id IS NOT NULL
  AND owner_id IS NOT NULL
GROUP BY request_id
HAVING COUNT(DISTINCT owner_id) = 1
   AND COUNT(DISTINCT order_id) = (
       SELECT COUNT(DISTINCT candidate.order_id)
       FROM tmp_invoice_applicant_order_candidates candidate
       WHERE candidate.request_id = owner_candidate.request_id
   );

CREATE TEMP TABLE tmp_invoice_ledger_candidates AS
SELECT DISTINCT
    candidate.application_id,
    candidate.order_id,
    candidate.order_no,
    ledger.id AS ledger_id,
    ledger.ledger_no,
    ledger.account_name,
    ledger.account_no_masked,
    ledger.raw_payload::jsonb AS raw_payload
FROM tmp_invoice_order_candidates candidate
JOIN finance_fund_ledgers ledger
  ON ledger.order_id = candidate.order_id
 AND ledger.is_deleted = FALSE
 AND ledger.direction = 'INCOME'

UNION

SELECT DISTINCT
    candidate.application_id,
    candidate.order_id,
    candidate.order_no,
    ledger.id AS ledger_id,
    ledger.ledger_no,
    ledger.account_name,
    ledger.account_no_masked,
    ledger.raw_payload::jsonb AS raw_payload
FROM tmp_invoice_order_candidates candidate
JOIN finance_fund_ledger_allocations allocation
  ON allocation.target_type = 'C_ORDER'
 AND allocation.target_id = candidate.order_id
 AND allocation.is_deleted = FALSE
JOIN finance_fund_ledgers ledger
  ON ledger.id = allocation.fund_ledger_id
 AND ledger.is_deleted = FALSE
 AND ledger.direction = 'INCOME'

UNION

SELECT DISTINCT
    candidate.application_id,
    candidate.order_id,
    candidate.order_no,
    ledger.id AS ledger_id,
    ledger.ledger_no,
    ledger.account_name,
    ledger.account_no_masked,
    ledger.raw_payload::jsonb AS raw_payload
FROM tmp_invoice_order_candidates candidate
JOIN tmp_invoice_subject_targets target
  ON target.id = candidate.application_id
JOIN finance_fund_ledgers ledger
  ON ledger.id = target.fund_ledger_id
 AND ledger.is_deleted = FALSE
 AND ledger.direction = 'INCOME'

UNION

SELECT DISTINCT
    candidate.application_id,
    candidate.order_id,
    candidate.order_no,
    ledger.id AS ledger_id,
    ledger.ledger_no,
    ledger.account_name,
    ledger.account_no_masked,
    ledger.raw_payload::jsonb AS raw_payload
FROM tmp_invoice_order_candidates candidate
JOIN finance_invoice_application_items item
  ON item.application_id = candidate.application_id
 AND item.order_id = candidate.order_id
 AND item.is_deleted = FALSE
JOIN finance_fund_ledgers ledger
  ON ledger.id = item.fund_ledger_id
 AND ledger.is_deleted = FALSE
 AND ledger.direction = 'INCOME'
WHERE item.fund_ledger_id IS NOT NULL;

CREATE TEMP TABLE tmp_invoice_subject_source_candidates AS
SELECT DISTINCT
    candidate.application_id,
    candidate.order_id,
    candidate.order_no,
    candidate.subject_id,
    'ORDER_PAYMENT_SUBJECT' AS source_type,
    NULL::integer AS ledger_id,
    NULL::text AS ledger_no,
    NULL::integer AS receipt_account_id,
    NULL::text AS receipt_account_name
FROM tmp_invoice_order_candidates candidate
WHERE candidate.subject_id IS NOT NULL

UNION

SELECT DISTINCT
    candidate.application_id,
    candidate.order_id,
    candidate.order_no,
    account.business_subject_id AS subject_id,
    'ORDER_RECEIPT_ACCOUNT' AS source_type,
    NULL::integer AS ledger_id,
    NULL::text AS ledger_no,
    account.id AS receipt_account_id,
    account.account_name AS receipt_account_name
FROM tmp_invoice_order_candidates candidate
JOIN c_orders orders
  ON orders.id = candidate.order_id
 AND orders.is_deleted = FALSE
JOIN system_receipt_accounts account
  ON account.id = orders.receipt_account_id
 AND account.is_deleted = FALSE
WHERE orders.receipt_account_id IS NOT NULL
  AND account.business_subject_id IS NOT NULL

UNION

SELECT DISTINCT
    candidate.application_id,
    candidate.order_id,
    candidate.order_no,
    account.business_subject_id AS subject_id,
    'ORDER_RECEIPT_ACCOUNT_SNAPSHOT' AS source_type,
    NULL::integer AS ledger_id,
    NULL::text AS ledger_no,
    account.id AS receipt_account_id,
    account.account_name AS receipt_account_name
FROM tmp_invoice_order_candidates candidate
JOIN c_orders orders
  ON orders.id = candidate.order_id
 AND orders.is_deleted = FALSE
JOIN system_receipt_accounts account
  ON account.id = CASE
      WHEN COALESCE(orders.receipt_account_snapshot ->> 'id', orders.receipt_account_snapshot ->> 'receiptAccountId') ~ '^[0-9]+$'
      THEN COALESCE(orders.receipt_account_snapshot ->> 'id', orders.receipt_account_snapshot ->> 'receiptAccountId')::integer
      ELSE NULL
  END
 AND account.is_deleted = FALSE
WHERE account.business_subject_id IS NOT NULL

UNION

SELECT DISTINCT
    ledger.application_id,
    ledger.order_id,
    ledger.order_no,
    account.business_subject_id AS subject_id,
    'LEDGER_RECEIPT_ACCOUNT_ID' AS source_type,
    ledger.ledger_id,
    ledger.ledger_no,
    account.id AS receipt_account_id,
    account.account_name AS receipt_account_name
FROM tmp_invoice_ledger_candidates ledger
JOIN system_receipt_accounts account
  ON account.id = CASE
      WHEN COALESCE(ledger.raw_payload ->> 'receiptAccountId', ledger.raw_payload ->> 'receipt_account_id') ~ '^[0-9]+$'
      THEN COALESCE(ledger.raw_payload ->> 'receiptAccountId', ledger.raw_payload ->> 'receipt_account_id')::integer
      ELSE NULL
  END
 AND account.is_deleted = FALSE
WHERE account.business_subject_id IS NOT NULL

UNION

SELECT DISTINCT
    ledger.application_id,
    ledger.order_id,
    ledger.order_no,
    account.business_subject_id AS subject_id,
    'LEDGER_ACCOUNT_NAME' AS source_type,
    ledger.ledger_id,
    ledger.ledger_no,
    account.id AS receipt_account_id,
    account.account_name AS receipt_account_name
FROM tmp_invoice_ledger_candidates ledger
JOIN system_receipt_accounts account
  ON account.account_name = ledger.account_name
 AND account.is_deleted = FALSE
WHERE NULLIF(BTRIM(ledger.account_name), '') IS NOT NULL
  AND account.business_subject_id IS NOT NULL
  AND (
      NULLIF(BTRIM(ledger.account_no_masked), '') IS NULL
      OR account.account_no_masked = ledger.account_no_masked
      OR CASE
          WHEN LENGTH(REGEXP_REPLACE(account.account_no, '[[:space:]]+', '', 'g')) = 0 THEN NULL
          WHEN LENGTH(REGEXP_REPLACE(account.account_no, '[[:space:]]+', '', 'g')) <= 8 THEN
              SUBSTRING(REGEXP_REPLACE(account.account_no, '[[:space:]]+', '', 'g') FROM 1 FOR 1)
              || REPEAT('*', GREATEST(LENGTH(REGEXP_REPLACE(account.account_no, '[[:space:]]+', '', 'g')) - 2, 0))
              || RIGHT(REGEXP_REPLACE(account.account_no, '[[:space:]]+', '', 'g'), 1)
          ELSE
              SUBSTRING(REGEXP_REPLACE(account.account_no, '[[:space:]]+', '', 'g') FROM 1 FOR 4)
              || REPEAT('*', LENGTH(REGEXP_REPLACE(account.account_no, '[[:space:]]+', '', 'g')) - 8)
              || RIGHT(REGEXP_REPLACE(account.account_no, '[[:space:]]+', '', 'g'), 4)
      END = ledger.account_no_masked
  );

CREATE TEMP TABLE tmp_invoice_subject_candidates AS
SELECT
    candidate.application_id,
    candidate.order_id,
    candidate.order_no,
    candidate.source_type,
    candidate.ledger_id,
    candidate.ledger_no,
    candidate.receipt_account_id,
    candidate.receipt_account_name,
    subject.id AS subject_id,
    subject.subject_name,
    subject.seller_tax_no,
    subject.seller_address,
    subject.seller_phone,
    subject.seller_bank_name,
    subject.seller_bank_account,
    json_build_object(
        'id', subject.id,
        'subjectCode', subject.subject_code,
        'subjectName', subject.subject_name,
        'shortName', subject.short_name,
        'legalPerson', subject.legal_person,
        'businessLicenseNo', subject.business_license_no,
        'registeredAddress', subject.registered_address,
        'registeredPhone', subject.registered_phone,
        'bankName', subject.bank_name,
        'bankAccount', subject.bank_account,
        'bankAccountName', subject.bank_account_name,
        'sellerTaxNo', subject.seller_tax_no,
        'taxUserName', subject.tax_user_name,
        'orgCode', subject.org_code,
        'businessCode', subject.business_code,
        'normalInvoiceTypeCode', subject.normal_invoice_type_code,
        'specialInvoiceTypeCode', subject.special_invoice_type_code,
        'defaultTaxRate', COALESCE(subject.default_tax_rate, 0),
        'goodsCode', subject.goods_code,
        'invoiceTerminalCode', subject.invoice_terminal_code,
        'taxDiskNo', subject.tax_disk_no,
        'drawer', subject.drawer,
        'checker', subject.checker,
        'payee', subject.payee,
        'sellerAddress', subject.seller_address,
        'sellerPhone', subject.seller_phone,
        'sellerBankName', subject.seller_bank_name,
        'sellerBankAccount', subject.seller_bank_account,
        'paperInvoiceFlag', subject.paper_invoice_flag,
        'autoSendPdfToStudent', COALESCE(subject.auto_send_pdf_to_student, FALSE),
        'isDefault', COALESCE(subject.is_default, FALSE),
        'sortOrder', subject.sort_order,
        'status', subject.status,
        'remark', subject.remark
    ) AS subject_snapshot
FROM tmp_invoice_subject_source_candidates candidate
JOIN system_business_subjects subject
  ON subject.id = candidate.subject_id
 AND subject.is_deleted = FALSE
WHERE candidate.subject_id IS NOT NULL;

CREATE TEMP TABLE tmp_invoice_resolved_subjects AS
SELECT
    application_id,
    MIN(subject_id) AS subject_id,
    MIN(subject_name) AS subject_name,
    MIN(seller_tax_no) AS seller_tax_no,
    MIN(seller_address) AS seller_address,
    MIN(seller_phone) AS seller_phone,
    MIN(seller_bank_name) AS seller_bank_name,
    MIN(seller_bank_account) AS seller_bank_account,
    (ARRAY_AGG(subject_snapshot ORDER BY order_id))[1] AS subject_snapshot,
    COUNT(DISTINCT order_id) AS order_count,
    STRING_AGG(DISTINCT order_no, ', ' ORDER BY order_no) AS order_nos
FROM tmp_invoice_subject_candidates candidate
GROUP BY application_id
HAVING COUNT(DISTINCT subject_id) = 1
   AND COUNT(DISTINCT order_id) = (
       SELECT COUNT(DISTINCT order_candidate.order_id)
       FROM tmp_invoice_order_candidates order_candidate
       WHERE order_candidate.application_id = candidate.application_id
   );

-- 执行前预览：目标、可自动修复、无法自动修复数量。
SELECT
    (SELECT COUNT(*) FROM tmp_invoice_subject_targets) AS missing_invoice_subject_count,
    (SELECT COUNT(DISTINCT application_id) FROM tmp_invoice_ledger_candidates) AS matched_ledger_application_count,
    (SELECT COUNT(DISTINCT application_id) FROM tmp_invoice_subject_source_candidates) AS matched_subject_source_application_count,
    (SELECT COUNT(*) FROM tmp_invoice_resolved_subjects) AS auto_fixable_count,
    (SELECT COUNT(*) FROM tmp_invoice_request_owner_candidates) AS applicant_auto_fixable_request_count,
    (
        SELECT COUNT(*)
        FROM tmp_invoice_subject_targets target
        LEFT JOIN tmp_invoice_resolved_subjects resolved
          ON resolved.application_id = target.id
        WHERE resolved.application_id IS NULL
    ) AS manual_check_count;

CREATE TEMP TABLE tmp_updated_invoice_applications AS
WITH updated AS (
    UPDATE finance_invoice_applications fia
    SET invoice_subject_id = resolved.subject_id,
        invoice_subject_name = resolved.subject_name,
        invoice_subject_snapshot = resolved.subject_snapshot,
        seller_tax_no_snapshot = COALESCE(NULLIF(BTRIM(fia.seller_tax_no_snapshot), ''), resolved.seller_tax_no),
        seller_address_snapshot = COALESCE(NULLIF(BTRIM(fia.seller_address_snapshot), ''), resolved.seller_address),
        seller_phone_snapshot = COALESCE(NULLIF(BTRIM(fia.seller_phone_snapshot), ''), resolved.seller_phone),
        seller_bank_name_snapshot = COALESCE(NULLIF(BTRIM(fia.seller_bank_name_snapshot), ''), resolved.seller_bank_name),
        seller_bank_account_snapshot = COALESCE(NULLIF(BTRIM(fia.seller_bank_account_snapshot), ''), resolved.seller_bank_account),
        updated_at = NOW(),
        updated_by = 1
    FROM tmp_invoice_resolved_subjects resolved
    WHERE fia.id = resolved.application_id
      AND fia.is_deleted = FALSE
    RETURNING
        fia.id,
        fia.application_no,
        fia.request_id,
        fia.invoice_subject_id,
        fia.invoice_subject_name
)
SELECT * FROM updated;

CREATE TEMP TABLE tmp_invoice_request_resolved_subjects AS
SELECT
    app.request_id,
    MIN(resolved.subject_id) AS subject_id,
    MIN(resolved.subject_name) AS subject_name,
    MIN(resolved.seller_tax_no) AS seller_tax_no,
    MIN(resolved.seller_address) AS seller_address,
    MIN(resolved.seller_phone) AS seller_phone,
    MIN(resolved.seller_bank_name) AS seller_bank_name,
    MIN(resolved.seller_bank_account) AS seller_bank_account,
    (ARRAY_AGG(resolved.subject_snapshot ORDER BY app.id))[1] AS subject_snapshot
FROM finance_invoice_applications app
JOIN tmp_updated_invoice_applications updated_app
  ON updated_app.id = app.id
JOIN tmp_invoice_resolved_subjects resolved
  ON resolved.application_id = app.id
WHERE app.request_id IS NOT NULL
GROUP BY app.request_id
HAVING COUNT(DISTINCT resolved.subject_id) = 1;

CREATE TEMP TABLE tmp_updated_invoice_approval_requests AS
WITH updated AS (
    UPDATE finance_invoice_approval_requests request
    SET invoice_subject_id = resolved.subject_id,
        invoice_subject_name = resolved.subject_name,
        invoice_subject_snapshot = resolved.subject_snapshot,
        seller_tax_no_snapshot = COALESCE(NULLIF(BTRIM(request.seller_tax_no_snapshot), ''), resolved.seller_tax_no),
        seller_address_snapshot = COALESCE(NULLIF(BTRIM(request.seller_address_snapshot), ''), resolved.seller_address),
        seller_phone_snapshot = COALESCE(NULLIF(BTRIM(request.seller_phone_snapshot), ''), resolved.seller_phone),
        seller_bank_name_snapshot = COALESCE(NULLIF(BTRIM(request.seller_bank_name_snapshot), ''), resolved.seller_bank_name),
        seller_bank_account_snapshot = COALESCE(NULLIF(BTRIM(request.seller_bank_account_snapshot), ''), resolved.seller_bank_account),
        updated_at = NOW(),
        updated_by = 1
    FROM tmp_invoice_request_resolved_subjects resolved
    WHERE request.id = resolved.request_id
      AND request.is_deleted = FALSE
      AND (
          request.invoice_subject_id IS NULL
          OR NULLIF(BTRIM(request.invoice_subject_name), '') IS NULL
          OR request.invoice_subject_snapshot IS NULL
          OR request.invoice_subject_snapshot::text IN ('{}', 'null')
          OR NULLIF(BTRIM(request.seller_tax_no_snapshot), '') IS NULL
          OR NULLIF(BTRIM(request.seller_address_snapshot), '') IS NULL
          OR NULLIF(BTRIM(request.seller_phone_snapshot), '') IS NULL
          OR NULLIF(BTRIM(request.seller_bank_name_snapshot), '') IS NULL
          OR NULLIF(BTRIM(request.seller_bank_account_snapshot), '') IS NULL
      )
    RETURNING
        request.id,
        request.request_no,
        request.invoice_subject_id,
        request.invoice_subject_name
)
SELECT * FROM updated;

CREATE TEMP TABLE tmp_updated_invoice_request_applicants AS
WITH updated AS (
    UPDATE finance_invoice_approval_requests request
    SET created_by = owner_candidate.owner_id,
        applicant_id = owner_candidate.owner_id,
        owner_id = owner_candidate.owner_id,
        updated_at = NOW(),
        updated_by = 1
    FROM tmp_invoice_request_owner_candidates owner_candidate
    WHERE request.id = owner_candidate.request_id
      AND request.is_deleted = FALSE
      AND (
          request.created_by IS DISTINCT FROM owner_candidate.owner_id
          OR request.applicant_id IS DISTINCT FROM owner_candidate.owner_id
          OR request.owner_id IS DISTINCT FROM owner_candidate.owner_id
      )
    RETURNING
        request.id,
        request.request_no,
        request.created_by,
        request.applicant_id,
        request.owner_id
)
SELECT * FROM updated;

CREATE TEMP TABLE tmp_updated_invoice_application_owners AS
WITH updated AS (
    UPDATE finance_invoice_applications app
    SET owner_id = owner_candidate.owner_id,
        updated_at = NOW(),
        updated_by = 1
    FROM tmp_invoice_request_owner_candidates owner_candidate
    WHERE app.request_id = owner_candidate.request_id
      AND app.is_deleted = FALSE
      AND app.owner_id IS DISTINCT FROM owner_candidate.owner_id
    RETURNING
        app.id,
        app.application_no,
        app.request_id,
        app.owner_id
)
SELECT * FROM updated;

-- 校验一：本次自动修复的开票申请数量。
SELECT COUNT(*) AS updated_invoice_application_count
FROM tmp_updated_invoice_applications;

-- 校验二：本次同步修复的开票审批请求数量。
SELECT COUNT(*) AS updated_invoice_approval_request_count
FROM tmp_updated_invoice_approval_requests;

-- 校验三：本次修复的开票申请人/负责人数量。
SELECT
    (SELECT COUNT(*) FROM tmp_updated_invoice_request_applicants) AS updated_invoice_request_applicant_count,
    (SELECT COUNT(*) FROM tmp_updated_invoice_application_owners) AS updated_invoice_application_owner_count;

-- 校验四：修复后的目标记录是否仍缺少开票主体。
SELECT
    COUNT(*) AS still_missing_after_auto_fix
FROM finance_invoice_applications fia
JOIN tmp_updated_invoice_applications updated
  ON updated.id = fia.id
WHERE fia.invoice_subject_id IS NULL
   OR NULLIF(BTRIM(fia.invoice_subject_name), '') IS NULL
   OR fia.invoice_subject_snapshot IS NULL
   OR fia.invoice_subject_snapshot::text IN ('{}', 'null');

-- 校验五：无法自动修复的开票申请明细，请人工按原因处理。
SELECT
    target.id AS application_id,
    target.application_no,
    target.source_no,
    CASE
        WHEN NOT EXISTS (
            SELECT 1
            FROM tmp_invoice_order_candidates candidate
            WHERE candidate.application_id = target.id
        ) THEN '未找到关联订单'
        WHEN EXISTS (
            SELECT 1
            FROM tmp_invoice_subject_source_candidates source
            LEFT JOIN system_business_subjects subject
              ON subject.id = source.subject_id
             AND subject.is_deleted = FALSE
            WHERE source.application_id = target.id
              AND source.subject_id IS NOT NULL
              AND subject.id IS NULL
        ) THEN '订单主体主数据不存在或已删除'
        WHEN NOT EXISTS (
            SELECT 1
            FROM tmp_invoice_subject_candidates candidate
            WHERE candidate.application_id = target.id
        ) THEN '未能从订单或流水到账账户确定开票主体'
        ELSE '关联订单主体不一致'
    END AS reason,
    STRING_AGG(DISTINCT order_candidate.order_no, ', ' ORDER BY order_candidate.order_no) AS order_nos,
    STRING_AGG(DISTINCT ledger.ledger_no, ', ' ORDER BY ledger.ledger_no) AS ledger_nos,
    STRING_AGG(DISTINCT source.receipt_account_name, ', ' ORDER BY source.receipt_account_name) AS receipt_account_names,
    STRING_AGG(DISTINCT source.subject_id::text, ', ' ORDER BY source.subject_id::text) AS candidate_subject_ids
FROM tmp_invoice_subject_targets target
LEFT JOIN tmp_invoice_resolved_subjects resolved
  ON resolved.application_id = target.id
LEFT JOIN tmp_invoice_order_candidates order_candidate
  ON order_candidate.application_id = target.id
LEFT JOIN tmp_invoice_ledger_candidates ledger
  ON ledger.application_id = target.id
LEFT JOIN tmp_invoice_subject_source_candidates source
  ON source.application_id = target.id
WHERE resolved.application_id IS NULL
GROUP BY target.id, target.application_no, target.source_no
ORDER BY target.id;

-- 校验六：无法自动修复申请人的开票审批请求，请人工按原因处理。
SELECT
    request.id AS request_id,
    request.request_no,
    CASE
        WHEN NOT EXISTS (
            SELECT 1
            FROM tmp_invoice_applicant_order_candidates candidate
            WHERE candidate.request_id = request.id
        ) THEN '未找到关联订单'
        WHEN EXISTS (
            SELECT 1
            FROM tmp_invoice_applicant_order_candidates candidate
            WHERE candidate.request_id = request.id
              AND candidate.owner_id IS NULL
        ) THEN '关联订单缺少负责人'
        ELSE '关联订单负责人不一致'
    END AS reason,
    STRING_AGG(DISTINCT candidate.application_no, ', ' ORDER BY candidate.application_no) AS application_nos,
    STRING_AGG(DISTINCT candidate.order_no, ', ' ORDER BY candidate.order_no) AS order_nos,
    STRING_AGG(DISTINCT candidate.owner_id::text, ', ' ORDER BY candidate.owner_id::text) AS order_owner_ids
FROM finance_invoice_approval_requests request
LEFT JOIN tmp_invoice_request_owner_candidates resolved_owner
  ON resolved_owner.request_id = request.id
LEFT JOIN tmp_invoice_applicant_order_candidates candidate
  ON candidate.request_id = request.id
WHERE request.is_deleted = FALSE
  AND resolved_owner.request_id IS NULL
  AND EXISTS (
      SELECT 1
      FROM finance_invoice_applications app
      WHERE app.request_id = request.id
        AND app.is_deleted = FALSE
  )
GROUP BY request.id, request.request_no
ORDER BY request.id;

COMMIT;
