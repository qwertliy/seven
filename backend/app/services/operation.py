from __future__ import annotations

from typing import Any


CouponRecord = dict[str, Any]
CouponRow = tuple[int, str, str, str, float, str, int | None, int, int, str, str, str, str]


COUPON_ROWS: list[CouponRow] = [
    (1, "新用户专享券", "FULL_REDUCTION", "AMOUNT", 100, "ORDER_AMOUNT", 1000, 500, 328, "IN_PROGRESS", "2026-01-01", "2026-06-30", "2026-05-20T09:10:00+08:00"),
    (2, "消课课程专享", "DISCOUNT", "PERCENT", 9, "NO_THRESHOLD", None, 200, 156, "IN_PROGRESS", "2026-03-01", "2026-04-30", "2026-05-18T14:20:00+08:00"),
    (3, "春节特惠券", "CASH", "AMOUNT", 200, "ORDER_AMOUNT", 2000, 100, 100, "EXPIRED", "2026-01-20", "2026-02-20", "2026-05-16T16:30:00+08:00"),
    (4, "暑期冲刺满减券", "FULL_REDUCTION", "AMOUNT", 150, "ORDER_AMOUNT", 1500, 360, 188, "IN_PROGRESS", "2026-06-01", "2026-08-31", "2026-05-14T10:20:00+08:00"),
    (5, "老学员续费券", "CASH", "AMOUNT", 80, "ORDER_AMOUNT", 800, 280, 96, "ISSUED", "2026-04-15", "2026-07-31", "2026-05-12T15:10:00+08:00"),
    (6, "企业团报折扣券", "DISCOUNT", "PERCENT", 8.8, "ORDER_AMOUNT", 3000, 120, 54, "IN_PROGRESS", "2026-05-01", "2026-08-30", "2026-05-10T09:00:00+08:00"),
    (7, "报名立减券", "FULL_REDUCTION", "AMOUNT", 50, "ORDER_AMOUNT", 500, 800, 420, "IN_PROGRESS", "2026-05-05", "2026-07-30", "2026-05-08T11:30:00+08:00"),
    (8, "就业班专属券", "CASH", "AMOUNT", 300, "ORDER_AMOUNT", 3500, 90, 36, "ISSUED", "2026-04-20", "2026-09-15", "2026-05-06T17:45:00+08:00"),
    (9, "技能提升折扣券", "DISCOUNT", "PERCENT", 9.5, "NO_THRESHOLD", None, 260, 88, "IN_PROGRESS", "2026-05-18", "2026-08-18", "2026-05-04T13:20:00+08:00"),
    (10, "认证考试报名券", "FULL_REDUCTION", "AMOUNT", 120, "ORDER_AMOUNT", 1200, 180, 61, "ISSUED", "2026-06-10", "2026-10-10", "2026-05-02T08:30:00+08:00"),
    (11, "会员日满减券", "FULL_REDUCTION", "AMOUNT", 60, "ORDER_AMOUNT", 600, 420, 140, "IN_PROGRESS", "2026-06-18", "2026-07-18", "2026-04-30T09:30:00+08:00"),
    (12, "开班福利券", "CASH", "AMOUNT", 180, "ORDER_AMOUNT", 1800, 160, 77, "IN_PROGRESS", "2026-06-01", "2026-09-01", "2026-04-28T16:10:00+08:00"),
    (13, "线上课程折扣券", "DISCOUNT", "PERCENT", 9.2, "NO_THRESHOLD", None, 320, 126, "ISSUED", "2026-05-25", "2026-08-25", "2026-04-26T10:20:00+08:00"),
    (14, "复购专享券", "FULL_REDUCTION", "AMOUNT", 90, "ORDER_AMOUNT", 900, 240, 68, "IN_PROGRESS", "2026-06-05", "2026-09-05", "2026-04-24T14:05:00+08:00"),
    (15, "校区拉新券", "CASH", "AMOUNT", 70, "ORDER_AMOUNT", 700, 500, 203, "ISSUED", "2026-04-01", "2026-07-20", "2026-04-22T12:00:00+08:00"),
    (16, "高阶班满减券", "FULL_REDUCTION", "AMOUNT", 260, "ORDER_AMOUNT", 3200, 100, 34, "IN_PROGRESS", "2026-05-10", "2026-08-10", "2026-04-20T16:40:00+08:00"),
    (17, "周末体验券", "DISCOUNT", "PERCENT", 8.5, "NO_THRESHOLD", None, 300, 98, "EXPIRED", "2026-02-01", "2026-03-01", "2026-04-18T11:10:00+08:00"),
    (18, "二建冲刺券", "CASH", "AMOUNT", 220, "ORDER_AMOUNT", 2500, 140, 49, "ISSUED", "2026-05-15", "2026-08-15", "2026-04-16T09:50:00+08:00"),
    (19, "消防专场券", "FULL_REDUCTION", "AMOUNT", 130, "ORDER_AMOUNT", 1600, 210, 72, "IN_PROGRESS", "2026-06-12", "2026-09-12", "2026-04-14T18:25:00+08:00"),
    (20, "资料包抵扣券", "CASH", "AMOUNT", 30, "ORDER_AMOUNT", 300, 600, 260, "ISSUED", "2026-04-10", "2026-07-10", "2026-04-12T13:30:00+08:00"),
    (21, "社群转介绍券", "FULL_REDUCTION", "AMOUNT", 110, "ORDER_AMOUNT", 1100, 260, 93, "IN_PROGRESS", "2026-06-20", "2026-09-20", "2026-04-10T10:00:00+08:00"),
    (22, "老带新折扣券", "DISCOUNT", "PERCENT", 9, "ORDER_AMOUNT", 1000, 220, 75, "ISSUED", "2026-05-01", "2026-08-01", "2026-04-08T15:35:00+08:00"),
    (23, "春季体验券", "CASH", "AMOUNT", 40, "ORDER_AMOUNT", 400, 380, 380, "EXPIRED", "2026-03-01", "2026-03-31", "2026-04-06T09:40:00+08:00"),
    (24, "女神节折扣券", "DISCOUNT", "PERCENT", 8.8, "NO_THRESHOLD", None, 180, 180, "EXPIRED", "2026-03-05", "2026-03-12", "2026-04-04T17:30:00+08:00"),
    (25, "元旦报名券", "FULL_REDUCTION", "AMOUNT", 100, "ORDER_AMOUNT", 1000, 300, 300, "EXPIRED", "2026-01-01", "2026-01-10", "2026-04-02T08:20:00+08:00"),
]


def _build_coupon(row: CouponRow) -> CouponRecord:
    (
        coupon_id,
        coupon_name,
        coupon_type,
        discount_type,
        amount_value,
        threshold_type,
        threshold_amount,
        issued_quantity,
        used_quantity,
        status,
        valid_start,
        valid_end,
        created_at,
    ) = row
    return {
        "id": coupon_id,
        "couponName": coupon_name,
        "couponType": coupon_type,
        "discountType": discount_type,
        "amountValue": amount_value,
        "thresholdType": threshold_type,
        "thresholdAmount": threshold_amount,
        "issuedQuantity": issued_quantity,
        "usedQuantity": used_quantity,
        "status": status,
        "validStart": valid_start,
        "validEnd": valid_end,
        "createdAt": created_at,
    }


COUPON_FIXTURES = [_build_coupon(row) for row in COUPON_ROWS]


def _matches_keyword(item: CouponRecord, keyword: str | None) -> bool:
    if not keyword:
        return True
    normalized = keyword.strip().lower()
    if not normalized:
        return True
    return normalized in str(item["couponName"]).lower()


def _matches_exact(item: CouponRecord, field: str, value: str | None) -> bool:
    return not value or item.get(field) == value


def _build_stats(items: list[CouponRecord]) -> dict[str, int]:
    return {
        "total": len(items),
        "inProgress": sum(1 for item in items if item["status"] == "IN_PROGRESS"),
        "issued": sum(1 for item in items if item["status"] == "ISSUED"),
        "expired": sum(1 for item in items if item["status"] == "EXPIRED"),
    }


def list_operation_coupons(
    *,
    keyword: str | None,
    coupon_type: str | None,
    status: str | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """Return paged coupon samples with backend-side filtering."""
    ordered_items = sorted(COUPON_FIXTURES, key=lambda item: str(item["createdAt"]), reverse=True)
    filtered_items = [
        dict(item)
        for item in ordered_items
        if _matches_keyword(item, keyword)
        and _matches_exact(item, "couponType", coupon_type)
        and _matches_exact(item, "status", status)
    ]
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "items": filtered_items[start:end],
        "page": page,
        "pageSize": page_size,
        "total": len(filtered_items),
        "stats": _build_stats(COUPON_FIXTURES),
    }
