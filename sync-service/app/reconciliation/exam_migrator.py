from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.progress import ProgressReporter, sync_stage
from app.reconciliation.student_migrator import _student_source_url


SUBJECTS = {
    "THEORY": {"name": "理论", "legacy_type": 1},
    "PRACTICE": {"name": "实操", "legacy_type": 2},
}
PASS_STATUS_MAP = {0: "FAILED", 1: "PASSED", 2: "UNKNOWN"}
FAILED_STATUSES = {"FAILED", "ABSENT"}
LEGACY_FILE_BASE_URL = "https://hl.hlxfjy.cn"


@dataclass
class ExamSyncSummary:
    """Counters for legacy exam synchronization."""

    source_total: int = 0
    matched_orders: int = 0
    unmatched_legacy_students: int = 0
    score_rows_upserted: int = 0
    arrangement_rows_upserted: int = 0
    skipped_non_fire: int = 0


ARRANGEMENT_STAGE_COLUMNS = [
    "legacy_exam_id",
    "order_id",
    "student_id",
    "round_no",
    "payment_no",
    "attempt_no",
    "makeup_type",
    "registration_status",
    "pre_registration_no",
    "preselected_exam_time",
    "admission_exam_time",
    "is_shortlisted",
    "remark",
]

SCORE_STAGE_COLUMNS = [
    "order_id",
    "student_id",
    "round_no",
    "payment_no",
    "attempt_no",
    "rule_subject_id",
    "subject_type",
    "subject_name",
    "score",
    "pass_status",
    "exam_time",
    "exam_time_period",
    "makeup_type",
    "legacy_exam_id",
    "legacy_student_id",
    "raw_snapshot",
]

ORDER_STAGE_COLUMNS = [
    "legacy_exam_id",
    "order_id",
    "exam_status",
    "exam_next_action",
    "certificate_status",
    "certificate_receiver_type",
    "certificate_received_at",
    "certificate_receive_file",
]

STAGE_COLUMNS = {
    "tmp_legacy_exam_migration_arrangements": ARRANGEMENT_STAGE_COLUMNS,
    "tmp_legacy_exam_migration_scores": SCORE_STAGE_COLUMNS,
    "tmp_legacy_exam_migration_orders": ORDER_STAGE_COLUMNS,
}


class LegacyExamSqlWriter:
    """Write one PostgreSQL SQL file for legacy exam arrangement and score migration."""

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

    def write_header(self, min_legacy_exam_id: int | None) -> None:
        """Write SQL prelude and staging-table definitions."""
        self._handle.write(
            f"""-- 老系统考试成绩迁移离线导入 SQL
-- 生成方式：PYTHONPATH=sync-service python sync-service/app/main.py sync-legacy-exams
-- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}
-- 执行方式：psql -v ON_ERROR_STOP=1 -f {self.output_path.name}
-- 注意：普通 SQL 编辑器通常不支持 COPY FROM stdin 数据段。

BEGIN;
SET LOCAL client_min_messages = warning;

CREATE TEMP TABLE tmp_legacy_exam_migration_arrangements (
    legacy_exam_id INTEGER,
    order_id INTEGER,
    student_id INTEGER,
    round_no INTEGER,
    payment_no INTEGER,
    attempt_no INTEGER,
    makeup_type VARCHAR(32),
    registration_status VARCHAR(32),
    pre_registration_no VARCHAR(100),
    preselected_exam_time TIMESTAMPTZ,
    admission_exam_time TIMESTAMPTZ,
    is_shortlisted BOOLEAN,
    remark TEXT
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_exam_migration_scores (
    order_id INTEGER,
    student_id INTEGER,
    round_no INTEGER,
    payment_no INTEGER,
    attempt_no INTEGER,
    rule_subject_id INTEGER,
    subject_type VARCHAR(32),
    subject_name VARCHAR(64),
    score NUMERIC(6, 2),
    pass_status VARCHAR(32),
    exam_time TIMESTAMPTZ,
    exam_time_period VARCHAR(20),
    makeup_type VARCHAR(32),
    legacy_exam_id INTEGER,
    legacy_student_id INTEGER,
    raw_snapshot JSONB
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_exam_migration_orders (
    legacy_exam_id INTEGER,
    order_id INTEGER,
    exam_status VARCHAR(32),
    exam_next_action VARCHAR(32),
    certificate_status VARCHAR(32),
    certificate_receiver_type VARCHAR(32),
    certificate_received_at VARCHAR(64),
    certificate_receive_file JSONB
) ON COMMIT DROP;

"""
        )
        if min_legacy_exam_id is not None:
            self._handle.write(f"-- 本文件仅包含 legacy exams.id >= {min_legacy_exam_id} 的源数据。\n\n")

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
        """Write set-based upsert SQL and verification counts."""
        if self._current_table is not None:
            self.end_copy()
        self._handle.write(
            """
CREATE INDEX tmp_legacy_exam_migration_arrangements_key_idx
    ON tmp_legacy_exam_migration_arrangements (order_id, round_no, payment_no, attempt_no);
CREATE INDEX tmp_legacy_exam_migration_scores_key_idx
    ON tmp_legacy_exam_migration_scores (order_id, legacy_exam_id, round_no, attempt_no, subject_type);
CREATE INDEX tmp_legacy_exam_migration_orders_order_idx
    ON tmp_legacy_exam_migration_orders (order_id);
ANALYZE tmp_legacy_exam_migration_arrangements;
ANALYZE tmp_legacy_exam_migration_scores;
ANALYZE tmp_legacy_exam_migration_orders;

DELETE FROM education_exam_scores es
USING (
    SELECT DISTINCT order_id, legacy_exam_id
    FROM tmp_legacy_exam_migration_orders
) legacy
WHERE es.order_id = legacy.order_id
  AND es.legacy_exam_id = legacy.legacy_exam_id;

DELETE FROM education_exam_arrangements a
USING (
    SELECT DISTINCT order_id
    FROM tmp_legacy_exam_migration_arrangements
) migrated_orders
WHERE a.order_id = migrated_orders.order_id
  AND NOT EXISTS (
      SELECT 1 FROM education_exam_scores s WHERE s.arrangement_id = a.id
  )
  AND EXISTS (
      SELECT 1
      FROM education_exam_arrangements newer
      WHERE newer.order_id = a.order_id
        AND newer.round_no = a.round_no
        AND newer.payment_no = a.payment_no
        AND newer.attempt_no = a.attempt_no
        AND newer.id > a.id
  );

CREATE TEMP TABLE tmp_legacy_exam_migration_arrangement_dedup AS
SELECT DISTINCT ON (order_id, round_no, payment_no, attempt_no)
    legacy_exam_id, order_id, student_id, round_no, payment_no, attempt_no,
    makeup_type, registration_status, pre_registration_no, preselected_exam_time,
    admission_exam_time, is_shortlisted, remark
FROM tmp_legacy_exam_migration_arrangements
ORDER BY order_id, round_no, payment_no, attempt_no, legacy_exam_id DESC;

UPDATE education_exam_arrangements a
SET student_id = t.student_id,
    makeup_type = t.makeup_type,
    registration_status = t.registration_status,
    pre_registration_no = COALESCE(t.pre_registration_no, a.pre_registration_no),
    is_shortlisted = t.is_shortlisted,
    shortlisted_at = CASE
        WHEN t.is_shortlisted AND a.shortlisted_at IS NULL THEN NOW()
        WHEN NOT t.is_shortlisted THEN NULL
        ELSE a.shortlisted_at
    END,
    preselected_exam_time = COALESCE(a.preselected_exam_time, t.preselected_exam_time),
    admission_exam_time = t.admission_exam_time,
    time_mismatch = FALSE,
    updated_by = 1,
    updated_at = NOW(),
    remark = t.remark
FROM tmp_legacy_exam_migration_arrangement_dedup t
WHERE a.order_id = t.order_id
  AND a.round_no = t.round_no
  AND a.payment_no = t.payment_no
  AND a.attempt_no = t.attempt_no;

INSERT INTO education_exam_arrangements (
    order_id, student_id, round_no, payment_no, attempt_no,
    makeup_type, registration_status, pre_registration_no, is_shortlisted, shortlisted_at,
    preselected_exam_time, admission_exam_time, time_mismatch, created_by, updated_by, remark
)
SELECT
    t.order_id, t.student_id, t.round_no, t.payment_no, t.attempt_no,
    t.makeup_type, t.registration_status, t.pre_registration_no, t.is_shortlisted,
    CASE WHEN t.is_shortlisted THEN NOW() ELSE NULL END,
    t.preselected_exam_time, t.admission_exam_time, FALSE, 1, 1, t.remark
FROM tmp_legacy_exam_migration_arrangement_dedup t
WHERE NOT EXISTS (
    SELECT 1
    FROM education_exam_arrangements a
    WHERE a.order_id = t.order_id
      AND a.round_no = t.round_no
      AND a.payment_no = t.payment_no
      AND a.attempt_no = t.attempt_no
);

CREATE TEMP TABLE tmp_legacy_exam_migration_arrangement_resolved AS
SELECT DISTINCT ON (t.order_id, t.round_no, t.payment_no, t.attempt_no)
    t.order_id,
    t.round_no,
    t.payment_no,
    t.attempt_no,
    a.id AS arrangement_id
FROM tmp_legacy_exam_migration_arrangement_dedup t
JOIN education_exam_arrangements a
  ON a.order_id = t.order_id
 AND a.round_no = t.round_no
 AND a.payment_no = t.payment_no
 AND a.attempt_no = t.attempt_no
ORDER BY t.order_id, t.round_no, t.payment_no, t.attempt_no, a.id DESC;

INSERT INTO education_exam_scores (
    order_id, student_id, round_no, payment_no, attempt_no,
    arrangement_id, rule_subject_id, subject_type, subject_name, score, pass_status,
    exam_time, exam_time_period, makeup_type, legacy_exam_id, legacy_student_id,
    synced_at, raw_snapshot, created_by, updated_by
)
SELECT
    s.order_id, s.student_id, s.round_no, s.payment_no, s.attempt_no,
    ar.arrangement_id, s.rule_subject_id, s.subject_type, s.subject_name, s.score, s.pass_status,
    s.exam_time, s.exam_time_period, s.makeup_type, s.legacy_exam_id, s.legacy_student_id,
    NOW(), s.raw_snapshot, 1, 1
FROM tmp_legacy_exam_migration_scores s
LEFT JOIN tmp_legacy_exam_migration_arrangement_resolved ar
  ON ar.order_id = s.order_id
 AND ar.round_no = s.round_no
 AND ar.payment_no = s.payment_no
 AND ar.attempt_no = s.attempt_no
ON CONFLICT (legacy_exam_id, order_id, round_no, attempt_no, subject_type)
DO UPDATE SET
    order_id = EXCLUDED.order_id,
    student_id = EXCLUDED.student_id,
    round_no = EXCLUDED.round_no,
    payment_no = EXCLUDED.payment_no,
    arrangement_id = EXCLUDED.arrangement_id,
    rule_subject_id = EXCLUDED.rule_subject_id,
    subject_name = EXCLUDED.subject_name,
    score = EXCLUDED.score,
    pass_status = EXCLUDED.pass_status,
    exam_time = EXCLUDED.exam_time,
    exam_time_period = EXCLUDED.exam_time_period,
    makeup_type = EXCLUDED.makeup_type,
    legacy_student_id = EXCLUDED.legacy_student_id,
    synced_at = NOW(),
    raw_snapshot = EXCLUDED.raw_snapshot,
    updated_by = 1,
    updated_at = NOW();

WITH latest_order_snapshot AS (
    SELECT DISTINCT ON (order_id)
        order_id,
        exam_status,
        exam_next_action,
        certificate_status,
        certificate_receiver_type,
        certificate_received_at,
        certificate_receive_file
    FROM tmp_legacy_exam_migration_orders
    ORDER BY order_id, legacy_exam_id DESC
)
UPDATE c_orders co
SET exam_status = t.exam_status,
    exam_next_action = t.exam_next_action,
    certificate_status = t.certificate_status,
    certificate_receiver_type = t.certificate_receiver_type,
    certificate_received_at = t.certificate_received_at,
    certificate_receive_file = t.certificate_receive_file,
    updated_at = NOW(),
    updated_by = 1
FROM latest_order_snapshot t
WHERE co.id = t.order_id;

SELECT 'legacy_exam_arrangement_stage_rows' AS metric, COUNT(*) AS value FROM tmp_legacy_exam_migration_arrangements
UNION ALL
SELECT 'legacy_exam_score_stage_rows' AS metric, COUNT(*) AS value FROM tmp_legacy_exam_migration_scores
UNION ALL
SELECT 'legacy_exam_order_stage_rows' AS metric, COUNT(*) AS value FROM tmp_legacy_exam_migration_orders;

COMMIT;
"""
        )


def _statement(query: str):
    """Build a SQL text statement with optional expanding params."""
    statement = text(query)
    for param_name in ["ids"]:
        if f":{param_name}" in query:
            statement = statement.bindparams(bindparam(param_name, expanding=True))
    return statement


def _table_columns(connection: Connection, table_name: str) -> set[str]:
    """Return target table column names."""
    rows = connection.execute(
        text(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = :table_name
            """
        ),
        {"table_name": table_name},
    ).scalars().all()
    return {str(item) for item in rows}


def _fetchall(connection: Connection, query: str, params: dict | None = None) -> list[dict[str, Any]]:
    """Return query rows as dictionaries."""
    return [dict(row) for row in connection.execute(_statement(query), params or {}).mappings().all()]


def _scalar(connection: Connection, query: str, params: dict | None = None) -> int:
    """Return one integer scalar result."""
    return int(connection.execute(_statement(query), params or {}).scalar_one() or 0)


def _derive_exam_status_from_legacy(row: dict[str, Any]) -> str:
    """Derive persisted four-state order exam status from legacy final pass fields."""
    learn_pass = _safe_int(row.get("zx_learn_pass"), 2)
    theory_pass = _safe_int(row.get("zx_theory_pass"), 2)
    statuses = [learn_pass, theory_pass]
    passed_count = sum(1 for item in statuses if item == 1)
    pending_count = sum(1 for item in statuses if item == 2)
    if passed_count == 2:
        return "PASSED"
    if pending_count > 0:
        return "WAIT_EXAM"
    if passed_count == 1:
        return "PARTIAL_FAILED"
    return "FAILED"


def _latest_attempt_payloads(payloads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return payloads belonging to the latest synced attempt."""
    if not payloads:
        return []
    latest_key = max((item["round_no"], item["payment_no"], item["attempt_no"]) for item in payloads)
    return [item for item in payloads if (item["round_no"], item["payment_no"], item["attempt_no"]) == latest_key]


def _has_actual_result(payload: dict[str, Any]) -> bool:
    """Return whether one payload carries an actual result instead of a pending placeholder."""
    return payload.get("score") is not None or payload.get("pass_status") != "UNKNOWN"


def _derive_exam_status_from_payloads(payloads: list[dict[str, Any]], row: dict[str, Any]) -> str:
    """Derive persisted four-state order exam status from synced attempt payloads."""
    if not payloads:
        return _derive_exam_status_from_legacy(row)
    latest_payloads = _latest_attempt_payloads(payloads)
    if not latest_payloads:
        return _derive_exam_status_from_legacy(row)
    if any(not _has_actual_result(item) for item in latest_payloads):
        return "WAIT_EXAM"
    if all(item.get("pass_status") == "PASSED" for item in latest_payloads):
        return "PASSED"
    failed_count = _failed_subject_count(latest_payloads)
    if failed_count <= 0:
        return "WAIT_EXAM"
    if failed_count == len(latest_payloads):
        return "FAILED"
    return "PARTIAL_FAILED"


def _derive_exam_next_action(payloads: list[dict[str, Any]], exam_status: str) -> str:
    """Derive the operational next action snapshot from assigned exam payloads."""
    if exam_status == "PASSED":
        return "NONE"
    if exam_status == "WAIT_EXAM":
        return "WAIT_RESULT"
    latest_payloads = _latest_attempt_payloads(payloads)
    if not latest_payloads:
        return "WAIT_RESULT"
    if any(not _has_actual_result(item) for item in latest_payloads):
        return "WAIT_RESULT"
    makeup_type = str(latest_payloads[0].get("makeup_type") or "NORMAL")
    failed_count = _failed_subject_count(latest_payloads)
    if failed_count <= 0:
        return "WAIT_RESULT"
    if exam_status == "FAILED":
        if makeup_type == "NORMAL" and failed_count == len(latest_payloads) and len(latest_payloads) > 1:
            return "FREE_RETAKE"
        return "REAPPLY"
    if failed_count == 1 and makeup_type in {"NORMAL", "FREE_RETAKE"}:
        return "MAKEUP"
    if makeup_type == "NORMAL" and failed_count == len(latest_payloads):
        return "FREE_RETAKE"
    return "REAPPLY"


def _json_dumps(value: Any) -> str:
    """Serialize a value into JSON text for JSONB parameters."""
    return json.dumps(value, ensure_ascii=False, default=str)


def _clean_text(value: object | None) -> str | None:
    """Trim one nullable text value."""
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


def _safe_int(value: object | None, default: int = 0) -> int:
    """Convert a nullable scalar into int."""
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _legacy_json_items(value: Any) -> list[dict[str, Any]]:
    """Normalize one legacy JSON field into object list."""
    if not value:
        return []
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        return [item for item in parsed if isinstance(item, dict)] if isinstance(parsed, list) else []
    return []


def _safe_float(value: object | None) -> float | None:
    """Convert a nullable scalar into float."""
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _has_real_score(payload: dict[str, Any]) -> bool:
    """Return whether one payload carries an actual score, exam time, or final status."""
    return bool(
        payload.get("exam_time") is not None
        or payload.get("score") is not None
        or payload.get("pass_status") != "UNKNOWN"
    )


def _parse_date(value: object | None) -> datetime | None:
    """Parse legacy date text into datetime."""
    text_value = _clean_text(value)
    if text_value is None:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(text_value, fmt)
        except ValueError:
            continue
    return None


def _legacy_makeup_items(value: Any) -> list[dict[str, Any]]:
    """Normalize legacy make_up_data into a list."""
    return _legacy_json_items(value)


def _certificate_receiver_type(value: object | None) -> str | None:
    """Map legacy exam certificate receiver type into order snapshot code."""
    normalized = _clean_text(value)
    if normalized == "2":
        return "DELEGATE"
    if normalized == "1":
        return "SELF"
    return None


def _legacy_file_url(value: str) -> str:
    """Return a browser-accessible URL for one legacy uploaded file path."""
    if value.startswith(("http://", "https://")):
        return value
    if value.startswith("/"):
        return f"{LEGACY_FILE_BASE_URL}{value}"
    return f"{LEGACY_FILE_BASE_URL}/{value}"


def _certificate_receive_files(value: Any) -> str | None:
    """Convert legacy exam certificate receive files into shared file asset JSON text."""
    files: list[dict[str, Any]] = []
    for item in _legacy_json_items(value):
        file_url = _clean_text(item.get("fileUrl") or item.get("url") or item.get("key"))
        if not file_url:
            continue
        file_name = _clean_text(item.get("fileName")) or file_url.rsplit("/", 1)[-1]
        files.append(
            {
                "name": file_name,
                "key": file_url,
                "url": _legacy_file_url(file_url),
                "size": _safe_float(item.get("realsize")),
                "type": _clean_text(item.get("fileType")),
                "visibility": "PRIVATE",
            }
        )
    return _json_dumps(files) if files else None


def _normalize_makeup_group_key(item: dict[str, Any]) -> tuple[str | None, str | None]:
    """Build a stable grouping key for one legacy makeup item."""
    return (_clean_text(item.get("get_card_time")), _clean_text(item.get("time_quan")))


def _pass_status(value: object | None) -> str:
    """Map old pass code into normalized status."""
    return PASS_STATUS_MAP.get(_safe_int(value, 2), "UNKNOWN")


def get_legacy_exam_source_counts() -> ExamSyncSummary:
    """Return source exam counters."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    with source_engine.connect() as source:
        return ExamSyncSummary(source_total=_scalar(source, "SELECT COUNT(*) FROM exams WHERE deleted_at IS NULL"))


def sync_legacy_exams(min_legacy_exam_id: int | None = None) -> ExamSyncSummary:
    """Sync jh-oa.exams rows into education exam arrangements and scores."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = ExamSyncSummary()
    with source_engine.connect() as source, target_engine.begin() as target:
        with sync_stage("legacy exam schema check"):
            _ensure_exam_sync_columns(target)
        exam_filter = "WHERE deleted_at IS NULL AND id >= :min_id" if min_legacy_exam_id is not None else "WHERE deleted_at IS NULL"
        params = {"min_id": min_legacy_exam_id} if min_legacy_exam_id is not None else None
        with sync_stage("legacy exam source fetch"):
            rows = _fetchall(source, f"SELECT * FROM exams {exam_filter} ORDER BY id", params)
            apply_code_map = _legacy_apply_code_map(source)
        summary.source_total = len(rows)
        legacy_student_ids = {_safe_int(row.get("student_id")) for row in rows if _safe_int(row.get("student_id")) > 0}
        with sync_stage("legacy exam mapping preload"):
            order_map = _exam_order_map(target, legacy_student_ids)
            subject_maps = _subject_maps_for_orders(target, order_map.values())
        progress = ProgressReporter("legacy exams", len(rows))
        for row in rows:
            row["apply_code"] = apply_code_map.get(_safe_int(row.get("student_id")))
            order = order_map.get(_safe_int(row.get("student_id")))
            if order is None:
                summary.unmatched_legacy_students += 1
                progress.advance()
                continue
            if not _is_fire_operator(order):
                summary.skipped_non_fire += 1
                progress.advance()
                continue
            summary.matched_orders += 1
            subject_map = subject_maps.get(_safe_int(order.get("work_type_id")), {})
            assigned_scores = _assigned_exam_payloads(target, order, row, subject_map)
            _delete_legacy_scores(target, order["order_id"], row["id"])
            _dedupe_unreferenced_order_arrangements(target, order["order_id"])
            arrangement_map = _sync_exam_arrangements(target, order, row, assigned_scores)
            summary.arrangement_rows_upserted += len(arrangement_map)
            _attach_arrangements_to_payloads(assigned_scores, arrangement_map)
            assigned_scores = _sync_exam_scores(target, order, row, assigned_scores)
            summary.score_rows_upserted += len(assigned_scores)
            _refresh_order_after_scores(target, order["order_id"], row, assigned_scores)
            progress.advance()
        progress.finish()
    return summary


def export_legacy_exam_sql(
    output_path: str | None = None,
    min_legacy_exam_id: int | None = None,
) -> tuple[Path, ExamSyncSummary]:
    """Export legacy fire operator exam migration SQL without writing target data."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    output = Path(output_path) if output_path else Path("rb_local") / f"legacy_exam_migration_{datetime.now():%Y%m%d_%H%M%S}.sql"
    output.parent.mkdir(parents=True, exist_ok=True)
    writer = LegacyExamSqlWriter(output)
    summary = ExamSyncSummary()
    try:
        with source_engine.connect() as source, target_engine.connect() as target:
            with sync_stage("legacy exam schema check"):
                _ensure_exam_sync_columns(target)
            writer.write_header(min_legacy_exam_id)
            _export_legacy_exam_sql(source, target, writer, summary, min_legacy_exam_id)
            writer.write_footer()
    finally:
        writer.close()
    return output, summary


def _export_legacy_exam_sql(
    source: Connection,
    target: Connection,
    writer: LegacyExamSqlWriter,
    summary: ExamSyncSummary,
    min_legacy_exam_id: int | None,
) -> None:
    """Write legacy exam staging rows and planned order snapshots."""
    exam_filter = "WHERE deleted_at IS NULL AND id >= :min_id" if min_legacy_exam_id is not None else "WHERE deleted_at IS NULL"
    params = {"min_id": min_legacy_exam_id} if min_legacy_exam_id is not None else None
    with sync_stage("legacy exam source fetch"):
        rows = _fetchall(source, f"SELECT * FROM exams {exam_filter} ORDER BY id", params)
        apply_code_map = _legacy_apply_code_map(source)
    summary.source_total = len(rows)
    legacy_student_ids = {_safe_int(row.get("student_id")) for row in rows if _safe_int(row.get("student_id")) > 0}
    with sync_stage("legacy exam mapping preload"):
        order_map = _exam_order_map(target, legacy_student_ids)
        subject_maps = _subject_maps_for_orders(target, order_map.values())
        free_makeup_map = _free_makeup_count_map(target, (order.get("work_type_id") for order in order_map.values()))
    arrangement_rows: list[dict[str, Any]] = []
    score_rows: list[dict[str, Any]] = []
    order_rows: list[dict[str, Any]] = []
    progress = ProgressReporter("legacy exam SQL rows", len(rows))
    for row in rows:
        row["apply_code"] = apply_code_map.get(_safe_int(row.get("student_id")))
        order = order_map.get(_safe_int(row.get("student_id")))
        if order is None:
            summary.unmatched_legacy_students += 1
            progress.advance()
            continue
        if not _is_fire_operator(order):
            summary.skipped_non_fire += 1
            progress.advance()
            continue
        summary.matched_orders += 1
        subject_map = subject_maps.get(_safe_int(order.get("work_type_id")), {})
        assigned_scores = _assigned_exam_payloads_from_free_count(
            order,
            row,
            subject_map,
            free_makeup_map.get(_safe_int(order.get("work_type_id")), 0),
        )
        actual_scores = [payload for payload in assigned_scores if _has_real_score(payload)]
        arrangements = _arrangement_stage_payloads(order, row, assigned_scores)
        arrangement_rows.extend(arrangements)
        score_rows.extend(actual_scores)
        order_rows.append(_order_stage_payload(order["order_id"], row, actual_scores))
        summary.arrangement_rows_upserted += len(arrangements)
        summary.score_rows_upserted += len(actual_scores)
        progress.advance()
    progress.finish()
    with sync_stage("legacy exam SQL COPY blocks"):
        writer.write_rows("tmp_legacy_exam_migration_arrangements", arrangement_rows)
        writer.write_rows("tmp_legacy_exam_migration_scores", score_rows)
        writer.write_rows("tmp_legacy_exam_migration_orders", order_rows)


def _ensure_exam_sync_columns(connection: Connection) -> None:
    """Validate target schema required by legacy exam sync."""
    required_columns = {
        "education_exam_scores": {
            "order_id",
            "arrangement_id",
            "payment_no",
            "attempt_no",
            "exam_time_period",
            "makeup_type",
            "legacy_exam_id",
            "legacy_student_id",
            "round_no",
            "subject_type",
        },
        "education_exam_arrangements": {
            "order_id",
            "student_id",
            "round_no",
            "payment_no",
            "attempt_no",
            "makeup_type",
            "registration_status",
            "pre_registration_no",
            "is_shortlisted",
            "shortlisted_at",
            "admission_exam_time",
        },
    }
    for table_name, expected_columns in required_columns.items():
        actual_columns = _table_columns(connection, table_name)
        missing_columns = sorted(expected_columns - actual_columns)
        if missing_columns:
            missing_text = ", ".join(missing_columns)
            raise RuntimeError(f"target table {table_name} is missing required columns: {missing_text}")


def _find_exam_order(connection: Connection, legacy_student_id: int) -> dict[str, Any] | None:
    """Find target order by old student id."""
    return connection.execute(
        text(
            """
            SELECT
                co.id AS order_id,
                co.student_id,
                c.work_type_id AS work_type_id,
                wt.name AS work_type_name
            FROM c_orders co
            JOIN students s ON s.id = co.student_id AND s.is_deleted = FALSE
            LEFT JOIN certificates c ON c.id = co.certificate_id AND c.is_deleted = FALSE
            LEFT JOIN work_types wt ON wt.id = c.work_type_id AND wt.is_deleted = FALSE
            WHERE co.is_deleted = FALSE AND co.legacy_student_id = :legacy_student_id
            ORDER BY co.created_at DESC, co.id DESC
            LIMIT 1
            """
        ),
        {"legacy_student_id": legacy_student_id},
    ).mappings().first()


def _exam_order_map(connection: Connection, legacy_student_ids: set[int]) -> dict[int, dict[str, Any]]:
    """Return target orders keyed by legacy student id for one exam sync batch."""
    if not legacy_student_ids:
        return {}
    rows = _fetchall(
        connection,
        """
        SELECT DISTINCT ON (co.legacy_student_id)
            co.legacy_student_id,
            co.id AS order_id,
            co.student_id,
            c.work_type_id AS work_type_id,
            wt.name AS work_type_name
        FROM c_orders co
        JOIN students s ON s.id = co.student_id AND s.is_deleted = FALSE
        LEFT JOIN certificates c ON c.id = co.certificate_id AND c.is_deleted = FALSE
        LEFT JOIN work_types wt ON wt.id = c.work_type_id AND wt.is_deleted = FALSE
        WHERE co.is_deleted = FALSE
          AND co.legacy_student_id IN :ids
        ORDER BY co.legacy_student_id, co.created_at DESC, co.id DESC
        """,
        {"ids": sorted(legacy_student_ids)},
    )
    return {_safe_int(row.get("legacy_student_id")): row for row in rows}


def _legacy_apply_code_map(connection: Connection) -> dict[int, str]:
    """Return legacy pre-registration numbers keyed by old student id."""
    rows = _fetchall(
        connection,
        """
        SELECT id, apply_code
        FROM students
        WHERE deleted_at IS NULL
          AND apply_code IS NOT NULL
          AND apply_code <> ''
        """,
    )
    result: dict[int, str] = {}
    for row in rows:
        apply_code = _clean_text(row.get("apply_code"))
        if apply_code:
            result[_safe_int(row.get("id"))] = apply_code
    return result


def _is_fire_operator(order: dict[str, Any]) -> bool:
    """Return whether one order belongs to fire operator."""
    return str(order.get("work_type_name") or "") in {"消防设施操作员", "消防设施操作员证", "消操"}


def _subject_map(connection: Connection, work_type_id: int | None) -> dict[str, dict[str, Any]]:
    """Return fire operator rule subjects mapped by normalized code."""
    if not work_type_id:
        return {}
    rows = _fetchall(
        connection,
        """
        SELECT s.id, s.subject_code, s.subject_name
        FROM education_exam_rules r
        JOIN education_exam_rule_subjects s ON s.rule_id = r.id
        WHERE r.work_type_id = :work_type_id AND r.status = 'ACTIVE' AND r.is_deleted = FALSE
        """,
        {"work_type_id": work_type_id},
    )
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        code = str(row["subject_code"]).upper()
        name = str(row["subject_name"])
        if code in {"THEORY", "LILUN"} or "理论" in name:
            result["THEORY"] = row
        if code in {"PRACTICE", "LEARN", "SKILL", "SHICAO"} or "实操" in name or "技能" in name:
            result["PRACTICE"] = row
    return result


def _subject_maps_for_orders(connection: Connection, orders: Any) -> dict[int, dict[str, dict[str, Any]]]:
    """Return fire operator subject maps keyed by work type id."""
    work_type_ids = sorted({_safe_int(order.get("work_type_id")) for order in orders if _safe_int(order.get("work_type_id")) > 0})
    if not work_type_ids:
        return {}
    rows = _fetchall(
        connection,
        """
        SELECT r.work_type_id, s.id, s.subject_code, s.subject_name
        FROM education_exam_rules r
        JOIN education_exam_rule_subjects s ON s.rule_id = r.id
        WHERE r.work_type_id IN :ids
          AND r.status = 'ACTIVE'
          AND r.is_deleted = FALSE
        """,
        {"ids": work_type_ids},
    )
    result: dict[int, dict[str, dict[str, Any]]] = {}
    for row in rows:
        work_type_id = _safe_int(row.get("work_type_id"))
        code = str(row["subject_code"]).upper()
        name = str(row["subject_name"])
        subject_map = result.setdefault(work_type_id, {})
        if code in {"THEORY", "LILUN"} or "理论" in name:
            subject_map["THEORY"] = row
        if code in {"PRACTICE", "LEARN", "SKILL", "SHICAO"} or "实操" in name or "技能" in name:
            subject_map["PRACTICE"] = row
    return result


def _attempt_key(payload: dict[str, Any]) -> tuple[int, int, int]:
    """Return the arrangement grouping key for one score payload."""
    return (int(payload["round_no"]), int(payload["payment_no"]), int(payload["attempt_no"]))


def _attempt_groups(payloads: list[dict[str, Any]]) -> dict[tuple[int, int, int], list[dict[str, Any]]]:
    """Group score payloads by exam arrangement attempt."""
    result: dict[tuple[int, int, int], list[dict[str, Any]]] = {}
    for payload in payloads:
        result.setdefault(_attempt_key(payload), []).append(payload)
    return result


def _latest_datetime(values: list[datetime | None]) -> datetime | None:
    """Return the latest non-empty datetime from a list."""
    candidates = [item for item in values if item is not None]
    return max(candidates) if candidates else None


def _attempt_remark(payloads: list[dict[str, Any]]) -> str | None:
    """Build a compact remark from subject time periods in an attempt."""
    parts: list[str] = []
    for payload in payloads:
        period = _clean_text(payload.get("exam_time_period"))
        if period:
            parts.append(f"{payload.get('subject_name')}: {period}")
    return "；".join(parts) if parts else None


def _registration_status_for_attempt(payloads: list[dict[str, Any]]) -> str:
    """Return registration status for a synced legacy attempt."""
    if any(_has_real_score(item) for item in payloads):
        return "APPROVED"
    return "PENDING"


def _pre_registration_no_for_attempt(row: dict[str, Any], round_no: int, payment_no: int, attempt_no: int) -> str | None:
    """Return legacy pre-registration number for the first synced attempt."""
    _ = payment_no
    if round_no == 1 and attempt_no == 1:
        return _clean_text(row.get("apply_code"))
    return None


def _sync_exam_arrangements(
    connection: Connection,
    order: dict[str, Any],
    row: dict[str, Any],
    payloads: list[dict[str, Any]],
) -> dict[tuple[int, int, int], int]:
    """Upsert exam arrangements by order round/payment/attempt and return ids."""
    groups = _attempt_groups(payloads)
    result: dict[tuple[int, int, int], int] = {}
    for key, attempt_payloads in groups.items():
        round_no, payment_no, attempt_no = key
        admission_exam_time = _latest_datetime([item.get("exam_time") for item in attempt_payloads])
        is_shortlisted = admission_exam_time is not None
        pre_registration_no = _pre_registration_no_for_attempt(row, round_no, payment_no, attempt_no)
        payload = {
            "order_id": order["order_id"],
            "student_id": order["student_id"],
            "round_no": round_no,
            "payment_no": payment_no,
            "attempt_no": attempt_no,
            "makeup_type": str(attempt_payloads[0].get("makeup_type") or "NORMAL"),
            "registration_status": _registration_status_for_attempt(attempt_payloads),
            "pre_registration_no": pre_registration_no,
            "preselected_exam_time": admission_exam_time,
            "admission_exam_time": admission_exam_time,
            "is_shortlisted": is_shortlisted,
            "remark": _attempt_remark(attempt_payloads),
        }
        existing = connection.execute(
            text(
                """
                SELECT id, shortlisted_at
                FROM education_exam_arrangements
                WHERE order_id = :order_id
                  AND round_no = :round_no
                  AND payment_no = :payment_no
                  AND attempt_no = :attempt_no
                LIMIT 1
                """
            ),
            payload,
        ).mappings().first()
        if existing is None:
            arrangement_id = int(
                connection.execute(
                    text(
                        """
                        INSERT INTO education_exam_arrangements (
                            order_id, student_id, round_no, payment_no, attempt_no,
                            makeup_type, registration_status, pre_registration_no, is_shortlisted, shortlisted_at,
                            preselected_exam_time, admission_exam_time, time_mismatch, created_by, updated_by, remark
                        )
                        VALUES (
                            :order_id, :student_id, :round_no, :payment_no, :attempt_no,
                            :makeup_type, :registration_status, :pre_registration_no, :is_shortlisted,
                            CASE WHEN :is_shortlisted THEN NOW() ELSE NULL END,
                            :preselected_exam_time, :admission_exam_time, FALSE, 1, 1, :remark
                        )
                        RETURNING id
                        """
                    ),
                    payload,
                ).scalar_one()
            )
        else:
            payload["id"] = int(existing["id"])
            connection.execute(
                text(
                    """
                    UPDATE education_exam_arrangements
                    SET student_id = :student_id,
                        makeup_type = :makeup_type,
                        registration_status = :registration_status,
                        pre_registration_no = COALESCE(:pre_registration_no, pre_registration_no),
                        is_shortlisted = :is_shortlisted,
                        shortlisted_at = CASE
                            WHEN :is_shortlisted AND shortlisted_at IS NULL THEN NOW()
                            WHEN NOT :is_shortlisted THEN NULL
                            ELSE shortlisted_at
                        END,
                        preselected_exam_time = COALESCE(preselected_exam_time, :preselected_exam_time),
                        admission_exam_time = :admission_exam_time,
                        time_mismatch = FALSE,
                        updated_by = 1,
                        updated_at = NOW(),
                        remark = :remark
                    WHERE id = :id
                    """
                ),
                payload,
            )
            arrangement_id = int(existing["id"])
        result[key] = arrangement_id
    return result


def _normal_subject_score(code: str, row: dict[str, Any], order: dict[str, Any], subject_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Build one normal exam score payload."""
    source_prefix = "theory" if code == "THEORY" else "learn"
    subject = subject_map.get(code)
    return {
        "order_id": order["order_id"],
        "student_id": order["student_id"],
        "_legacy_attempt_index": 0,
        "rule_subject_id": subject.get("id") if subject else None,
        "subject_type": subject.get("subject_code") if subject else code,
        "subject_name": subject.get("subject_name") if subject else SUBJECTS[code]["name"],
        "score": _safe_float(row.get(f"{source_prefix}_grade")),
        "pass_status": _pass_status(row.get(f"{source_prefix}_pass")),
        "exam_time": _parse_date(row.get(f"{source_prefix}_time")),
        "exam_time_period": _clean_text(row.get(f"{source_prefix}_time_quan")),
        "makeup_type": "NORMAL",
        "legacy_exam_id": row["id"],
        "legacy_student_id": row["student_id"],
        "raw_snapshot": _json_dumps({"source": "normal", "row": row}),
    }


def _makeup_score_payloads(row: dict[str, Any], order: dict[str, Any], subject_map: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Build makeup score payloads from legacy make_up_data."""
    result: list[dict[str, Any]] = []
    items = _legacy_makeup_items(row.get("make_up_data"))
    legacy_attempt_index = 0
    current_group_key: tuple[str | None, str | None] | None = None
    current_subjects: set[str] = set()
    for item in items:
        legacy_type = _safe_int(item.get("type"))
        code = "THEORY" if legacy_type == 1 else "PRACTICE" if legacy_type == 2 else None
        if code is None:
            continue
        group_key = _normalize_makeup_group_key(item)
        if current_group_key != group_key or code in current_subjects:
            legacy_attempt_index += 1
            current_group_key = group_key
            current_subjects = set()
        current_subjects.add(code)
        subject = subject_map.get(code)
        result.append(
            {
                "order_id": order["order_id"],
                "student_id": order["student_id"],
                "_legacy_attempt_index": legacy_attempt_index,
                "rule_subject_id": subject.get("id") if subject else None,
                "subject_type": subject.get("subject_code") if subject else code,
                "subject_name": subject.get("subject_name") if subject else SUBJECTS[code]["name"],
                "score": _safe_float(item.get("grade")),
                "pass_status": _pass_status(item.get("is_pass")),
                "exam_time": _parse_date(item.get("get_card_time")),
                "exam_time_period": _clean_text(item.get("time_quan")),
                "makeup_type": "MAKEUP",
                "legacy_exam_id": row["id"],
                "legacy_student_id": row["student_id"],
                "raw_snapshot": _json_dumps({"source": "make_up_data", "item": item, "rowId": row["id"]}),
            }
        )
    return result


def _free_makeup_count(connection: Connection, work_type_id: int | None) -> int:
    """Return configured free makeup count for one work type."""
    if not work_type_id:
        return 0
    value = connection.execute(
        text(
            """
            SELECT COALESCE(free_makeup_count, 0)
            FROM education_exam_rules
            WHERE work_type_id = :work_type_id AND status = 'ACTIVE' AND is_deleted = FALSE
            LIMIT 1
            """
        ),
        {"work_type_id": work_type_id},
    ).scalar_one_or_none()
    return int(value or 0)


def _free_makeup_count_map(connection: Connection, work_type_ids: Any) -> dict[int, int]:
    """Return configured free makeup counts keyed by work type id."""
    ids = sorted({_safe_int(item) for item in work_type_ids if _safe_int(item) > 0})
    if not ids:
        return {}
    rows = _fetchall(
        connection,
        """
        SELECT work_type_id, COALESCE(free_makeup_count, 0) AS free_makeup_count
        FROM education_exam_rules
        WHERE work_type_id IN :ids AND status = 'ACTIVE' AND is_deleted = FALSE
        """,
        {"ids": ids},
    )
    return {_safe_int(row.get("work_type_id")): _safe_int(row.get("free_makeup_count")) for row in rows}


def _delete_legacy_scores(connection: Connection, order_id: int, legacy_exam_id: int) -> None:
    """Delete score rows for one legacy exam before rebuilding them."""
    connection.execute(
        text(
            """
            DELETE FROM education_exam_scores
            WHERE legacy_exam_id = :legacy_exam_id AND order_id = :order_id
            """
        ),
        {"legacy_exam_id": legacy_exam_id, "order_id": order_id},
    )


def _dedupe_unreferenced_order_arrangements(connection: Connection, order_id: int) -> None:
    """Remove duplicate unreferenced legacy arrangements left by older subject-level sync."""
    connection.execute(
        text(
            """
            DELETE FROM education_exam_arrangements a
            WHERE a.order_id = :order_id
              AND NOT EXISTS (
                  SELECT 1 FROM education_exam_scores s WHERE s.arrangement_id = a.id
              )
              AND EXISTS (
                  SELECT 1
                  FROM education_exam_arrangements newer
                  WHERE newer.order_id = a.order_id
                    AND newer.round_no = a.round_no
                    AND newer.payment_no = a.payment_no
                    AND newer.attempt_no = a.attempt_no
                    AND newer.id > a.id
              )
            """
        ),
        {"order_id": order_id},
    )


def _failed_subject_count(payloads: list[dict[str, Any]]) -> int:
    """Count failed or absent subjects inside one attempt payload set."""
    return sum(1 for item in payloads if item.get("pass_status") in FAILED_STATUSES)


def _is_unknown_attempt(payloads: list[dict[str, Any]]) -> bool:
    """Return whether the whole attempt is still pending with no actual score."""
    return bool(payloads) and all(item.get("pass_status") == "UNKNOWN" and item.get("score") is None for item in payloads)


def _attempt_makeup_type(previous_attempt: list[dict[str, Any]] | None, attempt_payloads: list[dict[str, Any]]) -> str:
    """Infer makeup type from the previous completed attempt result."""
    if previous_attempt is None:
        return "NORMAL"
    previous_failed = _failed_subject_count(previous_attempt)
    if previous_failed == 1:
        return "MAKEUP"
    if previous_failed == len(previous_attempt) and previous_failed > 0:
        return "FREE_RETAKE"
    if previous_attempt[0].get("makeup_type") == "MAKEUP":
        return "RETAKE"
    return "NORMAL"


def _should_start_new_round(previous_attempt: list[dict[str, Any]] | None, attempt_payloads: list[dict[str, Any]]) -> bool:
    """Return whether the new attempt should enter the next paid round."""
    if previous_attempt is None:
        return False
    previous_failed = _failed_subject_count(previous_attempt)
    if previous_failed <= 0:
        return True
    if previous_failed == 1:
        return previous_attempt[0].get("makeup_type") != "FREE_RETAKE" and previous_attempt[0].get("attempt_no", 1) > 1
    if previous_failed == len(previous_attempt):
        return previous_attempt[0].get("makeup_type") == "FREE_RETAKE"
    return True


def _assign_batches(payloads: list[dict[str, Any]], free_makeup_count: int) -> list[dict[str, Any]]:
    """Split one legacy aggregated exam row into rounds and attempts with business rules."""
    _ = free_makeup_count
    grouped: dict[int, list[dict[str, Any]]] = {}
    for payload in payloads:
        grouped.setdefault(int(payload.pop("_legacy_attempt_index")), []).append(payload)
    assigned: list[dict[str, Any]] = []
    current_round_no = 1
    current_payment_no = 1
    current_attempt_no = 1
    previous_attempt: list[dict[str, Any]] | None = None
    passed_subjects: set[str] = set()
    for group_index, legacy_attempt_index in enumerate(sorted(grouped)):
        raw_attempt_payloads = sorted(grouped[legacy_attempt_index], key=lambda item: (item["subject_type"], item["subject_name"]))
        previous_failed_subjects = {
            item["subject_type"]
            for item in previous_attempt or []
            if item.get("pass_status") in FAILED_STATUSES
        }
        if group_index == 0:
            attempt_payloads = raw_attempt_payloads
        elif previous_attempt and _failed_subject_count(previous_attempt) == 1:
            attempt_payloads = [item for item in raw_attempt_payloads if item["subject_type"] in previous_failed_subjects]
        else:
            attempt_payloads = [item for item in raw_attempt_payloads if item["subject_type"] not in passed_subjects]
        if not attempt_payloads:
            continue
        if group_index == 0:
            makeup_type = "NORMAL"
        else:
            if _should_start_new_round(previous_attempt, attempt_payloads):
                current_round_no += 1
                current_payment_no += 1
                current_attempt_no = 1
                passed_subjects = set()
                attempt_payloads = raw_attempt_payloads
                makeup_type = "NORMAL"
            else:
                current_attempt_no += 1
                makeup_type = _attempt_makeup_type(previous_attempt, attempt_payloads)
        for payload in attempt_payloads:
            payload["round_no"] = current_round_no
            payload["payment_no"] = current_payment_no
            payload["attempt_no"] = current_attempt_no
            payload["makeup_type"] = makeup_type
            assigned.append(payload)
            if payload.get("pass_status") == "PASSED":
                passed_subjects.add(payload["subject_type"])
        if not _is_unknown_attempt(attempt_payloads):
            previous_attempt = attempt_payloads
    return assigned


def _assigned_exam_payloads(
    connection: Connection,
    order: dict[str, Any],
    row: dict[str, Any],
    subject_map: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build assigned legacy exam score payloads with round and attempt numbers."""
    return _assigned_exam_payloads_from_free_count(
        order,
        row,
        subject_map,
        _free_makeup_count(connection, order.get("work_type_id")),
    )


def _assigned_exam_payloads_from_free_count(
    order: dict[str, Any],
    row: dict[str, Any],
    subject_map: dict[str, dict[str, Any]],
    free_makeup_count: int,
) -> list[dict[str, Any]]:
    """Build assigned legacy exam score payloads using a preloaded free makeup count."""
    legacy_payloads = [
        _normal_subject_score("THEORY", row, order, subject_map),
        _normal_subject_score("PRACTICE", row, order, subject_map),
        *_makeup_score_payloads(row, order, subject_map),
    ]
    return _assign_batches(legacy_payloads, free_makeup_count)


def _arrangement_stage_payloads(order: dict[str, Any], row: dict[str, Any], payloads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build staging rows for exam arrangements."""
    result: list[dict[str, Any]] = []
    for key, attempt_payloads in _attempt_groups(payloads).items():
        round_no, payment_no, attempt_no = key
        admission_exam_time = _latest_datetime([item.get("exam_time") for item in attempt_payloads])
        is_shortlisted = admission_exam_time is not None
        result.append(
            {
                "legacy_exam_id": row["id"],
                "order_id": order["order_id"],
                "student_id": order["student_id"],
                "round_no": round_no,
                "payment_no": payment_no,
                "attempt_no": attempt_no,
                "makeup_type": str(attempt_payloads[0].get("makeup_type") or "NORMAL"),
                "registration_status": _registration_status_for_attempt(attempt_payloads),
                "pre_registration_no": _pre_registration_no_for_attempt(row, round_no, payment_no, attempt_no),
                "preselected_exam_time": admission_exam_time,
                "admission_exam_time": admission_exam_time,
                "is_shortlisted": is_shortlisted,
                "remark": _attempt_remark(attempt_payloads),
            }
        )
    return result


def _order_stage_payload(order_id: int, row: dict[str, Any], payloads: list[dict[str, Any]]) -> dict[str, Any]:
    """Build one staging row for the target order exam snapshot."""
    exam_status = _derive_exam_status_from_payloads(payloads, row)
    exam_next_action = _derive_exam_next_action(payloads, exam_status)
    certificate_received_at = _clean_text(row.get("get_card_time"))
    certificate_receive_file = _certificate_receive_files(row.get("get_card_file"))
    has_certificate_receive_fact = bool(certificate_received_at or certificate_receive_file)
    return {
        "legacy_exam_id": row["id"],
        "order_id": order_id,
        "exam_status": exam_status,
        "exam_next_action": exam_next_action,
        "certificate_status": "CERTIFICATE_RECEIVED" if has_certificate_receive_fact else ("WAIT_CERTIFICATE" if exam_status == "PASSED" else "NONE"),
        "certificate_receiver_type": _certificate_receiver_type(row.get("card_people")) if has_certificate_receive_fact else None,
        "certificate_received_at": certificate_received_at if has_certificate_receive_fact else None,
        "certificate_receive_file": certificate_receive_file,
    }


def _attach_arrangements_to_payloads(payloads: list[dict[str, Any]], arrangement_map: dict[tuple[int, int, int], int]) -> None:
    """Attach arrangement ids onto score payloads in-place."""
    for payload in payloads:
        payload["arrangement_id"] = arrangement_map.get(_attempt_key(payload))


def _sync_exam_scores(connection: Connection, order: dict[str, Any], row: dict[str, Any], payloads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Insert rebuilt normal and makeup exam scores."""
    _ = order
    inserted_payloads: list[dict[str, Any]] = []
    for payload in payloads:
        if not _has_real_score(payload):
            continue
        connection.execute(
            text(
                """
                INSERT INTO education_exam_scores (
                    order_id, student_id, round_no, payment_no, attempt_no,
                    arrangement_id, rule_subject_id, subject_type, subject_name, score, pass_status,
                    exam_time, exam_time_period, makeup_type, legacy_exam_id, legacy_student_id,
                    synced_at, raw_snapshot, created_by, updated_by
                )
                VALUES (
                    :order_id, :student_id, :round_no, :payment_no, :attempt_no,
                    :arrangement_id, :rule_subject_id, :subject_type, :subject_name, :score, :pass_status,
                    :exam_time, :exam_time_period, :makeup_type, :legacy_exam_id, :legacy_student_id,
                    NOW(), CAST(:raw_snapshot AS JSONB), 1, 1
                )
                ON CONFLICT (legacy_exam_id, order_id, round_no, attempt_no, subject_type)
                DO UPDATE SET
                    order_id = EXCLUDED.order_id,
                    student_id = EXCLUDED.student_id,
                    round_no = EXCLUDED.round_no,
                    payment_no = EXCLUDED.payment_no,
                    arrangement_id = EXCLUDED.arrangement_id,
                    rule_subject_id = EXCLUDED.rule_subject_id,
                    subject_name = EXCLUDED.subject_name,
                    score = EXCLUDED.score,
                    pass_status = EXCLUDED.pass_status,
                    exam_time = EXCLUDED.exam_time,
                    exam_time_period = EXCLUDED.exam_time_period,
                    makeup_type = EXCLUDED.makeup_type,
                    legacy_student_id = EXCLUDED.legacy_student_id,
                    synced_at = NOW(),
                    raw_snapshot = EXCLUDED.raw_snapshot,
                    updated_by = 1,
                    updated_at = NOW()
                """
            ),
            payload,
        )
        inserted_payloads.append(payload)
    return inserted_payloads


def _refresh_order_after_scores(connection: Connection, order_id: int, row: dict[str, Any], payloads: list[dict[str, Any]]) -> None:
    """Update related order exam status and next-action snapshots."""
    exam_status = _derive_exam_status_from_payloads(payloads, row)
    exam_next_action = _derive_exam_next_action(payloads, exam_status)
    certificate_received_at = _clean_text(row.get("get_card_time"))
    certificate_receive_file = _certificate_receive_files(row.get("get_card_file"))
    has_certificate_receive_fact = bool(certificate_received_at or certificate_receive_file)
    certificate_status = "CERTIFICATE_RECEIVED" if has_certificate_receive_fact else ("WAIT_CERTIFICATE" if exam_status == "PASSED" else "NONE")
    connection.execute(
        text(
            """
            UPDATE c_orders
            SET exam_status = :exam_status,
                exam_next_action = :exam_next_action,
                certificate_status = :certificate_status,
                certificate_receiver_type = :certificate_receiver_type,
                certificate_received_at = :certificate_received_at,
                certificate_receive_file = CAST(:certificate_receive_file AS JSONB),
                updated_at = NOW(),
                updated_by = 1
            WHERE id = :order_id
            """
        ),
        {
            "order_id": order_id,
            "exam_status": exam_status,
            "exam_next_action": exam_next_action,
            "certificate_status": certificate_status,
            "certificate_receiver_type": _certificate_receiver_type(row.get("card_people")) if has_certificate_receive_fact else None,
            "certificate_received_at": certificate_received_at if has_certificate_receive_fact else None,
            "certificate_receive_file": certificate_receive_file,
        },
    )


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
