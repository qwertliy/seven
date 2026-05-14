from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.student_migrator import _student_source_url


SUBJECTS = {
    "THEORY": {"name": "理论", "legacy_type": 1},
    "PRACTICE": {"name": "实操", "legacy_type": 2},
}
PASS_STATUS_MAP = {0: "FAILED", 1: "PASSED", 2: "UNKNOWN"}
FAILED_STATUSES = {"FAILED", "ABSENT"}


@dataclass
class ExamSyncSummary:
    """Counters for legacy exam synchronization."""

    source_total: int = 0
    matched_orders: int = 0
    unmatched_legacy_students: int = 0
    score_rows_upserted: int = 0
    arrangement_rows_upserted: int = 0
    skipped_non_fire: int = 0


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


def _safe_float(value: object | None) -> float | None:
    """Convert a nullable scalar into float."""
    if value is None or value == "":
        return None


def _has_real_score(payload: dict[str, Any]) -> bool:
    """Return whether one payload carries an actual score, exam time, or final status."""
    return bool(
        payload.get("exam_time") is not None
        or payload.get("score") is not None
        or payload.get("pass_status") != "UNKNOWN"
    )
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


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
    if not value:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        return parsed if isinstance(parsed, list) else []
    return []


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


def sync_legacy_exams() -> ExamSyncSummary:
    """Sync jh-oa.exams rows into education exam arrangements and scores."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = ExamSyncSummary()
    with source_engine.connect() as source, target_engine.begin() as target:
        _ensure_exam_sync_columns(target)
        rows = _fetchall(source, "SELECT * FROM exams WHERE deleted_at IS NULL ORDER BY id")
        summary.source_total = len(rows)
        for row in rows:
            order = _find_exam_order(target, _safe_int(row.get("student_id")))
            if order is None:
                summary.unmatched_legacy_students += 1
                continue
            if not _is_fire_operator(order):
                summary.skipped_non_fire += 1
                continue
            summary.matched_orders += 1
            subject_map = _subject_map(target, order["work_type_id"])
            summary.arrangement_rows_upserted += _sync_exam_arrangements(target, order, row, subject_map)
            summary.score_rows_upserted += _sync_exam_scores(target, order, row, subject_map)
            _refresh_order_after_scores(target, order["order_id"])
    return summary


def _ensure_exam_sync_columns(connection: Connection) -> None:
    """Validate target schema required by legacy exam sync."""
    required_columns = {
        "education_exam_scores": {
            "order_id",
            "payment_no",
            "attempt_no",
            "exam_time_period",
            "makeup_type",
            "legacy_exam_id",
            "legacy_student_id",
            "round_no",
            "subject_type",
        },
        "education_exam_arrangements": {"order_id", "student_id", "subject_type"},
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


def _sync_exam_arrangements(connection: Connection, order: dict[str, Any], row: dict[str, Any], subject_map: dict[str, dict[str, Any]]) -> int:
    """Upsert current exam arrangements from legacy exam time fields."""
    count = 0
    for code, config in SUBJECTS.items():
        source_prefix = "theory" if code == "THEORY" else "learn"
        exam_time = _parse_date(row.get(f"zx_{source_prefix}_time") or row.get(f"{source_prefix}_time"))
        if exam_time is None:
            continue
        subject = subject_map.get(code)
        payload = {
            "order_id": order["order_id"],
            "student_id": order["student_id"],
            "rule_subject_id": subject.get("id") if subject else None,
            "subject_type": subject.get("subject_code") if subject else code,
            "subject_name": subject.get("subject_name") if subject else config["name"],
            "admission_exam_time": exam_time,
            "remark": _clean_text(row.get(f"zx_{source_prefix}_time_quan") or row.get(f"{source_prefix}_time_quan")),
        }
        existing_id = connection.execute(
            text(
                """
                SELECT id FROM education_exam_arrangements
                WHERE order_id = :order_id AND subject_type = :subject_type
                LIMIT 1
                """
            ),
            payload,
        ).scalar_one_or_none()
        if existing_id is None:
            connection.execute(
                text(
                    """
                    INSERT INTO education_exam_arrangements (
                        order_id, student_id, rule_subject_id, subject_type, subject_name,
                        admission_exam_time, time_mismatch, created_by, updated_by, remark
                    )
                    VALUES (
                        :order_id, :student_id, :rule_subject_id, :subject_type, :subject_name,
                        :admission_exam_time, FALSE, 1, 1, :remark
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = existing_id
            connection.execute(
                text(
                    """
                    UPDATE education_exam_arrangements
                    SET rule_subject_id = :rule_subject_id,
                        subject_name = :subject_name,
                        admission_exam_time = :admission_exam_time,
                        updated_by = 1,
                        updated_at = NOW(),
                        remark = :remark
                    WHERE id = :id
                    """
                ),
                payload,
            )
        count += 1
    return count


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
    return _scalar(
        connection,
        """
        SELECT COALESCE(free_makeup_count, 0)
        FROM education_exam_rules
        WHERE work_type_id = :work_type_id AND status = 'ACTIVE' AND is_deleted = FALSE
        LIMIT 1
        """,
        {"work_type_id": work_type_id},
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
        return previous_attempt[0].get("attempt_no", 1) > 1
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
    for group_index, legacy_attempt_index in enumerate(sorted(grouped)):
        attempt_payloads = sorted(grouped[legacy_attempt_index], key=lambda item: (item["subject_type"], item["subject_name"]))
        if group_index == 0:
            makeup_type = "NORMAL"
        else:
            if _should_start_new_round(previous_attempt, attempt_payloads):
                current_round_no += 1
                current_payment_no += 1
                current_attempt_no = 1
            else:
                current_attempt_no += 1
            makeup_type = _attempt_makeup_type(previous_attempt, attempt_payloads)
        for payload in attempt_payloads:
            payload["round_no"] = current_round_no
            payload["payment_no"] = current_payment_no
            payload["attempt_no"] = current_attempt_no
            payload["makeup_type"] = makeup_type
            assigned.append(payload)
        if not _is_unknown_attempt(attempt_payloads):
            previous_attempt = attempt_payloads
    return assigned


def _sync_exam_scores(connection: Connection, order: dict[str, Any], row: dict[str, Any], subject_map: dict[str, dict[str, Any]]) -> int:
    """Upsert normal and makeup exam scores."""
    legacy_payloads = [
        _normal_subject_score("THEORY", row, order, subject_map),
        _normal_subject_score("PRACTICE", row, order, subject_map),
        *_makeup_score_payloads(row, order, subject_map),
    ]
    payloads = _assign_batches(legacy_payloads, _free_makeup_count(connection, order.get("work_type_id")))
    count = 0
    for payload in payloads:
        if not _has_real_score(payload):
            continue
        connection.execute(
            text(
                """
                INSERT INTO education_exam_scores (
                    order_id, student_id, round_no, payment_no, attempt_no,
                    rule_subject_id, subject_type, subject_name, score, pass_status,
                    exam_time, exam_time_period, makeup_type, legacy_exam_id, legacy_student_id,
                    synced_at, raw_snapshot, created_by, updated_by
                )
                VALUES (
                    :order_id, :student_id, :round_no, :payment_no, :attempt_no,
                    :rule_subject_id, :subject_type, :subject_name, :score, :pass_status,
                    :exam_time, :exam_time_period, :makeup_type, :legacy_exam_id, :legacy_student_id,
                    NOW(), CAST(:raw_snapshot AS JSONB), 1, 1
                )
                ON CONFLICT (legacy_exam_id, order_id, round_no, attempt_no, subject_type)
                DO UPDATE SET
                    order_id = EXCLUDED.order_id,
                    student_id = EXCLUDED.student_id,
                    round_no = EXCLUDED.round_no,
                    payment_no = EXCLUDED.payment_no,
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
        count += 1
    return count


def _refresh_order_after_scores(connection: Connection, order_id: int) -> None:
    """Update related order sync marker from synced scores."""
    connection.execute(
        text(
            """
            UPDATE c_orders
            SET exam_status = 'SYNCED', updated_at = NOW(), updated_by = 1
            WHERE id = :order_id
            """
        ),
        {"order_id": order_id},
    )
