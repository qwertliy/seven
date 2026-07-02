from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.class_product_migrator import legacy_class_product_map
from app.reconciliation.progress import ProgressReporter, sync_stage


ENROLLMENT_STATUS_MAP = {
    1: "REVIEWING",
    2: "REJECTED",
    3: "REVIEWING",
    4: "REJECTED",
    5: "APPROVED",
    6: "WITHDRAWN",
    7: "DRAFT",
    8: "REVIEWING",
    9: "REJECTED",
    10: "REVIEWING",
    11: "REJECTED",
}

STUDENT_ORDER_TYPE_MAP = {
    1: "INTENTION",
    2: "FORMAL",
    3: "JOINT_CLASS",
    4: "AGENT_SIGNUP",
    5: "OTHER",
}

PAYMENT_STATUS_MAP = {
    0: "UNPAID",
    1: "PAID",
    2: "AUXILIARY",
    3: "PARTIAL_PAID",
}

EXAM_STATUS_MAP = {
    "0": "WAIT_EXAM",
    "1": "WAIT_EXAM",
    "2": "FAILED",
    "3": "PARTIAL_FAILED",
    "4": "PASSED",
    "5": "PASSED",
    "6": "PASSED",
}

CERTIFICATE_STATE_MAP = {
    "5": "WAIT_CERTIFICATE",
    "6": "WAIT_CERTIFICATE",
}

EXAM_NEXT_ACTION_MAP = {
    "WAIT_EXAM": "WAIT_RESULT",
    "PARTIAL_FAILED": "MAKEUP",
    "FAILED": "FREE_RETAKE",
    "PASSED": "NONE",
}

LEGACY_FILE_BASE_URL = "https://hl.hlxfjy.cn"
LEGACY_ORDER_DEFAULT_SITE_NAME = "重庆奥体中心"

LEGACY_MATERIAL_FIELD_CONFIGS = [
    {"code": "data_card_front", "name": "身份证正面", "type": "IMAGE", "sort": 10},
    {"code": "data_card_verso", "name": "身份证反面", "type": "IMAGE", "sort": 20},
    {"code": "data_edu_file", "name": "学历证明", "type": "FILE", "sort": 30},
    {"code": "data_work_file", "name": "工作证明", "type": "FILE", "sort": 40},
    {"code": "data_exam_file", "name": "鉴定考试承诺书", "type": "FILE", "sort": 50},
]

MATERIAL_FIELDS = [
    "data_photo",
    "data_card_front",
    "data_card_verso",
    "data_edu_file",
    "data_work_file",
    "data_exam_file",
    "send_data",
    "all_data",
    "get_card_file",
]

LEGACY_STUDENT_DB = "jh-oa"
LEGACY_STUDENT_ORDER_PREFIX = "DD"
LEGACY_STUDENT_NO_PREFIX = "STULEG"
_LEGACY_NAME_PREFIX_RE = re.compile(r"^[A-Za-zＡ-Ｚａ-ｚ][\s._-]*(?=[\u4e00-\u9fff]{2,}$)")

LEGACY_PAYLOAD_FIELDS = [
    "id",
    "student_num",
    "status",
    "user_status",
    "source_user_id",
    "source_class_id",
    "source_details_class_id",
    "ditch_class_id",
    "source_details",
    "word_class_id",
    "card_level_class_id",
    "word_direction_class_id",
    "class_class_id",
    "standard_class_id",
    "training_cost_money",
    "receivable_money",
    "uncollected_money",
    "is_pay",
    "pay_time",
    "pay_is_come",
    "is_invoice",
    "is_make_invoice",
    "invoice_company",
    "invoice_remark",
    "invoice_type",
    "invoice_time",
    "refund_status",
    "cancel_refund_status",
    "is_refund",
    "textual_state",
    "certificate_number",
    "apply_time",
    "apply_code",
    "apply_password",
    "teaching_class_id",
    "teacher_id",
    "user_id",
    "add_user_id",
    "remark",
]


@dataclass
class StudentMigrationSummary:
    """Summary counters and warnings for the student/order migration."""

    source_total: int = 0
    source_not_deleted: int = 0
    source_distinct_phones: int = 0
    students_upserted: int = 0
    orders_upserted: int = 0
    customers_upserted: int = 0
    matched_products: int = 0
    unmatched_products: dict[int, list[int]] = field(default_factory=dict)
    matched_source_owners: int = 0
    unmatched_source_owners: list[dict[str, Any]] = field(default_factory=list)
    matched_owners: int = 0
    unmatched_owners: list[dict[str, Any]] = field(default_factory=list)
    matched_teachers: int = 0
    unmatched_teachers: list[dict[str, Any]] = field(default_factory=list)
    enrollment_status_counts: dict[str, int] = field(default_factory=dict)
    payment_status_counts: dict[str, int] = field(default_factory=dict)
    refund_status_counts: dict[str, int] = field(default_factory=dict)
    existing_orders_linked: int = 0
    sample_mappings: list[dict[str, Any]] = field(default_factory=list)


def _statement(query: str):
    """Build a SQL text statement with optional expanding params."""
    statement = text(query)
    for param_name in ["ids", "phones"]:
        if f":{param_name}" in query:
            statement = statement.bindparams(bindparam(param_name, expanding=True))
    return statement


def _fetchall(connection: Connection, query: str, params: dict | None = None) -> list[dict]:
    """Return query rows as dictionaries."""
    return [dict(row) for row in connection.execute(_statement(query), params or {}).mappings().all()]


def _scalar(connection: Connection, query: str, params: dict | None = None) -> int:
    """Return one integer scalar result."""
    return int(connection.execute(_statement(query), params or {}).scalar_one() or 0)


def _normalize_phone(value: str | None) -> str:
    """Normalize phone into a stable student account key."""
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return digits or str(value or "").strip()


def _normalize_identity_no(value: object | None) -> str | None:
    """Normalize a legacy ID card number for grouping students."""
    text_value = re.sub(r"\s+", "", str(value or "")).upper()
    if not text_value or text_value in {"0", "无", "NULL", "NONE"}:
        return None
    if re.fullmatch(r"\d{17}[\dX]|\d{15}", text_value):
        return text_value
    return None


def _clean_legacy_student_name(value: object | None) -> str | None:
    """Remove legacy order letters such as A/B from Chinese student names."""
    text_value = _clean_text(value)
    if not text_value:
        return None
    return _LEGACY_NAME_PREFIX_RE.sub("", text_value).strip() or text_value


def _legacy_student_no(legacy_student_id: int) -> str:
    """Build a unique student number from the legacy primary student id."""
    return f"{LEGACY_STUDENT_NO_PREFIX}{int(legacy_student_id):08d}"


def _special_student_phone(identity_no: str | None) -> str | None:
    """Build an 11-digit placeholder phone for same-phone different-ID legacy students."""
    if not identity_no:
        return None
    digits = "".join(ch for ch in identity_no if ch.isdigit())
    if len(digits) < 10:
        return None
    return f"2{digits[-10:]}"


def _fallback_student_phone(legacy_student_id: int) -> str:
    """Build an 11-digit fallback phone for records without usable phone or ID card."""
    return f"2{int(legacy_student_id) % 10_000_000_000:010d}"


def _target_reserved_student_phones(target: Connection) -> set[str]:
    """Return active non-legacy student phones that migrated students must not overwrite."""
    return {
        _normalize_phone(row["phone"])
        for row in _fetchall(
            target,
            """
            SELECT phone
            FROM students
            WHERE phone IS NOT NULL
              AND phone <> ''
              AND is_deleted = FALSE
              AND (source_type IS NULL OR source_type <> 'legacy_student')
            """,
        )
        if _normalize_phone(row.get("phone"))
    }


def _legacy_student_groups(
    rows: list[dict[str, Any]],
    *,
    reserved_phones: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Group legacy student-order rows into target student identities."""
    raw_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        identity_no = _normalize_identity_no(row.get("identity_num"))
        phone = _normalize_phone(row.get("phone_number"))
        if identity_no:
            group_key = f"ID:{identity_no}"
        elif phone:
            group_key = f"PHONE:{phone}"
        else:
            group_key = f"LEGACY:{row['id']}"
        raw_groups[group_key].append(row)

    groups: list[dict[str, Any]] = []
    for group_key, group_rows in raw_groups.items():
        latest = _latest_row(group_rows)
        first = _first_row(group_rows)
        identity_no = group_key[3:] if group_key.startswith("ID:") else _most_common_identity(group_rows)
        original_phone = _most_common_phone(group_rows) or _normalize_phone(latest.get("phone_number"))
        groups.append(
            {
                "group_key": group_key,
                "rows": group_rows,
                "first": first,
                "latest": latest,
                "identity_no": identity_no,
                "original_phone": original_phone,
                "phone": original_phone,
                "phone_rewritten": False,
            }
        )

    groups.sort(key=lambda item: (_dt_text(item["first"].get("created_at")) or "", int(item["first"]["id"])))
    used_phones = set(reserved_phones or set())
    for group in groups:
        phone = group["phone"]
        identity_no = group["identity_no"]
        if not phone:
            phone = _special_student_phone(identity_no) or _fallback_student_phone(int(group["latest"]["id"]))
            group["phone_rewritten"] = True
        elif phone in used_phones:
            special_phone = _special_student_phone(identity_no)
            if not special_phone:
                special_phone = _fallback_student_phone(int(group["latest"]["id"]))
            if special_phone in used_phones:
                raise ValueError(
                    f"legacy student phone conflict cannot be resolved: phone={phone}, "
                    f"identity={identity_no or '-'}, legacy_student_id={group['latest']['id']}"
                )
            phone = special_phone
            group["phone_rewritten"] = True
        group["phone"] = phone
        used_phones.add(phone)
    return groups


def _most_common_identity(rows: list[dict[str, Any]]) -> str | None:
    """Return the most frequent valid ID card number in one group."""
    counter = Counter(_normalize_identity_no(row.get("identity_num")) for row in rows)
    counter.pop(None, None)
    return counter.most_common(1)[0][0] if counter else None


def _most_common_phone(rows: list[dict[str, Any]]) -> str | None:
    """Return the most frequent normalized phone in one group."""
    counter = Counter(_normalize_phone(row.get("phone_number")) for row in rows)
    counter.pop("", None)
    return counter.most_common(1)[0][0] if counter else None


def _clean_text(value: object | None) -> str | None:
    """Trim one nullable text value."""
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


def _json_safe(value: Any) -> Any:
    """Convert database and JSON values into PostgreSQL JSON-safe values."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="ignore")
    return value


def _json_dumps(value: Any) -> str:
    """Serialize a value into JSON text for JSONB parameters."""
    return json.dumps(value, ensure_ascii=False, default=str)


def _dt_text(value: object | None) -> str | None:
    """Convert a datetime-like value into text."""
    if value is None:
        return None
    return str(value)


def _amount(value: object | None) -> Decimal:
    """Convert a nullable numeric source value into Decimal."""
    if value is None:
        return Decimal("0")
    return Decimal(str(value))


def _safe_float(value: object | None) -> float | None:
    """Convert a nullable scalar into float."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _gender(value: object | None) -> str:
    """Map old sex values into normalized gender codes."""
    if value == 1 or str(value) == "1":
        return "1"
    if value == 2 or str(value) == "2":
        return "2"
    return "0"


def _refund_status(row: dict[str, Any]) -> str:
    """Map legacy refund fields into a normalized refund status."""
    if row.get("is_refund") == 1:
        if row.get("refund_status") in {1, 2, 3, 4, 5, 6}:
            return "REFUNDING"
        return "REFUNDED"
    return "NONE"


def _certificate_status(exam_status: str, row: dict[str, Any]) -> str:
    """Derive certificate status from exam and certificate fields."""
    legacy_certificate_status = CERTIFICATE_STATE_MAP.get(str(row.get("textual_state") or "0"))
    if legacy_certificate_status:
        return legacy_certificate_status
    if exam_status == "PASSED":
        return "WAIT_CERTIFICATE"
    return "NONE"


def _order_status(enrollment_status: str, payment_status: str, refund_status: str) -> str:
    """Derive unified order status for a migrated student order."""
    if payment_status == "FREE_SERVICE":
        return "FREE_SERVICE"
    if refund_status in {"REFUNDED", "REFUNDING"}:
        return refund_status
    if enrollment_status == "REJECTED":
        return "REJECTED"
    if enrollment_status == "WITHDRAWN":
        return "CANCELED"
    if enrollment_status == "DRAFT":
        return "DRAFT"
    if payment_status == "PAID":
        return "PAID"
    if payment_status == "PARTIAL_PAID":
        return "PARTIAL_PAID"
    return "PENDING_PAY"


def _student_order_payment_amounts(row: dict[str, Any]) -> tuple[Decimal, Decimal, Decimal, str]:
    """Derive student-order amount fields and payment status from one legacy row."""
    amount_source = row.get("receivable_money")
    if amount_source is None:
        amount_source = row.get("training_cost_money")
    amount = _amount(amount_source)
    unpaid_amount = _amount(row.get("uncollected_money"))
    if amount <= Decimal("0"):
        return Decimal("0"), Decimal("0"), Decimal("0"), "FREE_SERVICE"
    payment_status = PAYMENT_STATUS_MAP.get(row.get("is_pay"), "UNPAID")
    paid_amount = max(amount - unpaid_amount, Decimal("0")) if payment_status != "UNPAID" else Decimal("0")
    return amount, unpaid_amount, paid_amount, payment_status


def _student_status(rows: list[dict[str, Any]]) -> str:
    """Aggregate old order rows into one student master status."""
    derived = []
    for row in rows:
        enrollment_status = ENROLLMENT_STATUS_MAP.get(row.get("status"), "UNKNOWN")
        refund_status = _refund_status(row)
        exam_status = EXAM_STATUS_MAP.get(str(row.get("textual_state") or "0"), "UNKNOWN")
        derived.append((enrollment_status, refund_status, exam_status))
    if derived and all(refund_status in {"REFUNDED", "REFUNDING"} for _, refund_status, _ in derived):
        return "REFUNDED"
    if any(enrollment == "APPROVED" and refund_status == "NONE" and exam_status != "PASSED" for enrollment, refund_status, exam_status in derived):
        return "ACTIVE"
    if any(exam_status == "PASSED" for _, _, exam_status in derived):
        return "COMPLETED"
    return "PENDING"


def _latest_row(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the latest legacy row using created time then id."""
    return max(rows, key=lambda item: (_dt_text(item.get("created_at")) or "", int(item["id"])))


def _first_row(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the earliest legacy row using created time then id."""
    return min(rows, key=lambda item: (_dt_text(item.get("created_at")) or "", int(item["id"])))


def _most_common_non_empty(rows: list[dict[str, Any]], field_name: str) -> str | None:
    """Return the most frequent non-empty text value for one field."""
    counter = Counter(_clean_text(row.get(field_name)) for row in rows)
    counter.pop(None, None)
    return counter.most_common(1)[0][0] if counter else None


def _source_owner_map(source: Connection, target: Connection) -> dict[int, int]:
    """Return old source_user_id to new unified_users.id via username matching."""
    old_users = _fetchall(
        source,
        """
        SELECT id, username
        FROM users
        WHERE username IS NOT NULL AND username <> '' AND deleted_at IS NULL
        """,
    )
    usernames = sorted({row["username"] for row in old_users if row.get("username")})
    if not usernames:
        return {}
    new_users = {
        row["username"]: row["id"]
        for row in _fetchall(
            target,
            """
            SELECT id, username
            FROM unified_users
            WHERE username IN :ids AND is_deleted = FALSE
            """,
            {"ids": usernames},
        )
    }
    return {
        int(row["id"]): int(new_users[row["username"]])
        for row in old_users
        if row.get("username") in new_users
    }


def _legacy_user_name_map(source: Connection) -> dict[int, str]:
    """Return old jh-oa user display names keyed by legacy user id."""
    return {
        int(row["id"]): row["name"]
        for row in _fetchall(
            source,
            """
            SELECT id, name
            FROM users
            WHERE name IS NOT NULL AND name <> '' AND deleted_at IS NULL
            """,
        )
        if _clean_text(row.get("name"))
    }


def _legacy_user_real_name_map(source: Connection, target: Connection) -> tuple[dict[int, int], dict[int, str]]:
    """Return old jh-oa user id to new unified_users.id by matching display names."""
    old_user_names = _legacy_user_name_map(source)
    names = sorted({_clean_text(name) for name in old_user_names.values() if _clean_text(name)})
    if not names:
        return {}, old_user_names
    new_users = {
        row["real_name"]: row["id"]
        for row in _fetchall(
            target,
            """
            SELECT MIN(id) AS id, BTRIM(real_name) AS real_name
            FROM unified_users
            WHERE BTRIM(real_name) IN :ids AND is_deleted = FALSE
            GROUP BY BTRIM(real_name)
            """,
            {"ids": names},
        )
    }
    return {
        legacy_user_id: int(new_users[name])
        for legacy_user_id, raw_name in old_user_names.items()
        if (name := _clean_text(raw_name)) in new_users
    }, old_user_names


def _standard_class_map(source: Connection) -> dict[int, str]:
    """Return old education level names keyed by standard_class id."""
    return {
        int(row["id"]): row["name"]
        for row in _fetchall(
            source,
            """
            SELECT id, name
            FROM standard_class
            WHERE name IS NOT NULL AND name <> '' AND deleted_at IS NULL
            """,
        )
        if _clean_text(row.get("name"))
    }


def _legacy_education_level(row: dict[str, Any], standard_class_map: dict[int, str]) -> str | None:
    """Map one legacy standard_class_id into the education level display name."""
    value = row.get("standard_class_id")
    if value is None:
        return None
    value_text = str(value).strip()
    if not value_text.isdigit():
        return None
    return _clean_text(standard_class_map.get(int(value_text)))


def _product_map(target: Connection) -> dict[int, dict[str, Any]]:
    """Return course products keyed by old class id from the class-product migration plan."""
    return legacy_class_product_map(target)


def _customer_map(target: Connection) -> dict[str, int]:
    """Return existing customer ids keyed by normalized phone."""
    rows = _fetchall(
        target,
        """
        SELECT id, phone
        FROM customers
        WHERE phone IS NOT NULL AND phone <> '' AND is_deleted = FALSE
        """,
    )
    return {_normalize_phone(row["phone"]): int(row["id"]) for row in rows if _normalize_phone(row["phone"])}


def get_student_source_counts(min_legacy_student_id: int | None = None) -> StudentMigrationSummary:
    """Return source summary counters for the legacy student table."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    filter_sql = "WHERE id >= :min_id" if min_legacy_student_id is not None else ""
    active_filter_sql = (
        "WHERE deleted_at IS NULL AND id >= :min_id"
        if min_legacy_student_id is not None
        else "WHERE deleted_at IS NULL"
    )
    phone_filter_sql = (
        "WHERE deleted_at IS NULL AND id >= :min_id AND phone_number IS NOT NULL AND phone_number <> ''"
        if min_legacy_student_id is not None
        else "WHERE deleted_at IS NULL AND phone_number IS NOT NULL AND phone_number <> ''"
    )
    params = {"min_id": min_legacy_student_id} if min_legacy_student_id is not None else None
    with source_engine.connect() as source:
        return StudentMigrationSummary(
            source_total=_scalar(source, f"SELECT COUNT(*) FROM students {filter_sql}", params),
            source_not_deleted=_scalar(source, f"SELECT COUNT(*) FROM students {active_filter_sql}", params),
            source_distinct_phones=_scalar(
                source,
                f"""
                SELECT COUNT(DISTINCT phone_number)
                FROM students
                {phone_filter_sql}
                """,
                params,
            ),
        )


def sync_students_and_orders(min_legacy_student_id: int | None = None) -> StudentMigrationSummary:
    """Sync old student rows into normalized students and unified c_orders."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = StudentMigrationSummary()
    with source_engine.connect() as source, target_engine.begin() as target:
        with sync_stage("student schema/material setup"):
            _ensure_student_columns(target)
            legacy_material_field_ids = _ensure_legacy_material_fields(target)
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
            customer_map = _customer_map(target)
            student_groups = _legacy_student_groups(rows, reserved_phones=_target_reserved_student_phones(target))
            default_site_id, default_site_name = _legacy_order_default_site(target)
        order_sample: list[dict[str, Any]] = []
        affected_student_ids: set[int] = set()

        progress = ProgressReporter("students/orders", len(student_groups))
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
            student_id = _upsert_student(target, phone, group_rows, first, latest, source_owner_id, standard_class_map)
            affected_student_ids.add(student_id)
            summary.students_upserted += 1

            customer_id = customer_map.get(phone)
            if customer_id is None:
                customer_id = _upsert_student_customer(target, phone, latest, latest_owner_id)
                customer_map[phone] = customer_id
                summary.customers_upserted += 1
            else:
                _mark_student_customer_deal(target, customer_id)

            order_ids: list[int] = []
            for row in group_rows:
                source_owner_id = source_owner_map.get(row.get("source_user_id") or -1)
                owner_id = real_name_user_map.get(row.get("add_user_id") or -1)
                teacher_id = real_name_user_map.get(row.get("user_id") or -1)
                if source_owner_id is not None:
                    summary.matched_source_owners += 1
                elif row.get("source_user_id"):
                    summary.unmatched_source_owners.append(
                        {"sourceUserId": row.get("source_user_id"), "legacyStudentId": row["id"]}
                    )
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
                order_id, order_stats = _upsert_student_order(
                    target,
                    row,
                    student_id,
                    customer_id,
                    phone,
                    product,
                    owner_id,
                    source_owner_id,
                    teacher_id,
                    default_site_id,
                    default_site_name,
                )
                order_ids.append(order_id)
                _sync_legacy_student_materials(target, row, student_id, order_id, legacy_material_field_ids)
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
            _refresh_student_aggregate(target, student_id)
            if len(order_sample) < 10:
                order_sample.append({"phone": phone, "studentId": student_id, "orderIds": order_ids[:5]})
            progress.advance()
        progress.finish()

        with sync_stage("student legacy order link"):
            linked_student_ids, summary.existing_orders_linked = _link_legacy_orders_to_students(
                target,
                min_legacy_student_id=min_legacy_student_id,
            )
            affected_student_ids.update(linked_student_ids)
        with sync_stage("student aggregate refresh"):
            if min_legacy_student_id is None:
                _refresh_all_student_aggregates(target)
            else:
                _refresh_student_aggregates_for_ids(target, affected_student_ids)
        summary.sample_mappings = order_sample

    return summary


def _student_source_url(source_url: str) -> str:
    """Force the student migration to read the jh-oa legacy database."""
    for database_name in ["/jh-sx?", "/hlxfjy_sx?", "/hlgzh?"]:
        if database_name in source_url:
            return source_url.replace(database_name, f"/{LEGACY_STUDENT_DB}?")
    return source_url


def _ensure_student_columns(connection: Connection) -> None:
    """Ensure schema exists when Alembic has not been applied by the caller yet."""
    connection.execute(
        text(
            """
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
            )
            """
        )
    )
    c_order_columns = {
        "student_id": "INTEGER",
        "legacy_student_id": "INTEGER",
        "legacy_student_num": "VARCHAR(64)",
        "legacy_class_id": "INTEGER",
        "certificate_id": "INTEGER",
        "certificate_name": "VARCHAR(200)",
        "enrollment_status": "VARCHAR(32)",
        "student_order_type": "VARCHAR(32)",
        "exam_status": "VARCHAR(32)",
        "exam_next_action": "VARCHAR(32)",
        "certificate_status": "VARCHAR(32)",
        "certificate_receiver_type": "VARCHAR(32)",
        "certificate_received_at": "VARCHAR(64)",
        "certificate_receive_file": "JSONB",
        "receivable_amount": "NUMERIC(18, 2)",
        "unpaid_amount": "NUMERIC(18, 2)",
        "paid_at": "VARCHAR(64)",
        "invoice_status": "VARCHAR(32)",
        "refund_status": "VARCHAR(32)",
        "source_owner_id": "INTEGER",
        "teacher_id": "INTEGER",
        "recruiter_id": "INTEGER",
        "teaching_class_id": "INTEGER",
        "apply_time": "VARCHAR(64)",
        "certificate_number": "VARCHAR(100)",
        "student_material_snapshot": "JSONB",
        "legacy_payload": "JSONB",
        "site_id": "INTEGER",
        "site_name_snapshot": "VARCHAR(128)",
    }
    for column_name, definition in c_order_columns.items():
        connection.execute(text(f"ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS {column_name} {definition}"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_students_student_status ON students (student_status)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_students_created_at ON students (created_at)"))
    connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_c_orders_legacy_student_id ON c_orders (legacy_student_id) WHERE legacy_student_id IS NOT NULL"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_c_orders_student_id ON c_orders (student_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_c_orders_legacy_class_id ON c_orders (legacy_class_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_c_orders_exam_next_action ON c_orders (exam_next_action)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_c_orders_site_id ON c_orders (site_id)"))


def _legacy_order_default_site(connection: Connection) -> tuple[int | None, str]:
    """Return an existing site used by legacy student order migration."""
    site_id = connection.execute(
        text(
            """
            SELECT id
            FROM education_sites
            WHERE is_deleted = FALSE
            ORDER BY CASE WHEN site_name = :site_name THEN 0 ELSE 1 END, is_default DESC, sort ASC, id ASC
            LIMIT 1
            """
        ),
        {"site_name": LEGACY_ORDER_DEFAULT_SITE_NAME},
    ).scalar_one_or_none()
    return int(site_id) if site_id is not None else None, LEGACY_ORDER_DEFAULT_SITE_NAME


def _ensure_legacy_material_fields(connection: Connection) -> dict[str, int]:
    """Ensure legacy fire-operator material field definitions and template links exist."""
    field_ids: dict[str, int] = {}
    for config in LEGACY_MATERIAL_FIELD_CONFIGS:
        payload = {
            "field_code": config["code"],
            "field_name": config["name"],
            "field_type": config["type"],
            "sort": config["sort"],
        }
        existing_id = connection.execute(
            text(
                """
                SELECT id
                FROM student_material_fields
                WHERE field_code = :field_code AND is_deleted = FALSE
                LIMIT 1
                """
            ),
            payload,
        ).scalar_one_or_none()
        if existing_id is None:
            field_id = int(
                connection.execute(
                    text(
                        """
                        INSERT INTO student_material_fields (
                            field_code, field_name, field_type, value_source, is_sensitive,
                            is_file, status, is_deleted, created_by, updated_by, remark
                        )
                        VALUES (
                            :field_code, :field_name, :field_type, 'MATERIAL', TRUE,
                            TRUE, 'ACTIVE', FALSE, 1, 1, '旧系统报名资料字段迁移自动创建'
                        )
                        RETURNING id
                        """
                    ),
                    payload,
                ).scalar_one()
            )
        else:
            field_id = int(existing_id)
            connection.execute(
                text(
                    """
                    UPDATE student_material_fields
                    SET field_name = :field_name,
                        field_type = :field_type,
                        value_source = 'MATERIAL',
                        is_sensitive = TRUE,
                        is_file = TRUE,
                        status = 'ACTIVE',
                        updated_by = 1,
                        updated_at = NOW()
                    WHERE id = :field_id
                    """
                ),
                {**payload, "field_id": field_id},
            )
        field_ids[config["code"]] = field_id
    fire_templates = _fetchall(
        connection,
        """
        SELECT wmt.id AS template_id
        FROM work_material_templates wmt
        JOIN work_types wt ON wt.id = wmt.work_type_id AND wt.is_deleted = FALSE
        WHERE wmt.is_deleted = FALSE
          AND wmt.status = 'ACTIVE'
          AND wt.name IN ('消防设施操作员', '消防设施操作员证', '消操')
        """,
    )
    for template in fire_templates:
        for config in LEGACY_MATERIAL_FIELD_CONFIGS:
            connection.execute(
                text(
                    """
                    INSERT INTO work_material_template_fields (
                        template_id, field_id, sort, is_required, allow_student_fill,
                        allow_admin_fill, need_review, include_in_official_submit,
                        created_by, updated_by, remark
                    )
                    VALUES (
                        :template_id, :field_id, :sort, TRUE, TRUE,
                        TRUE, TRUE, TRUE, 1, 1, '旧系统报名资料字段迁移自动挂载'
                    )
                    ON CONFLICT (template_id, field_id)
                    DO UPDATE SET
                        sort = EXCLUDED.sort,
                        is_required = TRUE,
                        allow_student_fill = TRUE,
                        allow_admin_fill = TRUE,
                        need_review = TRUE,
                        include_in_official_submit = TRUE,
                        updated_by = 1,
                        updated_at = NOW()
                    """
                ),
                {"template_id": int(template["template_id"]), "field_id": field_ids[config["code"]], "sort": config["sort"]},
            )
    return field_ids


def _upsert_student(
    target: Connection,
    phone: str,
    rows: list[dict[str, Any]],
    first: dict[str, Any],
    latest: dict[str, Any],
    source_owner_id: int | None,
    standard_class_map: dict[int, str],
) -> int:
    """Create or update one normalized student master record."""
    original_phone = _most_common_phone(rows)
    remark = _clean_text(latest.get("remark"))
    if original_phone and original_phone != phone:
        rewrite_remark = f"旧系统原手机号：{original_phone}；因同手机号不同身份证，迁移时自动改为特殊手机号。"
        remark = f"{rewrite_remark} {remark}" if remark else rewrite_remark
    payload = {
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
    existing_id = target.execute(text("SELECT id FROM students WHERE phone = :phone"), {"phone": phone}).scalar_one_or_none()
    if existing_id is None:
        return int(
            target.execute(
                text(
                    """
                    INSERT INTO students (
                        student_no, student_name, phone, id_card_no, gender, age,
                        education_level, region, company_name, company_post, contact_address,
                        student_status, first_enrolled_at, last_enrolled_at, order_count,
                        source_owner_id, source_type, source_detail, legacy_primary_student_id,
                        legacy_student_ids, is_deleted, created_by, updated_by, remark,
                        created_at, updated_at
                    )
                    VALUES (
                        :student_no, :student_name, :phone, :id_card_no, :gender, :age,
                        :education_level, :region, :company_name, :company_post, :contact_address,
                        :student_status, :first_enrolled_at, :last_enrolled_at, :order_count,
                        :source_owner_id, :source_type, :source_detail, :legacy_primary_student_id,
                        CAST(:legacy_student_ids AS JSONB), FALSE, 1, 1, :remark,
                        :created_at, :updated_at
                    )
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
        )
    payload["id"] = existing_id
    target.execute(
        text(
            """
            UPDATE students
            SET student_no = :student_no,
                student_name = :student_name,
                id_card_no = :id_card_no,
                gender = :gender,
                age = :age,
                education_level = :education_level,
                region = :region,
                company_name = :company_name,
                company_post = :company_post,
                contact_address = :contact_address,
                student_status = :student_status,
                first_enrolled_at = :first_enrolled_at,
                last_enrolled_at = :last_enrolled_at,
                order_count = :order_count,
                source_owner_id = :source_owner_id,
                source_type = :source_type,
                source_detail = :source_detail,
                legacy_primary_student_id = :legacy_primary_student_id,
                legacy_student_ids = CAST(:legacy_student_ids AS JSONB),
                is_deleted = FALSE,
                updated_by = 1,
                remark = :remark,
                updated_at = :updated_at
            WHERE id = :id
            """
        ),
        payload,
    )
    return int(existing_id)


def _upsert_student_customer(target: Connection, phone: str, row: dict[str, Any], owner_id: int | None) -> int:
    """Create a light customer row so unified orders keep the existing FK contract."""
    return int(
        target.execute(
            text(
                """
                INSERT INTO customers (
                    customer_name, owner_id, phone, sex, age, company_name, status,
                    source_code, is_deleted, created_by, updated_by, remark, created_at, updated_at
                )
                VALUES (
                    :customer_name, :owner_id, :phone, :sex, :age, :company_name, 'DEAL',
                    'legacy_student', FALSE, 1, 1, :remark, :created_at, :updated_at
                )
                RETURNING id
                """
            ),
            {
                "customer_name": _clean_legacy_student_name(row.get("name")) or f"学员{phone}",
                "owner_id": owner_id,
                "phone": phone,
                "sex": _gender(row.get("sex")),
                "age": row.get("age"),
                "company_name": _clean_text(row.get("company")),
                "remark": "由旧学员迁移自动创建的客户占位记录",
                "created_at": row.get("created_at"),
                "updated_at": row.get("updated_at") or row.get("created_at"),
            },
        ).scalar_one()
    )


def _mark_student_customer_deal(target: Connection, customer_id: int) -> None:
    """Mark a reused legacy student customer as already dealt."""
    target.execute(
        text(
            """
            UPDATE customers
            SET status = 'DEAL',
                updated_by = 1,
                updated_at = NOW()
            WHERE id = :customer_id
              AND is_deleted = FALSE
              AND status <> 'DEAL'
            """
        ),
        {"customer_id": customer_id},
    )


def _upsert_student_order(
    target: Connection,
    row: dict[str, Any],
    student_id: int,
    customer_id: int,
    migrated_phone: str,
    product: dict[str, Any] | None,
    owner_id: int | None,
    source_owner_id: int | None,
    teacher_id: int | None,
    site_id: int | None,
    site_name: str,
) -> tuple[int, dict[str, str]]:
    """Create or update one unified order from one legacy student row."""
    enrollment_status = ENROLLMENT_STATUS_MAP.get(row.get("status"), "UNKNOWN")
    student_order_type = STUDENT_ORDER_TYPE_MAP.get(row.get("user_status"), "OTHER")
    exam_status = EXAM_STATUS_MAP.get(str(row.get("textual_state") or "0"), "UNKNOWN")
    exam_next_action = EXAM_NEXT_ACTION_MAP.get(exam_status, "WAIT_RESULT")
    refund_status = _refund_status(row)
    certificate_status = _certificate_status(exam_status, row)
    amount, unpaid_amount, paid_amount, payment_status = _student_order_payment_amounts(row)
    payload = {
        "order_no": _legacy_student_order_no(row["id"]),
        "student_id": student_id,
        "customer_id": customer_id,
        "owner_id": owner_id,
        "source_owner_id": source_owner_id,
        "customer_name": _clean_legacy_student_name(row.get("name")) or _clean_text(row.get("phone_number")) or f"学员{row['id']}",
        "phone": migrated_phone,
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
        "site_id": site_id,
        "site_name_snapshot": site_name,
        "student_material_snapshot": _json_dumps(_material_snapshot(row)),
        "legacy_payload": _json_dumps(_legacy_payload(row)),
        "remark": _clean_text(row.get("remark")),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }
    existing_id = target.execute(
        text(
            """
            SELECT id
            FROM c_orders
            WHERE source_type = 'legacy_student' AND source_id = :source_id
            """
        ),
        {"source_id": row["id"]},
    ).scalar_one_or_none()
    if existing_id is None:
        order_id = target.execute(text(_INSERT_STUDENT_ORDER_SQL), payload).scalar_one()
    else:
        payload["id"] = existing_id
        target.execute(text(_UPDATE_STUDENT_ORDER_SQL), payload)
        order_id = existing_id
    return int(order_id), {
        "enrollmentStatus": enrollment_status,
        "paymentStatus": payment_status,
        "refundStatus": refund_status,
    }


def _material_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    """Build a material snapshot from old JSON/file fields."""
    return {field: _json_safe(row.get(field)) for field in MATERIAL_FIELDS if row.get(field) is not None}


def _legacy_json_items(value: Any) -> list[dict[str, Any]]:
    """Normalize one legacy JSON file field into object list."""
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


def _legacy_file_url(value: str) -> str:
    """Return a browser-accessible URL for one legacy uploaded file path."""
    if value.startswith(("http://", "https://")):
        return value
    if value.startswith("/"):
        return f"{LEGACY_FILE_BASE_URL}{value}"
    return f"{LEGACY_FILE_BASE_URL}/{value}"


def _legacy_material_files(value: Any) -> list[dict[str, Any]]:
    """Convert legacy material JSON into shared file asset objects."""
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
    return files


def _sync_legacy_student_materials(connection: Connection, row: dict[str, Any], student_id: int, order_id: int, field_ids: dict[str, int]) -> None:
    """Sync legacy student signup materials into normalized material submissions."""
    for config in LEGACY_MATERIAL_FIELD_CONFIGS:
        files = _legacy_material_files(row.get(config["code"]))
        if not files:
            continue
        payload = {
            "order_id": order_id,
            "student_id": student_id,
            "field_id": field_ids[config["code"]],
            "field_code": config["code"],
            "field_name": config["name"],
            "file_items": _json_dumps(files),
            "submitted_at": row.get("updated_at") or row.get("created_at"),
            "created_at": row.get("created_at"),
            "updated_at": row.get("updated_at") or row.get("created_at"),
        }
        connection.execute(
            text(
                """
                INSERT INTO student_material_submissions (
                    order_id, student_id, field_id, field_code, field_name,
                    value_text, value_json, file_items, review_status,
                    submitted_by, submitted_at, created_by, updated_by, remark,
                    created_at, updated_at
                )
                VALUES (
                    :order_id, :student_id, :field_id, :field_code, :field_name,
                    NULL, NULL, CAST(:file_items AS JSONB), 'APPROVED',
                    1, :submitted_at, 1, 1, '旧系统报名资料迁移',
                    :created_at, :updated_at
                )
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
                    updated_at = EXCLUDED.updated_at
                """
            ),
            payload,
        )


def _legacy_payload(row: dict[str, Any]) -> dict[str, Any]:
    """Build a compact legacy trace payload for future student material modules."""
    return {field: _json_safe(row.get(field)) for field in LEGACY_PAYLOAD_FIELDS if field in row}


def _refresh_student_aggregate(target: Connection, student_id: int) -> None:
    """Refresh latest order id and count after upserting all orders for one student."""
    target.execute(
        text(
            """
            UPDATE students s
            SET latest_order_id = latest.id,
                order_count = counts.order_count,
                owner_id = latest.owner_id,
                recruiter_id = latest.recruiter_id,
                source_owner_id = latest.source_owner_id,
                updated_at = NOW()
            FROM (
                SELECT id, owner_id, recruiter_id, source_owner_id
                FROM c_orders
                WHERE student_id = :student_id AND is_deleted = FALSE
                ORDER BY created_at DESC, id DESC
                LIMIT 1
            ) latest,
            (
                SELECT COUNT(*) AS order_count
                FROM c_orders
                WHERE student_id = :student_id AND is_deleted = FALSE
            ) counts
            WHERE s.id = :student_id
            """
        ),
        {"student_id": student_id},
    )


def _link_legacy_orders_to_students(
    target: Connection,
    *,
    min_legacy_student_id: int | None = None,
) -> tuple[set[int], int]:
    """Bind migrated legacy orders from all old systems to students by normalized phone."""
    legacy_filter = (
        "AND co.legacy_student_id >= :min_legacy_student_id"
        if min_legacy_student_id is not None
        else ""
    )
    params = {"min_legacy_student_id": min_legacy_student_id} if min_legacy_student_id is not None else {}
    result = target.execute(
        text(
            f"""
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
            SELECT student_id
            FROM updated
            """
        ),
        params,
    )
    rows = result.mappings().all()
    student_ids = {int(row["student_id"]) for row in rows if row["student_id"] is not None}
    return student_ids, len(rows)


def _refresh_student_aggregates_for_ids(target: Connection, student_ids: set[int]) -> None:
    """Refresh order aggregates only for affected students."""
    if not student_ids:
        return
    target.execute(
        _statement(
            """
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
                WHERE student_id IN :ids AND is_deleted = FALSE
                ORDER BY student_id, created_at DESC, id DESC
            ) latest
            JOIN (
                SELECT
                    student_id,
                    COUNT(*) AS order_count,
                    MIN(created_at) AS first_enrolled_at,
                    MAX(created_at) AS last_enrolled_at
                FROM c_orders
                WHERE student_id IN :ids AND is_deleted = FALSE
                GROUP BY student_id
            ) counts ON counts.student_id = latest.student_id
            WHERE s.id = latest.student_id
              AND s.is_deleted = FALSE
            """
        ),
        {"ids": sorted(student_ids)},
    )


def _refresh_all_student_aggregates(target: Connection) -> None:
    """Refresh order aggregates for every active student after cross-system order binding."""
    target.execute(
        text(
            """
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
              AND s.is_deleted = FALSE
            """
        )
    )


_INSERT_STUDENT_ORDER_SQL = """
INSERT INTO c_orders (
    order_no, customer_id, student_id, owner_id, source_owner_id,
    customer_name, phone, product_id, product_name, course_name,
    certificate_type, certificate_id, certificate_name,
    amount, paid_amount, payment_status, status, deposit_enabled, source_type, source_id,
    legacy_student_id, legacy_student_num, legacy_class_id, enrollment_status,
    student_order_type, exam_status, exam_next_action, certificate_status, receivable_amount,
    unpaid_amount, paid_at, invoice_status, refund_status, teacher_id,
    recruiter_id, teaching_class_id, apply_time, certificate_number,
    site_id, site_name_snapshot, student_material_snapshot, legacy_payload, is_deleted, created_by,
    updated_by, remark, created_at, updated_at
)
VALUES (
    :order_no, :customer_id, :student_id, :owner_id, :source_owner_id,
    :customer_name, :phone, :product_id, :product_name, :course_name,
    :certificate_type, :certificate_id, :certificate_name,
    :amount, :paid_amount, :payment_status, :status, FALSE, 'legacy_student', :source_id,
    :legacy_student_id, :legacy_student_num, :legacy_class_id, :enrollment_status,
    :student_order_type, :exam_status, :exam_next_action, :certificate_status, :receivable_amount,
    :unpaid_amount, :paid_at, :invoice_status, :refund_status, :teacher_id,
    :recruiter_id, :teaching_class_id, :apply_time, :certificate_number,
    :site_id, :site_name_snapshot,
    CAST(:student_material_snapshot AS JSONB), CAST(:legacy_payload AS JSONB), FALSE, 1,
    1, :remark, :created_at, :updated_at
)
RETURNING id
"""

_UPDATE_STUDENT_ORDER_SQL = """
UPDATE c_orders
SET order_no = :order_no,
    customer_id = :customer_id,
    student_id = :student_id,
    owner_id = :owner_id,
    source_owner_id = :source_owner_id,
    customer_name = :customer_name,
    phone = :phone,
    product_id = :product_id,
    product_name = :product_name,
    course_name = :course_name,
    certificate_type = :certificate_type,
    certificate_id = :certificate_id,
    certificate_name = :certificate_name,
    amount = :amount,
    paid_amount = :paid_amount,
    payment_status = :payment_status,
    status = :status,
    legacy_student_id = :legacy_student_id,
    legacy_student_num = :legacy_student_num,
    legacy_class_id = :legacy_class_id,
    enrollment_status = :enrollment_status,
    student_order_type = :student_order_type,
    exam_status = CASE
        WHEN EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = c_orders.id) THEN c_orders.exam_status
        ELSE :exam_status
    END,
    exam_next_action = CASE
        WHEN EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = c_orders.id) THEN c_orders.exam_next_action
        ELSE :exam_next_action
    END,
    certificate_status = CASE
        WHEN EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = c_orders.id) THEN c_orders.certificate_status
        ELSE :certificate_status
    END,
    receivable_amount = :receivable_amount,
    unpaid_amount = :unpaid_amount,
    paid_at = :paid_at,
    invoice_status = :invoice_status,
    refund_status = :refund_status,
    teacher_id = :teacher_id,
    recruiter_id = :recruiter_id,
    teaching_class_id = :teaching_class_id,
    apply_time = :apply_time,
    certificate_number = c_orders.certificate_number,
    site_id = :site_id,
    site_name_snapshot = :site_name_snapshot,
    student_material_snapshot = CAST(:student_material_snapshot AS JSONB),
    legacy_payload = CAST(:legacy_payload AS JSONB),
    is_deleted = FALSE,
    updated_by = 1,
    remark = :remark,
    updated_at = :updated_at
WHERE id = :id
"""


def _legacy_student_order_no(legacy_student_id: int) -> str:
    """Build a short fixed-length order number for legacy student orders."""
    return f"{LEGACY_STUDENT_ORDER_PREFIX}{int(legacy_student_id) % 1000000:06d}"
