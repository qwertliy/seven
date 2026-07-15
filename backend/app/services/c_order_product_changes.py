from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from time import perf_counter
from typing import Any

from sqlalchemy import func, inspect as sa_inspect, or_, text
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance
from app.models.auth import UnifiedDepartment, UnifiedUser
from app.models.business import (
    COrder,
    COrderFeeItem,
    COrderPerformanceAttribution,
    COrderProductChangeApplication,
    COrderRefundApplication,
    CPaymentOrder,
    CPaymentRecord,
    FinanceFundLedgerAllocation,
    FinanceFundLedger,
    FinanceAppraisalFeeApplication,
    FinanceAppraisalFeeApplicationItem,
    FinanceSupplierExpense,
    Student,
    SystemInvoiceSubject,
    SystemReceiptAccount,
)
from app.models.certificate import Certificate
from app.models.education_lifecycle import EducationExamArrangement
from app.models.product import CourseProduct, CourseProductFeeComponent
from app.schemas.chinaums_pay import ChinaumsPaymentSyncRequest, ChinaumsRefundRequest
from app.schemas.crm import COrderProductChangeApplicationCreateRequest
from app.services.chinaums_pay import (
    _active_subject_for_payment_config,
    _assert_success_response,
    _bill_no,
    _bill_qrcode_url,
    _china_now,
    _business_subject_snapshot,
    _coerce_mapping,
    _chinaums_client_from_snapshot,
    _default_payment_config_for_subject,
    _assert_payment_config_receipt_account_configured,
    _payment_config_snapshot,
    _payment_config_receipt_account,
    _payment_subject_id_from_source_order,
    _receipt_account_for_subject,
    _payment_status_from_bill_status,
    _qr_code_id,
    refund_chinaums_payment,
)
from app.services.crm import _get_user_profile_map
from app.services.crm_c import (
    assert_c_order_operation_scope,
    _assert_c_order_access,
    _generate_biz_no,
    _money,
    _normalize_phone,
    _normalize_text,
    _now_iso,
)
from app.services.course_products import ensure_product_fee_snapshot
from app.services.feishu_approval import sync_feishu_approval_instance_after_commit


ACTIVE_CHANGE_STATUSES = {
    "PENDING_APPROVAL",
    "APPROVING",
    "PENDING_EXTRA_PAYMENT",
    "EXTRA_PAYMENT_PENDING_CONFIRM",
    "PENDING_REFUND",
    "REFUNDING",
    "FINANCE_PENDING",
    "READY_TO_APPLY",
}

NORMAL_REFUND_STATUSES = {"REFUND_SUCCESS", "REFUNDING", "FINANCE_PENDING", "SUPPLIER_REFUND_PENDING"}
PRODUCT_CHANGE_EXTRA_PAYMENT_ORDER_STATUSES = {"PENDING_EXTRA_PAYMENT", "EXTRA_PAYMENT_PENDING_CONFIRM"}
PRODUCT_CHANGE_NEW_ORDER_SOURCE_TYPE = "PRODUCT_CHANGE"
PRODUCT_CHANGE_INVALID_REASON = "PRODUCT_CHANGED"
PRODUCT_CHANGE_APPLIED_MODE_NEW_ORDER = "CREATE_TARGET_ORDER"
PRODUCT_CHANGE_ORDER_CLONE_EXCLUDED_COLUMNS = {
    "id",
    "created_at",
    "updated_at",
    "order_no",
    "owner_id",
    "product_id",
    "product_name",
    "course_name",
    "certificate_type",
    "certificate_id",
    "certificate_name",
    "amount",
    "paid_amount",
    "revenue_amount",
    "commission_base_amount",
    "payment_status",
    "status",
    "deal_pay_method",
    "payment_business_subject_id",
    "payment_business_subject_name",
    "payment_business_subject_snapshot",
    "receipt_account_id",
    "receipt_account_snapshot",
    "deposit_enabled",
    "deposit_amount",
    "fund_ledger_id",
    "fund_ledger_approval_status",
    "fund_ledger_approval_instance_id",
    "fund_ledger_snapshot",
    "free_service_approval_status",
    "free_service_approval_instance_id",
    "service_first",
    "service_first_approval_status",
    "service_first_approval_instance_id",
    "service_first_approved_at",
    "service_first_reason",
    "source_type",
    "source_id",
    "legacy_student_id",
    "legacy_student_num",
    "legacy_class_id",
    "enrollment_status",
    "student_order_type",
    "exam_status",
    "exam_next_action",
    "certificate_status",
    "certificate_receiver_type",
    "certificate_received_at",
    "certificate_receive_file",
    "receivable_amount",
    "unpaid_amount",
    "refunded_amount",
    "paid_at",
    "invoice_status",
    "refund_status",
    "order_effect_status",
    "order_effect_reason",
    "expire_at",
    "canceled_at",
    "cancel_reason",
    "supplier_id",
    "supplier_product_price_id",
    "supplier_name_snapshot",
    "supplier_product_name_snapshot",
    "supplier_price_snapshot",
    "supplier_price_unit_snapshot",
    "supplier_bound_at",
    "supplier_bound_by",
    "source_owner_id",
    "teacher_id",
    "teaching_class_id",
    "apply_time",
    "certificate_number",
    "legacy_payload",
    "created_by",
    "updated_by",
    "remark",
}


def _to_decimal(value: object | None) -> Decimal:
    """Convert a value into two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _to_cent(value: object | None) -> int:
    """Convert a yuan amount into integer cents."""
    return int((_to_decimal(value) * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _from_cent(value: int | None) -> Decimal:
    """Convert integer cents into yuan Decimal."""
    return (Decimal(str(value or 0)) / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _now_utc() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _operator_id(operator: UnifiedUser | None, *fallback_ids: int | None) -> int:
    """Return an operator ID for manual actions or system callbacks."""
    if operator is not None:
        return operator.id
    for fallback_id in fallback_ids:
        if fallback_id:
            return fallback_id
    return 1


def _sync_order_status_for_extra_payment(db: Session, item: COrderProductChangeApplication, operator_id: int | None) -> None:
    """Keep the extra-payment state on the application instead of mutating the source order."""
    return


def _restore_order_status_after_extra_payment_wait(db: Session, item: COrderProductChangeApplication, operator_id: int | None) -> None:
    """No-op for the new-order product-change flow."""
    return


def _active_receipt_account_by_id(db: Session, receipt_account_id: int | None) -> SystemReceiptAccount | None:
    """Return one active receipt account by id."""
    if receipt_account_id is None:
        return None
    return (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.id == receipt_account_id,
            SystemReceiptAccount.is_deleted.is_(False),
            SystemReceiptAccount.status == "ACTIVE",
        )
        .first()
    )


def _product_change_payment_subject_id(db: Session, order: COrder, payment_order: CPaymentOrder | None = None) -> int | None:
    """Resolve the payment subject for a product-change extra payment."""
    if payment_order is not None and payment_order.business_subject_id:
        return payment_order.business_subject_id
    if order.payment_business_subject_id:
        return order.payment_business_subject_id
    receipt_account = _active_receipt_account_by_id(db, order.receipt_account_id)
    if receipt_account is not None and receipt_account.business_subject_id:
        return receipt_account.business_subject_id
    return _payment_subject_id_from_source_order(db, order)


def _active_business_subject_or_none(db: Session, subject_id: int | None) -> SystemInvoiceSubject | None:
    """Return one active payment business subject."""
    if subject_id is None:
        return None
    return (
        db.query(SystemInvoiceSubject)
        .filter(
            SystemInvoiceSubject.id == subject_id,
            SystemInvoiceSubject.status == "ACTIVE",
            SystemInvoiceSubject.is_deleted.is_(False),
        )
        .first()
    )


def _ensure_order_payment_subject(db: Session, order: COrder, payment_order: CPaymentOrder | None = None) -> SystemInvoiceSubject | None:
    """Resolve the product-change payment subject without changing the source order."""
    subject = _active_business_subject_or_none(db, _product_change_payment_subject_id(db, order, payment_order))
    if subject is None:
        return None
    snapshot = _business_subject_snapshot(subject)
    if payment_order is not None and payment_order.business_subject_id != subject.id:
        payment_order.business_subject_id = subject.id
        payment_order.business_subject_name = subject.subject_name
        payment_order.business_subject_snapshot = snapshot
        db.add(payment_order)
    return subject


def _receipt_account_for_product_change_payment(db: Session, order: COrder, payment_order: CPaymentOrder | None = None) -> SystemReceiptAccount | None:
    """Return the receipt account that should carry product-change extra-payment ledgers."""
    subject = _ensure_order_payment_subject(db, order, payment_order)
    receipt_account = _active_receipt_account_by_id(db, order.receipt_account_id)
    if receipt_account is not None and (subject is None or receipt_account.business_subject_id == subject.id):
        return receipt_account
    return _receipt_account_for_subject(db, subject.id if subject else None)


def _department_name(db: Session, department_id: int | None) -> str | None:
    """Return one department name."""
    if not department_id:
        return None
    return db.query(UnifiedDepartment.name).filter(UnifiedDepartment.id == department_id, UnifiedDepartment.is_deleted.is_(False)).scalar()


def _user_snapshot(db: Session, user_id: int | None) -> dict[str, Any] | None:
    """Return a stable user snapshot."""
    if not user_id:
        return None
    user = db.query(UnifiedUser).filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False)).first()
    if user is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-USER-404", "内部推荐员工不存在", 404)
    return {
        "id": user.id,
        "name": user.real_name or user.username,
        "departmentId": user.department_id,
        "departmentName": _department_name(db, user.department_id),
    }


def _active_fee_rows(db: Session, order: COrder) -> list[COrderFeeItem]:
    """Return existing order fee rows, creating fallback rows when needed."""
    rows = db.query(COrderFeeItem).filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False)).order_by(COrderFeeItem.id.asc()).all()
    if rows:
        return rows
    ensure_product_fee_snapshot(db, order, order.updated_by or order.created_by)
    return db.query(COrderFeeItem).filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False)).order_by(COrderFeeItem.id.asc()).all()


def _order_fee_snapshot(rows: list[COrderFeeItem]) -> list[dict[str, Any]]:
    """Build current effective fee snapshot from order fee rows."""
    items: list[dict[str, Any]] = []
    for row in rows:
        amount = _to_decimal(row.amount)
        refunded = _to_decimal(row.refunded_amount)
        effective = max(Decimal("0.00"), amount - refunded)
        items.append(
            {
                "sourceComponentId": row.source_component_id,
                "componentCode": row.component_code,
                "componentName": row.component_name,
                "componentType": row.component_type,
                "amount": _money(effective),
                "originalAmount": _money(amount),
                "refundedAmount": _money(refunded),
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
        )
    return items


def _target_fee_snapshot(db: Session, product: CourseProduct) -> list[dict[str, Any]]:
    """Build target product fee snapshot."""
    rows = (
        db.query(CourseProductFeeComponent)
        .filter(CourseProductFeeComponent.product_id == product.id, CourseProductFeeComponent.is_deleted.is_(False), CourseProductFeeComponent.status == "ACTIVE")
        .order_by(CourseProductFeeComponent.sort.asc(), CourseProductFeeComponent.id.asc())
        .all()
    )
    if not rows:
        return [
            {
                "sourceComponentId": None,
                "componentCode": "DEFAULTCOURSEFEE",
                "componentName": "培训费",
                "componentType": "COURSE_FEE",
                "amount": _money(product.sale_price),
                "revenueIncluded": True,
                "commissionIncluded": True,
                "refundable": True,
                "payableRequired": False,
                "payableType": "NONE",
                "payeeType": None,
                "payeeId": None,
                "payeeName": None,
                "payeeSnapshot": {},
                "snapshotJson": {"source": "fallback", "productSalePrice": _money(product.sale_price)},
            }
        ]
    items: list[dict[str, Any]] = []
    for row in rows:
        items.append(
            {
                "sourceComponentId": row.id,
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
                "snapshotJson": {
                    "sourceComponentId": row.id,
                    "pricingMode": row.pricing_mode,
                    "revenueIncluded": row.revenue_included,
                    "commissionIncluded": row.commission_included,
                    "refundable": row.refundable,
                    "payableRequired": row.payable_required,
                    "payableType": row.payable_type,
                    "payoutLimit": row.payout_limit,
                },
            }
        )
    return items


def _fee_snapshot_value(item: dict[str, Any], key: str, default: Any = None) -> Any:
    """Return a value from a fee snapshot with snake-case fallback."""
    if key in item:
        return item.get(key)
    snake_key = "".join([f"_{char.lower()}" if char.isupper() else char for char in key]).lstrip("_")
    return item.get(snake_key, default)


def _create_product_change_target_fee_items(
    db: Session,
    target_order: COrder,
    source_order: COrder,
    item: COrderProductChangeApplication,
    operator_id: int,
) -> list[COrderFeeItem]:
    """Move source fee details to target order and recalculate training fee by deal price."""
    db.query(COrderFeeItem).filter(COrderFeeItem.order_id == target_order.id, COrderFeeItem.is_deleted.is_(False)).update(
        {COrderFeeItem.is_deleted: True, COrderFeeItem.updated_by: operator_id},
        synchronize_session=False,
    )
    source_rows = (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id == source_order.id, COrderFeeItem.is_deleted.is_(False))
        .order_by(COrderFeeItem.id.asc())
        .all()
    )
    if not source_rows:
        ensure_product_fee_snapshot(db, source_order, operator_id)
        db.flush()
        source_rows = (
            db.query(COrderFeeItem)
            .filter(COrderFeeItem.order_id == source_order.id, COrderFeeItem.is_deleted.is_(False))
            .order_by(COrderFeeItem.id.asc())
            .all()
        )
    if not source_rows:
        return ensure_product_fee_snapshot(db, target_order, operator_id)
    rows: list[COrderFeeItem] = []
    target_fee_total = _product_change_target_fee_total(item)
    non_training_total = sum(
        (
            _to_decimal(source_row.amount)
            for source_row in source_rows
            if source_row.component_type != "COURSE_FEE" and source_row.component_name != "培训费"
        ),
        Decimal("0.00"),
    )
    training_fee_amount = (target_fee_total - non_training_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if training_fee_amount < 0:
        raise AppError(
            "C-ORDER-PRODUCT-CHANGE-FEE-001",
            "产品变更新订单成交价不能小于原订单非培训费费用项合计",
            400,
        )
    training_fee_applied = False
    for source_row in source_rows:
        is_training_fee = source_row.component_type == "COURSE_FEE" or source_row.component_name == "培训费"
        amount = _to_decimal(source_row.amount)
        recalculated_amount: Decimal | None = None
        if is_training_fee and not training_fee_applied:
            amount = training_fee_amount
            recalculated_amount = training_fee_amount
            training_fee_applied = True
        elif is_training_fee:
            source_row.is_deleted = True
            source_row.updated_by = operator_id
            db.add(source_row)
            continue
        fee_item = COrderFeeItem(
            order_id=target_order.id,
            product_id=target_order.product_id,
            source_component_id=source_row.source_component_id,
            component_code=source_row.component_code,
            component_name=source_row.component_name,
            component_type=source_row.component_type,
            amount=amount,
            paid_amount=0,
            refunded_amount=0,
            revenue_included=source_row.revenue_included,
            commission_included=source_row.commission_included,
            refundable=source_row.refundable,
            payable_required=source_row.payable_required,
            payable_type=source_row.payable_type,
            payable_status="PENDING" if source_row.payable_required else "NONE",
            payout_limit=source_row.payout_limit,
            payout_count=0,
            payout_status="NONE",
            payee_type=source_row.payee_type,
            payee_id=source_row.payee_id,
            payee_name=source_row.payee_name,
            payee_snapshot=source_row.payee_snapshot or {},
            owner_id=target_order.owner_id,
            created_by=operator_id,
            updated_by=operator_id,
            snapshot_json={
                **(source_row.snapshot_json or {}),
                "source": "product_change_source_fee_migration",
                "sourceOrderId": source_order.id,
                "sourceOrderNo": source_order.order_no,
                "sourceFeeItemId": source_row.id,
                "targetFeeTotal": _money(target_fee_total),
                "trainingFeeRecalculatedAmount": _money(recalculated_amount) if recalculated_amount is not None else None,
                "productChangeApplicationId": item.id,
                "productChangeApplicationNo": item.application_no,
            },
        )
        db.add(fee_item)
        rows.append(fee_item)
        source_row.is_deleted = True
        source_row.updated_by = operator_id
        db.add(source_row)
    if not training_fee_applied:
        fee_item = COrderFeeItem(
            order_id=target_order.id,
            product_id=target_order.product_id,
            source_component_id=None,
            component_code="PRODUCTCHANGEEXTRACOURSEFEE",
            component_name="培训费",
            component_type="COURSE_FEE",
            amount=training_fee_amount,
            paid_amount=0,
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
                "source": "product_change_training_fee_recalculation",
                "sourceOrderId": source_order.id,
                "sourceOrderNo": source_order.order_no,
                "targetFeeTotal": _money(target_fee_total),
                "trainingFeeRecalculatedAmount": _money(training_fee_amount),
                "productChangeApplicationId": item.id,
                "productChangeApplicationNo": item.application_no,
            },
        )
        db.add(fee_item)
        rows.append(fee_item)
    revenue_amount = sum((_to_decimal(row.amount) for row in rows if row.revenue_included), Decimal("0.00"))
    commission_amount = sum((_to_decimal(row.amount) for row in rows if row.commission_included), Decimal("0.00"))
    target_order.revenue_amount = _money(revenue_amount)
    target_order.commission_base_amount = _money(commission_amount)
    db.add(target_order)
    return rows


def _sync_product_change_target_fee_item_payments(
    fee_items: list[COrderFeeItem],
    paid_amount: Decimal,
    operator_id: int,
) -> None:
    """Mark migrated product-change fee details as fully paid for service-right display."""
    for fee_item in fee_items:
        amount = _to_decimal(fee_item.amount)
        fee_item.paid_amount = _money(amount)
        fee_item.updated_by = operator_id


def _sum_fee(items: list[dict[str, Any]], predicate: str | None = None) -> Decimal:
    """Sum fee snapshot amounts, optionally by boolean flag."""
    total = Decimal("0.00")
    for item in items:
        if predicate is None or bool(item.get(predicate)):
            total += _to_decimal(item.get("amount"))
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _course_fee_amount(items: list[dict[str, Any]]) -> Decimal:
    """Return the training-fee amount from fee snapshots."""
    total = Decimal("0.00")
    for item in items:
        if item.get("componentType") == "COURSE_FEE" or item.get("componentName") == "培训费":
            total += _to_decimal(item.get("amount"))
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _fee_diff_items(source_items: list[dict[str, Any]], target_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build fee diff rows keyed by component code."""
    source_map = {str(item.get("componentCode")): item for item in source_items}
    target_map = {str(item.get("componentCode")): item for item in target_items}
    codes = list(dict.fromkeys([*source_map.keys(), *target_map.keys()]))
    rows: list[dict[str, Any]] = []
    for code in codes:
        source = source_map.get(code, {})
        target = target_map.get(code, {})
        source_amount = _to_decimal(source.get("amount"))
        target_amount = _to_decimal(target.get("amount"))
        base = target or source
        rows.append(
            {
                "componentCode": code,
                "componentName": base.get("componentName"),
                "componentType": base.get("componentType"),
                "sourceAmount": _money(source_amount),
                "targetAmount": _money(target_amount),
                "diffAmount": _money(target_amount - source_amount),
                "revenueIncluded": bool(base.get("revenueIncluded")),
                "commissionIncluded": bool(base.get("commissionIncluded")),
                "refundable": bool(base.get("refundable")),
                "payableRequired": bool(base.get("payableRequired")),
                "payableType": base.get("payableType"),
            }
        )
    return rows


def _refundable_decrease_amount(diff_items: list[dict[str, Any]]) -> Decimal:
    """Return refundable portion of negative fee difference."""
    total = Decimal("0.00")
    for row in diff_items:
        diff = _to_decimal(row.get("diffAmount"))
        if diff < 0 and row.get("refundable"):
            total += abs(diff)
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _positive_diff_after_discount(diff: Decimal, discount: Decimal) -> Decimal:
    """Apply discount to one positive diff without turning it negative."""
    if diff <= 0:
        return diff.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return max(diff - discount, Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _validate_product_change_deal_price(source_total: Decimal, target_total: Decimal, deal_price: object | None) -> Decimal:
    """Return normalized product-change deal price."""
    if target_total >= source_total:
        if deal_price is not None:
            raise AppError("C-ORDER-PRODUCT-CHANGE-DEAL-PRICE-001", "仅目标产品低于原产品价格时可以设置成交价格", 400)
        return target_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if deal_price is None:
        return target_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    normalized = _to_decimal(deal_price)
    if normalized < 0:
        raise AppError("C-ORDER-PRODUCT-CHANGE-DEAL-PRICE-002", "成交价格不能小于0", 400)
    return normalized.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _student_other_active_product_ids(db: Session, order: COrder) -> set[int]:
    """Return active product ids from the same student's other orders."""
    conditions = []
    if order.student_id:
        conditions.append(COrder.student_id == order.student_id)
    normalized_phone = _normalize_phone(order.phone)
    if normalized_phone:
        conditions.append(COrder.phone == normalized_phone)
    if not conditions:
        return set()
    rows = (
        db.query(COrder.product_id)
        .filter(
            COrder.is_deleted.is_(False),
            COrder.id != order.id,
            COrder.product_id.is_not(None),
            or_(*conditions),
            or_(COrder.order_effect_status.is_(None), COrder.order_effect_status != "INVALID"),
            or_(COrder.status.is_(None), COrder.status.notin_(["CANCELED", "CANCELLED"])),
            or_(COrder.refund_status.is_(None), COrder.refund_status.notin_(["REFUNDED", "REFUND_SUCCESS"])),
        )
        .all()
    )
    return {int(row[0]) for row in rows if row[0]}


def _assert_product_change_target_product_allowed(db: Session, order: COrder, target_product_id: int) -> None:
    """Ensure target product is not the current product or another active product of the same student."""
    if target_product_id == order.product_id:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PRODUCT-002", "目标产品不能与当前产品相同", 400)
    if target_product_id in _student_other_active_product_ids(db, order):
        raise AppError("C-ORDER-PRODUCT-CHANGE-PRODUCT-003", "该学员其他有效订单已包含该产品，不能重复变更", 400)


def _preview_payload(db: Session, order: COrder, target_product_id: int, deal_price: object | None = None) -> dict[str, Any]:
    """Build product change preview payload."""
    if not target_product_id:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PRODUCT-001", "请选择目标产品", 400)
    target = db.query(CourseProduct).filter(CourseProduct.id == target_product_id, CourseProduct.is_deleted.is_(False)).first()
    if target is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PRODUCT-404", "目标产品不存在", 404)
    _assert_product_change_target_product_allowed(db, order, target.id)

    source_items = _order_fee_snapshot(_active_fee_rows(db, order))
    target_items = _target_fee_snapshot(db, target)
    diff_items = _fee_diff_items(source_items, target_items)

    source_total = _to_decimal(order.amount)
    target_total = _to_decimal(target.sale_price)
    source_revenue = _sum_fee(source_items, "revenueIncluded")
    target_revenue = _sum_fee(target_items, "revenueIncluded")
    source_training_fee = _course_fee_amount(source_items)
    target_training_fee = _course_fee_amount(target_items)
    source_refundable = _sum_fee(source_items, "refundable")
    target_refundable = _sum_fee(target_items, "refundable")
    final_deal_price = _validate_product_change_deal_price(source_total, target_total, deal_price)
    total_diff = final_deal_price - source_total
    revenue_diff = target_revenue - source_revenue
    commission_diff = max(target_training_fee - source_training_fee, Decimal("0.00"))
    extra_payment_before_discount = max(total_diff, Decimal("0.00"))
    refund_amount = abs(total_diff) if total_diff < 0 else Decimal("0.00")
    actual_refundable = refund_amount
    blocked_refund = Decimal("0.00")
    certificate_name = db.query(Certificate.certificate_name).filter(Certificate.id == target.certificate_id).scalar() if target.certificate_id else None
    risk_snapshot = _build_product_change_risk_snapshot(db, order, target)
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "sourceProductId": order.product_id,
        "sourceProductName": order.product_name,
        "targetProductId": target.id,
        "targetProductName": target.product_name,
        "targetCertificateId": target.certificate_id,
        "targetCertificateName": certificate_name,
        "sourceFeeItems": source_items,
        "targetFeeItems": target_items,
        "feeDiffItems": diff_items,
        "sourceTotalAmount": _money(source_total),
        "targetTotalAmount": _money(target_total),
        "dealPrice": _money(final_deal_price),
        "totalDiffAmount": _money(total_diff),
        "revenueDiffAmount": _money(revenue_diff),
        "commissionDiffAmount": _money(commission_diff),
        "refundableDiffAmount": _money(target_refundable - source_refundable),
        "extraPaymentBeforeDiscount": _money(extra_payment_before_discount),
        "discountAmount": 0,
        "extraPaymentAmount": _money(extra_payment_before_discount),
        "refundAmount": _money(refund_amount),
        "actualRefundableAmount": _money(actual_refundable),
        "blockedRefundAmount": _money(blocked_refund),
        "performanceBaseAmount": _money(commission_diff),
        "specialApprovalRequired": False,
        "riskFlags": risk_snapshot["flags"],
        "riskSnapshot": risk_snapshot,
    }


def _serialize_dt(value: object | None) -> str | None:
    """Serialize datetime-like values for snapshots."""
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _build_product_change_risk_snapshot(db: Session, order: COrder, target: CourseProduct) -> dict[str, Any]:
    """Build non-blocking risk snapshot for product changes."""
    flags: list[str] = []
    target_certificate_name = db.query(Certificate.certificate_name).filter(Certificate.id == target.certificate_id).scalar() if target.certificate_id else None
    exam_rows = (
        db.query(EducationExamArrangement)
        .filter(EducationExamArrangement.order_id == order.id)
        .order_by(EducationExamArrangement.created_at.desc(), EducationExamArrangement.id.desc())
        .limit(5)
        .all()
    )
    exam_items = [
        {
            "id": row.id,
            "roundNo": row.round_no,
            "paymentNo": row.payment_no,
            "attemptNo": row.attempt_no,
            "registrationStatus": row.registration_status,
            "preselectedExamTime": _serialize_dt(row.preselected_exam_time),
            "admissionExamTime": _serialize_dt(row.admission_exam_time),
            "examSite": row.exam_site,
            "examAddress": row.exam_address,
        }
        for row in exam_rows
    ]
    if exam_items:
        flags.append("HAS_EXAM_ARRANGEMENT")
    if exam_items and order.certificate_id and target.certificate_id and order.certificate_id != target.certificate_id:
        flags.append("CERTIFICATE_CHANGED_WITH_EXAM")

    payable_rows = (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id == order.id, COrderFeeItem.payable_required.is_(True), COrderFeeItem.is_deleted.is_(False))
        .order_by(COrderFeeItem.id.asc())
        .all()
    )
    payable_items = [
        {
            "id": row.id,
            "componentCode": row.component_code,
            "componentName": row.component_name,
            "amount": _money(row.amount),
            "payableStatus": row.payable_status,
            "payoutStatus": row.payout_status,
            "payoutCount": row.payout_count,
            "lastAppraisalApplicationId": row.last_appraisal_application_id,
            "lastPaidAt": _serialize_dt(row.last_paid_at),
        }
        for row in payable_rows
    ]
    if payable_items:
        flags.append("HAS_APPRAISAL_PAYABLE")
    if any(item["payableStatus"] == "PAID" or item["payoutCount"] for item in payable_items):
        flags.append("HAS_PAID_APPRAISAL_FEE")

    appraisal_pairs = (
        db.query(FinanceAppraisalFeeApplicationItem, FinanceAppraisalFeeApplication)
        .join(FinanceAppraisalFeeApplication, FinanceAppraisalFeeApplication.id == FinanceAppraisalFeeApplicationItem.application_id)
        .filter(
            FinanceAppraisalFeeApplicationItem.order_id == order.id,
            FinanceAppraisalFeeApplicationItem.is_deleted.is_(False),
            FinanceAppraisalFeeApplication.is_deleted.is_(False),
        )
        .order_by(FinanceAppraisalFeeApplication.created_at.desc(), FinanceAppraisalFeeApplication.id.desc())
        .limit(5)
        .all()
    )
    appraisal_items = [
        {
            "applicationId": application.id,
            "applicationNo": application.application_no,
            "approvalStatus": application.approval_status,
            "paymentStatus": application.payment_status,
            "feeAmount": _money(item.fee_amount),
            "paidAmount": _money(application.paid_amount),
            "paidAt": _serialize_dt(application.paid_at or item.paid_at),
            "appraisalOrgName": item.appraisal_org_name or application.appraisal_org_name,
        }
        for item, application in appraisal_pairs
    ]
    if appraisal_items and "HAS_APPRAISAL_PAYABLE" not in flags:
        flags.append("HAS_APPRAISAL_PAYABLE")
    if any(row["paymentStatus"] == "PAID" or _to_decimal(row["paidAmount"]) > 0 for row in appraisal_items) and "HAS_PAID_APPRAISAL_FEE" not in flags:
        flags.append("HAS_PAID_APPRAISAL_FEE")

    return {
        "flags": flags,
        "messages": _risk_messages(flags),
        "sourceCertificateId": order.certificate_id,
        "sourceCertificateName": order.certificate_name,
        "targetCertificateId": target.certificate_id,
        "targetCertificateName": target_certificate_name,
        "examArrangementCount": len(exam_items),
        "examArrangements": exam_items,
        "appraisalPayableCount": len(payable_items),
        "appraisalPayables": payable_items,
        "appraisalApplicationCount": len(appraisal_items),
        "appraisalApplications": appraisal_items,
    }


def _risk_messages(flags: list[str]) -> list[str]:
    """Return Chinese risk messages for product-change flags."""
    messages: list[str] = []
    if "HAS_EXAM_ARRANGEMENT" in flags:
        messages.append("当前订单已有考试安排，产品变更不会自动删除、重排或改写历史考试安排，生效后请教务人工核对。")
    if "CERTIFICATE_CHANGED_WITH_EXAM" in flags:
        messages.append("当前订单已有考试安排且新旧证书不同，请审批时重点核对考试安排是否需要调整。")
    if "HAS_APPRAISAL_PAYABLE" in flags:
        messages.append("当前订单已有鉴定费应付或支出记录，产品变更不会自动撤回、冲销或重算鉴定费。")
    if "HAS_PAID_APPRAISAL_FEE" in flags:
        messages.append("当前订单存在已付款鉴定费，产品变更后如需调整请由财务按独立流程处理。")
    return messages


def _apply_product_change_discount(preview: dict[str, Any], discount_amount: object | None, discount_reason: str | None) -> dict[str, Any]:
    """Apply discount validation to one product-change preview."""
    discount = _to_decimal(discount_amount)
    before_discount = _to_decimal(preview.get("extraPaymentBeforeDiscount") if "extraPaymentBeforeDiscount" in preview else preview.get("extraPaymentAmount"))
    if discount < 0:
        raise AppError("C-ORDER-PRODUCT-CHANGE-DISCOUNT-001", "优惠抵扣金额不能小于0", 400)
    if discount > 0 and before_discount <= 0:
        raise AppError("C-ORDER-PRODUCT-CHANGE-DISCOUNT-002", "仅升级补款场景可以填写优惠抵扣", 400)
    if discount > before_discount:
        raise AppError("C-ORDER-PRODUCT-CHANGE-DISCOUNT-003", "优惠抵扣金额不能超过产品差额", 400)
    normalized_reason = _normalize_text(discount_reason)
    if discount > 0 and not normalized_reason:
        raise AppError("C-ORDER-PRODUCT-CHANGE-DISCOUNT-004", "填写优惠抵扣时必须填写优惠原因", 400)
    target_items = preview.get("targetFeeItems") or []
    source_revenue = _sum_fee(preview.get("sourceFeeItems") or [], "revenueIncluded")
    target_revenue = _sum_fee(target_items, "revenueIncluded")
    source_training_fee = _course_fee_amount(preview.get("sourceFeeItems") or [])
    target_training_fee = _course_fee_amount(target_items)
    revenue_diff = _positive_diff_after_discount(target_revenue - source_revenue, discount)
    commission_diff = _positive_diff_after_discount(target_training_fee - source_training_fee, discount)
    extra_payment_amount = max(before_discount - discount, Decimal("0.00"))
    return {
        **preview,
        "targetFeeItems": target_items,
        "feeDiffItems": _fee_diff_items(preview.get("sourceFeeItems") or [], target_items),
        "revenueDiffAmount": _money(revenue_diff),
        "commissionDiffAmount": _money(commission_diff),
        "extraPaymentBeforeDiscount": _money(before_discount),
        "discountAmount": _money(discount),
        "discountReason": normalized_reason,
        "extraPaymentAmount": _money(extra_payment_amount),
        "performanceBaseAmount": _money(max(commission_diff, Decimal("0.00"))),
    }


def _assert_order_change_allowed(db: Session, order: COrder) -> None:
    """Ensure one order can apply for product change."""
    if order.status in {"PENDING_PAY", "CANCELLED", "CANCELED", "REFUNDED"} or order.payment_status not in {"PAID"}:
        raise AppError("C-ORDER-PRODUCT-CHANGE-STATUS-001", "当前订单不可申请变更产品", 400)
    if order.order_effect_status != "VALID":
        raise AppError("C-ORDER-PRODUCT-CHANGE-EFFECT-001", "订单已失效，不能变更产品", 400)
    active_refund = (
        db.query(COrderRefundApplication.id)
        .filter(
            COrderRefundApplication.order_id == order.id,
            COrderRefundApplication.refund_status.in_({"PENDING_APPROVAL", "APPROVING", "PENDING_REFUND", "REFUNDING", "FINANCE_PENDING", "SUPPLIER_REFUND_PENDING"}),
            COrderRefundApplication.is_deleted.is_(False),
        )
        .first()
    )
    if active_refund is not None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-REFUND-001", "当前订单已有进行中的退费申请", 409)
    active_change = (
        db.query(COrderProductChangeApplication.id)
        .filter(
            COrderProductChangeApplication.order_id == order.id,
            COrderProductChangeApplication.change_status.in_(ACTIVE_CHANGE_STATUSES),
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .first()
    )
    if active_change is not None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-DUP-001", "当前订单已有进行中的产品变更申请", 409)
    if db.query(FinanceSupplierExpense.id).filter(FinanceSupplierExpense.order_id == order.id, FinanceSupplierExpense.is_deleted.is_(False)).first():
        raise AppError("C-ORDER-PRODUCT-CHANGE-SUPPLIER-001", "订单已生成供应商支出，不能变更产品", 400)


def _candidate_block_reason(db: Session, order: COrder) -> str | None:
    """Return why one order cannot be selected for product change."""
    try:
        _assert_order_change_allowed(db, order)
    except AppError as exc:
        return exc.message
    return None


def _normalize_change_keyword(keyword: str | None) -> str | None:
    """Normalize one candidate search keyword."""
    if keyword is None:
        return None
    normalized = _normalize_text(keyword).strip()
    return normalized or None


def _keyword_parts(keyword: str | None) -> tuple[str | None, str | None]:
    """Return normalized phone and id-card candidates from one keyword."""
    normalized = _normalize_change_keyword(keyword)
    if not normalized:
        return None, None
    upper = normalized.upper()
    digits = "".join(ch for ch in normalized if ch.isdigit())
    if len(upper) in {15, 18}:
        return None, upper
    return (_normalize_phone(normalized) if len(digits) >= 7 else None), None


def _order_student_identity(db: Session, order: COrder) -> tuple[str | None, str | None]:
    """Return normalized student phone and id-card values for one order."""
    phone = _normalize_phone(order.phone)
    id_card_no = None
    if order.student_id:
        student = db.query(Student.phone, Student.id_card_no).filter(Student.id == order.student_id, Student.is_deleted.is_(False)).first()
        if student:
            phone = phone or _normalize_phone(student.phone)
            id_card_no = _normalize_text(student.id_card_no)
    if not id_card_no and isinstance(order.student_material_snapshot, dict):
        id_card_no = _normalize_text(order.student_material_snapshot.get("idCardNo") or order.student_material_snapshot.get("id_card_no"))
    return phone, id_card_no.upper() if id_card_no else None


def _source_keyword_matches_order(db: Session, order: COrder, keyword: str | None) -> bool:
    """Return whether one source keyword matches the selected order identity."""
    phone_keyword, id_card_keyword = _keyword_parts(keyword)
    order_phone, order_id_card = _order_student_identity(db, order)
    if phone_keyword and order_phone == phone_keyword:
        return True
    if id_card_keyword and order_id_card == id_card_keyword:
        return True
    return False


def _assert_product_change_source_access(
    db: Session,
    current_user: UnifiedUser,
    order: COrder,
    operation_scope: dict[str, Any] | None,
    source_keyword: str | None = None,
) -> None:
    """Allow normal scoped access or candidate-search verified cross-owner access."""
    if source_keyword and _source_keyword_matches_order(db, order, source_keyword):
        return
    assert_c_order_operation_scope(
        db,
        current_user,
        order,
        "crm:c-order:product-change-apply",
        operation_scope=operation_scope,
    )


def _mask_phone(value: str | None) -> str | None:
    """Mask one phone number for candidate search results."""
    normalized = _normalize_phone(value)
    if not normalized or len(normalized) < 7:
        return normalized
    return f"{normalized[:3]}****{normalized[-4:]}"


def _mask_id_card_no(value: str | None) -> str | None:
    """Mask one id card number for candidate search results."""
    normalized = _normalize_text(value)
    if not normalized:
        return None
    if len(normalized) <= 8:
        return normalized
    return f"{normalized[:4]}********{normalized[-4:]}"


def _search_product_change_candidates(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None,
    *,
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    """Search selectable source orders for product change by phone or id card."""
    normalized_keyword = _normalize_change_keyword(keyword)
    if not normalized_keyword:
        raise AppError("C-ORDER-PRODUCT-CHANGE-CANDIDATE-001", "请输入手机号或身份证号", 400)
    phone_keyword, id_card_keyword = _keyword_parts(normalized_keyword)
    query = (
        db.query(COrder)
        .outerjoin(Student, Student.id == COrder.student_id)
        .filter(COrder.is_deleted.is_(False))
    )
    if phone_keyword:
        query = query.filter(or_(COrder.phone == phone_keyword, Student.phone == phone_keyword))
    elif id_card_keyword:
        query = query.filter(
            or_(
                Student.id_card_no == id_card_keyword,
                func.upper(COrder.student_material_snapshot.op("->>")("idCardNo")) == id_card_keyword,
                func.upper(COrder.student_material_snapshot.op("->>")("id_card_no")) == id_card_keyword,
            )
        )
    else:
        raise AppError("C-ORDER-PRODUCT-CHANGE-CANDIDATE-002", "请输入手机号或身份证号", 400)
    total = query.count()
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    items = []
    for row in rows:
        block_reason = _candidate_block_reason(db, row)
        items.append(
            {
                "id": row.id,
                "orderNo": row.order_no,
                "customerName": row.customer_name,
                "phone": _mask_phone(row.phone),
                "idCardNo": _mask_id_card_no(_order_student_identity(db, row)[1]),
                "productName": row.product_name,
                "amount": _money(row.amount),
                "paidAmount": _money(row.paid_amount),
                "ownerId": row.owner_id,
                "ownerName": owner_map.get(row.owner_id, {}).get("name"),
                "paymentStatus": row.payment_status,
                "status": row.status,
                "orderEffectStatus": row.order_effect_status,
                "orderEffectReason": row.order_effect_reason,
                "dealPayMethod": row.deal_pay_method,
                "paymentBusinessSubjectId": row.payment_business_subject_id,
                "paymentBusinessSubjectName": row.payment_business_subject_name,
                "receiptAccountId": row.receipt_account_id,
                "receiptAccountSnapshot": row.receipt_account_snapshot,
                "replaceable": block_reason is None,
                "blockReason": block_reason,
            }
        )
    return {"keyword": normalized_keyword, "items": items, "total": total, "page": page, "pageSize": page_size}


def list_c_order_product_change_candidates(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None,
    *,
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    """Return candidate source orders for cross-owner product change."""
    result = _search_product_change_candidates(db, current_user, keyword, page=page, page_size=page_size)
    set_audit_target("c_order_product_change_candidate", None, result.get("keyword"))
    set_audit_content(f"搜索产品变更候选订单，关键字【{result.get('keyword')}】，命中 {result.get('total', 0)} 条")
    set_audit_diff({"keyword": result.get("keyword"), "total": result.get("total", 0)})
    return result


def _try_lock_product_change_order(db: Session, order_id: int) -> None:
    """Acquire a transaction-level lock for one order product-change submission."""
    locked = db.execute(text("SELECT pg_try_advisory_xact_lock(:lock_key)"), {"lock_key": int(order_id)}).scalar()
    if not locked:
        raise AppError("C-ORDER-PRODUCT-CHANGE-LOCKED", "当前订单产品变更正在提交中，请稍后刷新查看", 409)


def _prepare_hanlian_academy_product_change_snapshot(db: Session, order: COrder, item: COrderProductChangeApplication) -> None:
    """Store Hanlian Academy product-change sync context before order product fields change."""
    from app.services.hanlian_academy_sync import resolve_product_change_sync_context

    context = resolve_product_change_sync_context(db, order, item)
    source_snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
    source_snapshot["hanlianAcademy"] = {
        **context,
        "sourceProductId": item.source_product_id,
        "targetProductId": item.target_product_id,
        "sourceCertificateId": item.source_certificate_id,
        "targetCertificateId": item.target_certificate_id,
        "resolvedAt": _now_utc().isoformat(),
    }
    item.source_snapshot = source_snapshot


def sync_applied_product_change_to_hanlian_academy(db: Session, application_id: int, operator: UnifiedUser | None = None) -> None:
    """Synchronize an applied product change to Hanlian Academy and swallow remote errors."""
    from app.services.hanlian_academy_sync import sync_product_change_to_hanlian_academy

    sync_product_change_to_hanlian_academy(db, application_id, operator)


def _copy_product_change_order_columns(order: COrder) -> dict[str, Any]:
    """Copy inherited scalar columns for a product-change target order."""
    mapper = sa_inspect(COrder)
    return {
        column.key: getattr(order, column.key)
        for column in mapper.columns
        if column.key not in PRODUCT_CHANGE_ORDER_CLONE_EXCLUDED_COLUMNS
    }


def _product_change_target_order_amount(item: COrderProductChangeApplication) -> Decimal:
    """Return the target order amount for one applied product change."""
    return max(_to_decimal(item.extra_payment_amount), Decimal("0.00"))


def _product_change_target_fee_total(item: COrderProductChangeApplication) -> Decimal:
    """Return the target fee item total based on the product-change deal price."""
    return max(
        _to_decimal(item.deal_price if item.deal_price is not None else item.target_total_amount),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _clone_order_for_product_change_target(
    db: Session,
    source_order: COrder,
    item: COrderProductChangeApplication,
    operator_id: int,
) -> COrder:
    """Create the new target order that carries product-change rights."""
    target_amount = _product_change_target_order_amount(item)
    inherited_values = _copy_product_change_order_columns(source_order)
    legacy_payload = dict(source_order.legacy_payload or {})
    legacy_payload.update(
        {
            "productChangeSourceOrderId": source_order.id,
            "productChangeSourceOrderNo": source_order.order_no,
            "productChangeApplicationId": item.id,
            "productChangeApplicationNo": item.application_no,
        }
    )
    target_order = COrder(
        **inherited_values,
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
        deal_pay_method=item.deal_pay_method or ("ONLINE" if target_amount > 0 else None),
        payment_business_subject_id=item.payment_business_subject_id,
        payment_business_subject_name=item.payment_business_subject_name,
        payment_business_subject_snapshot=item.payment_business_subject_snapshot,
        receipt_account_id=item.receipt_account_id,
        receipt_account_snapshot=item.receipt_account_snapshot,
        fund_ledger_id=item.extra_fund_ledger_id,
        deposit_enabled=False,
        deposit_amount=None,
        refund_status=None,
        invoice_status=None,
        order_effect_status="VALID",
        order_effect_reason=None,
        source_type=PRODUCT_CHANGE_NEW_ORDER_SOURCE_TYPE,
        source_id=item.id,
        source_owner_id=source_order.owner_id,
        legacy_payload=legacy_payload,
        created_by=operator_id,
        updated_by=operator_id,
        remark=f"由订单【{source_order.order_no}】产品变更生成；申请单【{item.application_no}】",
    )
    source_snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
    hanlian_snapshot = source_snapshot.get("hanlianAcademy") if isinstance(source_snapshot.get("hanlianAcademy"), dict) else {}
    if hanlian_snapshot.get("newProductClassId") is not None:
        target_order.legacy_class_id = hanlian_snapshot.get("newProductClassId")
    db.add(target_order)
    db.flush()
    fee_items = _create_product_change_target_fee_items(db, target_order, source_order, item, operator_id)
    db.flush()
    _sync_product_change_target_fee_item_payments(fee_items, target_amount, operator_id)
    return target_order


def _bind_product_change_extra_payment_to_target_order(
    db: Session,
    item: COrderProductChangeApplication,
    target_order: COrder,
    operator_id: int,
) -> None:
    """Move product-change extra-payment records onto the generated target order."""
    if _to_decimal(item.extra_payment_amount) <= 0:
        return
    payment_orders = (
        db.query(CPaymentOrder)
        .filter(
            CPaymentOrder.target_type == "C_ORDER_PRODUCT_CHANGE",
            CPaymentOrder.target_id == item.id,
        )
        .all()
    )
    for payment_order in payment_orders:
        payment_order.order_id = target_order.id
        payment_order.updated_by = operator_id
        db.add(payment_order)

    payment_records = (
        db.query(CPaymentRecord)
        .filter(
            CPaymentRecord.target_type == "C_ORDER_PRODUCT_CHANGE",
            CPaymentRecord.target_id == item.id,
            CPaymentRecord.is_deleted.is_(False),
        )
        .all()
    )
    for payment_record in payment_records:
        payment_record.order_id = target_order.id
        payment_record.owner_id = target_order.owner_id
        payment_record.updated_by = operator_id
        db.add(payment_record)

    ledgers = (
        db.query(FinanceFundLedger)
        .filter(
            FinanceFundLedger.source_table == "c_order_product_change_applications",
            FinanceFundLedger.source_id == item.id,
            FinanceFundLedger.biz_type == "PRODUCT_CHANGE_EXTRA_PAYMENT",
            FinanceFundLedger.is_deleted.is_(False),
        )
        .all()
    )
    for ledger in ledgers:
        ledger.order_id = target_order.id
        ledger.owner_id = target_order.owner_id
        ledger.updated_by = operator_id
        db.add(ledger)


def _receipt_account_snapshot_for_product_change(receipt_account: SystemReceiptAccount | None) -> dict[str, Any] | None:
    """Build a compact receipt account snapshot for product-change payment."""
    if receipt_account is None:
        return None
    return {
        "id": receipt_account.id,
        "businessSubjectId": receipt_account.business_subject_id,
        "businessSubjectName": receipt_account.business_subject_name,
        "accountName": receipt_account.account_name,
        "bankName": receipt_account.bank_name,
        "accountNoMasked": receipt_account.account_no_masked,
        "accountType": receipt_account.account_type,
    }


def _resolve_product_change_payment_context(
    db: Session,
    payload: COrderProductChangeApplicationCreateRequest,
    extra_payment_amount: object,
) -> tuple[str | None, SystemInvoiceSubject | None, SystemReceiptAccount | None, FinanceFundLedger | None]:
    """Resolve product-change payment method, subject, account and optional ledger."""
    if _to_decimal(extra_payment_amount) <= 0:
        return None, None, None, None
    deal_pay_method = (payload.deal_pay_method or "ONLINE").strip().upper()
    if deal_pay_method not in {"ONLINE", "SCAN_PAY", "BANK_TRANSFER"}:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-METHOD-001", "产品变更补款支付方式不合法", 400)
    subject = None
    receipt_account = None
    ledger = None
    if deal_pay_method in {"ONLINE", "SCAN_PAY"}:
        if payload.business_subject_id is None:
            raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-SUBJECT-001", "在线支付请选择支付主体", 400)
        subject = _active_business_subject_or_none(db, payload.business_subject_id)
        if subject is None:
            raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-SUBJECT-002", "请选择启用中的支付主体", 400)
    if deal_pay_method == "BANK_TRANSFER":
        if payload.receipt_account_id is None:
            raise AppError("C-ORDER-PRODUCT-CHANGE-RECEIPT-ACCOUNT-001", "对公转账请选择到账账户", 400)
        receipt_account = _active_receipt_account_by_id(db, payload.receipt_account_id)
        if receipt_account is None:
            raise AppError("C-ORDER-PRODUCT-CHANGE-RECEIPT-ACCOUNT-002", "请选择启用中的到账账户", 400)
        if receipt_account.business_subject_id:
            subject = _active_business_subject_or_none(db, receipt_account.business_subject_id)
        if payload.fund_ledger_id is not None:
            ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == payload.fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
            if ledger is None:
                raise AppError("C-ORDER-PRODUCT-CHANGE-FUND-LEDGER-001", "选择的收款流水不存在", 404)
            if ledger.direction != "INCOME" or ledger.confirm_status == "VOIDED":
                raise AppError("C-ORDER-PRODUCT-CHANGE-FUND-LEDGER-002", "请选择有效的收入流水", 400)
            if _to_decimal(ledger.unsettled_amount) < _to_decimal(extra_payment_amount):
                raise AppError("C-ORDER-PRODUCT-CHANGE-FUND-LEDGER-003", "流水剩余可匹配金额不足以覆盖本次补款", 400)
            if receipt_account.account_name and ledger.account_name != receipt_account.account_name:
                raise AppError("C-ORDER-PRODUCT-CHANGE-FUND-LEDGER-004", "请选择当前到账账户下的收款流水", 400)
            if receipt_account.account_no_masked and ledger.account_no_masked != receipt_account.account_no_masked:
                raise AppError("C-ORDER-PRODUCT-CHANGE-FUND-LEDGER-005", "请选择当前到账账户下的收款流水", 400)
    return deal_pay_method, subject, receipt_account, ledger


def _confirm_product_change_bank_transfer_payment(
    db: Session,
    item: COrderProductChangeApplication,
    order: COrder,
    ledger: FinanceFundLedger,
    operator: UnifiedUser,
) -> ApprovalInstance | None:
    """Confirm product-change extra payment with a selected bank-transfer ledger."""
    amount = _to_decimal(item.extra_payment_amount)
    if amount <= 0:
        return None
    ledger_unsettled_before = _to_decimal(ledger.unsettled_amount)
    if ledger_unsettled_before < amount:
        raise AppError("C-ORDER-PRODUCT-CHANGE-FUND-LEDGER-006", "流水剩余可匹配金额不足以覆盖本次补款", 400)
    paid_at = ledger.occurred_at or _now_utc()
    payment_record = CPaymentRecord(
        payment_no=_generate_biz_no(db, CPaymentRecord, "payment_no", "PR"),
        order_id=None,
        target_type="C_ORDER_PRODUCT_CHANGE",
        target_id=item.id,
        target_no=item.application_no,
        customer_id=order.customer_id,
        owner_id=item.internal_referrer_id or order.owner_id,
        amount=amount,
        pay_method="BANK_TRANSFER",
        transaction_no=ledger.transaction_no or ledger.ledger_no,
        paid_at=paid_at.isoformat() if hasattr(paid_at, "isoformat") else str(paid_at),
        status="PAID",
        created_by=operator.id,
        updated_by=operator.id,
        remark=f"产品变更对公转账补款：{item.application_no}",
    )
    ledger.settled_amount = float(_to_decimal(ledger.settled_amount) + amount)
    ledger.unsettled_amount = float(max(_to_decimal(ledger.amount) - _to_decimal(ledger.settled_amount), Decimal("0")))
    ledger.match_status = "MATCHED" if _to_decimal(ledger.unsettled_amount) <= Decimal("0") else "PARTIAL_MATCHED"
    ledger.updated_by = operator.id
    allocation = FinanceFundLedgerAllocation(
        fund_ledger_id=ledger.id,
        target_type="C_ORDER_PRODUCT_CHANGE",
        target_id=item.id,
        target_no=item.application_no,
        allocated_amount=float(amount),
        allocated_at=_now_iso(),
        allocated_by=operator.id,
        allocation_source_type="C_ORDER_PRODUCT_CHANGE",
        allocation_source_id=item.id,
        ledger_amount_snapshot=float(_to_decimal(ledger.amount)),
        ledger_unsettled_before=float(ledger_unsettled_before),
        ledger_unsettled_after=float(_to_decimal(ledger.unsettled_amount)),
        target_outstanding_before=float(amount),
        target_outstanding_after=0,
        source_snapshot={"ledgerNo": ledger.ledger_no, "targetNo": item.application_no},
        owner_id=item.internal_referrer_id or order.owner_id,
        created_by=operator.id,
        updated_by=operator.id,
        remark=f"产品变更补款：{item.application_no}",
    )
    db.add_all([payment_record, ledger, allocation])
    db.flush()
    item.extra_fund_ledger_id = ledger.id
    item.change_status = "READY_TO_APPLY"
    item.updated_by = operator.id
    db.add(item)
    approval_instance: ApprovalInstance | None = None
    if item.approval_status == "PENDING_APPROVAL":
        approval_instance = _submit_change_approval(db, item, operator)
    if item.approval_status == "APPROVED":
        _apply_product_change(db, item, operator)
    else:
        _restore_order_status_after_extra_payment_wait(db, item, operator.id)
    return approval_instance


def preview_c_order_product_change(
    db: Session,
    order_id: int,
    target_product_id: int,
    current_user: UnifiedUser,
    operation_scope: dict[str, Any] | None = None,
    source_keyword: str | None = None,
) -> dict:
    """Preview product change fee differences for one order."""
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-ORDER-404", "订单不存在", 404)
    _try_lock_product_change_order(db, order.id)
    _assert_product_change_source_access(db, current_user, order, operation_scope, source_keyword)
    _assert_order_change_allowed(db, order)
    return _preview_payload(db, order, target_product_id)


def _build_change_snapshot(db: Session, item: COrderProductChangeApplication, applicant: UnifiedUser) -> dict[str, Any]:
    """Build approval snapshot for product change."""
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    student = (
        db.query(Student).filter(Student.id == item.student_id, Student.is_deleted.is_(False)).first()
        if item.student_id
        else None
    )
    source_owner = db.query(UnifiedUser).filter(UnifiedUser.id == order.owner_id, UnifiedUser.is_deleted.is_(False)).first() if order and order.owner_id else None
    return {
        "applicationNo": item.application_no,
        "orderNo": item.order_no,
        "studentId": student.id if student else item.student_id,
        "studentNo": student.student_no if student else None,
        "studentName": student.student_name if student else (order.customer_name if order else None),
        "phone": student.phone if student else (order.phone if order else None),
        "idCardNo": student.id_card_no if student else None,
        "sourceProductName": item.source_product_name,
        "targetProductName": item.target_product_name,
        "sourceTotalAmount": _money(item.source_total_amount),
        "targetTotalAmount": _money(item.target_total_amount),
        "dealPrice": _money(item.deal_price if item.deal_price is not None else item.target_total_amount),
        "totalDiffAmount": _money(item.total_diff_amount),
        "extraPaymentBeforeDiscount": _money(item.extra_payment_before_discount),
        "discountAmount": _money(item.discount_amount),
        "discountReason": item.discount_reason,
        "extraPaymentAmount": _money(item.extra_payment_amount),
        "extraPaymentPaid": item.extra_fund_ledger_id is not None,
        "extraFundLedgerId": item.extra_fund_ledger_id,
        "extraPaymentOrderId": item.extra_payment_order_id,
        "refundAmount": _money(item.refund_amount),
        "actualRefundableAmount": _money(item.actual_refundable_amount),
        "blockedRefundAmount": _money(item.blocked_refund_amount),
        "revenueDiffAmount": _money(item.revenue_diff_amount),
        "commissionDiffAmount": _money(item.commission_diff_amount),
        "performanceBaseAmount": _money(item.performance_base_amount),
        "specialApprovalRequired": item.special_approval_required,
        "riskMessages": (item.risk_snapshot or {}).get("messages", []),
        "riskSnapshot": item.risk_snapshot or {},
        "internalReferrerName": item.internal_referrer_name_snapshot,
        "sourceOwnerName": source_owner.real_name or source_owner.username if source_owner else None,
        "targetOwnerName": item.internal_referrer_name_snapshot,
        "appliedModeLabel": "审批通过后生成新订单，原订单转为产品变更失效",
        "changeReason": item.change_reason,
        "feeDiffItems": item.fee_diff_items or [],
        "applicantName": applicant.real_name,
    }


def _build_change_variables(item: COrderProductChangeApplication, applicant: UnifiedUser) -> dict[str, Any]:
    """Build approval variables for product change routing."""
    return {
        "amount": _money(max(_to_decimal(item.extra_payment_amount), _to_decimal(item.actual_refundable_amount))),
        "totalDiffAmount": _money(item.total_diff_amount),
        "extraPaymentBeforeDiscount": _money(item.extra_payment_before_discount),
        "discountAmount": _money(item.discount_amount),
        "extraPaymentAmount": _money(item.extra_payment_amount),
        "blockedRefundAmount": _money(item.blocked_refund_amount),
        "specialApprovalRequired": item.special_approval_required,
        "orderId": item.order_id,
        "ownerId": item.owner_id,
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
    }


def _active_change_approval_version(db: Session) -> tuple[ApprovalDefinition, ApprovalDefinitionVersion]:
    """Return active product-change approval definition and version."""
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == "crm_c_order_product_change",
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-APPROVAL-001", "未找到启用中的产品变更审批定义", 400)
    version = db.query(ApprovalDefinitionVersion).filter(ApprovalDefinitionVersion.id == definition.current_version_id).first()
    if version is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-APPROVAL-002", "产品变更审批版本不存在", 400)
    return definition, version


def _product_change_approval_applicant(db: Session, item: COrderProductChangeApplication, operator: UnifiedUser | None) -> UnifiedUser:
    """Resolve the user that should submit product-change approval after payment."""
    if operator is not None:
        return operator
    applicant_id = _operator_id(None, item.created_by, item.updated_by, item.owner_id)
    applicant = db.query(UnifiedUser).filter(UnifiedUser.id == applicant_id, UnifiedUser.is_deleted.is_(False)).first()
    if applicant is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-APPROVAL-USER-404", "产品变更审批发起人不存在", 404)
    return applicant


def _submit_change_approval(db: Session, item: COrderProductChangeApplication, applicant: UnifiedUser) -> ApprovalInstance:
    """Create product change approval instance."""
    if item.approval_instance_id:
        existing = db.query(ApprovalInstance).filter(ApprovalInstance.id == item.approval_instance_id).first()
        if existing is not None:
            return existing
    definition, version = _active_change_approval_version(db)
    from app.services.approval_engine import _create_action_log, _generate_instance_no, _get_start_node, _next_runtime_steps, _notify_pending_approval_tasks

    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type="crm_c_order_product_change",
        biz_id=item.id,
        biz_code=item.application_no,
        title=f"产品变更审批 - {item.order_no} - {item.application_no}",
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source="MANUAL",
        snapshot_json=_build_change_snapshot(db, item, applicant),
        variables_json=_build_change_variables(item, applicant),
        latest_action="SUBMIT",
        latest_action_at=_now_iso(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now_iso(),
        created_by=applicant.id,
        updated_by=applicant.id,
    )
    db.add(instance)
    db.flush()
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=_get_start_node(version.dsl_json)["key"],
        applicant=applicant,
        operator=applicant,
    )
    _create_action_log(db, instance.id, "SUBMIT", applicant.id, applicant.real_name, None, "RUNNING", item.change_reason)
    if runtime["finished"]:
        instance.status = "APPROVED"
    item.approval_instance_id = instance.id
    item.approval_status = "APPROVING" if instance.status == "RUNNING" else "APPROVED"
    if instance.status == "RUNNING" and _to_decimal(item.extra_payment_amount) > 0 and not item.extra_fund_ledger_id:
        item.change_status = "PENDING_EXTRA_PAYMENT"
    else:
        item.change_status = "APPROVING" if instance.status == "RUNNING" else "READY_TO_APPLY"
    db.add_all([item, instance])
    _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=applicant.id)
    return instance


def create_c_order_product_change_application(
    db: Session,
    order_id: int,
    payload: COrderProductChangeApplicationCreateRequest,
    current_user: UnifiedUser,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Create product change application and submit approval when no extra payment is needed."""
    started_at = perf_counter()
    timings: dict[str, int] = {}
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-ORDER-404", "订单不存在", 404)
    _try_lock_product_change_order(db, order.id)
    _assert_product_change_source_access(db, current_user, order, operation_scope, payload.source_keyword)
    _assert_order_change_allowed(db, order)
    timings["validateMs"] = int((perf_counter() - started_at) * 1000)
    if payload.internal_referrer_id is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-REFERRER-001", "请选择内部推荐员工", 400)
    preview = _apply_product_change_discount(
        _preview_payload(db, order, payload.target_product_id, payload.deal_price),
        payload.discount_amount,
        payload.discount_reason,
    )
    timings["previewMs"] = int((perf_counter() - started_at) * 1000)
    referrer = _user_snapshot(db, payload.internal_referrer_id)
    discount = _to_decimal(preview["discountAmount"])
    deal_pay_method, payment_subject, receipt_account, fund_ledger = _resolve_product_change_payment_context(db, payload, preview["extraPaymentAmount"])
    item = COrderProductChangeApplication(
        application_no=_generate_biz_no(db, COrderProductChangeApplication, "application_no", "PC"),
        order_id=order.id,
        order_no=order.order_no,
        student_id=order.student_id,
        customer_id=order.customer_id,
        source_product_id=order.product_id,
        source_product_name=order.product_name,
        source_certificate_id=order.certificate_id,
        source_certificate_name=order.certificate_name,
        target_product_id=preview["targetProductId"],
        target_product_name=preview["targetProductName"],
        target_certificate_id=preview["targetCertificateId"],
        target_certificate_name=preview["targetCertificateName"],
        source_fee_items_snapshot=preview["sourceFeeItems"],
        target_fee_items_snapshot=preview["targetFeeItems"],
        fee_diff_items=preview["feeDiffItems"],
        source_total_amount=preview["sourceTotalAmount"],
        target_total_amount=preview["targetTotalAmount"],
        deal_price=preview["dealPrice"],
        total_diff_amount=preview["totalDiffAmount"],
        revenue_diff_amount=preview["revenueDiffAmount"],
        commission_diff_amount=preview["commissionDiffAmount"],
        refundable_diff_amount=preview["refundableDiffAmount"],
        extra_payment_before_discount=preview["extraPaymentBeforeDiscount"],
        discount_amount=preview["discountAmount"],
        discount_reason=preview["discountReason"],
        discount_snapshot={
            "discountAmount": preview["discountAmount"],
            "discountReason": preview["discountReason"],
            "operatorId": current_user.id,
            "operatorName": current_user.real_name or current_user.username,
            "appliedAt": _now_utc().isoformat(),
        } if discount > 0 else None,
        extra_payment_amount=preview["extraPaymentAmount"],
        refund_amount=preview["refundAmount"],
        actual_refundable_amount=preview["actualRefundableAmount"],
        blocked_refund_amount=preview["blockedRefundAmount"],
        performance_base_amount=preview["performanceBaseAmount"],
        deal_pay_method=deal_pay_method,
        payment_business_subject_id=payment_subject.id if payment_subject else None,
        payment_business_subject_name=payment_subject.subject_name if payment_subject else None,
        payment_business_subject_snapshot=_business_subject_snapshot(payment_subject) if payment_subject else None,
        receipt_account_id=receipt_account.id if receipt_account else None,
        receipt_account_snapshot=_receipt_account_snapshot_for_product_change(receipt_account),
        risk_flags=preview["riskFlags"],
        risk_snapshot=preview["riskSnapshot"],
        internal_referrer_id=referrer["id"] if referrer else None,
        internal_referrer_name_snapshot=referrer["name"] if referrer else None,
        internal_referrer_department_id=referrer["departmentId"] if referrer else None,
        internal_referrer_department_name_snapshot=referrer["departmentName"] if referrer else None,
        special_approval_required=preview["specialApprovalRequired"],
        approval_status="PENDING_APPROVAL",
        change_status="PENDING_APPROVAL",
        change_reason=payload.change_reason.strip(),
        owner_id=order.owner_id,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    db.add(item)
    db.flush()
    timings["applicationFlushMs"] = int((perf_counter() - started_at) * 1000)
    approval_instance: ApprovalInstance | None = None
    if _to_decimal(item.extra_payment_amount) > 0:
        _active_change_approval_version(db)
        item.change_status = "PENDING_EXTRA_PAYMENT"
        _sync_order_status_for_extra_payment(db, item, current_user.id)
        if fund_ledger is not None:
            approval_instance = _confirm_product_change_bank_transfer_payment(db, item, order, fund_ledger, current_user)
        timings["approvalReadyMs"] = int((perf_counter() - started_at) * 1000)
    else:
        approval_instance = _submit_change_approval(db, item, current_user)
        timings["approvalSubmitMs"] = int((perf_counter() - started_at) * 1000)
        if item.approval_status == "APPROVED":
            _route_after_approval(db, item, current_user)
            timings["autoApplyMs"] = int((perf_counter() - started_at) * 1000)
    db.commit()
    sync_feishu_approval_instance_after_commit(
        db,
        instance_id=approval_instance.id if approval_instance else item.approval_instance_id,
        source="crm_c_order_product_change",
    )
    if item.change_status == "APPLIED":
        sync_applied_product_change_to_hanlian_academy(db, item.id, current_user)
    timings["commitMs"] = int((perf_counter() - started_at) * 1000)
    db.refresh(item)
    set_audit_target("c_order_product_change_application", item.id, item.application_no)
    set_audit_content(f"为订单【{order.order_no}】提交产品变更申请，由【{order.product_name}】变更为【{item.target_product_name}】")
    set_audit_diff(
        {
            "orderNo": order.order_no,
            "applicationNo": item.application_no,
            "sourceProductName": order.product_name,
            "targetProductName": item.target_product_name,
            "sourceTotalAmount": _money(item.source_total_amount),
            "targetTotalAmount": _money(item.target_total_amount),
            "dealPrice": _money(item.deal_price if item.deal_price is not None else item.target_total_amount),
            "totalDiffAmount": _money(item.total_diff_amount),
            "extraPaymentBeforeDiscount": _money(item.extra_payment_before_discount),
            "discountAmount": _money(item.discount_amount),
            "discountReason": item.discount_reason,
            "extraPaymentAmount": _money(item.extra_payment_amount),
            "dealPayMethod": item.deal_pay_method,
            "businessSubjectId": item.payment_business_subject_id,
            "receiptAccountId": item.receipt_account_id,
            "fundLedgerId": item.extra_fund_ledger_id,
            "performanceBaseAmount": _money(item.performance_base_amount),
            "internalReferrerName": item.internal_referrer_name_snapshot,
            "riskFlags": item.risk_flags or [],
            "timings": timings,
        }
    )
    return serialize_product_change_application(item)


def serialize_product_change_application(item: COrderProductChangeApplication) -> dict[str, Any]:
    """Serialize product change application."""
    return {
        "id": item.id,
        "applicationNo": item.application_no,
        "orderId": item.order_id,
        "orderNo": item.order_no,
        "sourceProductId": item.source_product_id,
        "sourceProductName": item.source_product_name,
        "targetProductId": item.target_product_id,
        "targetProductName": item.target_product_name,
        "sourceFeeItems": item.source_fee_items_snapshot or [],
        "targetFeeItems": item.target_fee_items_snapshot or [],
        "feeDiffItems": item.fee_diff_items or [],
        "sourceTotalAmount": _money(item.source_total_amount),
        "targetTotalAmount": _money(item.target_total_amount),
        "dealPrice": _money(item.deal_price if item.deal_price is not None else item.target_total_amount),
        "totalDiffAmount": _money(item.total_diff_amount),
        "extraPaymentBeforeDiscount": _money(item.extra_payment_before_discount),
        "discountAmount": _money(item.discount_amount),
        "discountReason": item.discount_reason,
        "extraPaymentAmount": _money(item.extra_payment_amount),
        "refundAmount": _money(item.refund_amount),
        "actualRefundableAmount": _money(item.actual_refundable_amount),
        "blockedRefundAmount": _money(item.blocked_refund_amount),
        "performanceBaseAmount": _money(item.performance_base_amount),
        "internalReferrerId": item.internal_referrer_id,
        "internalReferrerName": item.internal_referrer_name_snapshot,
        "specialApprovalRequired": item.special_approval_required,
        "riskFlags": item.risk_flags or [],
        "riskSnapshot": item.risk_snapshot or {},
        "approvalStatus": item.approval_status,
        "changeStatus": item.change_status,
        "approvalInstanceId": item.approval_instance_id,
        "extraPaymentOrderId": item.extra_payment_order_id,
        "extraFundLedgerId": item.extra_fund_ledger_id,
        "extraPaymentPaid": item.extra_fund_ledger_id is not None,
        "dealPayMethod": item.deal_pay_method,
        "paymentBusinessSubjectId": item.payment_business_subject_id,
        "paymentBusinessSubjectName": item.payment_business_subject_name,
        "receiptAccountId": item.receipt_account_id,
        "receiptAccountSnapshot": item.receipt_account_snapshot,
        "refundApplicationId": item.refund_application_id,
        "targetOrderId": item.target_order_id,
        "targetOrderNo": item.target_order_no,
        "appliedMode": item.applied_mode,
        "changeReason": item.change_reason,
        "failureReason": item.failure_reason,
        "appliedAt": item.applied_at.isoformat() if item.applied_at else None,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def list_c_order_product_change_applications(db: Session, order_id: int, current_user: UnifiedUser) -> dict:
    """List product change applications for one order."""
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-ORDER-404", "订单不存在", 404)
    _assert_c_order_access(db, current_user, order)
    rows = (
        db.query(COrderProductChangeApplication)
        .filter(COrderProductChangeApplication.order_id == order.id, COrderProductChangeApplication.is_deleted.is_(False))
        .order_by(COrderProductChangeApplication.created_at.desc(), COrderProductChangeApplication.id.desc())
        .all()
    )
    return {"orderId": order.id, "orderNo": order.order_no, "items": [serialize_product_change_application(row) for row in rows]}


def _route_after_approval(db: Session, item: COrderProductChangeApplication, operator: UnifiedUser) -> None:
    """Route approved product change into payment, refund or apply state."""
    diff = _to_decimal(item.total_diff_amount)
    extra_payment = _to_decimal(item.extra_payment_amount)
    if diff > 0 and extra_payment > 0:
        if item.extra_fund_ledger_id:
            item.change_status = "READY_TO_APPLY"
            _apply_product_change(db, item, operator)
        else:
            item.change_status = "PENDING_EXTRA_PAYMENT"
    elif diff < 0:
        _create_product_change_refund(db, item, operator)
    else:
        item.change_status = "READY_TO_APPLY"
        _apply_product_change(db, item, operator)
    item.updated_by = operator.id
    db.add(item)
    _sync_order_status_for_extra_payment(db, item, operator.id)


def handle_product_change_approval_finished(db: Session, instance: ApprovalInstance, target_status: str, operator: UnifiedUser) -> None:
    """Apply product change state after approval finishes."""
    item = db.query(COrderProductChangeApplication).filter(COrderProductChangeApplication.id == instance.biz_id, COrderProductChangeApplication.is_deleted.is_(False)).first()
    if item is None:
        return
    if target_status == "REJECTED":
        item.approval_status = "APPROVAL_REJECTED"
        item.change_status = "APPROVAL_REJECTED"
        if item.extra_fund_ledger_id:
            item.failure_reason = "审批驳回，产品变更补款已收取，请线下核对退款或重新发起变更"
        item.updated_by = operator.id
        db.add(item)
        _restore_order_status_after_extra_payment_wait(db, item, operator.id)
        return
    if target_status == "CANCELED":
        item.approval_status = "CANCELLED"
        item.change_status = "CANCELLED"
        if item.extra_fund_ledger_id:
            item.failure_reason = "审批取消，产品变更补款已收取，请线下核对退款或重新发起变更"
        item.updated_by = operator.id
        db.add(item)
        _restore_order_status_after_extra_payment_wait(db, item, operator.id)
        return
    if target_status != "APPROVED":
        return
    item.approval_status = "APPROVED"
    item.updated_by = operator.id
    _route_after_approval(db, item, operator)


def _latest_paid_payment_record(db: Session, order: COrder) -> CPaymentRecord | None:
    """Return latest paid Chinaums payment record for order refunds."""
    return (
        db.query(CPaymentRecord)
        .filter(
            CPaymentRecord.order_id == order.id,
            CPaymentRecord.status == "PAID",
            CPaymentRecord.pay_method == "CHINAUMS_BILLS_QR",
            CPaymentRecord.is_deleted.is_(False),
        )
        .order_by(CPaymentRecord.id.desc())
        .first()
    )


def _create_product_change_refund(db: Session, item: COrderProductChangeApplication, operator: UnifiedUser) -> None:
    """Create and execute product change refund."""
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        item.change_status = "FAILED"
        item.failure_reason = "订单不存在"
        db.add(item)
        return
    refund_amount = _to_decimal(item.actual_refundable_amount)
    if refund_amount <= 0:
        item.change_status = "READY_TO_APPLY"
        _apply_product_change(db, item, operator)
        return
    refund = COrderRefundApplication(
        application_no=_generate_biz_no(db, COrderRefundApplication, "application_no", "RA"),
        refund_biz_type="PRODUCT_CHANGE",
        order_id=order.id,
        order_no=order.order_no,
        student_id=order.student_id,
        customer_id=order.customer_id,
        owner_id=order.owner_id,
        refund_source_type="NEW_SYSTEM_PAYMENT",
        refund_method="PARTIAL",
        refund_amount=refund_amount,
        refundable_amount=refund_amount,
        paid_amount=_to_decimal(order.paid_amount),
        refund_sku_items=item.fee_diff_items or [],
        refund_reason=f"产品变更差价退款：{item.application_no}",
        convert_to_refund_student=False,
        approval_status="APPROVED",
        refund_status="REFUNDING",
        payment_status="PENDING_PAYMENT",
        created_by=operator.id,
        updated_by=operator.id,
        remark=item.remark,
    )
    db.add(refund)
    db.flush()
    item.refund_application_id = refund.id
    item.change_status = "REFUNDING"
    payment_record = _latest_paid_payment_record(db, order)
    if payment_record is None:
        refund.refund_status = "FINANCE_PENDING"
        refund.refund_source_type = "LEGACY_SYNC"
        item.change_status = "FINANCE_PENDING"
        item.failure_reason = None
        db.add_all([refund, item])
        return
    try:
        result = refund_chinaums_payment(
            db,
            ChinaumsRefundRequest.model_validate(
                {
                    "paymentRecordId": payment_record.id,
                    "refundAmountCent": _to_cent(refund_amount),
                    "refundReason": refund.refund_reason,
                    "remark": item.remark,
                }
            ),
            operator,
            enforce_access=False,
        )
    except Exception as exc:
        refund.refund_status = "REFUND_FAILED"
        refund.failure_reason = str(exc)
        item.change_status = "FAILED"
        item.failure_reason = str(exc)
        db.add_all([refund, item])
        return
    refund.payment_refund_id = result.get("refundId")
    refund.refund_status = "REFUND_SUCCESS" if result.get("refundStatus") == "SUCCESS" else "REFUNDING"
    item.payment_refund_id = refund.payment_refund_id
    if refund.refund_status == "REFUND_SUCCESS":
        order.refunded_amount = _to_decimal(order.refunded_amount) + refund_amount
        order.refund_status = "PARTIAL_REFUNDED"
        order.updated_by = operator.id
        refund.finance_processed_at = _now_utc()
        refund.finance_processor_id = operator.id
        item.change_status = "READY_TO_APPLY"
        db.add(order)
        _create_refund_performance_reversal(db, order, refund, operator)
        _apply_product_change(db, item, operator)
    db.add_all([refund, item])


def create_product_change_payment_qrcode(db: Session, application_id: int, expire_minutes: int, current_user: UnifiedUser, remark: str | None = None) -> dict:
    """Create online payment QR code for product change extra payment."""
    item = db.query(COrderProductChangeApplication).filter(COrderProductChangeApplication.id == application_id, COrderProductChangeApplication.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-404", "产品变更申请不存在", 404)
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-ORDER-404", "订单不存在", 404)
    _assert_c_order_access(db, current_user, order)
    if item.change_status not in {"PENDING_EXTRA_PAYMENT", "EXTRA_PAYMENT_PENDING_CONFIRM"}:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-STATUS", "当前产品变更申请无需补款", 400)
    if item.deal_pay_method and item.deal_pay_method not in {"ONLINE", "SCAN_PAY"}:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-METHOD-002", "当前产品变更申请不是在线支付补款", 400)
    subject = _active_business_subject_or_none(db, item.payment_business_subject_id) or _ensure_order_payment_subject(db, order)
    if subject is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-SUBJECT-001", "原订单未找到支付主体，无法生成补款支付码", 400)
    payment_config = _default_payment_config_for_subject(db, subject.id)
    if payment_config is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-CONFIG-001", f"支付主体【{subject.subject_name}】未配置启用的在线支付参数", 400)
    _assert_payment_config_receipt_account_configured(db, payment_config)
    payment_subject = _active_subject_for_payment_config(db, payment_config)
    payment_config_snapshot = _payment_config_snapshot(payment_config)
    active = None
    if item.extra_payment_order_id:
        active = db.query(CPaymentOrder).filter(CPaymentOrder.id == item.extra_payment_order_id).first()
    if (
        active
        and active.status not in {"PAID", "CLOSED"}
        and active.expire_at
        and active.expire_at > _now_utc()
        and active.bill_qrcode
        and active.business_subject_id == payment_subject.id
        and active.payment_config_id == payment_config.id
    ):
        return {**_serialize_payment_order(active), "productChangeApplication": serialize_product_change_application(item)}
    client = _chinaums_client_from_snapshot(payment_config_snapshot)
    china_now = _china_now()
    payment_order = CPaymentOrder(
        payment_no=_generate_biz_no(db, CPaymentOrder, "payment_no", "PO"),
        order_id=None,
        target_type="C_ORDER_PRODUCT_CHANGE",
        target_id=item.id,
        target_no=item.application_no,
        business_subject_id=payment_subject.id,
        business_subject_name=payment_subject.subject_name,
        business_subject_snapshot=_business_subject_snapshot(payment_subject),
        payment_config_id=payment_config.id,
        payment_config_snapshot=payment_config_snapshot,
        provider="CHINAUMS",
        channel="BILLS_QR",
        bill_no=_bill_no(client),
        bill_date=china_now.strftime("%Y-%m-%d"),
        qr_code_id=_qr_code_id(client),
        amount_cent=_to_cent(item.extra_payment_amount),
        status="INIT",
        expire_at=_now_utc() + timedelta(minutes=expire_minutes),
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(remark),
    )
    request_payload = {
        "requestTimestamp": china_now.strftime("%Y-%m-%d %H:%M:%S"),
        "mid": client._settings.chinaums_mid,
        "tid": client._settings.chinaums_tid,
        "instMid": client._settings.chinaums_inst_mid,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billDesc": item.application_no,
        "totalAmount": payment_order.amount_cent,
        "qrCodeId": payment_order.qr_code_id,
        "expireTime": (china_now + timedelta(minutes=expire_minutes)).strftime("%Y-%m-%d %H:%M:%S"),
    }
    if client._settings.chinaums_notify_url:
        request_payload["notifyUrl"] = client._settings.chinaums_notify_url
    if client._settings.chinaums_return_url:
        request_payload["returnUrl"] = client._settings.chinaums_return_url
    response = client.post("/v1/netpay/bills/get-qrcode", request_payload)
    _assert_success_response(response, error_code="C-ORDER-PRODUCT-CHANGE-PAY-QRCODE", default_message="银联商务二维码生成失败")
    payment_order.request_payload = request_payload
    payment_order.response_payload = response
    payment_order.bill_qrcode = response.get("billQRCode") or response.get("billQrcode") or response.get("qrCodeUrl") or _bill_qrcode_url(client, payment_order.qr_code_id)
    db.add(payment_order)
    db.flush()
    item.payment_business_subject_id = payment_subject.id
    item.payment_business_subject_name = payment_subject.subject_name
    item.payment_business_subject_snapshot = _business_subject_snapshot(payment_subject)
    item.deal_pay_method = item.deal_pay_method or "ONLINE"
    item.extra_payment_order_id = payment_order.id
    item.change_status = "EXTRA_PAYMENT_PENDING_CONFIRM"
    item.updated_by = current_user.id
    db.add(item)
    _sync_order_status_for_extra_payment(db, item, current_user.id)
    db.commit()
    set_audit_target("c_order_product_change_application", item.id, item.application_no)
    set_audit_content(f"为订单产品变更申请【{item.application_no}】生成补款支付码，金额：¥{_money(item.extra_payment_amount)}")
    set_audit_diff({"applicationNo": item.application_no, "paymentNo": payment_order.payment_no, "amount": _money(item.extra_payment_amount)})
    return {**_serialize_payment_order(payment_order), "productChangeApplication": serialize_product_change_application(item)}


def _serialize_payment_order(payment_order: CPaymentOrder) -> dict:
    """Serialize one payment order."""
    return {
        "paymentOrderId": payment_order.id,
        "paymentNo": payment_order.payment_no,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billQRCode": payment_order.bill_qrcode,
        "expireAt": payment_order.expire_at.isoformat() if payment_order.expire_at else None,
        "status": payment_order.status,
    }


def sync_product_change_payment_status(db: Session, application_id: int, payload: ChinaumsPaymentSyncRequest, current_user: UnifiedUser) -> dict:
    """Sync product change extra payment status and apply change when paid."""
    item = db.query(COrderProductChangeApplication).filter(COrderProductChangeApplication.id == application_id, COrderProductChangeApplication.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-404", "产品变更申请不存在", 404)
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-ORDER-404", "订单不存在", 404)
    _assert_c_order_access(db, current_user, order)
    payment_order = db.query(CPaymentOrder).filter(CPaymentOrder.id == item.extra_payment_order_id).first() if item.extra_payment_order_id else None
    if payment_order is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-404", "产品变更补款支付单不存在", 404)
    client = _chinaums_client_from_snapshot(payment_order.payment_config_snapshot)
    china_now = _china_now()
    query_payload = {
        "requestTimestamp": china_now.strftime("%Y-%m-%d %H:%M:%S"),
        "mid": client._settings.chinaums_mid,
        "tid": client._settings.chinaums_tid,
        "instMid": client._settings.chinaums_inst_mid,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
    }
    response = client.post("/v1/netpay/bills/query", query_payload)
    _assert_success_response(response, error_code="C-ORDER-PRODUCT-CHANGE-PAY-SYNC", default_message="银联商务查单失败")
    bill_payment = _coerce_mapping(response.get("billPayment"))
    payment_status = _payment_status_from_bill_status(response.get("billStatus"), bill_payment.get("status"))
    payment_order.response_payload = response
    payment_order.status = payment_status
    payment_order.pay_seq_id = bill_payment.get("paySeqId") or payment_order.pay_seq_id
    payment_order.updated_by = current_user.id
    if payment_status == "PAID" and item.change_status != "APPLIED":
        _finalize_product_change_extra_payment(db, item, order, payment_order, bill_payment, current_user, payload.remark)
    else:
        db.add(payment_order)
        db.commit()
    set_audit_target("c_order_product_change_application", item.id, item.application_no)
    set_audit_content(f"同步订单产品变更申请【{item.application_no}】补款支付状态")
    set_audit_diff({"applicationNo": item.application_no, "paymentNo": payment_order.payment_no, "status": payment_order.status})
    return {**_serialize_payment_order(payment_order), "productChangeApplication": serialize_product_change_application(item)}


def _finalize_product_change_extra_payment(
    db: Session,
    item: COrderProductChangeApplication,
    order: COrder,
    payment_order: CPaymentOrder,
    bill_payment: dict[str, Any],
    operator: UnifiedUser | None,
    remark: str | None,
) -> ApprovalInstance | None:
    """Finalize extra payment and apply product change."""
    amount = _from_cent(payment_order.amount_cent)
    paid_at = _now_utc()
    operator_id = _operator_id(operator, payment_order.updated_by, item.updated_by, order.updated_by, order.created_by)
    payment_record = CPaymentRecord(
        payment_no=_generate_biz_no(db, CPaymentRecord, "payment_no", "PR"),
        order_id=None,
        target_type="C_ORDER_PRODUCT_CHANGE",
        target_id=item.id,
        target_no=item.application_no,
        customer_id=order.customer_id,
        owner_id=order.owner_id,
        amount=amount,
        pay_method="CHINAUMS_BILLS_QR",
        transaction_no=bill_payment.get("paySeqId") or payment_order.bill_no,
        paid_at=paid_at.isoformat(),
        status="PAID",
        created_by=operator_id,
        updated_by=operator_id,
        remark=remark,
    )
    receipt_account = _payment_config_receipt_account(db, payment_order) or _active_receipt_account_by_id(db, item.receipt_account_id) or _receipt_account_for_subject(
        db,
        payment_order.business_subject_id or item.payment_business_subject_id,
    )
    ledger = FinanceFundLedger(
        ledger_no=_generate_biz_no(db, FinanceFundLedger, "ledger_no", "LS"),
        direction="INCOME",
        amount=amount,
        occurred_at=paid_at,
        biz_type="PRODUCT_CHANGE_EXTRA_PAYMENT",
        source_table="c_order_product_change_applications",
        source_id=item.id,
        source_no=item.application_no,
        counterparty_type="CUSTOMER",
        counterparty_id=order.customer_id,
        counterparty_name=order.customer_name,
        student_id=order.student_id,
        customer_id=order.customer_id,
        order_id=None,
        pay_method="CHINAUMS_BILLS_QR",
        transaction_no=payment_record.transaction_no,
        account_name=receipt_account.account_name if receipt_account else (order.payment_business_subject_name or order.customer_name),
        account_no_masked=receipt_account.account_no_masked if receipt_account else None,
        raw_payload={
            "receiptAccountId": receipt_account.id if receipt_account else None,
            "receiptAccountName": receipt_account.account_name if receipt_account else None,
            "businessSubjectId": receipt_account.business_subject_id if receipt_account else order.payment_business_subject_id,
            "businessSubjectName": receipt_account.business_subject_name if receipt_account else order.payment_business_subject_name,
            "fallbackAccountName": order.payment_business_subject_name or order.customer_name,
        },
        match_status="MATCHED",
        confirm_status="CONFIRMED",
        settled_amount=amount,
        unsettled_amount=0,
        owner_id=order.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark=f"产品变更补款：{item.application_no}",
    )
    db.add_all([payment_record, ledger])
    db.flush()
    subject = _active_business_subject_or_none(db, payment_order.business_subject_id) or _active_business_subject_or_none(db, item.payment_business_subject_id)
    payment_order.status = "PAID"
    payment_order.paid_at = paid_at
    payment_order.pay_seq_id = payment_record.transaction_no
    payment_order.updated_by = operator_id
    if subject is not None:
        payment_order.business_subject_id = subject.id
        payment_order.business_subject_name = subject.subject_name
        payment_order.business_subject_snapshot = _business_subject_snapshot(subject)
    item.extra_fund_ledger_id = ledger.id
    item.change_status = "READY_TO_APPLY"
    item.updated_by = operator_id
    db.add_all([payment_order, item])
    approval_instance: ApprovalInstance | None = None
    if item.approval_status == "PENDING_APPROVAL":
        applicant = _product_change_approval_applicant(db, item, operator)
        approval_instance = _submit_change_approval(db, item, applicant)
    if item.approval_status == "APPROVED":
        _apply_product_change(db, item, operator)
    else:
        _restore_order_status_after_extra_payment_wait(db, item, operator_id)
    db.commit()
    sync_feishu_approval_instance_after_commit(
        db,
        instance_id=approval_instance.id if approval_instance else item.approval_instance_id,
        source="crm_c_order_product_change",
    )
    if item.change_status == "APPLIED":
        sync_applied_product_change_to_hanlian_academy(db, item.id, operator)
    return approval_instance


def simulate_product_change_extra_payment(db: Session, application_id: int, current_user: UnifiedUser) -> dict:
    """Simulate product-change extra payment in local development."""
    item = db.query(COrderProductChangeApplication).filter(COrderProductChangeApplication.id == application_id, COrderProductChangeApplication.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-404", "产品变更申请不存在", 404)
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-ORDER-404", "订单不存在", 404)
    _assert_c_order_access(db, current_user, order)
    if item.change_status not in {"PENDING_EXTRA_PAYMENT", "EXTRA_PAYMENT_PENDING_CONFIRM"}:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-STATUS", "当前产品变更申请无需补款", 400)
    payment_order = db.query(CPaymentOrder).filter(CPaymentOrder.id == item.extra_payment_order_id).first() if item.extra_payment_order_id else None
    subject = _ensure_order_payment_subject(db, order, payment_order)
    if payment_order is None:
        payment_order = CPaymentOrder(
            payment_no=_generate_biz_no(db, CPaymentOrder, "payment_no", "PO"),
            order_id=order.id,
            target_type="C_ORDER_PRODUCT_CHANGE",
            target_id=item.id,
            target_no=item.application_no,
            business_subject_id=subject.id if subject else None,
            business_subject_name=subject.subject_name if subject else None,
            business_subject_snapshot=_business_subject_snapshot(subject),
            provider="CHINAUMS",
            channel="BILLS_QR",
            bill_no=f"SIMPC{item.application_no}",
            bill_date=_china_now().strftime("%Y-%m-%d"),
            qr_code_id=f"SIMPC{item.id}",
            amount_cent=_to_cent(item.extra_payment_amount),
            status="INIT",
            expire_at=_now_utc() + timedelta(minutes=30),
            created_by=current_user.id,
            updated_by=current_user.id,
            remark="本地模拟产品变更补款",
        )
        db.add(payment_order)
        db.flush()
        item.extra_payment_order_id = payment_order.id
        item.change_status = "EXTRA_PAYMENT_PENDING_CONFIRM"
        item.updated_by = current_user.id
        db.add(item)
        _sync_order_status_for_extra_payment(db, item, current_user.id)
    bill_payment = {
        "totalAmount": payment_order.amount_cent,
        "paySeqId": f"SIM-PC-{item.application_no}",
        "status": "PAID",
    }
    _finalize_product_change_extra_payment(db, item, order, payment_order, bill_payment, current_user, "本地模拟产品变更补款")
    db.refresh(item)
    set_audit_target("c_order_product_change_application", item.id, item.application_no)
    set_audit_content(f"模拟完成订单产品变更申请【{item.application_no}】补款")
    set_audit_diff({"applicationNo": item.application_no, "paymentNo": payment_order.payment_no, "amount": _money(item.extra_payment_amount)})
    return {**_serialize_payment_order(payment_order), "productChangeApplication": serialize_product_change_application(item)}


def confirm_product_change_bank_transfer_payment(db: Session, application_id: int, fund_ledger_id: int, current_user: UnifiedUser, remark: str | None = None) -> dict:
    """Confirm product-change extra payment with a bank-transfer fund ledger."""
    item = db.query(COrderProductChangeApplication).filter(COrderProductChangeApplication.id == application_id, COrderProductChangeApplication.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-404", "产品变更申请不存在", 404)
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-ORDER-404", "订单不存在", 404)
    _assert_c_order_access(db, current_user, order)
    if item.deal_pay_method != "BANK_TRANSFER":
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-METHOD-003", "当前产品变更申请不是对公转账补款", 400)
    if item.change_status not in {"PENDING_EXTRA_PAYMENT", "EXTRA_PAYMENT_PENDING_CONFIRM"}:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-STATUS", "当前产品变更申请无需补款", 400)
    receipt_account = _active_receipt_account_by_id(db, item.receipt_account_id)
    if receipt_account is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-RECEIPT-ACCOUNT-404", "产品变更申请未配置有效到账账户", 400)
    ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-FUND-LEDGER-001", "选择的收款流水不存在", 404)
    if receipt_account.account_name and ledger.account_name != receipt_account.account_name:
        raise AppError("C-ORDER-PRODUCT-CHANGE-FUND-LEDGER-004", "请选择当前到账账户下的收款流水", 400)
    if receipt_account.account_no_masked and ledger.account_no_masked != receipt_account.account_no_masked:
        raise AppError("C-ORDER-PRODUCT-CHANGE-FUND-LEDGER-005", "请选择当前到账账户下的收款流水", 400)
    approval_instance = _confirm_product_change_bank_transfer_payment(db, item, order, ledger, current_user)
    if remark:
        item.remark = _normalize_text(remark)
        db.add(item)
    db.commit()
    sync_feishu_approval_instance_after_commit(
        db,
        instance_id=approval_instance.id if approval_instance else item.approval_instance_id,
        source="crm_c_order_product_change",
    )
    db.refresh(item)
    if item.change_status == "APPLIED":
        sync_applied_product_change_to_hanlian_academy(db, item.id, current_user)
    set_audit_target("c_order_product_change_application", item.id, item.application_no)
    set_audit_content(f"确认产品变更申请【{item.application_no}】对公转账补款，流水【{ledger.ledger_no}】")
    set_audit_diff({"applicationNo": item.application_no, "fundLedgerId": ledger.id, "fundLedgerNo": ledger.ledger_no, "amount": _money(item.extra_payment_amount)})
    return serialize_product_change_application(item)


def finalize_product_change_extra_payment_from_notify(db: Session, payment_order: CPaymentOrder, bill_payment: dict[str, Any], remark: str | None = None) -> dict:
    """Finalize a product change extra payment from Chinaums notification."""
    item = (
        db.query(COrderProductChangeApplication)
        .filter(
            COrderProductChangeApplication.id == payment_order.target_id,
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .first()
    )
    if item is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-NOTIFY-404", "产品变更申请不存在", 404)
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-NOTIFY-ORDER-404", "订单不存在", 404)
    if item.change_status == "APPLIED" or payment_order.status == "PAID":
        return serialize_product_change_application(item)
    amount_cent = int(bill_payment.get("totalAmount") or payment_order.amount_cent)
    if amount_cent != payment_order.amount_cent:
        raise AppError("C-ORDER-PRODUCT-CHANGE-NOTIFY-AMOUNT", "支付金额与产品变更补款金额不一致", 400)
    _finalize_product_change_extra_payment(db, item, order, payment_order, bill_payment, None, remark)
    db.refresh(item)
    return serialize_product_change_application(item)


def apply_product_change_after_manual_refund(db: Session, refund: COrderRefundApplication, operator: UnifiedUser) -> None:
    """Apply a product change after finance confirms manual difference refund."""
    if refund.refund_biz_type != "PRODUCT_CHANGE":
        return
    item = (
        db.query(COrderProductChangeApplication)
        .filter(
            COrderProductChangeApplication.refund_application_id == refund.id,
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .first()
    )
    if item is None or item.change_status == "APPLIED":
        return
    item.change_status = "READY_TO_APPLY"
    item.payment_refund_id = refund.payment_refund_id
    item.updated_by = operator.id
    db.add(item)
    _apply_product_change(db, item, operator)


def _apply_product_change(db: Session, item: COrderProductChangeApplication, operator: UnifiedUser | None) -> None:
    """Apply product change by creating a new target order and invalidating the source order."""
    if item.change_status == "APPLIED":
        return
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        item.change_status = "FAILED"
        item.failure_reason = "订单不存在"
        db.add(item)
        return
    if order.order_effect_status != "VALID":
        item.change_status = "FAILED"
        item.failure_reason = "原订单已失效，无法生成产品变更新订单"
        db.add(item)
        return
    operator_id = _operator_id(operator, item.updated_by, order.updated_by, order.created_by)
    _prepare_hanlian_academy_product_change_snapshot(db, order, item)
    target_order = _clone_order_for_product_change_target(db, order, item, operator_id)
    order.order_effect_status = "INVALID"
    order.order_effect_reason = PRODUCT_CHANGE_INVALID_REASON
    order.updated_by = operator_id
    db.add(order)
    db.flush()
    from app.services.crm_c import ensure_c_order_effective_side_effects

    student = ensure_c_order_effective_side_effects(db, target_order, operator, source="PRODUCT_CHANGE")
    if student is not None:
        target_order.student_id = student.id
        db.add(target_order)
    _bind_product_change_extra_payment_to_target_order(db, item, target_order, operator_id)
    item.change_status = "APPLIED"
    item.target_order_id = target_order.id
    item.target_order_no = target_order.order_no
    item.applied_mode = PRODUCT_CHANGE_APPLIED_MODE_NEW_ORDER
    item.applied_at = _now_utc()
    item.applied_by = operator_id
    item.updated_by = operator_id
    db.add(item)
    _create_product_change_performance(db, target_order, item, operator)
    set_audit_target("c_order_product_change_application", item.id, item.application_no)
    set_audit_content(f"订单【{order.order_no}】产品变更已生效，生成新订单【{target_order.order_no}】")
    set_audit_diff(
        {
            "sourceOrderId": order.id,
            "sourceOrderNo": order.order_no,
            "targetOrderId": target_order.id,
            "targetOrderNo": target_order.order_no,
            "targetOrderAmount": _money(target_order.amount),
            "internalReferrerId": item.internal_referrer_id,
            "internalReferrerName": item.internal_referrer_name_snapshot,
        }
    )


def _create_product_change_performance(db: Session, order: COrder, item: COrderProductChangeApplication, operator: UnifiedUser | None) -> None:
    """Create performance attribution for product change referrer."""
    if not item.internal_referrer_id:
        return
    operator_id = _operator_id(operator, item.updated_by, order.updated_by, order.created_by)
    existing = (
        db.query(COrderPerformanceAttribution)
        .filter(
            COrderPerformanceAttribution.source_type.in_(["PRODUCT_CHANGE_UPGRADE", "PRODUCT_CHANGE_RECORD"]),
            COrderPerformanceAttribution.source_id == item.id,
            COrderPerformanceAttribution.attribution_role == "INTERNAL_REFERRER",
            COrderPerformanceAttribution.user_id == item.internal_referrer_id,
            COrderPerformanceAttribution.reversal_of_id.is_(None),
            COrderPerformanceAttribution.is_deleted.is_(False),
        )
        .first()
    )
    if existing is not None:
        return
    amount = _to_decimal(item.performance_base_amount)
    row = COrderPerformanceAttribution(
        attribution_no=_generate_biz_no(db, COrderPerformanceAttribution, "attribution_no", "PA"),
        order_id=order.id,
        order_no=order.order_no,
        student_id=order.student_id,
        customer_id=order.customer_id,
        source_type="PRODUCT_CHANGE_UPGRADE" if amount > 0 else "PRODUCT_CHANGE_RECORD",
        source_id=item.id,
        source_no=item.application_no,
        attribution_role="INTERNAL_REFERRER",
        user_id=item.internal_referrer_id,
        user_name_snapshot=item.internal_referrer_name_snapshot,
        department_id_snapshot=item.internal_referrer_department_id,
        department_name_snapshot=item.internal_referrer_department_name_snapshot,
        product_id=order.product_id,
        product_name_snapshot=order.product_name,
        amount_base=amount,
        signed_amount=amount,
        effective_at=_now_utc(),
        status="ACTIVE",
        snapshot_json={"feeDiffItems": item.fee_diff_items or []},
        owner_id=order.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark=f"产品变更推荐业绩：{item.application_no}",
    )
    db.add(row)


def create_order_deal_performance(db: Session, order: COrder, operator: UnifiedUser | None = None) -> None:
    """Create normal deal performance attribution for a paid order."""
    if not order.owner_id:
        return
    existing = (
        db.query(COrderPerformanceAttribution)
        .filter(
            COrderPerformanceAttribution.source_type == "ORDER_DEAL",
            COrderPerformanceAttribution.source_id == order.id,
            COrderPerformanceAttribution.attribution_role == "DEAL_OWNER",
            COrderPerformanceAttribution.user_id == order.owner_id,
            COrderPerformanceAttribution.reversal_of_id.is_(None),
            COrderPerformanceAttribution.is_deleted.is_(False),
        )
        .first()
    )
    if existing is not None:
        return
    owner = db.query(UnifiedUser).filter(UnifiedUser.id == order.owner_id, UnifiedUser.is_deleted.is_(False)).first()
    if owner is None:
        return
    amount = _to_decimal(order.commission_base_amount if order.commission_base_amount is not None else order.amount)
    row = COrderPerformanceAttribution(
        attribution_no=_generate_biz_no(db, COrderPerformanceAttribution, "attribution_no", "PA"),
        order_id=order.id,
        order_no=order.order_no,
        student_id=order.student_id,
        customer_id=order.customer_id,
        source_type="ORDER_DEAL",
        source_id=order.id,
        source_no=order.order_no,
        attribution_role="DEAL_OWNER",
        user_id=owner.id,
        user_name_snapshot=owner.real_name or owner.username,
        department_id_snapshot=owner.department_id,
        department_name_snapshot=_department_name(db, owner.department_id),
        product_id=order.product_id,
        product_name_snapshot=order.product_name,
        amount_base=amount,
        signed_amount=amount,
        effective_at=_now_utc(),
        status="ACTIVE",
        snapshot_json={"commissionBaseAmount": _money(amount)},
        owner_id=order.owner_id,
        created_by=operator.id if operator else (order.updated_by or order.created_by),
        updated_by=operator.id if operator else (order.updated_by or order.created_by),
        remark=f"正常成交业绩：{order.order_no}",
    )
    db.add(row)


def _create_refund_performance_reversal(db: Session, order: COrder, refund: COrderRefundApplication, operator: UnifiedUser) -> None:
    """Create negative performance attribution for successful refund."""
    positives = (
        db.query(COrderPerformanceAttribution)
        .filter(
            COrderPerformanceAttribution.order_id == order.id,
            COrderPerformanceAttribution.signed_amount > 0,
            COrderPerformanceAttribution.status == "ACTIVE",
            COrderPerformanceAttribution.is_deleted.is_(False),
        )
        .all()
    )
    order_amount = _to_decimal(order.amount)
    ratio = Decimal("1.00") if order_amount <= 0 else min(Decimal("1.00"), _to_decimal(refund.refund_amount) / order_amount)
    for source in positives:
        exists = (
            db.query(COrderPerformanceAttribution.id)
            .filter(
                COrderPerformanceAttribution.source_type == "REFUND_REVERSAL",
                COrderPerformanceAttribution.source_id == refund.id,
                COrderPerformanceAttribution.reversal_of_id == source.id,
                COrderPerformanceAttribution.is_deleted.is_(False),
            )
            .first()
        )
        if exists:
            continue
        amount = (_to_decimal(source.signed_amount) * ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amount <= 0:
            continue
        row = COrderPerformanceAttribution(
            attribution_no=_generate_biz_no(db, COrderPerformanceAttribution, "attribution_no", "PA"),
            order_id=order.id,
            order_no=order.order_no,
            student_id=order.student_id,
            customer_id=order.customer_id,
            source_type="REFUND_REVERSAL",
            source_id=refund.id,
            source_no=refund.application_no,
            attribution_role=source.attribution_role,
            user_id=source.user_id,
            user_name_snapshot=source.user_name_snapshot,
            department_id_snapshot=source.department_id_snapshot,
            department_name_snapshot=source.department_name_snapshot,
            product_id=source.product_id,
            product_name_snapshot=source.product_name_snapshot,
            amount_base=amount,
            signed_amount=-amount,
            effective_at=_now_utc(),
            status="ACTIVE",
            reversal_of_id=source.id,
            snapshot_json={"refundAmount": _money(refund.refund_amount), "ratio": float(ratio)},
            owner_id=order.owner_id,
            created_by=operator.id,
            updated_by=operator.id,
            remark=f"退费业绩冲减：{refund.application_no}",
        )
        db.add(row)


def create_refund_performance_reversal(db: Session, order: COrder, refund: COrderRefundApplication, operator: UnifiedUser) -> None:
    """Public wrapper to create refund performance reversals."""
    _create_refund_performance_reversal(db, order, refund, operator)
