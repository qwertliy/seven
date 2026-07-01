from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from time import perf_counter
from typing import Any

from sqlalchemy import func, or_, text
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
    _payment_config_snapshot,
    _payment_subject_id_from_source_order,
    _receipt_account_for_subject,
    _payment_status_from_bill_status,
    _qr_code_id,
    refund_chinaums_payment,
)
from app.services.crm_c import assert_c_order_operation_scope, _assert_c_order_access, _generate_biz_no, _money, _normalize_text, _now_iso
from app.services.course_products import ensure_product_fee_snapshot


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
    """Reflect active product-change extra-payment state on the source order."""
    if item.change_status not in PRODUCT_CHANGE_EXTRA_PAYMENT_ORDER_STATUSES:
        return
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        return
    order.status = "PENDING_EXTRA_PAYMENT"
    order.payment_status = "PARTIAL" if _to_decimal(order.paid_amount) > Decimal("0.00") else "UNPAID"
    order.updated_by = operator_id
    db.add(order)


def _restore_order_status_after_extra_payment_wait(db: Session, item: COrderProductChangeApplication, operator_id: int | None) -> None:
    """Restore the source order when product-change extra payment no longer waits for payment."""
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None or order.status != "PENDING_EXTRA_PAYMENT":
        return
    order.status = "PAID"
    order.payment_status = "PAID"
    order.updated_by = operator_id
    db.add(order)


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
    """Resolve and persist the product-change payment subject on the source order and payment order."""
    subject = _active_business_subject_or_none(db, _product_change_payment_subject_id(db, order, payment_order))
    if subject is None:
        return None
    snapshot = _business_subject_snapshot(subject)
    if order.payment_business_subject_id != subject.id:
        order.payment_business_subject_id = subject.id
        order.payment_business_subject_name = subject.subject_name
        order.payment_business_subject_snapshot = snapshot
        db.add(order)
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
    if normalized < target_total or normalized > source_total:
        raise AppError("C-ORDER-PRODUCT-CHANGE-DEAL-PRICE-002", "成交价格必须在目标产品价格和原订单金额之间", 400)
    return normalized.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _preview_payload(db: Session, order: COrder, target_product_id: int, deal_price: object | None = None) -> dict[str, Any]:
    """Build product change preview payload."""
    if not target_product_id:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PRODUCT-001", "请选择目标产品", 400)
    target = db.query(CourseProduct).filter(CourseProduct.id == target_product_id, CourseProduct.is_deleted.is_(False)).first()
    if target is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PRODUCT-404", "目标产品不存在", 404)
    if target.id == order.product_id:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PRODUCT-002", "目标产品不能与当前产品相同", 400)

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
    order.legacy_class_id = context.get("newProductClassId")


def sync_applied_product_change_to_hanlian_academy(db: Session, application_id: int, operator: UnifiedUser | None = None) -> None:
    """Synchronize an applied product change to Hanlian Academy and swallow remote errors."""
    from app.services.hanlian_academy_sync import sync_product_change_to_hanlian_academy

    sync_product_change_to_hanlian_academy(db, application_id, operator)


def preview_c_order_product_change(
    db: Session,
    order_id: int,
    target_product_id: int,
    current_user: UnifiedUser,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Preview product change fee differences for one order."""
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-ORDER-404", "订单不存在", 404)
    _try_lock_product_change_order(db, order.id)
    assert_c_order_operation_scope(
        db,
        current_user,
        order,
        "crm:c-order:product-change-apply",
        operation_scope=operation_scope,
    )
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
    assert_c_order_operation_scope(
        db,
        current_user,
        order,
        "crm:c-order:product-change-apply",
        operation_scope=operation_scope,
    )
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
    if _to_decimal(item.extra_payment_amount) > 0:
        _active_change_approval_version(db)
        item.change_status = "PENDING_EXTRA_PAYMENT"
        _sync_order_status_for_extra_payment(db, item, current_user.id)
        timings["approvalReadyMs"] = int((perf_counter() - started_at) * 1000)
    else:
        _submit_change_approval(db, item, current_user)
        timings["approvalSubmitMs"] = int((perf_counter() - started_at) * 1000)
        if item.approval_status == "APPROVED":
            _route_after_approval(db, item, current_user)
            timings["autoApplyMs"] = int((perf_counter() - started_at) * 1000)
    db.commit()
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
        "refundApplicationId": item.refund_application_id,
        "changeReason": item.change_reason,
        "failureReason": item.failure_reason,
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
    subject = _ensure_order_payment_subject(db, order)
    if subject is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-SUBJECT-001", "原订单未找到支付主体，无法生成补款支付码", 400)
    payment_config = _default_payment_config_for_subject(db, subject.id)
    if payment_config is None:
        raise AppError("C-ORDER-PRODUCT-CHANGE-PAY-CONFIG-001", f"支付主体【{subject.subject_name}】未配置启用的在线支付参数", 400)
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
        order_id=order.id,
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
    order.payment_business_subject_id = payment_subject.id
    order.payment_business_subject_name = payment_subject.subject_name
    order.payment_business_subject_snapshot = _business_subject_snapshot(payment_subject)
    item.extra_payment_order_id = payment_order.id
    item.change_status = "EXTRA_PAYMENT_PENDING_CONFIRM"
    item.updated_by = current_user.id
    db.add(order)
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
) -> None:
    """Finalize extra payment and apply product change."""
    amount = _from_cent(payment_order.amount_cent)
    paid_at = _now_utc()
    operator_id = _operator_id(operator, payment_order.updated_by, item.updated_by, order.updated_by, order.created_by)
    payment_record = CPaymentRecord(
        payment_no=_generate_biz_no(db, CPaymentRecord, "payment_no", "PR"),
        order_id=order.id,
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
    receipt_account = _receipt_account_for_product_change_payment(db, order, payment_order)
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
        order_id=order.id,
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
    subject = _ensure_order_payment_subject(db, order, payment_order)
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
    if item.approval_status == "PENDING_APPROVAL":
        applicant = _product_change_approval_applicant(db, item, operator)
        _submit_change_approval(db, item, applicant)
    if item.approval_status == "APPROVED":
        _apply_product_change(db, item, operator)
    else:
        _restore_order_status_after_extra_payment_wait(db, item, operator_id)
    db.commit()
    if item.change_status == "APPLIED":
        sync_applied_product_change_to_hanlian_academy(db, item.id, operator)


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
    """Apply product change onto order and fee snapshots."""
    if item.change_status == "APPLIED":
        return
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        item.change_status = "FAILED"
        item.failure_reason = "订单不存在"
        db.add(item)
        return
    operator_id = _operator_id(operator, item.updated_by, order.updated_by, order.created_by)
    _prepare_hanlian_academy_product_change_snapshot(db, order, item)
    old_fee_rows = db.query(COrderFeeItem).filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False)).all()
    for row in old_fee_rows:
        row.is_deleted = True
        row.updated_by = operator_id
        db.add(row)
    net_target_total = _to_decimal(item.deal_price if item.deal_price is not None else item.target_total_amount) - _to_decimal(item.discount_amount)
    order.product_id = item.target_product_id
    order.product_name = item.target_product_name
    order.certificate_id = item.target_certificate_id
    order.certificate_name = item.target_certificate_name
    order.amount = net_target_total
    order.receivable_amount = net_target_total
    order.paid_amount = max(_to_decimal(order.paid_amount) + _to_decimal(item.extra_payment_amount) - _to_decimal(item.actual_refundable_amount), Decimal("0.00"))
    normal_refunded_amount = _to_decimal(
        db.query(func.coalesce(func.sum(COrderRefundApplication.refund_amount), 0))
        .filter(
            COrderRefundApplication.order_id == order.id,
            or_(COrderRefundApplication.refund_biz_type.is_(None), COrderRefundApplication.refund_biz_type != "PRODUCT_CHANGE"),
            COrderRefundApplication.refund_status.in_(NORMAL_REFUND_STATUSES),
            COrderRefundApplication.is_deleted.is_(False),
        )
        .scalar()
    )
    order.refunded_amount = min(normal_refunded_amount, order.paid_amount)
    order.unpaid_amount = 0
    order.revenue_amount = _to_decimal(order.revenue_amount) + _to_decimal(item.revenue_diff_amount)
    order.commission_base_amount = _to_decimal(order.commission_base_amount) + _to_decimal(item.commission_diff_amount)
    order.status = "PAID"
    order.payment_status = "PAID"
    order.updated_by = operator_id
    db.add(order)
    db.flush()
    for target in item.target_fee_items_snapshot or []:
        amount = _to_decimal(target.get("amount"))
        fee = COrderFeeItem(
            order_id=order.id,
            product_id=order.product_id,
            source_component_id=target.get("sourceComponentId"),
            component_code=target.get("componentCode") or "PRODUCTCHANGEFEE",
            component_name=target.get("componentName") or "产品变更费用",
            component_type=target.get("componentType") or "OTHER",
            amount=amount,
            paid_amount=amount,
            refunded_amount=0,
            revenue_included=bool(target.get("revenueIncluded")),
            commission_included=bool(target.get("commissionIncluded")),
            refundable=bool(target.get("refundable")),
            payable_required=bool(target.get("payableRequired")),
            payable_type=target.get("payableType") or "NONE",
            payable_status="PENDING" if target.get("payableRequired") else "NONE",
            payee_type=target.get("payeeType"),
            payee_id=target.get("payeeId"),
            payee_name=target.get("payeeName"),
            payee_snapshot=target.get("payeeSnapshot") or {},
            snapshot_json=(target.get("snapshotJson") or {}) | {
                "productChangeApplicationNo": item.application_no,
            },
            owner_id=order.owner_id,
            created_by=operator_id,
            updated_by=operator_id,
        )
        db.add(fee)
    item.change_status = "APPLIED"
    item.applied_at = _now_utc()
    item.applied_by = operator_id
    item.updated_by = operator_id
    db.add(item)
    _create_product_change_performance(db, order, item, operator)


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
