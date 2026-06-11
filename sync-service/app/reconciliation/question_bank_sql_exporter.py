from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.question_bank_migrator import (
    DEFAULT_BANK_CODE,
    DEFAULT_BANK_NAME,
    DEFAULT_BASE_SUBJECT_NAME,
    DEFAULT_OPERATOR_ID,
    QuestionBankSyncSummary,
    _answer_payload,
    _fetchall,
    _certificate_id_for_legacy_rule,
    _legacy_paper_rule_map,
    _load_legacy_dimension_mapping,
    _json_param,
    _legacy_choice_key,
    _legacy_is_correct,
    _legacy_question_type,
    _legacy_status,
    _normalize_correct_answer,
    _normalize_phone,
    _normalize_submit_answer,
    _normalize_text,
    _option_payload,
    _parse_datetime,
    _parse_legacy_int_list,
    _progress_stat_payload,
    _question_payload,
    _resolve_student,
    _safe_decimal,
    _safe_int,
    _session_payload,
    _session_scope_id,
    _student_lookup,
    _student_map_payload,
    _subject_name_for_row,
)


COPY_TABLE_COLUMNS: dict[str, list[str]] = {
    "question_banks": [
        "id",
        "bank_code",
        "bank_name",
        "bank_type",
        "status",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "question_bank_subjects": [
        "id",
        "bank_id",
        "subject_name",
        "sort",
        "status",
        "legacy_id",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "question_bank_chapters": [
        "id",
        "bank_id",
        "subject_id",
        "chapter_name",
        "sort",
        "is_try",
        "is_sprint",
        "status",
        "legacy_id",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "questions": [
        "id",
        "bank_id",
        "subject_id",
        "chapter_id",
        "question_type",
        "title",
        "cover_url",
        "score",
        "correct_answer",
        "analysis",
        "difficulty",
        "is_sprint",
        "is_exam_enabled",
        "practice_count",
        "correct_rate",
        "status",
        "legacy_id",
        "legacy_payload",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "question_options": [
        "id",
        "question_id",
        "option_key",
        "option_content",
        "cover_url",
        "sort",
        "is_correct",
        "legacy_id",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "exam_paper_rules": [
        "id",
        "rule_name",
        "bank_id",
        "certificate_id",
        "judge_num",
        "judge_score",
        "single_num",
        "single_score",
        "multiple_num",
        "multiple_score",
        "answer_num",
        "answer_score",
        "pass_score",
        "total_score",
        "exam_duration_seconds",
        "status",
        "legacy_id",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "exam_papers": [
        "id",
        "paper_name",
        "paper_type",
        "rule_id",
        "bank_id",
        "total_score",
        "pass_score",
        "exam_duration_seconds",
        "status",
        "legacy_id",
        "legacy_payload",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "exam_paper_questions": [
        "id",
        "paper_id",
        "question_id",
        "question_type",
        "score",
        "sort",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "practice_sessions": [
        "id",
        "student_id",
        "practice_mode",
        "scope_type",
        "scope_id",
        "round_no",
        "question_count",
        "answered_count",
        "correct_count",
        "wrong_count",
        "score",
        "accuracy",
        "started_at",
        "finished_at",
        "status",
        "legacy_table",
        "legacy_id",
        "legacy_payload",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "practice_answers": [
        "id",
        "session_id",
        "student_id",
        "practice_mode",
        "question_id",
        "question_type",
        "chapter_id",
        "submit_answer",
        "is_correct",
        "answer_sort",
        "round_no",
        "answered_at",
        "legacy_table",
        "legacy_id",
        "legacy_payload",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "practice_progress_stats": [
        "id",
        "student_id",
        "practice_mode",
        "scope_type",
        "scope_id",
        "question_type",
        "current_round_no",
        "completed_round_count",
        "answered_count",
        "correct_count",
        "wrong_count",
        "accuracy",
        "last_finished_at",
        "legacy_table",
        "legacy_id",
        "legacy_payload",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "student_wrong_questions": [
        "id",
        "student_id",
        "question_id",
        "chapter_id",
        "question_type",
        "last_wrong_answer",
        "wrong_count",
        "round_no",
        "legacy_id",
        "legacy_statistics_id",
        "legacy_payload",
        "last_wrong_at",
        "status",
        "is_deleted",
        "created_by",
        "updated_by",
    ],
    "legacy_practice_student_map": [
        "id",
        "legacy_student_id",
        "legacy_phone",
        "legacy_id_card_no",
        "legacy_student_name",
        "student_id",
        "match_status",
        "match_reason",
        "legacy_payload",
        "created_by",
        "updated_by",
    ],
    "legacy_practice_migration_errors": [
        "id",
        "legacy_table",
        "legacy_id",
        "error_code",
        "error_message",
        "legacy_student_id",
        "student_id",
        "legacy_question_id",
        "question_id",
        "legacy_payload",
        "status",
        "created_by",
        "updated_by",
    ],
}


class SqlCopyWriter:
    """Write PostgreSQL COPY data blocks to one SQL file."""

    def __init__(self, output_path: Path) -> None:
        self.output_path = output_path
        self._handle = output_path.open("w", encoding="utf-8", newline="\n")
        self._current_table: str | None = None
        self.max_ids: dict[str, int] = defaultdict(int)
        self.counts: dict[str, int] = defaultdict(int)

    def close(self) -> None:
        """Close the SQL file."""
        if self._current_table is not None:
            self.end_copy()
        self._handle.close()

    def write_header(self) -> None:
        """Write SQL session settings and cleanup SQL."""
        self._handle.write(
            """-- 题库迁移离线导入 SQL
-- 生成方式：PYTHONPATH=sync-service python sync-service/app/main.py export-question-bank-sql
-- 请使用 psql -v ON_ERROR_STOP=1 -f 导入；普通 SQL 编辑器通常不支持 COPY FROM stdin 数据段。

BEGIN;
SET LOCAL client_min_messages = warning;

TRUNCATE TABLE
    education_course_chapter_bindings,
    exam_paper_questions,
    exam_papers,
    exam_paper_rules,
    question_options,
    practice_answers,
    practice_progress_stats,
    practice_sessions,
    student_wrong_questions,
    legacy_practice_migration_errors,
    legacy_practice_student_map,
    questions,
    question_bank_chapters,
    question_bank_subjects,
    question_banks
RESTART IDENTITY CASCADE;

"""
        )

    def start_copy(self, table: str) -> None:
        """Start one COPY block."""
        if self._current_table is not None:
            self.end_copy()
        columns = ", ".join(COPY_TABLE_COLUMNS[table])
        self._current_table = table
        self._handle.write(f"COPY {table} ({columns}) FROM stdin;\n")

    def end_copy(self) -> None:
        """End the current COPY block."""
        self._handle.write("\\.\n\n")
        self._current_table = None

    def write_row(self, table: str, row: dict[str, Any]) -> None:
        """Write one data row to the current table's COPY block."""
        if self._current_table != table:
            self.start_copy(table)
        row_id = _safe_int(row.get("id"), None)
        if row_id is not None:
            self.max_ids[table] = max(self.max_ids[table], row_id)
        self.counts[table] += 1
        self._handle.write("\t".join(_copy_value(row.get(column)) for column in COPY_TABLE_COLUMNS[table]))
        self._handle.write("\n")

    def write_footer(self) -> None:
        """Write sequence repair and verification SQL."""
        if self._current_table is not None:
            self.end_copy()
        for table, max_id in self.max_ids.items():
            self._handle.write(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), GREATEST({max_id}, 1), true);\n"
            )
        self._handle.write("\nCOMMIT;\n\n")
        for table in COPY_TABLE_COLUMNS:
            if self.counts.get(table, 0) > 0:
                self._handle.write(f"SELECT '{table}' AS table_name, count(*) AS row_count FROM {table};\n")


def _copy_value(value: Any) -> str:
    """Escape one value for PostgreSQL COPY text format."""
    if value is None:
        return r"\N"
    if isinstance(value, bool):
        return "t" if value else "f"
    if isinstance(value, datetime):
        value = value.isoformat(sep=" ")
    text_value = str(value)
    return (
        text_value.replace("\\", "\\\\")
        .replace("\t", "\\t")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )


def _with_audit(row: dict[str, Any]) -> dict[str, Any]:
    """Add common audit fields to one export row."""
    row.setdefault("is_deleted", False)
    row.setdefault("created_by", DEFAULT_OPERATOR_ID)
    row.setdefault("updated_by", DEFAULT_OPERATOR_ID)
    return row


def _slice_sample(rows: list[dict[str, Any]], sample_limit: int | None) -> list[dict[str, Any]]:
    """Apply optional sample limit to a fetched row set."""
    if sample_limit is None:
        return rows
    return rows[:sample_limit]


def _fetch_typed_statistics(source: Connection, stat_table: str, subject_field: str | None) -> list[dict[str, Any]]:
    """Fetch typed practice statistics rows with optional subject type."""
    stat_select = ["id", "user_id", "current_num", "correct_num", "error_num", "end_time", "has_do_num", "correct_rate"]
    if subject_field:
        stat_select.append(subject_field)
    return _fetchall(source, f"SELECT {', '.join(stat_select)} FROM {stat_table} WHERE deleted = 0 ORDER BY id")


def _write_rows(writer: SqlCopyWriter, table: str, rows: Iterable[dict[str, Any]]) -> None:
    """Write many rows to one COPY block."""
    for row in rows:
        writer.write_row(table, row)


def export_question_bank_sql(output_path: str | None = None, sample_limit: int | None = None) -> tuple[Path, QuestionBankSyncSummary]:
    """Export a full question-bank migration SQL file for manual PostgreSQL import."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = QuestionBankSyncSummary()
    output = Path(output_path) if output_path else Path("rb_local") / f"question_bank_migration_{datetime.now():%Y%m%d_%H%M%S}.sql"
    output.parent.mkdir(parents=True, exist_ok=True)

    with source_engine.connect() as source, target_engine.connect() as target:
        writer = SqlCopyWriter(output)
        try:
            writer.write_header()
            _export_question_bank_sql(source, target, writer, summary, sample_limit)
            writer.write_footer()
        finally:
            writer.close()
    return output, summary


def _export_question_bank_sql(
    source: Connection,
    target: Connection,
    writer: SqlCopyWriter,
    summary: QuestionBankSyncSummary,
    sample_limit: int | None,
) -> None:
    """Build all migration rows and write them to a COPY-based SQL file."""
    phone_map, id_card_map = _student_lookup(target)
    legacy_students = _slice_sample(
        _fetchall(source, "SELECT id, tel, id_card, name FROM students WHERE deleted = 0 ORDER BY id"),
        sample_limit,
    )
    legacy_student_map: dict[int, int] = {}
    student_map_rows: list[dict[str, Any]] = []
    for row_id, legacy_student in enumerate(legacy_students, start=1):
        summary.students_total += 1
        student_id = _resolve_student(summary, phone_map, id_card_map, legacy_student)
        payload = _student_map_payload(
            legacy_student,
            student_id,
            "MATCHED" if student_id is not None else "NOT_FOUND",
            "手机号唯一匹配" if student_id is not None else "手机号和身份证均未命中新学员",
        )
        payload["id"] = row_id
        payload["created_by"] = DEFAULT_OPERATOR_ID
        student_map_rows.append(payload)
        if student_id is not None:
            legacy_student_map[_safe_int(legacy_student.get("id"))] = student_id
    _write_rows(writer, "legacy_practice_student_map", student_map_rows)

    bank_id = 1
    writer.write_row(
        "question_banks",
        _with_audit(
            {
                "id": bank_id,
                "bank_code": DEFAULT_BANK_CODE,
                "bank_name": DEFAULT_BANK_NAME,
                "bank_type": "BASIC",
                "status": "ACTIVE",
            }
        ),
    )
    summary.bank_upserted = 1

    chapter_rows = _slice_sample(
        _fetchall(
            source,
            """
            SELECT id, chapter_name, chapter_subject, status, is_try, is_sprint, sort
            FROM practice_chapters
            WHERE deleted = 0
            ORDER BY COALESCE(sort, id), id
            """,
        ),
        sample_limit,
    )
    subject_rows = _fetchall(
        source,
        """
        SELECT subject_name
        FROM (
            SELECT
                COALESCE(NULLIF(TRIM(chapter_subject), ''), :default_subject) AS subject_name,
                MIN(COALESCE(sort, id)) AS min_sort,
                MIN(id) AS min_id
            FROM practice_chapters
            WHERE deleted = 0
            GROUP BY COALESCE(NULLIF(TRIM(chapter_subject), ''), :default_subject)
        ) subject_scope
        ORDER BY min_sort, min_id, subject_name
        """,
        {"default_subject": DEFAULT_BASE_SUBJECT_NAME},
    )
    subject_map: dict[str, int] = {}
    for subject_id, subject_row in enumerate(subject_rows, start=1):
        subject_name = _normalize_text(subject_row.get("subject_name")) or DEFAULT_BASE_SUBJECT_NAME
        subject_map[subject_name] = subject_id
        writer.write_row(
            "question_bank_subjects",
            _with_audit(
                {
                    "id": subject_id,
                    "bank_id": bank_id,
                    "subject_name": subject_name,
                    "sort": subject_id,
                    "status": "ACTIVE",
                    "legacy_id": None,
                }
            ),
        )
        summary.subjects_upserted += 1

    chapter_map: dict[int, int] = {}
    chapter_subject_map: dict[int, int] = {}
    next_chapter_id = 1
    for row in chapter_rows:
        chapter_name = _normalize_text(row.get("chapter_name"))
        if not chapter_name:
            summary.skipped_chapters += 1
            continue
        subject_id = subject_map[_subject_name_for_row(row)]
        chapter_id = next_chapter_id
        next_chapter_id += 1
        legacy_id = _safe_int(row.get("id"))
        chapter_map[legacy_id] = chapter_id
        chapter_subject_map[legacy_id] = subject_id
        writer.write_row(
            "question_bank_chapters",
            _with_audit(
                {
                    "id": chapter_id,
                    "bank_id": bank_id,
                    "subject_id": subject_id,
                    "chapter_name": chapter_name,
                    "sort": _safe_int(row.get("sort"), legacy_id or 0) or 0,
                    "is_try": bool(_safe_int(row.get("is_try"), 0)),
                    "is_sprint": bool(_safe_int(row.get("is_sprint"), 0)),
                    "status": _legacy_status(row.get("status")),
                    "legacy_id": legacy_id,
                }
            ),
        )
        summary.chapters_upserted += 1

    question_rows = _slice_sample(
        _fetchall(
            source,
            """
            SELECT q.id, q.title, q.cover, q.type, q.score, q.correct_item, q.question_de, q.chapter_id,
                   q.is_sprint_subject, q.is_exam_show, q.correct_rate, q.difficulty, q.practice_num, q.status
            FROM practice_questions_head q
            INNER JOIN practice_chapters c ON c.id = q.chapter_id AND c.deleted = 0
            WHERE q.deleted = 0
            ORDER BY q.chapter_id, q.id
            """,
        ),
        sample_limit,
    )
    option_rows = _fetchall(
        source,
        """
        SELECT id, practice_question_head_id, content, cover, sort, is_correct
        FROM practice_questions_line
        WHERE deleted = 0
        ORDER BY practice_question_head_id, sort, id
        """,
    )
    option_map: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in option_rows:
        option_map[_safe_int(row.get("practice_question_head_id"))].append(row)

    question_meta_map: dict[int, dict[str, Any]] = {}
    question_source_rows: dict[int, dict[str, Any]] = {}
    next_question_id = 1
    next_option_id = 1
    option_export_rows: list[dict[str, Any]] = []
    for row in question_rows:
        legacy_question_id = _safe_int(row.get("id"))
        legacy_chapter_id = _safe_int(row.get("chapter_id"))
        chapter_id = chapter_map.get(legacy_chapter_id)
        subject_id = chapter_subject_map.get(legacy_chapter_id)
        if chapter_id is None or subject_id is None:
            summary.skipped_questions += 1
            continue
        payload = _question_payload(bank_id, subject_id, chapter_id, row)
        if payload is None:
            summary.skipped_questions += 1
            continue
        question_id = next_question_id
        next_question_id += 1
        payload.update({"id": question_id, "legacy_payload": _json_param(payload.get("legacy_payload"))})
        writer.write_row("questions", _with_audit(payload))
        question_source_rows[legacy_question_id] = row
        question_meta_map[legacy_question_id] = {
            "question_id": question_id,
            "chapter_id": chapter_id,
            "subject_id": subject_id,
            "question_type": payload["question_type"],
            "is_sprint": bool(payload["is_sprint"]),
        }
        summary.questions_upserted += 1
        legacy_type = _safe_int(row.get("type"), 0) or 0
        rows_for_question = option_map.get(legacy_question_id, [])
        if legacy_type == 3 and not rows_for_question:
            rows_for_question = [
                {"id": None, "content": "正确", "cover": None, "sort": 1, "is_correct": 1 if (row.get("correct_item") in ("1", 1, "A", "正确")) else 0},
                {"id": None, "content": "错误", "cover": None, "sort": 2, "is_correct": 0 if (row.get("correct_item") in ("1", 1, "A", "正确")) else 1},
            ]
        for index, option_row in enumerate(rows_for_question, start=1):
            option_payload = _option_payload(
                question_id,
                _legacy_choice_key(index - 1),
                _normalize_text(option_row.get("content")) or "",
                _safe_int(option_row.get("sort"), index),
                bool(_safe_int(option_row.get("is_correct"), 0)),
                _normalize_text(option_row.get("cover")),
                _safe_int(option_row.get("id"), None),
            )
            option_payload["id"] = next_option_id
            next_option_id += 1
            option_export_rows.append(_with_audit(option_payload))
            summary.options_upserted += 1
    _write_rows(writer, "question_options", option_export_rows)

    rule_rows = _slice_sample(
        _fetchall(
            source,
            """
            SELECT id, name, status, judge_num, judge_score, single_num, single_score,
                   multiple_num, multiple_score, answer_num, answer_score, pass_score,
                   total_score, exam_time, word_class_id, card_level_class_id,
                   word_direction_class_id
            FROM practice_auto_exam_paper_rule
            WHERE deleted = 0
            ORDER BY id
            """,
        ),
        sample_limit,
    )
    dimension_mapping = _load_legacy_dimension_mapping()
    rule_map: dict[int, int] = {}
    for rule_id, row in enumerate(rule_rows, start=1):
        legacy_id = _safe_int(row.get("id"))
        rule_map[legacy_id] = rule_id
        writer.write_row(
            "exam_paper_rules",
            _with_audit(
                {
                    "id": rule_id,
                    "rule_name": _normalize_text(row.get("name")) or f"随机组卷规则-{legacy_id}",
                    "bank_id": bank_id,
                    "certificate_id": _certificate_id_for_legacy_rule(target, row, dimension_mapping),
                    "judge_num": _safe_int(row.get("judge_num"), 0),
                    "judge_score": _safe_decimal(row.get("judge_score")),
                    "single_num": _safe_int(row.get("single_num"), 0),
                    "single_score": _safe_decimal(row.get("single_score")),
                    "multiple_num": _safe_int(row.get("multiple_num"), 0),
                    "multiple_score": _safe_decimal(row.get("multiple_score")),
                    "answer_num": _safe_int(row.get("answer_num"), 0),
                    "answer_score": _safe_decimal(row.get("answer_score")),
                    "pass_score": _safe_decimal(row.get("pass_score")),
                    "total_score": _safe_decimal(row.get("total_score")),
                    "exam_duration_seconds": _safe_int(row.get("exam_time"), 0),
                    "status": _legacy_status(row.get("status")),
                    "legacy_id": legacy_id,
                }
            ),
        )
        summary.rules_upserted += 1

    paper_rows = _slice_sample(
        _fetchall(
            source,
            """
            SELECT id, paper_name, paper_type, paper_status, judge_num, judge_score, single_num,
                   single_score, multiple_num, multiple_score, answer_num, answer_score,
                   pass_score, total_score, exam_time, judge_list, single_list, multiple_list,
                   answer_list
            FROM practice_auto_exam_paper
            WHERE deleted = 0
            ORDER BY id
            """,
        ),
        sample_limit,
    )
    legacy_paper_rule_map = _legacy_paper_rule_map(paper_rows, rule_rows, rule_map)

    next_session_id = 1
    next_answer_id = 1
    next_progress_id = 1
    session_map: dict[tuple[str, int], int] = {}
    session_export_rows: list[dict[str, Any]] = []
    progress_export_rows: list[dict[str, Any]] = []

    def write_session(legacy_table: str, legacy_id: int, values: dict[str, Any]) -> int:
        nonlocal next_session_id
        payload = _session_payload(legacy_table, legacy_id, values)
        session_id = next_session_id
        next_session_id += 1
        session_map[(legacy_table, legacy_id)] = session_id
        payload.update({"id": session_id, "legacy_payload": _json_param(payload.get("legacy_payload"))})
        session_export_rows.append(_with_audit(payload))
        summary.sessions_upserted += 1
        return session_id

    def write_answer(legacy_table: str, legacy_id: int, values: dict[str, Any]) -> None:
        nonlocal next_answer_id
        payload = _answer_payload(legacy_table, legacy_id, values)
        payload.update({"id": next_answer_id, "legacy_payload": _json_param(payload.get("legacy_payload"))})
        next_answer_id += 1
        writer.write_row("practice_answers", _with_audit(payload))
        summary.answers_upserted += 1

    def write_progress(legacy_table: str, legacy_id: int, values: dict[str, Any]) -> None:
        nonlocal next_progress_id
        payload = _progress_stat_payload(legacy_table, legacy_id, values)
        payload.update({"id": next_progress_id, "legacy_payload": _json_param(payload.get("legacy_payload"))})
        next_progress_id += 1
        progress_export_rows.append(_with_audit(payload))
        summary.progress_stats_upserted += 1

    def flush_session_progress() -> None:
        """Write buffered session and progress rows in grouped COPY blocks."""
        if session_export_rows:
            _write_rows(writer, "practice_sessions", session_export_rows)
            session_export_rows.clear()
        if progress_export_rows:
            _write_rows(writer, "practice_progress_stats", progress_export_rows)
            progress_export_rows.clear()

    progress_rows = _slice_sample(
        _fetchall(
            source,
            """
            SELECT id, chapter_id, user_id, current_num, correct_num, correct_rate, error_num, end_time, has_do_num
            FROM practice_questions_chapter_records_statistics
            WHERE deleted = 0
            ORDER BY id
            """,
        ),
        sample_limit,
    )
    for row in progress_rows:
        student_id = legacy_student_map.get(_safe_int(row.get("user_id")))
        chapter_id = chapter_map.get(_safe_int(row.get("chapter_id")))
        if student_id is None or chapter_id is None:
            continue
        legacy_id = _safe_int(row.get("id"))
        write_session(
            "practice_questions_chapter_records_statistics",
            legacy_id,
            {
                "student_id": student_id,
                "practice_mode": "CHAPTER",
                "scope_type": "CHAPTER",
                "scope_id": chapter_id,
                "round_no": _safe_int(row.get("current_num"), 1),
                "question_count": _safe_int(row.get("has_do_num"), 0),
                "answered_count": _safe_int(row.get("has_do_num"), 0),
                "correct_count": _safe_int(row.get("correct_num"), 0),
                "wrong_count": _safe_int(row.get("error_num"), 0),
                "score": None,
                "accuracy": _safe_decimal(row.get("correct_rate"), "0"),
                "started_at": None,
                "finished_at": _parse_datetime(row.get("end_time")),
                "status": "SUBMITTED",
                "legacy_payload": _json_param(row),
            },
        )
        write_progress(
            "practice_questions_chapter_records_statistics",
            legacy_id,
            {
                "student_id": student_id,
                "practice_mode": "CHAPTER",
                "scope_type": "CHAPTER",
                "scope_id": chapter_id,
                "question_type": None,
                "current_round_no": _safe_int(row.get("current_num"), 1),
                "completed_round_count": max(_safe_int(row.get("current_num"), 1) - 1, 0),
                "answered_count": _safe_int(row.get("has_do_num"), 0),
                "correct_count": _safe_int(row.get("correct_num"), 0),
                "wrong_count": _safe_int(row.get("error_num"), 0),
                "accuracy": _safe_decimal(row.get("correct_rate"), "0"),
                "last_finished_at": _parse_datetime(row.get("end_time")),
                "legacy_payload": _json_param(row),
            },
        )
    flush_session_progress()

    chapter_record_rows = _slice_sample(
        _fetchall(
            source,
            """
            SELECT id, chapter_id, practice_question_head_id, user_id, student_id, is_correct,
                   submit_item, statistics_id, create_time, practice_num, current_num
            FROM practice_questions_chapter_records
            WHERE deleted = 0
            ORDER BY id
            """,
        ),
        sample_limit,
    )
    for row in chapter_record_rows:
        question_meta = question_meta_map.get(_safe_int(row.get("practice_question_head_id")))
        student_id = legacy_student_map.get(_safe_int(row.get("user_id"))) or legacy_student_map.get(_safe_int(row.get("student_id")))
        session_id = session_map.get(("practice_questions_chapter_records_statistics", _safe_int(row.get("statistics_id"))))
        if question_meta is None or student_id is None or session_id is None:
            continue
        question_type = question_meta["question_type"]
        round_no = _safe_int(row.get("practice_num"), _safe_int(row.get("current_num"), 1))
        write_answer(
            "practice_questions_chapter_records",
            _safe_int(row.get("id")),
            {
                "session_id": session_id,
                "student_id": student_id,
                "practice_mode": "CHAPTER",
                "question_id": question_meta["question_id"],
                "question_type": question_type,
                "chapter_id": question_meta["chapter_id"],
                "submit_answer": _normalize_submit_answer(question_type, row.get("submit_item")),
                "is_correct": _legacy_is_correct(row.get("is_correct")),
                "answer_sort": round_no,
                "round_no": round_no,
                "answered_at": _parse_datetime(row.get("create_time")),
                "legacy_payload": _json_param(row),
            },
        )

    typed_configs = [
        ("practice_subject_type_training_records_statistics", "practice_subject_type_training_records", "TYPE_TRAINING", "QUESTION_TYPE", "subject_type"),
        ("practice_sprint_subject_records_statistics", "practice_sprint_subject_records", "SPRINT", "QUESTION_TYPE", "subject_type"),
        ("practice_questions_errors_records_statistics", "practice_questions_errors_records", "ERROR_REVIEW", "ERROR_SET", None),
    ]
    for stat_table, record_table, practice_mode, scope_type, subject_field in typed_configs:
        stat_rows = _slice_sample(_fetch_typed_statistics(source, stat_table, subject_field), sample_limit)
        for row in stat_rows:
            student_id = legacy_student_map.get(_safe_int(row.get("user_id")))
            if student_id is None:
                continue
            legacy_id = _safe_int(row.get("id"))
            scope_id = _session_scope_id(stat_table, row, subject_field)
            question_type = _legacy_question_type(row.get(subject_field)) if subject_field else None
            write_session(
                stat_table,
                legacy_id,
                {
                    "student_id": student_id,
                    "practice_mode": practice_mode,
                    "scope_type": scope_type,
                    "scope_id": scope_id,
                    "round_no": _safe_int(row.get("current_num"), 1),
                    "question_count": _safe_int(row.get("has_do_num"), 0),
                    "answered_count": _safe_int(row.get("has_do_num"), 0),
                    "correct_count": _safe_int(row.get("correct_num"), 0),
                    "wrong_count": _safe_int(row.get("error_num"), 0),
                    "score": None,
                    "accuracy": _safe_decimal(row.get("correct_rate"), "0"),
                    "started_at": None,
                    "finished_at": _parse_datetime(row.get("end_time")),
                    "status": "SUBMITTED",
                    "legacy_payload": _json_param(row),
                },
            )
            write_progress(
                stat_table,
                legacy_id,
                {
                    "student_id": student_id,
                    "practice_mode": practice_mode,
                    "scope_type": scope_type,
                    "scope_id": scope_id,
                    "question_type": question_type,
                    "current_round_no": _safe_int(row.get("current_num"), 1),
                    "completed_round_count": max(_safe_int(row.get("current_num"), 1) - 1, 0),
                    "answered_count": _safe_int(row.get("has_do_num"), 0),
                    "correct_count": _safe_int(row.get("correct_num"), 0),
                    "wrong_count": _safe_int(row.get("error_num"), 0),
                    "accuracy": _safe_decimal(row.get("correct_rate"), "0"),
                    "last_finished_at": _parse_datetime(row.get("end_time")),
                    "legacy_payload": _json_param(row),
                },
            )
        flush_session_progress()
        record_select = ["id", "chapter_id", "practice_question_head_id", "user_id", "subject_type", "is_correct", "submit_item", "statistics_id", "create_time"]
        if record_table != "practice_questions_errors_records":
            record_select.insert(6, "student_id")
        if record_table == "practice_sprint_subject_records" or record_table == "practice_questions_errors_records":
            record_select.append("practice_num")
        else:
            record_select.append("current_num")
        record_rows = _slice_sample(
            _fetchall(source, f"SELECT {', '.join(record_select)} FROM {record_table} WHERE deleted = 0 ORDER BY id"),
            sample_limit,
        )
        for row in record_rows:
            question_meta = question_meta_map.get(_safe_int(row.get("practice_question_head_id")))
            student_id = legacy_student_map.get(_safe_int(row.get("user_id"))) or legacy_student_map.get(_safe_int(row.get("student_id")))
            session_id = session_map.get((stat_table, _safe_int(row.get("statistics_id"))))
            if question_meta is None or student_id is None or session_id is None:
                continue
            question_type = question_meta["question_type"]
            round_no = _safe_int(row.get("practice_num"), _safe_int(row.get("current_num"), 1))
            write_answer(
                record_table,
                _safe_int(row.get("id")),
                {
                    "session_id": session_id,
                    "student_id": student_id,
                    "practice_mode": practice_mode,
                    "question_id": question_meta["question_id"],
                    "question_type": question_type,
                    "chapter_id": question_meta["chapter_id"],
                    "submit_answer": _normalize_submit_answer(question_type, row.get("submit_item")),
                    "is_correct": _legacy_is_correct(row.get("is_correct")),
                    "answer_sort": round_no,
                    "round_no": round_no,
                    "answered_at": _parse_datetime(row.get("create_time")),
                    "legacy_payload": _json_param(row),
                },
            )

    head_rows = _slice_sample(
        _fetchall(
            source,
            """
            SELECT id, user_id, student_id, chapter_id, paper_id, score, remaining_time, create_time, update_time
            FROM practice_auto_exam_records_head
            WHERE deleted = 0
            ORDER BY id
            """,
        ),
        sample_limit,
    )
    mock_session_student_map: dict[int, int] = {}
    for row in head_rows:
        legacy_student_id = _safe_int(row.get("user_id")) or _safe_int(row.get("student_id"))
        student_id = legacy_student_map.get(legacy_student_id)
        if student_id is None:
            continue
        head_id = _safe_int(row.get("id"))
        mock_session_student_map[head_id] = student_id
        write_session(
            "practice_auto_exam_records_head",
            head_id,
            {
                "student_id": student_id,
                "practice_mode": "MOCK_EXAM",
                "scope_type": "RULE",
                "scope_id": legacy_paper_rule_map.get(_safe_int(row.get("paper_id"))),
                "round_no": 1,
                "question_count": 0,
                "answered_count": 0,
                "correct_count": 0,
                "wrong_count": 0,
                "score": _safe_decimal(row.get("score"), "0"),
                "accuracy": None,
                "started_at": _parse_datetime(row.get("create_time")),
                "finished_at": _parse_datetime(row.get("update_time")),
                "status": "SUBMITTED",
                "legacy_payload": _json_param(row),
            },
        )
    flush_session_progress()
    line_rows = _slice_sample(
        _fetchall(
            source,
            """
            SELECT id, head_id, subject_id, is_correct, submit_item, create_time
            FROM practice_auto_exam_records_line
            WHERE deleted = 0
            ORDER BY head_id, id
            """,
        ),
        sample_limit,
    )
    line_sort_by_head: dict[int, int] = defaultdict(int)
    for row in line_rows:
        head_id = _safe_int(row.get("head_id"))
        session_id = session_map.get(("practice_auto_exam_records_head", head_id))
        question_meta = question_meta_map.get(_safe_int(row.get("subject_id")))
        student_id = mock_session_student_map.get(head_id)
        if session_id is None or question_meta is None or student_id is None:
            continue
        line_sort_by_head[head_id] += 1
        question_type = question_meta["question_type"]
        write_answer(
            "practice_auto_exam_records_line",
            _safe_int(row.get("id")),
            {
                "session_id": session_id,
                "student_id": student_id,
                "practice_mode": "MOCK_EXAM",
                "question_id": question_meta["question_id"],
                "question_type": question_type,
                "chapter_id": question_meta["chapter_id"],
                "submit_answer": _normalize_submit_answer(question_type, row.get("submit_item")),
                "is_correct": _legacy_is_correct(row.get("is_correct")),
                "answer_sort": line_sort_by_head[head_id],
                "round_no": line_sort_by_head[head_id],
                "answered_at": _parse_datetime(row.get("create_time")),
                "legacy_payload": _json_param(row),
            },
        )

    wrong_rows = _slice_sample(
        _fetchall(
            source,
            """
            SELECT id, user_id, chapter_id, practice_question_head_id, submit_item, subject_type,
                   error_num, statistics_id, practice_num, create_time
            FROM practice_questions_errors
            WHERE deleted = 0
            ORDER BY id
            """,
        ),
        sample_limit,
    )
    wrong_by_key: dict[tuple[int, int], dict[str, Any]] = {}
    for row in wrong_rows:
        student_id = legacy_student_map.get(_safe_int(row.get("user_id")))
        question_meta = question_meta_map.get(_safe_int(row.get("practice_question_head_id")))
        chapter_id = chapter_map.get(_safe_int(row.get("chapter_id")))
        if student_id is None or question_meta is None or chapter_id is None:
            continue
        question_type = question_meta["question_type"]
        wrong_by_key[(student_id, question_meta["question_id"])] = {
            "student_id": student_id,
            "question_id": question_meta["question_id"],
            "chapter_id": chapter_id,
            "question_type": question_type,
            "last_wrong_answer": _normalize_submit_answer(question_type, row.get("submit_item")),
            "wrong_count": _safe_int(row.get("error_num"), 1),
            "round_no": _safe_int(row.get("practice_num"), 1),
            "legacy_id": _safe_int(row.get("id")),
            "legacy_statistics_id": _safe_int(row.get("statistics_id")),
            "legacy_payload": row,
            "last_wrong_at": _parse_datetime(row.get("create_time")),
            "status": "ACTIVE",
        }
    for row_id, payload in enumerate(wrong_by_key.values(), start=1):
        payload.update({"id": row_id, "legacy_payload": _json_param(payload.get("legacy_payload"))})
        writer.write_row("student_wrong_questions", _with_audit(payload))
        summary.wrong_questions_upserted += 1
