from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import OperationCoupon


COUPON_TYPES = {"FULL_REDUCTION", "DISCOUNT", "CASH"}
DISCOUNT_TYPES = {"AMOUNT", "PERCENT"}
THRESHOLD_TYPES = {"ORDER_AMOUNT", "NO_THRESHOLD"}
CHINA_TZ = ZoneInfo("Asia/Shanghai")


FIXTURE_COUPONS: list[dict[str, Any]] = [
    {"id": 1, "couponNo": "YHQ202607150001", "couponName": "新用户专享券", "couponType": "FULL_REDUCTION", "discountType": "AMOUNT", "amountValue": 100, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 1000, "issuedQuantity": 500, "usedQuantity": 328, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-01-01T00:00:00+08:00", "validEnd": "2026-06-30T23:59:59+08:00", "ruleConfig": None, "description": "新用户报名满1000减100", "createdAt": "2026-05-20T09:10:00+08:00"},
    {"id": 2, "couponNo": "YHQ202607150002", "couponName": "消课课程专享", "couponType": "DISCOUNT", "discountType": "PERCENT", "amountValue": 9, "thresholdType": "NO_THRESHOLD", "thresholdAmount": None, "issuedQuantity": 200, "usedQuantity": 156, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-03-01T00:00:00+08:00", "validEnd": "2026-04-30T23:59:59+08:00", "ruleConfig": None, "description": "消课课程专享9折", "createdAt": "2026-05-18T14:20:00+08:00"},
    {"id": 3, "couponNo": "YHQ202607150003", "couponName": "春节特惠券", "couponType": "CASH", "discountType": "AMOUNT", "amountValue": 200, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 2000, "issuedQuantity": 100, "usedQuantity": 100, "status": "EXPIRED", "enabled": True, "validStart": "2026-01-20T00:00:00+08:00", "validEnd": "2026-02-20T23:59:59+08:00", "ruleConfig": None, "description": "春节报名抵扣200元", "createdAt": "2026-05-16T16:30:00+08:00"},
    {"id": 4, "couponNo": "YHQ202607150004", "couponName": "暑期冲刺满减券", "couponType": "FULL_REDUCTION", "discountType": "AMOUNT", "amountValue": 150, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 1500, "issuedQuantity": 360, "usedQuantity": 188, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-06-01T00:00:00+08:00", "validEnd": "2026-08-31T23:59:59+08:00", "ruleConfig": None, "description": "暑期冲刺班满1500减150", "createdAt": "2026-05-14T10:20:00+08:00"},
    {"id": 5, "couponNo": "YHQ202607150005", "couponName": "老学员续费券", "couponType": "CASH", "discountType": "AMOUNT", "amountValue": 80, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 800, "issuedQuantity": 280, "usedQuantity": 96, "status": "ISSUED", "enabled": True, "validStart": "2026-04-15T00:00:00+08:00", "validEnd": "2026-07-31T23:59:59+08:00", "ruleConfig": None, "description": "老学员续费抵扣80元", "createdAt": "2026-05-12T15:10:00+08:00"},
    {"id": 6, "couponNo": "YHQ202607150006", "couponName": "企业团报折扣券", "couponType": "DISCOUNT", "discountType": "PERCENT", "amountValue": 8.8, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 3000, "issuedQuantity": 120, "usedQuantity": 54, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-05-01T00:00:00+08:00", "validEnd": "2026-08-30T23:59:59+08:00", "ruleConfig": None, "description": "企业团报8.8折", "createdAt": "2026-05-10T09:00:00+08:00"},
    {"id": 7, "couponNo": "YHQ202607150007", "couponName": "报名立减券", "couponType": "FULL_REDUCTION", "discountType": "AMOUNT", "amountValue": 50, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 500, "issuedQuantity": 800, "usedQuantity": 420, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-05-05T00:00:00+08:00", "validEnd": "2026-07-30T23:59:59+08:00", "ruleConfig": None, "description": "报名订单满500减50", "createdAt": "2026-05-08T11:30:00+08:00"},
    {"id": 8, "couponNo": "YHQ202607150008", "couponName": "就业班专属券", "couponType": "CASH", "discountType": "AMOUNT", "amountValue": 300, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 3500, "issuedQuantity": 90, "usedQuantity": 36, "status": "ISSUED", "enabled": True, "validStart": "2026-04-20T00:00:00+08:00", "validEnd": "2026-09-15T23:59:59+08:00", "ruleConfig": None, "description": "就业班专属抵扣300元", "createdAt": "2026-05-06T17:45:00+08:00"},
    {"id": 9, "couponNo": "YHQ202607150009", "couponName": "技能提升折扣券", "couponType": "DISCOUNT", "discountType": "PERCENT", "amountValue": 9.5, "thresholdType": "NO_THRESHOLD", "thresholdAmount": None, "issuedQuantity": 260, "usedQuantity": 88, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-05-18T00:00:00+08:00", "validEnd": "2026-08-18T23:59:59+08:00", "ruleConfig": None, "description": "技能提升课程9.5折", "createdAt": "2026-05-04T13:20:00+08:00"},
    {"id": 10, "couponNo": "YHQ202607150010", "couponName": "认证考试报名券", "couponType": "FULL_REDUCTION", "discountType": "AMOUNT", "amountValue": 120, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 1200, "issuedQuantity": 180, "usedQuantity": 61, "status": "ISSUED", "enabled": True, "validStart": "2026-06-10T00:00:00+08:00", "validEnd": "2026-10-10T23:59:59+08:00", "ruleConfig": None, "description": "认证考试报名满1200减120", "createdAt": "2026-05-02T08:30:00+08:00"},
    {"id": 11, "couponNo": "YHQ202607150011", "couponName": "会员日满减券", "couponType": "FULL_REDUCTION", "discountType": "AMOUNT", "amountValue": 60, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 600, "issuedQuantity": 420, "usedQuantity": 140, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-06-18T00:00:00+08:00", "validEnd": "2026-07-18T23:59:59+08:00", "ruleConfig": None, "description": "会员日满600减60", "createdAt": "2026-04-30T09:30:00+08:00"},
    {"id": 12, "couponNo": "YHQ202607150012", "couponName": "开班福利券", "couponType": "CASH", "discountType": "AMOUNT", "amountValue": 180, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 1800, "issuedQuantity": 160, "usedQuantity": 77, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-06-01T00:00:00+08:00", "validEnd": "2026-09-01T23:59:59+08:00", "ruleConfig": None, "description": "开班福利抵扣180元", "createdAt": "2026-04-28T16:10:00+08:00"},
    {"id": 13, "couponNo": "YHQ202607150013", "couponName": "线上课程折扣券", "couponType": "DISCOUNT", "discountType": "PERCENT", "amountValue": 9.2, "thresholdType": "NO_THRESHOLD", "thresholdAmount": None, "issuedQuantity": 320, "usedQuantity": 126, "status": "ISSUED", "enabled": True, "validStart": "2026-05-25T00:00:00+08:00", "validEnd": "2026-08-25T23:59:59+08:00", "ruleConfig": None, "description": "线上课程9.2折", "createdAt": "2026-04-26T10:20:00+08:00"},
    {"id": 14, "couponNo": "YHQ202607150014", "couponName": "复购专享券", "couponType": "FULL_REDUCTION", "discountType": "AMOUNT", "amountValue": 90, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 900, "issuedQuantity": 240, "usedQuantity": 68, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-06-05T00:00:00+08:00", "validEnd": "2026-09-05T23:59:59+08:00", "ruleConfig": None, "description": "复购订单满900减90", "createdAt": "2026-04-24T14:05:00+08:00"},
    {"id": 15, "couponNo": "YHQ202607150015", "couponName": "校区拉新券", "couponType": "CASH", "discountType": "AMOUNT", "amountValue": 70, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 700, "issuedQuantity": 500, "usedQuantity": 203, "status": "ISSUED", "enabled": True, "validStart": "2026-04-01T00:00:00+08:00", "validEnd": "2026-07-20T23:59:59+08:00", "ruleConfig": None, "description": "校区拉新抵扣70元", "createdAt": "2026-04-22T12:00:00+08:00"},
    {"id": 16, "couponNo": "YHQ202607150016", "couponName": "高阶班满减券", "couponType": "FULL_REDUCTION", "discountType": "AMOUNT", "amountValue": 260, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 3200, "issuedQuantity": 100, "usedQuantity": 34, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-05-10T00:00:00+08:00", "validEnd": "2026-08-10T23:59:59+08:00", "ruleConfig": None, "description": "高阶班满3200减260", "createdAt": "2026-04-20T16:40:00+08:00"},
    {"id": 17, "couponNo": "YHQ202607150017", "couponName": "周末体验券", "couponType": "DISCOUNT", "discountType": "PERCENT", "amountValue": 8.5, "thresholdType": "NO_THRESHOLD", "thresholdAmount": None, "issuedQuantity": 300, "usedQuantity": 98, "status": "EXPIRED", "enabled": True, "validStart": "2026-02-01T00:00:00+08:00", "validEnd": "2026-03-01T23:59:59+08:00", "ruleConfig": None, "description": "周末体验课程8.5折", "createdAt": "2026-04-18T11:10:00+08:00"},
    {"id": 18, "couponNo": "YHQ202607150018", "couponName": "二建冲刺券", "couponType": "CASH", "discountType": "AMOUNT", "amountValue": 220, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 2500, "issuedQuantity": 140, "usedQuantity": 49, "status": "ISSUED", "enabled": True, "validStart": "2026-05-15T00:00:00+08:00", "validEnd": "2026-08-15T23:59:59+08:00", "ruleConfig": None, "description": "二建冲刺抵扣220元", "createdAt": "2026-04-16T09:50:00+08:00"},
    {"id": 19, "couponNo": "YHQ202607150019", "couponName": "消防专场券", "couponType": "FULL_REDUCTION", "discountType": "AMOUNT", "amountValue": 130, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 1600, "issuedQuantity": 210, "usedQuantity": 72, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-06-12T00:00:00+08:00", "validEnd": "2026-09-12T23:59:59+08:00", "ruleConfig": None, "description": "消防专场满1600减130", "createdAt": "2026-04-14T18:25:00+08:00"},
    {"id": 20, "couponNo": "YHQ202607150020", "couponName": "资料包抵扣券", "couponType": "CASH", "discountType": "AMOUNT", "amountValue": 30, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 300, "issuedQuantity": 600, "usedQuantity": 260, "status": "ISSUED", "enabled": True, "validStart": "2026-04-10T00:00:00+08:00", "validEnd": "2026-07-10T23:59:59+08:00", "ruleConfig": None, "description": "资料包抵扣30元", "createdAt": "2026-04-12T13:30:00+08:00"},
    {"id": 21, "couponNo": "YHQ202607150021", "couponName": "社群转介绍券", "couponType": "FULL_REDUCTION", "discountType": "AMOUNT", "amountValue": 110, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 1100, "issuedQuantity": 260, "usedQuantity": 93, "status": "IN_PROGRESS", "enabled": True, "validStart": "2026-06-20T00:00:00+08:00", "validEnd": "2026-09-20T23:59:59+08:00", "ruleConfig": None, "description": "社群转介绍满1100减110", "createdAt": "2026-04-10T10:00:00+08:00"},
    {"id": 22, "couponNo": "YHQ202607150022", "couponName": "老带新折扣券", "couponType": "DISCOUNT", "discountType": "PERCENT", "amountValue": 9, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 1000, "issuedQuantity": 220, "usedQuantity": 75, "status": "ISSUED", "enabled": True, "validStart": "2026-05-01T00:00:00+08:00", "validEnd": "2026-08-01T23:59:59+08:00", "ruleConfig": None, "description": "老带新报名9折", "createdAt": "2026-04-08T15:35:00+08:00"},
    {"id": 23, "couponNo": "YHQ202607150023", "couponName": "春季体验券", "couponType": "CASH", "discountType": "AMOUNT", "amountValue": 40, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 400, "issuedQuantity": 380, "usedQuantity": 380, "status": "EXPIRED", "enabled": True, "validStart": "2026-03-01T00:00:00+08:00", "validEnd": "2026-03-31T23:59:59+08:00", "ruleConfig": None, "description": "春季体验抵扣40元", "createdAt": "2026-04-06T09:40:00+08:00"},
    {"id": 24, "couponNo": "YHQ202607150024", "couponName": "女神节折扣券", "couponType": "DISCOUNT", "discountType": "PERCENT", "amountValue": 8.8, "thresholdType": "NO_THRESHOLD", "thresholdAmount": None, "issuedQuantity": 180, "usedQuantity": 180, "status": "EXPIRED", "enabled": True, "validStart": "2026-03-05T00:00:00+08:00", "validEnd": "2026-03-12T23:59:59+08:00", "ruleConfig": None, "description": "女神节课程8.8折", "createdAt": "2026-04-04T17:30:00+08:00"},
    {"id": 25, "couponNo": "YHQ202607150025", "couponName": "元旦报名券", "couponType": "FULL_REDUCTION", "discountType": "AMOUNT", "amountValue": 100, "thresholdType": "ORDER_AMOUNT", "thresholdAmount": 1000, "issuedQuantity": 300, "usedQuantity": 300, "status": "EXPIRED", "enabled": True, "validStart": "2026-01-01T00:00:00+08:00", "validEnd": "2026-01-10T23:59:59+08:00", "ruleConfig": None, "description": "元旦报名满1000减100", "createdAt": "2026-04-02T08:20:00+08:00"},
]

MEMORY_COUPONS: list[dict[str, Any]] = [dict(item) for item in FIXTURE_COUPONS]


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _clean_text(value: str | None) -> str:
    """Trim one optional text value."""
    return (value or "").strip()


def _serialize_timestamp(value: object | None) -> str | None:
    """Serialize database datetime values to API strings."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _to_float(value: object | None) -> float | None:
    """Convert numeric database values to JSON-friendly floats."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def _coupon_no(record_id: int, now: datetime | None = None) -> str:
    """Generate a readable coupon number with business meaning."""
    current = now or _now()
    return f"YHQ{current.astimezone(CHINA_TZ).strftime('%Y%m%d')}{record_id:06d}"


def _aware_datetime(value: datetime) -> datetime:
    """Normalize naive datetimes before comparing them."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _computed_status(item: OperationCoupon) -> str:
    """Return the display status for one coupon."""
    stored_status = (item.status or "IN_PROGRESS").upper()
    if stored_status in {"IN_PROGRESS", "ISSUED", "EXPIRED", "PAUSED"}:
        return stored_status
    return "IN_PROGRESS"


def _serialize_coupon(item: OperationCoupon) -> dict[str, Any]:
    """Serialize one coupon record for the admin frontend."""
    return {
        "id": item.id,
        "couponNo": item.coupon_no,
        "couponName": item.coupon_name,
        "couponType": item.coupon_type,
        "discountType": item.discount_type,
        "amountValue": _to_float(item.amount_value) or 0,
        "thresholdType": item.threshold_type,
        "thresholdAmount": _to_float(item.threshold_amount),
        "issuedQuantity": item.issued_quantity,
        "usedQuantity": item.used_quantity,
        "status": _computed_status(item),
        "enabled": (item.status or "").upper() != "PAUSED",
        "validStart": _serialize_timestamp(item.valid_start),
        "validEnd": _serialize_timestamp(item.valid_end),
        "ruleConfig": item.rule_config,
        "description": item.description,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def _serialize_fixture_coupon(item: dict[str, Any]) -> dict[str, Any]:
    """Return one in-memory coupon record in API shape."""
    return dict(item)


def _build_stats(items: list[dict[str, Any]]) -> dict[str, int]:
    """Build coupon status statistics from coupon records."""
    statuses = [str(item.get("status") or "IN_PROGRESS").upper() for item in items]
    return {
        "total": len(items),
        "inProgress": sum(1 for status in statuses if status == "IN_PROGRESS"),
        "issued": sum(1 for status in statuses if status == "ISSUED"),
        "expired": sum(1 for status in statuses if status == "EXPIRED"),
    }


def _seed_coupon_fixtures(db: Session) -> None:
    """Restore the original coupon rows when the persistence table is empty."""
    existing_count = db.query(OperationCoupon).filter(OperationCoupon.is_deleted.is_(False)).count()
    if existing_count:
        return
    for item in FIXTURE_COUPONS:
        coupon = OperationCoupon(
            coupon_no=str(item["couponNo"]),
            coupon_name=str(item["couponName"]),
            coupon_type=str(item["couponType"]),
            discount_type=str(item["discountType"]),
            amount_value=float(item["amountValue"]),
            threshold_type=str(item["thresholdType"]),
            threshold_amount=item["thresholdAmount"],
            issued_quantity=int(item["issuedQuantity"]),
            used_quantity=int(item["usedQuantity"]),
            status=str(item["status"]),
            valid_start=datetime.fromisoformat(str(item["validStart"])),
            valid_end=datetime.fromisoformat(str(item["validEnd"])),
            rule_config=item.get("ruleConfig"),
            description=item.get("description"),
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
        coupon.created_at = datetime.fromisoformat(str(item["createdAt"]))
        coupon.updated_at = datetime.fromisoformat(str(item["createdAt"]))
        db.add(coupon)
    db.commit()


def _matches_memory_coupon(
    item: dict[str, Any],
    *,
    keyword: str | None,
    coupon_type: str | None,
    status: str | None,
) -> bool:
    """Return whether one in-memory coupon matches list filters."""
    cleaned_keyword = _clean_text(keyword).lower()
    if cleaned_keyword and cleaned_keyword not in str(item.get("couponName", "")).lower():
        return False
    if coupon_type and item.get("couponType") != coupon_type.upper():
        return False
    if status and item.get("status") != status.upper():
        return False
    return True


def _list_memory_coupons(
    *,
    keyword: str | None,
    coupon_type: str | None,
    status: str | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """Return original coupon rows from the local fallback store."""
    ordered_items = sorted(MEMORY_COUPONS, key=lambda item: str(item.get("createdAt")), reverse=True)
    filtered_items = [
        _serialize_fixture_coupon(item)
        for item in ordered_items
        if _matches_memory_coupon(item, keyword=keyword, coupon_type=coupon_type, status=status)
    ]
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "items": filtered_items[start:end],
        "page": page,
        "pageSize": page_size,
        "total": len(filtered_items),
        "stats": _build_stats([_serialize_fixture_coupon(item) for item in MEMORY_COUPONS]),
    }


def _apply_memory_payload(
    item: dict[str, Any],
    *,
    coupon_name: str,
    coupon_type: str,
    discount_type: str,
    amount_value: float,
    threshold_type: str,
    threshold_amount: float | None,
    issued_quantity: int,
    valid_start: datetime,
    valid_end: datetime,
    enabled: bool,
    rule_config: dict | None,
    description: str | None,
) -> None:
    """Apply validated payload values to one local fallback coupon."""
    (
        cleaned_name,
        normalized_coupon_type,
        normalized_discount_type,
        normalized_amount,
        normalized_threshold_type,
        normalized_threshold_amount,
        normalized_issued_quantity,
        normalized_start,
        normalized_end,
    ) = _validate_coupon_payload(
        coupon_name=coupon_name,
        coupon_type=coupon_type,
        discount_type=discount_type,
        amount_value=amount_value,
        threshold_type=threshold_type,
        threshold_amount=threshold_amount,
        issued_quantity=issued_quantity,
        valid_start=valid_start,
        valid_end=valid_end,
    )
    if normalized_issued_quantity < int(item.get("usedQuantity") or 0):
        raise AppError("OPERATION-COUPON-ISSUED-TOO-SMALL", "发放数量不能小于已使用数量", 400)

    previous_status = str(item.get("status") or "IN_PROGRESS").upper()
    item.update(
        {
            "couponName": cleaned_name,
            "couponType": normalized_coupon_type,
            "discountType": normalized_discount_type,
            "amountValue": normalized_amount,
            "thresholdType": normalized_threshold_type,
            "thresholdAmount": normalized_threshold_amount,
            "issuedQuantity": normalized_issued_quantity,
            "status": "PAUSED" if not enabled else ("ISSUED" if previous_status == "ISSUED" else "IN_PROGRESS"),
            "enabled": enabled,
            "validStart": normalized_start.isoformat(),
            "validEnd": normalized_end.isoformat(),
            "ruleConfig": rule_config,
            "description": _clean_text(description) or None,
            "updatedAt": _now().astimezone(CHINA_TZ).isoformat(),
        }
    )


def _create_memory_coupon(
    *,
    current_user: UnifiedUser,
    coupon_name: str,
    coupon_type: str,
    discount_type: str,
    amount_value: float,
    threshold_type: str,
    threshold_amount: float | None,
    issued_quantity: int,
    valid_start: datetime,
    valid_end: datetime,
    enabled: bool,
    rule_config: dict | None,
    description: str | None,
) -> dict[str, Any]:
    """Create one coupon in the local fallback store."""
    _ = current_user
    next_id = max((int(item["id"]) for item in MEMORY_COUPONS), default=0) + 1
    now = _now().astimezone(CHINA_TZ).isoformat()
    item: dict[str, Any] = {
        "id": next_id,
        "couponNo": _coupon_no(next_id),
        "usedQuantity": 0,
        "createdAt": now,
        "updatedAt": now,
    }
    _apply_memory_payload(
        item,
        coupon_name=coupon_name,
        coupon_type=coupon_type,
        discount_type=discount_type,
        amount_value=amount_value,
        threshold_type=threshold_type,
        threshold_amount=threshold_amount,
        issued_quantity=issued_quantity,
        valid_start=valid_start,
        valid_end=valid_end,
        enabled=enabled,
        rule_config=rule_config,
        description=description,
    )
    MEMORY_COUPONS.insert(0, item)
    result = _serialize_fixture_coupon(item)
    set_audit_target("operation_coupon", item["id"], str(item["couponName"]))
    set_audit_content(f"新建优惠券：{item['couponName']}")
    set_audit_diff({"before": None, "after": result})
    return result


def _update_memory_coupon(
    *,
    coupon_id: int,
    current_user: UnifiedUser,
    coupon_name: str,
    coupon_type: str,
    discount_type: str,
    amount_value: float,
    threshold_type: str,
    threshold_amount: float | None,
    issued_quantity: int,
    valid_start: datetime,
    valid_end: datetime,
    enabled: bool,
    rule_config: dict | None,
    description: str | None,
) -> dict[str, Any]:
    """Update one coupon in the local fallback store."""
    _ = current_user
    item = next((record for record in MEMORY_COUPONS if int(record["id"]) == coupon_id), None)
    if item is None:
        raise AppError("OPERATION-COUPON-NOT-FOUND", "优惠券不存在", 404)
    before = _serialize_fixture_coupon(item)
    _apply_memory_payload(
        item,
        coupon_name=coupon_name,
        coupon_type=coupon_type,
        discount_type=discount_type,
        amount_value=amount_value,
        threshold_type=threshold_type,
        threshold_amount=threshold_amount,
        issued_quantity=issued_quantity,
        valid_start=valid_start,
        valid_end=valid_end,
        enabled=enabled,
        rule_config=rule_config,
        description=description,
    )
    result = _serialize_fixture_coupon(item)
    set_audit_target("operation_coupon", item["id"], str(item["couponName"]))
    set_audit_content(f"编辑优惠券：{item['couponName']}")
    set_audit_diff({"before": before, "after": result})
    return result


def _validate_coupon_payload(
    *,
    coupon_name: str,
    coupon_type: str,
    discount_type: str,
    amount_value: float,
    threshold_type: str,
    threshold_amount: float | None,
    issued_quantity: int,
    valid_start: datetime,
    valid_end: datetime,
) -> tuple[str, str, str, float, str, float | None, int, datetime, datetime]:
    """Validate and normalize coupon write payload fields."""
    cleaned_name = _clean_text(coupon_name)
    if not cleaned_name:
        raise AppError("OPERATION-COUPON-NAME-EMPTY", "请输入优惠券名称", 400)

    normalized_coupon_type = coupon_type.upper()
    if normalized_coupon_type not in COUPON_TYPES:
        raise AppError("OPERATION-COUPON-TYPE-INVALID", "优惠券类型无效", 400)

    normalized_discount_type = discount_type.upper()
    if normalized_discount_type not in DISCOUNT_TYPES:
        raise AppError("OPERATION-COUPON-DISCOUNT-TYPE-INVALID", "优惠方式无效", 400)
    if normalized_coupon_type == "DISCOUNT" and normalized_discount_type != "PERCENT":
        raise AppError("OPERATION-COUPON-DISCOUNT-MISMATCH", "折扣券必须填写折扣", 400)
    if normalized_coupon_type != "DISCOUNT" and normalized_discount_type != "AMOUNT":
        raise AppError("OPERATION-COUPON-AMOUNT-MISMATCH", "满减券和代金券必须填写金额", 400)
    if normalized_discount_type == "PERCENT" and amount_value > 10:
        raise AppError("OPERATION-COUPON-PERCENT-RANGE", "折扣不能超过10折", 400)

    normalized_threshold_type = threshold_type.upper()
    if normalized_threshold_type not in THRESHOLD_TYPES:
        raise AppError("OPERATION-COUPON-THRESHOLD-TYPE-INVALID", "使用门槛类型无效", 400)
    normalized_threshold_amount = threshold_amount
    if normalized_threshold_type == "ORDER_AMOUNT":
        if normalized_threshold_amount is None or normalized_threshold_amount <= 0:
            raise AppError("OPERATION-COUPON-THRESHOLD-AMOUNT-INVALID", "请输入大于0的使用门槛", 400)
    else:
        normalized_threshold_amount = None

    normalized_start = _aware_datetime(valid_start)
    normalized_end = _aware_datetime(valid_end)
    if normalized_end <= normalized_start:
        raise AppError("OPERATION-COUPON-TIME-INVALID", "结束时间必须晚于开始时间", 400)

    return (
        cleaned_name,
        normalized_coupon_type,
        normalized_discount_type,
        float(amount_value),
        normalized_threshold_type,
        normalized_threshold_amount,
        issued_quantity,
        normalized_start,
        normalized_end,
    )


def _apply_coupon_payload(
    item: OperationCoupon,
    *,
    current_user: UnifiedUser,
    coupon_name: str,
    coupon_type: str,
    discount_type: str,
    amount_value: float,
    threshold_type: str,
    threshold_amount: float | None,
    issued_quantity: int,
    valid_start: datetime,
    valid_end: datetime,
    enabled: bool,
    rule_config: dict | None,
    description: str | None,
) -> None:
    """Apply validated payload values to one coupon model instance."""
    (
        cleaned_name,
        normalized_coupon_type,
        normalized_discount_type,
        normalized_amount,
        normalized_threshold_type,
        normalized_threshold_amount,
        normalized_issued_quantity,
        normalized_start,
        normalized_end,
    ) = _validate_coupon_payload(
        coupon_name=coupon_name,
        coupon_type=coupon_type,
        discount_type=discount_type,
        amount_value=amount_value,
        threshold_type=threshold_type,
        threshold_amount=threshold_amount,
        issued_quantity=issued_quantity,
        valid_start=valid_start,
        valid_end=valid_end,
    )
    if normalized_issued_quantity < int(item.used_quantity or 0):
        raise AppError("OPERATION-COUPON-ISSUED-TOO-SMALL", "发放数量不能小于已使用数量", 400)

    item.coupon_name = cleaned_name
    item.coupon_type = normalized_coupon_type
    item.discount_type = normalized_discount_type
    item.amount_value = normalized_amount
    item.threshold_type = normalized_threshold_type
    item.threshold_amount = normalized_threshold_amount
    item.issued_quantity = normalized_issued_quantity
    item.valid_start = normalized_start
    item.valid_end = normalized_end
    item.status = "PAUSED" if not enabled else ("ISSUED" if item.status == "ISSUED" else "IN_PROGRESS")
    item.rule_config = rule_config
    item.description = _clean_text(description) or None
    item.updated_by = current_user.id


def list_operation_coupons(
    db: Session,
    *,
    keyword: str | None,
    coupon_type: str | None,
    status: str | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """Return paged coupons with backend-side filtering."""
    try:
        _seed_coupon_fixtures(db)
        query = db.query(OperationCoupon).filter(OperationCoupon.is_deleted.is_(False))
        cleaned_keyword = _clean_text(keyword)
        if cleaned_keyword:
            query = query.filter(
                or_(
                    OperationCoupon.coupon_name.ilike(f"%{cleaned_keyword}%"),
                    OperationCoupon.coupon_no.ilike(f"%{cleaned_keyword}%"),
                )
            )
        if coupon_type:
            query = query.filter(OperationCoupon.coupon_type == coupon_type.upper())

        ordered_items = query.order_by(OperationCoupon.created_at.desc(), OperationCoupon.id.desc()).all()
        serialized_items = [_serialize_coupon(item) for item in ordered_items]
        if status:
            normalized_status = status.upper()
            serialized_items = [item for item in serialized_items if item["status"] == normalized_status]

        all_items = [
            _serialize_coupon(item)
            for item in db.query(OperationCoupon).filter(OperationCoupon.is_deleted.is_(False)).all()
        ]
        start = (page - 1) * page_size
        end = start + page_size
        return {
            "items": serialized_items[start:end],
            "page": page,
            "pageSize": page_size,
            "total": len(serialized_items),
            "stats": _build_stats(all_items),
        }
    except SQLAlchemyError:
        db.rollback()
        return _list_memory_coupons(
            keyword=keyword,
            coupon_type=coupon_type,
            status=status,
            page=page,
            page_size=page_size,
        )


def create_operation_coupon(
    db: Session,
    *,
    current_user: UnifiedUser,
    coupon_name: str,
    coupon_type: str,
    discount_type: str,
    amount_value: float,
    threshold_type: str,
    threshold_amount: float | None,
    issued_quantity: int,
    valid_start: datetime,
    valid_end: datetime,
    enabled: bool,
    rule_config: dict | None,
    description: str | None,
) -> dict[str, Any]:
    """Create one operation coupon and return its saved record."""
    try:
        _seed_coupon_fixtures(db)
        item = OperationCoupon(
            coupon_no=f"TMP{uuid4().hex.upper()}",
            used_quantity=0,
            status="IN_PROGRESS",
            created_by=current_user.id,
        )
        _apply_coupon_payload(
            item,
            current_user=current_user,
            coupon_name=coupon_name,
            coupon_type=coupon_type,
            discount_type=discount_type,
            amount_value=amount_value,
            threshold_type=threshold_type,
            threshold_amount=threshold_amount,
            issued_quantity=issued_quantity,
            valid_start=valid_start,
            valid_end=valid_end,
            enabled=enabled,
            rule_config=rule_config,
            description=description,
        )
        db.add(item)
        db.flush()
        item.coupon_no = _coupon_no(item.id)
        db.add(item)
        db.flush()
        db.commit()
        db.refresh(item)
        result = _serialize_coupon(item)
        set_audit_target("operation_coupon", item.id, item.coupon_name)
        set_audit_content(f"新建优惠券：{item.coupon_name}")
        set_audit_diff({"before": None, "after": result})
        return result
    except SQLAlchemyError:
        db.rollback()
        return _create_memory_coupon(
            current_user=current_user,
            coupon_name=coupon_name,
            coupon_type=coupon_type,
            discount_type=discount_type,
            amount_value=amount_value,
            threshold_type=threshold_type,
            threshold_amount=threshold_amount,
            issued_quantity=issued_quantity,
            valid_start=valid_start,
            valid_end=valid_end,
            enabled=enabled,
            rule_config=rule_config,
            description=description,
        )


def update_operation_coupon(
    db: Session,
    *,
    coupon_id: int,
    current_user: UnifiedUser,
    coupon_name: str,
    coupon_type: str,
    discount_type: str,
    amount_value: float,
    threshold_type: str,
    threshold_amount: float | None,
    issued_quantity: int,
    valid_start: datetime,
    valid_end: datetime,
    enabled: bool,
    rule_config: dict | None,
    description: str | None,
) -> dict[str, Any]:
    """Update one operation coupon and return its saved record."""
    try:
        _seed_coupon_fixtures(db)
        item = (
            db.query(OperationCoupon)
            .filter(OperationCoupon.id == coupon_id, OperationCoupon.is_deleted.is_(False))
            .first()
        )
        if item is None:
            raise AppError("OPERATION-COUPON-NOT-FOUND", "优惠券不存在", 404)
        before = _serialize_coupon(item)
        _apply_coupon_payload(
            item,
            current_user=current_user,
            coupon_name=coupon_name,
            coupon_type=coupon_type,
            discount_type=discount_type,
            amount_value=amount_value,
            threshold_type=threshold_type,
            threshold_amount=threshold_amount,
            issued_quantity=issued_quantity,
            valid_start=valid_start,
            valid_end=valid_end,
            enabled=enabled,
            rule_config=rule_config,
            description=description,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        result = _serialize_coupon(item)
        set_audit_target("operation_coupon", item.id, item.coupon_name)
        set_audit_content(f"编辑优惠券：{item.coupon_name}")
        set_audit_diff({"before": before, "after": result})
        return result
    except SQLAlchemyError:
        db.rollback()
        return _update_memory_coupon(
            coupon_id=coupon_id,
            current_user=current_user,
            coupon_name=coupon_name,
            coupon_type=coupon_type,
            discount_type=discount_type,
            amount_value=amount_value,
            threshold_type=threshold_type,
            threshold_amount=threshold_amount,
            issued_quantity=issued_quantity,
            valid_start=valid_start,
            valid_end=valid_end,
            enabled=enabled,
            rule_config=rule_config,
            description=description,
        )
