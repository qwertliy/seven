from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance
from app.models.auth import UnifiedUser
from app.models.business import (
    COrder,
    COrderProductChangeApplication,
    COrderRefundApplication,
    CPaymentOrder,
    CPaymentRecord,
    CPaymentRefund,
    FinanceFundLedger,
    FinanceRebateApplication,
    FinanceRebateApplicationItem,
    FinanceReceivable,
    FinanceInvoiceApplication,
    Student,
)
from app.models.product import CourseProductSku, CourseSku
from app.schemas.chinaums_pay import ChinaumsRefundRequest
from app.schemas.crm import COrderRefundApplicationCreateRequest
from app.services.chinaums_pay import refund_chinaums_payment
from app.services.crm import _get_user_profile_map
from app.services.crm_c import (
    _apply_c_order_scope,
    _assert_c_order_access,
    _generate_biz_no,
    _is_product_change_invalid_order,
    _money,
    _normalize_text,
    _now_iso,
    assert_c_order_operation_scope,
    sync_customer_deal_status,
)
from app.services.course_products import sync_order_fee_item_refunds
from app.services.c_order_events import order_status_snapshot, record_c_order_event
from app.services.fund_ledger_allocation_release import release_order_fund_ledger_allocations_after_refund
from app.services.feishu_approval import sync_feishu_approval_instance_after_commit


REFUND_METHODS = {"FULL", "BY_SKU", "PARTIAL"}
ACTIVE_REFUND_STATUSES = {"PENDING_APPROVAL", "APPROVING", "PENDING_REFUND", "REFUNDING", "FINANCE_PENDING", "SUPPLIER_REFUND_PENDING"}
ONLINE_REFUND_SYNCABLE_STATUSES = {"PENDING_REFUND", "REFUNDING"}
FINAL_APPROVAL_STATUSES = {"APPROVED", "REJECTED", "CANCELED", "TERMINATED"}
SUPPLIER_REFUND_WAITING_MESSAGE = "绑定供应商的订单需先确认供应商实际退款金额后才能完成学员退费"
REBATE_RECOVERY_RECEIVABLE_TYPE = "REBATE_RECOVERY"
REFUND_REBATE_SNAPSHOT_KEY = "rebateRecovery"
PAYMENT_REFUND_HISTORY_KEY = "paymentRefundIds"
FINANCE_PROCESS_MODE_KEY = "financeProcessMode"
FINANCE_PROCESS_MODE_MANUAL = "MANUAL_REFUND"
FINANCE_PROCESS_MODE_ONLINE_RETRY = "ONLINE_RETRY"


def _refund_subject_name(order: COrder | None) -> str | None:
    """Resolve the payment or receipt subject used by one refund order."""
    if order is None:
        return None
    receipt_snapshot = order.receipt_account_snapshot if isinstance(order.receipt_account_snapshot, dict) else {}
    return _normalize_text(order.payment_business_subject_name) or _normalize_text(
        receipt_snapshot.get("businessSubjectName") or receipt_snapshot.get("business_subject_name")
    )


def _is_legacy_order(order: COrder) -> bool:
    """Return whether one C-end order came from the legacy student sync."""
    return order.source_type == "legacy_student" or order.legacy_student_id is not None or bool(order.legacy_student_num)


def _to_decimal(value: object | None) -> Decimal:
    """Convert a numeric value into a two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _to_cent(value: object | None) -> int:
    """Convert a money value into integer cents."""
    return int((_to_decimal(value) * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _from_cent(value: int | None) -> Decimal:
    """Convert integer cents into Decimal yuan."""
    return (Decimal(str(value or 0)) / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _parse_optional_datetime(value: str | None, field_name: str = "时间") -> datetime | None:
    """Parse one optional frontend datetime string."""
    if value is None:
        return None
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError("FINANCE-REFUND-DATETIME-001", f"{field_name}格式不正确", 400) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _refund_source_type(order: COrder, payment_order: CPaymentOrder | None) -> str:
    """Determine whether refund can be automatic or should be handled by finance."""
    if (
        payment_order is not None
        and payment_order.provider == "CHINAUMS"
        and payment_order.channel == "BILLS_QR"
        and payment_order.status in {"PAID", "REFUNDING", "REFUNDED"}
    ):
        return "NEW_SYSTEM_PAYMENT"
    if order.source_type and str(order.source_type).upper() in {"NEW_SYSTEM", "CRM", "C_LEAD", "LEAD"}:
        return "NEW_SYSTEM_PAYMENT" if payment_order is not None else "LEGACY_SYNC"
    return "LEGACY_SYNC" if order.legacy_student_id or order.legacy_student_num else "NEW_SYSTEM_PAYMENT"


def _latest_paid_payment_order(db: Session, order_id: int) -> CPaymentOrder | None:
    """Return the latest paid Chinaums payment order for one order."""
    return (
        db.query(CPaymentOrder)
        .filter(
            CPaymentOrder.order_id == order_id,
            CPaymentOrder.provider == "CHINAUMS",
            CPaymentOrder.channel == "BILLS_QR",
            CPaymentOrder.status.in_(["PAID", "REFUNDING", "REFUNDED"]),
        )
        .order_by(CPaymentOrder.id.desc())
        .first()
    )


def _latest_payment_record(db: Session, order: COrder, payment_order: CPaymentOrder | None) -> CPaymentRecord | None:
    """Return the payment record that can be used for payment-provider refunds."""
    query = db.query(CPaymentRecord).filter(CPaymentRecord.order_id == order.id, CPaymentRecord.is_deleted.is_(False))
    if payment_order and payment_order.pay_seq_id:
        matched = query.filter(
            CPaymentRecord.transaction_no == payment_order.pay_seq_id,
            CPaymentRecord.pay_method == "CHINAUMS_BILLS_QR",
        ).order_by(CPaymentRecord.id.desc()).first()
        if matched is not None:
            return matched
    return query.filter(CPaymentRecord.pay_method == "CHINAUMS_BILLS_QR").order_by(CPaymentRecord.id.desc()).first()


def _product_change_payment_refund_ids(db: Session, order_id: int) -> list[int]:
    """Return payment refund IDs created by product-change difference refunds."""
    rows = (
        db.query(COrderRefundApplication.payment_refund_id)
        .filter(
            COrderRefundApplication.order_id == order_id,
            COrderRefundApplication.refund_biz_type == "PRODUCT_CHANGE",
            COrderRefundApplication.payment_refund_id.isnot(None),
            COrderRefundApplication.is_deleted.is_(False),
        )
        .all()
    )
    return [int(row[0]) for row in rows if row[0] is not None]


def _successful_refund_application_amount(db: Session, order_id: int, *, exclude_product_change: bool = False, product_change_only: bool = False) -> Decimal:
    """Return successful refund application amount for an order."""
    query = db.query(func.coalesce(func.sum(COrderRefundApplication.refund_amount), 0)).filter(
        COrderRefundApplication.order_id == order_id,
        COrderRefundApplication.refund_status == "REFUND_SUCCESS",
        COrderRefundApplication.is_deleted.is_(False),
    )
    if exclude_product_change:
        query = query.filter(or_(COrderRefundApplication.refund_biz_type.is_(None), COrderRefundApplication.refund_biz_type != "PRODUCT_CHANGE"))
    if product_change_only:
        query = query.filter(COrderRefundApplication.refund_biz_type == "PRODUCT_CHANGE")
    return _to_decimal(query.scalar())


def _paid_refund_amount(db: Session, order_id: int, *, exclude_product_change: bool = False) -> Decimal:
    """Return successful or processing payment refund amount for an order."""
    payment_order_ids = [row[0] for row in db.query(CPaymentOrder.id).filter(CPaymentOrder.order_id == order_id).all()]
    if not payment_order_ids:
        return Decimal("0.00")
    query = db.query(func.coalesce(func.sum(CPaymentRefund.refund_amount_cent), 0)).filter(
        CPaymentRefund.payment_order_id.in_(payment_order_ids),
        CPaymentRefund.refund_status.in_(["SUCCESS", "PROCESSING"]),
    )
    if exclude_product_change:
        excluded_refund_ids = _product_change_payment_refund_ids(db, order_id)
        if excluded_refund_ids:
            query = query.filter(CPaymentRefund.id.notin_(excluded_refund_ids))
    amount_cent = query.scalar()
    return _from_cent(int(amount_cent or 0))


def _current_refundable_amount(db: Session, order: COrder) -> Decimal:
    """Return the latest refundable amount for an order."""
    paid_amount = _to_decimal(order.paid_amount)
    product_change_refunded_amount = _successful_refund_application_amount(db, order.id, product_change_only=True)
    application_refunded_amount = _successful_refund_application_amount(db, order.id, exclude_product_change=True)
    order_refunded_amount = _to_decimal(order.refunded_amount)
    if product_change_refunded_amount > 0 and order_refunded_amount >= application_refunded_amount + product_change_refunded_amount:
        order_refunded_amount = max(Decimal("0.00"), order_refunded_amount - product_change_refunded_amount)
    refunded_amount = order_refunded_amount
    payment_refunded_amount = _paid_refund_amount(db, order.id, exclude_product_change=True)
    if payment_refunded_amount > refunded_amount:
        refunded_amount = payment_refunded_amount
    if application_refunded_amount > refunded_amount:
        refunded_amount = application_refunded_amount
    return max(Decimal("0.00"), paid_amount - refunded_amount)


def _assert_refund_amount_available(refund_amount: Decimal, refundable_amount: Decimal, *, message: str | None = None) -> None:
    """Ensure a refund amount is positive and within the latest refundable amount."""
    if refund_amount <= 0:
        raise AppError("C-ORDER-REFUND-AMOUNT-002", "退费金额必须大于0", 400)
    if refund_amount > refundable_amount:
        raise AppError("C-ORDER-REFUND-AMOUNT-003", message or "退费金额不能超过订单可退金额", 400)


def _sync_order_refund_state(db: Session, order: COrder, *, operator_id: int | None) -> None:
    """Recalculate order refund amount and unified order status."""
    product_change_refunded_amount = _successful_refund_application_amount(db, order.id, product_change_only=True)
    application_refunded_amount = _successful_refund_application_amount(db, order.id, exclude_product_change=True)
    order_refunded_amount = _to_decimal(order.refunded_amount)
    if product_change_refunded_amount > 0 and order_refunded_amount >= application_refunded_amount + product_change_refunded_amount:
        order_refunded_amount = max(Decimal("0.00"), order_refunded_amount - product_change_refunded_amount)
    refunded_amount = max(
        order_refunded_amount,
        _paid_refund_amount(db, order.id, exclude_product_change=True),
        application_refunded_amount,
    )
    order.refunded_amount = refunded_amount
    paid_amount = _to_decimal(order.paid_amount)
    if refunded_amount >= paid_amount and paid_amount > 0:
        order.status = "REFUNDED"
        order.payment_status = "REFUNDED"
        order.refund_status = "REFUNDED"
    elif refunded_amount > 0:
        order.status = "PARTIAL_REFUNDED"
        order.payment_status = "PAID"
        order.refund_status = "PARTIAL_REFUNDED"
    order.updated_by = operator_id
    db.add(order)


def _refundable_sku_items(db: Session, order: COrder) -> list[dict[str, Any]]:
    """Return product SKU items with positive amount for refund selection."""
    if not order.product_id:
        return []
    rows = (
        db.query(CourseProductSku, CourseSku)
        .join(CourseSku, CourseProductSku.sku_id == CourseSku.id)
        .filter(
            CourseProductSku.product_id == order.product_id,
            CourseProductSku.status == "ACTIVE",
            CourseSku.is_deleted.is_(False),
        )
        .order_by(CourseProductSku.sort.asc(), CourseProductSku.id.asc())
        .all()
    )
    items: list[dict[str, Any]] = []
    for relation, sku in rows:
        amount = _to_decimal(sku.base_price)
        if amount <= 0:
            continue
        items.append(
            {
                "id": relation.id,
                "skuId": sku.id,
                "skuCode": sku.sku_code,
                "skuName": relation.display_name or sku.sku_name,
                "basePrice": float(amount),
                "quantity": relation.quantity,
                "amount": float(amount * Decimal(str(relation.quantity or 1))),
            }
        )
    return items


def _source_snapshot(item: COrderRefundApplication) -> dict[str, Any]:
    """Return the refund application source snapshot as a mutable dict."""
    return item.source_snapshot if isinstance(item.source_snapshot, dict) else {}


def _payment_refund_history_ids(item: COrderRefundApplication) -> list[int]:
    """Return all known payment refund record IDs for one refund application."""
    ids: list[int] = []
    raw_ids = _source_snapshot(item).get(PAYMENT_REFUND_HISTORY_KEY)
    if isinstance(raw_ids, list):
        for value in raw_ids:
            try:
                refund_id = int(value)
            except (TypeError, ValueError):
                continue
            if refund_id > 0 and refund_id not in ids:
                ids.append(refund_id)
    if item.payment_refund_id and item.payment_refund_id not in ids:
        ids.append(item.payment_refund_id)
    return ids


def _remember_payment_refund_id(item: COrderRefundApplication, refund_id: object | None) -> None:
    """Append one payment refund record ID to the refund application snapshot history."""
    try:
        normalized_id = int(refund_id or 0)
    except (TypeError, ValueError):
        return
    if normalized_id <= 0:
        return
    ids = _payment_refund_history_ids(item)
    if normalized_id in ids:
        return
    snapshot = dict(_source_snapshot(item))
    snapshot[PAYMENT_REFUND_HISTORY_KEY] = [*ids, normalized_id]
    item.source_snapshot = snapshot


def _set_finance_process_mode(item: COrderRefundApplication, mode: str) -> None:
    """Persist how finance handled one refund application."""
    snapshot = dict(_source_snapshot(item))
    snapshot[FINANCE_PROCESS_MODE_KEY] = mode
    item.source_snapshot = snapshot


def _finance_process_mode(item: COrderRefundApplication) -> str | None:
    """Return the visible finance handling mode for one refund application."""
    mode = _normalize_text(_source_snapshot(item).get(FINANCE_PROCESS_MODE_KEY))
    if mode:
        return mode
    if item.refund_status == "REFUND_SUCCESS" and item.finance_processor_id:
        return FINANCE_PROCESS_MODE_MANUAL
    return None


def _serialize_payment_refund_log(payment_refund: CPaymentRefund) -> dict[str, Any]:
    """Serialize one online refund request record for refund application detail."""
    response = payment_refund.response_payload if isinstance(payment_refund.response_payload, dict) else {}
    request = payment_refund.request_payload if isinstance(payment_refund.request_payload, dict) else {}
    return {
        "id": payment_refund.id,
        "refundNo": payment_refund.refund_no,
        "refundStatus": payment_refund.refund_status,
        "refundAmountCent": payment_refund.refund_amount_cent,
        "failureReason": _payment_refund_failure_reason(payment_refund),
        "errorCode": _normalize_text(response.get("errCode") or response.get("respCode") or response.get("errorCode")),
        "errorMessage": _normalize_text(response.get("errMsg") or response.get("respDesc") or response.get("message") or response.get("errorMessage")),
        "requestTimestamp": _normalize_text(request.get("requestTimestamp")),
        "responseTimestamp": _normalize_text(response.get("responseTimestamp")),
        "createdAt": payment_refund.created_at.isoformat() if payment_refund.created_at else None,
        "updatedAt": payment_refund.updated_at.isoformat() if payment_refund.updated_at else None,
    }


def _payment_refund_logs(db: Session, item: COrderRefundApplication) -> list[dict[str, Any]]:
    """Return online refund request logs linked to one refund application."""
    ids = _payment_refund_history_ids(item)
    fallback_payment_order_id = item.payment_order_id
    if fallback_payment_order_id is None and item.payment_refund_id:
        fallback_payment_order_id = (
            db.query(CPaymentRefund.payment_order_id)
            .filter(CPaymentRefund.id == item.payment_refund_id)
            .scalar()
        )
    if fallback_payment_order_id:
        fallback_rows = (
            db.query(CPaymentRefund.id)
            .filter(
                CPaymentRefund.payment_order_id == fallback_payment_order_id,
                CPaymentRefund.refund_amount_cent == _to_cent(item.refund_amount),
            )
            .order_by(CPaymentRefund.id.asc())
            .all()
        )
        for (refund_id,) in fallback_rows:
            if refund_id not in ids:
                ids.append(refund_id)
    if not ids:
        return []
    ids = sorted(ids)
    rows = db.query(CPaymentRefund).filter(CPaymentRefund.id.in_(ids)).order_by(CPaymentRefund.id.asc()).all()
    row_map = {row.id: row for row in rows}
    return [_serialize_payment_refund_log(row_map[refund_id]) for refund_id in ids if refund_id in row_map]


def _latest_order_rebate_summary(db: Session, order_id: int) -> dict[str, Any] | None:
    """Return the latest rebate summary for one order."""
    row = (
        db.query(FinanceRebateApplicationItem, FinanceRebateApplication)
        .join(FinanceRebateApplication, FinanceRebateApplication.id == FinanceRebateApplicationItem.application_id)
        .filter(
            FinanceRebateApplicationItem.order_id == order_id,
            FinanceRebateApplicationItem.is_deleted.is_(False),
            FinanceRebateApplication.is_deleted.is_(False),
            FinanceRebateApplication.approval_status.in_(["PENDING_APPROVAL", "APPROVING", "APPROVED"]),
            FinanceRebateApplication.payment_status != "CANCELLED",
        )
        .order_by(FinanceRebateApplication.created_at.desc(), FinanceRebateApplication.id.desc())
        .first()
    )
    if row is None:
        return None
    rebate_item, application = row
    receivable = (
        db.query(FinanceReceivable)
        .filter(
            FinanceReceivable.receivable_type == REBATE_RECOVERY_RECEIVABLE_TYPE,
            FinanceReceivable.source_table == "finance_refund_applications",
            FinanceReceivable.order_id == order_id,
            FinanceReceivable.is_deleted.is_(False),
        )
        .order_by(FinanceReceivable.id.desc())
        .first()
    )
    return {
        "applicationId": application.id,
        "applicationNo": application.application_no,
        "rebateAmount": _money(rebate_item.rebate_amount),
        "approvalStatus": application.approval_status,
        "paymentStatus": application.payment_status,
        "payeeId": application.payee_id,
        "payeeName": application.payee_name,
        "recoveryReceivableId": receivable.id if receivable else None,
        "recoveryReceivableNo": receivable.receivable_no if receivable else None,
        "recoveryReceivableAmount": _money(receivable.total_amount) if receivable else None,
        "recoveryReceivableStatus": receivable.status if receivable else None,
    }


def _refund_rebate_snapshot(item: COrderRefundApplication) -> dict[str, Any]:
    """Return refund rebate recovery metadata from the source snapshot."""
    snapshot = _source_snapshot(item)
    value = snapshot.get(REFUND_REBATE_SNAPSHOT_KEY)
    return value if isinstance(value, dict) else {}


def _set_refund_rebate_snapshot(item: COrderRefundApplication, data: dict[str, Any]) -> None:
    """Persist refund rebate recovery metadata into the source snapshot."""
    snapshot = _source_snapshot(item)
    snapshot[REFUND_REBATE_SNAPSHOT_KEY] = data
    item.source_snapshot = snapshot


def _normalize_file_assets(files: object | None) -> list[dict[str, Any]]:
    """Normalize uploaded file assets before storing them in JSON fields."""
    if not isinstance(files, list):
        return []
    normalized: list[dict[str, Any]] = []
    allowed_keys = {
        "name",
        "key",
        "url",
        "size",
        "type",
        "hash",
        "provider",
        "visibility",
        "uploadedAt",
        "uploadedBy",
    }
    for file_asset in files:
        if not isinstance(file_asset, dict):
            continue
        key = _normalize_text(file_asset.get("key"))
        if not key:
            continue
        payload = {name: file_asset.get(name) for name in allowed_keys if file_asset.get(name) is not None}
        payload["key"] = key
        normalized.append(payload)
    return normalized


def _file_asset_keys(files: object | None) -> set[str]:
    """Collect storage keys from a list of serialized file assets."""
    if not isinstance(files, list):
        return set()
    return {
        str(file_asset.get("key") or "")
        for file_asset in files
        if isinstance(file_asset, dict) and file_asset.get("key")
    }


def assert_refund_file_access(db: Session, application_id: int, key: str, current_user: UnifiedUser) -> None:
    """Validate whether the current user can read one refund application attachment."""
    row = (
        db.query(COrderRefundApplication, COrder)
        .join(COrder, COrderRefundApplication.order_id == COrder.id)
        .filter(
            COrderRefundApplication.id == application_id,
            COrderRefundApplication.is_deleted.is_(False),
            COrder.is_deleted.is_(False),
        )
        .first()
    )
    if row is None:
        raise AppError("FINANCE-REFUND-404", "退费申请不存在", 404)
    item, order = row
    _assert_c_order_access(db, current_user, order)
    document_keys = _file_asset_keys(getattr(item, "attachment_files", None))
    document_keys.update(_file_asset_keys(getattr(item, "unable_recover_rebate_files", None)))
    document_keys.update(_file_asset_keys(_refund_rebate_snapshot(item).get("unableRecoverRebateFiles")))
    if key not in document_keys:
        raise AppError("STORAGE-FILE-FORBIDDEN-001", "文件不属于当前业务记录", 403)


def _create_rebate_recovery_receivable(
    db: Session,
    item: COrderRefundApplication,
    order: COrder,
    operator: UnifiedUser,
) -> FinanceReceivable | None:
    """Create a receivable used to recover paid rebate after refund approval."""
    snapshot = _refund_rebate_snapshot(item)
    if not snapshot or snapshot.get("unableRecoverRebate"):
        return None
    existing_id = snapshot.get("rebateRecoveryReceivableId")
    if existing_id:
        existing = db.query(FinanceReceivable).filter(FinanceReceivable.id == int(existing_id), FinanceReceivable.is_deleted.is_(False)).first()
        if existing is not None:
            return existing
    rebate_amount = _to_decimal(snapshot.get("rebateAmount"))
    if rebate_amount <= 0:
        return None
    receivable = FinanceReceivable(
        receivable_no=_generate_biz_no(db, FinanceReceivable, "receivable_no", "FR"),
        receivable_type=REBATE_RECOVERY_RECEIVABLE_TYPE,
        source_table="finance_refund_applications",
        source_id=item.id,
        source_no=item.application_no,
        payer_type="REBATE_PAYEE",
        payer_id=snapshot.get("payeeId") or snapshot.get("rebatePayeeId"),
        payer_name=snapshot.get("payeeName") or order.customer_name,
        student_id=order.student_id,
        customer_id=order.customer_id,
        order_id=order.id,
        total_amount=float(rebate_amount),
        received_amount=0,
        outstanding_amount=float(rebate_amount),
        status="PENDING",
        owner_id=order.owner_id,
        source_snapshot={
            "applicationNo": item.application_no,
            "orderNo": order.order_no,
            "rebateApplicationNo": snapshot.get("applicationNo"),
            "rebateAmount": float(rebate_amount),
            "refundAmount": _money(item.refund_amount),
            "reason": "退款审批通过后追回返费",
        },
        payment_method="BANK_TRANSFER",
        approval_instance_id=item.approval_instance_id,
        created_by=operator.id,
        updated_by=operator.id,
        remark="退费审批通过后自动创建返费追回应收",
    )
    db.add(receivable)
    db.flush()
    snapshot.update(
        {
            "rebateRecoveryReceivableId": receivable.id,
            "rebateRecoveryReceivableNo": receivable.receivable_no,
            "rebateRecoveryReceivableAmount": _money(receivable.total_amount),
            "rebateRecoveryReceivableStatus": receivable.status,
        }
    )
    if hasattr(item, "rebate_recovery_receivable_id"):
        item.rebate_recovery_receivable_id = receivable.id
    _set_refund_rebate_snapshot(item, snapshot)
    set_audit_target("finance_receivable", receivable.id, receivable.receivable_no)
    set_audit_content(f"退费审批通过后为订单【{order.order_no}】创建返费追回应收【{receivable.receivable_no}】，金额：¥{_money(receivable.total_amount)}")
    set_audit_diff(
        {
            "orderNo": order.order_no,
            "applicationNo": item.application_no,
            "rebateApplicationNo": snapshot.get("applicationNo"),
            "receivableNo": receivable.receivable_no,
            "amount": _money(receivable.total_amount),
        }
    )
    return receivable


def _serialize_refund_application(item: COrderRefundApplication, order: COrder | None = None, applicant_name: str | None = None) -> dict:
    """Serialize one refund application."""
    payment_refund = getattr(item, "_synced_payment_refund", None)
    payment_refund_logs = getattr(item, "_payment_refund_logs", [])
    return {
        "id": item.id,
        "applicationNo": item.application_no,
        "orderId": item.order_id,
        "orderNo": item.order_no,
        "studentId": item.student_id,
        "customerId": item.customer_id,
        "customerName": order.customer_name if order else None,
        "phone": order.phone if order else None,
        "productName": order.product_name if order else None,
        "refundBizType": item.refund_biz_type or "NORMAL",
        "refundSourceType": item.refund_source_type,
        "refundMethod": item.refund_method,
        "refundAmount": _money(item.refund_amount),
        "refundableAmount": _money(item.refundable_amount),
        "paidAmount": _money(item.paid_amount),
        "refundSkuItems": item.refund_sku_items or [],
        "refundReason": item.refund_reason,
        "originalInvoiceNo": getattr(item, "original_invoice_no", None),
        "attachmentFiles": getattr(item, "attachment_files", None) or [],
        "convertToRefundStudent": item.convert_to_refund_student,
        "unableRecoverRebate": bool(_refund_rebate_snapshot(item).get("unableRecoverRebate")),
        "unableRecoverRebateFiles": _refund_rebate_snapshot(item).get("unableRecoverRebateFiles") or [],
        "rebateSummary": _refund_rebate_snapshot(item) or None,
        "approvalStatus": item.approval_status,
        "refundStatus": item.refund_status,
        "approvalInstanceId": item.approval_instance_id,
        "paymentOrderId": item.payment_order_id,
        "paymentRefundId": item.payment_refund_id,
        "paymentRefundStatus": payment_refund.refund_status if payment_refund is not None else None,
        "paymentRefundLogs": payment_refund_logs if isinstance(payment_refund_logs, list) else [],
        "financeProcessedAt": item.finance_processed_at,
        "financeProcessorId": item.finance_processor_id,
        "financeRemark": item.finance_remark,
        "financeProcessMode": _finance_process_mode(item),
        "failureReason": item.failure_reason,
        "supplierId": item.supplier_id or (order.supplier_id if order else None),
        "supplierNameSnapshot": item.supplier_name_snapshot or (order.supplier_name_snapshot if order else None),
        "supplierExpenseId": item.supplier_expense_id,
        "supplierRefundReceivableId": item.supplier_refund_receivable_id,
        "supplierPriceSnapshot": _money(item.supplier_price_snapshot if item.supplier_price_snapshot is not None else (order.supplier_price_snapshot if order else None)),
        "supplierRefundDefaultAmount": _money(item.supplier_refund_default_amount),
        "supplierRefundActualAmount": _money(item.supplier_refund_actual_amount) if item.supplier_refund_actual_amount is not None else None,
        "supplierRefundConfirmedAt": item.supplier_refund_confirmed_at.isoformat() if item.supplier_refund_confirmed_at else None,
        "supplierRefundProcessorId": item.supplier_refund_processor_id,
        "rebateRecoveryReceivableId": getattr(item, "rebate_recovery_receivable_id", None),
        "applicantName": applicant_name,
        "createdBy": item.created_by,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _payment_refund_failure_reason(payment_refund: CPaymentRefund | None, fallback: str | None = None) -> str | None:
    """Extract a readable failure reason from one payment-provider refund record."""
    if payment_refund is None:
        return _normalize_text(fallback)
    response = payment_refund.response_payload if isinstance(payment_refund.response_payload, dict) else {}
    message = _normalize_text(
        response.get("errMsg")
        or response.get("respDesc")
        or response.get("message")
        or response.get("errorMessage")
        or fallback
        or payment_refund.remark
    )
    code = _normalize_text(response.get("errCode") or response.get("respCode") or response.get("errorCode"))
    if code and message:
        return f"{code}：{message}"
    return message or code


def _sync_refund_application_approval_instance(
    db: Session,
    item: COrderRefundApplication,
    instance: ApprovalInstance | None,
    *,
    operator_id: int | None,
) -> bool:
    """Sync refund application state from its approval instance when the instance has finished."""
    if instance is None or instance.status not in FINAL_APPROVAL_STATUSES:
        return False
    changed = False
    if instance.status == "APPROVED":
        if item.approval_status != "APPROVED":
            item.approval_status = "APPROVED"
            changed = True
        if item.refund_status in {"PENDING_APPROVAL", "APPROVING", "PENDING_REFUND"}:
            order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first() if item.order_id else None
            if order is not None and order.supplier_id and order.supplier_price_snapshot and not item.supplier_refund_receivable_id:
                from app.services.supplier_finance import create_supplier_refund_receivable_for_application

                create_supplier_refund_receivable_for_application(db, item, order, operator_id or 1)
            item.refund_status = "FINANCE_PENDING" if item.refund_source_type == "LEGACY_SYNC" or item.supplier_refund_receivable_id else "PENDING_REFUND"
            changed = True
    elif instance.status == "REJECTED":
        if item.approval_status != "APPROVAL_REJECTED":
            item.approval_status = "APPROVAL_REJECTED"
            changed = True
        if item.refund_status != "APPROVAL_REJECTED":
            item.refund_status = "APPROVAL_REJECTED"
            changed = True
    elif instance.status == "CANCELED":
        if item.approval_status != "CANCELLED":
            item.approval_status = "CANCELLED"
            changed = True
        if item.refund_status != "CANCELLED":
            item.refund_status = "CANCELLED"
            changed = True
    elif instance.status == "TERMINATED":
        if item.approval_status != "CANCELLED":
            item.approval_status = "CANCELLED"
            changed = True
        if item.refund_status != "CANCELLED":
            item.refund_status = "CANCELLED"
            changed = True
    if changed:
        item.updated_by = operator_id
        db.add(item)
    return changed


def _sync_refund_application_by_instance_id(
    db: Session,
    item: COrderRefundApplication,
    *,
    operator_id: int | None,
) -> bool:
    """Sync refund application state from its linked approval instance."""
    if not item.approval_instance_id:
        return False
    instance = (
        db.query(ApprovalInstance)
        .filter(ApprovalInstance.id == item.approval_instance_id, ApprovalInstance.is_deleted.is_(False))
        .first()
    )
    return _sync_refund_application_approval_instance(db, item, instance, operator_id=operator_id)


def _sync_refund_application_payment_refund(
    db: Session,
    item: COrderRefundApplication,
    *,
    operator_id: int | None,
) -> bool:
    """Sync a refund application from its linked online payment refund result."""
    if not item.payment_refund_id:
        return False
    payment_refund = (
        db.query(CPaymentRefund)
        .filter(CPaymentRefund.id == item.payment_refund_id)
        .first()
    )
    if payment_refund is None:
        return False
    setattr(item, "_synced_payment_refund", payment_refund)
    if payment_refund.refund_status != "FAIL" or item.refund_status not in ONLINE_REFUND_SYNCABLE_STATUSES:
        return False
    item.refund_status = "REFUND_FAILED"
    item.failure_reason = _payment_refund_failure_reason(payment_refund, item.failure_reason)
    item.updated_by = operator_id
    db.add(item)
    return True


def _sync_order_refund_status_from_application(
    db: Session,
    item: COrderRefundApplication,
    *,
    operator_id: int | None,
) -> bool:
    """Sync the parent order refund status from a refund application."""
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None or order.refund_status == item.refund_status:
        return False
    order.refund_status = item.refund_status
    order.updated_by = operator_id
    db.add(order)
    return True


def get_c_order_refundable(db: Session, order_id: int, current_user: UnifiedUser) -> dict:
    """Return refundable amount and SKU options for one C-end order."""
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-REFUND-ORDER-404", "订单不存在", 404)
    _assert_c_order_access(db, current_user, order)
    paid_amount = _to_decimal(order.paid_amount)
    refundable_amount = _current_refundable_amount(db, order)
    refunded_amount = max(Decimal("0.00"), paid_amount - refundable_amount)
    payment_order = _latest_paid_payment_order(db, order.id)
    rebate_summary = _latest_order_rebate_summary(db, order.id)
    latest_invoice = (
        db.query(FinanceInvoiceApplication)
        .filter(
            FinanceInvoiceApplication.order_id == order.id,
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(["PENDING_ISSUE", "ISSUED", "PENDING_RED_FLUSH", "RED_FLUSHED", "PARTIAL_RED_FLUSHED"]),
        )
        .order_by(FinanceInvoiceApplication.created_at.desc(), FinanceInvoiceApplication.id.desc())
        .first()
    )
    latest_invoice_no = _normalize_text(latest_invoice.invoice_no) if latest_invoice else None
    needs_original_invoice_file = bool(
        latest_invoice
        and latest_invoice.status in {"ISSUED", "PENDING_RED_FLUSH", "RED_FLUSHED", "PARTIAL_RED_FLUSHED"}
        and _is_legacy_order(order)
        and (latest_invoice.external_platform or "").upper() != "FAPIAOYUN"
    )
    needs_original_invoice_no = (
        bool(latest_invoice)
        and not latest_invoice_no
        and not (_is_legacy_order(order) and bool(latest_invoice.e_invoice_url))
    )
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "paidAmount": float(paid_amount),
        "refundedAmount": float(refunded_amount),
        "refundableAmount": float(refundable_amount),
        "refundSourceType": _refund_source_type(order, payment_order),
        "needsOriginalInvoiceNo": needs_original_invoice_no,
        "needsOriginalInvoiceFile": needs_original_invoice_file,
        "originalInvoiceNo": latest_invoice_no,
        "skuItems": _refundable_sku_items(db, order),
        "hasRebate": rebate_summary is not None,
        "rebateSummary": rebate_summary,
    }


def _build_refund_snapshot(db: Session, item: COrderRefundApplication, applicant: UnifiedUser) -> dict[str, Any]:
    """Build an approval snapshot for a refund application."""
    order = db.query(COrder).filter(COrder.id == item.order_id).first()
    snapshot = {
        "applicationNo": item.application_no,
        "orderNo": item.order_no,
        "studentName": order.customer_name if order else None,
        "phone": order.phone if order else None,
        "productName": order.product_name if order else None,
        "refundSubjectName": _refund_subject_name(order),
        "paidAmount": _money(item.paid_amount),
        "refundableAmount": _money(item.refundable_amount),
        "refundAmount": _money(item.refund_amount),
        "refundMethod": item.refund_method,
        "refundSkuItems": item.refund_sku_items or [],
        "refundReason": item.refund_reason,
        "originalInvoiceNo": getattr(item, "original_invoice_no", None),
        "attachmentFiles": getattr(item, "attachment_files", None) or [],
        "convertToRefundStudent": item.convert_to_refund_student,
        "refundSourceType": item.refund_source_type,
        "applicantName": applicant.real_name,
    }
    rebate_snapshot = _refund_rebate_snapshot(item)
    if rebate_snapshot:
        snapshot.update(
            {
                "rebateApplicationNo": rebate_snapshot.get("applicationNo"),
                "rebateAmount": rebate_snapshot.get("rebateAmount"),
                "rebateApprovalStatus": rebate_snapshot.get("approvalStatus"),
                "rebatePaymentStatus": rebate_snapshot.get("paymentStatus"),
                "rebatePayeeName": rebate_snapshot.get("payeeName"),
                "unableRecoverRebate": bool(rebate_snapshot.get("unableRecoverRebate")),
                "unableRecoverRebateFiles": rebate_snapshot.get("unableRecoverRebateFiles") or [],
                "rebateRecoveryReceivableNo": rebate_snapshot.get("rebateRecoveryReceivableNo"),
                "rebateRecoveryReceivableAmount": rebate_snapshot.get("rebateRecoveryReceivableAmount"),
                "rebateRecoveryReceivableStatus": rebate_snapshot.get("rebateRecoveryReceivableStatus"),
            }
        )
    if order is not None and order.supplier_id and order.supplier_price_snapshot:
        snapshot.update(
            {
                "supplierName": order.supplier_name_snapshot,
                "supplierProductName": order.supplier_product_name_snapshot,
                "supplierReceivableType": "供应商退款应收",
                "supplierReceivableAmount": _money(order.supplier_price_snapshot),
                "supplierReceivableStatus": "退费审批通过后自动创建",
            }
        )
    return snapshot


def _build_refund_variables(item: COrderRefundApplication, applicant: UnifiedUser) -> dict[str, Any]:
    """Build approval variables for refund routing."""
    return {
        "refundAmount": _money(item.refund_amount),
        "orderId": item.order_id,
        "customerId": item.customer_id,
        "ownerId": item.owner_id,
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
    }


def _submit_refund_approval(db: Session, item: COrderRefundApplication, applicant: UnifiedUser) -> ApprovalInstance:
    """Create an approval instance for one refund application."""
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == "finance_refund",
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("C-ORDER-REFUND-APPROVAL-001", "未找到启用中的退费审批定义", 400)
    version = db.query(ApprovalDefinitionVersion).filter(ApprovalDefinitionVersion.id == definition.current_version_id).first()
    if version is None:
        raise AppError("C-ORDER-REFUND-APPROVAL-002", "退费审批版本不存在", 400)
    from app.services.approval_engine import (
        _create_action_log,
        _generate_instance_no,
        _get_start_node,
        _next_runtime_steps,
        _notify_pending_approval_tasks,
    )

    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type="finance_refund",
        biz_id=item.id,
        biz_code=item.application_no,
        title=f"退费审批 - {item.order_no} - {item.application_no}",
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source="MANUAL",
        snapshot_json=_build_refund_snapshot(db, item, applicant),
        variables_json=_build_refund_variables(item, applicant),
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
    _create_action_log(db, instance.id, "SUBMIT", applicant.id, applicant.real_name, None, "RUNNING", item.refund_reason)
    if runtime["finished"]:
        instance.status = "APPROVED"
    item.approval_instance_id = instance.id
    item.approval_status = "APPROVING" if instance.status == "RUNNING" else "APPROVED"
    item.refund_status = "APPROVING" if instance.status == "RUNNING" else ("FINANCE_PENDING" if item.refund_source_type == "LEGACY_SYNC" else "PENDING_REFUND")
    db.add_all([item, instance])
    _notify_pending_approval_tasks(
        db,
        instance=instance,
        applicant=applicant,
        operator_id=applicant.id,
    )
    return instance


def create_c_order_refund_application(
    db: Session,
    order_id: int,
    payload: COrderRefundApplicationCreateRequest,
    current_user: UnifiedUser,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Create a refund application and submit refund approval."""
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("C-ORDER-REFUND-ORDER-404", "订单不存在", 404)
    assert_c_order_operation_scope(
        db,
        current_user,
        order,
        "crm:c-deal:refund-apply",
        operation_scope=operation_scope,
    )
    if order.order_effect_status == "INVALID" and not _is_product_change_invalid_order(order):
        raise AppError("C-ORDER-REFUND-EFFECT-001", "订单已失效，不能申请退费", 400)
    if order.status in {"PENDING_PAY", "CANCELLED", "CANCELED"} or _to_decimal(order.paid_amount) <= 0:
        raise AppError("C-ORDER-REFUND-STATUS-001", "当前订单不可申请退费", 400)
    existing = (
        db.query(COrderRefundApplication)
        .filter(
            COrderRefundApplication.order_id == order.id,
            COrderRefundApplication.refund_status.in_(ACTIVE_REFUND_STATUSES),
            COrderRefundApplication.is_deleted.is_(False),
        )
        .first()
    )
    if existing is not None:
        raise AppError("C-ORDER-REFUND-DUP-001", "当前订单已有进行中的退费申请", 409)

    method = payload.refund_method.upper()
    if method not in REFUND_METHODS:
        raise AppError("C-ORDER-REFUND-METHOD-001", "退费方式不合法", 400)
    refundable = get_c_order_refundable(db, order.id, current_user)
    refundable_amount = _to_decimal(refundable["refundableAmount"])
    if refundable_amount <= 0:
        raise AppError("C-ORDER-REFUND-AMOUNT-001", "当前订单无可退金额", 400)

    selected_skus: list[dict[str, Any]] = []
    if method == "FULL":
        refund_amount = refundable_amount
    elif method == "BY_SKU":
        sku_ids = set(payload.refund_sku_item_ids)
        if not sku_ids:
            raise AppError("C-ORDER-REFUND-SKU-001", "请选择可退SKU", 400)
        sku_map = {int(item["id"]): item for item in refundable["skuItems"]}
        invalid_sku_ids = sku_ids - set(sku_map.keys())
        if invalid_sku_ids:
            raise AppError("C-ORDER-REFUND-SKU-002", "选择的SKU不在当前订单可退范围内", 400)
        selected_skus = [sku_map[sku_id] for sku_id in sku_ids]
        refund_amount = sum((_to_decimal(item["amount"]) for item in selected_skus), Decimal("0.00"))
        _assert_refund_amount_available(refund_amount, refundable_amount, message="所选SKU退费金额不能超过订单可退金额")
    else:
        refund_amount = _to_decimal(payload.refund_amount)
        _assert_refund_amount_available(refund_amount, refundable_amount)
    original_invoice_no = _normalize_text(payload.original_invoice_no) or _normalize_text(refundable.get("originalInvoiceNo"))
    if refundable.get("needsOriginalInvoiceNo") and not original_invoice_no:
        raise AppError("C-ORDER-REFUND-ORIGINAL-001", "当前订单已开票，请填写原始发票号码", 400)
    attachment_files = _normalize_file_assets(payload.attachment_files)
    if refundable.get("needsOriginalInvoiceFile") and not attachment_files:
        raise AppError("C-ORDER-REFUND-ORIGINAL-FILE-001", "当前订单已开票，请先上传原发票文件", 400)
    if len(attachment_files) > 10:
        raise AppError("C-ORDER-REFUND-FILE-001", "退款附件最多上传10个", 400)

    latest_refundable_amount = _current_refundable_amount(db, order)
    _assert_refund_amount_available(refund_amount, latest_refundable_amount)
    rebate_summary = refundable.get("rebateSummary") if isinstance(refundable.get("rebateSummary"), dict) else None
    if payload.unable_recover_rebate and not rebate_summary:
        raise AppError("C-ORDER-REFUND-REBATE-001", "当前订单没有返费记录，无需填写无法追回", 400)
    unable_recover_files = _normalize_file_assets(payload.unable_recover_rebate_files)
    if payload.unable_recover_rebate and not unable_recover_files:
        raise AppError("C-ORDER-REFUND-REBATE-002", "请上传无法追回返费的特殊说明文件", 400)
    if len(unable_recover_files) > 5:
        raise AppError("C-ORDER-REFUND-REBATE-003", "特殊说明文件最多上传5个", 400)
    if not payload.unable_recover_rebate:
        unable_recover_files = []

    payment_order = _latest_paid_payment_order(db, order.id)
    item = COrderRefundApplication(
        application_no=_generate_biz_no(db, COrderRefundApplication, "application_no", "RA"),
        order_id=order.id,
        order_no=order.order_no,
        student_id=order.student_id,
        customer_id=order.customer_id,
        refund_source_type=refundable["refundSourceType"],
        refund_method=method,
        refund_amount=refund_amount,
        refundable_amount=refundable_amount,
        paid_amount=_to_decimal(order.paid_amount),
        refund_sku_items=selected_skus,
        refund_reason=_normalize_text(payload.refund_reason) or "",
        original_invoice_no=original_invoice_no,
        attachment_files=attachment_files,
        convert_to_refund_student=payload.convert_to_refund_student,
        approval_status="PENDING_APPROVAL",
        refund_status="PENDING_APPROVAL",
        payment_order_id=payment_order.id if payment_order else None,
        owner_id=order.owner_id,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    if rebate_summary:
        rebate_snapshot = {
            **rebate_summary,
            "unableRecoverRebate": bool(payload.unable_recover_rebate),
            "unableRecoverRebateFiles": unable_recover_files,
        }
        _set_refund_rebate_snapshot(item, rebate_snapshot)
        if hasattr(item, "unable_recover_rebate"):
            item.unable_recover_rebate = bool(payload.unable_recover_rebate)
        if hasattr(item, "unable_recover_rebate_files"):
            item.unable_recover_rebate_files = unable_recover_files
    db.add(item)
    db.flush()
    approval_instance = _submit_refund_approval(db, item, current_user)
    order.refund_status = item.refund_status
    order.updated_by = current_user.id
    db.add(order)
    db.commit()
    sync_feishu_approval_instance_after_commit(
        db,
        instance_id=approval_instance.id,
        source="finance_refund",
    )
    db.refresh(item)
    set_audit_target("c_order_refund_application", item.id, item.application_no)
    set_audit_content(f"为订单【{order.order_no}】提交退费申请，退费金额：¥{_money(item.refund_amount)}")
    set_audit_diff(
        {
            "orderNo": order.order_no,
            "applicationNo": item.application_no,
            "refundMethod": item.refund_method,
            "refundAmount": _money(item.refund_amount),
            "originalInvoiceNo": item.original_invoice_no,
            "attachmentFileCount": len(getattr(item, "attachment_files", None) or []),
            "convertToRefundStudent": item.convert_to_refund_student,
            "unableRecoverRebate": bool(_refund_rebate_snapshot(item).get("unableRecoverRebate")),
            "unableRecoverRebateFileCount": len(_refund_rebate_snapshot(item).get("unableRecoverRebateFiles") or []),
            "rebateApplicationNo": _refund_rebate_snapshot(item).get("applicationNo"),
        }
    )
    return _serialize_refund_application(item, order, current_user.real_name)


def batch_create_c_order_refund_applications(
    db: Session,
    items: list[dict[str, Any]],
    refund_reason: str,
    attachment_files: list[dict] | None,
    convert_to_refund_student: bool,
    remark: str | None,
    current_user: UnifiedUser,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Batch create full-refund applications for multiple orders."""
    success_items: list[dict] = []
    failed_items: list[dict[str, Any]] = []
    for batch_item in items:
        order_id = None
        try:
            order_id = int(batch_item["order_id"])
            order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
            if order is None:
                raise AppError("C-ORDER-REFUND-ORDER-404", "订单不存在", 404)
            assert_c_order_operation_scope(
                db,
                current_user,
                order,
                "crm:c-deal:refund-apply",
                operation_scope=operation_scope,
            )
            payload = COrderRefundApplicationCreateRequest.model_validate(
                {
                    "refundMethod": "FULL",
                    "refundReason": refund_reason,
                    "attachmentFiles": attachment_files or [],
                    "originalInvoiceNo": batch_item.get("original_invoice_no"),
                    "convertToRefundStudent": convert_to_refund_student,
                    "remark": remark,
                }
            )
            success_items.append(create_c_order_refund_application(db, order_id, payload, current_user, operation_scope))
        except AppError as exc:
            failed_items.append({"orderId": order_id, "code": exc.code, "message": exc.message})
    return {
        "successCount": len(success_items),
        "failedCount": len(failed_items),
        "items": success_items,
        "failures": failed_items,
    }


def handle_refund_approval_finished(db: Session, instance: ApprovalInstance, target_status: str, operator: UnifiedUser) -> None:
    """Apply refund application business state after approval finishes."""
    item = db.query(COrderRefundApplication).filter(COrderRefundApplication.id == instance.biz_id, COrderRefundApplication.is_deleted.is_(False)).first()
    if item is None:
        return
    if target_status == "REJECTED":
        item.approval_status = "APPROVAL_REJECTED"
        item.refund_status = "APPROVAL_REJECTED"
        item.updated_by = operator.id
        order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
        if order is not None:
            order.refund_status = "APPROVAL_REJECTED"
            order.updated_by = operator.id
            db.add(order)
        db.add(item)
        return
    if target_status == "CANCELED":
        item.approval_status = "CANCELLED"
        item.refund_status = "CANCELLED"
        item.updated_by = operator.id
        order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
        if order is not None:
            order.refund_status = "CANCELLED"
            order.updated_by = operator.id
            db.add(order)
        db.add(item)
        return
    if target_status != "APPROVED":
        return
    item.approval_status = "APPROVED"
    item.updated_by = operator.id
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is not None:
        rebate_recovery_receivable = _create_rebate_recovery_receivable(db, item, order, operator)
        if rebate_recovery_receivable is not None:
            instance.snapshot_json = _build_refund_snapshot(db, item, operator)
            instance.updated_by = operator.id
            db.add(instance)
    if order is not None and order.supplier_id and order.supplier_price_snapshot and not item.supplier_refund_receivable_id:
        from app.services.supplier_finance import create_supplier_refund_receivable_for_application

        create_supplier_refund_receivable_for_application(db, item, order, operator)
    if item.supplier_refund_receivable_id:
        item.refund_status = "FINANCE_PENDING"
        if order is not None:
            order.refund_status = "FINANCE_PENDING"
            order.updated_by = operator.id
            db.add(order)
        db.add(item)
        return
    if item.refund_source_type == "LEGACY_SYNC":
        item.refund_status = "FINANCE_PENDING"
        if order is not None:
            order.refund_status = "FINANCE_PENDING"
            order.updated_by = operator.id
            db.add(order)
        db.add(item)
        return
    item.refund_status = "REFUNDING"
    if order is not None:
        order.refund_status = "REFUNDING"
        order.updated_by = operator.id
        db.add(order)
    db.add(item)
    db.flush()
    _execute_auto_refund(db, item, operator)


def _execute_auto_refund(db: Session, item: COrderRefundApplication, operator: UnifiedUser) -> None:
    """Execute a payment-provider refund for one approved application."""
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        item.refund_status = "REFUND_FAILED"
        item.failure_reason = "订单不存在"
        db.add(item)
        return
    if item.supplier_refund_receivable_id and item.supplier_refund_actual_amount is None:
        item.refund_status = "FINANCE_PENDING"
        item.failure_reason = SUPPLIER_REFUND_WAITING_MESSAGE
        item.updated_by = operator.id
        order.refund_status = "FINANCE_PENDING"
        order.updated_by = operator.id
        db.add(item)
        db.add(order)
        return
    payment_order = db.query(CPaymentOrder).filter(CPaymentOrder.id == item.payment_order_id).first() if item.payment_order_id else _latest_paid_payment_order(db, order.id)
    payment_record = _latest_payment_record(db, order, payment_order)
    if payment_record is None:
        item.refund_status = "FINANCE_PENDING"
        item.failure_reason = "未找到可自动退款的收款记录，已转财务处理"
        order.refund_status = "FINANCE_PENDING"
        order.updated_by = operator.id
        db.add(item)
        db.add(order)
        return
    current_refundable_amount = _current_refundable_amount(db, order)
    if _to_decimal(item.refund_amount) > current_refundable_amount:
        item.refund_status = "REFUND_FAILED"
        item.failure_reason = "退费金额超过订单当前可退金额"
        item.updated_by = operator.id
        order.refund_status = "REFUND_FAILED"
        order.updated_by = operator.id
        db.add(item)
        db.add(order)
        return
    before_snapshot = order_status_snapshot(order)
    try:
        result = refund_chinaums_payment(
            db,
            ChinaumsRefundRequest.model_validate(
                {
                    "paymentRecordId": payment_record.id,
                    "refundAmountCent": _to_cent(item.refund_amount),
                    "refundReason": item.refund_reason,
                    "remark": item.remark,
                }
            ),
            operator,
            enforce_access=False,
        )
    except Exception as exc:
        item.refund_status = "REFUND_FAILED"
        item.failure_reason = str(exc)
        order.refund_status = "REFUND_FAILED"
        order.updated_by = operator.id
        db.add(item)
        db.add(order)
        return
    _remember_payment_refund_id(item, item.payment_refund_id)
    item.payment_refund_id = result.get("refundId")
    _remember_payment_refund_id(item, item.payment_refund_id)
    result_status = str(result.get("refundStatus") or "").upper()
    if result_status == "SUCCESS":
        item.refund_status = "REFUND_SUCCESS"
        item.failure_reason = None
    elif result_status in {"FAIL", "FAILED"}:
        item.refund_status = "REFUND_FAILED"
        item.failure_reason = _payment_refund_failure_reason(
            db.query(CPaymentRefund)
            .filter(CPaymentRefund.id == item.payment_refund_id)
            .first()
            if item.payment_refund_id
            else None,
            str(result.get("response") or ""),
        )
    else:
        item.refund_status = "REFUNDING"
    item.updated_by = operator.id
    if item.refund_status == "REFUND_SUCCESS":
        _mark_order_after_refund(db, order, item, operator.id)
        record_c_order_event(
            db,
            order,
            event_type="REFUND_SUCCESS",
            title="退费成功",
            content=f"线上退费成功，金额：¥{_money(item.refund_amount)}",
            before=before_snapshot,
            operator=operator,
            source="REFUND",
            source_table="c_order_refund_applications",
            source_id=item.id,
            source_no=item.application_no,
        )
        from app.services.finance import auto_adjust_invoices_after_refund

        auto_adjust_invoices_after_refund(db, order_id=order.id, refund_amount=item.refund_amount, refund_application_no=item.application_no, operator=operator)
        from app.services.c_order_product_changes import create_refund_performance_reversal

        create_refund_performance_reversal(db, order, item, operator)
    else:
        order.refund_status = item.refund_status
        order.updated_by = operator.id
        db.add(order)
    db.add(item)


def create_low_price_rejected_auto_refund(db: Session, order: COrder, operator: UnifiedUser) -> COrderRefundApplication | None:
    """Create and execute a full automatic refund after low-price approval rejection."""
    if _to_decimal(order.paid_amount) <= 0:
        return None
    existing = (
        db.query(COrderRefundApplication)
        .filter(
            COrderRefundApplication.order_id == order.id,
            COrderRefundApplication.refund_biz_type == "LOW_PRICE_REJECTED",
            COrderRefundApplication.is_deleted.is_(False),
        )
        .order_by(COrderRefundApplication.id.desc())
        .first()
    )
    if existing is not None:
        return existing
    active = (
        db.query(COrderRefundApplication)
        .filter(
            COrderRefundApplication.order_id == order.id,
            COrderRefundApplication.refund_status.in_(ACTIVE_REFUND_STATUSES),
            COrderRefundApplication.is_deleted.is_(False),
        )
        .first()
    )
    if active is not None:
        return None
    refundable_amount = _current_refundable_amount(db, order)
    if refundable_amount <= 0:
        return None
    payment_order = _latest_paid_payment_order(db, order.id)
    item = COrderRefundApplication(
        application_no=_generate_biz_no(db, COrderRefundApplication, "application_no", "RA"),
        refund_biz_type="LOW_PRICE_REJECTED",
        order_id=order.id,
        order_no=order.order_no,
        student_id=order.student_id,
        customer_id=order.customer_id,
        refund_source_type=_refund_source_type(order, payment_order),
        refund_method="FULL",
        refund_amount=refundable_amount,
        refundable_amount=refundable_amount,
        paid_amount=_to_decimal(order.paid_amount),
        refund_sku_items=[],
        refund_reason="成交低价审批被驳回，系统自动退款",
        convert_to_refund_student=True,
        approval_status="APPROVED",
        refund_status="REFUNDING",
        payment_order_id=payment_order.id if payment_order else None,
        owner_id=order.owner_id,
        created_by=operator.id,
        updated_by=operator.id,
        remark="成交低价审批驳回自动退款",
        source_snapshot={"source": "LOW_PRICE_APPROVAL_REJECTED"},
    )
    db.add(item)
    order.refund_status = item.refund_status
    order.updated_by = operator.id
    db.add(order)
    db.flush()
    _execute_auto_refund(db, item, operator)
    set_audit_target("c_order_refund_application", item.id, item.application_no)
    set_audit_content(f"成交低价审批驳回后为订单【{order.order_no}】自动退款，金额：¥{_money(item.refund_amount)}")
    set_audit_diff(
        {
            "orderNo": order.order_no,
            "applicationNo": item.application_no,
            "refundAmount": _money(item.refund_amount),
            "refundStatus": item.refund_status,
        }
    )
    return item


def _mark_order_after_refund(db: Session, order: COrder, item: COrderRefundApplication, operator_id: int) -> None:
    """Mark order and student-related order validity after refund success."""
    if item.convert_to_refund_student:
        order.order_effect_status = "INVALID"
        order.order_effect_reason = "REFUND_STUDENT"
        if order.student_id:
            student = db.query(Student).filter(Student.id == order.student_id, Student.is_deleted.is_(False)).first()
            if student is not None:
                student.student_status = "REFUNDED"
                student.updated_by = operator_id
                db.add(student)
    _sync_order_refund_state(db, order, operator_id=operator_id)
    release_order_fund_ledger_allocations_after_refund(db, order, item.refund_amount, operator_id)
    sync_order_fee_item_refunds(db, order)
    sync_customer_deal_status(db, order.customer_id, operator_id)


def _create_refund_fund_ledger(db: Session, order: COrder, item: COrderRefundApplication, operator_id: int) -> FinanceFundLedger:
    """Create one finance fund ledger row for a successful refund."""
    biz_type = "PRODUCT_CHANGE_REFUND" if item.refund_biz_type == "PRODUCT_CHANGE" else "C_ORDER_REFUND"
    ledger = FinanceFundLedger(
        ledger_no=_generate_biz_no(db, FinanceFundLedger, "ledger_no", "FL"),
        direction="EXPENSE",
        amount=item.refund_amount,
        occurred_at=datetime.now(UTC),
        biz_type=biz_type,
        source_table="c_order_refund_applications",
        source_id=item.id,
        source_no=item.application_no,
        counterparty_type="CUSTOMER",
        counterparty_id=order.customer_id,
        counterparty_name=order.customer_name,
        student_id=order.student_id,
        customer_id=order.customer_id,
        order_id=order.id,
        channel_id=order.channel_id,
        pay_method=item.refund_method,
        pay_channel="CHINAUMS",
        account_name=order.customer_name,
        account_no_masked=None,
        transaction_no=item.payment_refund_id and str(item.payment_refund_id) or None,
        match_status="CONFIRMED",
        confirm_status="CONFIRMED",
        settled_amount=item.refund_amount,
        unsettled_amount=0,
        owner_id=item.owner_id or order.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark=f"退费成功，来源单号：{item.application_no}",
    )
    db.add(ledger)
    db.flush()
    return ledger


def list_finance_refund_applications(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None,
    approval_status: str | None,
    refund_status: str | None,
    only_approved: bool = True,
    created_from: str | None = None,
    created_to: str | None = None,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    """List refund applications using C-order related data scope."""
    order_query = _apply_c_order_scope(db.query(COrder.id), current_user, db)
    visible_order_ids = order_query.statement
    query = db.query(COrderRefundApplication, COrder).join(COrder, COrderRefundApplication.order_id == COrder.id).filter(
        COrderRefundApplication.order_id.in_(visible_order_ids),
        COrderRefundApplication.is_deleted.is_(False),
    )
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(COrderRefundApplication.application_no.ilike(like), COrderRefundApplication.order_no.ilike(like), COrder.customer_name.ilike(like), COrder.phone.ilike(like)))
    if only_approved:
        query = query.filter(COrderRefundApplication.approval_status == "APPROVED")
    if approval_status:
        query = query.filter(COrderRefundApplication.approval_status == approval_status)
    if refund_status == "REFUND_FAILED":
        failed_payment_refund_ids = (
            db.query(CPaymentRefund.id)
            .filter(CPaymentRefund.refund_status == "FAIL")
            .statement
        )
        query = query.filter(
            or_(
                COrderRefundApplication.refund_status == refund_status,
                (
                    COrderRefundApplication.refund_status.in_(ONLINE_REFUND_SYNCABLE_STATUSES)
                    & COrderRefundApplication.payment_refund_id.in_(failed_payment_refund_ids)
                ),
            )
        )
    elif refund_status:
        query = query.filter(COrderRefundApplication.refund_status == refund_status)
    created_start = _parse_optional_datetime(created_from, "申请开始时间")
    if created_start:
        query = query.filter(COrderRefundApplication.created_at >= created_start)
    created_end = _parse_optional_datetime(created_to, "申请结束时间")
    if created_end:
        if len(created_to or "") <= 10:
            query = query.filter(COrderRefundApplication.created_at < created_end + timedelta(days=1))
        else:
            query = query.filter(COrderRefundApplication.created_at <= created_end)
    total = query.count()
    rows = query.order_by(COrderRefundApplication.created_at.desc(), COrderRefundApplication.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    instance_ids = [item.approval_instance_id for item, _ in rows if item.approval_instance_id]
    instance_map = {
        instance.id: instance
        for instance in db.query(ApprovalInstance)
        .filter(ApprovalInstance.id.in_(instance_ids or [-1]), ApprovalInstance.is_deleted.is_(False))
        .all()
    }
    should_commit = False
    for item, _ in rows:
        changed = _sync_refund_application_approval_instance(
            db,
            item,
            instance_map.get(item.approval_instance_id),
            operator_id=current_user.id,
        )
        if changed:
            should_commit = _sync_order_refund_status_from_application(db, item, operator_id=current_user.id) or should_commit
        payment_changed = _sync_refund_application_payment_refund(db, item, operator_id=current_user.id)
        if payment_changed:
            should_commit = _sync_order_refund_status_from_application(db, item, operator_id=current_user.id) or should_commit
        should_commit = changed or should_commit
        should_commit = payment_changed or should_commit
    if should_commit:
        db.commit()
    user_ids = {value for item, _ in rows for value in [item.created_by, item.finance_processor_id] if value}
    user_map = _get_user_profile_map(db, user_ids)
    result = []
    for item, order in rows:
        data = _serialize_refund_application(item, order, user_map.get(item.created_by, {}).get("name"))
        data["financeProcessorName"] = user_map.get(item.finance_processor_id, {}).get("name")
        result.append(data)
    return result, total


def count_pending_finance_refund_applications(db: Session, current_user: UnifiedUser) -> int:
    """Count approved refund applications that still need finance handling."""
    order_query = _apply_c_order_scope(db.query(COrder.id), current_user, db)
    visible_order_ids = order_query.statement
    sync_candidates = (
        db.query(COrderRefundApplication)
        .join(COrder, COrderRefundApplication.order_id == COrder.id)
        .filter(
            COrderRefundApplication.order_id.in_(visible_order_ids),
            COrderRefundApplication.refund_source_type == "LEGACY_SYNC",
            COrderRefundApplication.approval_instance_id.isnot(None),
            COrderRefundApplication.approval_status.in_(["PENDING_APPROVAL", "APPROVING", "APPROVED"]),
            COrderRefundApplication.refund_status.in_(["PENDING_APPROVAL", "APPROVING", "PENDING_REFUND"]),
            COrderRefundApplication.is_deleted.is_(False),
        )
        .all()
    )
    should_commit = False
    for item in sync_candidates:
        changed = _sync_refund_application_by_instance_id(db, item, operator_id=current_user.id)
        if changed:
            should_commit = _sync_order_refund_status_from_application(db, item, operator_id=current_user.id) or should_commit
        should_commit = changed or should_commit
    if should_commit:
        db.commit()

    failed_payment_refund_ids = (
        db.query(CPaymentRefund.id)
        .filter(CPaymentRefund.refund_status == "FAIL")
        .statement
    )
    return (
        db.query(COrderRefundApplication.id)
        .filter(
            COrderRefundApplication.order_id.in_(visible_order_ids),
            COrderRefundApplication.approval_status == "APPROVED",
            or_(
                COrderRefundApplication.refund_status.in_(["FINANCE_PENDING", "REFUND_FAILED"]),
                (
                    COrderRefundApplication.refund_status.in_(ONLINE_REFUND_SYNCABLE_STATUSES)
                    & COrderRefundApplication.payment_refund_id.in_(failed_payment_refund_ids)
                ),
            ),
            COrderRefundApplication.is_deleted.is_(False),
        )
        .count()
    )


def get_finance_refund_application_detail(db: Session, application_id: int, current_user: UnifiedUser) -> dict:
    """Return one finance refund application detail."""
    row = (
        db.query(COrderRefundApplication, COrder)
        .join(COrder, COrderRefundApplication.order_id == COrder.id)
        .filter(COrderRefundApplication.id == application_id, COrderRefundApplication.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("FINANCE-REFUND-404", "退费申请不存在", 404)
    item, order = row
    _assert_c_order_access(db, current_user, order)
    if _sync_refund_application_by_instance_id(db, item, operator_id=current_user.id):
        _sync_order_refund_status_from_application(db, item, operator_id=current_user.id)
        db.commit()
        db.refresh(item)
    if _sync_refund_application_payment_refund(db, item, operator_id=current_user.id):
        _sync_order_refund_status_from_application(db, item, operator_id=current_user.id)
        db.commit()
        db.refresh(item)
    _sync_refund_application_payment_refund(db, item, operator_id=current_user.id)
    setattr(item, "_payment_refund_logs", _payment_refund_logs(db, item))
    user_map = _get_user_profile_map(db, {item.created_by, item.finance_processor_id} - {None})
    data = _serialize_refund_application(item, order, user_map.get(item.created_by, {}).get("name"))
    data["financeProcessorName"] = user_map.get(item.finance_processor_id, {}).get("name")
    return data


def confirm_finance_refund_application(db: Session, application_id: int, remark: str | None, current_user: UnifiedUser) -> dict:
    """Confirm one legacy refund application as manually refunded."""
    item = db.query(COrderRefundApplication).filter(COrderRefundApplication.id == application_id, COrderRefundApplication.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("FINANCE-REFUND-404", "退费申请不存在", 404)
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("FINANCE-REFUND-ORDER-404", "订单不存在", 404)
    _assert_c_order_access(db, current_user, order)
    if _sync_refund_application_by_instance_id(db, item, operator_id=current_user.id):
        db.flush()
    if item.refund_status not in {"FINANCE_PENDING", "REFUND_FAILED"}:
        raise AppError("FINANCE-REFUND-STATUS-001", "当前退费申请不可确认", 400)
    if item.supplier_refund_receivable_id and item.supplier_refund_actual_amount is None:
        raise AppError("FINANCE-REFUND-SUPPLIER-PENDING-001", SUPPLIER_REFUND_WAITING_MESSAGE, 400)
    current_refundable_amount = _current_refundable_amount(db, order)
    if _to_decimal(item.refund_amount) > current_refundable_amount:
        raise AppError("FINANCE-REFUND-AMOUNT-001", "退费金额超过订单当前可退金额，请重新核对后处理", 400)
    item.refund_status = "REFUND_SUCCESS"
    item.finance_processed_at = datetime.now(UTC)
    item.finance_processor_id = current_user.id
    item.finance_remark = _normalize_text(remark)
    _set_finance_process_mode(item, FINANCE_PROCESS_MODE_MANUAL)
    item.failure_reason = None
    item.updated_by = current_user.id
    db.add(item)
    db.flush()
    before_snapshot = order_status_snapshot(order)
    _mark_order_after_refund(db, order, item, current_user.id)
    record_c_order_event(
        db,
        order,
        event_type="REFUND_SUCCESS",
        title="退费成功",
        content=f"财务确认退费成功，金额：¥{_money(item.refund_amount)}",
        before=before_snapshot,
        operator=current_user,
        source="REFUND",
        source_table="c_order_refund_applications",
        source_id=item.id,
        source_no=item.application_no,
    )
    from app.services.finance import auto_adjust_invoices_after_refund

    auto_adjust_invoices_after_refund(db, order_id=order.id, refund_amount=item.refund_amount, refund_application_no=item.application_no, operator=current_user)
    if item.refund_biz_type == "PRODUCT_CHANGE":
        from app.services.c_order_product_changes import apply_product_change_after_manual_refund

        apply_product_change_after_manual_refund(db, item, current_user)
    else:
        from app.services.c_order_product_changes import create_refund_performance_reversal

        create_refund_performance_reversal(db, order, item, current_user)
    ledger = _create_refund_fund_ledger(db, order, item, current_user.id)
    item.fund_ledger_id = ledger.id
    db.add(item)
    db.commit()
    if item.refund_biz_type == "PRODUCT_CHANGE":
        from app.services.c_order_product_changes import sync_applied_product_change_to_hanlian_academy

        product_change = (
            db.query(COrderProductChangeApplication)
            .filter(
                COrderProductChangeApplication.refund_application_id == item.id,
                COrderProductChangeApplication.is_deleted.is_(False),
            )
            .first()
        )
        if product_change is not None:
            sync_applied_product_change_to_hanlian_academy(db, product_change.id, current_user)
    db.refresh(item)
    set_audit_target("c_order_refund_application", item.id, item.application_no)
    set_audit_content(f"财务确认订单【{order.order_no}】已完成手动退费，退费金额：¥{_money(item.refund_amount)}")
    set_audit_diff({"orderNo": order.order_no, "applicationNo": item.application_no, "refundAmount": _money(item.refund_amount), "fundLedgerNo": ledger.ledger_no})
    return _serialize_refund_application(item, order, current_user.real_name)


def retry_finance_refund_application(db: Session, application_id: int, remark: str | None, current_user: UnifiedUser) -> dict:
    """Retry one failed online refund application through the payment provider."""
    item = db.query(COrderRefundApplication).filter(COrderRefundApplication.id == application_id, COrderRefundApplication.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("FINANCE-REFUND-404", "退费申请不存在", 404)
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("FINANCE-REFUND-ORDER-404", "订单不存在", 404)
    _assert_c_order_access(db, current_user, order)
    if _sync_refund_application_by_instance_id(db, item, operator_id=current_user.id):
        db.flush()
    if _sync_refund_application_payment_refund(db, item, operator_id=current_user.id):
        db.flush()
    if item.refund_status != "REFUND_FAILED":
        raise AppError("FINANCE-REFUND-RETRY-STATUS-001", "只有退费失败的申请可以重试", 400)
    if item.refund_source_type != "NEW_SYSTEM_PAYMENT":
        raise AppError("FINANCE-REFUND-RETRY-SOURCE-001", "当前退费申请不支持线上重试，请使用手动退费", 400)
    if item.supplier_refund_receivable_id and item.supplier_refund_actual_amount is None:
        raise AppError("FINANCE-REFUND-SUPPLIER-PENDING-001", SUPPLIER_REFUND_WAITING_MESSAGE, 400)
    previous_refund_id = item.payment_refund_id
    previous_failure_reason = item.failure_reason
    _remember_payment_refund_id(item, previous_refund_id)
    item.failure_reason = None
    item.finance_remark = _normalize_text(remark) or item.finance_remark
    item.finance_processed_at = datetime.now(UTC)
    item.finance_processor_id = current_user.id
    _set_finance_process_mode(item, FINANCE_PROCESS_MODE_ONLINE_RETRY)
    item.updated_by = current_user.id
    db.add(item)
    db.flush()
    _execute_auto_refund(db, item, current_user)
    db.commit()
    db.refresh(item)
    _sync_refund_application_payment_refund(db, item, operator_id=current_user.id)
    setattr(item, "_payment_refund_logs", _payment_refund_logs(db, item))
    set_audit_target("c_order_refund_application", item.id, item.application_no)
    set_audit_content(f"财务重试订单【{order.order_no}】线上退费，退费金额：¥{_money(item.refund_amount)}")
    set_audit_diff(
        {
            "orderNo": order.order_no,
            "applicationNo": item.application_no,
            "refundAmount": _money(item.refund_amount),
            "previousPaymentRefundId": previous_refund_id,
            "paymentRefundId": item.payment_refund_id,
            "previousFailureReason": previous_failure_reason,
            "refundStatus": item.refund_status,
            "failureReason": item.failure_reason,
        }
    )
    return _serialize_refund_application(item, order, current_user.real_name)


def fail_finance_refund_application(db: Session, application_id: int, remark: str | None, current_user: UnifiedUser) -> dict:
    """Mark one finance refund application as failed."""
    item = db.query(COrderRefundApplication).filter(COrderRefundApplication.id == application_id, COrderRefundApplication.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("FINANCE-REFUND-404", "退费申请不存在", 404)
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("FINANCE-REFUND-ORDER-404", "订单不存在", 404)
    _assert_c_order_access(db, current_user, order)
    if _sync_refund_application_by_instance_id(db, item, operator_id=current_user.id):
        db.flush()
    item.refund_status = "REFUND_FAILED"
    item.finance_processed_at = datetime.now(UTC)
    item.finance_processor_id = current_user.id
    item.failure_reason = _normalize_text(remark)
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("c_order_refund_application", item.id, item.application_no)
    set_audit_content(f"财务标记订单【{order.order_no}】退费失败")
    set_audit_diff({"orderNo": order.order_no, "applicationNo": item.application_no, "failureReason": item.failure_reason})
    return _serialize_refund_application(item, order, current_user.real_name)
