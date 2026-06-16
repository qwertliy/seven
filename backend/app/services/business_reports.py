from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, aliased

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import SystemConfig, UnifiedDepartment, UnifiedUser
from app.models.business import COrder
from app.models.certificate import Certificate, WorkLevel, WorkType
from app.services.recruitment_targets import get_user_target_amount_map


PRODUCT_FIELDS = [
    ("intermediate_count", "中消", "blue"),
    ("senior_count", "高消", "geekblue"),
    ("registered_count", "注消", "purple"),
    ("electrician_count", "电工", "cyan"),
    ("venue_count", "合场", "green"),
]

PRODUCT_KEY_MAP = {
    "intermediateCount": "intermediate_count",
    "seniorCount": "senior_count",
    "registeredCount": "registered_count",
    "electricianCount": "electrician_count",
    "venueCount": "venue_count",
}

DEFAULT_KEYWORDS = {
    "intermediate_count": [],
    "senior_count": ["高级", "高消"],
    "registered_count": ["注册", "注消", "注销"],
    "electrician_count": ["电工"],
    "venue_count": ["合场", "场地", "实训"],
}
DEFAULT_BUCKET = "intermediate_count"
BUSINESS_REPORT_WORK_TYPE_CONFIG_KEY = "crm.business_report.work_type_settings"
BUSINESS_REPORT_WORK_TYPE_CONFIG_NAME = "招生看板统计工种"
DEFAULT_BUSINESS_REPORT_WORK_TYPE_NAMES = [
    "中级消防设施操作员",
    "高级消防设施操作员",
    "电工",
]


def _month_bounds(year: int, month: int) -> tuple[str, str, str]:
    """Return statistic month text and inclusive/exclusive paid_at boundaries."""
    if year < 2000 or year > 2100 or month < 1 or month > 12:
        raise AppError("CRM-BUSINESS-REPORT-001", "统计年月不正确", 400)
    statistic_month = f"{year:04d}-{month:02d}"
    next_year = year + 1 if month == 12 else year
    next_month = 1 if month == 12 else month + 1
    return statistic_month, f"{statistic_month}-01", f"{next_year:04d}-{next_month:02d}-01"


def _money(value: object | None) -> Decimal:
    """Convert one nullable numeric value to Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def _float_money(value: object | None) -> float:
    """Serialize one nullable numeric value as float."""
    return float(value or 0)


def _split_keywords(value: object | None) -> list[str]:
    """Split configured keyword text into non-empty keywords."""
    if not isinstance(value, str):
        return []
    return [item.strip() for item in value.replace("，", "/").replace(",", "/").split("/") if item.strip()]


def _normalize_work_type_names(values: object | None) -> list[str]:
    """Normalize configured work type names into a unique ordered list."""
    items: list[Any] = []
    if isinstance(values, str) and values.strip():
        try:
            parsed = json.loads(values)
            items = parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            items = []
    elif isinstance(values, list):
        items = values

    normalized: list[str] = []
    for item in items:
        name = str(item).strip()
        if name and name not in normalized:
            normalized.append(name)
    return normalized


def _load_business_report_work_type_names(db: Session) -> list[str]:
    """Load configured business-report work type names from system config."""
    row = (
        db.query(SystemConfig)
        .filter(
            SystemConfig.config_key == BUSINESS_REPORT_WORK_TYPE_CONFIG_KEY,
            SystemConfig.status == "ACTIVE",
        )
        .first()
    )
    if row is None:
        return DEFAULT_BUSINESS_REPORT_WORK_TYPE_NAMES.copy()
    normalized = _normalize_work_type_names(row.config_value)
    return normalized or DEFAULT_BUSINESS_REPORT_WORK_TYPE_NAMES.copy()


def _save_business_report_work_type_names(db: Session, work_type_names: list[str], current_user: UnifiedUser) -> list[str]:
    """Persist configured business-report work type names into system config."""
    normalized = _normalize_work_type_names(work_type_names)
    if not normalized:
        raise AppError("CRM-BUSINESS-REPORT-002", "请至少选择一个统计工种", 400)

    row = db.query(SystemConfig).filter(SystemConfig.config_key == BUSINESS_REPORT_WORK_TYPE_CONFIG_KEY).first()
    payload = json.dumps(normalized, ensure_ascii=False)
    if row is None:
        row = SystemConfig(
            config_key=BUSINESS_REPORT_WORK_TYPE_CONFIG_KEY,
            config_name=BUSINESS_REPORT_WORK_TYPE_CONFIG_NAME,
            config_value=payload,
            status="ACTIVE",
            is_encrypted=False,
            created_by=current_user.id,
            updated_by=current_user.id,
        )
    else:
        row.config_name = BUSINESS_REPORT_WORK_TYPE_CONFIG_NAME
        row.config_value = payload
        row.status = "ACTIVE"
        row.is_encrypted = False
        row.updated_by = current_user.id
    db.add(row)
    db.commit()
    return normalized


def _normalize_work_type_settings(work_types: object | None = None) -> list[dict[str, Any]]:
    """Normalize frontend work-type settings for report classification and summaries."""
    raw_items: list[Any] = []
    if isinstance(work_types, str) and work_types.strip():
        try:
            parsed = json.loads(work_types)
            raw_items = parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            raw_items = []
    elif isinstance(work_types, list):
        raw_items = work_types

    fallback_by_key = {
        key: {"key": key, "label": label, "color": color, "keywords": DEFAULT_KEYWORDS.get(key, [])}
        for key, label, color in PRODUCT_FIELDS
    }
    normalized_by_key = fallback_by_key.copy()
    for raw_item in raw_items:
        if not isinstance(raw_item, dict):
            continue
        raw_key = raw_item.get("key")
        backend_key = PRODUCT_KEY_MAP.get(raw_key, raw_key)
        if backend_key not in fallback_by_key:
            continue
        fallback = fallback_by_key[backend_key]
        normalized_by_key[backend_key] = {
            "key": backend_key,
            "label": raw_item.get("label") or fallback["label"],
            "color": raw_item.get("color") or fallback["color"],
            "keywords": _split_keywords(raw_item.get("keywords")) or fallback["keywords"],
        }

    ordered: list[dict[str, Any]] = []
    for key, _label, _color in PRODUCT_FIELDS:
        item = normalized_by_key[key]
        if key == DEFAULT_BUCKET:
            item = {**item, "keywords": []}
        ordered.append(item)
    return ordered


def _classify_order_work_type(
    order: COrder,
    work_type_name: str | None = None,
    work_level_name: str | None = None,
    work_type_settings: list[dict[str, Any]] | None = None,
) -> str:
    """Classify one order into the report buckets by work type and level."""
    text = "".join(
        [
            work_type_name or "",
            work_level_name or "",
            order.certificate_name or "",
            order.certificate_type or "",
            order.product_name or "",
            order.course_name or "",
        ]
    )
    if work_type_settings:
        for item in work_type_settings:
            key = item["key"]
            if key == DEFAULT_BUCKET:
                continue
            if any(keyword and keyword in text for keyword in item.get("keywords", [])):
                return key
        return DEFAULT_BUCKET
    if "合场" in text or "场地" in text or "实训" in text:
        return "venue_count"
    if "电工" in text:
        return "electrician_count"
    if "注册" in text or "注消" in text or "注销" in text:
        return "registered_count"
    if "消防设施操作员" in text and ("高级" in text or "高消" in text):
        return "senior_count"
    if "高级" in text or "高消" in text:
        return "senior_count"
    return "intermediate_count"



def _match_report_work_type_name(text: str, selected_names: list[str]) -> str | None:
    """Match one order text to a configured report work type name."""
    if not selected_names:
        return None
    for name in selected_names:
        if not name:
            continue
        if name in text:
            return name
        if "消防设施操作员" in name and "消防设施操作员" in text:
            return name
    return selected_names[0]



def _order_performance_amount(order: COrder) -> Decimal:
    """Return the amount used as enrollment performance for one order."""
    return _money(order.revenue_amount if order.revenue_amount is not None else order.paid_amount if order.paid_amount is not None else order.amount)


def _serialize_teacher_row(row: dict[str, Any]) -> dict[str, Any]:
    """Serialize one teacher-level dynamic statistic row."""
    after_refund = _float_money(row["after_refund_amount"])
    target = _float_money(row["target_amount"])
    teacher_id = row["teacher_id"]
    work_type_counts = row.get("work_type_counts", {})
    return {
        "key": f"teacher-{teacher_id}",
        "id": teacher_id,
        "department": row["department_name"],
        "departmentId": row["department_id"],
        "groupName": row["group_name"],
        "groupId": row["group_id"],
        "teacherId": teacher_id,
        "teacherName": row["teacher_name"],
        "intermediateCount": row["intermediate_count"],
        "seniorCount": row["senior_count"],
        "registeredCount": row["registered_count"],
        "electricianCount": row["electrician_count"],
        "venueCount": row["venue_count"],
        "venueAmount": _float_money(row["venue_amount"]),
        "studentCount": row["student_count"],
        "orderCount": row["order_count"],
        "performanceAmount": _float_money(row["performance_amount"]),
        "refundAmount": _float_money(row["refund_amount"]),
        "afterRefundAmount": after_refund,
        "targetAmount": target,
        "completionRate": (after_refund / target * 100) if target > 0 else 0,
        "workTypeCounts": [
            {"name": name, "total": total}
            for name, total in sorted(work_type_counts.items(), key=lambda item: item[0])
            if total
        ],
        "syncedAt": None,
    }


def _sum(items: list[dict[str, Any]], key: str) -> float:
    """Sum one numeric key from serialized rows."""
    return float(sum(float(item.get(key) or 0) for item in items))


def _build_group_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build group-level rows from teacher-level statistic rows."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row["department_name"], row["group_name"])].append(_serialize_teacher_row(row))

    payload: list[dict[str, Any]] = []
    for (department_name, group_name), teachers in grouped.items():
        target_amount = _sum(teachers, "targetAmount")
        after_refund_amount = _sum(teachers, "afterRefundAmount")
        work_type_counts: dict[str, int] = defaultdict(int)
        for teacher in teachers:
            for item in teacher.get("workTypeCounts", []):
                work_type_counts[str(item.get("name") or "")] += int(item.get("total") or 0)
        payload.append(
            {
                "key": f"{department_name}-{group_name}",
                "department": department_name,
                "groupName": group_name,
                "teacherCount": len(teachers),
                "intermediateCount": int(_sum(teachers, "intermediateCount")),
                "seniorCount": int(_sum(teachers, "seniorCount")),
                "registeredCount": int(_sum(teachers, "registeredCount")),
                "electricianCount": int(_sum(teachers, "electricianCount")),
                "venueCount": int(_sum(teachers, "venueCount")),
                "venueAmount": _sum(teachers, "venueAmount"),
                "studentCount": int(_sum(teachers, "studentCount")),
                "orderCount": int(_sum(teachers, "orderCount")),
                "performanceAmount": _sum(teachers, "performanceAmount"),
                "refundAmount": _sum(teachers, "refundAmount"),
                "afterRefundAmount": after_refund_amount,
                "targetAmount": target_amount,
                "completionRate": (after_refund_amount / target_amount * 100) if target_amount > 0 else 0,
                "differenceAmount": after_refund_amount - target_amount,
                "workTypeCounts": [
                    {"name": name, "total": total}
                    for name, total in sorted(work_type_counts.items(), key=lambda item: item[0])
                    if name
                ],
                "teachers": sorted(teachers, key=lambda item: item["afterRefundAmount"], reverse=True),
            }
        )
    return sorted(payload, key=lambda item: item["afterRefundAmount"], reverse=True)


def get_business_enrollment_report(
    db: Session,
    year: int,
    month: int,
    department: str | None = None,
    group_name: str | None = None,
    keyword: str | None = None,
    selected_names: object | None = None,
    work_types: object | None = None,
) -> dict[str, Any]:
    """Return monthly business enrollment report by calculating orders in real time."""
    statistic_month, start, end = _month_bounds(year, month)
    work_type_settings = _normalize_work_type_settings(work_types)
    selected_work_type_names = _normalize_work_type_names(selected_names) or _load_business_report_work_type_names(db)
    target_amount_map = get_user_target_amount_map(db, year, month)
    parent_department = aliased(UnifiedDepartment)
    teacher_id_expr = func.coalesce(COrder.recruiter_id, COrder.owner_id, COrder.created_by, 0)
    query = (
        db.query(COrder, UnifiedUser, UnifiedDepartment, parent_department, Certificate, WorkType, WorkLevel)
        .outerjoin(UnifiedUser, UnifiedUser.id == teacher_id_expr)
        .outerjoin(UnifiedDepartment, UnifiedDepartment.id == UnifiedUser.department_id)
        .outerjoin(parent_department, parent_department.id == UnifiedDepartment.parent_id)
        .outerjoin(Certificate, Certificate.id == COrder.certificate_id)
        .outerjoin(WorkType, WorkType.id == Certificate.work_type_id)
        .outerjoin(WorkLevel, WorkLevel.id == Certificate.work_level_id)
        .filter(
            COrder.is_deleted.is_(False),
            COrder.order_effect_status == "VALID",
            COrder.paid_at.is_not(None),
            COrder.paid_at >= start,
            COrder.paid_at < end,
        )
    )
    rows = query.all()
    grouped: dict[int, dict[str, Any]] = {}
    selected_counts = {name: 0 for name in selected_work_type_names}
    for order, user, group, parent_department_row, _certificate, work_type, work_level in rows:
        teacher_id = order.recruiter_id or order.owner_id or order.created_by or 0
        teacher_name = user.real_name if user else "未分配"
        group_id = group.id if group else None
        group_name_value = group.name if group else "未分组"
        department_id = parent_department_row.id if parent_department_row else group_id
        department_name = parent_department_row.name if parent_department_row else group_name_value
        item = grouped.setdefault(
            int(teacher_id),
            {
                "department_id": department_id,
                "department_name": department_name,
                "group_id": group_id,
                "group_name": group_name_value,
                "teacher_id": int(teacher_id),
                "teacher_name": teacher_name,
                "intermediate_count": 0,
                "senior_count": 0,
                "registered_count": 0,
                "electrician_count": 0,
                "venue_count": 0,
                "venue_amount": Decimal("0.00"),
                "student_count": 0,
                "order_count": 0,
                "performance_amount": Decimal("0.00"),
                "refund_amount": Decimal("0.00"),
                "after_refund_amount": Decimal("0.00"),
                "target_amount": target_amount_map.get(int(teacher_id), Decimal("0.00")),
                "work_type_counts": defaultdict(int),
            },
        )
        text = "".join(
            [
                work_type.name if work_type else "",
                work_level.name if work_level else "",
                order.certificate_name or "",
                order.certificate_type or "",
                order.product_name or "",
                order.course_name or "",
            ]
        )
        selected_name = _match_report_work_type_name(text, selected_work_type_names)
        if selected_name:
            selected_counts[selected_name] = selected_counts.get(selected_name, 0) + 1
            item["work_type_counts"][selected_name] = item["work_type_counts"].get(selected_name, 0) + 1
        bucket = _classify_order_work_type(
            order,
            work_type.name if work_type else None,
            work_level.name if work_level else None,
            work_type_settings,
        )
        performance_amount = _order_performance_amount(order)
        refund_amount = -_money(order.refunded_amount)
        item[bucket] += 1
        if bucket == "venue_count":
            item["venue_amount"] += performance_amount
        item["student_count"] += 1
        item["order_count"] += 1
        item["performance_amount"] += performance_amount
        item["refund_amount"] += refund_amount
        item["after_refund_amount"] = item["performance_amount"] + item["refund_amount"]

    teacher_rows = list(grouped.values())
    if department:
        teacher_rows = [row for row in teacher_rows if row["department_name"] == department]
    if group_name:
        teacher_rows = [row for row in teacher_rows if row["group_name"] == group_name]
    if keyword:
        search_text = keyword.strip()
        teacher_rows = [
            row
            for row in teacher_rows
            if search_text in row["teacher_name"] or search_text in row["department_name"] or search_text in row["group_name"]
        ]

    groups = _build_group_rows(teacher_rows)
    summary = {
        "studentCount": int(_sum(groups, "studentCount")),
        "teacherCount": sum(int(item["teacherCount"]) for item in groups),
        "performanceAmount": _sum(groups, "performanceAmount"),
        "refundAmount": _sum(groups, "refundAmount"),
        "afterRefundAmount": _sum(groups, "afterRefundAmount"),
        "targetAmount": _sum(groups, "targetAmount"),
    }
    summary["completionRate"] = (summary["afterRefundAmount"] / summary["targetAmount"] * 100) if summary["targetAmount"] > 0 else 0
    product_summaries = [
        {
            "key": name,
            "label": name,
            "color": "blue" if index == 0 else "geekblue" if index == 1 else "cyan",
            "total": int(selected_counts.get(name, 0)),
        }
        for index, name in enumerate(selected_work_type_names)
    ]
    return {
        "month": statistic_month,
        "summary": summary,
        "productSummaries": product_summaries,
        "groups": groups,
        "filterOptions": {
            "departments": sorted({row["department_name"] for row in teacher_rows if row["department_name"]}),
            "groups": sorted({row["group_name"] for row in teacher_rows if row["group_name"]}),
        },
        "lastSyncedAt": datetime.now(UTC).isoformat(),
    }



def sync_business_enrollment_statistics(
    db: Session,
    year: int,
    month: int,
    current_user: UnifiedUser,
    selected_names: object | None = None,
    work_types: object | None = None,
) -> dict[str, Any]:
    """Refresh monthly business enrollment report without persisting statistic rows."""
    statistic_month, _start, _end = _month_bounds(year, month)
    report = get_business_enrollment_report(db, year, month, selected_names=selected_names, work_types=work_types)
    set_audit_target("crm_business_enrollment_statistics", None, statistic_month)
    set_audit_content(f"手动刷新业务报表【{statistic_month}】，按订单实时计算招生看板数据")
    set_audit_diff(
        {
            "month": statistic_month,
            "source": "REALTIME_ORDER",
            "groupCount": len(report.get("groups", [])),
            "studentCount": report.get("summary", {}).get("studentCount", 0),
        }
    )
    _ = current_user
    return report


def get_business_report_work_type_settings(db: Session) -> dict[str, Any]:
    """Return business report work type settings for the CRM page."""
    selected_names = _load_business_report_work_type_names(db)
    items = (
        db.query(WorkType)
        .filter(WorkType.is_deleted.is_(False), WorkType.status == "ACTIVE")
        .order_by(WorkType.sort.asc(), WorkType.id.asc())
        .all()
    )
    item_names = [item.name for item in items]
    default_selected_names = [name for name in DEFAULT_BUSINESS_REPORT_WORK_TYPE_NAMES if name in item_names]
    if not default_selected_names:
        default_selected_names = DEFAULT_BUSINESS_REPORT_WORK_TYPE_NAMES.copy()
    selected_set = set(selected_names)
    return {
        "items": [
            {
                "id": item.id,
                "name": item.name,
                "code": item.code,
                "sort": item.sort,
                "selected": item.name in selected_set,
            }
            for item in items
        ],
        "selectedNames": selected_names,
        "defaultSelectedNames": default_selected_names,
    }


def update_business_report_work_type_settings(
    db: Session,
    selected_names: list[str],
    current_user: UnifiedUser,
) -> dict[str, Any]:
    """Update business report work type settings and return the refreshed snapshot."""
    normalized = _save_business_report_work_type_names(db, selected_names, current_user)
    set_audit_target("system_config", BUSINESS_REPORT_WORK_TYPE_CONFIG_KEY, BUSINESS_REPORT_WORK_TYPE_CONFIG_NAME)
    set_audit_content(f"设置招生看板统计工种：{'、'.join(normalized)}")
    set_audit_diff({"selectedNames": normalized})
    return get_business_report_work_type_settings(db)
