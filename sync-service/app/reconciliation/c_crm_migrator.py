from __future__ import annotations

import json
import re
from dataclasses import dataclass

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings


CONFIGURABLE_FIELD_CODES = {
    "CLUE_CHANNEL",
    "CLUE_CHANNEL_DETAIL",
    "CLUE_SOURCE",
    "CLUE_STAGE",
    "ENTRY_POOL_WAY",
    "FOLLOW_STATUS",
    "CLUE_LEVEL",
    "EDUCATION",
    "MEDIA_SOURCE",
    "CUSTOMER_LIFECYCLE",
}

LEGACY_COURSE_PRODUCT_ALIASES = {
    "消防设施操作员-中级监控-基础班": "消防设施操作员中级监控-基础班",
    "消防设施操作员中级监控公共班": "消防设施操作员中级监控-公共学校班",
    "消防设施操作员 - 中级（合场）-  监控 - 基础班": "消防设施操作员中级监控-中级监控合场",
    "消防设施操作员-中级监控-同生原班": "消防设施操作员中级监控-同生原班",
    "消防设施操作员中级维保-普惠班": "消防设施操作员中级维保-普惠班",
    "消防设施操作员-中级维保-同生原班": "消防设施操作员中级维保-同生原班",
    "消防设施操作员-初级监控-基础班": "消防设施操作员初级监控-基础班",
    "消防设施操作员-初级监控-公共班": "消防设施操作员初级监控-公共学校班",
    "消防设施操作员-初级监控-同生原班": "消防设施操作员初级监控-同生原班",
    "应急救援员-初级-基础班": "应急救援员初级应急救援-基础班",
    "应急救援员初级理论班": "应急救援员初级应急救援-单科理论",
    "初级保安证-基础班": "保安证初级保安-基础班",
    "低压电工-基础班": "低压电工操作证-基础班",
    "高压电工-基础班": "高压电工操作证-基础班",
    "高处作业-操作证-基础班": "高处作业和高处安装维护拆除操作证-基础班",
    "高处作业-操作证-复审班": "高处作业和高处安装维护拆除操作证-复审班",
    "焊接与热切割-操作证-基础班": "焊接与热切割操作证-基础班",
    "特种设备-安全管理A证-基础班": "特种设备安全管理（A证）-基础班",
    "一级注册消防工程师-基础班": "一级注册消防工程师-基础班",
    "注册安全工程师-初级-基础班": "注册安全工程师初级-基础班1",
    "注册安全工程师-中级-基础班": "注册安全工程师中级-基础班1",
    "消防设施操作员-中级（理论）-监控-单独题库": "消防设施操作员中级监控-单独题库",
    "消防设施操作员-中级（理论）-维保-单独购买题库": "消防设施操作员中级维保-单独购买题库",
    "消防设施操作员监控代报名": "消防设施操作员中级监控-代报抢号",
    "消防控制室技能培训班-不考证": "消防设施操作员初级监控-培训不考证",
    "消防安全管理员高级基础班-贵阳": "高级消防安全管理员-基础班贵阳",
}


@dataclass
class CCrmSourceCounts:
    dictionaries: int
    dictionary_items: int
    customers: int
    leads: int
    orders: int
    payments: int
    clue_logs: int
    clue_latest_follow: int
    visit_records: int
    call_records: int
    ad_clues: int


def _statement(query: str):
    """Build a SQL text statement with optional expanding dictionary code params."""
    statement = text(query)
    if ":codes" in query:
        statement = statement.bindparams(bindparam("codes", expanding=True))
    return statement


def _fetchall(connection: Connection, query: str, params: dict | None = None) -> list[dict]:
    """Return query rows as dictionaries."""
    return [dict(row) for row in connection.execute(_statement(query), params or {}).mappings().all()]


def _scalar(connection: Connection, query: str, params: dict | None = None) -> int:
    """Return one integer scalar result."""
    return int(connection.execute(_statement(query), params or {}).scalar_one() or 0)


def _status_from_int(value: int | None) -> str:
    """Map old integer status into new status code."""
    return "ACTIVE" if value == 1 else "DISABLED"


def _normalize_phone(value: str | None) -> str | None:
    """Normalize phone-like values for C-end customer duplicate handling."""
    if value is None:
        return None
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    return digits or str(value).strip() or None


def _normalize_product_name(value: str | None) -> str:
    """Normalize product text for legacy course order product matching."""
    return re.sub(r"[^0-9A-Za-z一-龥]", "", str(value or "")).lower()


def _json_or_extra(value: str | None) -> dict | None:
    """Parse legacy JSON extension text, preserving non-JSON text."""
    if not value:
        return None
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {"raw": value}
    return parsed if isinstance(parsed, dict) else {"value": parsed}


def _region_codes_json(value: object | None) -> str | None:
    """Serialize legacy region values into a JSON array for CRM city columns."""
    if value is None:
        return None
    if isinstance(value, list):
        codes = [str(item).strip() for item in value if str(item).strip()]
        return json.dumps(codes, ensure_ascii=False) if codes else None
    text_value = str(value).strip()
    if not text_value:
        return None
    if text_value.startswith("["):
        try:
            parsed = json.loads(text_value)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            codes = [str(item).strip() for item in parsed if str(item).strip()]
            return json.dumps(codes, ensure_ascii=False) if codes else None
    return json.dumps([text_value], ensure_ascii=False)


def _legacy_user_id_map(target: Connection) -> dict[int, int]:
    """Return old user id to new unified user id map."""
    return {
        int(row["legacy_id"]): int(row["id"])
        for row in target.execute(
            text(
                """
                SELECT id, legacy_id
                FROM unified_users
                WHERE legacy_id IS NOT NULL AND is_deleted = FALSE
                """
            )
        ).mappings()
    }


def _customer_id_map(target: Connection) -> dict[int, int]:
    """Return old customer id to new customer id map."""
    return {
        int(row["legacy_id"]): int(row["id"])
        for row in target.execute(
            text("SELECT id, legacy_id FROM customers WHERE legacy_id IS NOT NULL AND is_deleted = FALSE")
        ).mappings()
    }


def _lead_id_map(target: Connection) -> dict[int, int]:
    """Return old lead id to new lead id map."""
    return {
        int(row["legacy_id"]): int(row["id"])
        for row in target.execute(
            text("SELECT id, legacy_id FROM leads WHERE legacy_id IS NOT NULL AND is_deleted = FALSE")
        ).mappings()
    }


def _customer_phone_id_map(target: Connection) -> dict[str, int]:
    """Return new customer ids keyed by normalized phone."""
    return {
        str(row["phone"]): int(row["id"])
        for row in target.execute(
            text(
                """
                SELECT id, phone
                FROM customers
                WHERE phone IS NOT NULL AND phone <> '' AND is_deleted = FALSE
                """
            )
        ).mappings()
        if row["phone"]
    }


def _certificate_name_id_map(target: Connection) -> dict[str, int]:
    """Return certificate ids keyed by certificate names."""
    return {
        str(row["certificate_name"]).strip(): int(row["id"])
        for row in target.execute(
            text(
                """
                SELECT id, certificate_name
                FROM certificates
                WHERE certificate_name IS NOT NULL
                  AND certificate_name <> ''
                  AND is_deleted = FALSE
                """
            )
        ).mappings()
        if row["certificate_name"]
    }


def _legacy_course_product_map(target: Connection) -> dict[str, dict]:
    """Return product mappings for legacy course orders keyed by names and aliases."""
    rows = _fetchall(
        target,
        """
        SELECT cp.id,
               cp.product_code,
               cp.product_name,
               cp.certificate_id,
               c.certificate_name,
               cp.sale_price
        FROM course_products cp
        LEFT JOIN certificates c ON c.id = cp.certificate_id AND c.is_deleted = FALSE
        WHERE cp.is_deleted = FALSE
        ORDER BY
            CASE WHEN cp.product_code LIKE 'LEGACY_CLASS_%' THEN 0 ELSE 1 END,
            cp.id
        """,
    )
    by_name: dict[str, dict] = {}
    by_normalized: dict[str, dict] = {}
    for row in rows:
        name = str(row["product_name"] or "").strip()
        if not name:
            continue
        by_name.setdefault(name, row)
        by_normalized.setdefault(_normalize_product_name(name), row)

    result = dict(by_name)
    for legacy_name, product_name in LEGACY_COURSE_PRODUCT_ALIASES.items():
        product = by_name.get(product_name) or by_normalized.get(_normalize_product_name(product_name))
        if product:
            result[legacy_name] = product
            result[_normalize_product_name(legacy_name)] = product

    for name, product in by_name.items():
        result[_normalize_product_name(name)] = product
    return result


def _match_legacy_course_product(product_map: dict[str, dict], legacy_name: str | None) -> dict | None:
    """Match one legacy course name to a migrated product package."""
    name = str(legacy_name or "").strip()
    if not name:
        return None
    return product_map.get(name) or product_map.get(_normalize_product_name(name))


def get_c_crm_source_counts() -> CCrmSourceCounts:
    """Return source row counts for C-end CRM migration."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    with source_engine.connect() as source:
        return CCrmSourceCounts(
            dictionaries=_scalar(source, "SELECT COUNT(*) FROM za_dictionary WHERE deleted = 0"),
            dictionary_items=_scalar(source, "SELECT COUNT(*) FROM za_dictionary_item WHERE deleted = 0"),
            customers=_scalar(source, "SELECT COUNT(*) FROM za_customer_info WHERE deleted = 0"),
            leads=_scalar(source, "SELECT COUNT(*) FROM za_clue_basic_info WHERE deleted = 0"),
            orders=_scalar(source, "SELECT COUNT(*) FROM course_order WHERE deleted = 0"),
            payments=_scalar(source, "SELECT COUNT(*) FROM wechat_payment_records WHERE deleted = 0"),
            clue_logs=_scalar(source, "SELECT COUNT(*) FROM za_clue_operation_log WHERE deleted = 0"),
            clue_latest_follow=_scalar(
                source,
                """
                SELECT COUNT(*)
                FROM za_clue_analysis
                WHERE deleted = 0 AND latest_follow_record IS NOT NULL AND latest_follow_record <> ''
                """,
            ),
            visit_records=_scalar(
                source,
                "SELECT COUNT(*) FROM za_visit_record WHERE deleted = 0 AND related_model IN (1, 3)",
            ),
            call_records=_scalar(
                source,
                "SELECT COUNT(*) FROM za_call_record WHERE deleted = 0 AND module_type IN (1, 3)",
            ),
            ad_clues=_scalar(source, "SELECT COUNT(*) FROM za_ad_clue WHERE deleted = 0"),
        )


def sync_c_crm_fields() -> None:
    """Sync selected legacy dictionary rows into field management tables."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with source_engine.connect() as source, target_engine.begin() as target:
        _upsert_field_definitions(source, target)
        _upsert_field_options(source, target)


def sync_c_crm_customers() -> None:
    """Sync legacy C-end customers into the new customers table."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with source_engine.connect() as source, target_engine.begin() as target:
        _upsert_customers(source, target)


def sync_c_crm_leads() -> None:
    """Sync legacy C-end leads into the new leads table."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with source_engine.connect() as source, target_engine.begin() as target:
        _upsert_leads(source, target)


def sync_c_crm_follow() -> None:
    """Sync legacy latest follow records and lead operation logs."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with source_engine.connect() as source, target_engine.begin() as target:
        _upsert_latest_follow_records(source, target)
        _upsert_visit_follow_records(source, target)
        _upsert_call_follow_records(source, target)
        _upsert_lead_operation_logs(source, target)


def sync_c_crm_orders() -> None:
    """Sync legacy course orders into C-end orders, contracts and payment records."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with source_engine.connect() as source, target_engine.begin() as target:
        _upsert_course_orders(source, target)
        _upsert_wechat_payments(source, target)
        _refresh_c_order_paid_amounts(target)
        link_legacy_course_orders_to_products(target)
        deduplicate_legacy_course_orders(target)
        link_legacy_orders_to_students(target)


def sync_legacy_order_student_links() -> int:
    """Bind migrated legacy orders to normalized students by phone without resyncing sources."""
    settings = get_settings()
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with target_engine.begin() as target:
        return link_legacy_orders_to_students(target)


def sync_legacy_course_order_cleanup() -> dict[str, int]:
    """Backfill legacy course order products, deduplicate orders, then refresh student links."""
    settings = get_settings()
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with target_engine.begin() as target:
        linked_products = link_legacy_course_orders_to_products(target)
        deduplicated_orders = deduplicate_legacy_course_orders(target)
        linked_students = link_legacy_orders_to_students(target)
        return {
            "linkedProducts": linked_products,
            "deduplicatedOrders": deduplicated_orders,
            "linkedStudents": linked_students,
        }


def clear_c_crm_data() -> None:
    """Clear C-end CRM business data and legacy field options before a clean resync."""
    settings = get_settings()
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with target_engine.begin() as target:
        target.execute(text("DELETE FROM c_payment_records"))
        target.execute(text("DELETE FROM c_contracts"))
        target.execute(text("DELETE FROM c_orders"))
        target.execute(text("DELETE FROM lead_assignment_records"))
        target.execute(text("DELETE FROM follow_records WHERE biz_type IN ('lead', 'customer')"))
        target.execute(text("DELETE FROM leads"))
        target.execute(text("DELETE FROM customers"))
        target.execute(
            text(
                """
                DELETE FROM field_options
                WHERE field_definition_id IN (
                    SELECT id
                    FROM field_definitions
                    WHERE biz_type = 'crm_c'
                )
                """
            )
        )
        target.execute(text("DELETE FROM field_definitions WHERE biz_type = 'crm_c'"))


def verify_c_crm_migration() -> dict:
    """Return source and target counts for C-end CRM migration verification."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with source_engine.connect() as source, target_engine.connect() as target:
        return {
            "source": {
                "customers": _scalar(source, "SELECT COUNT(*) FROM za_customer_info WHERE deleted = 0"),
                "leads": _scalar(source, "SELECT COUNT(*) FROM za_clue_basic_info WHERE deleted = 0"),
                "orders": _scalar(source, "SELECT COUNT(*) FROM course_order WHERE deleted = 0"),
                "payments": _scalar(source, "SELECT COUNT(*) FROM wechat_payment_records WHERE deleted = 0"),
                "dictionaryItems": _scalar(
                    source,
                    """
                    SELECT COUNT(*)
                    FROM za_dictionary_item
                    WHERE deleted = 0 AND dict_code IN :codes
                    """,
                    {"codes": tuple(CONFIGURABLE_FIELD_CODES)},
                ),
                "followRecords": _scalar(
                    source,
                    """
                    SELECT
                        (SELECT COUNT(*) FROM za_clue_analysis WHERE deleted = 0 AND latest_follow_record IS NOT NULL AND latest_follow_record <> '')
                        + (
                            SELECT COUNT(*)
                            FROM za_visit_record v
                            LEFT JOIN za_clue_basic_info c ON v.related_model = 1 AND c.id = v.related_id AND c.deleted = 0
                            LEFT JOIN za_customer_info cu ON v.related_model = 3 AND cu.id = v.related_id AND cu.deleted = 0
                            WHERE v.deleted = 0
                              AND v.related_model IN (1, 3)
                              AND ((v.related_model = 1 AND c.id IS NOT NULL) OR (v.related_model = 3 AND cu.id IS NOT NULL))
                        )
                        + (
                            SELECT COUNT(*)
                            FROM za_call_record cr
                            LEFT JOIN za_clue_basic_info c ON cr.module_type = 1 AND c.id = cr.module_id AND c.deleted = 0
                            LEFT JOIN za_customer_info cu ON cr.module_type = 3 AND cu.id = cr.module_id AND cu.deleted = 0
                            WHERE cr.deleted = 0
                              AND cr.module_type IN (1, 3)
                              AND ((cr.module_type = 1 AND c.id IS NOT NULL) OR (cr.module_type = 3 AND cu.id IS NOT NULL))
                        )
                    """,
                ),
            },
            "target": {
                "customers": _scalar(target, "SELECT COUNT(*) FROM customers WHERE legacy_id IS NOT NULL AND is_deleted = FALSE"),
                "leads": _scalar(target, "SELECT COUNT(*) FROM leads WHERE legacy_id IS NOT NULL AND is_deleted = FALSE"),
                "fieldOptions": _scalar(
                    target,
                    """
                    SELECT COUNT(*)
                    FROM field_options fo
                    JOIN field_definitions fd ON fd.id = fo.field_definition_id
                    WHERE fd.source_type = 'legacy_dictionary' AND fo.is_deleted = FALSE
                    """,
                ),
                "leadAssignments": _scalar(
                    target,
                    "SELECT COUNT(*) FROM lead_assignment_records WHERE legacy_id IS NOT NULL",
                ),
                "followRecords": _scalar(
                    target,
                    "SELECT COUNT(*) FROM follow_records WHERE record_type IN ('legacy_latest', 'legacy_visit', 'legacy_call')",
                ),
                "orders": _scalar(
                    target,
                    "SELECT COUNT(*) FROM c_orders WHERE source_type = 'legacy_course_order' AND is_deleted = FALSE",
                ),
                "payments": _scalar(
                    target,
                    """
                    SELECT COUNT(*)
                    FROM c_payment_records
                    WHERE transaction_no LIKE 'legacy:%' AND is_deleted = FALSE
                    """,
                ),
            },
        }


def _upsert_field_definitions(source: Connection, target: Connection) -> None:
    """Upsert configurable field definitions from old dictionaries."""
    rows = _fetchall(
        source,
        """
        SELECT id, name, code, status, remark
        FROM za_dictionary
        WHERE deleted = 0 AND code IN :codes
        ORDER BY id
        """,
        {"codes": tuple(CONFIGURABLE_FIELD_CODES)},
    )
    for index, row in enumerate(rows, start=1):
        target.execute(
            text(
                """
                INSERT INTO field_definitions (
                    field_code, field_name, biz_type, source_type, is_system, sort,
                    status, is_deleted, created_by, updated_by, remark
                )
                VALUES (
                    :field_code, :field_name, 'crm_c', 'legacy_dictionary', TRUE, :sort,
                    :status, FALSE, 1, 1, :remark
                )
                ON CONFLICT (field_code) DO UPDATE SET
                    field_name = EXCLUDED.field_name,
                    biz_type = EXCLUDED.biz_type,
                    source_type = EXCLUDED.source_type,
                    is_system = EXCLUDED.is_system,
                    sort = EXCLUDED.sort,
                    status = EXCLUDED.status,
                    is_deleted = FALSE,
                    updated_by = 1,
                    remark = EXCLUDED.remark
                """
            ),
            {
                "field_code": row["code"],
                "field_name": row["name"] or row["code"],
                "sort": index,
                "status": _status_from_int(row["status"]),
                "remark": row["remark"],
            },
        )


def _upsert_field_options(source: Connection, target: Connection) -> None:
    """Upsert configurable field options from old dictionary items."""
    definition_map = {
        row["field_code"]: row["id"]
        for row in target.execute(text("SELECT id, field_code FROM field_definitions")).mappings()
    }
    rows = _fetchall(
        source,
        """
        SELECT id, dict_code, item_value, item_label, item_extra, item_sort, item_status, item_remark
        FROM za_dictionary_item
        WHERE deleted = 0 AND dict_code IN :codes
        ORDER BY dict_code, item_sort, id
        """,
        {"codes": tuple(CONFIGURABLE_FIELD_CODES)},
    )
    for row in rows:
        definition_id = definition_map.get(row["dict_code"])
        if definition_id is None:
            continue
        target.execute(
            text(
                """
                INSERT INTO field_options (
                    field_definition_id, legacy_id, option_value, option_label, extra,
                    sort, status, is_deleted, created_by, updated_by, remark
                )
                VALUES (
                    :field_definition_id, :legacy_id, :option_value, :option_label, :extra,
                    :sort, :status, FALSE, 1, 1, :remark
                )
                ON CONFLICT (field_definition_id, option_value) DO UPDATE SET
                    legacy_id = EXCLUDED.legacy_id,
                    option_label = EXCLUDED.option_label,
                    extra = EXCLUDED.extra,
                    sort = EXCLUDED.sort,
                    status = EXCLUDED.status,
                    is_deleted = FALSE,
                    updated_by = 1,
                    remark = EXCLUDED.remark
                """
            ),
            {
                "field_definition_id": definition_id,
                "legacy_id": row["id"],
                "option_value": row["item_value"],
                "option_label": row["item_label"],
                "extra": json.dumps(_json_or_extra(row["item_extra"]), ensure_ascii=False) if row["item_extra"] else None,
                "sort": row["item_sort"] or 0,
                "status": _status_from_int(row["item_status"]),
                "remark": row["item_remark"],
            },
        )


def _upsert_customers(source: Connection, target: Connection) -> None:
    """Upsert legacy customers."""
    user_map = _legacy_user_id_map(target)
    tag_map = _legacy_customer_tag_map(source)
    rows = _fetchall(
        source,
        """
        SELECT id, name, phone, sex, age, wechat, city, phone_location, address, remark,
               qq, email, company_name, education, owner, status, create_time, update_time
        FROM za_customer_info
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    for row in rows:
        payload = {
            "legacy_id": row["id"],
            "customer_name": row["name"] or row["phone"] or f"客户{row['id']}",
            "phone": _normalize_phone(row["phone"]),
            "sex": str(row["sex"]) if row["sex"] is not None else None,
            "age": row["age"],
            "wechat": row["wechat"],
            "city": _region_codes_json(row["city"]),
            "phone_location": row["phone_location"],
            "address": row["address"],
            "qq": row["qq"],
            "email": row["email"],
            "company_name": row["company_name"],
            "education": row["education"],
            "owner_id": user_map.get(row["owner"]),
            "status": _customer_status(row["status"]),
            "tags": json.dumps(tag_map.get(row["id"], []), ensure_ascii=False),
            "remark": row["remark"],
            "created_at": row["create_time"],
            "updated_at": row["update_time"],
        }
        existing_id = target.execute(
            text("SELECT id FROM customers WHERE legacy_id = :legacy_id"),
            {"legacy_id": row["id"]},
        ).scalar_one_or_none()
        if existing_id is None:
            target.execute(text(_INSERT_CUSTOMER_SQL), payload)
        else:
            payload["id"] = existing_id
            target.execute(text(_UPDATE_CUSTOMER_SQL), payload)


def _upsert_leads(source: Connection, target: Connection) -> None:
    """Upsert legacy leads."""
    user_map = _legacy_user_id_map(target)
    tag_map = _legacy_clue_tag_map(source)
    ad_map = _legacy_ad_clue_map(source)
    certificate_map = _certificate_name_id_map(target)
    rows = _fetchall(source, _SELECT_LEADS_SQL)
    for row in rows:
        owner_id = user_map.get(row["owner"])
        payload = {
            "legacy_id": row["id"],
            "lead_name": row["name"] or row["phone"] or f"线索{row['id']}",
            "phone": _normalize_phone(row["phone"]),
            "sex": str(row["sex"]) if row["sex"] is not None else None,
            "age": row["age"],
            "education": row["education"],
            "wechat": row["wechat"],
            "customer_type": row["type"],
            "city": _region_codes_json(row["city"]),
            "phone_location": row["phone_location"],
            "address": row["address"],
            "qq": row["qq"],
            "email": row["email"],
            "company_name": row["company_name"],
            "certificate_id": certificate_map.get(str(row["profession"]).strip()) if row["profession"] else None,
            "profession": row["profession"],
            "clue_level": row["clue_level"],
            "source_code": row["source"],
            "channel": row["channel"],
            "channel_detail": row["channel_detail"],
            "stage": row["stage"],
            "owner_id": owner_id,
            "assign_status": "assigned" if row["assign_status"] == 1 else "unassigned",
            "assign_count": row["assign_count"] or 0,
            "assign_time": _dt_text(row["assign_time"]),
            "intention_level": row["intention_level"],
            "in_public_pool": owner_id is None,
            "pool_method": row["pool_method"],
            "last_pool_time": _dt_text(row["last_pool_time"]),
            "return_reason": row["return_reason"],
            "receive_count": row["receive_count"] or 0,
            "recycle_count": row["recycle_count"] or 0,
            "conversion_status": row["conversion_status"],
            "status": "ACTIVE" if row["clue_status"] in (None, 1) else "DISABLED",
            "follow_status": row["follow_status"],
            "follow_count": row["follow_count"] or 0,
            "call_status": row["call_status"],
            "latest_owner_id": user_map.get(row["latest_owner"]),
            "media_source": row["media_source"],
            "import_mark": row["import_mark"],
            "tags": json.dumps(tag_map.get(row["id"], []), ensure_ascii=False),
            "ad_info": json.dumps(ad_map.get(row["id"], {}), ensure_ascii=False),
            "last_follow_time": _dt_text(row["update_time"]) if row["latest_follow_record"] else None,
            "remark": row["base_remark"] or row["analysis_remark"],
            "created_at": row["create_time"],
            "updated_at": row["update_time"],
        }
        existing_id = target.execute(
            text("SELECT id FROM leads WHERE legacy_id = :legacy_id"),
            {"legacy_id": row["id"]},
        ).scalar_one_or_none()
        if existing_id is None:
            target.execute(text(_INSERT_LEAD_SQL), payload)
        else:
            payload["id"] = existing_id
            target.execute(text(_UPDATE_LEAD_SQL), payload)


def _upsert_latest_follow_records(source: Connection, target: Connection) -> None:
    """Create follow records from latest legacy lead follow text."""
    lead_map = _lead_id_map(target)
    rows = _fetchall(
        source,
        """
        SELECT clue_id, stage, latest_follow_record, update_time
        FROM za_clue_analysis
        WHERE deleted = 0 AND latest_follow_record IS NOT NULL AND latest_follow_record <> ''
        ORDER BY clue_id
        """,
    )
    for row in rows:
        lead_id = lead_map.get(row["clue_id"])
        if lead_id is None:
            continue
        exists = target.execute(
            text(
                """
                SELECT id
                FROM follow_records
                WHERE biz_type = 'lead' AND biz_id = :biz_id AND content = :content
                LIMIT 1
                """
            ),
            {"biz_id": lead_id, "content": row["latest_follow_record"]},
        ).scalar_one_or_none()
        if exists is not None:
            continue
        target.execute(
            text(
                """
                INSERT INTO follow_records (
                    biz_type, biz_id, stage_code, record_type, content, created_by, created_at, updated_at
                )
                VALUES ('lead', :biz_id, :stage_code, 'legacy_latest', :content, 1, :created_at, :created_at)
                """
            ),
            {
                "biz_id": lead_id,
                "stage_code": row["stage"],
                "content": row["latest_follow_record"],
                "created_at": row["update_time"],
            },
        )


def _upsert_visit_follow_records(source: Connection, target: Connection) -> None:
    """Create follow records from legacy visit records."""
    lead_map = _lead_id_map(target)
    customer_map = _customer_id_map(target)
    user_map = _legacy_user_id_map(target)
    rows = _fetchall(
        source,
        """
        SELECT id, related_id, related_model, teacher_id, teacher_name, contact_id,
               visit_content, remark, create_by, create_time, update_time
        FROM za_visit_record
        WHERE deleted = 0 AND related_model IN (1, 3)
        ORDER BY id
        """,
    )
    for row in rows:
        biz_type, biz_id = _legacy_biz_target(row["related_model"], row["related_id"], lead_map, customer_map)
        if biz_id is None:
            continue
        created_by = _mapped_user_id(user_map, row["teacher_id"]) or _mapped_user_id(user_map, row["create_by"]) or 1
        content = row["visit_content"] or row["remark"] or "历史拜访记录"
        next_action = row["remark"] if row["remark"] and row["remark"] != content else None
        _insert_follow_record_if_missing(
            target,
            biz_type=biz_type,
            biz_id=biz_id,
            record_type="legacy_visit",
            follow_way="legacy_visit",
            content=content,
            next_action=next_action,
            created_by=created_by,
            created_at=row["create_time"],
            attachments=[{"legacyTable": "za_visit_record", "legacyId": row["id"], "contactId": row["contact_id"]}],
        )


def _upsert_call_follow_records(source: Connection, target: Connection) -> None:
    """Create follow records from legacy call records."""
    lead_map = _lead_id_map(target)
    customer_map = _customer_id_map(target)
    user_map = _legacy_user_id_map(target)
    rows = _fetchall(
        source,
        """
        SELECT id, module_type, module_id, employee_id, customer_name, call_type, call_status,
               start_time, answer_time, end_time, duration, record_file, ai_summary,
               call_result, result_detail, notes, create_by, create_time, update_time
        FROM za_call_record
        WHERE deleted = 0 AND module_type IN (1, 3)
        ORDER BY id
        """,
    )
    for row in rows:
        biz_type, biz_id = _legacy_biz_target(row["module_type"], row["module_id"], lead_map, customer_map)
        if biz_id is None:
            continue
        created_by = _mapped_user_id(user_map, row["employee_id"]) or _mapped_user_id(user_map, row["create_by"]) or 1
        _insert_follow_record_if_missing(
            target,
            biz_type=biz_type,
            biz_id=biz_id,
            record_type="legacy_call",
            follow_way="legacy_call",
            content=_call_record_content(row),
            next_action=row["notes"],
            created_by=created_by,
            created_at=row["create_time"],
            attachments=[{"legacyTable": "za_call_record", "legacyId": row["id"], "recordFile": row["record_file"]}],
        )


def _upsert_lead_operation_logs(source: Connection, target: Connection) -> None:
    """Upsert legacy lead operation logs into assignment record table."""
    lead_map = _lead_id_map(target)
    user_map = _legacy_user_id_map(target)
    rows = _fetchall(
        source,
        """
        SELECT id, clue_id, operation_type, operation_content, operator_id, operator_name, create_time, update_time
        FROM za_clue_operation_log
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    for row in rows:
        lead_id = lead_map.get(row["clue_id"])
        if lead_id is None:
            continue
        payload = {
            "legacy_id": row["id"],
            "lead_id": lead_id,
            "action_type": _operation_type(row["operation_type"]),
            "content": row["operation_content"],
            "operator_id": user_map.get(row["operator_id"]),
            "operator_name": row["operator_name"],
            "created_at": row["create_time"],
            "updated_at": row["update_time"],
        }
        existing_id = target.execute(
            text("SELECT id FROM lead_assignment_records WHERE legacy_id = :legacy_id"),
            {"legacy_id": row["id"]},
        ).scalar_one_or_none()
        if existing_id is None:
            target.execute(text(_INSERT_ASSIGNMENT_SQL), payload)
        else:
            payload["id"] = existing_id
            target.execute(text(_UPDATE_ASSIGNMENT_SQL), payload)


def _upsert_course_orders(source: Connection, target: Connection) -> None:
    """Upsert legacy course orders and generate default electronic contracts."""
    customer_map = _customer_phone_id_map(target)
    product_map = _legacy_course_product_map(target)
    template_id = _ensure_default_c_contract_template(target)
    rows = _fetchall(source, _SELECT_COURSE_ORDERS_SQL)
    for row in rows:
        phone = _normalize_phone(row["tel"])
        product = _match_legacy_course_product(product_map, row["course_name"])
        if phone and phone not in customer_map:
            customer_id = _insert_order_customer(target, row, phone)
            customer_map[phone] = customer_id
        customer_id = customer_map.get(phone or "") or _insert_order_customer(target, row, phone)
        payload = {
            "order_no": row["order_no"],
            "customer_id": customer_id,
            "owner_id": 1,
            "customer_name": row["user_name"] or row["tel"] or f"学员{row['student_id'] or row['user_id']}",
            "phone": phone,
            "product_id": product.get("id") if product else None,
            "product_name": row["course_name"] or f"课程{row['course_id']}",
            "course_name": row["course_name"],
            "certificate_type": product.get("certificate_name") if product else None,
            "certificate_id": product.get("certificate_id") if product else None,
            "certificate_name": product.get("certificate_name") if product else None,
            "amount": row["pay_amount"] or row["detail_pay_amount"] or row["total_amount"] or 0,
            "paid_amount": _legacy_order_paid_amount(row),
            "payment_status": _legacy_payment_status(row["pay_status"], row["order_status"]),
            "status": _legacy_order_status(row["order_status"]),
            "source_id": row["id"],
            "remark": row["mark"],
            "created_at": row["create_time"],
            "updated_at": row["update_time"],
        }
        existing_id = target.execute(
            text(
                """
                SELECT id
                FROM c_orders
                WHERE source_type = 'legacy_course_order' AND source_id = :source_id
                """
            ),
            {"source_id": row["id"]},
        ).scalar_one_or_none()
        if existing_id is None:
            order_id = target.execute(text(_INSERT_C_ORDER_SQL), payload).scalar_one()
        else:
            payload["id"] = existing_id
            target.execute(text(_UPDATE_C_ORDER_SQL), payload)
            order_id = existing_id
        _upsert_legacy_contract(target, row, payload, order_id, customer_id, template_id)


def _upsert_wechat_payments(source: Connection, target: Connection) -> None:
    """Upsert legacy WeChat payment records into C-end payment records."""
    rows = _fetchall(
        source,
        """
        SELECT id, order_id, payment_no, amount, status, pay_time, create_time, update_time
        FROM wechat_payment_records
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    for row in rows:
        order = target.execute(
            text(
                """
                SELECT id, customer_id, owner_id
                FROM c_orders
                WHERE source_type = 'legacy_course_order' AND source_id = :source_id AND is_deleted = FALSE
                """
            ),
            {"source_id": row["order_id"]},
        ).mappings().first()
        if order is None:
            continue
        contract_id = target.execute(
            text("SELECT id FROM c_contracts WHERE order_id = :order_id AND is_deleted = FALSE LIMIT 1"),
            {"order_id": order["id"]},
        ).scalar_one_or_none()
        payload = {
            "payment_no": row["payment_no"],
            "order_id": order["id"],
            "customer_id": order["customer_id"],
            "contract_id": contract_id,
            "owner_id": order["owner_id"],
            "amount": row["amount"] or 0,
            "transaction_no": f"legacy:wechat_payment_records:{row['id']}",
            "paid_at": _dt_text(row["pay_time"] or row["create_time"]),
            "status": "PAID" if row["status"] == 1 else ("FAILED" if row["status"] == 2 else "UNPAID"),
            "created_at": row["create_time"],
            "updated_at": row["update_time"],
        }
        existing_id = target.execute(
            text("SELECT id FROM c_payment_records WHERE transaction_no = :transaction_no"),
            {"transaction_no": payload["transaction_no"]},
        ).scalar_one_or_none()
        if existing_id is None:
            target.execute(text(_INSERT_C_PAYMENT_SQL), payload)
        else:
            payload["id"] = existing_id
            target.execute(text(_UPDATE_C_PAYMENT_SQL), payload)


def _refresh_c_order_paid_amounts(target: Connection) -> None:
    """Recompute paid amount and payment status for migrated orders from payment records."""
    target.execute(
        text(
            """
            UPDATE c_orders co
            SET paid_amount = payment_summary.paid_amount,
                payment_status = CASE
                    WHEN payment_summary.paid_amount >= co.amount THEN 'PAID'
                    WHEN payment_summary.paid_amount > 0 THEN 'PARTIAL'
                    ELSE co.payment_status
                END,
                status = CASE
                    WHEN payment_summary.paid_amount >= co.amount THEN 'PAID'
                    WHEN payment_summary.paid_amount > 0 THEN 'PARTIAL_PAID'
                    ELSE co.status
                END,
                updated_at = NOW()
            FROM (
                SELECT order_id, COALESCE(SUM(amount), 0) AS paid_amount
                FROM c_payment_records
                WHERE status = 'PAID' AND is_deleted = FALSE
                GROUP BY order_id
            ) payment_summary
            WHERE co.id = payment_summary.order_id
              AND co.source_type = 'legacy_course_order'
            """
        )
    )


def link_legacy_course_orders_to_products(target: Connection) -> int:
    """Backfill product and certificate links for migrated legacy course orders."""
    product_map = _legacy_course_product_map(target)
    rows = _fetchall(
        target,
        """
        SELECT id, product_name, course_name
        FROM c_orders
        WHERE source_type = 'legacy_course_order'
          AND is_deleted = FALSE
        """,
    )
    linked_count = 0
    for row in rows:
        product = _match_legacy_course_product(product_map, row["course_name"] or row["product_name"])
        if not product:
            continue
        result = target.execute(
            text(
                """
                UPDATE c_orders
                SET product_id = :product_id,
                    certificate_type = :certificate_name,
                    certificate_id = :certificate_id,
                    certificate_name = :certificate_name,
                    updated_at = NOW()
                WHERE id = :id
                  AND (
                    product_id IS DISTINCT FROM :product_id
                    OR certificate_id IS DISTINCT FROM :certificate_id
                    OR certificate_name IS DISTINCT FROM :certificate_name
                  )
                """
            ),
            {
                "id": row["id"],
                "product_id": product["id"],
                "certificate_id": product.get("certificate_id"),
                "certificate_name": product.get("certificate_name"),
            },
        )
        linked_count += int(result.rowcount or 0)
    return linked_count


def deduplicate_legacy_course_orders(target: Connection) -> int:
    """Soft-delete duplicate legacy course orders, keeping the best record in each group."""
    result = target.execute(
        text(
            """
            WITH ranked AS (
                SELECT id,
                       row_number() OVER (
                           PARTITION BY phone, product_name, amount, payment_status
                           ORDER BY
                               CASE
                                   WHEN status IN ('PAID', 'COMPLETED') THEN 0
                                   WHEN status = 'PARTIAL_PAID' THEN 1
                                   WHEN status = 'CANCELED' THEN 3
                                   ELSE 2
                               END,
                               CASE WHEN student_id IS NULL THEN 1 ELSE 0 END,
                               created_at DESC,
                               id DESC
                       ) AS rn
                FROM c_orders
                WHERE source_type = 'legacy_course_order'
                  AND is_deleted = FALSE
                  AND phone IS NOT NULL
                  AND phone <> ''
            )
            UPDATE c_orders co
            SET is_deleted = TRUE,
                updated_at = NOW(),
                remark = CONCAT_WS(E'\n', NULLIF(co.remark, ''), 'legacy_course_order duplicate removed by migration cleanup')
            FROM ranked
            WHERE co.id = ranked.id
              AND ranked.rn > 1
            """
        )
    )
    return int(result.rowcount or 0)


def link_legacy_orders_to_students(target: Connection) -> int:
    """Bind all migrated old-system orders to students by normalized phone."""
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
    _refresh_student_aggregates(target)
    return int(result.rowcount or 0)


def _refresh_student_aggregates(target: Connection) -> None:
    """Refresh student order counters after legacy order binding."""
    target.execute(
        text(
            """
            UPDATE students s
            SET latest_order_id = latest.id,
                order_count = counts.order_count,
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


def _insert_order_customer(target: Connection, row: dict, phone: str | None) -> int:
    """Create a minimal customer for a legacy order without matching CRM customer."""
    return target.execute(
        text(
            """
            INSERT INTO customers (
                customer_name, owner_id, phone, status, source_code, is_deleted,
                created_by, updated_by, remark, created_at, updated_at
            )
            VALUES (
                :customer_name, 1, :phone, 'DEAL', 'legacy_course_order', FALSE,
                1, 1, :remark, :created_at, :updated_at
            )
            RETURNING id
            """
        ),
        {
            "customer_name": row["user_name"] or phone or f"学员{row['student_id'] or row['user_id']}",
            "phone": phone,
            "remark": "由旧系统课程订单补建客户",
            "created_at": row["create_time"],
            "updated_at": row["update_time"],
        },
    ).scalar_one()


def _ensure_default_c_contract_template(target: Connection) -> int:
    """Ensure the default C-end electronic contract template exists."""
    existing_id = target.execute(
        text(
            """
            SELECT id
            FROM c_contract_templates
            WHERE template_code = 'DEFAULT_C_E_CONTRACT' AND is_deleted = FALSE
            LIMIT 1
            """
        )
    ).scalar_one_or_none()
    if existing_id is not None:
        return int(existing_id)
    return target.execute(
        text(
            """
            INSERT INTO c_contract_templates (
                template_code, template_name, content, is_default, status, is_deleted,
                created_by, updated_by, remark
            )
            VALUES (
                'DEFAULT_C_E_CONTRACT', 'C端电子合同默认模板',
                '甲方：{{customerName}}\n手机号：{{phone}}\n报名项目：{{productName}}\n课程/证书：{{courseName}}\n合同金额：{{amount}}元\n{{specialTerms}}\n本合同为系统生成电子合同。',
                TRUE, 'ACTIVE', FALSE, 1, 1, '迁移脚本初始化默认模板'
            )
            RETURNING id
            """
        )
    ).scalar_one()


def _upsert_legacy_contract(target: Connection, row: dict, order_payload: dict, order_id: int, customer_id: int, template_id: int) -> None:
    """Create or update the generated electronic contract for one migrated order."""
    contract_no = f"CC{row['order_no']}"
    content = (
        f"甲方：{order_payload['customer_name']}\n"
        f"手机号：{order_payload['phone'] or '-'}\n"
        f"报名项目：{order_payload['product_name']}\n"
        f"课程/证书：{order_payload['course_name'] or order_payload['product_name']}\n"
        f"合同金额：{float(order_payload['amount'] or 0):.2f}元\n"
        "本合同由旧系统课程订单迁移生成。"
    )
    payload = {
        "contract_no": contract_no,
        "contract_name": f"{order_payload['customer_name']}-{order_payload['product_name']}电子合同",
        "order_id": order_id,
        "customer_id": customer_id,
        "template_id": template_id,
        "owner_id": order_payload["owner_id"],
        "amount": order_payload["amount"],
        "content": content,
        "status": "ACTIVE" if order_payload["status"] == "PAID" else "APPROVED",
        "sign_status": "SIGNED" if order_payload["status"] == "PAID" else "UNSIGNED",
        "signed_at": _dt_text(row["pay_time"]) if order_payload["status"] == "PAID" else None,
        "created_at": order_payload["created_at"],
        "updated_at": order_payload["updated_at"],
    }
    existing_id = target.execute(
        text("SELECT id FROM c_contracts WHERE contract_no = :contract_no"),
        {"contract_no": contract_no},
    ).scalar_one_or_none()
    if existing_id is None:
        target.execute(text(_INSERT_C_CONTRACT_SQL), payload)
    else:
        payload["id"] = existing_id
        target.execute(text(_UPDATE_C_CONTRACT_SQL), payload)


def _insert_follow_record_if_missing(
    target: Connection,
    *,
    biz_type: str,
    biz_id: int,
    record_type: str,
    follow_way: str,
    content: str,
    next_action: str | None,
    created_by: int,
    created_at: object,
    attachments: list[dict],
) -> None:
    """Insert one legacy follow record unless the same legacy payload already exists."""
    exists = target.execute(
        text(
            """
            SELECT id
            FROM follow_records
            WHERE biz_type = :biz_type
              AND biz_id = :biz_id
              AND record_type = :record_type
              AND created_at = :created_at
            LIMIT 1
            """
        ),
        {
            "biz_type": biz_type,
            "biz_id": biz_id,
            "record_type": record_type,
            "created_at": created_at,
        },
    ).scalar_one_or_none()
    if exists is not None:
        return
    target.execute(
        text(
            """
            INSERT INTO follow_records (
                biz_type, biz_id, record_type, follow_way, content, next_action,
                attachments, created_by, created_at, updated_at
            )
            VALUES (
                :biz_type, :biz_id, :record_type, :follow_way, :content, :next_action,
                :attachments, :created_by, :created_at, :created_at
            )
            """
        ),
        {
            "biz_type": biz_type,
            "biz_id": biz_id,
            "record_type": record_type,
            "follow_way": follow_way,
            "content": content,
            "next_action": next_action,
            "attachments": json.dumps([item for item in attachments if item], ensure_ascii=False),
            "created_by": created_by,
            "created_at": created_at,
        },
    )


def _legacy_customer_tag_map(source: Connection) -> dict[int, list[dict]]:
    """Return legacy customer tags keyed by customer id."""
    rows = _fetchall(source, "SELECT customer_id, tag_id FROM za_customer_tag WHERE deleted = 0")
    result: dict[int, list[dict]] = {}
    for row in rows:
        result.setdefault(row["customer_id"], []).append({"tagId": row["tag_id"]})
    return result


def _legacy_clue_tag_map(source: Connection) -> dict[int, list[dict]]:
    """Return legacy lead tags keyed by clue id."""
    rows = _fetchall(source, "SELECT clue_id, tag_id FROM za_clue_tag WHERE deleted = 0")
    result: dict[int, list[dict]] = {}
    for row in rows:
        result.setdefault(row["clue_id"], []).append({"tagId": row["tag_id"]})
    return result


def _legacy_ad_clue_map(source: Connection) -> dict[int, dict]:
    """Return legacy ad clue info keyed by clue id."""
    rows = _fetchall(
        source,
        """
        SELECT clue_id, ad_plan_id, ad_plan_name, advertiser_id, advertiser_name, traffic_source,
               landing_page, creative_id, ad_id, ad_name, intentional_clue, title_id, video_id,
               image_id, is_privacy_number, product, deep_event
        FROM za_ad_clue
        WHERE deleted = 0
        """,
    )
    return {row.pop("clue_id"): {key: value for key, value in row.items() if value is not None} for row in rows}


def _customer_status(value: str | None) -> str:
    """Map legacy customer status to new status."""
    mapping = {"pending": "ACTIVE", "has_deal": "DEAL", "has_lost": "LOST"}
    return mapping.get(value or "", "ACTIVE")


def _operation_type(value: str | None) -> str:
    """Map legacy operation type to new action type."""
    value = (value or "").lower()
    if "claim" in value or "receive" in value or "领取" in value:
        return "claim"
    if "release" in value or "pool" in value or "退回" in value or "公海" in value:
        return "release"
    if "assign" in value or "分配" in value:
        return "assign"
    return "legacy"


def _dt_text(value: object | None) -> str | None:
    """Serialize source datetime values into strings."""
    return value.isoformat() if hasattr(value, "isoformat") else (str(value) if value is not None else None)


def _mapped_user_id(user_map: dict[int, int], value: object | None) -> int | None:
    """Map one legacy user identifier to the new unified user id."""
    if value is None:
        return None
    try:
        return user_map.get(int(value))
    except (TypeError, ValueError):
        return None


def _legacy_biz_target(
    legacy_model: int,
    legacy_id: int,
    lead_map: dict[int, int],
    customer_map: dict[int, int],
) -> tuple[str, int | None]:
    """Map a legacy module/model pair to the new follow record business target."""
    if legacy_model == 1:
        return "lead", lead_map.get(legacy_id)
    if legacy_model == 3:
        return "customer", customer_map.get(legacy_id)
    return "unknown", None


def _call_record_content(row: dict) -> str:
    """Build readable follow content from one legacy call record."""
    parts = ["历史通话记录"]
    if row.get("call_type"):
        parts.append(f"呼叫类型：{row['call_type']}")
    if row.get("call_status"):
        parts.append(f"呼叫状态：{row['call_status']}")
    if row.get("duration") is not None:
        parts.append(f"通话时长：{row['duration']}秒")
    if row.get("call_result") is not None:
        parts.append(f"通话结果：{row['call_result']}")
    if row.get("result_detail"):
        parts.append(f"结果详情：{row['result_detail']}")
    if row.get("notes"):
        parts.append(f"备注：{row['notes']}")
    if row.get("ai_summary"):
        parts.append(f"AI总结：{row['ai_summary']}")
    return "\n".join(parts)


def _legacy_payment_status(pay_status: str | None, order_status: str | None) -> str:
    """Map legacy order pay status to C-end payment status."""
    if pay_status == "SUCCESS" or order_status == "HAS_PAID":
        return "PAID"
    if order_status == "HAS_REFUND" or pay_status == "REFUND":
        return "REFUNDED"
    return "UNPAID"


def _legacy_order_status(order_status: str | None) -> str:
    """Map legacy course order status to C-end order status."""
    mapping = {
        "HAS_PAID": "PAID",
        "NOT_PAID": "PENDING_PAY",
        "HAS_CANCELLED": "CANCELED",
        "HAS_EXPIRED": "CANCELED",
        "HAS_REFUND": "CANCELED",
    }
    return mapping.get(order_status or "", "PENDING_PAY")


def _legacy_order_paid_amount(row: dict) -> float:
    """Return the paid amount recorded on the legacy order."""
    if _legacy_payment_status(row["pay_status"], row["order_status"]) == "PAID":
        return float(row["pay_amount"] or row["detail_pay_amount"] or 0)
    return 0.0


_SELECT_LEADS_SQL = """
SELECT b.id, b.name, b.phone, b.sex, b.age, b.education, b.wechat, b.type, b.city,
       b.phone_location, b.address, b.remark AS base_remark, b.qq, b.email,
       b.company_name, b.profession, b.clue_level, b.create_time, b.update_time,
       a.assign_status, a.assign_count, a.assign_time, a.intention_level, a.channel,
       a.channel_detail, a.source, a.pool_method, a.last_pool_time, a.return_reason,
       a.receive_count, a.recycle_count, a.owner, a.stage, a.clue_status,
       a.conversion_status, a.latest_follow_record, a.follow_count, a.call_status,
       a.follow_status, a.latest_owner, a.media_source, a.import_mark, a.remark AS analysis_remark
FROM za_clue_basic_info b
LEFT JOIN za_clue_analysis a ON a.clue_id = b.id AND a.deleted = 0
WHERE b.deleted = 0
ORDER BY b.id
"""

_SELECT_COURSE_ORDERS_SQL = """
SELECT o.id, o.order_no, o.user_id, o.course_id, o.student_id, o.pay_amount,
       o.pay_status, o.order_status, o.pay_time, o.create_time, o.update_time,
       d.user_name, d.tel, d.id_card, d.course_name, d.course_price,
       d.pay_amount AS detail_pay_amount, d.total_amount, d.pay_type, d.mark
FROM course_order o
LEFT JOIN course_order_detail d ON d.order_id = o.id AND d.deleted = 0
WHERE o.deleted = 0
ORDER BY o.id
"""

_INSERT_CUSTOMER_SQL = """
INSERT INTO customers (
    legacy_id, customer_name, customer_type, owner_id, phone, sex, age, wechat, city,
    phone_location, address, qq, email, company_name, education, tags, status,
    source_code, is_deleted, created_by, updated_by, remark, created_at, updated_at
)
VALUES (
    :legacy_id, :customer_name, NULL, :owner_id, :phone, :sex, :age, :wechat, NULLIF(:city, '')::jsonb,
    :phone_location, :address, :qq, :email, :company_name, :education, :tags, :status,
    NULL, FALSE, 1, 1, :remark, :created_at, :updated_at
)
"""

_UPDATE_CUSTOMER_SQL = """
UPDATE customers
SET customer_name = :customer_name,
    owner_id = :owner_id,
    phone = :phone,
    sex = :sex,
    age = :age,
    wechat = :wechat,
    city = NULLIF(:city, '')::jsonb,
    phone_location = :phone_location,
    address = :address,
    qq = :qq,
    email = :email,
    company_name = :company_name,
    education = :education,
    tags = :tags,
    status = :status,
    is_deleted = FALSE,
    updated_by = 1,
    remark = :remark,
    updated_at = :updated_at
WHERE id = :id
"""

_INSERT_LEAD_SQL = """
INSERT INTO leads (
    legacy_id, lead_name, phone, sex, age, education, wechat, customer_type, city,
    phone_location, address, qq, email, company_name, certificate_id, profession, clue_level,
    source_code, channel, channel_detail, stage, owner_id, assign_status, assign_count,
    assign_time, intention_level, in_public_pool, pool_method, last_pool_time,
    return_reason, receive_count, recycle_count, conversion_status, status,
    follow_status, follow_count, call_status, latest_owner_id, media_source, import_mark,
    tags, ad_info, last_follow_time, is_deleted, created_by, updated_by, remark,
    created_at, updated_at
)
VALUES (
    :legacy_id, :lead_name, :phone, :sex, :age, :education, :wechat, :customer_type, NULLIF(:city, '')::jsonb,
    :phone_location, :address, :qq, :email, :company_name, :certificate_id, :profession, :clue_level,
    :source_code, :channel, :channel_detail, :stage, :owner_id, :assign_status, :assign_count,
    :assign_time, :intention_level, :in_public_pool, :pool_method, :last_pool_time,
    :return_reason, :receive_count, :recycle_count, :conversion_status, :status,
    :follow_status, :follow_count, :call_status, :latest_owner_id, :media_source, :import_mark,
    :tags, :ad_info, :last_follow_time, FALSE, 1, 1, :remark, :created_at, :updated_at
)
"""

_UPDATE_LEAD_SQL = """
UPDATE leads
SET lead_name = :lead_name,
    phone = :phone,
    sex = :sex,
    age = :age,
    education = :education,
    wechat = :wechat,
    customer_type = :customer_type,
    city = NULLIF(:city, '')::jsonb,
    phone_location = :phone_location,
    address = :address,
    qq = :qq,
    email = :email,
    company_name = :company_name,
    certificate_id = :certificate_id,
    profession = :profession,
    clue_level = :clue_level,
    source_code = :source_code,
    channel = :channel,
    channel_detail = :channel_detail,
    stage = :stage,
    owner_id = :owner_id,
    assign_status = :assign_status,
    assign_count = :assign_count,
    assign_time = :assign_time,
    intention_level = :intention_level,
    in_public_pool = :in_public_pool,
    pool_method = :pool_method,
    last_pool_time = :last_pool_time,
    return_reason = :return_reason,
    receive_count = :receive_count,
    recycle_count = :recycle_count,
    conversion_status = :conversion_status,
    status = :status,
    follow_status = :follow_status,
    follow_count = :follow_count,
    call_status = :call_status,
    latest_owner_id = :latest_owner_id,
    media_source = :media_source,
    import_mark = :import_mark,
    tags = :tags,
    ad_info = :ad_info,
    last_follow_time = :last_follow_time,
    is_deleted = FALSE,
    updated_by = 1,
    remark = :remark,
    updated_at = :updated_at
WHERE id = :id
"""

_INSERT_ASSIGNMENT_SQL = """
INSERT INTO lead_assignment_records (
    legacy_id, lead_id, action_type, content, operator_id, operator_name,
    created_by, updated_by, created_at, updated_at
)
VALUES (
    :legacy_id, :lead_id, :action_type, :content, :operator_id, :operator_name,
    1, 1, :created_at, :updated_at
)
"""

_UPDATE_ASSIGNMENT_SQL = """
UPDATE lead_assignment_records
SET
    lead_id = :lead_id,
    action_type = :action_type,
    content = :content,
    operator_id = :operator_id,
    operator_name = :operator_name,
    updated_by = 1,
    updated_at = :updated_at
WHERE id = :id
"""

_INSERT_C_ORDER_SQL = """
INSERT INTO c_orders (
    order_no, customer_id, owner_id, customer_name, phone, product_id, product_name,
    course_name, certificate_type, certificate_id, certificate_name,
    amount, paid_amount, payment_status, status, source_type, source_id,
    is_deleted, created_by, updated_by, remark, created_at, updated_at
)
VALUES (
    :order_no, :customer_id, :owner_id, :customer_name, :phone, :product_id, :product_name,
    :course_name, :certificate_type, :certificate_id, :certificate_name,
    :amount, :paid_amount, :payment_status, :status, 'legacy_course_order', :source_id,
    FALSE, 1, 1, :remark, :created_at, :updated_at
)
RETURNING id
"""

_UPDATE_C_ORDER_SQL = """
UPDATE c_orders
SET customer_id = :customer_id,
    owner_id = :owner_id,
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
    is_deleted = FALSE,
    updated_by = 1,
    remark = :remark,
    updated_at = :updated_at
WHERE id = :id
"""

_INSERT_C_CONTRACT_SQL = """
INSERT INTO c_contracts (
    contract_no, contract_name, order_id, customer_id, template_id, owner_id,
    amount, standard_amount, has_special_terms, content, sign_method, sign_status,
    status, approved_at, signed_at, is_deleted, created_by, updated_by, created_at, updated_at
)
VALUES (
    :contract_no, :contract_name, :order_id, :customer_id, :template_id, :owner_id,
    :amount, :amount, FALSE, :content, 'E_SIGN', :sign_status,
    :status, :created_at, :signed_at, FALSE, 1, 1, :created_at, :updated_at
)
"""

_UPDATE_C_CONTRACT_SQL = """
UPDATE c_contracts
SET contract_name = :contract_name,
    order_id = :order_id,
    customer_id = :customer_id,
    template_id = :template_id,
    owner_id = :owner_id,
    amount = :amount,
    standard_amount = :amount,
    has_special_terms = FALSE,
    content = :content,
    sign_method = 'E_SIGN',
    sign_status = :sign_status,
    status = :status,
    approved_at = :created_at,
    signed_at = :signed_at,
    is_deleted = FALSE,
    updated_by = 1,
    updated_at = :updated_at
WHERE id = :id
"""

_INSERT_C_PAYMENT_SQL = """
INSERT INTO c_payment_records (
    payment_no, order_id, customer_id, contract_id, owner_id, amount, pay_method,
    transaction_no, paid_at, status, is_deleted, created_by, updated_by, created_at, updated_at
)
VALUES (
    :payment_no, :order_id, :customer_id, :contract_id, :owner_id, :amount, 'wechat',
    :transaction_no, :paid_at, :status, FALSE, 1, 1, :created_at, :updated_at
)
"""

_UPDATE_C_PAYMENT_SQL = """
UPDATE c_payment_records
SET order_id = :order_id,
    customer_id = :customer_id,
    contract_id = :contract_id,
    owner_id = :owner_id,
    amount = :amount,
    pay_method = 'wechat',
    paid_at = :paid_at,
    status = :status,
    is_deleted = FALSE,
    updated_by = 1,
    updated_at = :updated_at
WHERE id = :id
"""
