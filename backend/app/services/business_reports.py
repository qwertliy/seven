from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, aliased

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedDepartment, UnifiedUser
from app.models.business import COrder, CrmBusinessEnrollmentStatistic


PRODUCT_FIELDS = [
    ("intermediate_count", "中消", "blue"),
    ("senior_count", "高消", "geekblue"),
    ("registered_count", "注消", "purple"),
    ("electrician_count", "电工", "cyan"),
    ("venue_count", "合场", "green"),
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


def _classify_certificate(order: COrder) -> str:
    """Classify one order into the fixed certificate buckets used by the report."""
    text = "".join([order.certificate_name or "", order.certificate_type or "", order.product_name or "", order.course_name or ""])
    if "电工" in text:
        return "electrician_count"
    if "注册" in text or "注消" in text:
        return "registered_count"
    if "高" in text or "高级" in text or "高消" in text:
        return "senior_count"
    if "合场" in text or "场地" in text or "实训" in text:
        return "venue_count"
    return "intermediate_count"


def _order_performance_amount(order: COrder) -> Decimal:
    """Return the amount used as enrollment performance for one order."""
    return _money(order.revenue_amount if order.revenue_amount is not None else order.paid_amount if order.paid_amount is not None else order.amount)


def _serialize_teacher_row(row: CrmBusinessEnrollmentStatistic) -> dict[str, Any]:
    """Serialize one teacher-level statistic row."""
    after_refund = _float_money(row.after_refund_amount)
    target = _float_money(row.target_amount)
    return {
        "key": f"teacher-{row.id}",
        "id": row.id,
        "department": row.department_name,
        "departmentId": row.department_id,
        "groupName": row.group_name,
        "groupId": row.group_id,
        "teacherId": row.teacher_id,
        "teacherName": row.teacher_name,
        "intermediateCount": row.intermediate_count,
        "seniorCount": row.senior_count,
        "registeredCount": row.registered_count,
        "electricianCount": row.electrician_count,
        "venueCount": row.venue_count,
        "venueAmount": _float_money(row.venue_amount),
        "studentCount": row.student_count,
        "orderCount": row.order_count,
        "performanceAmount": _float_money(row.performance_amount),
        "refundAmount": _float_money(row.refund_amount),
        "afterRefundAmount": after_refund,
        "targetAmount": target,
        "completionRate": (after_refund / target * 100) if target > 0 else 0,
        "syncedAt": row.synced_at.isoformat() if row.synced_at else None,
    }


def _sum(items: list[dict[str, Any]], key: str) -> float:
    """Sum one numeric key from serialized rows."""
    return float(sum(float(item.get(key) or 0) for item in items))


def _build_group_rows(rows: list[CrmBusinessEnrollmentStatistic]) -> list[dict[str, Any]]:
    """Build group-level rows from teacher-level statistic rows."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row.department_name, row.group_name)].append(_serialize_teacher_row(row))

    payload: list[dict[str, Any]] = []
    for (department_name, group_name), teachers in grouped.items():
        target_amount = _sum(teachers, "targetAmount")
        after_refund_amount = _sum(teachers, "afterRefundAmount")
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
) -> dict[str, Any]:
    """Return monthly business enrollment report from persisted statistics."""
    statistic_month, _, _ = _month_bounds(year, month)
    query = db.query(CrmBusinessEnrollmentStatistic).filter(
        CrmBusinessEnrollmentStatistic.stat_year == year,
        CrmBusinessEnrollmentStatistic.stat_month == month,
        CrmBusinessEnrollmentStatistic.is_deleted.is_(False),
    )
    if department:
        query = query.filter(CrmBusinessEnrollmentStatistic.department_name == department)
    if group_name:
        query = query.filter(CrmBusinessEnrollmentStatistic.group_name == group_name)
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(
            (CrmBusinessEnrollmentStatistic.teacher_name.ilike(like))
            | (CrmBusinessEnrollmentStatistic.department_name.ilike(like))
            | (CrmBusinessEnrollmentStatistic.group_name.ilike(like))
        )

    rows = query.order_by(CrmBusinessEnrollmentStatistic.after_refund_amount.desc(), CrmBusinessEnrollmentStatistic.id.asc()).all()
    groups = _build_group_rows(rows)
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
        {"key": key.replace("_count", "Count"), "label": label, "color": color, "total": int(_sum(groups, key.replace("_count", "Count")))}
        for key, label, color in PRODUCT_FIELDS
    ]
    last_synced_at = max((row.synced_at for row in rows if row.synced_at), default=None)
    return {
        "month": statistic_month,
        "summary": summary,
        "productSummaries": product_summaries,
        "groups": groups,
        "filterOptions": {
            "departments": sorted({row.department_name for row in rows if row.department_name}),
            "groups": sorted({row.group_name for row in rows if row.group_name}),
        },
        "lastSyncedAt": last_synced_at.isoformat() if last_synced_at else None,
    }


def sync_business_enrollment_statistics(db: Session, year: int, month: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Synchronize monthly business enrollment statistics from C orders."""
    statistic_month, start, end = _month_bounds(year, month)
    parent_department = aliased(UnifiedDepartment)
    teacher_id_expr = func.coalesce(COrder.recruiter_id, COrder.owner_id, COrder.created_by, 0)
    rows = (
        db.query(COrder, UnifiedUser, UnifiedDepartment, parent_department)
        .outerjoin(UnifiedUser, UnifiedUser.id == teacher_id_expr)
        .outerjoin(UnifiedDepartment, UnifiedDepartment.id == UnifiedUser.department_id)
        .outerjoin(parent_department, parent_department.id == UnifiedDepartment.parent_id)
        .filter(
            COrder.is_deleted.is_(False),
            COrder.order_effect_status == "VALID",
            COrder.paid_at.is_not(None),
            COrder.paid_at >= start,
            COrder.paid_at < end,
        )
        .all()
    )

    now = datetime.now(UTC)
    grouped: dict[int, dict[str, Any]] = {}
    for order, user, department, parent in rows:
        teacher_id = order.recruiter_id or order.owner_id or order.created_by or 0
        teacher_name = user.real_name if user else "未分配"
        group_id = department.id if department else None
        group_name = department.name if department else "未分组"
        department_id = parent.id if parent else group_id
        department_name = parent.name if parent else group_name
        item = grouped.setdefault(
            teacher_id,
            {
                "department_id": department_id,
                "department_name": department_name,
                "group_id": group_id,
                "group_name": group_name,
                "teacher_id": teacher_id,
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
                "source_order_ids": [],
            },
        )
        bucket = _classify_certificate(order)
        performance_amount = _order_performance_amount(order)
        refund_amount = -_money(order.refunded_amount)
        item[bucket] += 1
        if bucket == "venue_count":
            item["venue_amount"] += performance_amount
        item["student_count"] += 1
        item["order_count"] += 1
        item["performance_amount"] += performance_amount
        item["refund_amount"] += refund_amount
        item["source_order_ids"].append(order.id)

    existing = {
        int(row.teacher_id or 0): row
        for row in db.query(CrmBusinessEnrollmentStatistic).filter(
            CrmBusinessEnrollmentStatistic.stat_year == year,
            CrmBusinessEnrollmentStatistic.stat_month == month,
        )
    }
    touched_ids: set[int] = set()
    for teacher_id, item in grouped.items():
        row = existing.get(teacher_id) or CrmBusinessEnrollmentStatistic(stat_year=year, stat_month=month, statistic_month=statistic_month)
        row.department_id = item["department_id"]
        row.department_name = item["department_name"]
        row.group_id = item["group_id"]
        row.group_name = item["group_name"]
        row.teacher_id = item["teacher_id"]
        row.teacher_name = item["teacher_name"]
        row.intermediate_count = item["intermediate_count"]
        row.senior_count = item["senior_count"]
        row.registered_count = item["registered_count"]
        row.electrician_count = item["electrician_count"]
        row.venue_count = item["venue_count"]
        row.venue_amount = item["venue_amount"]
        row.student_count = item["student_count"]
        row.order_count = item["order_count"]
        row.performance_amount = item["performance_amount"]
        row.refund_amount = item["refund_amount"]
        row.after_refund_amount = item["performance_amount"] + item["refund_amount"]
        row.target_amount = row.target_amount or Decimal("0.00")
        row.source_order_ids = item["source_order_ids"]
        row.synced_at = now
        row.synced_by = current_user.id
        row.is_deleted = False
        row.updated_by = current_user.id
        if row.id is None:
            row.created_by = current_user.id
        db.add(row)
        db.flush()
        touched_ids.add(row.id)

    for row in existing.values():
        if row.id not in touched_ids:
            row.is_deleted = True
            row.updated_by = current_user.id
            db.add(row)

    db.commit()
    set_audit_target("crm_business_enrollment_statistics", None, statistic_month)
    set_audit_content(f"手动统计业务报表【{statistic_month}】，来源订单{len(rows)}单，生成{len(grouped)}行招生统计")
    set_audit_diff({"month": statistic_month, "sourceOrderCount": len(rows), "statisticRowCount": len(grouped)})
    return get_business_enrollment_report(db, year, month)
