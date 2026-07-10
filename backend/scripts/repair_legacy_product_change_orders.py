from __future__ import annotations

import argparse
import json
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.business import COrder, COrderFeeItem, COrderPerformanceAttribution, COrderProductChangeApplication
from app.models.product import CourseProduct
from app.services.c_order_product_changes import (
    PRODUCT_CHANGE_APPLIED_MODE_NEW_ORDER,
    PRODUCT_CHANGE_INVALID_REASON,
    PRODUCT_CHANGE_NEW_ORDER_SOURCE_TYPE,
)
from app.services.crm_c import _generate_biz_no


SERVICE_ORDER_REFERENCES: tuple[tuple[str, str], ...] = (
    ("education_class_assignment_records", "order_id"),
    ("education_class_students", "order_id"),
    ("education_classes", "source_order_id"),
    ("education_exam_arrangements", "order_id"),
    ("education_exam_scores", "order_id"),
    ("hanlian_academy_student_sync_records", "order_id"),
)
PRODUCT_CHANGE_PAYMENT_TARGET = "C_ORDER_PRODUCT_CHANGE"
TRAINING_FEE_CODE = "PRODUCTCHANGECOURSEFEE"


def _to_decimal(value: Any) -> Decimal:
    """Convert nullable database amounts to two-decimal Decimal values."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _money(value: Any) -> float:
    """Convert an amount to float for Numeric columns and JSON snapshots."""
    return float(_to_decimal(value))


def _get_value(data: dict[str, Any], key: str, default: Any = None) -> Any:
    """Read camel-case or snake-case keys from snapshot JSON."""
    if key in data:
        return data.get(key)
    snake_key = "".join([f"_{char.lower()}" if char.isupper() else char for char in key]).lstrip("_")
    return data.get(snake_key, default)


def _target_fee_total(item: COrderProductChangeApplication) -> Decimal:
    """Return the target service fee total after product change."""
    return max(
        _to_decimal(item.deal_price if item.deal_price is not None else item.target_total_amount),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _copy_order_values(order: COrder, exclude: set[str]) -> dict[str, Any]:
    """Copy scalar C-order columns except fields regenerated for the target order."""
    mapper = sa.inspect(COrder)
    return {
        column.key: getattr(order, column.key)
        for column in mapper.columns
        if column.key not in exclude
    }


def _target_order_excluded_columns() -> set[str]:
    """Return C-order columns that must be regenerated for a repaired target order."""
    return {
        "id",
        "created_at",
        "updated_at",
        "order_no",
        "owner_id",
        "product_id",
        "product_name",
        "course_name",
        "certificate_id",
        "certificate_name",
        "amount",
        "paid_amount",
        "receivable_amount",
        "unpaid_amount",
        "refunded_amount",
        "revenue_amount",
        "commission_base_amount",
        "payment_status",
        "status",
        "refund_status",
        "invoice_status",
        "order_effect_status",
        "order_effect_reason",
        "source_type",
        "source_id",
        "source_owner_id",
        "legacy_payload",
        "created_by",
        "updated_by",
        "remark",
    }


def _legacy_payload_for_target(source_order: COrder, item: COrderProductChangeApplication) -> dict[str, Any]:
    """Build target order legacy payload with source relation markers."""
    payload = dict(source_order.legacy_payload or {})
    payload.update(
        {
            "productChangeSourceOrderId": source_order.id,
            "productChangeSourceOrderNo": source_order.order_no,
            "productChangeApplicationId": item.id,
            "productChangeApplicationNo": item.application_no,
            "repairScript": "repair_legacy_product_change_orders",
        }
    )
    return payload


def _training_fee_row(
    target_order: COrder,
    source_order: COrder,
    item: COrderProductChangeApplication,
    amount: Decimal,
    operator_id: int | None,
) -> COrderFeeItem:
    """Create a synthetic training-fee row when source snapshots contain only non-training fees."""
    return COrderFeeItem(
        order_id=target_order.id,
        product_id=target_order.product_id,
        source_component_id=None,
        component_code=TRAINING_FEE_CODE,
        component_name="培训费",
        component_type="COURSE_FEE",
        amount=amount,
        paid_amount=amount,
        refunded_amount=0,
        revenue_included=True,
        commission_included=True,
        refundable=True,
        payable_required=False,
        payable_type="NONE",
        payable_status="NONE",
        payout_limit=1,
        payout_count=0,
        payout_status="NONE",
        owner_id=target_order.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        snapshot_json={
            "source": "repair_legacy_product_change_orders",
            "sourceOrderId": source_order.id,
            "sourceOrderNo": source_order.order_no,
            "targetFeeTotal": _money(_target_fee_total(item)),
            "trainingFeeRecalculatedAmount": _money(amount),
            "productChangeApplicationId": item.id,
            "productChangeApplicationNo": item.application_no,
        },
    )


def _create_target_fee_rows(
    db: Session,
    target_order: COrder,
    source_order: COrder,
    item: COrderProductChangeApplication,
    operator_id: int | None,
) -> list[COrderFeeItem]:
    """Create repaired target fee rows from source snapshots and recalculate training fee."""
    snapshots = item.source_fee_items_snapshot if isinstance(item.source_fee_items_snapshot, list) else []
    if not snapshots:
        snapshots = [
            {
                "sourceComponentId": row.source_component_id,
                "componentCode": row.component_code,
                "componentName": row.component_name,
                "componentType": row.component_type,
                "amount": _money(row.amount),
                "revenueIncluded": row.revenue_included,
                "commissionIncluded": row.commission_included,
                "refundable": row.refundable,
                "payableRequired": row.payable_required,
                "payableType": row.payable_type,
                "payeeType": row.payee_type,
                "payeeId": row.payee_id,
                "payeeName": row.payee_name,
                "payeeSnapshot": row.payee_snapshot or {},
                "snapshotJson": row.snapshot_json or {},
            }
            for row in db.query(COrderFeeItem)
            .filter(COrderFeeItem.order_id == source_order.id, COrderFeeItem.is_deleted.is_(False))
            .order_by(COrderFeeItem.id.asc())
            .all()
        ]
    target_fee_total = _target_fee_total(item)
    non_training_total = sum(
        (
            _to_decimal(_get_value(snapshot, "amount"))
            for snapshot in snapshots
            if _get_value(snapshot, "componentType") != "COURSE_FEE" and _get_value(snapshot, "componentName") != "培训费"
        ),
        Decimal("0.00"),
    )
    training_fee_amount = (target_fee_total - non_training_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if training_fee_amount < 0:
        raise ValueError("目标成交价小于原订单非培训费费用项合计，无法重算培训费")

    rows: list[COrderFeeItem] = []
    training_created = False
    for snapshot in snapshots:
        component_type = _get_value(snapshot, "componentType") or "OTHER"
        component_name = _get_value(snapshot, "componentName") or "产品变更费用"
        is_training = component_type == "COURSE_FEE" or component_name == "培训费"
        if is_training and training_created:
            continue
        amount = training_fee_amount if is_training else _to_decimal(_get_value(snapshot, "amount"))
        if is_training:
            training_created = True
        fee = COrderFeeItem(
            order_id=target_order.id,
            product_id=target_order.product_id,
            source_component_id=_get_value(snapshot, "sourceComponentId"),
            component_code=_get_value(snapshot, "componentCode") or (TRAINING_FEE_CODE if is_training else "PRODUCTCHANGEFEE"),
            component_name=component_name,
            component_type=component_type,
            amount=amount,
            paid_amount=amount,
            refunded_amount=0,
            revenue_included=bool(_get_value(snapshot, "revenueIncluded", True)),
            commission_included=bool(_get_value(snapshot, "commissionIncluded", True)),
            refundable=bool(_get_value(snapshot, "refundable", True)),
            payable_required=bool(_get_value(snapshot, "payableRequired", False)),
            payable_type=_get_value(snapshot, "payableType") or "NONE",
            payable_status="PENDING" if bool(_get_value(snapshot, "payableRequired", False)) else "NONE",
            payout_limit=int(_get_value(snapshot, "payoutLimit", 1) or 1),
            payout_count=0,
            payout_status="NONE",
            payee_type=_get_value(snapshot, "payeeType"),
            payee_id=_get_value(snapshot, "payeeId"),
            payee_name=_get_value(snapshot, "payeeName"),
            payee_snapshot=_get_value(snapshot, "payeeSnapshot") or {},
            owner_id=target_order.owner_id,
            created_by=operator_id,
            updated_by=operator_id,
            snapshot_json={
                **(_get_value(snapshot, "snapshotJson") or {}),
                "source": "repair_legacy_product_change_orders",
                "sourceOrderId": source_order.id,
                "sourceOrderNo": source_order.order_no,
                "targetFeeTotal": _money(target_fee_total),
                "trainingFeeRecalculatedAmount": _money(training_fee_amount) if is_training else None,
                "productChangeApplicationId": item.id,
                "productChangeApplicationNo": item.application_no,
            },
        )
        db.add(fee)
        rows.append(fee)
    if not training_created:
        fee = _training_fee_row(target_order, source_order, item, training_fee_amount, operator_id)
        db.add(fee)
        rows.append(fee)
    target_order.revenue_amount = _money(sum((_to_decimal(row.amount) for row in rows if row.revenue_included), Decimal("0.00")))
    target_order.commission_base_amount = _money(sum((_to_decimal(row.amount) for row in rows if row.commission_included), Decimal("0.00")))
    db.add(target_order)
    return rows


def _restore_source_fee_rows(db: Session, source_order: COrder, item: COrderProductChangeApplication, operator_id: int | None) -> int:
    """Restore source order fee rows from source snapshots and keep them inactive."""
    db.query(COrderFeeItem).filter(COrderFeeItem.order_id == source_order.id, COrderFeeItem.is_deleted.is_(False)).update(
        {COrderFeeItem.is_deleted: True, COrderFeeItem.updated_by: operator_id},
        synchronize_session=False,
    )
    snapshots = item.source_fee_items_snapshot if isinstance(item.source_fee_items_snapshot, list) else []
    created = 0
    for snapshot in snapshots:
        exists = (
            db.query(COrderFeeItem.id)
            .filter(
                COrderFeeItem.order_id == source_order.id,
                COrderFeeItem.source_component_id == _get_value(snapshot, "sourceComponentId"),
                COrderFeeItem.component_code == (_get_value(snapshot, "componentCode") or ""),
            )
            .first()
        )
        if exists:
            continue
        fee = COrderFeeItem(
            order_id=source_order.id,
            product_id=item.source_product_id,
            source_component_id=_get_value(snapshot, "sourceComponentId"),
            component_code=_get_value(snapshot, "componentCode") or "REPAIREDPRODUCTCHANGEFEE",
            component_name=_get_value(snapshot, "componentName") or "产品变更前费用",
            component_type=_get_value(snapshot, "componentType") or "OTHER",
            amount=_to_decimal(_get_value(snapshot, "amount")),
            paid_amount=_to_decimal(_get_value(snapshot, "amount")),
            refunded_amount=_to_decimal(_get_value(snapshot, "refundedAmount")),
            revenue_included=bool(_get_value(snapshot, "revenueIncluded", True)),
            commission_included=bool(_get_value(snapshot, "commissionIncluded", True)),
            refundable=bool(_get_value(snapshot, "refundable", True)),
            payable_required=bool(_get_value(snapshot, "payableRequired", False)),
            payable_type=_get_value(snapshot, "payableType") or "NONE",
            payable_status="PENDING" if bool(_get_value(snapshot, "payableRequired", False)) else "NONE",
            payout_limit=int(_get_value(snapshot, "payoutLimit", 1) or 1),
            payout_count=0,
            payout_status="NONE",
            payee_type=_get_value(snapshot, "payeeType"),
            payee_id=_get_value(snapshot, "payeeId"),
            payee_name=_get_value(snapshot, "payeeName"),
            payee_snapshot=_get_value(snapshot, "payeeSnapshot") or {},
            owner_id=source_order.owner_id,
            is_deleted=True,
            created_by=operator_id,
            updated_by=operator_id,
            snapshot_json={
                **(_get_value(snapshot, "snapshotJson") or {}),
                "source": "repair_legacy_product_change_orders_source_restore",
                "productChangeApplicationId": item.id,
                "productChangeApplicationNo": item.application_no,
            },
        )
        db.add(fee)
        created += 1
    return created


def _service_reference_counts(db: Session, order_id: int) -> dict[str, int]:
    """Return service-side row counts that can be moved to the repaired target order."""
    counts: dict[str, int] = {}
    for table_name, column_name in SERVICE_ORDER_REFERENCES:
        counts[f"{table_name}.{column_name}"] = int(
            db.execute(sa.text(f"SELECT count(*) FROM {table_name} WHERE {column_name} = :order_id"), {"order_id": order_id}).scalar() or 0
        )
    return counts


def _move_service_references(db: Session, source_order_id: int, target_order_id: int) -> dict[str, int]:
    """Move service-right child rows from source order to repaired target order."""
    moved: dict[str, int] = {}
    for table_name, column_name in SERVICE_ORDER_REFERENCES:
        result = db.execute(
            sa.text(
                f"""
                UPDATE {table_name}
                SET {column_name} = :target_order_id,
                    updated_at = now()
                WHERE {column_name} = :source_order_id
                """
            ),
            {"source_order_id": source_order_id, "target_order_id": target_order_id},
        )
        moved[f"{table_name}.{column_name}"] = int(result.rowcount or 0)
    return moved


def _move_product_change_payment_records(db: Session, item: COrderProductChangeApplication, target_order: COrder, operator_id: int | None) -> dict[str, int]:
    """Bind product-change extra-payment records to the repaired target order."""
    payment_orders = db.execute(
        sa.text(
            """
            UPDATE c_payment_orders
            SET order_id = :target_order_id,
                updated_by = :operator_id,
                updated_at = now()
            WHERE target_type = :target_type
              AND target_id = :target_id
              AND (order_id IS NULL OR order_id <> :target_order_id)
            """
        ),
        {
            "target_order_id": target_order.id,
            "operator_id": operator_id,
            "target_type": PRODUCT_CHANGE_PAYMENT_TARGET,
            "target_id": item.id,
        },
    ).rowcount
    payment_records = db.execute(
        sa.text(
            """
            UPDATE c_payment_records
            SET order_id = :target_order_id,
                updated_by = :operator_id,
                updated_at = now()
            WHERE target_type = :target_type
              AND target_id = :target_id
              AND (order_id IS NULL OR order_id <> :target_order_id)
            """
        ),
        {
            "target_order_id": target_order.id,
            "operator_id": operator_id,
            "target_type": PRODUCT_CHANGE_PAYMENT_TARGET,
            "target_id": item.id,
        },
    ).rowcount
    fund_ledgers = db.execute(
        sa.text(
            """
            UPDATE finance_fund_ledgers
            SET order_id = :target_order_id,
                owner_id = :owner_id,
                updated_by = :operator_id,
                updated_at = now()
            WHERE source_table = 'c_order_product_change_applications'
              AND source_id = :target_id
              AND (order_id IS NULL OR order_id <> :target_order_id)
            """
        ),
        {
            "target_order_id": target_order.id,
            "target_id": item.id,
            "owner_id": target_order.owner_id,
            "operator_id": operator_id,
        },
    ).rowcount
    return {
        "paymentOrders": int(payment_orders or 0),
        "paymentRecords": int(payment_records or 0),
        "fundLedgers": int(fund_ledgers or 0),
    }


def _retarget_product_change_performance(db: Session, item: COrderProductChangeApplication, target_order: COrder, operator_id: int | None) -> int:
    """Move product-change performance attribution from source order to repaired target order."""
    result = (
        db.query(COrderPerformanceAttribution)
        .filter(
            COrderPerformanceAttribution.source_type.in_(["PRODUCT_CHANGE_UPGRADE", "PRODUCT_CHANGE_RECORD"]),
            COrderPerformanceAttribution.source_id == item.id,
            COrderPerformanceAttribution.is_deleted.is_(False),
        )
        .update(
            {
                COrderPerformanceAttribution.order_id: target_order.id,
                COrderPerformanceAttribution.order_no: target_order.order_no,
                COrderPerformanceAttribution.product_id: target_order.product_id,
                COrderPerformanceAttribution.product_name_snapshot: target_order.product_name,
                COrderPerformanceAttribution.owner_id: target_order.owner_id,
                COrderPerformanceAttribution.updated_by: operator_id,
            },
            synchronize_session=False,
        )
    )
    return int(result or 0)


def _find_items(db: Session, order_no: str | None, application_no: str | None) -> list[COrderProductChangeApplication]:
    """Find legacy-applied product-change applications that still lack target orders."""
    query = db.query(COrderProductChangeApplication).filter(
        COrderProductChangeApplication.change_status == "APPLIED",
        COrderProductChangeApplication.is_deleted.is_(False),
        COrderProductChangeApplication.target_order_id.is_(None),
    )
    if application_no:
        query = query.filter(COrderProductChangeApplication.application_no == application_no)
    if order_no:
        query = query.filter(COrderProductChangeApplication.order_no == order_no)
    return query.order_by(COrderProductChangeApplication.applied_at.asc().nullslast(), COrderProductChangeApplication.id.asc()).all()


def _repair_one(db: Session, item: COrderProductChangeApplication, execute: bool) -> dict[str, Any]:
    """Repair one legacy in-place product-change application."""
    source_order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if source_order is None:
        return {"applicationNo": item.application_no, "status": "source_order_missing"}
    existing_target = db.query(COrder).filter(COrder.source_type == PRODUCT_CHANGE_NEW_ORDER_SOURCE_TYPE, COrder.source_id == item.id, COrder.is_deleted.is_(False)).first()
    if existing_target is not None:
        return {
            "applicationNo": item.application_no,
            "status": "target_order_already_exists",
            "targetOrderId": existing_target.id,
            "targetOrderNo": existing_target.order_no,
        }
    operator_id = item.updated_by or item.applied_by or source_order.updated_by or source_order.created_by
    target_amount = max(_to_decimal(item.extra_payment_amount), Decimal("0.00"))
    target_fee_total = _target_fee_total(item)
    service_counts = _service_reference_counts(db, source_order.id)
    plan: dict[str, Any] = {
        "applicationId": item.id,
        "applicationNo": item.application_no,
        "sourceOrderId": source_order.id,
        "sourceOrderNo": source_order.order_no,
        "sourceProduct": {"id": item.source_product_id, "name": item.source_product_name},
        "targetProduct": {"id": item.target_product_id, "name": item.target_product_name},
        "targetOrderAmount": _money(target_amount),
        "targetFeeTotal": _money(target_fee_total),
        "serviceRowsToMove": service_counts,
        "status": "dry_run",
    }
    if not execute:
        return plan

    target_order = COrder(
        **_copy_order_values(source_order, _target_order_excluded_columns()),
        order_no=_generate_biz_no(db, COrder, "order_no", "CO"),
        owner_id=item.internal_referrer_id or source_order.owner_id,
        product_id=item.target_product_id,
        product_name=item.target_product_name,
        certificate_id=item.target_certificate_id,
        certificate_name=item.target_certificate_name,
        course_name=item.target_product_name,
        amount=target_amount,
        paid_amount=target_amount,
        receivable_amount=target_amount,
        unpaid_amount=Decimal("0.00"),
        refunded_amount=Decimal("0.00"),
        payment_status="PAID",
        status="PAID",
        refund_status=None,
        invoice_status=None,
        order_effect_status="VALID",
        order_effect_reason=None,
        source_type=PRODUCT_CHANGE_NEW_ORDER_SOURCE_TYPE,
        source_id=item.id,
        source_owner_id=source_order.owner_id,
        legacy_payload=_legacy_payload_for_target(source_order, item),
        created_by=operator_id,
        updated_by=operator_id,
        remark=f"修复历史产品变更生成；来源订单【{source_order.order_no}】；申请单【{item.application_no}】",
    )
    db.add(target_order)
    db.flush()

    target_fee_rows = _create_target_fee_rows(db, target_order, source_order, item, operator_id)
    restored_source_fee_rows = _restore_source_fee_rows(db, source_order, item, operator_id)

    source_order.product_id = item.source_product_id
    source_order.product_name = item.source_product_name or source_order.product_name
    source_order.certificate_id = item.source_certificate_id
    source_order.certificate_name = item.source_certificate_name
    source_order.course_name = item.source_product_name or source_order.course_name
    source_order.amount = _to_decimal(item.source_total_amount)
    source_order.receivable_amount = _to_decimal(item.source_total_amount)
    source_order.paid_amount = _to_decimal(item.source_total_amount)
    source_order.unpaid_amount = Decimal("0.00")
    source_order.order_effect_status = "INVALID"
    source_order.order_effect_reason = PRODUCT_CHANGE_INVALID_REASON
    source_order.updated_by = operator_id
    source_payload = deepcopy(source_order.legacy_payload or {})
    source_payload["repairedProductChangeTargetOrderId"] = target_order.id
    source_payload["repairedProductChangeApplicationId"] = item.id
    source_order.legacy_payload = source_payload
    db.add(source_order)

    item.target_order_id = target_order.id
    item.target_order_no = target_order.order_no
    item.applied_mode = PRODUCT_CHANGE_APPLIED_MODE_NEW_ORDER
    item.updated_by = operator_id
    db.add(item)

    service_moved = _move_service_references(db, source_order.id, target_order.id)
    payment_moved = _move_product_change_payment_records(db, item, target_order, operator_id)
    performance_moved = _retarget_product_change_performance(db, item, target_order, operator_id)
    plan.update(
        {
            "status": "repaired",
            "targetOrderId": target_order.id,
            "targetOrderNo": target_order.order_no,
            "targetFeeRowsCreated": len(target_fee_rows),
            "sourceFeeRowsRestored": restored_source_fee_rows,
            "serviceRowsMoved": service_moved,
            "paymentRowsMoved": payment_moved,
            "performanceRowsMoved": performance_moved,
        }
    )
    return plan


def repair_legacy_product_change_orders(
    *,
    order_no: str | None = None,
    application_no: str | None = None,
    execute: bool = False,
) -> dict[str, Any]:
    """Repair legacy in-place product-change orders into source/target order pairs."""
    db = SessionLocal()
    try:
        items = _find_items(db, order_no, application_no)
        results = [_repair_one(db, item, execute) for item in items]
        if execute:
            db.commit()
        else:
            db.rollback()
        return {
            "execute": execute,
            "matched": len(items),
            "results": results,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    """Run the legacy product-change order repair script."""
    parser = argparse.ArgumentParser(description="Repair legacy in-place product-change orders")
    parser.add_argument("--order-no", help="Source order number, for example CO202607070001")
    parser.add_argument("--application-no", help="Product-change application number, for example PC202607070001")
    parser.add_argument("--execute", action="store_true", help="Commit changes. Omit this flag for dry-run.")
    args = parser.parse_args()
    result = repair_legacy_product_change_orders(
        order_no=args.order_no,
        application_no=args.application_no,
        execute=args.execute,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
