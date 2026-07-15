from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.progress import ProgressReporter, sync_stage
from app.reconciliation.student_migrator import _fetchall, _scalar, _student_source_url


LEGACY_TEACHING_CLASS_ID_OFFSET = 870_000_000
LEGACY_TEACHING_CLASS_TRANSFER_ID_OFFSET = 871_000_000

CLASS_STAGE_COLUMNS = [
    "legacy_class_id",
    "class_id",
    "class_name",
    "class_no",
    "legacy_status",
    "status",
    "legacy_head_teacher_id",
    "head_teacher_id",
    "head_teacher_name",
    "head_teacher_matched",
    "remark",
    "created_at",
    "updated_at",
]

ORDER_STAGE_COLUMNS = [
    "legacy_student_id",
    "legacy_class_id",
    "class_id",
    "legacy_order_teacher_id",
    "order_teacher_id",
    "order_teacher_name",
    "legacy_student_created_at",
    "legacy_student_updated_at",
    "order_id",
    "student_id",
    "product_id",
    "product_name",
    "certificate_id",
    "certificate_name",
    "student_name",
    "phone",
    "order_created_at",
    "order_updated_at",
]

STAGE_COLUMNS = {
    "tmp_legacy_teaching_class_migration_classes": CLASS_STAGE_COLUMNS,
    "tmp_legacy_teaching_class_migration_orders": ORDER_STAGE_COLUMNS,
}


@dataclass
class LegacyTeachingClassSourceCounts:
    """Source and target-match counters for legacy teaching class migration."""

    source_classes_total: int = 0
    source_classes_active: int = 0
    source_order_rows: int = 0
    matched_orders: int = 0
    matched_students: int = 0
    unmatched_head_teachers: int = 0
    unmatched_order_teachers: int = 0
    teacher_mismatch_orders: int = 0
    derived_classes: int = 0
    missing_target_orders: int = 0
    missing_target_students: int = 0
    students_with_multiple_classes: int = 0


@dataclass
class LegacyTeachingClassSqlSummary:
    """Summary counters for one legacy teaching class SQL export."""

    source_classes: int = 0
    source_order_rows: int = 0
    classes_staged: int = 0
    orders_staged: int = 0
    matched_orders: int = 0
    matched_students: int = 0
    unmatched_head_teachers: list[dict[str, Any]] = field(default_factory=list)
    unmatched_order_teachers: list[dict[str, Any]] = field(default_factory=list)
    teacher_mismatch_orders: int = 0
    derived_classes: int = 0
    missing_target_orders: int = 0
    missing_target_students: int = 0
    students_with_multiple_classes: int = 0
    class_status_counts: dict[str, int] = field(default_factory=dict)


class LegacyTeachingClassSqlWriter:
    """Write one PostgreSQL SQL file for legacy teaching class migration."""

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

    def write_header(self, min_legacy_class_id: int | None) -> None:
        """Write SQL prelude and staging-table definitions."""
        self._handle.write(
            f"""-- 老系统班级迁移离线导入 SQL
-- 生成方式：PYTHONPATH=sync-service python sync-service/app/main.py sync-legacy-teaching-classes
-- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}
-- 执行方式：psql -v ON_ERROR_STOP=1 -f {self.output_path.name}
-- 注意：普通 SQL 编辑器通常不支持 COPY FROM stdin 数据段。
-- 幂等策略：固定班级 ID = {LEGACY_TEACHING_CLASS_ID_OFFSET} + teaching_class.id；班主任不一致派生班 ID 从 {LEGACY_TEACHING_CLASS_TRANSFER_ID_OFFSET} 开始，已存在则更新，不存在则插入。

BEGIN;
SET LOCAL client_min_messages = warning;

CREATE TEMP TABLE tmp_legacy_teaching_class_migration_classes (
    legacy_class_id INTEGER,
    class_id INTEGER,
    class_name VARCHAR(128),
    class_no VARCHAR(64),
    legacy_status INTEGER,
    status VARCHAR(32),
    legacy_head_teacher_id INTEGER,
    head_teacher_id INTEGER,
    head_teacher_name VARCHAR(64),
    head_teacher_matched BOOLEAN,
    remark TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_teaching_class_migration_orders (
    legacy_student_id INTEGER,
    legacy_class_id INTEGER,
    class_id INTEGER,
    legacy_order_teacher_id INTEGER,
    order_teacher_id INTEGER,
    order_teacher_name VARCHAR(64),
    legacy_student_created_at TIMESTAMPTZ,
    legacy_student_updated_at TIMESTAMPTZ,
    order_id INTEGER,
    student_id INTEGER,
    product_id INTEGER,
    product_name VARCHAR(200),
    certificate_id INTEGER,
    certificate_name VARCHAR(200),
    student_name VARCHAR(64),
    phone VARCHAR(32),
    order_created_at TIMESTAMPTZ,
    order_updated_at TIMESTAMPTZ
) ON COMMIT DROP;

"""
        )
        if min_legacy_class_id is not None:
            self._handle.write(f"-- 本文件仅包含 legacy teaching_class.id >= {min_legacy_class_id} 的源数据。\n\n")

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

    def write_footer(self) -> None:
        """Write idempotent rebuild SQL and verification counts."""
        if self._current_table is not None:
            self.end_copy()
        self._handle.write(
            f"""
CREATE INDEX tmp_legacy_teaching_class_migration_classes_legacy_idx
    ON tmp_legacy_teaching_class_migration_classes (legacy_class_id);
CREATE INDEX tmp_legacy_teaching_class_migration_classes_class_idx
    ON tmp_legacy_teaching_class_migration_classes (class_id);
CREATE INDEX tmp_legacy_teaching_class_migration_orders_class_idx
    ON tmp_legacy_teaching_class_migration_orders (class_id);
CREATE INDEX tmp_legacy_teaching_class_migration_orders_legacy_class_idx
    ON tmp_legacy_teaching_class_migration_orders (legacy_class_id);
CREATE INDEX tmp_legacy_teaching_class_migration_orders_order_idx
    ON tmp_legacy_teaching_class_migration_orders (order_id);
CREATE INDEX tmp_legacy_teaching_class_migration_orders_student_idx
    ON tmp_legacy_teaching_class_migration_orders (student_id);
ANALYZE tmp_legacy_teaching_class_migration_classes;
ANALYZE tmp_legacy_teaching_class_migration_orders;

DELETE FROM education_class_students ecs
USING tmp_legacy_teaching_class_migration_classes c
WHERE ecs.class_id = c.class_id;

UPDATE c_orders co
SET teaching_class_id = NULL,
    teacher_id = CASE
        WHEN co.teacher_id = ec.head_teacher_id THEN NULL
        ELSE co.teacher_id
    END,
    updated_by = 1,
    updated_at = NOW()
FROM education_classes ec
JOIN tmp_legacy_teaching_class_migration_classes c ON c.class_id = ec.id
WHERE co.teaching_class_id = ec.id
  AND co.is_deleted = FALSE;

UPDATE education_classes ec
SET class_name = c.class_name,
    class_no = c.class_no,
    generation_method = 'SYSTEM',
    rule_id = NULL,
    certificate_id = NULL,
    product_id = NULL,
    head_teacher_id = c.head_teacher_id,
    head_teacher_name = c.head_teacher_name,
    student_count = 0,
    capacity = NULL,
    auto_assign_enabled = FALSE,
    source_order_id = NULL,
    source_batch_no = 'LEGACY_TEACHING_CLASS_' || c.class_no,
    status = c.status,
    is_deleted = FALSE,
    updated_by = 1,
    remark = c.remark,
    created_at = COALESCE(c.created_at, ec.created_at),
    updated_at = COALESCE(c.updated_at, c.created_at, NOW())
FROM tmp_legacy_teaching_class_migration_classes c
WHERE ec.id = c.class_id;

INSERT INTO education_classes (
    id, class_name, class_no, generation_method, rule_id,
    certificate_id, product_id, head_teacher_id, head_teacher_name,
    student_count, capacity, auto_assign_enabled, source_order_id,
    source_batch_no, status, is_deleted, created_by, updated_by,
    remark, created_at, updated_at
)
SELECT
    c.class_id, c.class_name, c.class_no, 'SYSTEM', NULL,
    NULL, NULL, c.head_teacher_id, c.head_teacher_name,
    0, NULL, FALSE, NULL,
    'LEGACY_TEACHING_CLASS_' || c.class_no, c.status, FALSE, 1, 1,
    c.remark, COALESCE(c.created_at, NOW()), COALESCE(c.updated_at, c.created_at, NOW())
FROM tmp_legacy_teaching_class_migration_classes c
WHERE NOT EXISTS (
    SELECT 1
    FROM education_classes ec
    WHERE ec.id = c.class_id
)
ORDER BY c.legacy_class_id;

UPDATE c_orders co
SET teaching_class_id = o.class_id,
    teacher_id = c.head_teacher_id,
    updated_by = 1,
    updated_at = NOW()
FROM tmp_legacy_teaching_class_migration_orders o
JOIN tmp_legacy_teaching_class_migration_classes c ON c.class_id = o.class_id
WHERE co.id = o.order_id
  AND co.is_deleted = FALSE;

CREATE TEMP TABLE tmp_legacy_teaching_class_migration_student_rows AS
SELECT DISTINCT ON (o.student_id)
    o.class_id,
    o.student_id,
    o.order_id,
    o.product_id,
    o.product_name,
    o.certificate_id,
    o.certificate_name,
    o.student_name,
    o.phone,
    COALESCE(o.legacy_student_created_at, o.order_created_at, NOW()) AS joined_at,
    COALESCE(o.legacy_student_created_at, o.order_created_at, NOW()) AS created_at,
    COALESCE(o.legacy_student_updated_at, o.order_updated_at, o.legacy_student_created_at, o.order_created_at, NOW()) AS updated_at
FROM tmp_legacy_teaching_class_migration_orders o
JOIN tmp_legacy_teaching_class_migration_classes c ON c.class_id = o.class_id
WHERE o.order_id IS NOT NULL
  AND o.student_id IS NOT NULL
ORDER BY
    o.student_id,
    o.legacy_student_updated_at DESC NULLS LAST,
    o.legacy_student_created_at DESC NULLS LAST,
    o.legacy_student_id DESC;

INSERT INTO education_class_students (
    class_id, student_id, order_id, product_id, product_name_snapshot,
    certificate_id, certificate_name_snapshot, student_name_snapshot,
    phone_snapshot, joined_at, join_method, status, is_deleted,
    created_by, updated_by, remark, created_at, updated_at
)
SELECT
    s.class_id, s.student_id, s.order_id, s.product_id, s.product_name,
    s.certificate_id, s.certificate_name, s.student_name,
    s.phone, s.joined_at, 'IMPORT', 'ACTIVE', FALSE,
    1, 1, '旧系统班级迁移导入', s.created_at, s.updated_at
FROM tmp_legacy_teaching_class_migration_student_rows s
ON CONFLICT (class_id, student_id)
DO UPDATE SET
    order_id = EXCLUDED.order_id,
    product_id = EXCLUDED.product_id,
    product_name_snapshot = EXCLUDED.product_name_snapshot,
    certificate_id = EXCLUDED.certificate_id,
    certificate_name_snapshot = EXCLUDED.certificate_name_snapshot,
    student_name_snapshot = EXCLUDED.student_name_snapshot,
    phone_snapshot = EXCLUDED.phone_snapshot,
    joined_at = EXCLUDED.joined_at,
    join_method = EXCLUDED.join_method,
    status = 'ACTIVE',
    is_deleted = FALSE,
    updated_by = 1,
    remark = EXCLUDED.remark,
    updated_at = EXCLUDED.updated_at;

UPDATE education_classes ec
SET student_count = counts.student_count,
    updated_by = 1,
    updated_at = NOW()
FROM (
    SELECT c.class_id, COUNT(ecs.id)::integer AS student_count
    FROM tmp_legacy_teaching_class_migration_classes c
    LEFT JOIN education_class_students ecs
      ON ecs.class_id = c.class_id
     AND ecs.is_deleted = FALSE
     AND ecs.status = 'ACTIVE'
    GROUP BY c.class_id
) counts
WHERE ec.id = counts.class_id;

SELECT setval(
    pg_get_serial_sequence('education_classes', 'id'),
    GREATEST(COALESCE((SELECT MAX(id) FROM education_classes), 1), 1),
    TRUE
)
WHERE pg_get_serial_sequence('education_classes', 'id') IS NOT NULL;

SELECT 'legacy_teaching_classes_staged' AS metric, COUNT(*) AS value
FROM tmp_legacy_teaching_class_migration_classes;
SELECT 'legacy_teaching_class_orders_staged' AS metric, COUNT(*) AS value
FROM tmp_legacy_teaching_class_migration_orders;
SELECT 'education_classes_migrated' AS metric, COUNT(*) AS value
FROM education_classes ec
WHERE ec.id >= {LEGACY_TEACHING_CLASS_ID_OFFSET}
  AND EXISTS (
      SELECT 1
      FROM tmp_legacy_teaching_class_migration_classes c
      WHERE c.class_id = ec.id
  )
  AND ec.is_deleted = FALSE;
SELECT 'orders_class_id_updated' AS metric, COUNT(*) AS value
FROM c_orders co
WHERE co.is_deleted = FALSE
  AND EXISTS (
      SELECT 1
      FROM tmp_legacy_teaching_class_migration_orders o
      WHERE o.order_id = co.id
        AND o.class_id = co.teaching_class_id
  );
SELECT 'class_students_migrated' AS metric, COUNT(*) AS value
FROM education_class_students ecs
WHERE ecs.is_deleted = FALSE
  AND EXISTS (
      SELECT 1
      FROM tmp_legacy_teaching_class_migration_classes c
      WHERE c.class_id = ecs.class_id
  );
SELECT 'students_with_multiple_classes' AS metric, COUNT(*) AS value
FROM (
    SELECT student_id
    FROM tmp_legacy_teaching_class_migration_orders
    WHERE student_id IS NOT NULL
    GROUP BY student_id
    HAVING COUNT(DISTINCT class_id) > 1
) multi;
SELECT 'classes_unmatched_head_teacher' AS metric, COUNT(*) AS value
FROM tmp_legacy_teaching_class_migration_classes
WHERE head_teacher_matched = FALSE;
SELECT 'derived_transfer_classes' AS metric, COUNT(*) AS value
FROM tmp_legacy_teaching_class_migration_classes
WHERE class_id >= {LEGACY_TEACHING_CLASS_TRANSFER_ID_OFFSET};
SELECT 'teacher_mismatch_orders' AS metric, COUNT(*) AS value
FROM tmp_legacy_teaching_class_migration_orders o
JOIN tmp_legacy_teaching_class_migration_classes c ON c.class_id = ({LEGACY_TEACHING_CLASS_ID_OFFSET} + o.legacy_class_id)
WHERE o.order_teacher_id IS NOT NULL
  AND o.order_teacher_id <> c.head_teacher_id;
SELECT 'orders_missing_target_class' AS metric, COUNT(*) AS value
FROM tmp_legacy_teaching_class_migration_orders o
WHERE NOT EXISTS (
    SELECT 1 FROM tmp_legacy_teaching_class_migration_classes c WHERE c.class_id = o.class_id
);
SELECT 'orders_missing_target_student' AS metric, COUNT(*) AS value
FROM tmp_legacy_teaching_class_migration_orders
WHERE order_id IS NOT NULL AND student_id IS NULL;

COMMIT;
"""
        )


def get_legacy_teaching_class_source_counts() -> LegacyTeachingClassSourceCounts:
    """Return source and target-match counts for legacy teaching classes."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    result = LegacyTeachingClassSourceCounts()
    with source_engine.connect() as source, target_engine.connect() as target:
        result.source_classes_total = _scalar(source, "SELECT COUNT(*) FROM teaching_class")
        result.source_classes_active = _scalar(source, "SELECT COUNT(*) FROM teaching_class WHERE deleted_at IS NULL")
        result.source_order_rows = _scalar(
            source,
            """
            SELECT COUNT(*)
            FROM students s
            JOIN teaching_class tc ON tc.id = s.teaching_class_id AND tc.deleted_at IS NULL
            WHERE s.deleted_at IS NULL
              AND s.teaching_class_id IS NOT NULL
            """,
        )
        active_classes = _fetch_legacy_classes(source, None)
        user_map, _legacy_user_names = _legacy_user_real_name_map(source, target)
        result.unmatched_head_teachers = sum(
            1
            for row in active_classes
            if _positive_int(row.get("edu_user_id")) is not None
            and _positive_int(row.get("edu_user_id")) not in user_map
        )
        legacy_order_rows = _fetch_legacy_class_orders(source, None)
        legacy_student_ids = [int(row["legacy_student_id"]) for row in legacy_order_rows]
        if legacy_student_ids:
            target_orders = _target_order_map(target, set(legacy_student_ids))
            order_stage_rows: list[dict[str, Any]] = []
            class_payloads = _base_class_payloads(active_classes, user_map, _legacy_user_names, _fallback_head_teacher(target), None)
            split_summary = LegacyTeachingClassSqlSummary()
            class_payloads.update(
                _derived_class_payloads(
                    active_classes,
                    legacy_order_rows,
                    user_map,
                    _legacy_user_names,
                    _fallback_head_teacher(target),
                    class_payloads,
                    split_summary,
                )
            )
            result.unmatched_order_teachers = len(split_summary.unmatched_order_teachers)
            for row in legacy_order_rows:
                target_order = target_orders.get(int(row["legacy_student_id"]))
                if target_order is None:
                    continue
                result.matched_orders += 1
                if target_order.get("student_id") is None:
                    result.missing_target_students += 1
                else:
                    result.matched_students += 1
                order_stage_rows.append(_order_stage_payload(row, target_order, class_payloads, user_map, _legacy_user_names))
            result.missing_target_orders = max(result.source_order_rows - result.matched_orders, 0)
            result.students_with_multiple_classes = _students_with_multiple_classes(order_stage_rows)
            result.derived_classes = sum(
                1 for payload in class_payloads.values() if _safe_int(payload.get("class_id"), 0) >= LEGACY_TEACHING_CLASS_TRANSFER_ID_OFFSET
            )
            result.teacher_mismatch_orders = sum(1 for row in order_stage_rows if _safe_int(row.get("class_id"), 0) >= LEGACY_TEACHING_CLASS_TRANSFER_ID_OFFSET)
    return result


def export_legacy_teaching_class_sql(
    output_path: str | None = None,
    min_legacy_class_id: int | None = None,
) -> tuple[Path, LegacyTeachingClassSqlSummary]:
    """Export legacy teaching class migration SQL without writing target data."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    output = (
        Path(output_path)
        if output_path
        else Path("rb_local") / f"legacy_teaching_class_migration_{datetime.now():%Y%m%d_%H%M%S}.sql"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    summary = LegacyTeachingClassSqlSummary()

    with source_engine.connect() as source, target_engine.connect() as target:
        writer = LegacyTeachingClassSqlWriter(output)
        try:
            writer.write_header(min_legacy_class_id)
            _export_legacy_teaching_class_sql(source, target, writer, summary, min_legacy_class_id)
            writer.write_footer()
        finally:
            writer.close()
    return output, summary


def _export_legacy_teaching_class_sql(
    source: Connection,
    target: Connection,
    writer: LegacyTeachingClassSqlWriter,
    summary: LegacyTeachingClassSqlSummary,
    min_legacy_class_id: int | None,
) -> None:
    """Build staging rows for legacy classes and migrated order links."""
    with sync_stage("legacy teaching class source fetch"):
        classes = _fetch_legacy_classes(source, min_legacy_class_id)
        orders = _fetch_legacy_class_orders(source, min_legacy_class_id)
    summary.source_classes = len(classes)
    summary.source_order_rows = len(orders)

    with sync_stage("legacy teaching class mapping preload"):
        user_map, legacy_user_names = _legacy_user_real_name_map(source, target)
        fallback_user = _fallback_head_teacher(target)
        target_orders = _target_order_map(target, {_safe_int(row.get("legacy_student_id")) for row in orders})

    class_ids = {_safe_int(row.get("id")) for row in classes}
    order_rows: list[dict[str, Any]] = []
    status_counter: Counter[str] = Counter()

    with sync_stage("legacy teaching class split rows"):
        class_payloads = _base_class_payloads(classes, user_map, legacy_user_names, fallback_user, summary)
        derived_payloads = _derived_class_payloads(
            classes,
            orders,
            user_map,
            legacy_user_names,
            fallback_user,
            class_payloads,
            summary,
        )
        class_payloads.update(derived_payloads)
        class_rows = sorted(class_payloads.values(), key=lambda item: (int(item["class_id"]), str(item["class_no"])))
        for payload in class_rows:
            status_counter[payload["status"]] += 1
        summary.classes_staged = len(class_rows)
        summary.derived_classes = len(derived_payloads)

    progress = ProgressReporter("legacy teaching class order SQL rows", len(orders))
    for row in orders:
        legacy_class_id = _safe_int(row.get("teaching_class_id"))
        if legacy_class_id not in class_ids:
            progress.advance()
            continue
        target_order = target_orders.get(_safe_int(row.get("legacy_student_id")))
        if target_order is None:
            summary.missing_target_orders += 1
        elif target_order.get("student_id") is None:
            summary.missing_target_students += 1
            summary.matched_orders += 1
        else:
            summary.matched_orders += 1
            summary.matched_students += 1
        order_payload = _order_stage_payload(row, target_order, class_payloads, user_map, legacy_user_names)
        if _safe_int(order_payload.get("class_id"), 0) >= LEGACY_TEACHING_CLASS_TRANSFER_ID_OFFSET:
            summary.teacher_mismatch_orders += 1
        order_rows.append(order_payload)
        summary.orders_staged += 1
        progress.advance()
    progress.finish()

    summary.students_with_multiple_classes = _students_with_multiple_classes(order_rows)
    summary.class_status_counts = dict(status_counter)
    with sync_stage("legacy teaching class SQL COPY blocks"):
        writer.write_rows("tmp_legacy_teaching_class_migration_classes", class_rows)
        writer.write_rows("tmp_legacy_teaching_class_migration_orders", order_rows)


def _fetch_legacy_classes(source: Connection, min_legacy_class_id: int | None) -> list[dict[str, Any]]:
    """Fetch active legacy teaching classes using only confirmed source columns."""
    timestamp_columns = _existing_columns(source, "teaching_class", {"created_at", "updated_at"})
    created_expr = "created_at" if "created_at" in timestamp_columns else "NULL AS created_at"
    updated_expr = "updated_at" if "updated_at" in timestamp_columns else "NULL AS updated_at"
    filter_sql = "AND id >= :min_id" if min_legacy_class_id is not None else ""
    params = {"min_id": min_legacy_class_id} if min_legacy_class_id is not None else {}
    return _fetchall(
        source,
        f"""
        SELECT id, name, edu_user_id, status, {created_expr}, {updated_expr}
        FROM teaching_class
        WHERE deleted_at IS NULL
          {filter_sql}
        ORDER BY id
        """,
        params,
    )


def _fetch_legacy_class_orders(source: Connection, min_legacy_class_id: int | None) -> list[dict[str, Any]]:
    """Fetch legacy student order rows that reference active teaching classes."""
    timestamp_columns = _existing_columns(source, "students", {"created_at", "updated_at"})
    created_expr = "s.created_at" if "created_at" in timestamp_columns else "NULL AS legacy_student_created_at"
    updated_expr = "s.updated_at" if "updated_at" in timestamp_columns else "NULL AS legacy_student_updated_at"
    if created_expr == "s.created_at":
        created_expr = "s.created_at AS legacy_student_created_at"
    if updated_expr == "s.updated_at":
        updated_expr = "s.updated_at AS legacy_student_updated_at"
    filter_sql = "AND tc.id >= :min_id" if min_legacy_class_id is not None else ""
    params = {"min_id": min_legacy_class_id} if min_legacy_class_id is not None else {}
    return _fetchall(
        source,
        f"""
        SELECT
            s.id AS legacy_student_id,
            s.teaching_class_id,
            s.user_id AS legacy_order_teacher_id,
            {created_expr},
            {updated_expr}
        FROM students s
        JOIN teaching_class tc ON tc.id = s.teaching_class_id AND tc.deleted_at IS NULL
        WHERE s.deleted_at IS NULL
          AND s.teaching_class_id IS NOT NULL
          {filter_sql}
        ORDER BY s.teaching_class_id, s.id
        """,
        params,
    )


def _existing_columns(connection: Connection, table_name: str, names: set[str]) -> set[str]:
    """Return the subset of column names that exists in one source table."""
    columns = {column["name"] for column in inspect(connection).get_columns(table_name)}
    return columns.intersection(names)


def _class_stage_payload(
    row: dict[str, Any],
    user_map: dict[int, int],
    legacy_user_names: dict[int, str],
    fallback_user: dict[str, Any],
    summary: LegacyTeachingClassSqlSummary,
) -> dict[str, Any]:
    """Build one staging row for education_classes."""
    legacy_class_id = int(row["id"])
    legacy_head_teacher_id = _positive_int(row.get("edu_user_id"))
    matched_user_id = user_map.get(legacy_head_teacher_id) if legacy_head_teacher_id is not None else None
    legacy_teacher_name = legacy_user_names.get(legacy_head_teacher_id) if legacy_head_teacher_id is not None else None
    head_teacher_matched = matched_user_id is not None
    if legacy_head_teacher_id is not None and not head_teacher_matched:
        summary.unmatched_head_teachers.append(
            {
                "legacyClassId": legacy_class_id,
                "legacyUserId": legacy_head_teacher_id,
                "legacyUserName": legacy_teacher_name,
            }
        )
    class_name = _clean_text(row.get("name")) or f"旧系统班级{legacy_class_id}"
    legacy_status = _safe_int(row.get("status"), None)
    status = "ACTIVE" if legacy_status == 1 else "DISABLED"
    remark_parts = [f"旧系统班级ID：{legacy_class_id}", f"旧系统状态：{legacy_status if legacy_status is not None else '空'}"]
    if legacy_head_teacher_id is not None:
        remark_parts.append(f"旧班主任ID：{legacy_head_teacher_id}")
    if legacy_head_teacher_id is not None and not head_teacher_matched:
        remark_parts.append(f"旧班主任未匹配，使用兜底用户：{fallback_user['real_name']}")
    elif legacy_head_teacher_id is None:
        remark_parts.append(f"旧班主任为空，使用兜底用户：{fallback_user['real_name']}")
    return {
        "legacy_class_id": legacy_class_id,
        "class_id": LEGACY_TEACHING_CLASS_ID_OFFSET + legacy_class_id,
        "class_name": class_name[:128],
        "class_no": f"BJLEG{legacy_class_id:06d}",
        "legacy_status": legacy_status,
        "status": status,
        "legacy_head_teacher_id": legacy_head_teacher_id,
        "head_teacher_id": matched_user_id or fallback_user["id"],
        "head_teacher_name": (_clean_text(legacy_teacher_name) or fallback_user["real_name"])[:64],
        "head_teacher_matched": head_teacher_matched,
        "remark": "；".join(remark_parts),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }


def _base_class_payloads(
    classes: list[dict[str, Any]],
    user_map: dict[int, int],
    legacy_user_names: dict[int, str],
    fallback_user: dict[str, Any],
    summary: LegacyTeachingClassSqlSummary | None,
) -> dict[tuple[int, int | None], dict[str, Any]]:
    """Build base class staging rows keyed by legacy class and target teacher."""
    result: dict[tuple[int, int | None], dict[str, Any]] = {}
    progress = ProgressReporter("legacy teaching class SQL rows", len(classes))
    for row in classes:
        payload = _class_stage_payload(row, user_map, legacy_user_names, fallback_user, summary)
        result[(int(row["id"]), _safe_int(payload["head_teacher_id"], None))] = payload
        progress.advance()
    progress.finish()
    return result


def _derived_class_payloads(
    classes: list[dict[str, Any]],
    orders: list[dict[str, Any]],
    user_map: dict[int, int],
    legacy_user_names: dict[int, str],
    fallback_user: dict[str, Any],
    base_payloads: dict[tuple[int, int | None], dict[str, Any]],
    summary: LegacyTeachingClassSqlSummary | None,
) -> dict[tuple[int, int | None], dict[str, Any]]:
    """Build derived transfer classes when order teacher differs from class teacher."""
    classes_by_id = {int(row["id"]): row for row in classes}
    order_teacher_keys: set[tuple[int, int]] = set()
    for row in orders:
        legacy_class_id = _safe_int(row.get("teaching_class_id"), None)
        order_teacher_id = _positive_int(row.get("legacy_order_teacher_id"))
        if legacy_class_id is None or order_teacher_id is None or legacy_class_id not in classes_by_id:
            continue
        target_teacher_id = user_map.get(order_teacher_id)
        if target_teacher_id is None:
            if summary is not None:
                summary.unmatched_order_teachers.append(
                    {
                        "legacyClassId": legacy_class_id,
                        "legacyStudentId": row.get("legacy_student_id"),
                        "legacyUserId": order_teacher_id,
                        "legacyUserName": legacy_user_names.get(order_teacher_id),
                    }
                )
            continue
        base_payload = _base_payload_for_class(base_payloads, legacy_class_id)
        if base_payload is not None and target_teacher_id == _safe_int(base_payload.get("head_teacher_id"), None):
            continue
        order_teacher_keys.add((legacy_class_id, target_teacher_id))

    result: dict[tuple[int, int | None], dict[str, Any]] = {}
    for derived_index, (legacy_class_id, target_teacher_id) in enumerate(sorted(order_teacher_keys), start=1):
        source_class = classes_by_id[legacy_class_id]
        base_payload = _base_payload_for_class(base_payloads, legacy_class_id)
        base_name = _clean_text(source_class.get("name")) or f"旧系统班级{legacy_class_id}"
        teacher_name = _target_teacher_name(target_teacher_id, user_map, legacy_user_names) or fallback_user["real_name"]
        class_id = _derived_class_id(legacy_class_id, target_teacher_id)
        remark_parts = [
            f"旧系统班级ID：{legacy_class_id}",
            f"旧系统状态：{_safe_int(source_class.get('status'), None) if _safe_int(source_class.get('status'), None) is not None else '空'}",
            f"因学员班主任与原班级班主任不一致拆分；原班级：{base_payload.get('class_name') if base_payload else base_name}",
            f"拆分班主任：{teacher_name}",
        ]
        result[(legacy_class_id, target_teacher_id)] = {
            "legacy_class_id": legacy_class_id,
            "class_id": class_id,
            "class_name": _derived_class_name(base_name, teacher_name),
            "class_no": f"BJLEG{legacy_class_id:06d}T{derived_index:02d}",
            "legacy_status": _safe_int(source_class.get("status"), None),
            "status": "ACTIVE" if _safe_int(source_class.get("status"), None) == 1 else "DISABLED",
            "legacy_head_teacher_id": _legacy_user_id_for_target(target_teacher_id, user_map),
            "head_teacher_id": target_teacher_id,
            "head_teacher_name": teacher_name[:64],
            "head_teacher_matched": True,
            "remark": "；".join(remark_parts),
            "created_at": source_class.get("created_at"),
            "updated_at": source_class.get("updated_at") or source_class.get("created_at"),
        }
    return result


def _class_payload_for_order(
    class_payloads: dict[tuple[int, int | None], dict[str, Any]],
    legacy_class_id: int | None,
    order_teacher_id: int | None,
) -> dict[str, Any] | None:
    """Return the target class payload for one legacy order."""
    if legacy_class_id is None:
        return None
    if order_teacher_id is not None:
        derived = class_payloads.get((legacy_class_id, order_teacher_id))
        if derived is not None:
            return derived
    return _base_payload_for_class(class_payloads, legacy_class_id)


def _base_payload_for_class(
    class_payloads: dict[tuple[int, int | None], dict[str, Any]],
    legacy_class_id: int,
) -> dict[str, Any] | None:
    """Return the base migrated class payload for one legacy class."""
    for (payload_legacy_class_id, _teacher_id), payload in class_payloads.items():
        if payload_legacy_class_id == legacy_class_id and _safe_int(payload.get("class_id"), 0) < LEGACY_TEACHING_CLASS_TRANSFER_ID_OFFSET:
            return payload
    return None


def _derived_class_id(legacy_class_id: int, target_teacher_id: int) -> int:
    """Return a deterministic ID for one derived class."""
    return LEGACY_TEACHING_CLASS_TRANSFER_ID_OFFSET + legacy_class_id * 10_000 + target_teacher_id


def _derived_class_name(base_name: str, teacher_name: str) -> str:
    """Return a derived class name with the target teacher suffix."""
    suffix = f"-转{teacher_name}"
    max_base_length = max(1, 128 - len(suffix))
    return f"{base_name[:max_base_length]}{suffix}"


def _target_teacher_name(
    target_teacher_id: int,
    user_map: dict[int, int],
    legacy_user_names: dict[int, str],
) -> str | None:
    """Return teacher name from the legacy user that maps to one target user."""
    for legacy_user_id, mapped_user_id in user_map.items():
        if mapped_user_id == target_teacher_id:
            return _clean_text(legacy_user_names.get(legacy_user_id))
    return None


def _legacy_user_id_for_target(target_teacher_id: int, user_map: dict[int, int]) -> int | None:
    """Return the first legacy user id that maps to one target user."""
    for legacy_user_id, mapped_user_id in sorted(user_map.items()):
        if mapped_user_id == target_teacher_id:
            return legacy_user_id
    return None


def _order_stage_payload(
    row: dict[str, Any],
    target_order: dict[str, Any] | None,
    class_payloads: dict[tuple[int, int | None], dict[str, Any]],
    user_map: dict[int, int],
    legacy_user_names: dict[int, str],
) -> dict[str, Any]:
    """Build one staging row for order class backfill and class students."""
    legacy_class_id = _safe_int(row.get("teaching_class_id"))
    legacy_order_teacher_id = _positive_int(row.get("legacy_order_teacher_id"))
    order_teacher_id = user_map.get(legacy_order_teacher_id) if legacy_order_teacher_id is not None else None
    order_teacher_name = _clean_text(legacy_user_names.get(legacy_order_teacher_id)) if legacy_order_teacher_id is not None else None
    class_payload = _class_payload_for_order(class_payloads, legacy_class_id, order_teacher_id)
    class_id = class_payload.get("class_id") if class_payload else LEGACY_TEACHING_CLASS_ID_OFFSET + legacy_class_id
    return {
        "legacy_student_id": _safe_int(row.get("legacy_student_id")),
        "legacy_class_id": legacy_class_id,
        "class_id": class_id,
        "legacy_order_teacher_id": legacy_order_teacher_id,
        "order_teacher_id": order_teacher_id,
        "order_teacher_name": order_teacher_name,
        "legacy_student_created_at": row.get("legacy_student_created_at"),
        "legacy_student_updated_at": row.get("legacy_student_updated_at") or row.get("legacy_student_created_at"),
        "order_id": target_order.get("order_id") if target_order else None,
        "student_id": target_order.get("student_id") if target_order else None,
        "product_id": target_order.get("product_id") if target_order else None,
        "product_name": target_order.get("product_name") if target_order else None,
        "certificate_id": target_order.get("certificate_id") if target_order else None,
        "certificate_name": target_order.get("certificate_name") if target_order else None,
        "student_name": target_order.get("student_name") if target_order else None,
        "phone": target_order.get("phone") if target_order else None,
        "order_created_at": target_order.get("order_created_at") if target_order else None,
        "order_updated_at": target_order.get("order_updated_at") if target_order else None,
    }


def _target_order_map(target: Connection, legacy_student_ids: set[int]) -> dict[int, dict[str, Any]]:
    """Return migrated target order snapshots keyed by old jh-oa student id."""
    ids = sorted({item for item in legacy_student_ids if item > 0})
    if not ids:
        return {}
    rows = _fetchall(
        target,
        """
        SELECT
            co.legacy_student_id,
            co.id AS order_id,
            co.student_id,
            co.product_id,
            co.product_name,
            co.certificate_id,
            co.certificate_name,
            co.created_at AS order_created_at,
            co.updated_at AS order_updated_at,
            co.teacher_id,
            uu.real_name AS teacher_name,
            s.student_name,
            s.phone
        FROM c_orders co
        LEFT JOIN students s ON s.id = co.student_id AND s.is_deleted = FALSE
        LEFT JOIN unified_users uu ON uu.id = co.teacher_id AND uu.is_deleted = FALSE
        WHERE co.is_deleted = FALSE
          AND co.source_type = 'legacy_student'
          AND co.legacy_student_id IN :ids
        """,
        {"ids": ids},
    )
    return {int(row["legacy_student_id"]): dict(row) for row in rows if row.get("legacy_student_id") is not None}


def _fallback_head_teacher(target: Connection) -> dict[str, Any]:
    """Return one existing target user for classes whose legacy teacher cannot be matched."""
    rows = _fetchall(
        target,
        """
        SELECT id, real_name
        FROM unified_users
        WHERE is_deleted = FALSE
          AND COALESCE(status, 'ACTIVE') = 'ACTIVE'
        ORDER BY id
        LIMIT 1
        """,
    )
    if not rows:
        rows = _fetchall(
            target,
            """
            SELECT id, real_name
            FROM unified_users
            WHERE is_deleted = FALSE
            ORDER BY id
            LIMIT 1
            """,
        )
    if not rows:
        raise RuntimeError("目标库 unified_users 中没有可用用户，无法为旧班级生成非空班主任")
    return {"id": int(rows[0]["id"]), "real_name": _clean_text(rows[0].get("real_name")) or f"用户{rows[0]['id']}"}


def _legacy_user_real_name_map(source: Connection, target: Connection) -> tuple[dict[int, int], dict[int, str]]:
    """Return old jh-oa user id to new unified_users.id by matching display names."""
    old_users = _fetchall(
        source,
        """
        SELECT id, name
        FROM users
        WHERE deleted_at IS NULL
        """,
    )
    legacy_user_names = {
        int(row["id"]): _clean_text(row.get("name")) or f"旧用户{row['id']}"
        for row in old_users
    }
    result: dict[int, int] = {}
    names = sorted({name for name in legacy_user_names.values() if name})
    if names:
        for row in _fetchall(
            target,
            """
            SELECT BTRIM(real_name) AS real_name, MIN(id) AS id
            FROM unified_users
            WHERE BTRIM(real_name) IN :ids AND is_deleted = FALSE
            GROUP BY BTRIM(real_name)
            """,
            {"ids": names},
        ):
            for legacy_id, name in legacy_user_names.items():
                if name == row["real_name"]:
                    result[legacy_id] = int(row["id"])
    return result, legacy_user_names


def _students_with_multiple_classes(order_rows: list[dict[str, Any]]) -> int:
    """Return target student count whose legacy orders point to multiple classes."""
    student_classes: dict[int, set[int]] = defaultdict(set)
    for row in order_rows:
        student_id = _safe_int(row.get("student_id"), None)
        class_id = _safe_int(row.get("class_id"), None)
        if student_id is not None and class_id is not None:
            student_classes[student_id].add(class_id)
    return sum(1 for class_ids in student_classes.values() if len(class_ids) > 1)


def _safe_int(value: Any, default: int | None = 0) -> int | None:
    """Return an integer converted from a loose legacy value."""
    try:
        if value is None or value == "":
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _positive_int(value: Any) -> int | None:
    """Return a positive integer or None."""
    result = _safe_int(value, None)
    if result is None or result <= 0:
        return None
    return result


def _clean_text(value: Any) -> str | None:
    """Normalize legacy text values."""
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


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
