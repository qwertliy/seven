from __future__ import annotations

from datetime import datetime
from pathlib import Path


def channel_sql_header(output_path: Path, generated_at: datetime) -> str:
    """Return SQL prelude and staging-table definitions for channel migration."""
    return f"""-- 老系统渠道与订单渠道迁移离线导入 SQL
-- 生成方式：PYTHONPATH=sync-service python sync-service/app/main.py sync-channels --output {output_path}
-- 生成时间：{generated_at:%Y-%m-%d %H:%M:%S}
-- 执行方式：psql -v ON_ERROR_STOP=1 -f {output_path.name}
-- 注意：普通 SQL 编辑器通常不支持 COPY FROM stdin 数据段。

BEGIN;
SET LOCAL client_min_messages = warning;

ALTER TABLE system_order_channels ADD COLUMN IF NOT EXISTS entity_id INTEGER;
ALTER TABLE system_order_channels ADD COLUMN IF NOT EXISTS legacy_id INTEGER;
ALTER TABLE system_order_channels ADD COLUMN IF NOT EXISTS source_type VARCHAR(32) NOT NULL DEFAULT 'MANUAL';
ALTER TABLE system_order_channels ADD COLUMN IF NOT EXISTS source_id INTEGER;
ALTER TABLE system_order_channels ADD COLUMN IF NOT EXISTS approval_status VARCHAR(32) NOT NULL DEFAULT 'APPROVED';
ALTER TABLE system_order_channels ADD COLUMN IF NOT EXISTS approval_instance_id INTEGER;

ALTER TABLE system_order_channel_product_prices ADD COLUMN IF NOT EXISTS entity_id INTEGER;
ALTER TABLE system_order_channel_product_prices ADD COLUMN IF NOT EXISTS contract_id INTEGER;
ALTER TABLE system_order_channel_product_prices ADD COLUMN IF NOT EXISTS contract_product_id INTEGER;
ALTER TABLE system_order_channel_product_prices ADD COLUMN IF NOT EXISTS legacy_id INTEGER;
ALTER TABLE system_order_channel_product_prices ADD COLUMN IF NOT EXISTS source_type VARCHAR(32) NOT NULL DEFAULT 'MANUAL';
ALTER TABLE system_order_channel_product_prices ADD COLUMN IF NOT EXISTS source_id INTEGER;

ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS channel_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS channel_assigned_at TIMESTAMPTZ;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS channel_assigned_by INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS legacy_payload JSON;
ALTER TABLE contracts ADD COLUMN IF NOT EXISTS validity_years INTEGER;

CREATE INDEX IF NOT EXISTS ix_system_order_channels_legacy_id ON system_order_channels (legacy_id);
CREATE INDEX IF NOT EXISTS ix_system_order_channels_entity_id ON system_order_channels (entity_id);
CREATE INDEX IF NOT EXISTS ix_system_order_channel_product_prices_legacy_id ON system_order_channel_product_prices (legacy_id);
CREATE INDEX IF NOT EXISTS ix_system_order_channel_product_prices_entity_id ON system_order_channel_product_prices (entity_id);
CREATE INDEX IF NOT EXISTS ix_system_order_channel_product_prices_contract_id ON system_order_channel_product_prices (contract_id);
CREATE INDEX IF NOT EXISTS ix_system_order_channel_product_prices_contract_product_id ON system_order_channel_product_prices (contract_product_id);
CREATE INDEX IF NOT EXISTS ix_c_orders_channel_id ON c_orders (channel_id);

CREATE TEMP TABLE tmp_legacy_channel_source (
    id INTEGER,
    name VARCHAR(255),
    status INTEGER,
    company_type INTEGER,
    source_class_id INTEGER,
    user_id INTEGER,
    plan TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_channel_price_source (
    id INTEGER,
    name VARCHAR(255),
    status INTEGER,
    class_class_id INTEGER,
    source_class_id INTEGER,
    cooperation_money NUMERIC(18, 2),
    money NUMERIC(18, 2),
    ditch_class_id INTEGER,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_channel_student_source (
    id INTEGER,
    source_class_id INTEGER,
    ditch_class_id INTEGER
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_channel_user_source (
    id INTEGER,
    name VARCHAR(128)
) ON COMMIT DROP;

"""


def channel_sql_footer(force: bool) -> str:
    """Return SQL transformation, upsert and verification statements."""
    channel_filter = "" if force else "AND o.channel_id IS NULL"
    return f"""
CREATE TEMP TABLE tmp_legacy_channel_user_map ON COMMIT DROP AS
SELECT old_users.id AS legacy_user_id, MIN(new_users.id)::integer AS user_id
FROM tmp_legacy_channel_user_source old_users
JOIN unified_users new_users ON BTRIM(new_users.real_name) = BTRIM(old_users.name)
WHERE NULLIF(BTRIM(old_users.name), '') IS NOT NULL
  AND new_users.is_deleted = FALSE
GROUP BY old_users.id;

CREATE TEMP TABLE tmp_legacy_channel_normalized ON COMMIT DROP AS
SELECT
    source.id AS legacy_id,
    NULLIF(BTRIM(source.name), '') AS channel_name,
    COALESCE(source.status, 1) AS legacy_status,
    COALESCE(source.company_type, 4) AS company_type,
    CASE COALESCE(source.company_type, 4)
        WHEN 1 THEN 'PRIVATE_ENTERPRISE'
        WHEN 2 THEN 'STATE_OWNED_ENTERPRISE'
        WHEN 3 THEN 'SOCIAL_ORGANIZATION'
        ELSE 'INDIVIDUAL'
    END AS channel_type,
    CASE COALESCE(source.company_type, 4)
        WHEN 1 THEN 'ENTERPRISE'
        WHEN 2 THEN 'ENTERPRISE'
        WHEN 3 THEN 'SOCIAL_ORGANIZATION'
        ELSE 'INDIVIDUAL'
    END AS entity_type,
    users.user_id AS owner_id,
    source.plan,
    source.created_at,
    COALESCE(source.updated_at, source.created_at) AS updated_at,
    COALESCE(price_sums.amount, 0)::numeric(18, 2) AS amount
FROM tmp_legacy_channel_source source
LEFT JOIN tmp_legacy_channel_user_map users ON users.legacy_user_id = source.user_id
LEFT JOIN (
    SELECT ditch_class_id, SUM(COALESCE(money, cooperation_money, 0))::numeric(18, 2) AS amount
    FROM tmp_legacy_channel_price_source
    WHERE ditch_class_id IS NOT NULL
    GROUP BY ditch_class_id
) price_sums ON price_sums.ditch_class_id = source.id
WHERE NULLIF(BTRIM(source.name), '') IS NOT NULL;

UPDATE enterprise_customers enterprise
SET owner_id = COALESCE(enterprise.owner_id, normalized.owner_id),
    status = 'ACTIVE',
    is_deleted = FALSE,
    remark = COALESCE(enterprise.remark, normalized.plan),
    updated_by = 1,
    updated_at = COALESCE(normalized.updated_at, NOW())
FROM tmp_legacy_channel_normalized normalized
WHERE normalized.entity_type = 'ENTERPRISE'
  AND BTRIM(enterprise.enterprise_name) = normalized.channel_name
  AND enterprise.is_deleted = FALSE;

INSERT INTO enterprise_customers (
    enterprise_name, owner_id, status, is_deleted, created_by, updated_by,
    remark, created_at, updated_at
)
SELECT normalized.channel_name, normalized.owner_id, 'ACTIVE', FALSE, 1, 1,
       normalized.plan, COALESCE(normalized.created_at, NOW()), COALESCE(normalized.updated_at, NOW())
FROM tmp_legacy_channel_normalized normalized
WHERE normalized.entity_type = 'ENTERPRISE'
  AND NOT EXISTS (
      SELECT 1
      FROM enterprise_customers enterprise
      WHERE BTRIM(enterprise.enterprise_name) = normalized.channel_name
        AND enterprise.is_deleted = FALSE
  );

CREATE TEMP TABLE tmp_legacy_channel_enterprise_map ON COMMIT DROP AS
SELECT normalized.legacy_id, MIN(enterprise.id)::integer AS enterprise_id
FROM tmp_legacy_channel_normalized normalized
JOIN enterprise_customers enterprise
  ON normalized.entity_type = 'ENTERPRISE'
 AND BTRIM(enterprise.enterprise_name) = normalized.channel_name
 AND enterprise.is_deleted = FALSE
GROUP BY normalized.legacy_id;

CREATE TEMP TABLE tmp_legacy_channel_entity_payload ON COMMIT DROP AS
SELECT
    normalized.*,
    enterprise.enterprise_id,
    CASE normalized.entity_type
        WHEN 'ENTERPRISE' THEN 'QDSJENTL' || LPAD(normalized.legacy_id::text, 6, '0')
        WHEN 'SOCIAL_ORGANIZATION' THEN 'QDSJSOL' || LPAD(normalized.legacy_id::text, 6, '0')
        ELSE 'QDSJINDL' || LPAD(normalized.legacy_id::text, 6, '0')
    END AS entity_code
FROM tmp_legacy_channel_normalized normalized
LEFT JOIN tmp_legacy_channel_enterprise_map enterprise ON enterprise.legacy_id = normalized.legacy_id;

WITH matched AS (
    SELECT DISTINCT ON (payload.legacy_id)
        payload.*, entity.id AS entity_id
    FROM tmp_legacy_channel_entity_payload payload
    JOIN contract_entities entity ON entity.is_deleted = FALSE
     AND (
        (payload.entity_type = 'ENTERPRISE' AND entity.entity_type = 'ENTERPRISE' AND entity.enterprise_id = payload.enterprise_id)
        OR (payload.entity_type = 'SOCIAL_ORGANIZATION' AND entity.entity_type = 'SOCIAL_ORGANIZATION' AND BTRIM(entity.organization_name) = payload.channel_name)
        OR (payload.entity_type = 'INDIVIDUAL' AND entity.entity_type = 'INDIVIDUAL' AND BTRIM(entity.person_name) = payload.channel_name)
     )
    ORDER BY payload.legacy_id, entity.id
)
UPDATE contract_entities entity
SET entity_name = matched.channel_name,
    enterprise_id = COALESCE(entity.enterprise_id, matched.enterprise_id),
    organization_name = COALESCE(CASE WHEN matched.entity_type = 'SOCIAL_ORGANIZATION' THEN matched.channel_name END, entity.organization_name),
    person_name = COALESCE(CASE WHEN matched.entity_type = 'INDIVIDUAL' THEN matched.channel_name END, entity.person_name),
    contact_name = COALESCE(entity.contact_name, CASE WHEN matched.entity_type = 'INDIVIDUAL' THEN matched.channel_name END),
    source_type = 'LEGACY_DITCH',
    source_id = COALESCE(entity.source_id, matched.legacy_id),
    legacy_channel_id = COALESCE(entity.legacy_channel_id, matched.legacy_id),
    status = 'ACTIVE',
    owner_id = COALESCE(entity.owner_id, matched.owner_id),
    is_deleted = FALSE,
    remark = COALESCE(entity.remark, matched.plan),
    updated_by = 1,
    updated_at = COALESCE(matched.updated_at, NOW())
FROM matched
WHERE entity.id = matched.entity_id;

INSERT INTO contract_entities (
    entity_code, entity_type, entity_name, enterprise_id, person_name,
    organization_name, contact_name, source_type, source_id, legacy_channel_id,
    status, owner_id, is_deleted, created_by, updated_by, remark, created_at, updated_at
)
SELECT payload.entity_code, payload.entity_type, payload.channel_name, payload.enterprise_id,
       CASE WHEN payload.entity_type = 'INDIVIDUAL' THEN payload.channel_name END,
       CASE WHEN payload.entity_type = 'SOCIAL_ORGANIZATION' THEN payload.channel_name END,
       CASE WHEN payload.entity_type = 'INDIVIDUAL' THEN payload.channel_name END,
       'LEGACY_DITCH', payload.legacy_id, payload.legacy_id,
       'ACTIVE', payload.owner_id, FALSE, 1, 1, payload.plan,
       COALESCE(payload.created_at, NOW()), COALESCE(payload.updated_at, NOW())
FROM tmp_legacy_channel_entity_payload payload
WHERE NOT EXISTS (
    SELECT 1
    FROM contract_entities entity
    WHERE entity.is_deleted = FALSE
      AND (
        (payload.entity_type = 'ENTERPRISE' AND entity.entity_type = 'ENTERPRISE' AND entity.enterprise_id = payload.enterprise_id)
        OR (payload.entity_type = 'SOCIAL_ORGANIZATION' AND entity.entity_type = 'SOCIAL_ORGANIZATION' AND BTRIM(entity.organization_name) = payload.channel_name)
        OR (payload.entity_type = 'INDIVIDUAL' AND entity.entity_type = 'INDIVIDUAL' AND BTRIM(entity.person_name) = payload.channel_name)
      )
)
ON CONFLICT (entity_code) DO UPDATE SET
    entity_name = EXCLUDED.entity_name,
    enterprise_id = COALESCE(contract_entities.enterprise_id, EXCLUDED.enterprise_id),
    organization_name = COALESCE(EXCLUDED.organization_name, contract_entities.organization_name),
    person_name = COALESCE(EXCLUDED.person_name, contract_entities.person_name),
    contact_name = COALESCE(contract_entities.contact_name, EXCLUDED.contact_name),
    source_type = 'LEGACY_DITCH',
    source_id = COALESCE(contract_entities.source_id, EXCLUDED.source_id),
    legacy_channel_id = COALESCE(contract_entities.legacy_channel_id, EXCLUDED.legacy_channel_id),
    status = 'ACTIVE',
    owner_id = COALESCE(contract_entities.owner_id, EXCLUDED.owner_id),
    is_deleted = FALSE,
    remark = COALESCE(contract_entities.remark, EXCLUDED.remark),
    updated_by = 1,
    updated_at = EXCLUDED.updated_at;

CREATE TEMP TABLE tmp_legacy_channel_entity_map ON COMMIT DROP AS
SELECT DISTINCT ON (payload.legacy_id)
    payload.*,
    entity.id::integer AS entity_id
FROM tmp_legacy_channel_entity_payload payload
JOIN contract_entities entity ON entity.is_deleted = FALSE
 AND (
    entity.entity_code = payload.entity_code
    OR (payload.entity_type = 'ENTERPRISE' AND entity.entity_type = 'ENTERPRISE' AND entity.enterprise_id = payload.enterprise_id)
    OR (payload.entity_type = 'SOCIAL_ORGANIZATION' AND entity.entity_type = 'SOCIAL_ORGANIZATION' AND BTRIM(entity.organization_name) = payload.channel_name)
    OR (payload.entity_type = 'INDIVIDUAL' AND entity.entity_type = 'INDIVIDUAL' AND BTRIM(entity.person_name) = payload.channel_name)
 )
ORDER BY payload.legacy_id, entity.id;

CREATE TEMP TABLE tmp_legacy_channel_contract_payload ON COMMIT DROP AS
SELECT
    entity_map.*,
    'HTLSQD' || LPAD(entity_map.legacy_id::text, 6, '0') AS contract_no,
    entity_map.channel_name || '历史渠道合同' AS contract_name
FROM tmp_legacy_channel_entity_map entity_map;

UPDATE contracts contract
SET legacy_id = payload.legacy_id,
    contract_name = payload.contract_name,
    contract_type = '渠道合同',
    entity_id = payload.entity_id,
    contract_subject_type = payload.entity_type,
    entity_name_snapshot = payload.channel_name,
    entity_contact_snapshot = '{{}}'::json,
    enterprise_id = payload.enterprise_id,
    amount = payload.amount,
    currency = 'CNY',
    sign_method = '历史迁移',
    status = 'APPROVED',
    validity_years = NULL,
    owner_id = COALESCE(contract.owner_id, payload.owner_id),
    attachments = '[]'::json,
    is_deleted = FALSE,
    remark = payload.plan,
    updated_by = 1,
    updated_at = COALESCE(payload.updated_at, NOW())
FROM tmp_legacy_channel_contract_payload payload
WHERE contract.contract_no = payload.contract_no
  AND contract.is_deleted = FALSE;

INSERT INTO contracts (
    legacy_id, contract_no, contract_name, contract_type, entity_id,
    contract_subject_type, entity_name_snapshot, entity_contact_snapshot,
    enterprise_id, amount, currency, sign_method, status, validity_years, owner_id,
    attachments, is_deleted, created_by, updated_by, remark, created_at, updated_at
)
SELECT payload.legacy_id, payload.contract_no, payload.contract_name, '渠道合同', payload.entity_id,
       payload.entity_type, payload.channel_name, '{{}}'::json,
       payload.enterprise_id, payload.amount, 'CNY', '历史迁移', 'APPROVED', NULL, payload.owner_id,
       '[]'::json, FALSE, 1, 1, payload.plan,
       COALESCE(payload.created_at, NOW()), COALESCE(payload.updated_at, NOW())
FROM tmp_legacy_channel_contract_payload payload
WHERE NOT EXISTS (
    SELECT 1
    FROM contracts contract
    WHERE contract.contract_no = payload.contract_no
      AND contract.is_deleted = FALSE
);

CREATE TEMP TABLE tmp_legacy_channel_contract_map ON COMMIT DROP AS
SELECT DISTINCT ON (payload.legacy_id)
    payload.*,
    contract.id::integer AS contract_id
FROM tmp_legacy_channel_contract_payload payload
JOIN contracts contract ON contract.contract_no = payload.contract_no AND contract.is_deleted = FALSE
ORDER BY payload.legacy_id, contract.id;

WITH approval_definition AS (
    SELECT d.id AS definition_id, d.current_version_id AS version_id, d.feishu_approval_code
    FROM approval_definitions d
    WHERE d.biz_type = 'crm_contract'
      AND d.status = 'ACTIVE'
      AND d.current_version_id IS NOT NULL
      AND d.is_deleted = FALSE
    ORDER BY d.id ASC
    LIMIT 1
),
matched AS (
    SELECT instance.id, contract_map.updated_at
    FROM tmp_legacy_channel_contract_map contract_map
    JOIN approval_instances instance
      ON instance.biz_type = 'crm_contract'
     AND instance.biz_id = contract_map.contract_id
     AND instance.is_deleted = FALSE
)
UPDATE approval_instances instance
SET status = 'APPROVED',
    current_node_key = 'legacy_approved',
    current_node_name = '历史迁移审批通过',
    latest_action = 'AUTO_APPROVE',
    latest_action_at = COALESCE(instance.latest_action_at, CAST(COALESCE(matched.updated_at, NOW()) AS TEXT)),
    finished_at = COALESCE(instance.finished_at, CAST(COALESCE(matched.updated_at, NOW()) AS TEXT)),
    updated_by = 1,
    updated_at = NOW()
FROM matched
WHERE instance.id = matched.id
  AND EXISTS (SELECT 1 FROM approval_definition);

WITH approval_definition AS (
    SELECT d.id AS definition_id, d.current_version_id AS version_id, d.feishu_approval_code
    FROM approval_definitions d
    WHERE d.biz_type = 'crm_contract'
      AND d.status = 'ACTIVE'
      AND d.current_version_id IS NOT NULL
      AND d.is_deleted = FALSE
    ORDER BY d.id ASC
    LIMIT 1
),
missing AS (
    SELECT contract_map.*, approval_definition.definition_id, approval_definition.version_id, approval_definition.feishu_approval_code
    FROM tmp_legacy_channel_contract_map contract_map
    CROSS JOIN approval_definition
    WHERE NOT EXISTS (
        SELECT 1
        FROM approval_instances instance
        WHERE instance.biz_type = 'crm_contract'
          AND instance.biz_id = contract_map.contract_id
          AND instance.is_deleted = FALSE
    )
)
INSERT INTO approval_instances (
    instance_no, definition_id, version_id, biz_type, biz_id, biz_code,
    title, status, current_node_key, current_node_name, applicant_id,
    applicant_department_id, submit_source, snapshot_json, variables_json,
    latest_action, latest_action_at, feishu_approval_code, submitted_at,
    finished_at, is_deleted, created_by, updated_by, created_at, updated_at
)
SELECT
    'APLS' || missing.contract_no,
    missing.definition_id,
    missing.version_id,
    'crm_contract',
    missing.contract_id,
    missing.contract_no,
    '合同审批 - ' || missing.contract_no || ' - ' || COALESCE(missing.contract_name, '-'),
    'APPROVED',
    'legacy_approved',
    '历史迁移审批通过',
    COALESCE(missing.owner_id, 1),
    NULL,
    'MIGRATION',
    jsonb_build_object(
        'contractNo', missing.contract_no,
        'contractName', missing.contract_name,
        'contractType', '渠道合同',
        'subjectType', missing.entity_type,
        'entityName', missing.channel_name,
        'entityType', missing.entity_type,
        'amount', missing.amount,
        'currency', 'CNY',
        'signMethod', '历史迁移',
        'attachmentCount', 0,
        'attachments', '[]'::jsonb,
        'products', COALESCE(products.items, '[]'::jsonb),
        'remark', missing.plan,
        'applicantName', COALESCE(user_names.real_name, '历史迁移')
    )::json,
    jsonb_build_object(
        'amount', COALESCE(missing.amount, 0),
        'contractType', '渠道合同',
        'entityId', missing.entity_id,
        'subjectType', missing.entity_type,
        'applicantId', COALESCE(missing.owner_id, 1),
        'validityYears', NULL
    )::json,
    'AUTO_APPROVE',
    CAST(COALESCE(missing.updated_at, NOW()) AS TEXT),
    missing.feishu_approval_code,
    CAST(COALESCE(missing.updated_at, NOW()) AS TEXT),
    CAST(COALESCE(missing.updated_at, NOW()) AS TEXT),
    FALSE,
    1,
    1,
    COALESCE(missing.updated_at, NOW()),
    COALESCE(missing.updated_at, NOW())
FROM missing
LEFT JOIN unified_users user_names ON user_names.id = COALESCE(missing.owner_id, 1)
LEFT JOIN LATERAL (
    SELECT jsonb_agg(
        jsonb_build_object(
            'productNameSnapshot', product.product_name_snapshot,
            'productPrice', product.product_price,
            'contractPrice', product.contract_price,
            'channelBasePrice', product.channel_base_price,
            'remark', product.remark
        )
        ORDER BY product.sort ASC, product.id ASC
    ) AS items
    FROM contract_products product
    WHERE product.contract_id = missing.contract_id
      AND product.is_deleted = FALSE
) products ON TRUE
ON CONFLICT (instance_no) DO NOTHING;

INSERT INTO approval_action_logs (
    instance_id, task_id, action, operator_id, operator_name, from_status,
    to_status, comment, extra_json, is_deleted, created_by, updated_by,
    created_at, updated_at
)
SELECT instance.id, NULL, 'AUTO_APPROVE', COALESCE(contract_map.owner_id, 1), '历史迁移', 'RUNNING',
       'APPROVED', '历史渠道合同迁移，自动标记为审批通过',
       jsonb_build_object('source', 'LEGACY_DITCH', 'contractNo', contract_map.contract_no)::json,
       FALSE, 1, 1, COALESCE(contract_map.updated_at, NOW()), COALESCE(contract_map.updated_at, NOW())
FROM tmp_legacy_channel_contract_map contract_map
JOIN approval_instances instance
  ON instance.biz_type = 'crm_contract'
 AND instance.biz_id = contract_map.contract_id
 AND instance.is_deleted = FALSE
WHERE NOT EXISTS (
    SELECT 1
    FROM approval_action_logs logs
    WHERE logs.instance_id = instance.id
      AND logs.action = 'AUTO_APPROVE'
      AND logs.comment = '历史渠道合同迁移，自动标记为审批通过'
      AND logs.is_deleted = FALSE
);

CREATE TEMP TABLE tmp_legacy_channel_final ON COMMIT DROP AS
SELECT
    contract_map.*,
    CASE contract_map.entity_type
        WHEN 'ENTERPRISE' THEN 'QDENTC' || LPAD(contract_map.entity_id::text, 6, '0')
        WHEN 'SOCIAL_ORGANIZATION' THEN 'QDSOC' || LPAD(contract_map.entity_id::text, 6, '0')
        ELSE 'QDINDC' || LPAD(contract_map.entity_id::text, 6, '0')
    END AS channel_code,
    'QD' || CASE contract_map.channel_type
        WHEN 'PRIVATE_ENTERPRISE' THEN 'PE'
        WHEN 'STATE_OWNED_ENTERPRISE' THEN 'SOE'
        WHEN 'SOCIAL_ORGANIZATION' THEN 'SO'
        WHEN 'INDIVIDUAL' THEN 'IND'
        ELSE 'GEN'
    END || 'L' || LPAD(contract_map.legacy_id::text, 6, '0') AS legacy_channel_code,
    CASE WHEN contract_map.legacy_status = 1 THEN 'ACTIVE' ELSE 'DISABLED' END AS channel_status
FROM tmp_legacy_channel_contract_map contract_map;

WITH matched AS (
    SELECT DISTINCT ON (final.legacy_id)
        final.*, channel.id AS channel_id
    FROM tmp_legacy_channel_final final
    JOIN system_order_channels channel ON channel.is_deleted = FALSE
     AND (
        channel.entity_id = final.entity_id
        OR (channel.source_type = 'LEGACY_DITCH' AND channel.legacy_id = final.legacy_id)
        OR channel.channel_code IN (final.channel_code, final.legacy_channel_code)
     )
    ORDER BY final.legacy_id, channel.id
)
UPDATE system_order_channels channel
SET entity_id = matched.entity_id,
    legacy_id = COALESCE(channel.legacy_id, matched.legacy_id),
    channel_name = matched.channel_name,
    channel_type = matched.channel_type,
    source_type = 'CONTRACT_ENTITY',
    source_id = matched.entity_id,
    is_system = TRUE,
    approval_status = 'APPROVED',
    status = matched.channel_status,
    is_deleted = FALSE,
    remark = COALESCE(channel.remark, matched.plan),
    updated_by = 1,
    updated_at = COALESCE(matched.updated_at, NOW())
FROM matched
WHERE channel.id = matched.channel_id;

INSERT INTO system_order_channels (
    entity_id, legacy_id, channel_code, channel_name, channel_type,
    source_type, source_id, is_system, approval_status, status,
    remark, is_deleted, created_by, updated_by, created_at, updated_at
)
SELECT final.entity_id, final.legacy_id, final.channel_code, final.channel_name, final.channel_type,
       'CONTRACT_ENTITY', final.entity_id, TRUE, 'APPROVED', final.channel_status,
       final.plan, FALSE, 1, 1, COALESCE(final.created_at, NOW()), COALESCE(final.updated_at, NOW())
FROM tmp_legacy_channel_final final
WHERE NOT EXISTS (
    SELECT 1
    FROM system_order_channels channel
    WHERE channel.is_deleted = FALSE
      AND (
        channel.entity_id = final.entity_id
        OR (channel.source_type = 'LEGACY_DITCH' AND channel.legacy_id = final.legacy_id)
        OR channel.channel_code IN (final.channel_code, final.legacy_channel_code)
      )
)
ON CONFLICT (channel_code) DO UPDATE SET
    entity_id = EXCLUDED.entity_id,
    legacy_id = COALESCE(system_order_channels.legacy_id, EXCLUDED.legacy_id),
    channel_name = EXCLUDED.channel_name,
    channel_type = EXCLUDED.channel_type,
    source_type = 'CONTRACT_ENTITY',
    source_id = EXCLUDED.source_id,
    is_system = TRUE,
    approval_status = 'APPROVED',
    status = EXCLUDED.status,
    is_deleted = FALSE,
    remark = COALESCE(system_order_channels.remark, EXCLUDED.remark),
    updated_by = 1,
    updated_at = EXCLUDED.updated_at;

CREATE TEMP TABLE tmp_legacy_channel_map ON COMMIT DROP AS
SELECT DISTINCT ON (final.legacy_id)
    final.legacy_id,
    final.entity_id,
    final.contract_id,
    channel.id::integer AS channel_id
FROM tmp_legacy_channel_final final
JOIN system_order_channels channel ON channel.is_deleted = FALSE
 AND (
    channel.entity_id = final.entity_id
    OR (channel.source_type = 'LEGACY_DITCH' AND channel.legacy_id = final.legacy_id)
    OR channel.channel_code IN (final.channel_code, final.legacy_channel_code)
 )
ORDER BY final.legacy_id, channel.id;

CREATE TEMP TABLE tmp_legacy_channel_product_map ON COMMIT DROP AS
SELECT DISTINCT ON (COALESCE(product.legacy_class_id, product.id))
    COALESCE(product.legacy_class_id, product.id)::integer AS legacy_class_id,
    product.id::integer AS product_id,
    product.product_name,
    product.sale_price,
    product.original_price
FROM course_products product
WHERE product.is_deleted = FALSE
ORDER BY COALESCE(product.legacy_class_id, product.id), (product.legacy_class_id IS NULL), product.id;

CREATE TEMP TABLE tmp_legacy_channel_price_payload ON COMMIT DROP AS
SELECT DISTINCT ON (channel_map.channel_id, product_map.product_id)
    price.id AS legacy_price_id,
    channel_map.channel_id,
    channel_map.entity_id,
    channel_map.contract_id,
    product_map.product_id,
    product_map.product_name,
    COALESCE(product_map.sale_price, product_map.original_price, 0)::numeric(18, 2) AS product_price,
    COALESCE(price.money, price.cooperation_money, 0)::numeric(18, 2) AS contract_price,
    COALESCE(price.cooperation_money, price.money, 0)::numeric(18, 2) AS base_price,
    CASE WHEN COALESCE(price.status, 1) = 1 THEN 'ACTIVE' ELSE 'DISABLED' END AS status,
    price.created_at,
    COALESCE(price.updated_at, price.created_at) AS updated_at
FROM tmp_legacy_channel_price_source price
JOIN tmp_legacy_channel_map channel_map ON channel_map.legacy_id = price.ditch_class_id
JOIN tmp_legacy_channel_product_map product_map ON product_map.legacy_class_id = price.class_class_id
ORDER BY channel_map.channel_id, product_map.product_id, price.id DESC;

INSERT INTO contract_products (
    contract_id, product_id, product_name_snapshot, product_price,
    contract_price, channel_base_price, quantity, sort, is_deleted,
    created_by, updated_by, created_at, updated_at
)
SELECT payload.contract_id, payload.product_id, payload.product_name, payload.product_price,
       payload.contract_price, payload.base_price, 1, payload.legacy_price_id, FALSE,
       1, 1, NOW(), COALESCE(payload.updated_at, NOW())
FROM tmp_legacy_channel_price_payload payload
ON CONFLICT (contract_id, product_id)
DO UPDATE SET
    product_name_snapshot = EXCLUDED.product_name_snapshot,
    product_price = EXCLUDED.product_price,
    contract_price = EXCLUDED.contract_price,
    channel_base_price = EXCLUDED.channel_base_price,
    quantity = 1,
    sort = EXCLUDED.sort,
    is_deleted = FALSE,
    updated_by = 1,
    updated_at = EXCLUDED.updated_at;

CREATE TEMP TABLE tmp_legacy_channel_contract_product_map ON COMMIT DROP AS
SELECT payload.*, product.id::integer AS contract_product_id
FROM tmp_legacy_channel_price_payload payload
JOIN contract_products product
  ON product.contract_id = payload.contract_id
 AND product.product_id = payload.product_id
 AND product.is_deleted = FALSE;

INSERT INTO system_order_channel_product_prices (
    legacy_id, channel_id, entity_id, contract_id, contract_product_id,
    product_id, product_name_snapshot, base_price, source_type, source_id,
    status, is_deleted, created_by, updated_by, created_at, updated_at
)
SELECT payload.legacy_price_id, payload.channel_id, payload.entity_id, payload.contract_id, payload.contract_product_id,
       payload.product_id, payload.product_name, payload.base_price, 'B_CONTRACT_PRODUCT', payload.contract_product_id,
       payload.status, FALSE, 1, 1, COALESCE(payload.created_at, NOW()), COALESCE(payload.updated_at, NOW())
FROM tmp_legacy_channel_contract_product_map payload
ON CONFLICT (channel_id, product_id)
DO UPDATE SET
    legacy_id = EXCLUDED.legacy_id,
    entity_id = EXCLUDED.entity_id,
    contract_id = EXCLUDED.contract_id,
    contract_product_id = EXCLUDED.contract_product_id,
    product_name_snapshot = EXCLUDED.product_name_snapshot,
    base_price = EXCLUDED.base_price,
    source_type = 'B_CONTRACT_PRODUCT',
    source_id = EXCLUDED.source_id,
    status = EXCLUDED.status,
    is_deleted = FALSE,
    updated_by = 1,
    updated_at = EXCLUDED.updated_at;

UPDATE c_orders o
SET channel_id = NULL,
    channel_assigned_at = NULL,
    channel_assigned_by = NULL,
    updated_at = NOW(),
    updated_by = 1
FROM tmp_legacy_channel_student_source student
WHERE o.source_type = 'legacy_student'
  AND o.source_id = student.id
  AND o.is_deleted = FALSE
  AND student.source_class_id IS DISTINCT FROM 3
  AND o.channel_id IS NOT NULL;

UPDATE c_orders o
SET channel_id = channel_map.channel_id,
    channel_assigned_at = COALESCE(o.channel_assigned_at, NOW()),
    channel_assigned_by = COALESCE(o.channel_assigned_by, 1),
    legacy_payload = (
        COALESCE(o.legacy_payload::jsonb, '{{}}'::jsonb)
        || jsonb_build_object('ditch_class_id', student.ditch_class_id)
    )::json,
    updated_at = NOW(),
    updated_by = 1
FROM tmp_legacy_channel_student_source student
JOIN tmp_legacy_channel_map channel_map ON channel_map.legacy_id = student.ditch_class_id
WHERE o.source_type = 'legacy_student'
  AND o.source_id = student.id
  AND o.is_deleted = FALSE
  AND student.source_class_id = 3
  AND student.ditch_class_id IS NOT NULL
  {channel_filter};

SELECT 'source_channels' AS metric, COUNT(*)::text AS value FROM tmp_legacy_channel_source
UNION ALL
SELECT 'target_entities', COUNT(*)::text FROM contract_entities WHERE source_type = 'LEGACY_DITCH' AND is_deleted = FALSE
UNION ALL
SELECT 'target_contracts', COUNT(*)::text FROM contracts WHERE contract_no LIKE 'HTLSQD%' AND is_deleted = FALSE
UNION ALL
SELECT 'target_channels', COUNT(*)::text FROM system_order_channels WHERE source_type = 'CONTRACT_ENTITY' AND entity_id IS NOT NULL AND is_deleted = FALSE
UNION ALL
SELECT 'source_prices', COUNT(*)::text FROM tmp_legacy_channel_price_source
UNION ALL
SELECT 'target_prices', COUNT(*)::text FROM system_order_channel_product_prices WHERE source_type = 'B_CONTRACT_PRODUCT' AND contract_product_id IS NOT NULL AND legacy_id IS NOT NULL AND is_deleted = FALSE
UNION ALL
SELECT 'source_student_channel_rows', COUNT(*)::text FROM tmp_legacy_channel_student_source
UNION ALL
SELECT 'source_student_channel_eligible_rows', COUNT(*)::text FROM tmp_legacy_channel_student_source WHERE source_class_id = 3 AND ditch_class_id IS NOT NULL
UNION ALL
SELECT 'linked_legacy_student_orders', COUNT(*)::text FROM c_orders WHERE source_type = 'legacy_student' AND channel_id IS NOT NULL AND is_deleted = FALSE
UNION ALL
SELECT 'duplicate_price_rows_skipped', COALESCE(SUM(row_count - 1), 0)::text
FROM (
    SELECT channel_map.channel_id, product_map.product_id, COUNT(*) AS row_count
    FROM tmp_legacy_channel_price_source price
    JOIN tmp_legacy_channel_map channel_map ON channel_map.legacy_id = price.ditch_class_id
    JOIN tmp_legacy_channel_product_map product_map ON product_map.legacy_class_id = price.class_class_id
    GROUP BY channel_map.channel_id, product_map.product_id
    HAVING COUNT(*) > 1
) duplicate_prices
UNION ALL
SELECT 'missing_price_products', COUNT(*)::text
FROM tmp_legacy_channel_price_source price
JOIN tmp_legacy_channel_map channel_map ON channel_map.legacy_id = price.ditch_class_id
LEFT JOIN tmp_legacy_channel_product_map product_map ON product_map.legacy_class_id = price.class_class_id
WHERE product_map.product_id IS NULL
UNION ALL
SELECT 'missing_student_channels', COUNT(*)::text
FROM tmp_legacy_channel_student_source student
LEFT JOIN tmp_legacy_channel_map channel_map ON channel_map.legacy_id = student.ditch_class_id
WHERE student.source_class_id = 3
  AND student.ditch_class_id IS NOT NULL
  AND channel_map.channel_id IS NULL;

COMMIT;
"""
