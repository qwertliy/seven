from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
import json
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings


DEFAULT_BANK_CODE = "basic"
DEFAULT_BANK_NAME = "基础题库"
DEFAULT_BASE_SUBJECT_NAME = "基础题库"
DEFAULT_OPERATOR_ID = 1
QUESTION_TYPE_MAP = {1: "SINGLE", 2: "MULTIPLE", 3: "JUDGE", 4: "ANSWER"}
LEGACY_STATUS_MAP = {0: "DISABLED", 1: "ACTIVE", 2: "DISABLED", 3: "DISABLED"}
LEGACY_RESULT_MAP = {0: False, 1: True, 2: False}


@dataclass
class QuestionBankSyncSummary:
    """Summary counters for one question bank sync run."""

    students_total: int = 0
    students_matched: int = 0
    students_unmatched: int = 0
    bank_upserted: int = 0
    subjects_upserted: int = 0
    chapters_upserted: int = 0
    questions_upserted: int = 0
    options_upserted: int = 0
    rules_upserted: int = 0
    papers_upserted: int = 0
    paper_questions_upserted: int = 0
    sessions_upserted: int = 0
    answers_upserted: int = 0
    progress_stats_upserted: int = 0
    wrong_questions_upserted: int = 0
    migration_errors_upserted: int = 0
    skipped_chapters: int = 0
    skipped_questions: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)


def _normalize_text(value: Any | None) -> str | None:
    """Trim text and convert blanks to None."""
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


def _normalize_phone(value: Any | None) -> str | None:
    """Normalize a phone number for matching."""
    if value is None:
        return None
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    return digits or _normalize_text(value)


def _normalize_id_card(value: Any | None) -> str | None:
    """Normalize an id card number for matching."""
    text_value = _normalize_text(value)
    return text_value.upper() if text_value else None


def _safe_int(value: Any | None, default: int | None = 0) -> int | None:
    """Convert one value to int with a fallback."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_decimal(value: Any | None, default: str = "0") -> Decimal:
    """Convert one value to Decimal with a fallback."""
    if value is None:
        return Decimal(default)
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def _parse_datetime(value: Any | None) -> datetime | None:
    """Parse a legacy datetime payload."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value
    text_value = str(value).replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text_value)
    except ValueError:
        return None


def _json_safe(value: Any) -> Any:
    """Convert a value into JSON-serializable data."""
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _json_param(value: Any | None) -> str | None:
    """Serialize one value for raw SQL JSON columns."""
    if value is None:
        return None
    return json.dumps(_json_safe(value), ensure_ascii=False, default=str)


def _legacy_question_type(value: Any | None) -> str | None:
    """Map a legacy question type code to the new enum."""
    return QUESTION_TYPE_MAP.get(_safe_int(value, -1))


def _legacy_status(value: Any | None) -> str:
    """Map a legacy enabled flag to the new status enum."""
    return LEGACY_STATUS_MAP.get(_safe_int(value, 0), "DISABLED")


def _legacy_is_correct(value: Any | None) -> bool | None:
    """Map a legacy correctness flag to a boolean."""
    if value in (None, ""):
        return None
    legacy_value = _safe_int(value, -1)
    return LEGACY_RESULT_MAP.get(legacy_value)


def _legacy_choice_key(index: int) -> str:
    """Return option keys starting from A."""
    return chr(ord("A") + index)


def _normalize_correct_answer(legacy_type: int, correct_item: Any | None) -> str | None:
    """Normalize a legacy correct answer into readable option keys."""
    text_value = _normalize_text(correct_item)
    if text_value is None:
        return None
    if legacy_type == 4:
        return text_value
    tokens = [token.strip() for token in text_value.replace("、", ",").split(",") if token.strip()]
    if not tokens:
        return text_value
    mapped: list[str] = []
    for token in tokens:
        try:
            index = int(token) - 1
        except ValueError:
            mapped.append(token.upper())
            continue
        if 0 <= index < 26:
            mapped.append(_legacy_choice_key(index))
        else:
            mapped.append(token)
    return ",".join(mapped)


def _normalize_submit_answer(question_type: str, value: Any | None) -> str | None:
    """Normalize one legacy submitted answer."""
    legacy_type = {"SINGLE": 1, "MULTIPLE": 2, "JUDGE": 3, "ANSWER": 4}.get(question_type)
    if legacy_type is None:
        return _normalize_text(value)
    return _normalize_correct_answer(legacy_type, value)


def _fetchall(connection: Connection, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return query rows as dictionaries."""
    return [dict(row) for row in connection.execute(text(query), params or {}).mappings().all()]


def _scalar(connection: Connection, query: str, params: dict[str, Any] | None = None) -> Any:
    """Return one scalar value."""
    return connection.execute(text(query), params or {}).scalar_one_or_none()


def _append_error(summary: QuestionBankSyncSummary, legacy_table: str, legacy_id: int | None, code: str, message: str, **payload: Any) -> None:
    """Store one recoverable sync error."""
    summary.errors.append(
        {
            "legacy_table": legacy_table,
            "legacy_id": legacy_id,
            "error_code": code,
            "error_message": message,
            "payload": _json_safe(payload),
        }
    )


def _upsert_basic_bank(connection: Connection, summary: QuestionBankSyncSummary) -> int:
    """Create or refresh the single basic question bank."""
    bank_id = _scalar(
        connection,
        """
        SELECT id
        FROM question_banks
        WHERE bank_code = :bank_code AND is_deleted = FALSE
        LIMIT 1
        """,
        {"bank_code": DEFAULT_BANK_CODE},
    )
    payload = {
        "bank_code": DEFAULT_BANK_CODE,
        "bank_name": DEFAULT_BANK_NAME,
        "bank_type": "BASIC",
        "status": "ACTIVE",
        "updated_by": DEFAULT_OPERATOR_ID,
    }
    if bank_id is None:
        bank_id = connection.execute(
            text(
                """
                INSERT INTO question_banks (
                    bank_code, bank_name, bank_type, status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :bank_code, :bank_name, :bank_type, :status, FALSE, :updated_by, :updated_by
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        payload["id"] = bank_id
        connection.execute(
            text(
                """
                UPDATE question_banks
                SET bank_name = :bank_name,
                    bank_type = :bank_type,
                    status = :status,
                    is_deleted = FALSE,
                    updated_by = :updated_by
                WHERE id = :id
                """
            ),
            payload,
        )
    summary.bank_upserted = 1
    return int(bank_id)


def _subject_name_for_row(row: dict[str, Any]) -> str:
    """Return the normalized subject name for one legacy chapter row."""
    return _normalize_text(row.get("chapter_subject")) or DEFAULT_BASE_SUBJECT_NAME


def _student_lookup(connection: Connection) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    """Build phone and id-card lookup maps from normalized students."""
    rows = _fetchall(
        connection,
        """
        SELECT id, student_name, phone, id_card_no
        FROM students
        WHERE is_deleted = FALSE
        ORDER BY id
        """,
    )
    phone_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    id_card_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        phone = _normalize_phone(row.get("phone"))
        if phone:
            phone_map[phone].append(row)
        id_card = _normalize_id_card(row.get("id_card_no"))
        if id_card:
            id_card_map[id_card].append(row)
    return phone_map, id_card_map


def _resolve_student(
    summary: QuestionBankSyncSummary,
    phone_map: dict[str, list[dict[str, Any]]],
    id_card_map: dict[str, list[dict[str, Any]]],
    legacy_student: dict[str, Any],
) -> int | None:
    """Resolve one legacy student into a new student id."""
    legacy_id = _safe_int(legacy_student.get("id"))
    legacy_phone = _normalize_phone(legacy_student.get("tel"))
    legacy_id_card = _normalize_id_card(legacy_student.get("id_card"))

    if legacy_phone is None:
        summary.students_unmatched += 1
        _append_error(summary, "students", legacy_id, "MISSING_PHONE", "旧学员手机号为空", legacy_student=legacy_student)
        return None

    phone_matches = phone_map.get(legacy_phone, [])
    if len(phone_matches) == 1:
        summary.students_matched += 1
        return int(phone_matches[0]["id"])
    if len(phone_matches) > 1 and legacy_id_card:
        id_card_matches = [item for item in phone_matches if _normalize_id_card(item.get("id_card_no")) == legacy_id_card]
        if len(id_card_matches) == 1:
            summary.students_matched += 1
            return int(id_card_matches[0]["id"])
        summary.students_unmatched += 1
        _append_error(summary, "students", legacy_id, "PHONE_DUPLICATE", "手机号重复且身份证未能唯一匹配", legacy_student=legacy_student)
        return None

    if legacy_id_card:
        id_card_matches = id_card_map.get(legacy_id_card, [])
        if len(id_card_matches) == 1:
            summary.students_matched += 1
            return int(id_card_matches[0]["id"])
        if len(id_card_matches) > 1:
            summary.students_unmatched += 1
            _append_error(summary, "students", legacy_id, "ID_CARD_DUPLICATE", "身份证匹配到多个新学员", legacy_student=legacy_student)
            return None

    summary.students_unmatched += 1
    _append_error(summary, "students", legacy_id, "TARGET_STUDENT_NOT_FOUND", "手机号和身份证均未命中新学员", legacy_student=legacy_student)
    return None


def _upsert_student_map(
    connection: Connection,
    summary: QuestionBankSyncSummary,
    legacy_student: dict[str, Any],
    student_id: int | None,
    match_status: str,
    match_reason: str | None,
) -> None:
    """Create or refresh one legacy student mapping row."""
    legacy_student_id = _safe_int(legacy_student.get("id"))
    payload = {
        "legacy_student_id": legacy_student_id,
        "legacy_phone": _normalize_phone(legacy_student.get("tel")),
        "legacy_id_card_no": _normalize_id_card(legacy_student.get("id_card")),
        "legacy_student_name": _normalize_text(legacy_student.get("name")),
        "student_id": student_id,
        "match_status": match_status,
        "match_reason": match_reason,
        "legacy_payload": _json_param(legacy_student),
        "updated_by": DEFAULT_OPERATOR_ID,
    }
    connection.execute(
        text(
            """
            INSERT INTO legacy_practice_student_map (
                legacy_student_id, legacy_phone, legacy_id_card_no, legacy_student_name,
                student_id, match_status, match_reason, legacy_payload,
                created_by, updated_by
            )
            VALUES (
                :legacy_student_id, :legacy_phone, :legacy_id_card_no, :legacy_student_name,
                :student_id, :match_status, :match_reason, :legacy_payload,
                :updated_by, :updated_by
            )
            ON CONFLICT (legacy_student_id)
            DO UPDATE SET
                legacy_phone = EXCLUDED.legacy_phone,
                legacy_id_card_no = EXCLUDED.legacy_id_card_no,
                legacy_student_name = EXCLUDED.legacy_student_name,
                student_id = EXCLUDED.student_id,
                match_status = EXCLUDED.match_status,
                match_reason = EXCLUDED.match_reason,
                legacy_payload = EXCLUDED.legacy_payload,
                updated_by = EXCLUDED.updated_by
            """
        ),
        payload,
    )


def _upsert_subject(connection: Connection, bank_id: int, subject_name: str, legacy_id: int | None, sort: int) -> int:
    """Create or refresh one question-bank subject."""
    subject_name = subject_name.strip()
    existing = _scalar(
        connection,
        """
        SELECT id
        FROM question_bank_subjects
        WHERE bank_id = :bank_id AND subject_name = :subject_name AND is_deleted = FALSE
        LIMIT 1
        """,
        {"bank_id": bank_id, "subject_name": subject_name},
    )
    payload = {
        "bank_id": bank_id,
        "subject_name": subject_name,
        "sort": sort,
        "status": "ACTIVE",
        "legacy_id": legacy_id,
        "updated_by": DEFAULT_OPERATOR_ID,
    }
    if existing is None:
        existing = connection.execute(
            text(
                """
                INSERT INTO question_bank_subjects (
                    bank_id, subject_name, sort, status, legacy_id, is_deleted, created_by, updated_by
                )
                VALUES (
                    :bank_id, :subject_name, :sort, :status, :legacy_id, FALSE, :updated_by, :updated_by
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        payload["id"] = existing
        connection.execute(
            text(
                """
                UPDATE question_bank_subjects
                SET sort = :sort,
                    status = :status,
                    legacy_id = COALESCE(legacy_id, :legacy_id),
                    is_deleted = FALSE,
                    updated_by = :updated_by
                WHERE id = :id
                """
            ),
            payload,
        )
    return int(existing)


def _upsert_chapter(
    connection: Connection,
    bank_id: int,
    subject_id: int,
    chapter_name: str,
    legacy_id: int,
    sort: int,
    is_try: bool,
    is_sprint: bool,
    status: str,
) -> int:
    """Create or refresh one question-bank chapter."""
    chapter_name = chapter_name.strip()
    existing = _scalar(
        connection,
        """
        SELECT id
        FROM question_bank_chapters
        WHERE bank_id = :bank_id
          AND subject_id = :subject_id
          AND chapter_name = :chapter_name
          AND is_deleted = FALSE
        LIMIT 1
        """,
        {"bank_id": bank_id, "subject_id": subject_id, "chapter_name": chapter_name},
    )
    payload = {
        "bank_id": bank_id,
        "subject_id": subject_id,
        "chapter_name": chapter_name,
        "sort": sort,
        "is_try": is_try,
        "is_sprint": is_sprint,
        "status": status,
        "legacy_id": legacy_id,
        "updated_by": DEFAULT_OPERATOR_ID,
    }
    if existing is None:
        existing = connection.execute(
            text(
                """
                INSERT INTO question_bank_chapters (
                    bank_id, subject_id, chapter_name, sort, is_try, is_sprint, status,
                    legacy_id, is_deleted, created_by, updated_by
                )
                VALUES (
                    :bank_id, :subject_id, :chapter_name, :sort, :is_try, :is_sprint, :status,
                    :legacy_id, FALSE, :updated_by, :updated_by
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        payload["id"] = existing
        connection.execute(
            text(
                """
                UPDATE question_bank_chapters
                SET sort = :sort,
                    is_try = :is_try,
                    is_sprint = :is_sprint,
                    status = :status,
                    legacy_id = :legacy_id,
                    is_deleted = FALSE,
                    updated_by = :updated_by
                WHERE id = :id
                """
            ),
            payload,
        )
    return int(existing)


def _upsert_question(
    connection: Connection,
    bank_id: int,
    subject_id: int,
    chapter_id: int,
    legacy_row: dict[str, Any],
) -> int | None:
    """Create or refresh one migrated question."""
    legacy_id = _safe_int(legacy_row.get("id"))
    question_type = _legacy_question_type(legacy_row.get("type"))
    if question_type is None:
        return None
    title = _normalize_text(legacy_row.get("title"))
    if not title:
        return None
    legacy_type = _safe_int(legacy_row.get("type"), 0) or 0
    payload = {
        "bank_id": bank_id,
        "subject_id": subject_id,
        "chapter_id": chapter_id,
        "question_type": question_type,
        "title": title,
        "cover_url": _normalize_text(legacy_row.get("cover")),
        "score": _safe_decimal(legacy_row.get("score")),
        "correct_answer": _normalize_correct_answer(legacy_type, legacy_row.get("correct_item")),
        "analysis": _normalize_text(legacy_row.get("question_de")),
        "difficulty": _safe_int(legacy_row.get("difficulty"), None),
        "is_sprint": bool(_safe_int(legacy_row.get("is_sprint_subject"), 0)),
        "is_exam_enabled": bool(_safe_int(legacy_row.get("is_exam_show"), 1)),
        "practice_count": _safe_int(legacy_row.get("practice_num"), 0),
        "correct_rate": _safe_decimal(legacy_row.get("correct_rate"), "0"),
        "status": _legacy_status(legacy_row.get("status")),
        "legacy_id": legacy_id,
        "legacy_payload": _json_param(legacy_row),
        "updated_by": DEFAULT_OPERATOR_ID,
    }
    existing = connection.execute(
        text(
            """
            INSERT INTO questions (
                bank_id, subject_id, chapter_id, question_type, title, cover_url, score,
                correct_answer, analysis, difficulty, is_sprint, is_exam_enabled,
                practice_count, correct_rate, status, legacy_id, legacy_payload,
                is_deleted, created_by, updated_by
            )
            VALUES (
                :bank_id, :subject_id, :chapter_id, :question_type, :title, :cover_url, :score,
                :correct_answer, :analysis, :difficulty, :is_sprint, :is_exam_enabled,
                :practice_count, :correct_rate, :status, :legacy_id, :legacy_payload,
                FALSE, :updated_by, :updated_by
            )
            RETURNING id
            """
        ),
        payload,
    ).scalar_one()
    return int(existing)


def _upsert_question_option(
    connection: Connection,
    question_id: int,
    option_key: str,
    option_content: str,
    sort: int,
    is_correct: bool,
    cover_url: str | None = None,
    legacy_id: int | None = None,
) -> None:
    """Create or refresh one question option."""
    payload = {
        "question_id": question_id,
        "option_key": option_key,
        "option_content": option_content,
        "cover_url": cover_url,
        "sort": sort,
        "is_correct": is_correct,
        "legacy_id": legacy_id,
        "updated_by": DEFAULT_OPERATOR_ID,
    }
    connection.execute(
        text(
            """
            INSERT INTO question_options (
                question_id, option_key, option_content, cover_url, sort, is_correct,
                legacy_id, is_deleted, created_by, updated_by
            )
            VALUES (
                :question_id, :option_key, :option_content, :cover_url, :sort, :is_correct,
                :legacy_id, FALSE, :updated_by, :updated_by
            )
            ON CONFLICT (question_id, option_key)
            DO UPDATE SET
                option_content = EXCLUDED.option_content,
                cover_url = EXCLUDED.cover_url,
                sort = EXCLUDED.sort,
                is_correct = EXCLUDED.is_correct,
                legacy_id = COALESCE(question_options.legacy_id, EXCLUDED.legacy_id),
                is_deleted = FALSE,
                updated_by = EXCLUDED.updated_by
            """
        ),
        payload,
    )


def _upsert_exam_rule(connection: Connection, bank_id: int, legacy_row: dict[str, Any]) -> int:
    """Create or refresh one random paper rule."""
    legacy_id = _safe_int(legacy_row.get("id"))
    payload = {
        "rule_name": _normalize_text(legacy_row.get("name")) or f"随机组卷规则-{legacy_id}",
        "bank_id": bank_id,
        "certificate_id": None,
        "judge_num": _safe_int(legacy_row.get("judge_num"), 0),
        "judge_score": _safe_decimal(legacy_row.get("judge_score")),
        "single_num": _safe_int(legacy_row.get("single_num"), 0),
        "single_score": _safe_decimal(legacy_row.get("single_score")),
        "multiple_num": _safe_int(legacy_row.get("multiple_num"), 0),
        "multiple_score": _safe_decimal(legacy_row.get("multiple_score")),
        "answer_num": _safe_int(legacy_row.get("answer_num"), 0),
        "answer_score": _safe_decimal(legacy_row.get("answer_score")),
        "pass_score": _safe_decimal(legacy_row.get("pass_score")),
        "total_score": _safe_decimal(legacy_row.get("total_score")),
        "exam_duration_seconds": _safe_int(legacy_row.get("exam_time"), 0),
        "status": _legacy_status(legacy_row.get("status")),
        "legacy_id": legacy_id,
        "updated_by": DEFAULT_OPERATOR_ID,
    }
    existing = connection.execute(
        text(
            """
            INSERT INTO exam_paper_rules (
                rule_name, bank_id, certificate_id, judge_num, judge_score, single_num,
                single_score, multiple_num, multiple_score, answer_num, answer_score,
                pass_score, total_score, exam_duration_seconds, status, legacy_id,
                is_deleted, created_by, updated_by
            )
            VALUES (
                :rule_name, :bank_id, :certificate_id, :judge_num, :judge_score, :single_num,
                :single_score, :multiple_num, :multiple_score, :answer_num, :answer_score,
                :pass_score, :total_score, :exam_duration_seconds, :status, :legacy_id,
                FALSE, :updated_by, :updated_by
            )
            ON CONFLICT (legacy_id)
            DO UPDATE SET
                rule_name = EXCLUDED.rule_name,
                bank_id = EXCLUDED.bank_id,
                certificate_id = EXCLUDED.certificate_id,
                judge_num = EXCLUDED.judge_num,
                judge_score = EXCLUDED.judge_score,
                single_num = EXCLUDED.single_num,
                single_score = EXCLUDED.single_score,
                multiple_num = EXCLUDED.multiple_num,
                multiple_score = EXCLUDED.multiple_score,
                answer_num = EXCLUDED.answer_num,
                answer_score = EXCLUDED.answer_score,
                pass_score = EXCLUDED.pass_score,
                total_score = EXCLUDED.total_score,
                exam_duration_seconds = EXCLUDED.exam_duration_seconds,
                status = EXCLUDED.status,
                is_deleted = FALSE,
                updated_by = EXCLUDED.updated_by
            RETURNING id
            """
        ),
        payload,
    ).scalar_one()
    return int(existing)


def _find_exam_rule_id(connection: Connection, bank_id: int, legacy_row: dict[str, Any]) -> int | None:
    """Find one random exam rule matching a legacy paper snapshot."""
    rows = _fetchall(
        connection,
        """
        SELECT id
        FROM exam_paper_rules
        WHERE bank_id = :bank_id
          AND is_deleted = FALSE
          AND judge_num = :judge_num
          AND single_num = :single_num
          AND multiple_num = :multiple_num
          AND answer_num = :answer_num
        ORDER BY id
        """,
        {
            "bank_id": bank_id,
            "judge_num": _safe_int(legacy_row.get("judge_num"), 0),
            "single_num": _safe_int(legacy_row.get("single_num"), 0),
            "multiple_num": _safe_int(legacy_row.get("multiple_num"), 0),
            "answer_num": _safe_int(legacy_row.get("answer_num"), 0),
        },
    )
    if len(rows) == 1:
        return _safe_int(rows[0]["id"])
    return None


def _upsert_exam_paper(connection: Connection, bank_id: int, legacy_row: dict[str, Any], rule_id: int | None) -> int:
    """Create or refresh one exam paper snapshot."""
    legacy_id = _safe_int(legacy_row.get("id"))
    payload = {
        "paper_name": _normalize_text(legacy_row.get("paper_name")) or f"随机模拟考试-{legacy_id}",
        "paper_type": "RANDOM_SNAPSHOT",
        "rule_id": rule_id,
        "bank_id": bank_id,
        "total_score": _safe_decimal(legacy_row.get("total_score")),
        "pass_score": _safe_decimal(legacy_row.get("pass_score")),
        "exam_duration_seconds": _safe_int(legacy_row.get("exam_time"), 0),
        "status": _legacy_status(legacy_row.get("paper_status")),
        "legacy_id": legacy_id,
        "legacy_payload": _json_param(legacy_row),
        "updated_by": DEFAULT_OPERATOR_ID,
    }
    existing = connection.execute(
        text(
            """
            INSERT INTO exam_papers (
                paper_name, paper_type, rule_id, bank_id, total_score, pass_score,
                exam_duration_seconds, status, legacy_id, legacy_payload,
                is_deleted, created_by, updated_by
            )
            VALUES (
                :paper_name, :paper_type, :rule_id, :bank_id, :total_score, :pass_score,
                :exam_duration_seconds, :status, :legacy_id, :legacy_payload,
                FALSE, :updated_by, :updated_by
            )
            ON CONFLICT (legacy_id)
            DO UPDATE SET
                paper_name = EXCLUDED.paper_name,
                paper_type = EXCLUDED.paper_type,
                rule_id = EXCLUDED.rule_id,
                bank_id = EXCLUDED.bank_id,
                total_score = EXCLUDED.total_score,
                pass_score = EXCLUDED.pass_score,
                exam_duration_seconds = EXCLUDED.exam_duration_seconds,
                status = EXCLUDED.status,
                legacy_payload = EXCLUDED.legacy_payload,
                is_deleted = FALSE,
                updated_by = EXCLUDED.updated_by
            RETURNING id
            """
        ),
        payload,
    ).scalar_one()
    return int(existing)


def _upsert_exam_paper_question(
    connection: Connection,
    paper_id: int,
    question_id: int,
    question_type: str,
    score: Decimal,
    sort: int,
) -> None:
    """Create or refresh one paper-question mapping."""
    payload = {
        "paper_id": paper_id,
        "question_id": question_id,
        "question_type": question_type,
        "score": score,
        "sort": sort,
        "updated_by": DEFAULT_OPERATOR_ID,
    }
    connection.execute(
        text(
            """
            INSERT INTO exam_paper_questions (
                paper_id, question_id, question_type, score, sort,
                is_deleted, created_by, updated_by
            )
            VALUES (
                :paper_id, :question_id, :question_type, :score, :sort,
                FALSE, :updated_by, :updated_by
            )
            ON CONFLICT (paper_id, question_id)
            DO UPDATE SET
                question_type = EXCLUDED.question_type,
                score = EXCLUDED.score,
                sort = EXCLUDED.sort,
                is_deleted = FALSE,
                updated_by = EXCLUDED.updated_by
            """
        ),
        payload,
    )


def _upsert_session(
    connection: Connection,
    legacy_table: str,
    legacy_id: int,
    values: dict[str, Any],
) -> int:
    """Create or refresh one practice session."""
    payload = dict(values)
    payload.update({"legacy_table": legacy_table, "legacy_id": legacy_id, "updated_by": DEFAULT_OPERATOR_ID})
    existing = connection.execute(
        text(
            """
            INSERT INTO practice_sessions (
                student_id, practice_mode, scope_type, scope_id, round_no, question_count,
                answered_count, correct_count, wrong_count, score, accuracy, started_at,
                finished_at, status, legacy_table, legacy_id, legacy_payload,
                is_deleted, created_by, updated_by
            )
            VALUES (
                :student_id, :practice_mode, :scope_type, :scope_id, :round_no, :question_count,
                :answered_count, :correct_count, :wrong_count, :score, :accuracy, :started_at,
                :finished_at, :status, :legacy_table, :legacy_id, :legacy_payload,
                FALSE, :updated_by, :updated_by
            )
            ON CONFLICT (legacy_table, legacy_id)
            DO UPDATE SET
                student_id = EXCLUDED.student_id,
                practice_mode = EXCLUDED.practice_mode,
                scope_type = EXCLUDED.scope_type,
                scope_id = EXCLUDED.scope_id,
                round_no = EXCLUDED.round_no,
                question_count = EXCLUDED.question_count,
                answered_count = EXCLUDED.answered_count,
                correct_count = EXCLUDED.correct_count,
                wrong_count = EXCLUDED.wrong_count,
                score = EXCLUDED.score,
                accuracy = EXCLUDED.accuracy,
                started_at = EXCLUDED.started_at,
                finished_at = EXCLUDED.finished_at,
                status = EXCLUDED.status,
                legacy_payload = EXCLUDED.legacy_payload,
                is_deleted = FALSE,
                updated_by = EXCLUDED.updated_by
            RETURNING id
            """
        ),
        payload,
    ).scalar_one()
    return int(existing)


def _upsert_answer(connection: Connection, legacy_table: str, legacy_id: int, values: dict[str, Any]) -> int:
    """Create or refresh one practice answer."""
    payload = dict(values)
    payload.update({"legacy_table": legacy_table, "legacy_id": legacy_id, "updated_by": DEFAULT_OPERATOR_ID})
    connection.execute(
        text(
            """
            INSERT INTO practice_answers (
                session_id, student_id, practice_mode, question_id, question_type, chapter_id,
                submit_answer, is_correct, answer_sort, round_no, answered_at,
                legacy_table, legacy_id, legacy_payload, is_deleted, created_by, updated_by
            )
            VALUES (
                :session_id, :student_id, :practice_mode, :question_id, :question_type, :chapter_id,
                :submit_answer, :is_correct, :answer_sort, :round_no, :answered_at,
                :legacy_table, :legacy_id, :legacy_payload, FALSE, :updated_by, :updated_by
            )
            ON CONFLICT (legacy_table, legacy_id)
            DO UPDATE SET
                session_id = EXCLUDED.session_id,
                student_id = EXCLUDED.student_id,
                practice_mode = EXCLUDED.practice_mode,
                question_id = EXCLUDED.question_id,
                question_type = EXCLUDED.question_type,
                chapter_id = EXCLUDED.chapter_id,
                submit_answer = EXCLUDED.submit_answer,
                is_correct = EXCLUDED.is_correct,
                answer_sort = EXCLUDED.answer_sort,
                round_no = EXCLUDED.round_no,
                answered_at = EXCLUDED.answered_at,
                legacy_payload = EXCLUDED.legacy_payload,
                is_deleted = FALSE,
                updated_by = EXCLUDED.updated_by
            """
        ),
        payload,
    )
    return legacy_id


def _upsert_progress_stat(connection: Connection, legacy_table: str, legacy_id: int, values: dict[str, Any]) -> int:
    """Create or refresh one practice progress row."""
    payload = dict(values)
    payload.update({"legacy_table": legacy_table, "legacy_id": legacy_id, "updated_by": DEFAULT_OPERATOR_ID})
    connection.execute(
        text(
            """
            INSERT INTO practice_progress_stats (
                student_id, practice_mode, scope_type, scope_id, question_type, current_round_no,
                completed_round_count, answered_count, correct_count, wrong_count, accuracy,
                last_finished_at, legacy_table, legacy_id, legacy_payload,
                is_deleted, created_by, updated_by
            )
            VALUES (
                :student_id, :practice_mode, :scope_type, :scope_id, :question_type, :current_round_no,
                :completed_round_count, :answered_count, :correct_count, :wrong_count, :accuracy,
                :last_finished_at, :legacy_table, :legacy_id, :legacy_payload,
                FALSE, :updated_by, :updated_by
            )
            ON CONFLICT (legacy_table, legacy_id)
            DO UPDATE SET
                student_id = EXCLUDED.student_id,
                practice_mode = EXCLUDED.practice_mode,
                scope_type = EXCLUDED.scope_type,
                scope_id = EXCLUDED.scope_id,
                question_type = EXCLUDED.question_type,
                current_round_no = EXCLUDED.current_round_no,
                completed_round_count = EXCLUDED.completed_round_count,
                answered_count = EXCLUDED.answered_count,
                correct_count = EXCLUDED.correct_count,
                wrong_count = EXCLUDED.wrong_count,
                accuracy = EXCLUDED.accuracy,
                last_finished_at = EXCLUDED.last_finished_at,
                legacy_payload = EXCLUDED.legacy_payload,
                is_deleted = FALSE,
                updated_by = EXCLUDED.updated_by
            """
        ),
        payload,
    )
    return legacy_id


def _upsert_wrong_question(connection: Connection, values: dict[str, Any]) -> None:
    """Create or refresh one wrong-question row."""
    payload = dict(values)
    payload["updated_by"] = DEFAULT_OPERATOR_ID
    connection.execute(
        text(
            """
            INSERT INTO student_wrong_questions (
                student_id, question_id, chapter_id, question_type, last_wrong_answer, wrong_count,
                round_no, legacy_id, legacy_statistics_id, legacy_payload, last_wrong_at, status,
                is_deleted, created_by, updated_by
            )
            VALUES (
                :student_id, :question_id, :chapter_id, :question_type, :last_wrong_answer, :wrong_count,
                :round_no, :legacy_id, :legacy_statistics_id, :legacy_payload, :last_wrong_at, :status,
                FALSE, :updated_by, :updated_by
            )
            ON CONFLICT (student_id, question_id)
            DO UPDATE SET
                chapter_id = EXCLUDED.chapter_id,
                question_type = EXCLUDED.question_type,
                last_wrong_answer = EXCLUDED.last_wrong_answer,
                wrong_count = EXCLUDED.wrong_count,
                round_no = EXCLUDED.round_no,
                legacy_id = EXCLUDED.legacy_id,
                legacy_statistics_id = EXCLUDED.legacy_statistics_id,
                legacy_payload = EXCLUDED.legacy_payload,
                last_wrong_at = EXCLUDED.last_wrong_at,
                status = EXCLUDED.status,
                is_deleted = FALSE,
                updated_by = EXCLUDED.updated_by
            """
        ),
        payload,
    )


def clear_question_bank_data() -> None:
    """Remove all question-bank migration data from the target database."""
    settings = get_settings()
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with target_engine.begin() as connection:
        connection.execute(
            text(
                """
                TRUNCATE TABLE
                    exam_paper_questions,
                    exam_papers,
                    exam_paper_rules,
                    question_options,
                    questions,
                    question_bank_chapters,
                    question_bank_subjects,
                    question_banks,
                    practice_answers,
                    practice_progress_stats,
                    practice_sessions,
                    student_wrong_questions,
                    legacy_practice_student_map,
                    legacy_practice_migration_errors
                RESTART IDENTITY CASCADE
                """
            )
        )


def sync_question_bank_data(sample_limit: int | None = None, dry_run: bool = False) -> QuestionBankSyncSummary:
    """Sync legacy question-bank data into the new system."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = QuestionBankSyncSummary()

    with source_engine.connect() as source, target_engine.begin() as target:
        phone_map, id_card_map = _student_lookup(target)
        legacy_students = _fetchall(
            source,
            "SELECT id, tel, id_card, name FROM students WHERE deleted = 0 ORDER BY id",
        )
        if sample_limit is not None:
            legacy_students = legacy_students[:sample_limit]
        legacy_student_map: dict[int, int] = {}
        for legacy_student in legacy_students:
            summary.students_total += 1
            student_id = _resolve_student(summary, phone_map, id_card_map, legacy_student)
            _upsert_student_map(
                target,
                summary,
                legacy_student,
                student_id,
                "MATCHED" if student_id is not None else "NOT_FOUND",
                "手机号唯一匹配" if student_id is not None else "手机号和身份证均未命中新学员",
            )
            if student_id is not None:
                legacy_student_map[_safe_int(legacy_student.get("id"))] = student_id

        bank_id = _upsert_basic_bank(target, summary)
        subject_map: dict[str, int] = {}
        chapter_map: dict[int, int] = {}
        chapter_subject_map: dict[int, int] = {}
        chapter_rows = _fetchall(
            source,
            """
            SELECT id, chapter_name, chapter_subject, status, is_try, is_sprint, sort
            FROM practice_chapters
            WHERE deleted = 0
            ORDER BY COALESCE(sort, id), id
            """,
        )
        if sample_limit is not None:
            chapter_rows = chapter_rows[:sample_limit]

        ordered_subject_names: list[str] = []
        seen_subject_names: set[str] = set()
        has_base_subject = False
        for row in chapter_rows:
            subject_name = _normalize_text(row.get("chapter_subject"))
            if subject_name is None:
                has_base_subject = True
                continue
            if subject_name not in seen_subject_names:
                seen_subject_names.add(subject_name)
                ordered_subject_names.append(subject_name)
        if has_base_subject:
            ordered_subject_names.append(DEFAULT_BASE_SUBJECT_NAME)

        for subject_index, subject_name in enumerate(ordered_subject_names, start=1):
            subject_id = _upsert_subject(target, bank_id, subject_name, None, subject_index)
            subject_map[subject_name] = subject_id
            summary.subjects_upserted += 1

        for row in chapter_rows:
            chapter_name = _normalize_text(row.get("chapter_name"))
            if not chapter_name:
                summary.skipped_chapters += 1
                continue
            subject_name = _subject_name_for_row(row)
            subject_id = subject_map.get(subject_name)
            if subject_id is None:
                subject_id = _upsert_subject(target, bank_id, subject_name, None, len(subject_map) + 1)
                subject_map[subject_name] = subject_id
                summary.subjects_upserted += 1
            chapter_id = _upsert_chapter(
                target,
                bank_id,
                subject_id,
                chapter_name,
                _safe_int(row.get("id")),
                _safe_int(row.get("sort"), _safe_int(row.get("id"), 0) or 0) or 0,
                bool(_safe_int(row.get("is_try"), 0)),
                bool(_safe_int(row.get("is_sprint"), 0)),
                _legacy_status(row.get("status")),
            )
            chapter_map[_safe_int(row.get("id"))] = chapter_id
            chapter_subject_map[_safe_int(row.get("id"))] = subject_id
            summary.chapters_upserted += 1

        question_rows = _fetchall(
            source,
            """
            SELECT id, title, cover, type, score, correct_item, question_de, chapter_id,
                   is_sprint_subject, is_exam_show, correct_rate, difficulty, practice_num, status
            FROM practice_questions_head
            WHERE deleted = 0
            ORDER BY chapter_id, id
            """,
        )
        if sample_limit is not None:
            question_rows = question_rows[:sample_limit]
        question_meta_map: dict[int, dict[str, Any]] = {}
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
        for option_row in option_rows:
            option_map[_safe_int(option_row.get("practice_question_head_id"))].append(option_row)

        for row in question_rows:
            legacy_question_id = _safe_int(row.get("id"))
            chapter_id = chapter_map.get(_safe_int(row.get("chapter_id")))
            if chapter_id is None:
                summary.skipped_questions += 1
                continue
            subject_id = chapter_subject_map.get(_safe_int(row.get("chapter_id")))
            if subject_id is None:
                summary.skipped_questions += 1
                continue
            question_id = _upsert_question(target, bank_id, subject_id, chapter_id, row)
            if question_id is None:
                summary.skipped_questions += 1
                continue
            question_meta_map[legacy_question_id] = {
                "question_id": question_id,
                "chapter_id": chapter_id,
                "subject_id": subject_id,
                "question_type": _legacy_question_type(row.get("type")) or "SINGLE",
                "is_sprint": bool(_safe_int(row.get("is_sprint_subject"), 0)),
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
                _upsert_question_option(
                    target,
                    question_id,
                    _legacy_choice_key(index - 1),
                    _normalize_text(option_row.get("content")) or "",
                    _safe_int(option_row.get("sort"), index),
                    bool(_safe_int(option_row.get("is_correct"), 0)),
                    _normalize_text(option_row.get("cover")),
                    _safe_int(option_row.get("id"), None),
                )
                summary.options_upserted += 1

        rule_rows = _fetchall(
            source,
            """
            SELECT id, name, status, judge_num, judge_score, single_num, single_score,
                   multiple_num, multiple_score, answer_num, answer_score, pass_score,
                   total_score, exam_time
            FROM practice_auto_exam_paper_rule
            WHERE deleted = 0
            ORDER BY id
            """,
        )
        if sample_limit is not None:
            rule_rows = rule_rows[:sample_limit]
        rule_map: dict[int, int] = {}
        for row in rule_rows:
            rule_id = _upsert_exam_rule(target, bank_id, row)
            rule_map[_safe_int(row.get("id"))] = rule_id
            summary.rules_upserted += 1

        paper_rows = _fetchall(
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
        )
        if sample_limit is not None:
            paper_rows = paper_rows[:sample_limit]
        for row in paper_rows:
            paper_id = _upsert_exam_paper(target, bank_id, row, _find_exam_rule_id(target, bank_id, row))
            summary.papers_upserted += 1
            question_ids = (
                _parse_legacy_int_list(row.get("judge_list"))
                + _parse_legacy_int_list(row.get("single_list"))
                + _parse_legacy_int_list(row.get("multiple_list"))
                + _parse_legacy_int_list(row.get("answer_list"))
            )
            for sort, legacy_question_id in enumerate(question_ids, start=1):
                question_meta = question_meta_map.get(legacy_question_id)
                if question_meta is None:
                    continue
                question_row = _fetchall(
                    target,
                    "SELECT question_type, score FROM questions WHERE id = :id AND is_deleted = FALSE LIMIT 1",
                    {"id": question_meta["question_id"]},
                )
                if not question_row:
                    continue
                _upsert_exam_paper_question(
                    target,
                    paper_id,
                    question_meta["question_id"],
                    question_row[0]["question_type"],
                    _pick_question_score(row, question_row[0]["question_type"]),
                    sort,
                )
                summary.paper_questions_upserted += 1

        # Chapter progress statistics.
        progress_rows = _fetchall(
            source,
            """
            SELECT id, chapter_id, user_id, current_num, correct_num, correct_rate, error_num, end_time, has_do_num
            FROM practice_questions_chapter_records_statistics
            WHERE deleted = 0
            ORDER BY id
            """,
        )
        if sample_limit is not None:
            progress_rows = progress_rows[:sample_limit]
        for row in progress_rows:
            student_id = legacy_student_map.get(_safe_int(row.get("user_id")))
            chapter_id = chapter_map.get(_safe_int(row.get("chapter_id")))
            if student_id is None or chapter_id is None:
                continue
            _upsert_progress_stat(
                target,
                "practice_questions_chapter_records_statistics",
                _safe_int(row.get("id")),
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
            summary.progress_stats_upserted += 1

        _sync_typed_records(target, source, summary, legacy_student_map, question_meta_map)
        _sync_mock_exam_records(target, source, summary, legacy_student_map, question_meta_map, paper_rows, rule_map, bank_id)
        _sync_wrong_questions(target, source, summary, legacy_student_map, question_meta_map, chapter_map)
        _sync_migration_errors(target, summary)

        if dry_run:
            target.rollback()

    return summary


def _parse_legacy_int_list(value: Any | None) -> list[int]:
    """Parse one legacy JSON-like integer list."""
    if value in (None, "", "[]"):
        return []
    if isinstance(value, list):
        return [_safe_int(item, 0) for item in value if _safe_int(item, 0) > 0]
    try:
        parsed = json.loads(str(value))
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [_safe_int(item, 0) for item in parsed if _safe_int(item, 0) > 0]


def _pick_question_score(row: dict[str, Any], question_type: str) -> Decimal:
    """Pick legacy paper question score by question type."""
    score_map = {
        "JUDGE": row.get("judge_score"),
        "SINGLE": row.get("single_score"),
        "MULTIPLE": row.get("multiple_score"),
        "ANSWER": row.get("answer_score"),
    }
    return _safe_decimal(score_map.get(question_type), "0")


def _sync_typed_records(
    target: Connection,
    source: Connection,
    summary: QuestionBankSyncSummary,
    legacy_student_map: dict[int, int],
    question_meta_map: dict[int, dict[str, Any]],
) -> None:
    """Sync专项练习、考前冲刺和错题练习的会话与答题明细。"""
    typed_configs = [
        (
            "practice_subject_type_training_records_statistics",
            "practice_subject_type_training_records",
            "TYPE_TRAINING",
            "QUESTION_TYPE",
            "subject_type",
        ),
        (
            "practice_sprint_subject_records_statistics",
            "practice_sprint_subject_records",
            "SPRINT",
            "QUESTION_TYPE",
            "subject_type",
        ),
        (
            "practice_questions_errors_records_statistics",
            "practice_questions_errors_records",
            "ERROR_REVIEW",
            "ERROR_SET",
            None,
        ),
    ]
    for stat_table, record_table, practice_mode, scope_type, subject_field in typed_configs:
        stat_select = ["id", "user_id", "current_num", "correct_num", "error_num", "end_time", "has_do_num"]
        if _table_has_column(source, stat_table, "correct_rate"):
            stat_select.append("correct_rate")
        stat_rows = _fetchall(source, f"SELECT {', '.join(stat_select)} FROM {stat_table} WHERE deleted = 0 ORDER BY id")
        session_map: dict[int, int] = {}
        for row in stat_rows:
            student_id = legacy_student_map.get(_safe_int(row.get("user_id")))
            if student_id is None:
                continue
            session_id = _upsert_session(
                target,
                stat_table,
                _safe_int(row.get("id")),
                {
                    "student_id": student_id,
                    "practice_mode": practice_mode,
                    "scope_type": scope_type,
                    "scope_id": _safe_int(row.get(subject_field)) if subject_field else _safe_int(row.get("id")) if scope_type == "ERROR_SET" else None,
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
            session_map[_safe_int(row.get("id"))] = session_id
            summary.sessions_upserted += 1
            summary.progress_stats_upserted += 1
        record_select = ["id", "chapter_id", "practice_question_head_id", "user_id", "subject_type", "is_correct", "submit_item", "statistics_id", "create_time"]
        if _table_has_column(source, record_table, "student_id"):
            record_select.insert(6, "student_id")
        if _table_has_column(source, record_table, "practice_num"):
            record_select.append("practice_num")
        if _table_has_column(source, record_table, "current_num"):
            record_select.append("current_num")
        record_rows = _fetchall(source, f"SELECT {', '.join(record_select)} FROM {record_table} WHERE deleted = 0 ORDER BY id")
        if record_table == "practice_subject_type_training_records":
            pass
        elif record_table == "practice_sprint_subject_records":
            pass
        elif record_table == "practice_questions_errors_records":
            pass
        for row in record_rows:
            question_meta = question_meta_map.get(_safe_int(row.get("practice_question_head_id")))
            question_id = question_meta["question_id"] if question_meta else None
            student_id = legacy_student_map.get(_safe_int(row.get("user_id"))) or legacy_student_map.get(_safe_int(row.get("student_id")))
            if question_id is None or student_id is None:
                continue
            session_id = session_map.get(_safe_int(row.get("statistics_id")))
            if session_id is None:
                continue
            legacy_question_type = question_meta["question_type"] if question_meta else (_legacy_question_type(row.get("subject_type")) or "SINGLE")
            round_no = _safe_int(row.get("practice_num"), _safe_int(row.get("current_num"), 1))
            _upsert_answer(
                target,
                record_table,
                _safe_int(row.get("id")),
                {
                    "session_id": session_id,
                    "student_id": student_id,
                    "practice_mode": practice_mode,
                    "question_id": question_id,
                    "question_type": legacy_question_type,
                    "chapter_id": question_meta["chapter_id"] if question_meta else None,
                    "submit_answer": _normalize_submit_answer(legacy_question_type, row.get("submit_item")),
                    "is_correct": _legacy_is_correct(row.get("is_correct")),
                    "answer_sort": round_no,
                    "round_no": round_no,
                    "answered_at": _parse_datetime(row.get("create_time")),
                    "legacy_payload": _json_param(row),
                },
            )
            summary.answers_upserted += 1


def _session_scope_id(stat_table: str, row: dict[str, Any], subject_field: str | None) -> int | None:
    """Derive the practice session scope id from one legacy statistics row."""
    if subject_field:
        return _safe_int(row.get(subject_field))
    if stat_table == "practice_questions_errors_records_statistics":
        return _safe_int(row.get("id"))
    return None


def _sync_mock_exam_records(
    target: Connection,
    source: Connection,
    summary: QuestionBankSyncSummary,
    legacy_student_map: dict[int, int],
    question_meta_map: dict[int, dict[str, Any]],
    paper_rows: list[dict[str, Any]],
    rule_map: dict[int, int],
    bank_id: int,
) -> None:
    """Sync模拟考试会话和答题明细。"""
    paper_map: dict[int, int] = {}
    for row in paper_rows:
        paper_map[_safe_int(row.get("id"))] = _upsert_exam_paper(target, bank_id, row, _find_exam_rule_id(target, bank_id, row))
    head_rows = _fetchall(
        source,
        """
        SELECT id, user_id, student_id, chapter_id, paper_id, score, remaining_time, create_time, update_time
        FROM practice_auto_exam_records_head
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    for row in head_rows:
        legacy_student_id = _safe_int(row.get("user_id")) or _safe_int(row.get("student_id"))
        student_id = legacy_student_map.get(legacy_student_id)
        if student_id is None:
            continue
        paper_id = _safe_int(row.get("paper_id"))
        session_id = _upsert_session(
            target,
            "practice_auto_exam_records_head",
            _safe_int(row.get("id")),
            {
                "student_id": student_id,
                "practice_mode": "MOCK_EXAM",
                "scope_type": "PAPER",
                "scope_id": paper_map.get(paper_id),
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
        summary.sessions_upserted += 1
        line_rows = _fetchall(
            source,
            """
            SELECT id, head_id, subject_id, is_correct, submit_item, create_time
            FROM practice_auto_exam_records_line
            WHERE deleted = 0 AND head_id = :head_id
            ORDER BY id
            """,
            {"head_id": _safe_int(row.get("id"))},
        )
        for index, line_row in enumerate(line_rows, start=1):
            question_meta = question_meta_map.get(_safe_int(line_row.get("subject_id")))
            if question_meta is None:
                _append_error(
                    summary,
                    "practice_auto_exam_records_line",
                    _safe_int(line_row.get("id")),
                    "EXAM_SUBJECT_NOT_FOUND",
                    "模拟考试明细找不到题目",
                    legacy_row=line_row,
                )
                continue
            question_type_row = _fetchall(
                target,
                "SELECT question_type, chapter_id FROM questions WHERE id = :id AND is_deleted = FALSE LIMIT 1",
                {"id": question_meta["question_id"]},
            )
            if not question_type_row:
                continue
            _upsert_answer(
                target,
                "practice_auto_exam_records_line",
                _safe_int(line_row.get("id")),
                {
                    "session_id": session_id,
                    "student_id": student_id,
                    "practice_mode": "MOCK_EXAM",
                    "question_id": question_meta["question_id"],
                    "question_type": question_type_row[0]["question_type"],
                    "chapter_id": question_type_row[0]["chapter_id"],
                    "submit_answer": _normalize_submit_answer(question_type_row[0]["question_type"], line_row.get("submit_item")),
                    "is_correct": _legacy_is_correct(line_row.get("is_correct")),
                    "answer_sort": index,
                    "round_no": index,
                    "answered_at": _parse_datetime(line_row.get("create_time")),
                    "legacy_payload": _json_param(line_row),
                },
            )
            summary.answers_upserted += 1


def _sync_wrong_questions(
    target: Connection,
    source: Connection,
    summary: QuestionBankSyncSummary,
    legacy_student_map: dict[int, int],
    question_meta_map: dict[int, dict[str, Any]],
    chapter_map: dict[int, int],
) -> None:
    """Sync错题集和错题练习相关数据。"""
    rows = _fetchall(
        source,
        """
        SELECT id, user_id, chapter_id, practice_question_head_id, submit_item, error_num,
               statistics_id, create_time
        FROM practice_questions_errors
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    for row in rows:
        student_id = legacy_student_map.get(_safe_int(row.get("user_id")))
        question_meta = question_meta_map.get(_safe_int(row.get("practice_question_head_id")))
        question_id = question_meta["question_id"] if question_meta else None
        chapter_id = chapter_map.get(_safe_int(row.get("chapter_id")))
        if student_id is None or question_id is None or chapter_id is None:
            continue
        _upsert_wrong_question(
            target,
            {
                "student_id": student_id,
                "question_id": question_id,
                "chapter_id": chapter_id,
                "question_type": (question_meta["question_type"] if question_meta else "SINGLE"),
                "last_wrong_answer": _normalize_submit_answer(question_meta["question_type"] if question_meta else "SINGLE", row.get("submit_item")),
                "wrong_count": _safe_int(row.get("error_num"), 1),
                "round_no": _safe_int(row.get("practice_num"), 1),
                "legacy_id": _safe_int(row.get("id")),
                "legacy_statistics_id": _safe_int(row.get("statistics_id")),
                "legacy_payload": _json_param(row),
                "last_wrong_at": _parse_datetime(row.get("create_time")),
                "status": "ACTIVE",
            },
        )
        summary.wrong_questions_upserted += 1


def _sync_migration_errors(target: Connection, summary: QuestionBankSyncSummary) -> None:
    """Persist collected sync errors into the target database."""
    if not summary.errors:
        return
    for item in summary.errors:
        existing = _scalar(
            target,
            """
            SELECT id
            FROM legacy_practice_migration_errors
            WHERE legacy_table = :legacy_table
              AND legacy_id IS NOT DISTINCT FROM :legacy_id
              AND error_code = :error_code
              AND status = 'PENDING'
            LIMIT 1
            """,
            item,
        )
        payload = {
            **item,
            "status": "PENDING",
            "created_by": DEFAULT_OPERATOR_ID,
            "updated_by": DEFAULT_OPERATOR_ID,
        }
        if existing is None:
            sql_payload = {
                "legacy_table": item["legacy_table"],
                "legacy_id": item["legacy_id"],
                "error_code": item["error_code"],
                "error_message": item["error_message"],
                "payload": _json_param(item["payload"]),
                "status": "PENDING",
                "created_by": DEFAULT_OPERATOR_ID,
                "updated_by": DEFAULT_OPERATOR_ID,
            }
            target.execute(
                text(
                    """
                    INSERT INTO legacy_practice_migration_errors (
                        legacy_table, legacy_id, error_code, error_message, legacy_student_id,
                        student_id, legacy_question_id, question_id, legacy_payload, status,
                        created_by, updated_by
                    )
                    VALUES (
                        :legacy_table, :legacy_id, :error_code, :error_message, NULL, NULL, NULL, NULL,
                    :payload, :status, :created_by, :updated_by
                    )
                    """
                ),
                sql_payload,
            )
        else:
            sql_payload = {
                "id": existing,
                "error_message": item["error_message"],
                "payload": _json_param(item["payload"]),
                "status": "PENDING",
                "updated_by": DEFAULT_OPERATOR_ID,
            }
            target.execute(
                text(
                    """
                    UPDATE legacy_practice_migration_errors
                    SET error_message = :error_message,
                        legacy_payload = :payload,
                        status = :status,
                        updated_by = :updated_by
                    WHERE id = :id
                    """
                ),
                sql_payload,
            )
        summary.migration_errors_upserted += 1


def _table_has_column(connection: Connection, table_name: str, column_name: str) -> bool:
    """Return whether one target table has a given column."""
    row = connection.execute(
        text(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = :table_name
              AND column_name = :column_name
            LIMIT 1
            """
        ),
        {"table_name": table_name, "column_name": column_name},
    ).first()
    return row is not None
