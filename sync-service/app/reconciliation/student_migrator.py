from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings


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
    "0": "UNKNOWN",
    "1": "WAIT_EXAM",
    "2": "FAILED_BOTH",
    "3": "FAILED_PARTIAL",
    "4": "PASSED",
    "5": "WAIT_CERTIFICATE",
    "6": "CERTIFICATE_RECEIVED",
}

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

LEGACY_PAYLOAD_FIELDS = [
    "id",
    "student_num",
    "status",
    "user_status",
    "source_user_id",
    "source_class_id",
    "source_details_class_id",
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
    "card_people",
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


def _gender(value: object | None) -> str:
    """Map old sex values into normalized gender codes."""
    if value == 1 or str(value) == "1":
        return "MALE"
    if value == 2 or str(value) == "2":
        return "FEMALE"
    return "UNKNOWN"


def _refund_status(row: dict[str, Any]) -> str:
    """Map legacy refund fields into a normalized refund status."""
    if row.get("is_refund") == 1:
        if row.get("refund_status") in {1, 2, 3, 4, 5, 6}:
            return "REFUNDING"
        return "REFUNDED"
    return "NONE"


def _certificate_status(exam_status: str, row: dict[str, Any]) -> str:
    """Derive certificate status from exam and certificate fields."""
    if _clean_text(row.get("certificate_number")):
        return "CERTIFICATE_RECEIVED"
    if exam_status == "CERTIFICATE_RECEIVED":
        return "CERTIFICATE_RECEIVED"
    if exam_status == "WAIT_CERTIFICATE":
        return "WAIT_CERTIFICATE"
    if exam_status == "PASSED":
        return "WAIT_CERTIFICATE"
    return "NONE"


def _order_status(enrollment_status: str, payment_status: str, refund_status: str) -> str:
    """Derive unified order status for a migrated student order."""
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
    if any(enrollment == "APPROVED" and refund_status == "NONE" and exam_status != "CERTIFICATE_RECEIVED" for enrollment, refund_status, exam_status in derived):
        return "ACTIVE"
    if any(exam_status == "CERTIFICATE_RECEIVED" for _, _, exam_status in derived):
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


def _product_map(target: Connection) -> dict[int, dict[str, Any]]:
    """Return course products keyed by old class id parsed from product code."""
    rows = _fetchall(
        target,
        """
        SELECT cp.id, cp.product_code, cp.product_name, cp.certificate_id, c.certificate_name
        FROM course_products cp
        LEFT JOIN certificates c ON c.id = cp.certificate_id AND c.is_deleted = FALSE
        WHERE cp.product_code LIKE 'LEGACY_CLASS_%' AND cp.is_deleted = FALSE
        """,
    )
    result: dict[int, dict[str, Any]] = {}
    for row in rows:
        class_id_text = str(row["product_code"]).removeprefix("LEGACY_CLASS_")
        if class_id_text.isdigit():
            result[int(class_id_text)] = row
    return result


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


def get_student_source_counts() -> StudentMigrationSummary:
    """Return source summary counters for the legacy student table."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    with source_engine.connect() as source:
        return StudentMigrationSummary(
            source_total=_scalar(source, "SELECT COUNT(*) FROM students"),
            source_not_deleted=_scalar(source, "SELECT COUNT(*) FROM students WHERE deleted_at IS NULL"),
            source_distinct_phones=_scalar(
                source,
                """
                SELECT COUNT(DISTINCT phone_number)
                FROM students
                WHERE deleted_at IS NULL AND phone_number IS NOT NULL AND phone_number <> ''
                """,
            ),
        )


def sync_students_and_orders() -> StudentMigrationSummary:
    """Sync old student rows into normalized students and unified c_orders."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = StudentMigrationSummary()
    with source_engine.connect() as source, target_engine.begin() as target:
        _ensure_student_columns(target)
        rows = _fetchall(
            source,
            """
            SELECT *
            FROM students
            WHERE deleted_at IS NULL
            ORDER BY id
            """,
        )
        summary.source_total = _scalar(source, "SELECT COUNT(*) FROM students")
        summary.source_not_deleted = len(rows)
        phone_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            phone_groups[_normalize_phone(row["phone_number"])].append(row)
        summary.source_distinct_phones = len(phone_groups)

        source_owner_map = _source_owner_map(source, target)
        product_map = _product_map(target)
        customer_map = _customer_map(target)
        order_sample: list[dict[str, Any]] = []

        for phone, group_rows in sorted(phone_groups.items()):
            if not phone:
                continue
            latest = _latest_row(group_rows)
            first = _first_row(group_rows)
            source_owner_id = source_owner_map.get(latest.get("source_user_id") or -1)
            student_id = _upsert_student(target, phone, group_rows, first, latest, source_owner_id)
            summary.students_upserted += 1

            customer_id = customer_map.get(phone)
            if customer_id is None:
                customer_id = _upsert_student_customer(target, phone, latest, source_owner_id)
                customer_map[phone] = customer_id
                summary.customers_upserted += 1

            order_ids: list[int] = []
            for row in group_rows:
                owner_id = source_owner_map.get(row.get("source_user_id") or -1)
                if owner_id is not None:
                    summary.matched_source_owners += 1
                elif row.get("source_user_id"):
                    summary.unmatched_source_owners.append(
                        {"sourceUserId": row.get("source_user_id"), "legacyStudentId": row["id"]}
                    )
                product = product_map.get(row.get("class_class_id") or -1)
                if product:
                    summary.matched_products += 1
                elif row.get("class_class_id"):
                    summary.unmatched_products.setdefault(int(row["class_class_id"]), []).append(int(row["id"]))
                order_id, order_stats = _upsert_student_order(target, row, student_id, customer_id, product, owner_id)
                order_ids.append(order_id)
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

        summary.existing_orders_linked = _link_legacy_orders_to_students(target)
        _refresh_all_student_aggregates(target)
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
                gender VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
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
        "certificate_status": "VARCHAR(32)",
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
    }
    for column_name, definition in c_order_columns.items():
        connection.execute(text(f"ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS {column_name} {definition}"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_students_student_status ON students (student_status)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_students_created_at ON students (created_at)"))
    connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_c_orders_legacy_student_id ON c_orders (legacy_student_id) WHERE legacy_student_id IS NOT NULL"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_c_orders_student_id ON c_orders (student_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_c_orders_legacy_class_id ON c_orders (legacy_class_id)"))


def _upsert_student(
    target: Connection,
    phone: str,
    rows: list[dict[str, Any]],
    first: dict[str, Any],
    latest: dict[str, Any],
    source_owner_id: int | None,
) -> int:
    """Create or update one normalized student master record."""
    payload = {
        "student_no": f"STU{phone}",
        "student_name": _clean_text(latest.get("name")) or f"学员{phone}",
        "phone": phone,
        "id_card_no": _most_common_non_empty(rows, "identity_num"),
        "gender": _gender(latest.get("sex")),
        "age": latest.get("age"),
        "education_level": None,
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
        "remark": _clean_text(latest.get("remark")),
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
                    :customer_name, :owner_id, :phone, :sex, :age, :company_name, 'ACTIVE',
                    'legacy_student', FALSE, 1, 1, :remark, :created_at, :updated_at
                )
                RETURNING id
                """
            ),
            {
                "customer_name": _clean_text(row.get("name")) or f"学员{phone}",
                "owner_id": owner_id,
                "phone": phone,
                "sex": str(row.get("sex") or "0"),
                "age": row.get("age"),
                "company_name": _clean_text(row.get("company")),
                "remark": "由旧学员迁移自动创建的客户占位记录",
                "created_at": row.get("created_at"),
                "updated_at": row.get("updated_at") or row.get("created_at"),
            },
        ).scalar_one()
    )


def _upsert_student_order(
    target: Connection,
    row: dict[str, Any],
    student_id: int,
    customer_id: int,
    product: dict[str, Any] | None,
    owner_id: int | None,
) -> tuple[int, dict[str, str]]:
    """Create or update one unified order from one legacy student row."""
    enrollment_status = ENROLLMENT_STATUS_MAP.get(row.get("status"), "UNKNOWN")
    student_order_type = STUDENT_ORDER_TYPE_MAP.get(row.get("user_status"), "OTHER")
    payment_status = PAYMENT_STATUS_MAP.get(row.get("is_pay"), "UNPAID")
    exam_status = EXAM_STATUS_MAP.get(str(row.get("textual_state") or "0"), "UNKNOWN")
    refund_status = _refund_status(row)
    certificate_status = _certificate_status(exam_status, row)
    amount = _amount(row.get("receivable_money") or row.get("training_cost_money"))
    unpaid_amount = _amount(row.get("uncollected_money"))
    paid_amount = max(amount - unpaid_amount, Decimal("0")) if payment_status != "UNPAID" else Decimal("0")
    payload = {
        "order_no": f"LEGACY_STUDENT_{row['id']}",
        "student_id": student_id,
        "customer_id": customer_id,
        "owner_id": owner_id,
        "source_owner_id": owner_id,
        "customer_name": _clean_text(row.get("name")) or _clean_text(row.get("phone_number")) or f"学员{row['id']}",
        "phone": _normalize_phone(row.get("phone_number")),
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
        "certificate_status": certificate_status,
        "receivable_amount": amount,
        "unpaid_amount": unpaid_amount,
        "paid_at": _dt_text(row.get("pay_time")),
        "invoice_status": "INVOICED" if row.get("is_make_invoice") == 1 else ("REQUESTED" if row.get("is_invoice") == 1 else "NONE"),
        "refund_status": refund_status,
        "teacher_id": row.get("teacher_id"),
        "recruiter_id": row.get("add_user_id"),
        "teaching_class_id": row.get("teaching_class_id"),
        "apply_time": _dt_text(row.get("apply_time")),
        "certificate_number": _clean_text(row.get("certificate_number")),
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


def _link_legacy_orders_to_students(target: Connection) -> int:
    """Bind migrated legacy orders from all old systems to students by normalized phone."""
    result = target.execute(
        text(
            """
            UPDATE c_orders co
            SET student_id = s.id,
                updated_at = NOW()
            FROM students s
            WHERE co.is_deleted = FALSE
              AND s.is_deleted = FALSE
              AND co.source_type IN ('legacy_student', 'legacy_course_order')
              AND co.phone IS NOT NULL
              AND co.phone <> ''
              AND regexp_replace(co.phone, '\\D', '', 'g') = s.phone
              AND (co.student_id IS DISTINCT FROM s.id)
            """
        )
    )
    return int(result.rowcount or 0)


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
    amount, paid_amount, payment_status, status, source_type, source_id,
    legacy_student_id, legacy_student_num, legacy_class_id, enrollment_status,
    student_order_type, exam_status, certificate_status, receivable_amount,
    unpaid_amount, paid_at, invoice_status, refund_status, teacher_id,
    recruiter_id, teaching_class_id, apply_time, certificate_number,
    student_material_snapshot, legacy_payload, is_deleted, created_by,
    updated_by, remark, created_at, updated_at
)
VALUES (
    :order_no, :customer_id, :student_id, :owner_id, :source_owner_id,
    :customer_name, :phone, :product_id, :product_name, :course_name,
    :certificate_type, :certificate_id, :certificate_name,
    :amount, :paid_amount, :payment_status, :status, 'legacy_student', :source_id,
    :legacy_student_id, :legacy_student_num, :legacy_class_id, :enrollment_status,
    :student_order_type, :exam_status, :certificate_status, :receivable_amount,
    :unpaid_amount, :paid_at, :invoice_status, :refund_status, :teacher_id,
    :recruiter_id, :teaching_class_id, :apply_time, :certificate_number,
    CAST(:student_material_snapshot AS JSONB), CAST(:legacy_payload AS JSONB), FALSE, 1,
    1, :remark, :created_at, :updated_at
)
RETURNING id
"""

_UPDATE_STUDENT_ORDER_SQL = """
UPDATE c_orders
SET customer_id = :customer_id,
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
    exam_status = :exam_status,
    certificate_status = :certificate_status,
    receivable_amount = :receivable_amount,
    unpaid_amount = :unpaid_amount,
    paid_at = :paid_at,
    invoice_status = :invoice_status,
    refund_status = :refund_status,
    teacher_id = :teacher_id,
    recruiter_id = :recruiter_id,
    teaching_class_id = :teaching_class_id,
    apply_time = :apply_time,
    certificate_number = :certificate_number,
    student_material_snapshot = CAST(:student_material_snapshot AS JSONB),
    legacy_payload = CAST(:legacy_payload AS JSONB),
    is_deleted = FALSE,
    updated_by = 1,
    remark = :remark,
    updated_at = :updated_at
WHERE id = :id
"""
