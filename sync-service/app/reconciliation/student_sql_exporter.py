from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.progress import ProgressReporter, sync_stage
from app.reconciliation.student_migrator import (
    ENROLLMENT_STATUS_MAP,
    EXAM_NEXT_ACTION_MAP,
    EXAM_STATUS_MAP,
    LEGACY_MATERIAL_FIELD_CONFIGS,
    STUDENT_ORDER_TYPE_MAP,
    StudentMigrationSummary,
    _certificate_status,
    _clean_legacy_student_name,
    _clean_text,
    _dt_text,
    _fetchall,
    _first_row,
    _gender,
    _json_dumps,
    _legacy_material_files,
    _legacy_payload,
    _legacy_student_groups,
    _legacy_student_no,
    _legacy_student_order_no,
    _legacy_user_real_name_map,
    _material_snapshot,
    _most_common_identity,
    _most_common_phone,
    _normalize_identity_no,
    _normalize_phone,
    _order_status,
    _product_map,
    _refund_status,
    _scalar,
    _source_owner_map,
    _standard_class_map,
    _student_order_payment_amounts,
    _student_source_url,
    _student_status,
    _target_reserved_student_phones,
    _latest_row,
    _legacy_education_level,
    LEGACY_ORDER_DEFAULT_SITE_ID,
    LEGACY_ORDER_DEFAULT_SITE_NAME,
)


STUDENT_STAGE_COLUMNS = [
    "phone",
    "student_no",
    "student_name",
    "id_card_no",
    "gender",
    "age",
    "education_level",
    "region",
    "company_name",
    "company_post",
    "contact_address",
    "student_status",
    "first_enrolled_at",
    "last_enrolled_at",
    "order_count",
    "source_owner_id",
    "source_type",
    "source_detail",
    "legacy_primary_student_id",
    "legacy_student_ids",
    "remark",
    "created_at",
    "updated_at",
]

CUSTOMER_STAGE_COLUMNS = [
    "phone",
    "customer_name",
    "owner_id",
    "sex",
    "age",
    "company_name",
    "remark",
    "created_at",
    "updated_at",
]

ORDER_STAGE_COLUMNS = [
    "student_phone",
    "order_no",
    "customer_name",
    "phone",
    "owner_id",
    "source_owner_id",
    "product_id",
    "product_name",
    "course_name",
    "certificate_type",
    "certificate_id",
    "certificate_name",
    "amount",
    "paid_amount",
    "payment_status",
    "status",
    "source_id",
    "legacy_student_id",
    "legacy_student_num",
    "legacy_class_id",
    "enrollment_status",
    "student_order_type",
    "exam_status",
    "exam_next_action",
    "certificate_status",
    "receivable_amount",
    "unpaid_amount",
    "paid_at",
    "invoice_status",
    "refund_status",
    "teacher_id",
    "recruiter_id",
    "teaching_class_id",
    "apply_time",
    "certificate_number",
    "student_material_snapshot",
    "legacy_payload",
    "remark",
    "created_at",
    "updated_at",
]

MATERIAL_STAGE_COLUMNS = [
    "legacy_student_id",
    "field_code",
    "field_name",
    "file_items",
    "submitted_at",
    "created_at",
    "updated_at",
]

STAGE_COLUMNS = {
    "tmp_legacy_student_migration_students": STUDENT_STAGE_COLUMNS,
    "tmp_legacy_student_migration_customers": CUSTOMER_STAGE_COLUMNS,
    "tmp_legacy_student_migration_orders": ORDER_STAGE_COLUMNS,
    "tmp_legacy_student_migration_materials": MATERIAL_STAGE_COLUMNS,
}


class StudentOrderSqlWriter:
    """Write one PostgreSQL SQL file with COPY-backed staging data."""

    def __init__(self, output_path: Path) -> None:
        self.output_path = output_path
        self._handle = output_path.open("w", encoding="utf-8", newline="\n")
        self._current_table: str | None = None
        self.counts: dict[str, int] = defaultdict(int)

    def close(self) -> None:
        """Close the SQL output handle."""
        if self._current_table is not None:
            self.end_copy()
        self._handle.close()

    def write_header(self, min_legacy_student_id: int | None) -> None:
        """Write SQL prelude, schema guards and staging-table definitions."""
        default_site_name = LEGACY_ORDER_DEFAULT_SITE_NAME.replace("'", "''")
        default_site_id = LEGACY_ORDER_DEFAULT_SITE_ID
        self._handle.write(
            f"""-- 学员与订单迁移离线导入 SQL
-- 生成方式：PYTHONPATH=sync-service python sync-service/app/main.py sync-students
-- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}
-- 执行方式：psql -v ON_ERROR_STOP=1 -f {self.output_path.name}
-- 注意：普通 SQL 编辑器通常不支持 COPY FROM stdin 数据段。

BEGIN;
SET LOCAL client_min_messages = warning;

CREATE TABLE IF NOT EXISTS students (
    id SERIAL PRIMARY KEY,
    student_no VARCHAR(64) NOT NULL UNIQUE,
    student_name VARCHAR(64) NOT NULL,
    phone VARCHAR(32) NOT NULL UNIQUE,
    id_card_no VARCHAR(32),
    gender VARCHAR(16) NOT NULL DEFAULT '0',
    age INTEGER,
    wechat VARCHAR(128),
    education_level VARCHAR(64),
    region VARCHAR(255),
    company_name VARCHAR(128),
    company_post VARCHAR(128),
    contact_address VARCHAR(255),
    student_status VARCHAR(32) NOT NULL DEFAULT 'ACTIVE',
    latest_order_id INTEGER,
    first_enrolled_at TIMESTAMPTZ,
    last_enrolled_at TIMESTAMPTZ,
    order_count INTEGER NOT NULL DEFAULT 0,
    owner_id INTEGER,
    recruiter_id INTEGER,
    source_owner_id INTEGER,
    source_type VARCHAR(64),
    source_detail VARCHAR(255),
    legacy_primary_student_id INTEGER,
    legacy_student_ids JSONB,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    created_by INTEGER,
    updated_by INTEGER,
    remark TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS student_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS legacy_student_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS legacy_student_num VARCHAR(64);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS legacy_class_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS certificate_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS certificate_name VARCHAR(200);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS enrollment_status VARCHAR(32);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS student_order_type VARCHAR(32);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS exam_status VARCHAR(32);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS exam_next_action VARCHAR(32);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS certificate_status VARCHAR(32);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS certificate_receiver_type VARCHAR(32);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS certificate_received_at VARCHAR(64);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS certificate_receive_file JSONB;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS receivable_amount NUMERIC(18, 2);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS unpaid_amount NUMERIC(18, 2);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS paid_at VARCHAR(64);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS invoice_status VARCHAR(32);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS refund_status VARCHAR(32);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS source_owner_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS teacher_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS recruiter_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS teaching_class_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS apply_time VARCHAR(64);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS certificate_number VARCHAR(100);
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS student_material_snapshot JSONB;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS legacy_payload JSONB;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS channel_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS channel_assigned_at TIMESTAMPTZ;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS channel_assigned_by INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS site_id INTEGER;
ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS site_name_snapshot VARCHAR(128);

CREATE INDEX IF NOT EXISTS ix_students_student_status ON students (student_status);
CREATE INDEX IF NOT EXISTS ix_students_created_at ON students (created_at);
CREATE UNIQUE INDEX IF NOT EXISTS uq_c_orders_legacy_student_id ON c_orders (legacy_student_id) WHERE legacy_student_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_c_orders_student_id ON c_orders (student_id);
CREATE INDEX IF NOT EXISTS ix_c_orders_legacy_class_id ON c_orders (legacy_class_id);
CREATE INDEX IF NOT EXISTS ix_c_orders_exam_next_action ON c_orders (exam_next_action);
CREATE INDEX IF NOT EXISTS ix_c_orders_channel_id ON c_orders (channel_id);
CREATE INDEX IF NOT EXISTS ix_c_orders_site_id ON c_orders (site_id);

CREATE TEMP TABLE tmp_legacy_student_migration_default_site AS
SELECT
    COALESCE((
        SELECT id
        FROM education_sites
        WHERE site_name = '{default_site_name}' AND is_deleted = FALSE
        ORDER BY id
        LIMIT 1
    ), {default_site_id})::integer AS site_id,
    '{default_site_name}'::varchar(128) AS site_name_snapshot;

"""
        )
        self._write_material_field_setup()
        self._handle.write(
            """
CREATE TEMP TABLE tmp_legacy_student_migration_students (
    phone VARCHAR(32),
    student_no VARCHAR(64),
    student_name VARCHAR(64),
    id_card_no VARCHAR(32),
    gender VARCHAR(16),
    age INTEGER,
    education_level VARCHAR(64),
    region VARCHAR(255),
    company_name VARCHAR(128),
    company_post VARCHAR(128),
    contact_address VARCHAR(255),
    student_status VARCHAR(32),
    first_enrolled_at TIMESTAMPTZ,
    last_enrolled_at TIMESTAMPTZ,
    order_count INTEGER,
    source_owner_id INTEGER,
    source_type VARCHAR(64),
    source_detail VARCHAR(255),
    legacy_primary_student_id INTEGER,
    legacy_student_ids JSONB,
    remark TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_student_migration_customers (
    phone VARCHAR(32),
    customer_name VARCHAR(128),
    owner_id INTEGER,
    sex VARCHAR(16),
    age INTEGER,
    company_name VARCHAR(200),
    remark TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_student_migration_orders (
    student_phone VARCHAR(32),
    order_no VARCHAR(64),
    customer_name VARCHAR(128),
    phone VARCHAR(32),
    owner_id INTEGER,
    source_owner_id INTEGER,
    product_id INTEGER,
    product_name VARCHAR(200),
    course_name VARCHAR(200),
    certificate_type VARCHAR(128),
    certificate_id INTEGER,
    certificate_name VARCHAR(200),
    amount NUMERIC(18, 2),
    paid_amount NUMERIC(18, 2),
    payment_status VARCHAR(32),
    status VARCHAR(32),
    source_id INTEGER,
    legacy_student_id INTEGER,
    legacy_student_num VARCHAR(64),
    legacy_class_id INTEGER,
    enrollment_status VARCHAR(32),
    student_order_type VARCHAR(32),
    exam_status VARCHAR(32),
    exam_next_action VARCHAR(32),
    certificate_status VARCHAR(32),
    receivable_amount NUMERIC(18, 2),
    unpaid_amount NUMERIC(18, 2),
    paid_at VARCHAR(64),
    invoice_status VARCHAR(32),
    refund_status VARCHAR(32),
    teacher_id INTEGER,
    recruiter_id INTEGER,
    teaching_class_id INTEGER,
    apply_time VARCHAR(64),
    certificate_number VARCHAR(100),
    student_material_snapshot JSONB,
    legacy_payload JSONB,
    remark TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_student_migration_materials (
    legacy_student_id INTEGER,
    field_code VARCHAR(64),
    field_name VARCHAR(100),
    file_items JSONB,
    submitted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_student_migration_affected_students (
    student_id INTEGER PRIMARY KEY
) ON COMMIT DROP;

"""
        )
        if min_legacy_student_id is not None:
            self._handle.write(f"-- 本文件仅包含 legacy students.id >= {min_legacy_student_id} 的源数据。\n\n")

    def _write_material_field_setup(self) -> None:
        """Write idempotent setup SQL for legacy material fields."""
        values = ",\n".join(
            f"    ({_sql_literal(config['code'])}, {_sql_literal(config['name'])}, {_sql_literal(config['type'])}, {int(config['sort'])})"
            for config in LEGACY_MATERIAL_FIELD_CONFIGS
        )
        self._handle.write(
            f"""WITH legacy_fields(field_code, field_name, field_type, sort) AS (
    VALUES
{values}
)
INSERT INTO student_material_fields (
    field_code, field_name, field_type, value_source, is_sensitive,
    is_file, status, is_deleted, created_by, updated_by, remark
)
SELECT
    field_code, field_name, field_type, 'MATERIAL', TRUE,
    TRUE, 'ACTIVE', FALSE, 1, 1, '旧系统报名资料字段迁移自动创建'
FROM legacy_fields
ON CONFLICT (field_code)
DO UPDATE SET
    field_name = EXCLUDED.field_name,
    field_type = EXCLUDED.field_type,
    value_source = 'MATERIAL',
    is_sensitive = TRUE,
    is_file = TRUE,
    status = 'ACTIVE',
    is_deleted = FALSE,
    updated_by = 1,
    updated_at = NOW();

WITH legacy_fields(field_code, sort) AS (
    VALUES
{", ".join(f"({_sql_literal(config['code'])}, {int(config['sort'])})" for config in LEGACY_MATERIAL_FIELD_CONFIGS)}
),
fire_templates AS (
    SELECT wmt.id AS template_id
    FROM work_material_templates wmt
    JOIN work_types wt ON wt.id = wmt.work_type_id AND wt.is_deleted = FALSE
    WHERE wmt.is_deleted = FALSE
      AND wmt.status = 'ACTIVE'
      AND wt.name IN ('消防设施操作员', '消防设施操作员证', '消操')
)
INSERT INTO work_material_template_fields (
    template_id, field_id, sort, is_required, allow_student_fill,
    allow_admin_fill, need_review, include_in_official_submit,
    created_by, updated_by, remark
)
SELECT
    ft.template_id, smf.id, lf.sort, TRUE, TRUE,
    TRUE, TRUE, TRUE, 1, 1, '旧系统报名资料字段迁移自动挂载'
FROM fire_templates ft
CROSS JOIN legacy_fields lf
JOIN student_material_fields smf ON smf.field_code = lf.field_code AND smf.is_deleted = FALSE
ON CONFLICT (template_id, field_id)
DO UPDATE SET
    sort = EXCLUDED.sort,
    is_required = TRUE,
    allow_student_fill = TRUE,
    allow_admin_fill = TRUE,
    need_review = TRUE,
    include_in_official_submit = TRUE,
    updated_by = 1,
    updated_at = NOW();

"""
        )

    def start_copy(self, table: str) -> None:
        """Start one COPY data section."""
        if self._current_table is not None:
            self.end_copy()
        columns = ", ".join(STAGE_COLUMNS[table])
        self._current_table = table
        self._handle.write(f"COPY {table} ({columns}) FROM stdin;\n")

    def end_copy(self) -> None:
        """End the active COPY data section."""
        self._handle.write("\\.\n\n")
        self._current_table = None

    def write_row(self, table: str, row: dict[str, Any]) -> None:
        """Write one staging row."""
        if self._current_table != table:
            self.start_copy(table)
        self.counts[table] += 1
        self._handle.write("\t".join(_copy_value(row.get(column)) for column in STAGE_COLUMNS[table]))
        self._handle.write("\n")

    def write_rows(self, table: str, rows: list[dict[str, Any]]) -> None:
        """Write many staging rows in one COPY block."""
        if not rows:
            return
        if self._current_table is not None and self._current_table != table:
            self.end_copy()
        if self._current_table != table:
            self.start_copy(table)
        for row in rows:
            self.counts[table] += 1
            self._handle.write("\t".join(_copy_value(row.get(column)) for column in STAGE_COLUMNS[table]))
            self._handle.write("\n")

    def write_footer(self, min_legacy_student_id: int | None) -> None:
        """Write set-based upsert SQL, aggregate refresh SQL and verification counts."""
        if self._current_table is not None:
            self.end_copy()
        legacy_filter = (
            f"AND co.legacy_student_id >= {int(min_legacy_student_id)}"
            if min_legacy_student_id is not None
            else ""
        )
        aggregate_refresh_sql = _affected_student_aggregate_sql() if min_legacy_student_id is not None else _all_student_aggregate_sql()
        self._handle.write(
            f"""
CREATE INDEX tmp_legacy_student_migration_students_phone_idx
    ON tmp_legacy_student_migration_students (phone);
CREATE INDEX tmp_legacy_student_migration_customers_phone_idx
    ON tmp_legacy_student_migration_customers (phone);
CREATE INDEX tmp_legacy_student_migration_orders_phone_idx
    ON tmp_legacy_student_migration_orders (student_phone);
CREATE INDEX tmp_legacy_student_migration_orders_legacy_id_idx
    ON tmp_legacy_student_migration_orders (legacy_student_id);
CREATE INDEX tmp_legacy_student_migration_materials_legacy_id_idx
    ON tmp_legacy_student_migration_materials (legacy_student_id);
ANALYZE tmp_legacy_student_migration_students;
ANALYZE tmp_legacy_student_migration_customers;
ANALYZE tmp_legacy_student_migration_orders;
ANALYZE tmp_legacy_student_migration_materials;

INSERT INTO students (
    student_no, student_name, phone, id_card_no, gender, age,
    education_level, region, company_name, company_post, contact_address,
    student_status, first_enrolled_at, last_enrolled_at, order_count,
    source_owner_id, source_type, source_detail, legacy_primary_student_id,
    legacy_student_ids, is_deleted, created_by, updated_by, remark,
    created_at, updated_at
)
SELECT
    student_no, student_name, phone, id_card_no, gender, age,
    education_level, region, company_name, company_post, contact_address,
    student_status, first_enrolled_at, last_enrolled_at, order_count,
    source_owner_id, source_type, source_detail, legacy_primary_student_id,
    legacy_student_ids, FALSE, 1, 1, remark,
    created_at, updated_at
FROM tmp_legacy_student_migration_students
ON CONFLICT (phone)
DO UPDATE SET
    student_no = EXCLUDED.student_no,
    student_name = EXCLUDED.student_name,
    id_card_no = EXCLUDED.id_card_no,
    gender = EXCLUDED.gender,
    age = EXCLUDED.age,
    education_level = EXCLUDED.education_level,
    region = EXCLUDED.region,
    company_name = EXCLUDED.company_name,
    company_post = EXCLUDED.company_post,
    contact_address = EXCLUDED.contact_address,
    student_status = EXCLUDED.student_status,
    first_enrolled_at = EXCLUDED.first_enrolled_at,
    last_enrolled_at = EXCLUDED.last_enrolled_at,
    order_count = EXCLUDED.order_count,
    source_owner_id = EXCLUDED.source_owner_id,
    source_type = EXCLUDED.source_type,
    source_detail = EXCLUDED.source_detail,
    legacy_primary_student_id = EXCLUDED.legacy_primary_student_id,
    legacy_student_ids = EXCLUDED.legacy_student_ids,
    is_deleted = FALSE,
    updated_by = 1,
    remark = EXCLUDED.remark,
    updated_at = EXCLUDED.updated_at;

INSERT INTO tmp_legacy_student_migration_affected_students (student_id)
SELECT s.id
FROM students s
JOIN tmp_legacy_student_migration_students ms ON ms.phone = s.phone
WHERE s.is_deleted = FALSE
ON CONFLICT DO NOTHING;

INSERT INTO customers (
    customer_name, owner_id, phone, sex, age, company_name, status,
    source_code, is_deleted, created_by, updated_by, remark, created_at, updated_at
)
SELECT
    mc.customer_name, mc.owner_id, mc.phone, mc.sex, mc.age, mc.company_name, 'ACTIVE',
    'legacy_student', FALSE, 1, 1, mc.remark, mc.created_at, mc.updated_at
FROM (
    SELECT DISTINCT ON (phone) *
    FROM tmp_legacy_student_migration_customers
    WHERE phone IS NOT NULL AND phone <> ''
    ORDER BY phone, created_at NULLS LAST
) mc
WHERE NOT EXISTS (
    SELECT 1
    FROM customers c
    WHERE c.phone = mc.phone AND c.is_deleted = FALSE
);

CREATE TEMP TABLE tmp_legacy_student_migration_order_resolved AS
SELECT
    mo.*,
    s.id AS student_id,
    customer_scope.customer_id
FROM tmp_legacy_student_migration_orders mo
JOIN students s ON s.phone = mo.student_phone AND s.is_deleted = FALSE
LEFT JOIN (
    SELECT phone, MIN(id) AS customer_id
    FROM customers
    WHERE phone IS NOT NULL AND phone <> '' AND is_deleted = FALSE
    GROUP BY phone
) customer_scope ON customer_scope.phone = mo.student_phone;

UPDATE c_orders co
SET order_no = r.order_no,
    customer_id = r.customer_id,
    student_id = r.student_id,
    owner_id = r.owner_id,
    source_owner_id = r.source_owner_id,
    customer_name = r.customer_name,
    phone = r.phone,
    product_id = r.product_id,
    product_name = r.product_name,
    course_name = r.course_name,
    certificate_type = r.certificate_type,
    certificate_id = r.certificate_id,
    certificate_name = r.certificate_name,
    amount = r.amount,
    paid_amount = r.paid_amount,
    payment_status = r.payment_status,
    status = r.status,
    legacy_student_id = r.legacy_student_id,
    legacy_student_num = r.legacy_student_num,
    legacy_class_id = r.legacy_class_id,
    enrollment_status = r.enrollment_status,
    student_order_type = r.student_order_type,
    exam_status = CASE
        WHEN EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = co.id) THEN co.exam_status
        ELSE r.exam_status
    END,
    exam_next_action = CASE
        WHEN EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = co.id) THEN co.exam_next_action
        ELSE r.exam_next_action
    END,
    certificate_status = CASE
        WHEN EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = co.id) THEN co.certificate_status
        ELSE r.certificate_status
    END,
    receivable_amount = r.receivable_amount,
    unpaid_amount = r.unpaid_amount,
    paid_at = r.paid_at,
    invoice_status = r.invoice_status,
    refund_status = r.refund_status,
    teacher_id = r.teacher_id,
    recruiter_id = r.recruiter_id,
    teaching_class_id = r.teaching_class_id,
    apply_time = r.apply_time,
    certificate_number = co.certificate_number,
    site_id = ds.site_id,
    site_name_snapshot = ds.site_name_snapshot,
    student_material_snapshot = r.student_material_snapshot,
    legacy_payload = r.legacy_payload,
    is_deleted = FALSE,
    updated_by = 1,
    remark = r.remark,
    updated_at = r.updated_at
FROM tmp_legacy_student_migration_order_resolved r
JOIN tmp_legacy_student_migration_default_site ds ON TRUE
WHERE co.legacy_student_id = r.legacy_student_id;

INSERT INTO c_orders (
    order_no, customer_id, student_id, owner_id, source_owner_id,
    customer_name, phone, product_id, product_name, course_name,
    certificate_type, certificate_id, certificate_name,
    amount, paid_amount, payment_status, status, source_type, source_id,
    legacy_student_id, legacy_student_num, legacy_class_id, enrollment_status,
    student_order_type, exam_status, exam_next_action, certificate_status, receivable_amount,
    unpaid_amount, paid_at, invoice_status, refund_status, teacher_id,
    recruiter_id, teaching_class_id, apply_time, certificate_number,
    site_id, site_name_snapshot, student_material_snapshot, legacy_payload, is_deleted, created_by,
    updated_by, remark, created_at, updated_at
)
SELECT
    r.order_no, r.customer_id, r.student_id, r.owner_id, r.source_owner_id,
    r.customer_name, r.phone, r.product_id, r.product_name, r.course_name,
    r.certificate_type, r.certificate_id, r.certificate_name,
    r.amount, r.paid_amount, r.payment_status, r.status, 'legacy_student', r.source_id,
    r.legacy_student_id, r.legacy_student_num, r.legacy_class_id, r.enrollment_status,
    r.student_order_type, r.exam_status, r.exam_next_action, r.certificate_status, r.receivable_amount,
    r.unpaid_amount, r.paid_at, r.invoice_status, r.refund_status, r.teacher_id,
    r.recruiter_id, r.teaching_class_id, r.apply_time, r.certificate_number,
    ds.site_id, ds.site_name_snapshot,
    r.student_material_snapshot, r.legacy_payload, FALSE, 1,
    1, r.remark, r.created_at, r.updated_at
FROM tmp_legacy_student_migration_order_resolved r
JOIN tmp_legacy_student_migration_default_site ds ON TRUE
WHERE NOT EXISTS (
    SELECT 1
    FROM c_orders co
    WHERE co.legacy_student_id = r.legacy_student_id
);

INSERT INTO student_material_submissions (
    order_id, student_id, field_id, field_code, field_name,
    value_text, value_json, file_items, review_status,
    submitted_by, submitted_at, created_by, updated_by, remark,
    created_at, updated_at
)
SELECT
    co.id, co.student_id, smf.id, mm.field_code, mm.field_name,
    NULL, NULL, mm.file_items, 'APPROVED',
    1, mm.submitted_at, 1, 1, '旧系统报名资料迁移',
    mm.created_at, mm.updated_at
FROM tmp_legacy_student_migration_materials mm
JOIN c_orders co ON co.legacy_student_id = mm.legacy_student_id AND co.is_deleted = FALSE
JOIN student_material_fields smf ON smf.field_code = mm.field_code AND smf.is_deleted = FALSE
WHERE co.student_id IS NOT NULL
ON CONFLICT (order_id, field_id)
DO UPDATE SET
    student_id = EXCLUDED.student_id,
    field_code = EXCLUDED.field_code,
    field_name = EXCLUDED.field_name,
    file_items = EXCLUDED.file_items,
    review_status = 'APPROVED',
    submitted_at = EXCLUDED.submitted_at,
    updated_by = 1,
    remark = EXCLUDED.remark,
    updated_at = EXCLUDED.updated_at;

WITH channel_updates AS (
    UPDATE c_orders co
    SET channel_id = ch.id,
        channel_assigned_at = COALESCE(co.channel_assigned_at, NOW()),
        channel_assigned_by = COALESCE(co.channel_assigned_by, 1),
        legacy_payload = (
            COALESCE(co.legacy_payload::jsonb, '{{}}'::jsonb)
            || jsonb_build_object('ditch_class_id', NULLIF(r.legacy_payload->>'ditch_class_id', '')::integer)
        )::json,
        updated_at = NOW(),
        updated_by = 1
    FROM tmp_legacy_student_migration_order_resolved r
    JOIN system_order_channels ch
      ON ch.legacy_id = NULLIF(r.legacy_payload->>'ditch_class_id', '')::integer
     AND ch.is_deleted = FALSE
    WHERE co.legacy_student_id = r.legacy_student_id
      AND co.source_type = 'legacy_student'
      AND co.is_deleted = FALSE
      AND r.legacy_payload ? 'ditch_class_id'
      AND NULLIF(r.legacy_payload->>'ditch_class_id', '') IS NOT NULL
      AND co.channel_id IS NULL
    RETURNING co.id
)
SELECT 'legacy_student_order_channels' AS migration_step, COUNT(*) AS linked_count
FROM channel_updates;

WITH updated AS (
    UPDATE c_orders co
    SET student_id = s.id,
        updated_at = NOW()
    FROM students s
    WHERE co.is_deleted = FALSE
      AND s.is_deleted = FALSE
      AND co.source_type = 'legacy_student'
      {legacy_filter}
      AND co.phone IS NOT NULL
      AND co.phone <> ''
      AND regexp_replace(co.phone, '\\D', '', 'g') = s.phone
      AND co.student_id IS NULL
    RETURNING s.id AS student_id
)
INSERT INTO tmp_legacy_student_migration_affected_students (student_id)
SELECT student_id
FROM updated
WHERE student_id IS NOT NULL
ON CONFLICT DO NOTHING;

{aggregate_refresh_sql}

COMMIT;

SELECT 'students' AS table_name, COUNT(*) AS row_count FROM students WHERE source_type = 'legacy_student' AND is_deleted = FALSE;
SELECT 'c_orders' AS table_name, COUNT(*) AS row_count FROM c_orders WHERE source_type = 'legacy_student' AND is_deleted = FALSE;
SELECT 'student_material_submissions' AS table_name, COUNT(*) AS row_count
FROM student_material_submissions sms
JOIN c_orders co ON co.id = sms.order_id
WHERE co.source_type = 'legacy_student' AND co.is_deleted = FALSE;
"""
        )


def export_student_order_sql(
    output_path: str | None = None,
    min_legacy_student_id: int | None = None,
) -> tuple[Path, StudentMigrationSummary]:
    """Export legacy student and order migration SQL without writing target data."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    output = Path(output_path) if output_path else Path("rb_local") / f"student_order_migration_{datetime.now():%Y%m%d_%H%M%S}.sql"
    output.parent.mkdir(parents=True, exist_ok=True)
    summary = StudentMigrationSummary()

    with source_engine.connect() as source, target_engine.connect() as target:
        writer = StudentOrderSqlWriter(output)
        try:
            writer.write_header(min_legacy_student_id)
            _export_student_order_sql(source, target, writer, summary, min_legacy_student_id)
            writer.write_footer(min_legacy_student_id)
        finally:
            writer.close()
    return output, summary


def _export_student_order_sql(
    source: Connection,
    target: Connection,
    writer: StudentOrderSqlWriter,
    summary: StudentMigrationSummary,
    min_legacy_student_id: int | None,
) -> None:
    """Build staging rows for all migrated students, customers, orders and materials."""
    active_filter_sql = (
        "WHERE deleted_at IS NULL AND id >= :min_id"
        if min_legacy_student_id is not None
        else "WHERE deleted_at IS NULL"
    )
    params = {"min_id": min_legacy_student_id} if min_legacy_student_id is not None else None
    with sync_stage("student source fetch"):
        rows = _fetchall(
            source,
            f"""
            SELECT *
            FROM students
            {active_filter_sql}
            ORDER BY id
            """,
            params,
        )
        summary.source_total = _scalar(
            source,
            "SELECT COUNT(*) FROM students WHERE id >= :min_id"
            if min_legacy_student_id is not None
            else "SELECT COUNT(*) FROM students",
            params,
        )
    summary.source_not_deleted = len(rows)
    source_phones = {_normalize_phone(row.get("phone_number")) for row in rows if _normalize_phone(row.get("phone_number"))}
    summary.source_distinct_phones = len(source_phones)

    with sync_stage("student mapping preload"):
        source_owner_map = _source_owner_map(source, target)
        real_name_user_map, legacy_user_names = _legacy_user_real_name_map(source, target)
        standard_class_map = _standard_class_map(source)
        product_map = _product_map(target)
        student_groups = _legacy_student_groups(rows, reserved_phones=_target_reserved_student_phones(target))

    order_sample: list[dict[str, Any]] = []
    staged_customer_phones: set[str] = set()
    stage_rows: dict[str, list[dict[str, Any]]] = {table: [] for table in STAGE_COLUMNS}
    progress = ProgressReporter("student/order SQL rows", len(student_groups))
    for group in student_groups:
        phone = group["phone"]
        original_phone = group["original_phone"]
        group_rows = group["rows"]
        if not phone:
            progress.advance()
            continue
        latest = group["latest"]
        first = group["first"]
        source_owner_id = source_owner_map.get(latest.get("source_user_id") or -1)
        latest_owner_id = real_name_user_map.get(latest.get("add_user_id") or -1)

        stage_rows["tmp_legacy_student_migration_students"].append(
            _student_stage_payload(phone, group_rows, first, latest, source_owner_id, standard_class_map)
        )
        summary.students_upserted += 1

        if phone and phone not in staged_customer_phones:
            stage_rows["tmp_legacy_student_migration_customers"].append(_customer_stage_payload(phone, latest, latest_owner_id))
            staged_customer_phones.add(phone)
            summary.customers_upserted += 1

        order_ids: list[int] = []
        for row in group_rows:
            source_owner_id = source_owner_map.get(row.get("source_user_id") or -1)
            owner_id = real_name_user_map.get(row.get("add_user_id") or -1)
            teacher_id = real_name_user_map.get(row.get("user_id") or -1)
            if source_owner_id is not None:
                summary.matched_source_owners += 1
            elif row.get("source_user_id"):
                summary.unmatched_source_owners.append({"sourceUserId": row.get("source_user_id"), "legacyStudentId": row["id"]})
            if owner_id is not None:
                summary.matched_owners += 1
            elif row.get("add_user_id"):
                summary.unmatched_owners.append(
                    {
                        "legacyUserId": row.get("add_user_id"),
                        "legacyUserName": legacy_user_names.get(int(row.get("add_user_id") or -1)),
                        "legacyStudentId": row["id"],
                    }
                )
            if teacher_id is not None:
                summary.matched_teachers += 1
            elif row.get("user_id"):
                summary.unmatched_teachers.append(
                    {
                        "legacyUserId": row.get("user_id"),
                        "legacyUserName": legacy_user_names.get(int(row.get("user_id") or -1)),
                        "legacyStudentId": row["id"],
                    }
                )
            product = product_map.get(row.get("class_class_id") or -1)
            if product:
                summary.matched_products += 1
            elif row.get("class_class_id"):
                summary.unmatched_products.setdefault(int(row["class_class_id"]), []).append(int(row["id"]))

            order_payload, order_stats = _order_stage_payload(phone, row, product, owner_id, source_owner_id, teacher_id)
            stage_rows["tmp_legacy_student_migration_orders"].append(order_payload)
            order_ids.append(int(row["id"]))
            stage_rows["tmp_legacy_student_migration_materials"].extend(_material_stage_payloads(row))
            summary.orders_upserted += 1
            summary.enrollment_status_counts[order_stats["enrollmentStatus"]] = (
                summary.enrollment_status_counts.get(order_stats["enrollmentStatus"], 0) + 1
            )
            summary.payment_status_counts[order_stats["paymentStatus"]] = (
                summary.payment_status_counts.get(order_stats["paymentStatus"], 0) + 1
            )
            summary.refund_status_counts[order_stats["refundStatus"]] = (
                summary.refund_status_counts.get(order_stats["refundStatus"], 0) + 1
            )
        if len(order_sample) < 10:
            order_sample.append({"phone": phone, "legacyStudentIds": order_ids[:5]})
        progress.advance()
    progress.finish()
    with sync_stage("student SQL COPY blocks"):
        for table in STAGE_COLUMNS:
            writer.write_rows(table, stage_rows[table])
    summary.sample_mappings = order_sample


def _student_stage_payload(
    phone: str,
    rows: list[dict[str, Any]],
    first: dict[str, Any],
    latest: dict[str, Any],
    source_owner_id: int | None,
    standard_class_map: dict[int, str],
) -> dict[str, Any]:
    """Build one staging row for the normalized students table."""
    original_phone = _most_common_phone(rows)
    remark = _clean_text(latest.get("remark"))
    if original_phone and original_phone != phone:
        rewrite_remark = f"旧系统原手机号：{original_phone}；因同手机号不同身份证，迁移时自动改为特殊手机号。"
        remark = f"{rewrite_remark} {remark}" if remark else rewrite_remark
    return {
        "student_no": _legacy_student_no(int(latest["id"])),
        "student_name": _clean_legacy_student_name(latest.get("name")) or f"学员{phone}",
        "phone": phone,
        "id_card_no": _normalize_identity_no(latest.get("identity_num")) or _most_common_identity(rows),
        "gender": _gender(latest.get("sex")),
        "age": latest.get("age"),
        "education_level": _legacy_education_level(latest, standard_class_map),
        "region": _clean_text(latest.get("region")),
        "company_name": _clean_text(latest.get("company")),
        "company_post": _clean_text(latest.get("company_post")),
        "contact_address": _clean_text(latest.get("company_address") or latest.get("else_address")),
        "student_status": _student_status(rows),
        "first_enrolled_at": first.get("created_at"),
        "last_enrolled_at": latest.get("created_at"),
        "order_count": len(rows),
        "source_owner_id": source_owner_id,
        "source_type": "legacy_student",
        "source_detail": _clean_text(latest.get("source_details")),
        "legacy_primary_student_id": latest["id"],
        "legacy_student_ids": _json_dumps([int(row["id"]) for row in rows]),
        "remark": remark,
        "created_at": first.get("created_at"),
        "updated_at": latest.get("updated_at") or latest.get("created_at"),
    }


def _customer_stage_payload(phone: str, row: dict[str, Any], owner_id: int | None) -> dict[str, Any]:
    """Build one staging row for a legacy-created customer placeholder."""
    return {
        "customer_name": _clean_legacy_student_name(row.get("name")) or f"学员{phone}",
        "owner_id": owner_id,
        "phone": phone,
        "sex": _gender(row.get("sex")),
        "age": row.get("age"),
        "company_name": _clean_text(row.get("company")),
        "remark": "由旧学员迁移自动创建的客户占位记录",
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }


def _order_stage_payload(
    student_phone: str,
    row: dict[str, Any],
    product: dict[str, Any] | None,
    owner_id: int | None,
    source_owner_id: int | None,
    teacher_id: int | None,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Build one staging row for c_orders plus summary status counters."""
    enrollment_status = ENROLLMENT_STATUS_MAP.get(row.get("status"), "UNKNOWN")
    student_order_type = STUDENT_ORDER_TYPE_MAP.get(row.get("user_status"), "OTHER")
    exam_status = EXAM_STATUS_MAP.get(str(row.get("textual_state") or "0"), "UNKNOWN")
    exam_next_action = EXAM_NEXT_ACTION_MAP.get(exam_status, "WAIT_RESULT")
    refund_status = _refund_status(row)
    certificate_status = _certificate_status(exam_status, row)
    amount, unpaid_amount, paid_amount, payment_status = _student_order_payment_amounts(row)
    return {
        "student_phone": student_phone,
        "order_no": _legacy_student_order_no(row["id"]),
        "customer_name": _clean_legacy_student_name(row.get("name")) or _clean_text(row.get("phone_number")) or f"学员{row['id']}",
        "phone": student_phone,
        "owner_id": owner_id,
        "source_owner_id": source_owner_id,
        "product_id": product.get("id") if product else None,
        "product_name": product.get("product_name") if product else f"旧班级{row.get('class_class_id') or '-'}",
        "course_name": product.get("product_name") if product else None,
        "certificate_type": product.get("certificate_name") if product else None,
        "certificate_id": product.get("certificate_id") if product else None,
        "certificate_name": product.get("certificate_name") if product else None,
        "amount": amount,
        "paid_amount": paid_amount,
        "payment_status": payment_status,
        "status": _order_status(enrollment_status, payment_status, refund_status),
        "source_id": row["id"],
        "legacy_student_id": row["id"],
        "legacy_student_num": _clean_text(row.get("student_num")),
        "legacy_class_id": row.get("class_class_id"),
        "enrollment_status": enrollment_status,
        "student_order_type": student_order_type,
        "exam_status": exam_status,
        "exam_next_action": exam_next_action,
        "certificate_status": certificate_status,
        "receivable_amount": amount,
        "unpaid_amount": unpaid_amount,
        "paid_at": _dt_text(row.get("pay_time")),
        "invoice_status": "INVOICED" if row.get("is_make_invoice") == 1 else ("REQUESTED" if row.get("is_invoice") == 1 else "NONE"),
        "refund_status": refund_status,
        "teacher_id": teacher_id,
        "recruiter_id": None,
        "teaching_class_id": row.get("teaching_class_id"),
        "apply_time": _dt_text(row.get("apply_time")),
        "certificate_number": None,
        "student_material_snapshot": _json_dumps(_material_snapshot(row)),
        "legacy_payload": _json_dumps(_legacy_payload(row)),
        "remark": _clean_text(row.get("remark")),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }, {
        "enrollmentStatus": enrollment_status,
        "paymentStatus": payment_status,
        "refundStatus": refund_status,
    }


def _material_stage_payloads(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Build material staging rows for one legacy student order."""
    payloads: list[dict[str, Any]] = []
    for config in LEGACY_MATERIAL_FIELD_CONFIGS:
        files = _legacy_material_files(row.get(config["code"]))
        if not files:
            continue
        payloads.append(
            {
                "legacy_student_id": row["id"],
                "field_code": config["code"],
                "field_name": config["name"],
                "file_items": _json_dumps(files),
                "submitted_at": row.get("updated_at") or row.get("created_at"),
                "created_at": row.get("created_at"),
                "updated_at": row.get("updated_at") or row.get("created_at"),
            }
        )
    return payloads


def _copy_value(value: Any) -> str:
    """Escape one value for PostgreSQL COPY text format."""
    if value is None:
        return r"\N"
    if isinstance(value, bool):
        return "t" if value else "f"
    if isinstance(value, datetime):
        value = value.isoformat(sep=" ")
    if isinstance(value, Decimal):
        value = str(value)
    text_value = str(value)
    return text_value.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def _sql_literal(value: str) -> str:
    """Return a PostgreSQL single-quoted SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _affected_student_aggregate_sql() -> str:
    """Return SQL that refreshes only students touched by this export file."""
    return """
UPDATE students s
SET latest_order_id = latest.id,
    order_count = COALESCE(counts.order_count, 0),
    owner_id = latest.owner_id,
    recruiter_id = latest.recruiter_id,
    source_owner_id = latest.source_owner_id,
    first_enrolled_at = counts.first_enrolled_at,
    last_enrolled_at = counts.last_enrolled_at,
    updated_at = NOW()
FROM (
    SELECT DISTINCT ON (co.student_id)
        co.student_id,
        co.id,
        co.owner_id,
        co.recruiter_id,
        co.source_owner_id
    FROM c_orders co
    JOIN tmp_legacy_student_migration_affected_students affected ON affected.student_id = co.student_id
    WHERE co.is_deleted = FALSE
    ORDER BY co.student_id, co.created_at DESC, co.id DESC
) latest
JOIN (
    SELECT
        co.student_id,
        COUNT(*) AS order_count,
        MIN(co.created_at) AS first_enrolled_at,
        MAX(co.created_at) AS last_enrolled_at
    FROM c_orders co
    JOIN tmp_legacy_student_migration_affected_students affected ON affected.student_id = co.student_id
    WHERE co.is_deleted = FALSE
    GROUP BY co.student_id
) counts ON counts.student_id = latest.student_id
WHERE s.id = latest.student_id
  AND s.is_deleted = FALSE;
"""


def _all_student_aggregate_sql() -> str:
    """Return SQL that refreshes every active student's order aggregate."""
    return """
UPDATE students s
SET latest_order_id = latest.id,
    order_count = COALESCE(counts.order_count, 0),
    owner_id = latest.owner_id,
    recruiter_id = latest.recruiter_id,
    source_owner_id = latest.source_owner_id,
    first_enrolled_at = counts.first_enrolled_at,
    last_enrolled_at = counts.last_enrolled_at,
    updated_at = NOW()
FROM (
    SELECT DISTINCT ON (student_id)
        student_id,
        id,
        owner_id,
        recruiter_id,
        source_owner_id
    FROM c_orders
    WHERE student_id IS NOT NULL AND is_deleted = FALSE
    ORDER BY student_id, created_at DESC, id DESC
) latest
JOIN (
    SELECT
        student_id,
        COUNT(*) AS order_count,
        MIN(created_at) AS first_enrolled_at,
        MAX(created_at) AS last_enrolled_at
    FROM c_orders
    WHERE student_id IS NOT NULL AND is_deleted = FALSE
    GROUP BY student_id
) counts ON counts.student_id = latest.student_id
WHERE s.id = latest.student_id
  AND s.is_deleted = FALSE;
"""
