from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.progress import ProgressReporter, sync_stage
from app.reconciliation.student_migrator import _fetchall, _scalar, _student_source_url


LEGACY_FILE_BASE_URL = "https://qiniu-public.hlxfjy.cn"
FIXED_TEACHING_WORK_TYPE_NAME = "消防设施操作员"
LEGACY_TEACHING_SCHEDULE_ID_OFFSET = 880_000_000
PLAN_MARKER_PREFIX = "[LEGACY_TEACHING_PLAN:"
EVALUATE_MARKER_PREFIX = "[LEGACY_TEACHING_EVALUATE:"

PLAN_STAGE_COLUMNS = [
    "legacy_plan_id",
    "course_name",
    "course_type",
    "teacher_id",
    "teacher_name",
    "teacher_ids",
    "teacher_names",
    "site_id",
    "site_name",
    "start_time",
    "end_time",
    "morning_sign_start_time",
    "morning_sign_end_time",
    "afternoon_sign_start_time",
    "afternoon_sign_end_time",
    "capacity",
    "status",
    "paper_sign_sheet_files",
    "remark",
    "created_at",
    "updated_at",
]

TEACHER_STAGE_COLUMNS = [
    "legacy_user_id",
    "user_id",
    "teacher_name",
    "site_id",
    "site_name",
    "created_at",
    "updated_at",
]

STUDENT_STAGE_COLUMNS = [
    "legacy_evaluate_id",
    "legacy_plan_id",
    "legacy_student_id",
    "student_id",
    "student_name",
    "phone",
    "student_no",
    "attendance_status",
    "morning_sign_time",
    "afternoon_sign_time",
    "sign_source",
    "remark",
    "created_at",
    "updated_at",
]

STAGE_COLUMNS = {
    "tmp_legacy_teaching_migration_teachers": TEACHER_STAGE_COLUMNS,
    "tmp_legacy_teaching_migration_plans": PLAN_STAGE_COLUMNS,
    "tmp_legacy_teaching_migration_students": STUDENT_STAGE_COLUMNS,
}


@dataclass
class LegacyTeachingSourceCounts:
    """Source and target-match counters for legacy teaching migration."""

    source_plans_total: int = 0
    source_plans_active: int = 0
    source_evaluates_total: int = 0
    source_evaluates_active: int = 0
    source_evaluate_plan_count: int = 0
    source_evaluate_student_count: int = 0
    attended_count: int = 0
    pending_count: int = 0
    matched_legacy_students: int = 0
    matched_target_students: int = 0


@dataclass
class LegacyTeachingSqlSummary:
    """Summary counters for one legacy teaching SQL export."""

    source_plans: int = 0
    source_evaluates: int = 0
    plans_staged: int = 0
    teachers_staged: int = 0
    teachers_existing: int = 0
    teachers_to_create: int = 0
    students_staged: int = 0
    matched_students: int = 0
    skipped_unmatched_students: int = 0
    skipped_missing_plan: int = 0
    matched_teachers: int = 0
    unmatched_teachers: list[dict[str, Any]] = field(default_factory=list)
    attendance_status_counts: dict[str, int] = field(default_factory=dict)
    sign_source_counts: dict[str, int] = field(default_factory=dict)


class LegacyTeachingSqlWriter:
    """Write one PostgreSQL SQL file for legacy teaching plans and check-ins."""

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

    def write_header(self, min_legacy_plan_id: int | None) -> None:
        """Write SQL prelude and staging-table definitions."""
        self._handle.write(
            f"""-- 老系统教学计划与签到迁移离线导入 SQL
-- 生成方式：PYTHONPATH=sync-service python sync-service/app/main.py sync-legacy-teaching
-- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}
-- 执行方式：psql -v ON_ERROR_STOP=1 -f {self.output_path.name}
-- 注意：普通 SQL 编辑器通常不支持 COPY FROM stdin 数据段。
-- 幂等策略：为每条旧教学计划生成固定排课 ID，按 ID 删除并重建迁移数据，不修改表结构，不向目标备注写入迁移标记。
-- 固定排课 ID 规则：education_schedules.id = {LEGACY_TEACHING_SCHEDULE_ID_OFFSET} + teaching_plans.id。
-- 工种固定写入：{FIXED_TEACHING_WORK_TYPE_NAME}。

BEGIN;
SET LOCAL client_min_messages = warning;

CREATE TEMP TABLE tmp_legacy_teaching_migration_plans (
    legacy_plan_id INTEGER,
    course_name VARCHAR(128),
    course_type VARCHAR(32),
    teacher_id INTEGER,
    teacher_name VARCHAR(64),
    teacher_ids JSON,
    teacher_names JSON,
    site_id INTEGER,
    site_name VARCHAR(128),
    start_time TIMESTAMPTZ,
    end_time TIMESTAMPTZ,
    morning_sign_start_time TIME,
    morning_sign_end_time TIME,
    afternoon_sign_start_time TIME,
    afternoon_sign_end_time TIME,
    capacity INTEGER,
    status VARCHAR(32),
    paper_sign_sheet_files JSON,
    remark TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_teaching_migration_teachers (
    legacy_user_id INTEGER,
    user_id INTEGER,
    teacher_name VARCHAR(64),
    site_id INTEGER,
    site_name VARCHAR(128),
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

CREATE TEMP TABLE tmp_legacy_teaching_migration_students (
    legacy_evaluate_id INTEGER,
    legacy_plan_id INTEGER,
    legacy_student_id INTEGER,
    student_id INTEGER,
    student_name VARCHAR(64),
    phone VARCHAR(32),
    student_no VARCHAR(64),
    attendance_status VARCHAR(32),
    morning_sign_time TIMESTAMPTZ,
    afternoon_sign_time TIMESTAMPTZ,
    sign_source VARCHAR(32),
    remark TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM work_types
        WHERE name = '{FIXED_TEACHING_WORK_TYPE_NAME}'
          AND is_deleted = FALSE
    ) THEN
        RAISE EXCEPTION '目标库缺少启用工种：{FIXED_TEACHING_WORK_TYPE_NAME}';
    END IF;
END $$;

"""
        )
        if min_legacy_plan_id is not None:
            self._handle.write(f"-- 本文件仅包含 legacy teaching_plans.id >= {min_legacy_plan_id} 的源数据。\n\n")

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
CREATE INDEX tmp_legacy_teaching_migration_plans_legacy_idx
    ON tmp_legacy_teaching_migration_plans (legacy_plan_id);
CREATE INDEX tmp_legacy_teaching_migration_teachers_user_idx
    ON tmp_legacy_teaching_migration_teachers (user_id);
CREATE INDEX tmp_legacy_teaching_migration_students_plan_idx
    ON tmp_legacy_teaching_migration_students (legacy_plan_id);
CREATE INDEX tmp_legacy_teaching_migration_students_student_idx
    ON tmp_legacy_teaching_migration_students (student_id);
ANALYZE tmp_legacy_teaching_migration_plans;
ANALYZE tmp_legacy_teaching_migration_teachers;
ANALYZE tmp_legacy_teaching_migration_students;

INSERT INTO education_teachers (
    teacher_name, teacher_type, user_id, phone, avatar_url, subjects,
    course_count, student_count, rating, status, is_deleted,
    created_by, updated_by, remark, created_at, updated_at
)
SELECT DISTINCT ON (t.user_id)
    t.teacher_name, 'FULL_TIME', t.user_id, u.phone, u.avatar, NULL,
    0, 0, NULL, 'ACTIVE', FALSE,
    1, 1, NULL, COALESCE(t.created_at, NOW()), COALESCE(t.updated_at, t.created_at, NOW())
FROM tmp_legacy_teaching_migration_teachers t
JOIN unified_users u ON u.id = t.user_id AND u.is_deleted = FALSE
WHERE t.user_id IS NOT NULL
  AND NOT EXISTS (
      SELECT 1
      FROM education_teachers et
      WHERE et.is_deleted = FALSE
        AND (
            et.user_id = t.user_id
            OR BTRIM(et.teacher_name) = BTRIM(t.teacher_name)
        )
  )
ORDER BY t.user_id, t.updated_at DESC NULLS LAST;

UPDATE education_teachers et
SET user_id = COALESCE(et.user_id, t.user_id),
    status = 'ACTIVE',
    is_deleted = FALSE,
    updated_by = 1,
    updated_at = NOW()
FROM (
    SELECT DISTINCT ON (user_id) *
    FROM tmp_legacy_teaching_migration_teachers
    WHERE user_id IS NOT NULL
    ORDER BY user_id, updated_at DESC NULLS LAST
) t
WHERE et.is_deleted = FALSE
  AND BTRIM(et.teacher_name) = BTRIM(t.teacher_name)
  AND et.user_id IS NULL;

INSERT INTO education_teacher_sites (
    teacher_id, site_id, site_name, created_at, updated_at
)
SELECT DISTINCT
    et.id, t.site_id, t.site_name, COALESCE(t.created_at, NOW()), COALESCE(t.updated_at, t.created_at, NOW())
FROM tmp_legacy_teaching_migration_teachers t
JOIN education_teachers et
  ON et.is_deleted = FALSE
 AND (
     et.user_id = t.user_id
     OR BTRIM(et.teacher_name) = BTRIM(t.teacher_name)
 )
WHERE t.site_id IS NOT NULL
ON CONFLICT (teacher_id, site_id)
DO UPDATE SET
    site_name = EXCLUDED.site_name,
    updated_at = NOW();

CREATE TEMP TABLE tmp_legacy_teaching_migration_teacher_resolved AS
SELECT DISTINCT ON (t.legacy_user_id)
    t.legacy_user_id,
    et.user_id AS schedule_teacher_id,
    et.teacher_name AS schedule_teacher_name
FROM tmp_legacy_teaching_migration_teachers t
JOIN education_teachers et
  ON et.is_deleted = FALSE
 AND (
     et.user_id = t.user_id
     OR BTRIM(et.teacher_name) = BTRIM(t.teacher_name)
)
WHERE et.user_id IS NOT NULL
ORDER BY t.legacy_user_id, (et.user_id = t.user_id) DESC, et.id ASC;

CREATE TEMP TABLE tmp_legacy_teaching_migration_plan_teachers_resolved AS
SELECT
    p.legacy_plan_id,
    json_agg(tr.schedule_teacher_id ORDER BY teacher_item.ordinality) AS schedule_teacher_ids,
    json_agg(tr.schedule_teacher_name ORDER BY teacher_item.ordinality) AS schedule_teacher_names
FROM tmp_legacy_teaching_migration_plans p
JOIN LATERAL json_array_elements_text(COALESCE(p.teacher_ids, '[]'::json))
     WITH ORDINALITY AS teacher_item(legacy_user_id, ordinality) ON TRUE
JOIN tmp_legacy_teaching_migration_teacher_resolved tr
  ON tr.legacy_user_id = teacher_item.legacy_user_id::integer
GROUP BY p.legacy_plan_id;

CREATE TEMP TABLE tmp_legacy_teaching_migration_schedule_map AS
SELECT
    p.legacy_plan_id,
    ({LEGACY_TEACHING_SCHEDULE_ID_OFFSET} + p.legacy_plan_id)::integer AS schedule_id
FROM tmp_legacy_teaching_migration_plans p;

CREATE TEMP TABLE tmp_legacy_teaching_migration_existing_schedules AS
SELECT DISTINCT es.id
FROM education_schedules es
JOIN tmp_legacy_teaching_migration_schedule_map sm ON sm.schedule_id = es.id
WHERE es.is_deleted = FALSE
UNION
SELECT DISTINCT es.id
FROM education_schedules es
JOIN tmp_legacy_teaching_migration_plans p ON TRUE
WHERE es.is_deleted = FALSE
  AND (
      substring(es.remark from '\\[LEGACY_TEACHING_PLAN:([0-9]+)\\]')::integer = p.legacy_plan_id
      OR (
          es.course_name = p.course_name
          AND es.course_type = p.course_type
          AND es.start_time = p.start_time
          AND es.end_time = p.end_time
          AND COALESCE(es.site_id, 0) = COALESCE(p.site_id, 0)
      )
  );

DELETE FROM education_schedule_students ess
USING tmp_legacy_teaching_migration_existing_schedules existing
WHERE ess.schedule_id = existing.id;

DELETE FROM education_schedules es
USING tmp_legacy_teaching_migration_existing_schedules existing
WHERE es.id = existing.id;

INSERT INTO education_schedules (
    id, course_name, certificate_short_name, course_type, teacher_id, teacher_name, teacher_ids, teacher_names,
    site_id, site_name, start_time, end_time,
    morning_sign_start_time, morning_sign_end_time,
    afternoon_sign_start_time, afternoon_sign_end_time,
    capacity, booked_count, status, paper_sign_sheet_files,
    is_deleted, created_by, updated_by, remark, created_at, updated_at
)
SELECT
    sm.schedule_id, p.course_name, '{FIXED_TEACHING_WORK_TYPE_NAME}', p.course_type, NULL::integer, NULL::varchar,
    ptr.schedule_teacher_ids, COALESCE(ptr.schedule_teacher_names, p.teacher_names),
    p.site_id, p.site_name, p.start_time, p.end_time,
    p.morning_sign_start_time, p.morning_sign_end_time,
    p.afternoon_sign_start_time, p.afternoon_sign_end_time,
    p.capacity, 0, p.status, p.paper_sign_sheet_files,
    FALSE, 1, 1, NULL, COALESCE(p.created_at, NOW()), COALESCE(p.updated_at, p.created_at, NOW())
FROM tmp_legacy_teaching_migration_plans p
JOIN tmp_legacy_teaching_migration_schedule_map sm ON sm.legacy_plan_id = p.legacy_plan_id
LEFT JOIN tmp_legacy_teaching_migration_plan_teachers_resolved ptr ON ptr.legacy_plan_id = p.legacy_plan_id
ORDER BY p.legacy_plan_id;

WITH student_rows AS (
    SELECT DISTINCT ON (sm.schedule_id, s.student_id)
        sm.schedule_id, s.student_id, s.student_name, s.phone, s.student_no,
        s.attendance_status, s.morning_sign_time, s.afternoon_sign_time, s.sign_source,
        s.remark, s.created_at, s.updated_at, s.legacy_evaluate_id
    FROM tmp_legacy_teaching_migration_students s
    JOIN tmp_legacy_teaching_migration_schedule_map sm ON sm.legacy_plan_id = s.legacy_plan_id
    WHERE s.student_id IS NOT NULL
    ORDER BY
        sm.schedule_id,
        s.student_id,
        CASE WHEN s.attendance_status = 'ATTENDED' THEN 0 ELSE 1 END,
        COALESCE(s.afternoon_sign_time, s.morning_sign_time, s.updated_at, s.created_at) DESC NULLS LAST,
        s.legacy_evaluate_id DESC
)
INSERT INTO education_schedule_students (
    schedule_id, student_id, student_name, phone, student_no,
    attendance_status, morning_sign_time, afternoon_sign_time, sign_source,
    is_deleted, created_by, updated_by, remark, created_at, updated_at
)
SELECT
    s.schedule_id, s.student_id, s.student_name, s.phone, s.student_no,
    s.attendance_status, s.morning_sign_time, s.afternoon_sign_time, s.sign_source,
    FALSE, 1, 1, NULL, COALESCE(s.created_at, NOW()), COALESCE(s.updated_at, s.created_at, NOW())
FROM student_rows s
ON CONFLICT (schedule_id, student_id)
DO UPDATE SET
    student_name = EXCLUDED.student_name,
    phone = EXCLUDED.phone,
    student_no = EXCLUDED.student_no,
    attendance_status = EXCLUDED.attendance_status,
    morning_sign_time = EXCLUDED.morning_sign_time,
    afternoon_sign_time = EXCLUDED.afternoon_sign_time,
    sign_source = EXCLUDED.sign_source,
    is_deleted = FALSE,
    updated_by = 1,
    remark = NULL,
    updated_at = EXCLUDED.updated_at;

UPDATE education_schedules es
SET booked_count = counts.student_count,
    updated_at = NOW(),
    updated_by = 1
FROM (
    SELECT sm.schedule_id, COUNT(ess.id)::integer AS student_count
    FROM tmp_legacy_teaching_migration_schedule_map sm
    LEFT JOIN education_schedule_students ess
      ON ess.schedule_id = sm.schedule_id
     AND ess.is_deleted = FALSE
    GROUP BY sm.schedule_id
) counts
WHERE es.id = counts.schedule_id;

SELECT 'legacy_teaching_plans_staged' AS metric, COUNT(*) AS value FROM tmp_legacy_teaching_migration_plans;
SELECT 'legacy_teaching_students_staged' AS metric, COUNT(*) AS value FROM tmp_legacy_teaching_migration_students;
SELECT 'legacy_teaching_students_unmatched' AS metric, COUNT(*) AS value
FROM tmp_legacy_teaching_migration_students
WHERE student_id IS NULL;

SELECT 'education_schedules_migrated' AS metric, COUNT(*) AS value
FROM education_schedules
WHERE EXISTS (
    SELECT 1
    FROM tmp_legacy_teaching_migration_schedule_map sm
    WHERE sm.schedule_id = education_schedules.id
)
  AND is_deleted = FALSE;
SELECT 'education_schedule_students_migrated' AS metric, COUNT(*) AS value
FROM education_schedule_students
WHERE EXISTS (
    SELECT 1
    FROM tmp_legacy_teaching_migration_schedule_map sm
    WHERE sm.schedule_id = education_schedule_students.schedule_id
)
  AND is_deleted = FALSE;

COMMIT;
"""
        )


def get_legacy_teaching_source_counts() -> LegacyTeachingSourceCounts:
    """Return source and target-match counts for legacy teaching data."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    result = LegacyTeachingSourceCounts()
    with source_engine.connect() as source, target_engine.connect() as target:
        result.source_plans_total = _scalar(source, "SELECT COUNT(*) FROM teaching_plans")
        result.source_plans_active = _scalar(source, "SELECT COUNT(*) FROM teaching_plans WHERE deleted_at IS NULL")
        result.source_evaluates_total = _scalar(source, "SELECT COUNT(*) FROM teaching_evaluates")
        result.source_evaluates_active = _scalar(source, "SELECT COUNT(*) FROM teaching_evaluates WHERE deleted_at IS NULL")
        result.source_evaluate_plan_count = _scalar(
            source,
            "SELECT COUNT(DISTINCT teaching_plan_id) FROM teaching_evaluates WHERE deleted_at IS NULL",
        )
        result.source_evaluate_student_count = _scalar(
            source,
            "SELECT COUNT(DISTINCT student_id) FROM teaching_evaluates WHERE deleted_at IS NULL AND student_id IS NOT NULL",
        )
        result.attended_count = _scalar(
            source,
            "SELECT COUNT(*) FROM teaching_evaluates WHERE deleted_at IS NULL AND is_go = 2",
        )
        result.pending_count = _scalar(
            source,
            "SELECT COUNT(*) FROM teaching_evaluates WHERE deleted_at IS NULL AND (is_go IS NULL OR is_go <> 2)",
        )
        legacy_student_ids = [
            int(row["student_id"])
            for row in _fetchall(
                source,
                """
                SELECT DISTINCT student_id
                FROM teaching_evaluates
                WHERE deleted_at IS NULL AND student_id IS NOT NULL
                """,
            )
        ]
        if legacy_student_ids:
            rows = _fetchall(
                target,
                """
                SELECT COUNT(DISTINCT legacy_student_id) AS matched_legacy_students,
                       COUNT(DISTINCT student_id) AS matched_target_students
                FROM c_orders
                WHERE is_deleted = FALSE
                  AND legacy_student_id IN :ids
                  AND student_id IS NOT NULL
                """,
                {"ids": legacy_student_ids},
            )
            if rows:
                result.matched_legacy_students = int(rows[0].get("matched_legacy_students") or 0)
                result.matched_target_students = int(rows[0].get("matched_target_students") or 0)
    return result


def export_legacy_teaching_sql(
    output_path: str | None = None,
    min_legacy_plan_id: int | None = None,
) -> tuple[Path, LegacyTeachingSqlSummary]:
    """Export legacy teaching plan and check-in migration SQL without writing target data."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    output = (
        Path(output_path)
        if output_path
        else Path("rb_local") / f"legacy_teaching_migration_{datetime.now():%Y%m%d_%H%M%S}.sql"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    summary = LegacyTeachingSqlSummary()

    with source_engine.connect() as source, target_engine.connect() as target:
        writer = LegacyTeachingSqlWriter(output)
        try:
            writer.write_header(min_legacy_plan_id)
            _export_legacy_teaching_sql(source, target, writer, summary, min_legacy_plan_id)
            writer.write_footer()
        finally:
            writer.close()
    return output, summary


def _export_legacy_teaching_sql(
    source: Connection,
    target: Connection,
    writer: LegacyTeachingSqlWriter,
    summary: LegacyTeachingSqlSummary,
    min_legacy_plan_id: int | None,
) -> None:
    """Build staging rows for legacy teaching plans and schedule students."""
    params = {"min_id": min_legacy_plan_id} if min_legacy_plan_id is not None else {}
    plan_filter = "WHERE deleted_at IS NULL AND id >= :min_id" if min_legacy_plan_id is not None else "WHERE deleted_at IS NULL"
    evaluate_filter = (
        """
        WHERE te.deleted_at IS NULL
          AND EXISTS (
              SELECT 1 FROM teaching_plans tp
              WHERE tp.id = te.teaching_plan_id
                AND tp.deleted_at IS NULL
                AND tp.id >= :min_id
          )
        """
        if min_legacy_plan_id is not None
        else """
        WHERE te.deleted_at IS NULL
          AND EXISTS (
              SELECT 1 FROM teaching_plans tp
              WHERE tp.id = te.teaching_plan_id
                AND tp.deleted_at IS NULL
          )
        """
    )
    with sync_stage("legacy teaching source fetch"):
        plans = _fetchall(
            source,
            f"""
            SELECT *
            FROM teaching_plans
            {plan_filter}
            ORDER BY id
            """,
            params,
        )
        evaluates = _fetchall(
            source,
            f"""
            SELECT te.*
            FROM teaching_evaluates te
            {evaluate_filter}
            ORDER BY te.teaching_plan_id, te.id
            """,
            params,
        )
    summary.source_plans = len(plans)
    summary.source_evaluates = len(evaluates)

    with sync_stage("legacy teaching mapping preload"):
        user_map, legacy_user_names = _legacy_user_real_name_map(source, target)
        site_map = _target_site_map(target)
        student_map = _target_student_map(target, {_safe_int(row.get("student_id")) for row in evaluates})

    plan_ids = {int(row["id"]) for row in plans}
    plan_rows: list[dict[str, Any]] = []
    teacher_rows: list[dict[str, Any]] = []
    student_rows: list[dict[str, Any]] = []
    status_counter: Counter[str] = Counter()
    source_counter: Counter[str] = Counter()

    progress = ProgressReporter("legacy teaching plan SQL rows", len(plans))
    for plan in plans:
        plan_payload, teacher_payloads = _plan_stage_payload(plan, user_map, legacy_user_names, site_map, summary)
        plan_rows.append(plan_payload)
        teacher_rows.extend(teacher_payloads)
        summary.plans_staged += 1
        progress.advance()
    progress.finish()

    progress = ProgressReporter("legacy teaching student SQL rows", len(evaluates))
    for row in evaluates:
        legacy_plan_id = _safe_int(row.get("teaching_plan_id"))
        if legacy_plan_id not in plan_ids:
            summary.skipped_missing_plan += 1
            progress.advance()
            continue
        payload = _student_stage_payload(row, student_map)
        if payload["student_id"] is None:
            summary.skipped_unmatched_students += 1
        else:
            summary.matched_students += 1
        status_counter[payload["attendance_status"]] += 1
        if payload["sign_source"]:
            source_counter[payload["sign_source"]] += 1
        student_rows.append(payload)
        summary.students_staged += 1
        progress.advance()
    progress.finish()

    summary.attendance_status_counts = dict(status_counter)
    summary.sign_source_counts = dict(source_counter)
    with sync_stage("legacy teaching SQL COPY blocks"):
        writer.write_rows("tmp_legacy_teaching_migration_teachers", _dedupe_teacher_rows(teacher_rows))
        writer.write_rows("tmp_legacy_teaching_migration_plans", plan_rows)
        writer.write_rows("tmp_legacy_teaching_migration_students", student_rows)
    summary.teachers_staged = len(_dedupe_teacher_rows(teacher_rows))
    summary.teachers_existing, summary.teachers_to_create = _teacher_stage_counts(target, _dedupe_teacher_rows(teacher_rows))


def _plan_stage_payload(
    row: dict[str, Any],
    user_map: dict[int, int],
    legacy_user_names: dict[int, str],
    site_map: dict[str, dict[str, Any]],
    summary: LegacyTeachingSqlSummary,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build one staging row for education_schedules."""
    legacy_plan_id = int(row["id"])
    course_name = _clean_text(row.get("name")) or f"旧系统教学计划{legacy_plan_id}"
    site = _site_for_course(course_name, site_map)
    teacher_legacy_ids = _legacy_teacher_ids(row)
    teacher_legacy_id = teacher_legacy_ids[0] if teacher_legacy_ids else None
    teacher_name = legacy_user_names.get(teacher_legacy_id) if teacher_legacy_id is not None else None
    teacher_user_ids: list[int] = []
    teacher_names: list[str] = []
    teacher_payloads: list[dict[str, Any]] = []
    for legacy_user_id in teacher_legacy_ids:
        user_id = user_map.get(legacy_user_id)
        name = legacy_user_names.get(legacy_user_id)
        cleaned_name = _clean_text(name)
        if cleaned_name:
            teacher_payloads.append(
                {
                    "legacy_user_id": legacy_user_id,
                    "user_id": user_id,
                    "teacher_name": cleaned_name,
                    "site_id": site.get("site_id") if site else None,
                    "site_name": site.get("site_name") if site else None,
                    "created_at": row.get("created_at"),
                    "updated_at": row.get("updated_at") or row.get("created_at"),
                }
            )
        if user_id is not None:
            summary.matched_teachers += 1
            if user_id not in teacher_user_ids:
                teacher_user_ids.append(user_id)
        else:
            summary.unmatched_teachers.append(
                {"legacyPlanId": legacy_plan_id, "legacyUserId": legacy_user_id, "legacyUserName": name}
            )
        if cleaned_name:
            teacher_names.append(cleaned_name)
    plan_date = _parse_date(row.get("plan_time")) or _date_from_datetime(row.get("created_at")) or date.today()
    morning_start = _parse_time(row.get("sign_strat_time")) or time(7, 30)
    morning_end = _parse_time(row.get("sign_end_time")) or time(12, 0)
    afternoon_start = _parse_time(row.get("pm_sign_strat_time")) or time(12, 1)
    afternoon_end = _parse_time(row.get("pm_sign_end_time")) or time(19, 0)
    start_clock = _parse_time(row.get("sign_strat_time")) or time(8, 30)
    end_clock = (
        _parse_time(row.get("out_end_time"))
        or _parse_time(row.get("pm_sign_end_time"))
        or _parse_time(row.get("sign_end_time"))
        or time(17, 30)
    )
    if datetime.combine(plan_date, end_clock) <= datetime.combine(plan_date, start_clock):
        end_clock = time(17, 30)
    plan_payload = {
        "legacy_plan_id": legacy_plan_id,
        "course_name": course_name,
        "course_type": "OFFLINE",
        "teacher_id": teacher_legacy_id,
        "teacher_name": _clean_text(teacher_name),
        "teacher_ids": json.dumps(teacher_legacy_ids, ensure_ascii=False) if teacher_legacy_ids else None,
        "teacher_names": json.dumps(teacher_names, ensure_ascii=False) if teacher_names else None,
        "site_id": site.get("site_id") if site else None,
        "site_name": site.get("site_name") if site else None,
        "start_time": datetime.combine(plan_date, start_clock),
        "end_time": datetime.combine(plan_date, end_clock),
        "morning_sign_start_time": morning_start,
        "morning_sign_end_time": morning_end,
        "afternoon_sign_start_time": afternoon_start,
        "afternoon_sign_end_time": afternoon_end,
        "capacity": None,
        "status": "COMPLETED",
        "paper_sign_sheet_files": _paper_sign_files(row.get("sign_image")),
        "remark": None,
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }
    return plan_payload, teacher_payloads


def _student_stage_payload(row: dict[str, Any], student_map: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """Build one staging row for education_schedule_students."""
    legacy_evaluate_id = int(row["id"])
    legacy_student_id = _safe_int(row.get("student_id"))
    student = student_map.get(legacy_student_id) if legacy_student_id else None
    attendance_status = "ATTENDED" if _safe_int(row.get("is_go")) == 2 else "PENDING"
    morning_sign_time = _parse_datetime(row.get("sign_time"))
    afternoon_sign_time = _parse_datetime(row.get("pm_sign_time"))
    sign_source = None
    if _safe_int(row.get("is_manual")) == 1:
        sign_source = "MANUAL"
    elif morning_sign_time is not None or afternoon_sign_time is not None:
        sign_source = "QRCODE"
    return {
        "legacy_evaluate_id": legacy_evaluate_id,
        "legacy_plan_id": _safe_int(row.get("teaching_plan_id")),
        "legacy_student_id": legacy_student_id,
        "student_id": student.get("student_id") if student else None,
        "student_name": student.get("student_name") if student else f"旧系统学员{legacy_student_id or ''}",
        "phone": student.get("phone") if student else None,
        "student_no": student.get("student_no") if student else None,
        "attendance_status": attendance_status,
        "morning_sign_time": morning_sign_time,
        "afternoon_sign_time": afternoon_sign_time,
        "sign_source": sign_source,
        "remark": None,
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }


def _dedupe_teacher_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return one teacher staging row per legacy teacher and site."""
    result: dict[tuple[int, int], dict[str, Any]] = {}
    for row in rows:
        legacy_user_id = _safe_int(row.get("legacy_user_id"))
        site_id = _safe_int(row.get("site_id"))
        if legacy_user_id <= 0 or not _clean_text(row.get("teacher_name")):
            continue
        key = (legacy_user_id, site_id)
        result[key] = row
    return list(result.values())


def _teacher_stage_counts(target: Connection, teacher_rows: list[dict[str, Any]]) -> tuple[int, int]:
    """Return existing and to-create teacher counts for summary output."""
    user_ids = sorted({_safe_int(row.get("user_id")) for row in teacher_rows if _safe_int(row.get("user_id")) > 0})
    names = sorted({_clean_text(row.get("teacher_name")) for row in teacher_rows if _clean_text(row.get("teacher_name"))})
    if not user_ids and not names:
        return 0, 0
    statement = text(
        """
        SELECT DISTINCT COALESCE(user_id, 0) AS user_id, BTRIM(teacher_name) AS teacher_name
        FROM education_teachers
        WHERE is_deleted = FALSE
          AND (
              user_id IN :user_ids
              OR BTRIM(teacher_name) IN :names
          )
        """,
    ).bindparams(bindparam("user_ids", expanding=True), bindparam("names", expanding=True))
    rows = [
        dict(row)
        for row in target.execute(statement, {"user_ids": user_ids or [-1], "names": names or [""]}).mappings().all()
    ]
    existing_user_ids = {int(row["user_id"]) for row in rows if int(row["user_id"] or 0) > 0}
    existing_names = {row["teacher_name"] for row in rows if row.get("teacher_name")}
    existing_count = 0
    for row in teacher_rows:
        if _safe_int(row.get("user_id")) in existing_user_ids or _clean_text(row.get("teacher_name")) in existing_names:
            existing_count += 1
    return existing_count, max(len(teacher_rows) - existing_count, 0)


def _legacy_user_real_name_map(source: Connection, target: Connection) -> tuple[dict[int, int], dict[int, str]]:
    """Return old user id to target system user id by matching teacher names."""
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
            SELECT BTRIM(teacher_name) AS teacher_name, MIN(user_id) AS user_id
            FROM education_teachers
            WHERE BTRIM(teacher_name) IN :ids
              AND is_deleted = FALSE
              AND status = 'ACTIVE'
              AND user_id IS NOT NULL
            GROUP BY BTRIM(teacher_name)
            """,
            {"ids": names},
        ):
            for legacy_id, name in legacy_user_names.items():
                if name == row["teacher_name"]:
                    result[legacy_id] = int(row["user_id"])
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
                if legacy_id not in result and name == row["real_name"]:
                    result[legacy_id] = int(row["id"])
    return result, legacy_user_names


def _target_student_map(target: Connection, legacy_student_ids: set[int]) -> dict[int, dict[str, Any]]:
    """Return new student snapshots keyed by old jh-oa student id."""
    ids = sorted({item for item in legacy_student_ids if item > 0})
    if not ids:
        return {}
    rows = _fetchall(
        target,
        """
        SELECT DISTINCT ON (co.legacy_student_id)
            co.legacy_student_id,
            s.id AS student_id,
            s.student_name,
            s.phone,
            s.student_no,
            co.id AS order_id
        FROM c_orders co
        JOIN students s ON s.id = co.student_id AND s.is_deleted = FALSE
        WHERE co.is_deleted = FALSE
          AND co.legacy_student_id IN :ids
          AND co.student_id IS NOT NULL
        ORDER BY co.legacy_student_id, co.created_at DESC, co.id DESC
        """,
        {"ids": ids},
    )
    return {int(row["legacy_student_id"]): dict(row) for row in rows}


def _target_site_map(target: Connection) -> dict[str, dict[str, Any]]:
    """Return target education sites keyed by site name."""
    rows = _fetchall(
        target,
        """
        SELECT id AS site_id, site_name
        FROM education_sites
        WHERE is_deleted = FALSE AND status = 'ACTIVE'
        ORDER BY is_default DESC, sort ASC, id ASC
        """,
    )
    return {str(row["site_name"]): dict(row) for row in rows if row.get("site_name")}


def _site_for_course(course_name: str, site_map: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """Return the target site based on legacy teaching plan course name."""
    if "巴南" in course_name:
        return site_map.get("重庆巴南") or site_map.get("重庆奥体中心") or next(iter(site_map.values()), None)
    return site_map.get("重庆奥体中心") or next(iter(site_map.values()), None)


def _safe_int(value: Any, default: int = 0) -> int:
    """Return an integer converted from a loose legacy value."""
    try:
        if value is None or value == "":
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _clean_text(value: Any) -> str | None:
    """Normalize legacy text values."""
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


def _parse_date(value: Any) -> date | None:
    """Parse common legacy date strings."""
    text_value = _clean_text(value)
    if not text_value:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(text_value[:10], fmt).date()
        except ValueError:
            continue
    return None


def _parse_time(value: Any) -> time | None:
    """Parse common legacy clock strings."""
    text_value = _clean_text(value)
    if not text_value:
        return None
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(text_value[-8:] if fmt == "%H:%M:%S" else text_value[-5:], fmt).time()
        except ValueError:
            continue
    return None


def _parse_datetime(value: Any) -> datetime | None:
    """Parse common legacy datetime strings."""
    if isinstance(value, datetime):
        return value
    text_value = _clean_text(value)
    if not text_value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M"):
        try:
            return datetime.strptime(text_value, fmt)
        except ValueError:
            continue
    return None


def _date_from_datetime(value: Any) -> date | None:
    """Return the date portion of a datetime-like value."""
    if isinstance(value, datetime):
        return value.date()
    return _parse_datetime(value).date() if _parse_datetime(value) else None


def _legacy_teacher_ids(row: dict[str, Any]) -> list[int]:
    """Extract all legacy teacher user IDs from one legacy teaching plan."""
    return _legacy_user_ids(row.get("master_user_id"))


def _legacy_user_ids(value: Any) -> list[int]:
    """Extract ordered legacy user IDs from a loose comma-separated value."""
    text_value = _clean_text(value)
    if not text_value:
        return []
    result: list[int] = []
    for raw_id in re.findall(r"\d+", text_value):
        legacy_user_id = int(raw_id)
        if legacy_user_id > 0 and legacy_user_id not in result:
            result.append(legacy_user_id)
    return result


def _paper_sign_files(value: Any) -> str | None:
    """Build paper sign sheet FileAsset JSON from legacy Qiniu keys."""
    text_value = _clean_text(value)
    if not text_value:
        return None
    raw_items: list[Any]
    try:
        parsed = json.loads(text_value)
        raw_items = parsed if isinstance(parsed, list) else [parsed]
    except json.JSONDecodeError:
        raw_items = [text_value]
    files: list[dict[str, Any]] = []
    for index, raw_item in enumerate(raw_items, start=1):
        if isinstance(raw_item, dict):
            raw_path = _clean_text(raw_item.get("key") or raw_item.get("url") or raw_item.get("path") or raw_item.get("name"))
        else:
            raw_path = _clean_text(raw_item)
        if not raw_path:
            continue
        if raw_path.startswith(("http://", "https://")):
            url = raw_path
            key = _key_from_url(raw_path)
        else:
            key = raw_path.lstrip("/")
            url = f"{LEGACY_FILE_BASE_URL}/{key}"
        file_name = Path(key).name or f"旧系统纸质签到表{index}"
        files.append(
            {
                "name": file_name,
                "key": key,
                "url": url,
                "previewUrl": url,
                "provider": "qiniu",
                "visibility": "PUBLIC",
                "type": _file_type(file_name),
            }
        )
    return json.dumps(files, ensure_ascii=False) if files else None


def _key_from_url(url: str) -> str:
    """Extract a storage key from a public Qiniu URL."""
    marker = "://"
    path = url.split(marker, 1)[1].split("/", 1)[1] if marker in url and "/" in url.split(marker, 1)[1] else url
    return path.lstrip("/")


def _file_type(file_name: str) -> str:
    """Infer a basic file MIME type from filename suffix."""
    suffix = Path(file_name).suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if suffix == ".png":
        return "image/png"
    if suffix == ".pdf":
        return "application/pdf"
    return "application/octet-stream"


def _copy_value(value: Any) -> str:
    """Escape one value for PostgreSQL COPY text format."""
    if value is None:
        return r"\N"
    if isinstance(value, bool):
        return "t" if value else "f"
    if isinstance(value, (datetime, time)):
        value = value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, Decimal):
        value = str(value)
    text_value = str(value)
    return text_value.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")
