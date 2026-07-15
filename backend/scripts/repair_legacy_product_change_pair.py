from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.business import COrder, COrderFeeItem, COrderProductChangeApplication
from app.services.c_order_product_changes import (
    PRODUCT_CHANGE_APPLIED_MODE_NEW_ORDER,
    PRODUCT_CHANGE_INVALID_REASON,
    PRODUCT_CHANGE_NEW_ORDER_SOURCE_TYPE,
)
from app.services.crm_c import _generate_biz_no


SCRIPT_NAME = "repair_legacy_product_change_pair"


def _to_decimal(value: Any) -> Decimal:
    """Convert nullable database amount values to two-decimal Decimal values."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _money(value: Any) -> float:
    """Convert amount values to JSON-friendly money numbers."""
    return float(_to_decimal(value))


def _jsonable(value: Any) -> Any:
    """Convert nested values into JSON-serializable primitives."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return _money(value)
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(item) for item in value]
    return value


def _now_utc() -> datetime:
    """Return the current UTC datetime for repair timestamps."""
    return datetime.now(timezone.utc)


def _order_certificate_key(order: COrder) -> str:
    """Return a stable comparable certificate key for one C-order."""
    if order.certificate_id is not None:
        return f"id:{order.certificate_id}"
    name = (order.certificate_name or "").strip()
    return f"name:{name}" if name else "empty"


def _order_summary(order: COrder) -> dict[str, Any]:
    """Serialize the important fields of one order for dry-run output."""
    return {
        "id": order.id,
        "orderNo": order.order_no,
        "studentId": order.student_id,
        "customerId": order.customer_id,
        "customerName": order.customer_name,
        "phone": order.phone,
        "productId": order.product_id,
        "productName": order.product_name,
        "certificateId": order.certificate_id,
        "certificateName": order.certificate_name,
        "amount": _money(order.amount),
        "paidAmount": _money(order.paid_amount),
        "revenueAmount": _money(order.revenue_amount),
        "commissionBaseAmount": _money(order.commission_base_amount),
        "paymentStatus": order.payment_status,
        "status": order.status,
        "sourceType": order.source_type,
        "sourceId": order.source_id,
        "orderEffectStatus": order.order_effect_status,
        "orderEffectReason": order.order_effect_reason,
        "ownerId": order.owner_id,
        "createdAt": order.created_at.isoformat() if order.created_at else None,
        "paidAt": order.paid_at,
    }


def _fee_item_snapshot(row: COrderFeeItem) -> dict[str, Any]:
    """Serialize one order fee item for product-change repair snapshots."""
    return {
        "id": row.id,
        "sourceComponentId": row.source_component_id,
        "componentCode": row.component_code,
        "componentName": row.component_name,
        "componentType": row.component_type,
        "amount": _money(row.amount),
        "paidAmount": _money(row.paid_amount),
        "refundedAmount": _money(row.refunded_amount),
        "revenueIncluded": row.revenue_included,
        "commissionIncluded": row.commission_included,
        "refundable": row.refundable,
        "payableRequired": row.payable_required,
        "payableType": row.payable_type,
        "payableStatus": row.payable_status,
        "payeeType": row.payee_type,
        "payeeId": row.payee_id,
        "payeeName": row.payee_name,
        "payeeSnapshot": _jsonable(row.payee_snapshot or {}),
        "snapshotJson": _jsonable(row.snapshot_json or {}),
    }


def _order_fee_snapshot(db: Session, order_id: int) -> list[dict[str, Any]]:
    """Return active fee item snapshots for one order."""
    rows = (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id == order_id, COrderFeeItem.is_deleted.is_(False))
        .order_by(COrderFeeItem.id.asc())
        .all()
    )
    return [_fee_item_snapshot(row) for row in rows]


def _fee_diff_items(source_items: list[dict[str, Any]], target_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build rough component-level fee differences for audit snapshots."""
    def key(item: dict[str, Any]) -> tuple[Any, str, str]:
        return (
            item.get("sourceComponentId"),
            str(item.get("componentCode") or ""),
            str(item.get("componentName") or ""),
        )

    source_map = {key(item): item for item in source_items}
    target_map = {key(item): item for item in target_items}
    diff_items: list[dict[str, Any]] = []
    for item_key in sorted(set(source_map) | set(target_map), key=lambda value: tuple(str(part) for part in value)):
        source_item = source_map.get(item_key) or {}
        target_item = target_map.get(item_key) or {}
        source_amount = _to_decimal(source_item.get("amount"))
        target_amount = _to_decimal(target_item.get("amount"))
        diff_items.append(
            {
                "sourceComponentId": source_item.get("sourceComponentId") or target_item.get("sourceComponentId"),
                "componentCode": source_item.get("componentCode") or target_item.get("componentCode"),
                "componentName": source_item.get("componentName") or target_item.get("componentName"),
                "componentType": source_item.get("componentType") or target_item.get("componentType"),
                "sourceAmount": _money(source_amount),
                "targetAmount": _money(target_amount),
                "diffAmount": _money(target_amount - source_amount),
            }
        )
    return diff_items


def _find_order(db: Session, order_no: str) -> COrder:
    """Find one non-deleted C-order by order number."""
    order = db.query(COrder).filter(COrder.order_no == order_no, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise ValueError(f"订单不存在或已删除：{order_no}")
    return order


def _existing_pair_application(
    db: Session,
    source_order: COrder,
    target_order: COrder,
) -> COrderProductChangeApplication | None:
    """Return the existing product-change application for the given source/target pair."""
    item = (
        db.query(COrderProductChangeApplication)
        .filter(
            COrderProductChangeApplication.order_id == source_order.id,
            COrderProductChangeApplication.target_order_id == target_order.id,
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .first()
    )
    if item is not None:
        return item
    if target_order.source_type == PRODUCT_CHANGE_NEW_ORDER_SOURCE_TYPE and target_order.source_id:
        item = (
            db.query(COrderProductChangeApplication)
            .filter(
                COrderProductChangeApplication.id == target_order.source_id,
                COrderProductChangeApplication.order_id == source_order.id,
                COrderProductChangeApplication.is_deleted.is_(False),
            )
            .first()
        )
    return item


def _blocking_relation_errors(
    db: Session,
    source_order: COrder,
    target_order: COrder,
    existing_item: COrderProductChangeApplication | None,
) -> list[str]:
    """Return blocking relation conflicts that would make the repair unsafe."""
    errors: list[str] = []
    source_item = (
        db.query(COrderProductChangeApplication)
        .filter(
            COrderProductChangeApplication.order_id == source_order.id,
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .first()
    )
    target_item = (
        db.query(COrderProductChangeApplication)
        .filter(
            COrderProductChangeApplication.target_order_id == target_order.id,
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .first()
    )
    existing_id = existing_item.id if existing_item else None
    if source_item is not None and source_item.id != existing_id:
        errors.append(f"原订单已存在其他产品变更申请：{source_item.application_no}")
    if target_item is not None and target_item.id != existing_id:
        errors.append(f"新订单已作为其他产品变更目标订单：{target_item.application_no}")
    if (
        target_order.source_type == PRODUCT_CHANGE_NEW_ORDER_SOURCE_TYPE
        and target_order.source_id
        and target_order.source_id != existing_id
    ):
        errors.append(f"新订单已指向其他产品变更申请ID：{target_order.source_id}")
    if (
        source_order.order_effect_status == "INVALID"
        and source_order.order_effect_reason != PRODUCT_CHANGE_INVALID_REASON
    ):
        errors.append(f"原订单已因其他原因失效：{source_order.order_effect_reason}")
    return errors


def _validation_warnings(source_order: COrder, target_order: COrder) -> list[str]:
    """Return non-blocking validation warnings for one repair pair."""
    warnings: list[str] = []
    if source_order.id == target_order.id:
        warnings.append("原订单和新订单是同一条记录")
    if source_order.student_id != target_order.student_id:
        warnings.append(f"两笔订单学员ID不一致：{source_order.student_id} != {target_order.student_id}")
    if _order_certificate_key(source_order) != _order_certificate_key(target_order):
        warnings.append(
            "两笔订单证书不一致："
            f"{source_order.certificate_id or source_order.certificate_name} != "
            f"{target_order.certificate_id or target_order.certificate_name}"
        )
    if target_order.created_at and source_order.created_at and target_order.created_at < source_order.created_at:
        warnings.append("新订单创建时间早于原订单，请确认传参顺序")
    return warnings


def _upsert_product_change_application(
    db: Session,
    source_order: COrder,
    target_order: COrder,
    existing_item: COrderProductChangeApplication | None,
    operator_id: int | None,
    remark: str | None,
) -> COrderProductChangeApplication:
    """Create or update the product-change application that links the order pair."""
    source_items = _order_fee_snapshot(db, source_order.id)
    target_items = _order_fee_snapshot(db, target_order.id)
    source_amount = _to_decimal(source_order.amount)
    target_amount = _to_decimal(target_order.amount)
    total_diff = (target_amount - source_amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    extra_payment_amount = max(total_diff, Decimal("0.00"))
    refund_amount = max(-total_diff, Decimal("0.00"))
    revenue_diff = (_to_decimal(target_order.revenue_amount) - _to_decimal(source_order.revenue_amount)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )
    commission_diff = (
        _to_decimal(target_order.commission_base_amount) - _to_decimal(source_order.commission_base_amount)
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    now = _now_utc()
    source_snapshot = {
        "repairScript": SCRIPT_NAME,
        "repairReason": "老系统同步订单补录产品变更关系",
        "sourceOrder": _order_summary(source_order),
        "targetOrder": _order_summary(target_order),
        "repairedAt": now.isoformat(),
    }
    item = existing_item or COrderProductChangeApplication(
        application_no=_generate_biz_no(db, COrderProductChangeApplication, "application_no", "PC"),
        created_by=operator_id,
    )
    item.order_id = source_order.id
    item.order_no = source_order.order_no
    item.student_id = source_order.student_id or target_order.student_id
    item.customer_id = source_order.customer_id or target_order.customer_id
    item.source_product_id = source_order.product_id
    item.source_product_name = source_order.product_name
    item.source_certificate_id = source_order.certificate_id
    item.source_certificate_name = source_order.certificate_name
    item.target_product_id = target_order.product_id
    item.target_product_name = target_order.product_name
    item.target_certificate_id = target_order.certificate_id
    item.target_certificate_name = target_order.certificate_name
    item.source_fee_items_snapshot = source_items
    item.target_fee_items_snapshot = target_items
    item.fee_diff_items = _fee_diff_items(source_items, target_items)
    item.source_total_amount = source_amount
    item.target_total_amount = target_amount
    item.deal_price = target_amount
    item.total_diff_amount = total_diff
    item.revenue_diff_amount = revenue_diff
    item.commission_diff_amount = commission_diff
    item.refundable_diff_amount = -refund_amount if refund_amount else extra_payment_amount
    item.extra_payment_before_discount = extra_payment_amount
    item.discount_amount = Decimal("0.00")
    item.discount_reason = None
    item.discount_snapshot = None
    item.extra_payment_amount = extra_payment_amount
    item.refund_amount = refund_amount
    item.actual_refundable_amount = refund_amount
    item.blocked_refund_amount = Decimal("0.00")
    item.performance_base_amount = max(commission_diff, Decimal("0.00"))
    item.risk_flags = ["LEGACY_PRODUCT_CHANGE_PAIR_REPAIR"]
    item.risk_snapshot = {"warnings": _validation_warnings(source_order, target_order)}
    item.internal_referrer_id = target_order.owner_id or source_order.owner_id
    item.internal_referrer_name_snapshot = None
    item.special_approval_required = False
    item.approval_status = "APPROVED"
    item.change_status = "APPLIED"
    item.target_order_id = target_order.id
    item.target_order_no = target_order.order_no
    item.applied_mode = PRODUCT_CHANGE_APPLIED_MODE_NEW_ORDER
    item.applied_at = item.applied_at or now
    item.applied_by = item.applied_by or operator_id
    item.change_reason = "老系统同步订单补录为产品变更关系"
    item.failure_reason = None
    item.owner_id = source_order.owner_id
    item.source_snapshot = _jsonable(source_snapshot)
    item.updated_by = operator_id
    item.remark = remark or item.remark or "老系统同步订单补录产品变更关系"
    db.add(item)
    db.flush()
    return item


def _patch_order_payload(order: COrder, payload: dict[str, Any]) -> None:
    """Merge repair markers into an order legacy payload."""
    current = dict(order.legacy_payload or {})
    current.update(payload)
    order.legacy_payload = _jsonable(current)


def _apply_order_relation(
    source_order: COrder,
    target_order: COrder,
    item: COrderProductChangeApplication,
    operator_id: int | None,
    remark: str | None,
) -> None:
    """Apply product-change source/target markers to the two orders."""
    now = _now_utc().isoformat()
    source_order.order_effect_status = "INVALID"
    source_order.order_effect_reason = PRODUCT_CHANGE_INVALID_REASON
    source_order.updated_by = operator_id
    _patch_order_payload(
        source_order,
        {
            "legacyProductChangePairRepair": True,
            "productChangeTargetOrderId": target_order.id,
            "productChangeTargetOrderNo": target_order.order_no,
            "productChangeApplicationId": item.id,
            "productChangeApplicationNo": item.application_no,
            "repairScript": SCRIPT_NAME,
            "repairedAt": now,
        },
    )
    target_order.order_effect_status = "VALID"
    target_order.order_effect_reason = None
    target_order.source_type = PRODUCT_CHANGE_NEW_ORDER_SOURCE_TYPE
    target_order.source_id = item.id
    target_order.source_owner_id = source_order.owner_id
    target_order.updated_by = operator_id
    _patch_order_payload(
        target_order,
        {
            "legacyProductChangePairRepair": True,
            "productChangeSourceOrderId": source_order.id,
            "productChangeSourceOrderNo": source_order.order_no,
            "productChangeApplicationId": item.id,
            "productChangeApplicationNo": item.application_no,
            "repairScript": SCRIPT_NAME,
            "repairedAt": now,
        },
    )
    if remark:
        source_order.remark = f"{source_order.remark or ''}\n{remark}".strip()
        target_order.remark = f"{target_order.remark or ''}\n{remark}".strip()


def repair_legacy_product_change_pair(
    *,
    source_order_no: str,
    target_order_no: str,
    operator_id: int | None = None,
    execute: bool = False,
    force: bool = False,
    remark: str | None = None,
) -> dict[str, Any]:
    """Repair two existing legacy-synced orders into one product-change source/target pair."""
    db = SessionLocal()
    try:
        source_order = _find_order(db, source_order_no)
        target_order = _find_order(db, target_order_no)
        existing_item = _existing_pair_application(db, source_order, target_order)
        warnings = _validation_warnings(source_order, target_order)
        blocking_errors = _blocking_relation_errors(db, source_order, target_order, existing_item)
        if source_order.id == target_order.id:
            blocking_errors.append("原订单和新订单不能是同一条记录")
        if (warnings or blocking_errors) and not force:
            if warnings:
                blocking_errors.extend([f"需要确认：{warning}" for warning in warnings])
        plan: dict[str, Any] = {
            "execute": execute,
            "force": force,
            "sourceOrder": _order_summary(source_order),
            "targetOrder": _order_summary(target_order),
            "existingApplicationNo": existing_item.application_no if existing_item else None,
            "warnings": warnings,
            "blockingErrors": blocking_errors,
            "status": "blocked" if blocking_errors else "dry_run",
        }
        if blocking_errors:
            db.rollback()
            return plan
        if not execute:
            db.rollback()
            return plan

        item = _upsert_product_change_application(db, source_order, target_order, existing_item, operator_id, remark)
        _apply_order_relation(source_order, target_order, item, operator_id, remark)
        db.add_all([source_order, target_order, item])
        db.commit()
        plan.update(
            {
                "status": "repaired",
                "applicationId": item.id,
                "applicationNo": item.application_no,
                "sourceOrderEffectStatus": source_order.order_effect_status,
                "sourceOrderEffectReason": source_order.order_effect_reason,
                "targetSourceType": target_order.source_type,
                "targetSourceId": target_order.source_id,
            }
        )
        return plan
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _parse_args() -> argparse.Namespace:
    """Parse command-line arguments for one product-change pair repair."""
    parser = argparse.ArgumentParser(description="修正两笔老系统同步订单为产品变更关系")
    parser.add_argument("--source-order-no", required=True, help="原订单号，例如 DD031172")
    parser.add_argument("--target-order-no", required=True, help="变更后的新订单号，例如 DD032596")
    parser.add_argument("--operator-id", type=int, help="修正操作人ID，用于 updated_by/applied_by 留痕")
    parser.add_argument("--remark", help="追加到订单备注和产品变更申请备注的说明")
    parser.add_argument("--force", action="store_true", help="忽略学员/证书/时间等确认类告警，仍执行修正")
    parser.add_argument("--execute", action="store_true", help="提交修正；不加该参数只做 dry-run")
    return parser.parse_args()


def main() -> None:
    """Run the one-pair legacy product-change repair script."""
    args = _parse_args()
    result = repair_legacy_product_change_pair(
        source_order_no=args.source_order_no,
        target_order_no=args.target_order_no,
        operator_id=args.operator_id,
        execute=args.execute,
        force=args.force,
        remark=args.remark,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
