from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal
from app.models.business import (
    COrder,
    FinanceFundLedger,
    FinanceFundLedgerAllocation,
    FinanceInvoiceAdjustmentRecord,
    FinanceInvoiceApplication,
    FinanceInvoiceApplicationItem,
    FinanceInvoiceApprovalRequest,
    FinanceInvoiceApprovalRequestItem,
    FinanceInvoiceExternalRecord,
    SystemInvoiceSubject,
)
from app.services.fund_ledger_allocation_release import release_order_fund_ledger_allocations_after_refund


DEFAULT_OPERATOR_ID = 1
DEFAULT_LEGACY_INVOICE_TITLE = "个人"
DEFAULT_LEGACY_INVOICE_TYPE = "NORMAL"
DEFAULT_LEGACY_TITLE_TYPE = "PERSONAL"


@dataclass
class OrderSnapshot:
    id: int
    order_no: str
    amount: str
    paid_amount: str
    unpaid_amount: str
    refunded_amount: str
    payment_status: str
    status: str
    refund_status: str | None
    invoice_status: str | None
    order_effect_status: str
    order_effect_reason: str | None


@dataclass
class RepairResult:
    dry_run: bool
    action: str
    message: str
    ledgers: list[dict[str, Any]]
    allocations: list[dict[str, Any]]
    before_orders: list[OrderSnapshot]
    after_orders: list[OrderSnapshot]


def _money(value: object | None) -> Decimal:
    """Convert one numeric value into two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _money_text(value: object | None) -> str:
    """Return a stable two-decimal money string."""
    return f"{_money(value):.2f}"


def _today_compact() -> str:
    """Return today's date as YYYYMMDD for business number generation."""
    return datetime.now(timezone.utc).astimezone().strftime("%Y%m%d")


def _lock_biz_no_sequence(db: Session, model, field_name: str, prefix: str) -> None:
    """Lock one PostgreSQL daily number sequence when the current DB supports it."""
    today = _today_compact()
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        lock_key_source = f"{model.__tablename__}:{field_name}:{prefix}:{today}"
        lock_key = int.from_bytes(hashlib.sha256(lock_key_source.encode("utf-8")).digest()[:8], "big", signed=True)
        db.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": lock_key})


def _generate_biz_no(db: Session, model, field_name: str, prefix: str) -> str:
    """Generate one readable business number using date and daily sequence."""
    today = _today_compact()
    _lock_biz_no_sequence(db, model, field_name, prefix)
    like_pattern = f"{prefix}{today}%"
    column = getattr(model, field_name)
    latest_no = db.query(column).filter(column.like(like_pattern)).order_by(column.desc()).first()
    if latest_no and latest_no[0]:
        suffix = str(latest_no[0])[-4:]
        if suffix.isdigit():
            return f"{prefix}{today}{int(suffix) + 1:04d}"
    return f"{prefix}{today}0001"


def _order_snapshot(order: COrder) -> OrderSnapshot:
    """Return a serializable snapshot of key order payment fields."""
    return OrderSnapshot(
        id=order.id,
        order_no=order.order_no,
        amount=_money_text(order.amount),
        paid_amount=_money_text(order.paid_amount),
        unpaid_amount=_money_text(order.unpaid_amount),
        refunded_amount=_money_text(order.refunded_amount),
        payment_status=order.payment_status,
        status=order.status,
        refund_status=order.refund_status,
        invoice_status=order.invoice_status,
        order_effect_status=order.order_effect_status,
        order_effect_reason=order.order_effect_reason,
    )


def _get_order(db: Session, *, order_id: int | None = None, order_no: str | None = None) -> COrder:
    """Return one non-deleted C-order by ID or order number."""
    query = db.query(COrder).filter(COrder.is_deleted.is_(False))
    if order_id:
        order = query.filter(COrder.id == order_id).first()
    elif order_no:
        order = query.filter(COrder.order_no == order_no).first()
    else:
        raise ValueError("必须提供订单 ID 或订单号")
    if order is None:
        key = order_id if order_id else order_no
        raise ValueError(f"未找到订单：{key}")
    return order


def _get_ledger(db: Session, *, ledger_id: int | None = None, ledger_no: str | None = None) -> FinanceFundLedger:
    """Return one non-deleted fund ledger by ID or ledger number."""
    query = db.query(FinanceFundLedger).filter(FinanceFundLedger.is_deleted.is_(False))
    if ledger_id:
        ledger = query.filter(FinanceFundLedger.id == ledger_id).first()
    elif ledger_no:
        ledger = query.filter(FinanceFundLedger.ledger_no == ledger_no).first()
    else:
        raise ValueError("必须提供流水 ID 或流水号")
    if ledger is None:
        key = ledger_id if ledger_id else ledger_no
        raise ValueError(f"未找到资金流水：{key}")
    return ledger


def _patch_snapshot_order_fields(snapshot: Any, source_order: COrder, target_order: COrder) -> Any:
    """Patch common order fields in a JSON snapshot without changing unrelated keys."""
    if isinstance(snapshot, dict):
        patched: dict[str, Any] = {}
        for key, value in snapshot.items():
            if key in {"orderId", "targetId", "sourceId"} and value == source_order.id:
                patched[key] = target_order.id
            elif key in {"orderNo", "targetNo", "sourceNo"} and value == source_order.order_no:
                patched[key] = target_order.order_no
            else:
                patched[key] = _patch_snapshot_order_fields(value, source_order, target_order)
        return patched
    if isinstance(snapshot, list):
        return [_patch_snapshot_order_fields(item, source_order, target_order) for item in snapshot]
    return snapshot


def _payment_status_for_amount(order: COrder, paid_amount: Decimal) -> tuple[str, str]:
    """Return payment status and order status from current order amount and paid amount."""
    amount = _money(order.amount)
    if amount <= Decimal("0.00"):
        return "FREE_SERVICE", "FREE_SERVICE"
    if paid_amount >= amount:
        return "PAID", "PAID"
    if paid_amount > Decimal("0.00"):
        return "PARTIAL", "EFFECTIVE_PENDING_PAYMENT" if order.service_first else "PARTIAL_PAID"
    return "UNPAID", "EFFECTIVE_PENDING_PAYMENT" if order.service_first else "PENDING_PAY"


def _active_order_allocation_amount(db: Session, order_id: int) -> Decimal:
    """Return active confirmed income allocation amount for one C-order."""
    amount = (
        db.query(func.coalesce(func.sum(FinanceFundLedgerAllocation.allocated_amount), 0))
        .join(FinanceFundLedger, FinanceFundLedger.id == FinanceFundLedgerAllocation.fund_ledger_id)
        .filter(
            FinanceFundLedgerAllocation.target_type == "C_ORDER",
            FinanceFundLedgerAllocation.target_id == order_id,
            FinanceFundLedgerAllocation.is_deleted.is_(False),
            FinanceFundLedger.is_deleted.is_(False),
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedger.confirm_status == "CONFIRMED",
        )
        .scalar()
    )
    return _money(amount)


def _sync_order_payment_from_allocations(db: Session, order: COrder, operator_id: int) -> None:
    """Recalculate one order's payment fields from active fund ledger allocations."""
    if order.payment_status == "REFUNDED" or order.status == "REFUNDED":
        return
    paid_amount = _active_order_allocation_amount(db, order.id)
    payment_status, status = _payment_status_for_amount(order, paid_amount)
    order.paid_amount = float(paid_amount)
    order.unpaid_amount = float(max(_money(order.amount) - paid_amount, Decimal("0.00")))
    order.receivable_amount = order.unpaid_amount
    order.payment_status = payment_status
    order.status = status
    order.updated_by = operator_id
    db.add(order)


def _sync_ledger_match_from_allocations(db: Session, ledger: FinanceFundLedger, operator_id: int) -> None:
    """Recalculate one ledger's matched amount and match status from active allocations."""
    settled = (
        db.query(func.coalesce(func.sum(FinanceFundLedgerAllocation.allocated_amount), 0))
        .filter(
            FinanceFundLedgerAllocation.fund_ledger_id == ledger.id,
            FinanceFundLedgerAllocation.is_deleted.is_(False),
        )
        .scalar()
    )
    settled_amount = _money(settled)
    ledger.settled_amount = float(settled_amount)
    ledger.unsettled_amount = float(max(_money(ledger.amount) - settled_amount, Decimal("0.00")))
    if settled_amount <= Decimal("0.00"):
        ledger.match_status = "UNMATCHED"
    elif _money(ledger.unsettled_amount) <= Decimal("0.00"):
        ledger.match_status = "MATCHED"
    else:
        ledger.match_status = "PARTIAL_MATCHED"
    ledger.updated_by = operator_id
    db.add(ledger)


def _clear_order_direct_ledger(order: COrder, ledger_id: int, operator_id: int) -> None:
    """Clear one order's direct fund-ledger binding when the ledger is deleted."""
    if order.fund_ledger_id != ledger_id:
        return
    order.fund_ledger_id = None
    order.fund_ledger_snapshot = None
    order.fund_ledger_approval_status = None
    order.updated_by = operator_id


def _sync_order_revenue_amount_from_income_ledgers(db: Session, order: COrder, operator_id: int) -> None:
    """Rebuild one order's revenue amount from its active income ledgers."""
    direct_ledger_ids = {
        row[0]
        for row in db.query(FinanceFundLedger.id)
        .filter(
            FinanceFundLedger.is_deleted.is_(False),
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedger.confirm_status != "VOIDED",
            FinanceFundLedger.order_id == order.id,
        )
        .all()
    }
    allocated_ledger_ids = {
        row[0]
        for row in db.query(FinanceFundLedger.id)
        .join(FinanceFundLedgerAllocation, FinanceFundLedgerAllocation.fund_ledger_id == FinanceFundLedger.id)
        .filter(
            FinanceFundLedger.is_deleted.is_(False),
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedger.confirm_status != "VOIDED",
            FinanceFundLedgerAllocation.is_deleted.is_(False),
            FinanceFundLedgerAllocation.target_type == "C_ORDER",
            FinanceFundLedgerAllocation.target_id == order.id,
        )
        .all()
    }
    ledger_ids = sorted(direct_ledger_ids | allocated_ledger_ids)
    revenue_amount = (
        db.query(func.coalesce(func.sum(FinanceFundLedger.amount), 0))
        .filter(FinanceFundLedger.id.in_(ledger_ids or [-1]), FinanceFundLedger.is_deleted.is_(False))
        .scalar()
    )
    amount = _money(revenue_amount)
    received_amount = amount
    order.amount = float(amount)
    order.revenue_amount = float(amount)
    order.commission_base_amount = float(amount)
    order.paid_amount = float(received_amount)
    order.unpaid_amount = float(max(amount - received_amount, Decimal("0.00")))
    if order.payment_status == "REFUNDED" or order.status == "REFUNDED":
        order.refunded_amount = float(max(_money(order.refunded_amount), amount))
        order.unpaid_amount = 0
        order.receivable_amount = 0
    elif amount <= Decimal("0.00"):
        order.payment_status = "FREE_SERVICE"
        order.status = "FREE_SERVICE"
    else:
        payment_status, status = _payment_status_for_amount(order, received_amount)
        order.payment_status = payment_status
        order.status = status
    order.receivable_amount = order.unpaid_amount
    order.updated_by = operator_id
    db.add(order)
    _sync_order_invoice_status(db, order, operator_id)


def _order_has_red_flushed_invoice(db: Session, order_id: int) -> bool:
    """Return whether one order has any red-flushed invoice application."""
    return (
        db.query(FinanceInvoiceApplication.id)
        .filter(
            FinanceInvoiceApplication.order_id == order_id,
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(["RED_FLUSHED", "PARTIAL_RED_FLUSHED"]),
        )
        .first()
        is not None
    )


def _sum_invoice_item_amount(db: Session, *, order_id: int | None = None, allocation_id: int | None = None) -> Decimal:
    """Sum issued invoice amount for one order or allocation."""
    query = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApplicationItem.invoice_amount - FinanceInvoiceApplicationItem.red_flushed_amount), 0))
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(["ISSUED", "PARTIAL_RED_FLUSHED", "PENDING_RED_FLUSH"]),
        )
    )
    if order_id is not None:
        query = query.filter(FinanceInvoiceApplicationItem.order_id == order_id)
    if allocation_id is not None:
        query = query.filter(FinanceInvoiceApplicationItem.allocation_id == allocation_id)
    return _money(query.scalar())


def _sum_invoice_request_amount(db: Session, *, order_id: int | None = None, allocation_id: int | None = None) -> Decimal:
    """Sum invoice approval request amount for one order or allocation."""
    query = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApprovalRequestItem.requested_amount), 0))
        .join(FinanceInvoiceApprovalRequest, FinanceInvoiceApprovalRequest.id == FinanceInvoiceApprovalRequestItem.request_id)
        .filter(
            FinanceInvoiceApprovalRequestItem.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.approval_status.in_(["PENDING", "APPROVING", "APPROVED"]),
        )
    )
    if order_id is not None:
        query = query.filter(FinanceInvoiceApprovalRequestItem.order_id == order_id)
    if allocation_id is not None:
        query = query.filter(FinanceInvoiceApprovalRequestItem.allocation_id == allocation_id)
    return _money(query.scalar())


def _sync_order_invoice_status(db: Session, order: COrder, operator_id: int) -> None:
    """Recalculate and store one order invoice status."""
    issued = _sum_invoice_item_amount(db, order_id=order.id)
    approving = _sum_invoice_request_amount(db, order_id=order.id)
    base_amount = _money(order.amount if order.payment_status == "UNPAID" else order.paid_amount)
    if approving > Decimal("0.00"):
        status = "INVOICE_APPROVING"
    elif issued <= Decimal("0.00") and _order_has_red_flushed_invoice(db, order.id):
        status = "RED_FLUSHED"
    elif issued <= Decimal("0.00"):
        status = "NOT_INVOICED"
    elif issued >= base_amount and base_amount > Decimal("0.00"):
        status = "INVOICED"
    else:
        status = "PARTIAL_INVOICED"
    order.invoice_status = status
    order.updated_by = operator_id
    db.add(order)


def _invoice_status_from_totals(order: COrder, *, issued: Decimal, approving: Decimal, has_red_flushed: bool) -> str:
    """Return invoice status from invoice totals using the same rules as order sync."""
    base_amount = _money(order.amount if order.payment_status == "UNPAID" else order.paid_amount)
    if approving > Decimal("0.00"):
        return "INVOICE_APPROVING"
    if issued <= Decimal("0.00") and has_red_flushed:
        return "RED_FLUSHED"
    if issued <= Decimal("0.00"):
        return "NOT_INVOICED"
    if issued >= base_amount and base_amount > Decimal("0.00"):
        return "INVOICED"
    return "PARTIAL_INVOICED"


def _parse_csv_values(value: str | None) -> list[str]:
    """Parse a comma-separated CLI value and drop blank items."""
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def _get_invoice_application(
    db: Session,
    *,
    application_id: int | None = None,
    application_no: str | None = None,
) -> FinanceInvoiceApplication:
    """Return one non-deleted invoice application by ID or application number."""
    query = db.query(FinanceInvoiceApplication).filter(FinanceInvoiceApplication.is_deleted.is_(False))
    if application_id:
        application = query.filter(FinanceInvoiceApplication.id == application_id).first()
    elif application_no:
        application = query.filter(FinanceInvoiceApplication.application_no == application_no).first()
    else:
        raise ValueError("必须提供开票申请 ID 或开票申请单号")
    if application is None:
        key = application_id if application_id else application_no
        raise ValueError(f"未找到开票申请：{key}")
    return application


def _active_invoice_application_items(db: Session, application_id: int) -> list[FinanceInvoiceApplicationItem]:
    """Return active invoice application items ordered by ID."""
    return (
        db.query(FinanceInvoiceApplicationItem)
        .filter(
            FinanceInvoiceApplicationItem.application_id == application_id,
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApplicationItem.id.asc())
        .all()
    )


def _active_invoice_request_items(db: Session, request_id: int) -> list[FinanceInvoiceApprovalRequestItem]:
    """Return active invoice request items ordered by ID."""
    return (
        db.query(FinanceInvoiceApprovalRequestItem)
        .filter(
            FinanceInvoiceApprovalRequestItem.request_id == request_id,
            FinanceInvoiceApprovalRequestItem.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApprovalRequestItem.id.asc())
        .all()
    )


def _invoice_request_item_info(item: FinanceInvoiceApprovalRequestItem) -> dict[str, Any]:
    """Return a compact request item payload for repair output."""
    return {
        "id": item.id,
        "requestId": item.request_id,
        "itemType": item.item_type,
        "sourceTable": item.source_table,
        "sourceId": item.source_id,
        "sourceNo": item.source_no,
        "orderId": item.order_id,
        "orderNo": item.order_no,
        "receivedAmount": _money_text(item.received_amount),
        "issuedAmount": _money_text(item.issued_amount),
        "approvingAmount": _money_text(item.approving_amount),
        "availableAmount": _money_text(item.available_amount),
        "requestedAmount": _money_text(item.requested_amount),
        "isDeleted": item.is_deleted,
    }


def _invoice_application_item_info(item: FinanceInvoiceApplicationItem) -> dict[str, Any]:
    """Return a compact application item payload for repair output."""
    return {
        "id": item.id,
        "applicationId": item.application_id,
        "requestItemId": item.request_item_id,
        "itemType": item.item_type,
        "sourceTable": item.source_table,
        "sourceId": item.source_id,
        "sourceNo": item.source_no,
        "orderId": item.order_id,
        "orderNo": item.order_no,
        "invoiceAmount": _money_text(item.invoice_amount),
        "issuedAmount": _money_text(item.issued_amount),
        "redFlushedAmount": _money_text(item.red_flushed_amount),
        "isDeleted": item.is_deleted,
    }


def _invoice_adjustment_info(row: FinanceInvoiceAdjustmentRecord) -> dict[str, Any]:
    """Return a compact invoice adjustment payload for repair output."""
    return {
        "id": row.id,
        "applicationId": row.application_id,
        "adjustmentNo": row.adjustment_no,
        "adjustmentType": row.adjustment_type,
        "amount": _money_text(row.amount),
        "originalInvoiceNo": row.original_invoice_no,
        "adjustmentInvoiceNo": row.adjustment_invoice_no,
        "status": row.status,
        "externalStatus": row.external_status,
        "isDeleted": row.is_deleted,
    }


def _invoice_external_record_info(row: FinanceInvoiceExternalRecord) -> dict[str, Any]:
    """Return a compact invoice external record payload for repair output."""
    return {
        "id": row.id,
        "applicationId": row.application_id,
        "adjustmentId": row.adjustment_id,
        "operationType": row.operation_type,
        "serialNo": row.serial_no,
        "requestId": row.request_id,
        "status": row.status,
        "remark": row.remark,
    }


def _invoice_relationship_info(
    application: FinanceInvoiceApplication,
    request: FinanceInvoiceApprovalRequest | None,
    application_items: list[FinanceInvoiceApplicationItem],
    request_items: list[FinanceInvoiceApprovalRequestItem],
) -> dict[str, Any]:
    """Return invoice application and request relationship details for repair output."""
    return {
        "application": {
            "id": application.id,
            "applicationNo": application.application_no,
            "requestId": application.request_id,
            "applicationMode": application.application_mode,
            "batchInvoiceMode": application.batch_invoice_mode,
            "sourceType": application.source_type,
            "sourceTable": application.source_table,
            "sourceId": application.source_id,
            "sourceNo": application.source_no,
            "orderId": application.order_id,
            "customerId": application.customer_id,
            "studentId": application.student_id,
            "invoiceAmount": _money_text(application.invoice_amount),
            "issuedAmount": _money_text(application.issued_amount),
            "status": application.status,
        },
        "request": None
        if request is None
        else {
            "id": request.id,
            "requestNo": request.request_no,
            "applicationId": request.application_id,
            "applicationMode": request.application_mode,
            "batchInvoiceMode": request.batch_invoice_mode,
            "sourceType": request.source_type,
            "sourceTable": request.source_table,
            "sourceId": request.source_id,
            "sourceNo": request.source_no,
            "orderId": request.order_id,
            "customerId": request.customer_id,
            "studentId": request.student_id,
            "requestedAmount": _money_text(request.requested_amount),
            "issuedAmount": _money_text(request.issued_amount),
            "approvalStatus": request.approval_status,
        },
        "applicationItems": [_invoice_application_item_info(item) for item in application_items],
        "requestItems": [_invoice_request_item_info(item) for item in request_items],
    }


def _default_invoice_subject(db: Session) -> SystemInvoiceSubject | None:
    """Return the default active invoice subject for legacy invoice repair."""
    return (
        db.query(SystemInvoiceSubject)
        .filter(SystemInvoiceSubject.status == "ACTIVE", SystemInvoiceSubject.is_deleted.is_(False))
        .order_by(SystemInvoiceSubject.is_default.desc(), SystemInvoiceSubject.sort_order.asc(), SystemInvoiceSubject.id.asc())
        .first()
    )


def _invoice_subject_snapshot(subject: SystemInvoiceSubject | None) -> dict[str, Any]:
    """Return invoice subject seller fields copied onto invoice rows."""
    if subject is None:
        return {}
    return {
        "invoiceSubjectId": subject.id,
        "invoiceSubjectName": subject.subject_name,
        "subjectSnapshot": {
            "id": subject.id,
            "subjectCode": subject.subject_code,
            "subjectName": subject.subject_name,
            "shortName": subject.short_name,
            "sellerTaxNo": subject.seller_tax_no,
            "goodsCode": subject.goods_code,
            "defaultTaxRate": _money_text(subject.default_tax_rate),
        },
        "sellerTaxNo": subject.seller_tax_no,
        "sellerAddress": subject.seller_address,
        "sellerPhone": subject.seller_phone,
        "sellerBankName": subject.seller_bank_name,
        "sellerBankAccount": subject.seller_bank_account,
    }


def _apply_invoice_subject_fields(row: Any, subject_snapshot: dict[str, Any]) -> None:
    """Copy invoice subject fields onto an invoice request or application row."""
    row.invoice_subject_id = subject_snapshot.get("invoiceSubjectId")
    row.invoice_subject_name = subject_snapshot.get("invoiceSubjectName")
    row.invoice_subject_snapshot = subject_snapshot.get("subjectSnapshot")
    row.seller_tax_no_snapshot = subject_snapshot.get("sellerTaxNo")
    row.seller_address_snapshot = subject_snapshot.get("sellerAddress")
    row.seller_phone_snapshot = subject_snapshot.get("sellerPhone")
    row.seller_bank_name_snapshot = subject_snapshot.get("sellerBankName")
    row.seller_bank_account_snapshot = subject_snapshot.get("sellerBankAccount")


def _invoice_info_from_items(
    request_items: list[FinanceInvoiceApprovalRequestItem],
    application_items: list[FinanceInvoiceApplicationItem],
) -> dict[str, Any]:
    """Return the first existing invoiceInfo snapshot, if any."""
    for item in [*request_items, *application_items]:
        snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
        invoice_info = snapshot.get("invoiceInfo")
        if isinstance(invoice_info, dict):
            return dict(invoice_info)
    return {}


def _affected_orders_for_invoice_items(db: Session, items: list[FinanceInvoiceApplicationItem]) -> list[COrder]:
    """Return non-deleted orders affected by invoice application items."""
    order_ids = sorted({item.order_id for item in items if item.order_id})
    if not order_ids:
        return []
    return (
        db.query(COrder)
        .filter(COrder.id.in_(order_ids), COrder.is_deleted.is_(False))
        .order_by(COrder.id.asc())
        .all()
    )


def _order_invoice_source_snapshot(
    order: COrder,
    *,
    amount: Decimal,
    invoice_info: dict[str, Any],
    application_no: str,
) -> dict[str, Any]:
    """Build a JSON-safe source snapshot for one repaired invoice item."""
    amount_value = float(amount)
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "studentId": order.student_id,
        "studentName": order.customer_name,
        "phone": order.phone,
        "customerId": order.customer_id,
        "customerName": order.customer_name,
        "productId": order.product_id,
        "productName": order.product_name,
        "receivedAmount": amount_value,
        "issuedAmount": amount_value,
        "approvingAmount": 0.0,
        "availableAmount": 0.0,
        "invoiceInfo": invoice_info,
        "repairLegacyInvoiceSplit": {
            "applicationNo": application_no,
            "reason": "历史开票申请订单关系修复",
        },
    }


def _prepare_invoice_header_for_batch(
    application: FinanceInvoiceApplication,
    request: FinanceInvoiceApprovalRequest,
    *,
    source_no: str,
    order_nos: list[str],
    item_count: int,
    total_amount: Decimal,
    operator_id: int,
) -> None:
    """Update invoice application and request headers to the batch-order shape."""
    for row in (application, request):
        row.application_mode = "BATCH"
        row.batch_invoice_mode = "UNIFIED"
        row.source_type = "C_ORDER_BATCH"
        row.source_table = "c_orders"
        row.source_id = None
        row.source_no = source_no
        row.order_id = None
        row.contract_id = None
        row.fund_ledger_id = None
        row.customer_id = None
        row.student_id = None
        row.enterprise_id = None
        row.updated_by = operator_id
    request.received_amount = float(total_amount)
    request.issued_amount = float(total_amount)
    request.approving_amount = 0
    request.available_amount = 0
    request.requested_amount = float(total_amount)
    request.source_snapshot = {
        **(request.source_snapshot if isinstance(request.source_snapshot, dict) else {}),
        "itemCount": item_count,
        "repairLegacyInvoiceSplit": {
            "reason": "历史开票申请订单关系修复",
            "orderNos": order_nos,
        },
    }
    application.invoice_amount = float(total_amount)
    application.issued_amount = float(total_amount)
    application.source_snapshot = {
        **(application.source_snapshot if isinstance(application.source_snapshot, dict) else {}),
        "requestNo": request.request_no,
        "itemCount": item_count,
        "repairLegacyInvoiceSplit": {
            "reason": "历史开票申请订单关系修复",
            "orderNos": order_nos,
        },
    }
    db_rows = (application, request)
    for row in db_rows:
        row.updated_by = operator_id


def _ledger_info(ledger: FinanceFundLedger) -> dict[str, Any]:
    """Return a compact ledger result payload."""
    return {
        "id": ledger.id,
        "ledgerNo": ledger.ledger_no,
        "orderId": ledger.order_id,
        "sourceTable": ledger.source_table,
        "sourceId": ledger.source_id,
        "sourceNo": ledger.source_no,
        "confirmStatus": ledger.confirm_status,
        "matchStatus": ledger.match_status,
        "settledAmount": _money_text(ledger.settled_amount),
        "unsettledAmount": _money_text(ledger.unsettled_amount),
        "isDeleted": ledger.is_deleted,
    }


def _allocation_info(allocation: FinanceFundLedgerAllocation) -> dict[str, Any]:
    """Return a compact allocation result payload."""
    return {
        "id": allocation.id,
        "fundLedgerId": allocation.fund_ledger_id,
        "targetType": allocation.target_type,
        "targetId": allocation.target_id,
        "targetNo": allocation.target_no,
        "allocatedAmount": _money_text(allocation.allocated_amount),
        "isDeleted": allocation.is_deleted,
    }


def _find_conflicting_target_allocation(
    db: Session,
    allocation: FinanceFundLedgerAllocation,
    target_order: COrder,
) -> FinanceFundLedgerAllocation | None:
    """Return an active allocation that would conflict after retargeting."""
    return (
        db.query(FinanceFundLedgerAllocation)
        .filter(
            FinanceFundLedgerAllocation.id != allocation.id,
            FinanceFundLedgerAllocation.fund_ledger_id == allocation.fund_ledger_id,
            FinanceFundLedgerAllocation.target_type == "C_ORDER",
            FinanceFundLedgerAllocation.target_id == target_order.id,
            FinanceFundLedgerAllocation.allocation_source_type == allocation.allocation_source_type,
            FinanceFundLedgerAllocation.allocation_source_id == allocation.allocation_source_id,
            FinanceFundLedgerAllocation.is_deleted.is_(False),
        )
        .first()
    )


def rebind_ledger_to_order(
    *,
    ledger_id: int | None = None,
    ledger_no: str | None = None,
    from_order_id: int | None = None,
    from_order_no: str | None = None,
    to_order_id: int | None = None,
    to_order_no: str | None = None,
    operator_id: int = DEFAULT_OPERATOR_ID,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Move one legacy fund ledger and its order allocation to another C-order."""
    db = SessionLocal()
    try:
        ledger = _get_ledger(db, ledger_id=ledger_id, ledger_no=ledger_no)
        source_order = _get_order(db, order_id=from_order_id, order_no=from_order_no) if (from_order_id or from_order_no) else None
        if source_order is None:
            source_order = db.query(COrder).filter(COrder.id == ledger.order_id, COrder.is_deleted.is_(False)).first()
        target_order = _get_order(db, order_id=to_order_id, order_no=to_order_no)
        if source_order is None:
            raise ValueError("无法确定原订单，请通过 --from-order-id 或 --from-order-no 指定")
        if source_order.id == target_order.id:
            raise ValueError("原订单和目标订单不能相同")

        before_orders = [_order_snapshot(source_order), _order_snapshot(target_order)]
        allocations = (
            db.query(FinanceFundLedgerAllocation)
            .filter(
                FinanceFundLedgerAllocation.fund_ledger_id == ledger.id,
                FinanceFundLedgerAllocation.target_type == "C_ORDER",
                FinanceFundLedgerAllocation.target_id == source_order.id,
                FinanceFundLedgerAllocation.is_deleted.is_(False),
            )
            .all()
        )
        if not allocations:
            raise ValueError(f"流水【{ledger.ledger_no}】没有绑定到原订单【{source_order.order_no}】的有效核销记录")

        ledger.order_id = target_order.id
        if ledger.source_table == "c_orders" and ledger.source_id == source_order.id:
            ledger.source_id = target_order.id
            ledger.source_no = target_order.order_no if ledger.source_no == source_order.order_no else ledger.source_no
        if ledger.source_no == source_order.order_no:
            ledger.source_no = target_order.order_no
        if ledger.counterparty_type == "STUDENT":
            ledger.student_id = target_order.student_id
            ledger.customer_id = target_order.customer_id
            ledger.counterparty_name = target_order.customer_name
        ledger.raw_payload = _patch_snapshot_order_fields(ledger.raw_payload, source_order, target_order)
        ledger.owner_id = target_order.owner_id or ledger.owner_id
        ledger.updated_by = operator_id
        db.add(ledger)

        for allocation in allocations:
            conflicting = _find_conflicting_target_allocation(db, allocation, target_order)
            if conflicting is not None:
                conflicting.allocated_amount = float(_money(conflicting.allocated_amount) + _money(allocation.allocated_amount))
                conflicting.target_no = target_order.order_no
                conflicting.owner_id = target_order.owner_id or conflicting.owner_id
                conflicting.source_snapshot = _patch_snapshot_order_fields(conflicting.source_snapshot, source_order, target_order)
                conflicting.updated_by = operator_id
                allocation.is_deleted = True
                allocation.allocated_amount = 0
                allocation.updated_by = operator_id
                db.add(conflicting)
                db.add(allocation)
                continue
            allocation.target_id = target_order.id
            allocation.target_no = target_order.order_no
            allocation.owner_id = target_order.owner_id or allocation.owner_id
            allocation.source_snapshot = _patch_snapshot_order_fields(allocation.source_snapshot, source_order, target_order)
            allocation.updated_by = operator_id
            db.add(allocation)

        _sync_ledger_match_from_allocations(db, ledger, operator_id)
        _sync_order_payment_from_allocations(db, source_order, operator_id)
        _sync_order_payment_from_allocations(db, target_order, operator_id)
        db.flush()
        result = RepairResult(
            dry_run=dry_run,
            action="rebind-ledger",
            message=f"已将流水【{ledger.ledger_no}】从订单【{source_order.order_no}】重绑到订单【{target_order.order_no}】",
            ledgers=[_ledger_info(ledger)],
            allocations=[_allocation_info(item) for item in allocations],
            before_orders=before_orders,
            after_orders=[_order_snapshot(source_order), _order_snapshot(target_order)],
        )
        if dry_run:
            db.rollback()
        else:
            db.commit()
        return _result_to_dict(result)
    finally:
        db.close()


def mark_order_refunded(
    *,
    order_id: int | None = None,
    order_no: str | None = None,
    refund_amount: str | None = None,
    release_allocations: bool = True,
    operator_id: int = DEFAULT_OPERATOR_ID,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Mark one C-order as fully refunded and optionally release matched ledgers."""
    db = SessionLocal()
    try:
        order = _get_order(db, order_id=order_id, order_no=order_no)
        before_orders = [_order_snapshot(order)]
        amount = _money(refund_amount) if refund_amount is not None else max(_money(order.paid_amount), _money(order.amount))
        affected_ledger_ids = {
            item[0]
            for item in db.query(FinanceFundLedgerAllocation.fund_ledger_id)
            .filter(
                FinanceFundLedgerAllocation.target_type == "C_ORDER",
                FinanceFundLedgerAllocation.target_id == order.id,
            )
            .all()
        }
        if order.fund_ledger_id:
            affected_ledger_ids.add(order.fund_ledger_id)
        released = Decimal("0.00")
        if release_allocations:
            released = release_order_fund_ledger_allocations_after_refund(db, order, amount, operator_id)
        order.refunded_amount = float(amount)
        order.payment_status = "REFUNDED"
        order.status = "REFUNDED"
        order.refund_status = "REFUNDED"
        order.order_effect_status = "INVALID"
        order.order_effect_reason = "REFUND_STUDENT"
        order.unpaid_amount = 0
        order.receivable_amount = 0
        order.updated_by = operator_id
        db.add(order)
        ledgers = (
            db.query(FinanceFundLedger)
            .filter(
                or_(FinanceFundLedger.order_id == order.id, FinanceFundLedger.id.in_(affected_ledger_ids)),
                FinanceFundLedger.is_deleted.is_(False),
            )
            .order_by(FinanceFundLedger.id.asc())
            .all()
        )
        allocations = (
            db.query(FinanceFundLedgerAllocation)
            .filter(FinanceFundLedgerAllocation.target_type == "C_ORDER", FinanceFundLedgerAllocation.target_id == order.id)
            .order_by(FinanceFundLedgerAllocation.id.asc())
            .all()
        )
        db.flush()
        result = RepairResult(
            dry_run=dry_run,
            action="mark-refunded",
            message=f"已将订单【{order.order_no}】修正为已退款订单，释放核销金额 {released:.2f}",
            ledgers=[_ledger_info(item) for item in ledgers],
            allocations=[_allocation_info(item) for item in allocations],
            before_orders=before_orders,
            after_orders=[_order_snapshot(order)],
        )
        if dry_run:
            db.rollback()
        else:
            db.commit()
        return _result_to_dict(result)
    finally:
        db.close()


def delete_ledger(
    *,
    ledger_id: int | None = None,
    ledger_no: str | None = None,
    operator_id: int = DEFAULT_OPERATOR_ID,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Soft-delete one income ledger and its linked allocations."""
    db = SessionLocal()
    try:
        ledger = _get_ledger(db, ledger_id=ledger_id, ledger_no=ledger_no)
        if ledger.is_deleted:
            raise ValueError(f"流水【{ledger.ledger_no}】已经删除，无需重复处理")

        before_orders: list[OrderSnapshot] = []
        affected_orders: dict[int, COrder] = {}

        if ledger.order_id:
            direct_order = db.query(COrder).filter(COrder.id == ledger.order_id, COrder.is_deleted.is_(False)).first()
            if direct_order is not None:
                affected_orders[direct_order.id] = direct_order
                before_orders.append(_order_snapshot(direct_order))

        allocations = (
            db.query(FinanceFundLedgerAllocation)
            .filter(
                FinanceFundLedgerAllocation.fund_ledger_id == ledger.id,
                FinanceFundLedgerAllocation.is_deleted.is_(False),
            )
            .order_by(FinanceFundLedgerAllocation.id.asc())
            .all()
        )
        for allocation in allocations:
            if allocation.target_type != "C_ORDER":
                continue
            order = db.query(COrder).filter(COrder.id == allocation.target_id, COrder.is_deleted.is_(False)).first()
            if order is not None and order.id not in affected_orders:
                affected_orders[order.id] = order
                before_orders.append(_order_snapshot(order))

        if ledger.order_id and ledger.order_id in affected_orders:
            _clear_order_direct_ledger(affected_orders[ledger.order_id], ledger.id, operator_id)

        for allocation in allocations:
            allocation.is_deleted = True
            allocation.allocated_amount = 0
            allocation.updated_by = operator_id
            db.add(allocation)

        ledger.is_deleted = True
        ledger.confirm_status = "VOIDED"
        ledger.match_status = "UNMATCHED"
        ledger.settled_amount = 0
        ledger.unsettled_amount = 0
        ledger.updated_by = operator_id
        db.add(ledger)

        for order in affected_orders.values():
            _sync_order_payment_from_allocations(db, order, operator_id)

        db.flush()
        result = RepairResult(
            dry_run=dry_run,
            action="delete-ledger",
            message=f"已删除流水【{ledger.ledger_no}】及其核销记录",
            ledgers=[_ledger_info(ledger)],
            allocations=[_allocation_info(item) for item in allocations],
            before_orders=before_orders,
            after_orders=[_order_snapshot(order) for order in affected_orders.values()],
        )
        if dry_run:
            db.rollback()
        else:
            db.commit()
        return _result_to_dict(result)
    finally:
        db.close()


def sync_order_revenue_amount(
    *,
    order_id: int | None = None,
    order_no: str | None = None,
    operator_id: int = DEFAULT_OPERATOR_ID,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Recalculate one order's revenue amount from its active income ledgers."""
    db = SessionLocal()
    try:
        order = _get_order(db, order_id=order_id, order_no=order_no)
        before_orders = [_order_snapshot(order)]
        _sync_order_revenue_amount_from_income_ledgers(db, order, operator_id)
        db.flush()
        result = RepairResult(
            dry_run=dry_run,
            action="sync-revenue-amount",
            message=f"已按收入流水重算订单【{order.order_no}】成交金额",
            ledgers=[],
            allocations=[],
            before_orders=before_orders,
            after_orders=[_order_snapshot(order)],
        )
        if dry_run:
            db.rollback()
        else:
            db.commit()
        return _result_to_dict(result)
    finally:
        db.close()


def split_invoice_application_orders(
    *,
    application_id: int | None = None,
    application_no: str | None = None,
    order_nos: str | None = None,
    order_ids: str | None = None,
    operator_id: int = DEFAULT_OPERATOR_ID,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Rebuild one issued legacy invoice application as a unified batch invoice for multiple orders."""
    db = SessionLocal()
    try:
        application = _get_invoice_application(db, application_id=application_id, application_no=application_no)
        request = (
            db.query(FinanceInvoiceApprovalRequest)
            .filter(
                FinanceInvoiceApprovalRequest.id == application.request_id,
                FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            )
            .first()
        )
        if request is None:
            raise ValueError(f"开票申请【{application.application_no}】未找到对应的开票审批申请")
        if _money(application.red_flushed_amount) > Decimal("0.00"):
            raise ValueError("该开票申请已有红冲金额，不能使用本脚本直接拆分订单关系")

        parsed_order_ids = [int(item) for item in _parse_csv_values(order_ids)]
        parsed_order_nos = _parse_csv_values(order_nos)
        if parsed_order_ids and parsed_order_nos:
            raise ValueError("--order-ids 和 --order-nos 只能传一种")
        if not parsed_order_ids and not parsed_order_nos:
            raise ValueError("必须通过 --order-nos 或 --order-ids 指定要绑定的订单")
        if len(parsed_order_ids or parsed_order_nos) < 2:
            raise ValueError("拆分开票申请至少需要两个订单")

        orders: list[COrder] = []
        if parsed_order_ids:
            seen_ids: set[int] = set()
            for order_id in parsed_order_ids:
                if order_id in seen_ids:
                    raise ValueError(f"订单 ID 重复：{order_id}")
                seen_ids.add(order_id)
                orders.append(_get_order(db, order_id=order_id))
        else:
            seen_nos: set[str] = set()
            for order_no in parsed_order_nos:
                if order_no in seen_nos:
                    raise ValueError(f"订单号重复：{order_no}")
                seen_nos.add(order_no)
                orders.append(_get_order(db, order_no=order_no))

        total_order_amount = sum((_money(order.amount) for order in orders), Decimal("0.00"))
        application_amount = _money(application.invoice_amount)
        request_amount = _money(request.requested_amount)
        if total_order_amount != application_amount:
            raise ValueError(
                f"订单成交金额合计 {total_order_amount:.2f} 与开票申请金额 {application_amount:.2f} 不一致，已停止"
            )
        if request_amount != application_amount:
            raise ValueError(
                f"审批申请金额 {request_amount:.2f} 与开票申请金额 {application_amount:.2f} 不一致，已停止"
            )

        old_application_items = _active_invoice_application_items(db, application.id)
        old_request_items = _active_invoice_request_items(db, request.id)
        if any(_money(item.red_flushed_amount) > Decimal("0.00") for item in old_application_items):
            raise ValueError("旧开票明细存在红冲金额，不能使用本脚本直接拆分订单关系")

        before_orders = [_order_snapshot(order) for order in orders]
        before_invoice = _invoice_relationship_info(application, request, old_application_items, old_request_items)
        invoice_info = _invoice_info_from_items(old_request_items, old_application_items)
        source_no = f"成交订单{len({order.id for order in orders})}单{len(orders)}笔"
        has_red_flushed_by_order = {order.id: _order_has_red_flushed_invoice(db, order.id) for order in orders}

        for item in old_application_items:
            item.is_deleted = True
            item.updated_by = operator_id
            db.add(item)
        for item in old_request_items:
            item.is_deleted = True
            item.updated_by = operator_id
            db.add(item)

        _prepare_invoice_header_for_batch(
            application,
            request,
            source_no=source_no,
            order_nos=[order.order_no for order in orders],
            item_count=len(orders),
            total_amount=application_amount,
            operator_id=operator_id,
        )
        request.application_id = application.id

        new_request_items: list[FinanceInvoiceApprovalRequestItem] = []
        new_application_items: list[FinanceInvoiceApplicationItem] = []
        for order in orders:
            amount = _money(order.amount)
            snapshot = _order_invoice_source_snapshot(
                order,
                amount=amount,
                invoice_info=invoice_info,
                application_no=application.application_no,
            )
            request_item = FinanceInvoiceApprovalRequestItem(
                request_id=request.id,
                item_type="ORDER",
                source_table="c_orders",
                source_id=order.id,
                source_no=order.order_no,
                order_id=order.id,
                order_no=order.order_no,
                student_id=order.student_id,
                student_name_snapshot=order.customer_name,
                phone_snapshot=order.phone,
                customer_id=order.customer_id,
                customer_name_snapshot=order.customer_name,
                product_id=order.product_id,
                product_name_snapshot=order.product_name,
                received_amount=float(amount),
                issued_amount=float(amount),
                approving_amount=0,
                available_amount=0,
                requested_amount=float(amount),
                source_snapshot=snapshot,
                created_by=operator_id,
                updated_by=operator_id,
            )
            db.add(request_item)
            if not dry_run:
                db.flush()
            application_item = FinanceInvoiceApplicationItem(
                application_id=application.id,
                request_item_id=request_item.id,
                item_type=request_item.item_type,
                source_table=request_item.source_table,
                source_id=request_item.source_id,
                source_no=request_item.source_no,
                order_id=request_item.order_id,
                order_no=request_item.order_no,
                student_id=request_item.student_id,
                student_name_snapshot=request_item.student_name_snapshot,
                phone_snapshot=request_item.phone_snapshot,
                customer_id=request_item.customer_id,
                customer_name_snapshot=request_item.customer_name_snapshot,
                product_id=request_item.product_id,
                product_name_snapshot=request_item.product_name_snapshot,
                invoice_amount=float(amount),
                issued_amount=float(amount),
                red_flushed_amount=0,
                source_snapshot=snapshot,
                created_by=operator_id,
                updated_by=operator_id,
            )
            db.add(application_item)
            new_request_items.append(request_item)
            new_application_items.append(application_item)

        if not dry_run:
            db.flush()
            for order in orders:
                _sync_order_invoice_status(db, order, operator_id)
            db.flush()
        else:
            for order in orders:
                order.invoice_status = _invoice_status_from_totals(
                order,
                issued=_money(order.amount),
                approving=Decimal("0.00"),
                    has_red_flushed=has_red_flushed_by_order[order.id],
                )
        after_invoice = _invoice_relationship_info(application, request, new_application_items, new_request_items)
        result = {
            "dry_run": dry_run,
            "action": "split-invoice-application-orders",
            "message": (
                f"已将开票申请【{application.application_no}】修正为批量统一开票，"
                f"绑定订单：{', '.join(order.order_no for order in orders)}"
            ),
            "before_orders": [asdict(item) for item in before_orders],
            "after_orders": [asdict(_order_snapshot(order)) for order in orders],
            "before_invoice": before_invoice,
            "after_invoice": after_invoice,
            "soft_deleted_application_items": [_invoice_application_item_info(item) for item in old_application_items],
            "soft_deleted_request_items": [_invoice_request_item_info(item) for item in old_request_items],
        }
        if dry_run:
            db.rollback()
            result["message"] = f"[DRY-RUN 未写库] {result['message']}；确认无误后请追加 --execute 再执行。"
        else:
            db.commit()
            result["message"] = f"[已写库] {result['message']}"
        return result
    finally:
        db.close()


def delete_invoice_application(
    *,
    application_id: int | None = None,
    application_no: str | None = None,
    operator_id: int = DEFAULT_OPERATOR_ID,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Soft-delete one invoice application and recalculate affected order invoice status."""
    db = SessionLocal()
    try:
        application = _get_invoice_application(db, application_id=application_id, application_no=application_no)
        request = (
            db.query(FinanceInvoiceApprovalRequest)
            .filter(FinanceInvoiceApprovalRequest.id == application.request_id, FinanceInvoiceApprovalRequest.is_deleted.is_(False))
            .first()
        )
        application_items = _active_invoice_application_items(db, application.id)
        request_items = _active_invoice_request_items(db, request.id) if request is not None else []
        if _money(application.red_flushed_amount) > Decimal("0.00"):
            raise ValueError("该开票申请已有红冲金额，不能使用本脚本删除")
        if any(_money(item.red_flushed_amount) > Decimal("0.00") for item in application_items):
            raise ValueError("该开票申请明细已有红冲金额，不能使用本脚本删除")

        affected_orders = _affected_orders_for_invoice_items(db, application_items)
        before_orders = [_order_snapshot(order) for order in affected_orders]
        before_invoice = _invoice_relationship_info(application, request, application_items, request_items)
        invoice_totals_by_order = {
            order.id: {
                "issued": _sum_invoice_item_amount(db, order_id=order.id),
                "approving": _sum_invoice_request_amount(db, order_id=order.id),
                "hasRedFlushed": _order_has_red_flushed_invoice(db, order.id),
            }
            for order in affected_orders
        }
        deleting_issued_by_order = {
            order.id: sum(
                _money(item.invoice_amount) - _money(item.red_flushed_amount)
                for item in application_items
                if item.order_id == order.id
            )
            for order in affected_orders
        }
        deleting_approving_by_order = {
            order.id: sum(_money(item.requested_amount) for item in request_items if item.order_id == order.id)
            for order in affected_orders
        }

        for item in application_items:
            item.is_deleted = True
            item.updated_by = operator_id
            db.add(item)
        for item in request_items:
            item.is_deleted = True
            item.updated_by = operator_id
            db.add(item)
        application.is_deleted = True
        application.updated_by = operator_id
        if request is not None:
            request.is_deleted = True
            request.updated_by = operator_id
            db.add(request)
        db.add(application)

        if not dry_run:
            db.flush()
            for order in affected_orders:
                _sync_order_invoice_status(db, order, operator_id)
            db.flush()
        else:
            for order in affected_orders:
                totals = invoice_totals_by_order[order.id]
                issued = totals["issued"] - deleting_issued_by_order[order.id]
                approving = totals["approving"] - deleting_approving_by_order[order.id]
                order.invoice_status = _invoice_status_from_totals(
                    order,
                    issued=max(issued, Decimal("0.00")),
                    approving=max(approving, Decimal("0.00")),
                    has_red_flushed=bool(totals["hasRedFlushed"]),
                )

        after_invoice = _invoice_relationship_info(application, request, application_items, request_items)
        result = {
            "dry_run": dry_run,
            "action": "delete-invoice-application",
            "message": f"已软删除开票申请【{application.application_no}】及其明细",
            "before_orders": [asdict(item) for item in before_orders],
            "after_orders": [asdict(_order_snapshot(order)) for order in affected_orders],
            "before_invoice": before_invoice,
            "after_invoice": after_invoice,
        }
        if dry_run:
            db.rollback()
            result["message"] = f"[DRY-RUN 未写库] {result['message']}；确认无误后请追加 --execute 再执行。"
        else:
            db.commit()
            result["message"] = f"[已写库] {result['message']}"
        return result
    finally:
        db.close()


def cancel_invoice_red_flush(
    *,
    application_id: int | None = None,
    application_no: str | None = None,
    operator_id: int = DEFAULT_OPERATOR_ID,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Cancel local red-flush state and restore one invoice application as an issued blue invoice."""
    db = SessionLocal()
    try:
        application = _get_invoice_application(db, application_id=application_id, application_no=application_no)
        application_items = _active_invoice_application_items(db, application.id)
        if _money(application.red_flushed_amount) <= Decimal("0.00") and not any(
            _money(item.red_flushed_amount) > Decimal("0.00") for item in application_items
        ):
            raise ValueError(f"开票申请【{application.application_no}】没有红冲金额，无需取消红冲")

        request = (
            db.query(FinanceInvoiceApprovalRequest)
            .filter(FinanceInvoiceApprovalRequest.id == application.request_id, FinanceInvoiceApprovalRequest.is_deleted.is_(False))
            .first()
        )
        request_items = _active_invoice_request_items(db, request.id) if request is not None else []
        adjustments = (
            db.query(FinanceInvoiceAdjustmentRecord)
            .filter(
                FinanceInvoiceAdjustmentRecord.application_id == application.id,
                FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
                FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
            )
            .order_by(FinanceInvoiceAdjustmentRecord.id.asc())
            .all()
        )
        adjustment_ids = [row.id for row in adjustments]
        red_applications = (
            db.query(FinanceInvoiceApplication)
            .filter(
                FinanceInvoiceApplication.source_table == "finance_invoice_adjustment_records",
                FinanceInvoiceApplication.source_id.in_(adjustment_ids or [-1]),
                FinanceInvoiceApplication.is_deleted.is_(False),
            )
            .order_by(FinanceInvoiceApplication.id.asc())
            .all()
        )
        red_application_items = (
            db.query(FinanceInvoiceApplicationItem)
            .filter(
                FinanceInvoiceApplicationItem.application_id.in_([row.id for row in red_applications] or [-1]),
                FinanceInvoiceApplicationItem.is_deleted.is_(False),
            )
            .order_by(FinanceInvoiceApplicationItem.id.asc())
            .all()
        )
        external_records = (
            db.query(FinanceInvoiceExternalRecord)
            .filter(
                or_(
                    FinanceInvoiceExternalRecord.application_id == application.id,
                    FinanceInvoiceExternalRecord.application_id.in_([row.id for row in red_applications] or [-1]),
                    FinanceInvoiceExternalRecord.adjustment_id.in_(adjustment_ids or [-1]),
                )
            )
            .order_by(FinanceInvoiceExternalRecord.id.asc())
            .all()
        )

        affected_orders = _affected_orders_for_invoice_items(db, application_items)
        before_orders = [_order_snapshot(order) for order in affected_orders]
        before_invoice = _invoice_relationship_info(application, request, application_items, request_items)
        before_red_applications = [
            _invoice_relationship_info(row, None, [item for item in red_application_items if item.application_id == row.id], [])
            for row in red_applications
        ]
        invoice_totals_by_order = {
            order.id: {
                "issued": _sum_invoice_item_amount(db, order_id=order.id),
                "approving": _sum_invoice_request_amount(db, order_id=order.id),
            }
            for order in affected_orders
        }
        cancel_red_amount_by_order = {
            order.id: sum(_money(item.red_flushed_amount) for item in application_items if item.order_id == order.id)
            for order in affected_orders
        }

        for item in application_items:
            item.red_flushed_amount = 0
            item.updated_by = operator_id
            db.add(item)
        application.status = "ISSUED"
        application.red_flushed_amount = 0
        application.red_flush_status = None
        application.red_flush_reason = None
        application.red_flush_invoice_no = None
        application.red_flush_files = None
        application.red_flushed_at = None
        application.red_flushed_by = None
        application.red_confirm_uuid = None
        application.red_info_no = None
        application.red_issue_reason = None
        application.updated_by = operator_id
        db.add(application)

        for adjustment in adjustments:
            adjustment.is_deleted = True
            adjustment.updated_by = operator_id
            db.add(adjustment)
        for red_item in red_application_items:
            red_item.is_deleted = True
            red_item.updated_by = operator_id
            db.add(red_item)
        for red_application in red_applications:
            red_application.is_deleted = True
            red_application.updated_by = operator_id
            db.add(red_application)
        for record in external_records:
            record.status = "CANCELED"
            record.remark = "历史数据修复：取消本地红冲状态，保留外部调用记录"
            record.updated_by = operator_id
            db.add(record)

        if not dry_run:
            db.flush()
            for order in affected_orders:
                _sync_order_invoice_status(db, order, operator_id)
            db.flush()
        else:
            for order in affected_orders:
                totals = invoice_totals_by_order[order.id]
                issued = totals["issued"] + cancel_red_amount_by_order[order.id]
                approving = totals["approving"]
                order.invoice_status = _invoice_status_from_totals(
                    order,
                    issued=issued,
                    approving=approving,
                    has_red_flushed=False,
                )

        after_invoice = _invoice_relationship_info(application, request, application_items, request_items)
        result = {
            "dry_run": dry_run,
            "action": "cancel-red-flush",
            "message": f"已取消开票申请【{application.application_no}】的本地红冲状态，恢复为蓝票",
            "before_orders": [asdict(item) for item in before_orders],
            "after_orders": [asdict(_order_snapshot(order)) for order in affected_orders],
            "before_invoice": before_invoice,
            "after_invoice": after_invoice,
            "red_applications": before_red_applications,
            "red_adjustments": [_invoice_adjustment_info(row) for row in adjustments],
            "external_records": [_invoice_external_record_info(row) for row in external_records],
        }
        if dry_run:
            db.rollback()
            result["message"] = f"[DRY-RUN 未写库] {result['message']}；确认无误后请追加 --execute 再执行。"
        else:
            db.commit()
            result["message"] = f"[已写库] {result['message']}"
        return result
    finally:
        db.close()


def add_issued_invoice_application(
    *,
    order_id: int | None = None,
    order_no: str | None = None,
    invoice_amount: str,
    invoice_no: str | None = None,
    invoice_code: str | None = None,
    invoice_title: str | None = None,
    invoice_type: str = DEFAULT_LEGACY_INVOICE_TYPE,
    title_type: str = DEFAULT_LEGACY_TITLE_TYPE,
    issued_at: str | None = None,
    application_no: str | None = None,
    request_no: str | None = None,
    allow_over_invoice: bool = False,
    operator_id: int = DEFAULT_OPERATOR_ID,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Create one issued legacy invoice application for an order with a caller-provided amount."""
    db = SessionLocal()
    try:
        order = _get_order(db, order_id=order_id, order_no=order_no)
        amount = _money(invoice_amount)
        if amount <= Decimal("0.00"):
            raise ValueError("开票金额必须大于 0")
        normalized_invoice_type = (invoice_type or DEFAULT_LEGACY_INVOICE_TYPE).upper()
        if normalized_invoice_type not in {"NORMAL", "SPECIAL"}:
            raise ValueError("--invoice-type 只支持 NORMAL 或 SPECIAL")
        normalized_title_type = (title_type or DEFAULT_LEGACY_TITLE_TYPE).upper()
        if normalized_title_type not in {"PERSONAL", "ENTERPRISE"}:
            raise ValueError("--title-type 只支持 PERSONAL 或 ENTERPRISE")

        issued_total = _sum_invoice_item_amount(db, order_id=order.id)
        approving_total = _sum_invoice_request_amount(db, order_id=order.id)
        base_amount = _money(order.amount if order.payment_status == "UNPAID" else order.paid_amount)
        if not allow_over_invoice and issued_total + approving_total + amount > base_amount:
            raise ValueError(
                "补开票金额会超过订单可开票金额："
                f"订单基数 {base_amount:.2f}，已开票 {issued_total:.2f}，审批中 {approving_total:.2f}，本次 {amount:.2f}"
            )

        before_orders = [_order_snapshot(order)]
        subject_snapshot = _invoice_subject_snapshot(_default_invoice_subject(db))
        has_red_flushed = _order_has_red_flushed_invoice(db, order.id)
        actual_request_no = request_no or _generate_biz_no(db, FinanceInvoiceApprovalRequest, "request_no", "KPSQ")
        actual_application_no = application_no or _generate_biz_no(db, FinanceInvoiceApplication, "application_no", "KP")
        actual_invoice_title = invoice_title or order.customer_name or DEFAULT_LEGACY_INVOICE_TITLE
        parsed_issued_at = datetime.fromisoformat(issued_at) if issued_at else datetime.now(timezone.utc).astimezone()
        source_snapshot = _order_invoice_source_snapshot(
            order,
            amount=amount,
            invoice_info={
                "invoiceTitle": actual_invoice_title,
                "invoiceType": normalized_invoice_type,
                "titleType": normalized_title_type,
            },
            application_no=actual_application_no,
        )

        request = FinanceInvoiceApprovalRequest(
            request_no=actual_request_no,
            application_mode="SINGLE",
            batch_invoice_mode=None,
            source_type="C_ORDER",
            source_table="c_orders",
            source_id=order.id,
            source_no=order.order_no,
            order_id=order.id,
            customer_id=order.customer_id,
            student_id=order.student_id,
            invoice_title=actual_invoice_title,
            title_type=normalized_title_type,
            invoice_type=normalized_invoice_type,
            buyer_mobile=order.phone,
            buyer_phone=order.phone,
            received_amount=float(amount),
            issued_amount=float(amount),
            approving_amount=0,
            available_amount=0,
            requested_amount=float(amount),
            advance_invoice=False,
            advance_amount=0,
            approval_status="CONVERTED",
            applicant_id=operator_id,
            applied_at=parsed_issued_at,
            approved_at=parsed_issued_at,
            converted_at=parsed_issued_at,
            owner_id=order.owner_id,
            source_snapshot={
                "tax": source_snapshot.get("invoiceInfo"),
                "itemCount": 1,
                "repairLegacyInvoiceAdd": "历史订单补已开票申请",
            },
            created_by=operator_id,
            updated_by=operator_id,
            remark="历史订单补已开票申请",
        )
        _apply_invoice_subject_fields(request, subject_snapshot)
        db.add(request)
        if not dry_run:
            db.flush()

        request_item = FinanceInvoiceApprovalRequestItem(
            request_id=request.id,
            item_type="ORDER",
            source_table="c_orders",
            source_id=order.id,
            source_no=order.order_no,
            order_id=order.id,
            order_no=order.order_no,
            student_id=order.student_id,
            student_name_snapshot=order.customer_name,
            phone_snapshot=order.phone,
            customer_id=order.customer_id,
            customer_name_snapshot=order.customer_name,
            product_id=order.product_id,
            product_name_snapshot=order.product_name,
            received_amount=float(amount),
            issued_amount=float(amount),
            approving_amount=0,
            available_amount=0,
            requested_amount=float(amount),
            source_snapshot=source_snapshot,
            created_by=operator_id,
            updated_by=operator_id,
            remark="历史订单补已开票申请",
        )
        db.add(request_item)
        if not dry_run:
            db.flush()

        application = FinanceInvoiceApplication(
            application_no=actual_application_no,
            request_id=request.id,
            application_mode=request.application_mode,
            batch_invoice_mode=request.batch_invoice_mode,
            source_type=request.source_type,
            source_table=request.source_table,
            source_id=request.source_id,
            source_no=request.source_no,
            order_id=order.id,
            customer_id=order.customer_id,
            student_id=order.student_id,
            invoice_title=actual_invoice_title,
            title_type=normalized_title_type,
            invoice_type=normalized_invoice_type,
            buyer_mobile=order.phone,
            buyer_phone=order.phone,
            invoice_amount=float(amount),
            issued_amount=float(amount),
            status="ISSUED",
            invoice_no=invoice_no,
            invoice_code=invoice_code,
            issued_at=parsed_issued_at,
            issuer_id=operator_id,
            external_status="SUCCESS",
            pdf_status="NOT_REQUESTED",
            student_mobile_snapshot=order.phone,
            red_flushed_amount=0,
            owner_id=order.owner_id,
            source_snapshot={
                "requestNo": actual_request_no,
                "itemCount": 1,
                "repairLegacyInvoiceAdd": "历史订单补已开票申请",
            },
            created_by=operator_id,
            updated_by=operator_id,
            remark="历史订单补已开票申请",
        )
        _apply_invoice_subject_fields(application, subject_snapshot)
        db.add(application)
        if not dry_run:
            db.flush()
        request.application_id = application.id

        application_item = FinanceInvoiceApplicationItem(
            application_id=application.id,
            request_item_id=request_item.id,
            item_type=request_item.item_type,
            source_table=request_item.source_table,
            source_id=request_item.source_id,
            source_no=request_item.source_no,
            order_id=order.id,
            order_no=order.order_no,
            student_id=order.student_id,
            student_name_snapshot=order.customer_name,
            phone_snapshot=order.phone,
            customer_id=order.customer_id,
            customer_name_snapshot=order.customer_name,
            product_id=order.product_id,
            product_name_snapshot=order.product_name,
            invoice_amount=float(amount),
            issued_amount=float(amount),
            red_flushed_amount=0,
            source_snapshot=source_snapshot,
            created_by=operator_id,
            updated_by=operator_id,
            remark="历史订单补已开票申请",
        )
        db.add(application_item)

        if not dry_run:
            db.flush()
            _sync_order_invoice_status(db, order, operator_id)
            db.flush()
        else:
            order.invoice_status = _invoice_status_from_totals(
                order,
                issued=issued_total + amount,
                approving=approving_total,
                has_red_flushed=has_red_flushed,
            )

        after_invoice = _invoice_relationship_info(application, request, [application_item], [request_item])
        result = {
            "dry_run": dry_run,
            "action": "add-issued-invoice-application",
            "message": f"已给订单【{order.order_no}】补已开票申请【{actual_application_no}】，金额 {amount:.2f}",
            "before_orders": [asdict(item) for item in before_orders],
            "after_orders": [asdict(_order_snapshot(order))],
            "after_invoice": after_invoice,
        }
        if dry_run:
            db.rollback()
            result["message"] = f"[DRY-RUN 未写库] {result['message']}；确认无误后请追加 --execute 再执行。"
        else:
            db.commit()
            result["message"] = f"[已写库] {result['message']}"
        return result
    finally:
        db.close()


def _result_to_dict(result: RepairResult) -> dict[str, Any]:
    """Convert a repair dataclass result to JSON-ready dict."""
    payload = asdict(result)
    payload["before_orders"] = [asdict(item) for item in result.before_orders]
    payload["after_orders"] = [asdict(item) for item in result.after_orders]
    if result.dry_run:
        payload["message"] = f"[DRY-RUN 未写库] {result.message}；确认无误后请追加 --execute 再执行。"
    else:
        payload["message"] = f"[已写库] {result.message}"
    return payload


def _parse_args() -> argparse.Namespace:
    """Parse command line arguments for legacy fund ledger repair."""
    parser = argparse.ArgumentParser(description="Repair legacy fund ledger order bindings and refund status")
    subparsers = parser.add_subparsers(dest="action", required=True)

    rebind = subparsers.add_parser("rebind-ledger", help="Move one fund ledger allocation to another C-order")
    rebind.add_argument("--ledger-id", type=int, help="Fund ledger ID")
    rebind.add_argument("--ledger-no", help="Fund ledger number")
    rebind.add_argument("--from-order-id", type=int, help="Original order ID")
    rebind.add_argument("--from-order-no", help="Original order number")
    rebind.add_argument("--to-order-id", type=int, help="Target order ID")
    rebind.add_argument("--to-order-no", help="Target order number")
    rebind.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="Operator user ID")
    rebind.add_argument("--execute", action="store_true", help="Commit changes; omitted means dry-run")

    refunded = subparsers.add_parser("mark-refunded", help="Mark one C-order as refunded")
    refunded.add_argument("--order-id", type=int, help="Order ID")
    refunded.add_argument("--order-no", help="Order number")
    refunded.add_argument("--refund-amount", help="Refund amount; defaults to max(order.paid_amount, order.amount)")
    refunded.add_argument("--keep-allocations", action="store_true", help="Do not release fund ledger allocations")
    refunded.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="Operator user ID")
    refunded.add_argument("--execute", action="store_true", help="Commit changes; omitted means dry-run")

    deleted = subparsers.add_parser("delete-ledger", help="Soft-delete one fund ledger and its allocations")
    deleted.add_argument("--ledger-id", type=int, help="Fund ledger ID")
    deleted.add_argument("--ledger-no", help="Fund ledger number")
    deleted.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="Operator user ID")
    deleted.add_argument("--execute", action="store_true", help="Commit changes; omitted means dry-run")

    revenue = subparsers.add_parser("sync-revenue-amount", help="Rebuild one order's revenue amount from income ledgers")
    revenue.add_argument("--order-id", type=int, help="Order ID")
    revenue.add_argument("--order-no", help="Order number")
    revenue.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="Operator user ID")
    revenue.add_argument("--execute", action="store_true", help="Commit changes; omitted means dry-run")

    split_invoice = subparsers.add_parser(
        "split-invoice-application-orders",
        help="Rebuild one issued legacy invoice application as a unified batch invoice for multiple orders",
    )
    split_invoice.add_argument("--application-id", type=int, help="Invoice application ID")
    split_invoice.add_argument("--application-no", help="Invoice application number")
    split_invoice.add_argument("--order-ids", help="Comma-separated target order IDs")
    split_invoice.add_argument("--order-nos", help="Comma-separated target order numbers")
    split_invoice.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="Operator user ID")
    split_invoice.add_argument("--execute", action="store_true", help="Commit changes; omitted means dry-run")

    delete_invoice = subparsers.add_parser("delete-invoice-application", help="Soft-delete one invoice application")
    delete_invoice.add_argument("--application-id", type=int, help="Invoice application ID")
    delete_invoice.add_argument("--application-no", help="Invoice application number")
    delete_invoice.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="Operator user ID")
    delete_invoice.add_argument("--execute", action="store_true", help="Commit changes; omitted means dry-run")

    cancel_red_flush = subparsers.add_parser("cancel-red-flush", help="Cancel local red-flush state and restore the invoice as issued")
    cancel_red_flush.add_argument("--application-id", type=int, help="Invoice application ID")
    cancel_red_flush.add_argument("--application-no", help="Invoice application number")
    cancel_red_flush.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="Operator user ID")
    cancel_red_flush.add_argument("--execute", action="store_true", help="Commit changes; omitted means dry-run")

    add_invoice = subparsers.add_parser("add-issued-invoice-application", help="Create one issued legacy invoice application for an order")
    add_invoice.add_argument("--order-id", type=int, help="Order ID")
    add_invoice.add_argument("--order-no", help="Order number")
    add_invoice.add_argument("--invoice-amount", required=True, help="Invoice amount")
    add_invoice.add_argument("--invoice-no", help="Invoice number")
    add_invoice.add_argument("--invoice-code", help="Invoice code")
    add_invoice.add_argument("--invoice-title", help="Invoice title; defaults to order customer name")
    add_invoice.add_argument("--invoice-type", default=DEFAULT_LEGACY_INVOICE_TYPE, help="NORMAL or SPECIAL")
    add_invoice.add_argument("--title-type", default=DEFAULT_LEGACY_TITLE_TYPE, help="PERSONAL or ENTERPRISE")
    add_invoice.add_argument("--issued-at", help="Issued datetime, for example 2026-07-10T10:30:00+08:00")
    add_invoice.add_argument("--application-no", help="Custom invoice application number")
    add_invoice.add_argument("--request-no", help="Custom invoice request number")
    add_invoice.add_argument("--allow-over-invoice", action="store_true", help="Allow invoice amount to exceed current available amount")
    add_invoice.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="Operator user ID")
    add_invoice.add_argument("--execute", action="store_true", help="Commit changes; omitted means dry-run")
    return parser.parse_args()


def main() -> None:
    """Run one legacy fund ledger repair action."""
    args = _parse_args()
    if args.action == "rebind-ledger":
        result = rebind_ledger_to_order(
            ledger_id=args.ledger_id,
            ledger_no=args.ledger_no,
            from_order_id=args.from_order_id,
            from_order_no=args.from_order_no,
            to_order_id=args.to_order_id,
            to_order_no=args.to_order_no,
            operator_id=args.operator_id,
            dry_run=not args.execute,
        )
    elif args.action == "mark-refunded":
        result = mark_order_refunded(
            order_id=args.order_id,
            order_no=args.order_no,
            refund_amount=args.refund_amount,
            release_allocations=not args.keep_allocations,
            operator_id=args.operator_id,
            dry_run=not args.execute,
        )
    elif args.action == "delete-ledger":
        result = delete_ledger(
            ledger_id=args.ledger_id,
            ledger_no=args.ledger_no,
            operator_id=args.operator_id,
            dry_run=not args.execute,
        )
    elif args.action == "sync-revenue-amount":
        result = sync_order_revenue_amount(
            order_id=args.order_id,
            order_no=args.order_no,
            operator_id=args.operator_id,
            dry_run=not args.execute,
        )
    elif args.action == "split-invoice-application-orders":
        result = split_invoice_application_orders(
            application_id=args.application_id,
            application_no=args.application_no,
            order_nos=args.order_nos,
            order_ids=args.order_ids,
            operator_id=args.operator_id,
            dry_run=not args.execute,
        )
    elif args.action == "delete-invoice-application":
        result = delete_invoice_application(
            application_id=args.application_id,
            application_no=args.application_no,
            operator_id=args.operator_id,
            dry_run=not args.execute,
        )
    elif args.action == "cancel-red-flush":
        result = cancel_invoice_red_flush(
            application_id=args.application_id,
            application_no=args.application_no,
            operator_id=args.operator_id,
            dry_run=not args.execute,
        )
    else:
        result = add_issued_invoice_application(
            order_id=args.order_id,
            order_no=args.order_no,
            invoice_amount=args.invoice_amount,
            invoice_no=args.invoice_no,
            invoice_code=args.invoice_code,
            invoice_title=args.invoice_title,
            invoice_type=args.invoice_type,
            title_type=args.title_type,
            issued_at=args.issued_at,
            application_no=args.application_no,
            request_no=args.request_no,
            allow_over_invoice=args.allow_over_invoice,
            operator_id=args.operator_id,
            dry_run=not args.execute,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
