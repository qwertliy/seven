from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
import json
import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.business import (
    FinanceInvoiceAdjustmentRecord,
    FinanceInvoiceApplication,
    FinanceInvoiceApplicationItem,
    FinanceInvoiceExternalRecord,
)
from app.models.product import CourseProductSku, CourseSku
from app.services.baiwang_invoice_client import BaiwangInvoiceClient


TRAINING_GOODS_NAME = "*非学历教育服务*培训费"
TRAINING_GOODS_RED_FALLBACK_NAME = "培训费"


def _now() -> datetime:
    """Return one timezone-aware current timestamp."""
    return datetime.now(UTC)


def _money(value: object | None) -> Decimal:
    """Normalize one value to a two-decimal monetary amount."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _money_text(value: Decimal) -> str:
    """Return one plain two-decimal money string for Baiwang."""
    return format(_money(value), "f")


def _positive_money(value: object | None) -> Decimal:
    """Return the absolute two-decimal money amount for one value."""
    return abs(_money(value))


def _decimal_text(value: Decimal) -> str:
    """Return one plain decimal string without scientific notation."""
    return format(value.normalize(), "f")


def _negative_money_text(value: Decimal) -> str:
    """Return one plain negative two-decimal money string for red-flush details."""
    return format(-_money(value), "f")


def _rate_text(value: object | None) -> str:
    """Return one plain tax-rate string for Baiwang."""
    return format(Decimal(str(value or 0)).normalize(), "f")


def _local_datetime_text(value: datetime | None = None) -> str:
    """Return one Baiwang datetime text."""
    target = value or _now()
    return target.strftime("%Y-%m-%d %H:%M:%S")


def _subject_snapshot(application: FinanceInvoiceApplication) -> dict[str, Any]:
    """Return the structured invoice subject snapshot or fail clearly."""
    snapshot = application.invoice_subject_snapshot if isinstance(application.invoice_subject_snapshot, dict) else {}
    if not snapshot.get("sellerTaxNo"):
        raise AppError("BAIWANG-INVOICE-SUBJECT-001", "开票主体未配置纳税人识别号", 400)
    if not snapshot.get("goodsCode"):
        raise AppError("BAIWANG-INVOICE-SUBJECT-002", "开票主体未配置培训费税收分类编码", 400)
    if Decimal(str(snapshot.get("defaultTaxRate") or 0)) < Decimal("0"):
        raise AppError("BAIWANG-INVOICE-SUBJECT-003", "开票主体税率配置无效", 400)
    return snapshot


def _amounts(amount: object, tax_rate: object) -> tuple[Decimal, Decimal, Decimal]:
    """Split one tax-inclusive amount into price, tax and price-tax total."""
    total = _money(amount)
    rate = Decimal(str(tax_rate or 0))
    price = (total / (Decimal("1") + rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tax = (total - price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return price, tax, total


def _invoice_type_code(application: FinanceInvoiceApplication, snapshot: dict[str, Any]) -> str:
    """Resolve the configured Baiwang invoice type code."""
    if application.invoice_type == "SPECIAL":
        return str(snapshot.get("specialInvoiceTypeCode") or "01")
    return str(snapshot.get("normalInvoiceTypeCode") or "02")


def _product_invoice_quantity(db: Session, product_id: int | None) -> int:
    """Return the configured active SKU quantity for one product."""
    if not product_id:
        return 1
    quantity = (
        db.query(func.coalesce(func.sum(CourseProductSku.quantity), 0))
        .join(CourseSku, CourseProductSku.sku_id == CourseSku.id)
        .filter(
            CourseProductSku.product_id == product_id,
            CourseProductSku.status == "ACTIVE",
            CourseSku.is_deleted.is_(False),
        )
        .scalar()
    )
    try:
        normalized = int(quantity or 0)
    except (TypeError, ValueError):
        normalized = 0
    return max(normalized, 1)


def _item_invoice_quantity(db: Session, item: FinanceInvoiceApplicationItem) -> int:
    """Return one invoice item quantity from snapshot or product configuration."""
    snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
    for key in ("orderQuantity", "quantity"):
        try:
            quantity = int(snapshot.get(key) or 0)
        except (TypeError, ValueError):
            quantity = 0
        if quantity > 0:
            return quantity
    return _product_invoice_quantity(db, item.product_id)


def _application_invoice_quantity(db: Session, application: FinanceInvoiceApplication) -> int:
    """Return the summed actual order quantity for one invoice application."""
    items = (
        db.query(FinanceInvoiceApplicationItem)
        .filter(
            FinanceInvoiceApplicationItem.application_id == application.id,
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApplicationItem.id.asc())
        .all()
    )
    if not items:
        return 1
    seen_order_ids: set[int] = set()
    total = 0
    for item in items:
        if item.order_id:
            if item.order_id in seen_order_ids:
                continue
            seen_order_ids.add(item.order_id)
        total += _item_invoice_quantity(db, item)
    return max(total, 1)


def _build_issue_payload(db: Session, application: FinanceInvoiceApplication) -> dict[str, Any]:
    """Build one positive invoice issue payload."""
    snapshot = _subject_snapshot(application)
    price, tax, total = _amounts(application.invoice_amount, snapshot.get("defaultTaxRate"))
    quantity = Decimal(str(_application_invoice_quantity(db, application)))
    unit_price_tax = (total / quantity).quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)
    payload: dict[str, Any] = {
        "orderNo": application.external_serial_no or application.application_no,
        "orderDateTime": _local_datetime_text(application.created_at),
        "invoiceTerminalCode": snapshot.get("invoiceTerminalCode"),
        "taxNo": snapshot.get("sellerTaxNo"),
        "sellerAddress": snapshot.get("sellerAddress"),
        "sellerPhone": snapshot.get("sellerPhone"),
        "sellerBankName": snapshot.get("sellerBankName"),
        "sellerBankNumber": snapshot.get("sellerBankAccount"),
        "drawer": snapshot.get("drawer"),
        "checker": snapshot.get("checker"),
        "payee": snapshot.get("payee"),
        "buyerName": application.invoice_title,
        "buyerTaxNo": application.tax_no,
        "buyerCredentialsType": "201" if application.title_type == "PERSONAL" and application.person_id_no else None,
        "buyerCredentialsNo": application.person_id_no if application.title_type == "PERSONAL" else None,
        "naturalMark": "1" if application.title_type == "PERSONAL" else "0",
        "invoiceType": "1",
        "invoiceTypeCode": _invoice_type_code(application, snapshot),
        "invoiceSpecialMark": "00",
        "priceTaxMark": "1",
        "remark": application.remark,
        "pushPhone": (application.buyer_mobile or application.student_mobile_snapshot) if snapshot.get("autoSendPdfToStudent") else None,
        "orderTotalAmount": _money_text(total),
        "invoiceDetailList": [
            {
                "goodsLineNo": "1",
                "invoiceLineNature": "0",
                "goodsCode": snapshot.get("goodsCode"),
                "goodsName": TRAINING_GOODS_NAME,
                "goodsQuantity": _decimal_text(quantity),
                "goodsPrice": _decimal_text(unit_price_tax),
                "goodsTaxRate": _rate_text(snapshot.get("defaultTaxRate")),
                "goodsTotalPriceTax": _money_text(total),
                "goodsTotalPrice": _money_text(price),
                "goodsTotalTax": _money_text(tax),
                "preferentialMark": "0",
            }
        ],
    }
    return {key: value for key, value in payload.items() if value not in (None, "")}


def _first_invoice_detail_from_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Return the first Baiwang invoice detail row from one stored response payload."""
    if not isinstance(payload, dict):
        return {}
    content = payload.get("response")
    if isinstance(content, list):
        rows = [row for row in content if isinstance(row, dict)]
    elif isinstance(content, dict):
        rows = [content]
    else:
        rows = []
    for row in rows:
        details = row.get("invoiceDetailList")
        if isinstance(details, list) and details and isinstance(details[0], dict):
            return details[0]
    return {}


def _original_invoice_detail_snapshot(db: Session, application: FinanceInvoiceApplication) -> dict[str, Any]:
    """Return the best available original blue invoice detail for fast red matching."""
    source_snapshot = application.source_snapshot if isinstance(application.source_snapshot, dict) else {}
    details = source_snapshot.get("baiwangInvoiceDetailList")
    if isinstance(details, list) and details and isinstance(details[0], dict):
        return details[0]
    records = (
        db.query(FinanceInvoiceExternalRecord)
        .filter(
            FinanceInvoiceExternalRecord.application_id == application.id,
            FinanceInvoiceExternalRecord.operation_type.in_(["QUERY", "ISSUE"]),
            FinanceInvoiceExternalRecord.response_payload.isnot(None),
        )
        .order_by(FinanceInvoiceExternalRecord.completed_at.desc().nullslast(), FinanceInvoiceExternalRecord.id.desc())
        .limit(10)
        .all()
    )
    for record in records:
        detail = _first_invoice_detail_from_payload(record.response_payload)
        if detail:
            return detail
    return {}


def _detail_money(detail: dict[str, Any], key: str) -> Decimal:
    """Return a positive money value from one Baiwang invoice detail field."""
    return _positive_money(detail.get(key))


def _successful_red_detail_totals(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
) -> tuple[Decimal, Decimal, Decimal]:
    """Return total, price and tax already red-flushed from stored successful requests."""
    adjustment_ids = [
        row.id
        for row in (
            db.query(FinanceInvoiceAdjustmentRecord.id)
            .filter(
                FinanceInvoiceAdjustmentRecord.application_id == application.id,
                FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
                FinanceInvoiceAdjustmentRecord.status == "DONE",
                FinanceInvoiceAdjustmentRecord.external_status == "SUCCEEDED",
                FinanceInvoiceAdjustmentRecord.id != adjustment.id,
                FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
            )
            .all()
        )
    ]
    if not adjustment_ids:
        return Decimal("0.00"), Decimal("0.00"), Decimal("0.00")
    records = (
        db.query(FinanceInvoiceExternalRecord)
        .filter(
            FinanceInvoiceExternalRecord.adjustment_id.in_(adjustment_ids),
            FinanceInvoiceExternalRecord.operation_type == "RED_FLUSH",
            FinanceInvoiceExternalRecord.status == "SUCCEEDED",
            FinanceInvoiceExternalRecord.request_payload.isnot(None),
        )
        .all()
    )
    total = Decimal("0.00")
    price = Decimal("0.00")
    tax = Decimal("0.00")
    for record in records:
        payload = record.request_payload if isinstance(record.request_payload, dict) else {}
        details = payload.get("details") if isinstance(payload.get("details"), list) else []
        for detail in details:
            if not isinstance(detail, dict):
                continue
            detail_price = _detail_money(detail, "goodsTotalPrice")
            detail_tax = _detail_money(detail, "goodsTotalTax")
            price += detail_price
            tax += detail_tax
            total += _detail_money(detail, "goodsTotalPriceTax") or detail_price + detail_tax
    return _money(total), _money(price), _money(tax)


def _red_flush_amounts_from_original_detail(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    original_detail: dict[str, Any],
    tax_rate: object,
) -> tuple[Decimal, Decimal]:
    """Return red-flush price and tax while preserving the original invoice rounding."""
    requested_total = _money(adjustment.amount)
    original_price = _detail_money(original_detail, "goodsTotalPrice")
    original_tax = _detail_money(original_detail, "goodsTotalTax")
    original_total = _detail_money(original_detail, "goodsTotalPriceTax") or original_price + original_tax
    if original_total <= Decimal("0.00") or original_price <= Decimal("0.00"):
        price, tax, _total = _amounts(requested_total, tax_rate)
        return price, tax
    used_total, used_price, used_tax = _successful_red_detail_totals(db, application, adjustment)
    remaining_total = max(original_total - used_total, Decimal("0.00"))
    remaining_price = max(original_price - used_price, Decimal("0.00"))
    remaining_tax = max(original_tax - used_tax, Decimal("0.00"))
    if remaining_total > Decimal("0.00") and requested_total >= remaining_total:
        return _money(remaining_price), _money(remaining_tax)
    price, tax, _total = _amounts(requested_total, tax_rate)
    return price, tax


def _build_red_flush_payload(db: Session, application: FinanceInvoiceApplication, adjustment: FinanceInvoiceAdjustmentRecord) -> dict[str, Any]:
    """Build one negative invoice payload for Baiwang quick red-flush."""
    snapshot = _subject_snapshot(application)
    original_detail = _original_invoice_detail_snapshot(db, application)
    price, tax = _red_flush_amounts_from_original_detail(db, application, adjustment, original_detail, snapshot.get("defaultTaxRate"))
    original_invoice_fields: dict[str, Any] = {
        "originalSerialNo": application.external_serial_no,
        "originalOrderNo": application.application_no,
    }
    if application.invoice_code:
        original_invoice_fields["originalInvoiceCode"] = application.invoice_code
        original_invoice_fields["originalInvoiceNo"] = application.invoice_no
    elif application.invoice_no:
        original_invoice_fields["originalDigitInvoiceNo"] = application.invoice_no
    payload: dict[str, Any] = {
        "orderNo": adjustment.external_serial_no or adjustment.adjustment_no,
        "taxNo": snapshot.get("sellerTaxNo"),
        "invoiceTerminalCode": snapshot.get("invoiceTerminalCode"),
        "invoiceTypeCode": _invoice_type_code(application, snapshot),
        "fastIssueRedType": "1",
        "redInvoiceLabel": adjustment.red_issue_reason or application.red_issue_reason or "3",
        "entryIdentity": "01",
        "orgId": snapshot.get("orgCode"),
        **original_invoice_fields,
        "details": [
            {
                "originalInvoiceDetailNo": original_detail.get("goodsLineNo") or "1",
                "goodsCode": original_detail.get("goodsCode") or snapshot.get("goodsCode"),
                "goodsName": original_detail.get("goodsName") or TRAINING_GOODS_RED_FALLBACK_NAME,
                "goodsTaxRate": original_detail.get("goodsTaxRate") or _rate_text(snapshot.get("defaultTaxRate")),
                "goodsTotalPrice": _negative_money_text(price),
                "goodsTotalTax": _negative_money_text(tax),
                "preferentialMark": "0",
            }
        ],
    }
    return {key: value for key, value in payload.items() if value not in (None, "")}


def _build_query_payload(application: FinanceInvoiceApplication) -> dict[str, Any]:
    """Build one issue result query payload."""
    snapshot = _subject_snapshot(application)
    order_no = application.application_no
    serial_no = application.external_serial_no
    payload = {
        "taxNo": snapshot.get("sellerTaxNo"),
        "serialNos": [serial_no] if serial_no else None,
        "orderNos": [order_no] if order_no else None,
        "detailMark": "1",
    }
    return {key: value for key, value in payload.items() if value not in (None, "")}


def _build_red_query_payload(application: FinanceInvoiceApplication, adjustment: FinanceInvoiceAdjustmentRecord) -> dict[str, Any]:
    """Build one red-flush result query payload."""
    snapshot = _subject_snapshot(application)
    serial_no = adjustment.external_serial_no if adjustment.external_serial_no != adjustment.adjustment_no else None
    payload = {
        "taxNo": snapshot.get("sellerTaxNo"),
        "serialNos": [serial_no] if serial_no else None,
        "orderNos": [adjustment.adjustment_no] if adjustment.adjustment_no else None,
        "detailMark": "1",
    }
    return {key: value for key, value in payload.items() if value not in (None, "")}


def _build_red_query_page_payload(application: FinanceInvoiceApplication, adjustment: FinanceInvoiceAdjustmentRecord) -> dict[str, Any]:
    """Build one red invoice queryPage payload."""
    snapshot = _subject_snapshot(application)
    serial_no = adjustment.external_serial_no if adjustment.external_serial_no != adjustment.adjustment_no else None
    payload = {
        "taxNo": snapshot.get("sellerTaxNo"),
        "orderNo": adjustment.adjustment_no,
        "serialNo": serial_no,
        "detailMark": "1",
        "pageNo": "1",
        "pageSize": "10",
    }
    return {key: value for key, value in payload.items() if value not in (None, "")}


def _create_external_record(
    db: Session,
    application: FinanceInvoiceApplication,
    *,
    operation_type: str,
    serial_no: str,
    request_id: str,
    request_payload: dict[str, Any] | None,
    adjustment: FinanceInvoiceAdjustmentRecord | None = None,
    operator_id: int | None = None,
    external_platform: str = "BAIWANG",
) -> FinanceInvoiceExternalRecord:
    """Create one third-party call record."""
    row = FinanceInvoiceExternalRecord(
        application_id=application.id,
        adjustment_id=adjustment.id if adjustment else None,
        operation_type=operation_type,
        external_platform=external_platform,
        serial_no=serial_no,
        request_id=request_id,
        request_payload=request_payload,
        status="PENDING",
        submitted_at=_now(),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(row)
    db.flush()
    return row


def _extract_success(response: dict[str, Any]) -> dict[str, Any] | None:
    """Return one successful Baiwang business payload."""
    content = response.get("response") if isinstance(response.get("response"), dict) else {}
    rows = content.get("success") if isinstance(content, dict) else None
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        return rows[0]
    if content:
        return content
    for key in ["data", "result"]:
        value = response.get(key)
        if isinstance(value, dict):
            return value
    return None


def _extract_query_item(response: dict[str, Any], application: FinanceInvoiceApplication) -> dict[str, Any] | None:
    """Return the matching invoice query row from Baiwang's array response."""
    content = response.get("response")
    if isinstance(content, list):
        rows = [row for row in content if isinstance(row, dict)]
    elif isinstance(content, dict):
        rows = [content]
    else:
        rows = []
    if not rows:
        return None
    serial_no = str(application.external_serial_no or "").strip()
    order_no = str(application.application_no or "").strip()
    for row in rows:
        if serial_no and str(row.get("serialNo") or "").strip() == serial_no:
            return row
        if order_no and str(row.get("orderNo") or "").strip() == order_no:
            return row
    return rows[0]


def _extract_query_page_item(response: dict[str, Any], order_no: str | None) -> dict[str, Any] | None:
    """Return the matching invoice row from Baiwang queryPage response."""
    content = response.get("response")
    if isinstance(content, list):
        rows = content
    elif isinstance(content, dict):
        rows = []
        for key in ("list", "records", "rows", "data"):
            value = content.get(key)
            if isinstance(value, list):
                rows = value
                break
    else:
        rows = []
    candidates = [row for row in rows if isinstance(row, dict)]
    if not candidates:
        return None
    target_order_no = str(order_no or "").strip()
    if target_order_no:
        for row in candidates:
            if str(row.get("orderNo") or "").strip() == target_order_no:
                return row
    return candidates[0]


def _is_invoice_result(success: dict[str, Any]) -> bool:
    """Return whether one Baiwang payload includes final invoice result fields."""
    return bool(
        success.get("invoiceNo")
        or success.get("invoiceCode")
        or success.get("eInvoiceUrl")
        or success.get("pdfUrl")
        or success.get("digitInvoiceNo")
        or success.get("electronicInvoiceNo")
    )


def _apply_submit_accepted(
    application: FinanceInvoiceApplication,
    success: dict[str, Any],
    operator_id: int | None,
) -> None:
    """Mark an invoice application as accepted by Baiwang but not yet issued."""
    serial_no = str(success.get("serialNo") or "").strip()
    if serial_no:
        application.external_serial_no = serial_no
    application.external_status = "PROCESSING"
    application.external_error_code = None
    application.external_error_message = None
    application.exception_reason = None
    application.updated_by = operator_id


def _error_message(response: dict[str, Any]) -> tuple[str | None, str | None]:
    """Extract Baiwang platform or business error information."""
    error = response.get("errorResponse") if isinstance(response.get("errorResponse"), dict) else {}
    if not error and response.get("success") is False:
        error = response
    code = error.get("subCode") or error.get("code")
    message = error.get("subMessage") or error.get("message")
    return str(code) if code is not None else None, str(message) if message is not None else None


def _apply_issue_success(db: Session, application: FinanceInvoiceApplication, success: dict[str, Any], operator_id: int | None) -> None:
    """Apply one successful Baiwang positive invoice result."""
    application.invoice_code = str(success.get("invoiceCode") or "") or application.invoice_code
    application.invoice_no = str(success.get("invoiceNo") or success.get("digitInvoiceNo") or success.get("electronicInvoiceNo") or "") or application.invoice_no
    application.external_serial_no = str(success.get("serialNo") or "") or application.external_serial_no
    application.issued_amount = application.invoice_amount
    application.issued_at = _now()
    application.issuer_id = operator_id
    application.status = "ISSUED"
    application.external_status = "SUCCEEDED"
    application.e_invoice_url = str(success.get("eInvoiceUrl") or success.get("pdfUrl") or "") or None
    application.invoice_qr_code = str(success.get("invoiceQrCode") or "") or None
    details = success.get("invoiceDetailList")
    if isinstance(details, list) and details:
        source_snapshot = application.source_snapshot if isinstance(application.source_snapshot, dict) else {}
        application.source_snapshot = {**source_snapshot, "baiwangInvoiceDetailList": details}
    application.pdf_status = "PDF_READY" if application.e_invoice_url else "PDF_PENDING"
    application.pdf_fetched_at = _now() if application.e_invoice_url else None
    application.external_error_code = None
    application.external_error_message = None
    application.updated_by = operator_id
    db.add(application)
    touched_order_ids: set[int] = set()
    for item in db.query(FinanceInvoiceApplicationItem).filter(
        FinanceInvoiceApplicationItem.application_id == application.id,
        FinanceInvoiceApplicationItem.is_deleted.is_(False),
    ):
        item.issued_amount = item.invoice_amount
        item.updated_by = operator_id
        db.add(item)
        if item.order_id:
            touched_order_ids.add(item.order_id)
    from app.services.finance import _sync_order_invoice_status

    for order_id in touched_order_ids:
        _sync_order_invoice_status(db, order_id, operator_id)


def _allocate_red_flush_amounts(
    items: list[FinanceInvoiceApplicationItem],
    adjustment: FinanceInvoiceAdjustmentRecord,
) -> list[tuple[FinanceInvoiceApplicationItem, Decimal]]:
    """Allocate one successful red-flush amount to affected invoice items."""
    total = _money(adjustment.amount)
    snapshot = adjustment.source_snapshot if isinstance(adjustment.source_snapshot, dict) else {}
    snapshot_rows = snapshot.get("itemAmounts") if isinstance(snapshot.get("itemAmounts"), list) else []
    requested_by_item_id = {
        int(row["itemId"]): _money(row.get("amount"))
        for row in snapshot_rows
        if isinstance(row, dict) and row.get("itemId") is not None
    }
    allocations: list[tuple[FinanceInvoiceApplicationItem, Decimal]] = []
    remaining = total
    if requested_by_item_id:
        for item in items:
            item_remaining = max(_money(item.issued_amount) - _money(item.red_flushed_amount), Decimal("0.00"))
            amount = min(requested_by_item_id.get(item.id, Decimal("0.00")), item_remaining, remaining)
            if amount > Decimal("0.00"):
                allocations.append((item, amount))
                remaining -= amount
        if remaining > Decimal("0.00"):
            raise AppError("BAIWANG-RED-FLUSH-ALLOCATE-001", "红冲金额超过退费关联订单的剩余有效开票金额", 409)
        return allocations

    eligible_items = [
        item
        for item in items
        if _money(item.issued_amount) - _money(item.red_flushed_amount) > Decimal("0.00")
    ]
    total_remaining = sum(
        (_money(item.issued_amount) - _money(item.red_flushed_amount) for item in eligible_items),
        Decimal("0.00"),
    )
    if total > total_remaining:
        raise AppError("BAIWANG-RED-FLUSH-ALLOCATE-002", "红冲金额超过发票剩余有效金额", 409)
    for index, item in enumerate(eligible_items):
        item_remaining = _money(item.issued_amount) - _money(item.red_flushed_amount)
        amount = (
            remaining
            if index == len(eligible_items) - 1
            else min((total * item_remaining / total_remaining).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), remaining)
        )
        if amount > Decimal("0.00"):
            allocations.append((item, amount))
            remaining -= amount
    return allocations


def _copy_application_header_for_red_flush(
    row: FinanceInvoiceApplication,
    source: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    success: dict[str, Any],
    operator_id: int | None,
    *,
    status: str = "RED_FLUSHED",
) -> None:
    """Copy invoice header fields to one negative red-flush invoice application."""
    for field in [
        "request_id",
        "approval_instance_id",
        "batch_invoice_mode",
        "order_id",
        "contract_id",
        "fund_ledger_id",
        "enterprise_id",
        "customer_id",
        "student_id",
        "invoice_title",
        "title_type",
        "tax_no",
        "person_id_no",
        "buyer_address",
        "buyer_phone",
        "buyer_bank_name",
        "buyer_bank_account",
        "buyer_email",
        "buyer_mobile",
        "invoice_subject_id",
        "invoice_subject_name",
        "invoice_subject_snapshot",
        "seller_tax_no_snapshot",
        "seller_address_snapshot",
        "seller_phone_snapshot",
        "seller_bank_name_snapshot",
        "seller_bank_account_snapshot",
        "invoice_type",
        "student_mobile_snapshot",
        "owner_id",
    ]:
        setattr(row, field, getattr(source, field))
    row.application_mode = "RED_FLUSH"
    row.source_type = "RED_FLUSH"
    row.source_table = "finance_invoice_adjustment_records"
    row.source_id = adjustment.id
    row.source_no = adjustment.adjustment_no
    row.invoice_amount = float(-_money(adjustment.amount))
    row.issued_amount = float(-_money(adjustment.amount)) if status == "RED_FLUSHED" else 0
    row.status = status
    row.invoice_no = str(success.get("invoiceNo") or success.get("digitInvoiceNo") or success.get("electronicInvoiceNo") or "") or adjustment.adjustment_invoice_no
    row.invoice_code = str(success.get("invoiceCode") or "") or None
    row.issued_at = _now() if status == "RED_FLUSHED" else None
    row.issuer_id = operator_id if status == "RED_FLUSHED" else None
    row.external_platform = "BAIWANG"
    row.external_serial_no = adjustment.external_serial_no
    row.external_request_id = adjustment.external_request_id
    row.external_status = adjustment.external_status
    row.external_error_code = adjustment.external_error_code
    row.external_error_message = adjustment.external_error_message
    row.exception_reason = adjustment.external_error_message if status == "EXCEPTION" else None
    row.e_invoice_url = str(success.get("eInvoiceUrl") or success.get("pdfUrl") or "") or None
    row.pdf_status = "PDF_READY" if row.e_invoice_url else ("NOT_REQUESTED" if status == "RED_FLUSHED" else "PDF_PENDING")
    row.pdf_fetched_at = _now() if row.e_invoice_url else None
    row.red_flush_status = "RED_FLUSHED" if status == "RED_FLUSHED" else "PENDING_RED_FLUSH"
    row.red_flush_reason = adjustment.reason
    row.red_flush_invoice_no = row.invoice_no
    row.red_confirm_uuid = adjustment.red_confirm_uuid
    row.red_info_no = adjustment.red_info_no
    row.red_issue_reason = adjustment.red_issue_reason
    source_snapshot = source.source_snapshot if isinstance(source.source_snapshot, dict) else {}
    row.source_snapshot = {
        "isRedFlushRecord": True,
        "originalApplicationId": source.id,
        "originalApplicationNo": source.application_no,
        "originalInvoiceNo": source.invoice_no,
        "adjustmentId": adjustment.id,
        "adjustmentNo": adjustment.adjustment_no,
        "triggerType": adjustment.trigger_type,
        "triggerSourceNo": adjustment.trigger_source_no,
        "baiwangInvoiceDetailList": source_snapshot.get("baiwangInvoiceDetailList"),
    }
    row.created_by = operator_id
    row.updated_by = operator_id


def _create_red_flush_application(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    allocations: list[tuple[FinanceInvoiceApplicationItem, Decimal]],
    success: dict[str, Any],
    operator_id: int | None,
    *,
    status: str = "RED_FLUSHED",
) -> FinanceInvoiceApplication:
    """Create one standalone negative invoice application for a red-flush result."""
    existing = (
        db.query(FinanceInvoiceApplication)
        .filter(
            FinanceInvoiceApplication.source_table == "finance_invoice_adjustment_records",
            FinanceInvoiceApplication.source_id == adjustment.id,
            FinanceInvoiceApplication.is_deleted.is_(False),
        )
        .first()
    )
    if existing is not None:
        _copy_application_header_for_red_flush(existing, application, adjustment, success, operator_id, status=status)
        db.add(existing)
        _sync_red_flush_application_items(db, existing, allocations, operator_id, status=status)
        return existing
    from app.services.crm_c import _generate_biz_no

    red_application = FinanceInvoiceApplication(application_no=_generate_biz_no(db, FinanceInvoiceApplication, "application_no", "KPHC"))
    _copy_application_header_for_red_flush(red_application, application, adjustment, success, operator_id, status=status)
    db.add(red_application)
    db.flush()
    _sync_red_flush_application_items(db, red_application, allocations, operator_id, status=status)
    db.flush()
    return red_application


def _sync_red_flush_application_items(
    db: Session,
    red_application: FinanceInvoiceApplication,
    allocations: list[tuple[FinanceInvoiceApplicationItem, Decimal]],
    operator_id: int | None,
    *,
    status: str,
) -> None:
    """Create or update standalone red invoice items for one red application."""
    existing_items = (
        db.query(FinanceInvoiceApplicationItem)
        .filter(
            FinanceInvoiceApplicationItem.application_id == red_application.id,
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
        )
        .all()
    )
    existing_by_source_id: dict[int, FinanceInvoiceApplicationItem] = {}
    for item in existing_items:
        snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
        source_item_id = snapshot.get("originalApplicationItemId")
        if source_item_id is not None:
            existing_by_source_id[int(source_item_id)] = item
    for source_item, amount in allocations:
        red_item = existing_by_source_id.get(source_item.id)
        if red_item is None:
            red_item = FinanceInvoiceApplicationItem(application_id=red_application.id, created_by=operator_id)
        red_item.request_item_id = source_item.request_item_id
        red_item.item_type = source_item.item_type
        red_item.source_table = source_item.source_table
        red_item.source_id = source_item.source_id
        red_item.source_no = source_item.source_no
        red_item.order_id = source_item.order_id
        red_item.order_no = source_item.order_no
        red_item.contract_id = source_item.contract_id
        red_item.contract_no = source_item.contract_no
        red_item.fund_ledger_id = source_item.fund_ledger_id
        red_item.ledger_no = source_item.ledger_no
        red_item.allocation_id = source_item.allocation_id
        red_item.student_id = source_item.student_id
        red_item.student_name_snapshot = source_item.student_name_snapshot
        red_item.phone_snapshot = source_item.phone_snapshot
        red_item.customer_id = source_item.customer_id
        red_item.customer_name_snapshot = source_item.customer_name_snapshot
        red_item.enterprise_id = source_item.enterprise_id
        red_item.enterprise_name_snapshot = source_item.enterprise_name_snapshot
        red_item.product_id = source_item.product_id
        red_item.product_name_snapshot = source_item.product_name_snapshot
        red_item.invoice_amount = float(-amount)
        red_item.issued_amount = float(-amount) if status == "RED_FLUSHED" else 0
        red_item.red_flushed_amount = 0
        red_item.source_snapshot = {
            **(source_item.source_snapshot if isinstance(source_item.source_snapshot, dict) else {}),
            "isRedFlushItem": True,
            "originalApplicationItemId": source_item.id,
            "adjustmentId": red_application.source_id,
        }
        red_item.updated_by = operator_id
        db.add(red_item)


def _red_flush_application_for_adjustment(db: Session, adjustment: FinanceInvoiceAdjustmentRecord) -> FinanceInvoiceApplication | None:
    """Return the standalone red invoice application for one adjustment."""
    return (
        db.query(FinanceInvoiceApplication)
        .filter(
            FinanceInvoiceApplication.source_table == "finance_invoice_adjustment_records",
            FinanceInvoiceApplication.source_id == adjustment.id,
            FinanceInvoiceApplication.is_deleted.is_(False),
        )
        .first()
    )


def _apply_red_invoice_number(application: FinanceInvoiceApplication, adjustment: FinanceInvoiceAdjustmentRecord, success: dict[str, Any], operator_id: int | None) -> None:
    """Apply red invoice number fields returned by Baiwang."""
    invoice_no = str(success.get("invoiceNo") or success.get("digitInvoiceNo") or success.get("electronicInvoiceNo") or "").strip()
    invoice_code = str(success.get("invoiceCode") or "").strip()
    if invoice_no:
        adjustment.adjustment_invoice_no = invoice_no
        application.invoice_no = invoice_no
    if invoice_code:
        application.invoice_code = invoice_code
    application.red_flush_invoice_no = invoice_no or application.red_flush_invoice_no
    application.external_status = "SUCCEEDED"
    application.external_error_code = None
    application.external_error_message = None
    if success.get("invoiceTime"):
        try:
            application.issued_at = datetime.fromisoformat(str(success.get("invoiceTime")).replace("Z", "+00:00"))
        except ValueError:
            application.issued_at = application.issued_at or _now()
    application.e_invoice_url = str(success.get("eInvoiceUrl") or success.get("pdfUrl") or "") or application.e_invoice_url
    application.pdf_status = "PDF_READY" if application.e_invoice_url else application.pdf_status
    application.pdf_fetched_at = _now() if application.e_invoice_url else application.pdf_fetched_at
    application.updated_by = operator_id
    adjustment.external_status = "SUCCEEDED"
    adjustment.external_error_code = None
    adjustment.external_error_message = None
    adjustment.updated_by = operator_id


def sync_red_invoice_number(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Query Baiwang queryPage and fill the standalone red invoice number."""
    red_application = _red_flush_application_for_adjustment(db, adjustment)
    if red_application is None:
        raise AppError("BAIWANG-RED-APPLICATION-404", "未找到红冲发票记录，无法回填红票号码", 404)
    request_id = uuid.uuid4().hex
    serial_no = adjustment.external_serial_no or adjustment.adjustment_no
    payload = _build_red_query_page_payload(application, adjustment)
    external_record = _create_external_record(
        db,
        red_application,
        adjustment=adjustment,
        operation_type="QUERY",
        serial_no=serial_no,
        request_id=request_id,
        request_payload=payload,
        operator_id=operator_id,
    )
    try:
        response = BaiwangInvoiceClient().query_invoice_page(payload, request_id=request_id)
        external_record.response_payload = response
        success = _extract_query_page_item(response, adjustment.adjustment_no)
        if success is None:
            if response.get("success") is True:
                external_record.status = "PROCESSING"
                red_application.external_status = "PROCESSING"
                red_application.external_error_code = None
                red_application.external_error_message = None
                red_application.exception_reason = None
            else:
                code, message = _error_message(response)
                raise AppError(code or "BAIWANG-RED-QUERY-PAGE-FAILED-001", message or "百望红票查询未返回成功结果", 502)
        else:
            query_status = str(success.get("status") or "").strip()
            if query_status == "02":
                message = str(success.get("errorMessage") or success.get("statusMessage") or "百望红票开具失败").strip()
                raise AppError("BAIWANG-RED-QUERY-PAGE-RESULT-FAILED", message, 502)
            _apply_red_invoice_number(red_application, adjustment, success, operator_id)
            external_record.status = "SUCCEEDED" if red_application.invoice_no else "PROCESSING"
        external_record.completed_at = _now()
    except AppError as exc:
        external_record.status = "FAILED"
        external_record.error_code = exc.code
        external_record.error_message = exc.message
        external_record.completed_at = _now()
        red_application.external_error_code = exc.code
        red_application.external_error_message = exc.message
        adjustment.external_error_code = exc.code
        adjustment.external_error_message = exc.message
    red_application.updated_by = operator_id
    adjustment.updated_by = operator_id
    external_record.updated_by = operator_id
    db.add(red_application)
    db.add(adjustment)
    db.add(external_record)
    db.flush()
    return external_record


def _apply_red_flush_success(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    success: dict[str, Any],
    operator_id: int | None,
) -> None:
    """Apply one successful Baiwang red-flush result exactly once."""
    if adjustment.status == "DONE" and adjustment.external_status == "SUCCEEDED":
        return
    items = (
        db.query(FinanceInvoiceApplicationItem)
        .filter(
            FinanceInvoiceApplicationItem.application_id == application.id,
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApplicationItem.id.asc())
        .all()
    )
    allocations = _allocate_red_flush_amounts(items, adjustment)
    adjustment.adjustment_invoice_no = str(success.get("invoiceNo") or success.get("digitInvoiceNo") or success.get("electronicInvoiceNo") or "") or adjustment.adjustment_invoice_no
    adjustment.external_serial_no = str(success.get("serialNo") or "") or adjustment.external_serial_no
    adjustment.red_info_no = str(success.get("redInfoSerialNo") or "") or adjustment.red_info_no
    adjustment.red_confirm_uuid = str(success.get("redConfirmSerialNo") or "") or adjustment.red_confirm_uuid
    adjustment.status = "DONE"
    adjustment.external_status = "SUCCEEDED"
    adjustment.external_error_code = None
    adjustment.external_error_message = None
    adjustment.processed_at = _now()
    adjustment.processed_by = operator_id
    adjustment.updated_by = operator_id
    application.red_flush_invoice_no = adjustment.adjustment_invoice_no
    application.red_info_no = adjustment.red_info_no or application.red_info_no
    application.red_confirm_uuid = adjustment.red_confirm_uuid or application.red_confirm_uuid
    application.red_flushed_amount = float(_money(application.red_flushed_amount) + _money(adjustment.amount))
    red_flush_status = (
        "RED_FLUSHED"
        if _money(application.red_flushed_amount) >= _money(application.issued_amount)
        else "PARTIAL_RED_FLUSHED"
    )
    application.red_flush_status = red_flush_status
    application.status = red_flush_status
    application.red_flushed_at = _now()
    application.red_flushed_by = operator_id
    application.external_status = "SUCCEEDED"
    application.external_error_code = None
    application.external_error_message = None
    application.exception_reason = None
    application.updated_by = operator_id
    touched_order_ids: set[int] = set()
    for item, amount in allocations:
        item.red_flushed_amount = float(_money(item.red_flushed_amount) + amount)
        item.updated_by = operator_id
        db.add(item)
        if item.order_id:
            touched_order_ids.add(item.order_id)
    _create_red_flush_application(db, application, adjustment, allocations, success, operator_id)
    db.add(adjustment)
    db.add(application)
    from app.services.finance import _sync_order_invoice_status

    for order_id in touched_order_ids:
        _sync_order_invoice_status(db, order_id, operator_id)


def execute_auto_issue(db: Session, application: FinanceInvoiceApplication, *, operator_id: int | None = None) -> FinanceInvoiceExternalRecord:
    """Automatically submit one approved invoice application to Baiwang."""
    if application.status == "ISSUED":
        raise AppError("BAIWANG-INVOICE-ISSUED-001", "开票申请已经开票成功", 409)
    if application.external_status in {"SUBMITTING", "PROCESSING", "SUCCEEDED"}:
        raise AppError("BAIWANG-INVOICE-IDEMPOTENT-001", "开票申请正在处理或已成功", 409)
    request_id = uuid.uuid4().hex
    serial_no = application.external_serial_no or application.application_no
    application.external_platform = "BAIWANG"
    application.external_serial_no = serial_no
    application.external_request_id = request_id
    application.external_status = "SUBMITTING"
    application.external_error_code = None
    application.external_error_message = None
    application.updated_by = operator_id
    db.add(application)
    payload: dict[str, Any] | None = None
    external_record = _create_external_record(
        db,
        application,
        operation_type="ISSUE",
        serial_no=serial_no,
        request_id=request_id,
        request_payload=None,
        operator_id=operator_id,
    )
    try:
        payload = _build_issue_payload(db, application)
        external_record.request_payload = payload
        response = BaiwangInvoiceClient().issue_invoice(payload, request_id=request_id)
        external_record.response_payload = response
        success = _extract_success(response)
        if success is None:
            code, message = _error_message(response)
            raise AppError(code or "BAIWANG-INVOICE-FAILED-001", message or "百望开票未返回成功结果", 502)
        if _is_invoice_result(success):
            _apply_issue_success(db, application, success, operator_id)
            external_record.status = "SUCCEEDED"
        else:
            _apply_submit_accepted(application, success, operator_id)
            external_record.status = "PROCESSING"
        external_record.completed_at = _now()
    except AppError as exc:
        application.status = "EXCEPTION"
        application.external_status = "PROCESSING" if exc.code == "BAIWANG-HTTP-001" else "FAILED"
        application.external_error_code = exc.code
        application.external_error_message = exc.message
        application.exception_reason = exc.message
        external_record.request_payload = payload
        external_record.status = application.external_status
        external_record.error_code = exc.code
        external_record.error_message = exc.message
        external_record.completed_at = _now()
    application.updated_by = operator_id
    external_record.updated_by = operator_id
    db.add(application)
    db.add(external_record)
    db.flush()
    return external_record


def execute_auto_red_flush(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Automatically submit one refund-triggered negative invoice to Baiwang."""
    if adjustment.status == "DONE" or adjustment.external_status == "SUCCEEDED":
        raise AppError("BAIWANG-RED-FLUSH-DONE-001", "红冲调整已经处理成功", 409)
    if adjustment.external_status in {"SUBMITTING", "PROCESSING"}:
        raise AppError("BAIWANG-RED-FLUSH-IDEMPOTENT-001", "红冲调整正在处理中", 409)
    request_id = uuid.uuid4().hex
    serial_no = adjustment.external_serial_no or adjustment.adjustment_no
    adjustment.external_serial_no = serial_no
    adjustment.external_request_id = request_id
    adjustment.external_status = "SUBMITTING"
    adjustment.red_issue_reason = adjustment.red_issue_reason or "3"
    adjustment.updated_by = operator_id
    db.add(adjustment)
    items = (
        db.query(FinanceInvoiceApplicationItem)
        .filter(
            FinanceInvoiceApplicationItem.application_id == application.id,
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApplicationItem.id.asc())
        .all()
    )
    allocations = _allocate_red_flush_amounts(items, adjustment)
    _create_red_flush_application(db, application, adjustment, allocations, {}, operator_id, status="PENDING_RED_FLUSH")
    payload: dict[str, Any] | None = None
    external_record = _create_external_record(
        db,
        application,
        adjustment=adjustment,
        operation_type="RED_FLUSH",
        serial_no=serial_no,
        request_id=request_id,
        request_payload=None,
        operator_id=operator_id,
    )
    try:
        payload = _build_red_flush_payload(db, application, adjustment)
        external_record.request_payload = payload
        response = BaiwangInvoiceClient().fast_red_invoice(payload, request_id=request_id)
        external_record.response_payload = response
        success = _extract_success(response)
        if success is None:
            if response.get("success") is True:
                success = {}
            else:
                code, message = _error_message(response)
                raise AppError(code or "BAIWANG-RED-FLUSH-FAILED-001", message or "百望红冲未返回成功结果", 502)
        serial_no = str(success.get("serialNo") or "").strip()
        if serial_no:
            adjustment.external_serial_no = serial_no
        adjustment.red_info_no = str(success.get("redInfoSerialNo") or "") or adjustment.red_info_no
        adjustment.red_confirm_uuid = str(success.get("redConfirmSerialNo") or "") or adjustment.red_confirm_uuid
        _apply_red_flush_success(db, application, adjustment, success, operator_id)
        red_application = _red_flush_application_for_adjustment(db, adjustment)
        if red_application is not None and not red_application.invoice_no:
            sync_red_invoice_number(db, application, adjustment, operator_id=operator_id)
        external_record.status = "SUCCEEDED"
        external_record.completed_at = _now()
    except AppError as exc:
        adjustment.status = "PENDING"
        adjustment.external_status = "PROCESSING" if exc.code == "BAIWANG-HTTP-001" else "FAILED"
        adjustment.external_error_code = exc.code
        adjustment.external_error_message = exc.message
        application.status = "PENDING_RED_FLUSH"
        application.red_flush_status = "PENDING_RED_FLUSH"
        application.external_error_code = exc.code
        application.external_error_message = exc.message
        application.exception_reason = exc.message
        _create_red_flush_application(db, application, adjustment, allocations, {}, operator_id, status="EXCEPTION")
        external_record.request_payload = payload
        external_record.status = adjustment.external_status
        external_record.error_code = exc.code
        external_record.error_message = exc.message
        external_record.completed_at = _now()
    adjustment.updated_by = operator_id
    application.updated_by = operator_id
    db.add(adjustment)
    db.add(application)
    db.add(external_record)
    db.flush()
    return external_record


def sync_invoice_result(
    db: Session,
    application: FinanceInvoiceApplication,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Query Baiwang issue result and update one application when final data is returned."""
    if not application.external_serial_no and not application.application_no:
        raise AppError("BAIWANG-QUERY-REQUEST-001", "开票申请缺少百望流水号，无法查询", 400)
    request_id = uuid.uuid4().hex
    serial_no = application.external_serial_no or application.application_no
    payload = _build_query_payload(application)
    external_record = _create_external_record(
        db,
        application,
        operation_type="QUERY",
        serial_no=serial_no,
        request_id=request_id,
        request_payload=payload,
        operator_id=operator_id,
    )
    try:
        response = BaiwangInvoiceClient().query_invoice_result(payload, request_id=request_id)
        external_record.response_payload = response
        success = _extract_query_item(response, application)
        if success is None:
            if response.get("success") is True:
                _apply_submit_accepted(application, {"serialNo": serial_no}, operator_id)
                external_record.status = "PROCESSING"
                external_record.completed_at = _now()
                db.add(application)
                db.add(external_record)
                db.flush()
                return external_record
            code, message = _error_message(response)
            raise AppError(code or "BAIWANG-QUERY-FAILED-001", message or "百望开票结果查询未返回成功结果", 502)
        query_status = str(success.get("status") or "").strip()
        if query_status == "02":
            message = str(success.get("errorMessage") or success.get("statusMessage") or "百望开票失败").strip()
            raise AppError("BAIWANG-INVOICE-RESULT-FAILED", message, 502)
        if _is_invoice_result(success):
            _apply_issue_success(db, application, success, operator_id)
            external_record.status = "SUCCEEDED"
        else:
            _apply_submit_accepted(application, success, operator_id)
            external_record.status = "PROCESSING"
        external_record.completed_at = _now()
    except AppError as exc:
        has_accepted_serial_no = bool(application.external_serial_no)
        is_invoice_result_failed = exc.code == "BAIWANG-INVOICE-RESULT-FAILED"
        application.status = "EXCEPTION" if is_invoice_result_failed else application.status
        application.external_status = "FAILED" if is_invoice_result_failed else ("PROCESSING" if has_accepted_serial_no or exc.code == "BAIWANG-HTTP-001" else "FAILED")
        application.external_error_code = exc.code
        application.external_error_message = exc.message
        application.exception_reason = exc.message if is_invoice_result_failed or not has_accepted_serial_no else None
        external_record.status = application.external_status
        external_record.error_code = exc.code
        external_record.error_message = exc.message
        external_record.completed_at = _now()
    application.updated_by = operator_id
    external_record.updated_by = operator_id
    db.add(application)
    db.add(external_record)
    db.flush()
    return external_record


def sync_red_flush_result(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Query Baiwang red-flush result and create the negative invoice record when final data is returned."""
    if not adjustment.external_serial_no and not adjustment.adjustment_no:
        raise AppError("BAIWANG-RED-QUERY-REQUEST-001", "红冲调整缺少百望流水号，无法查询", 400)
    request_id = uuid.uuid4().hex
    serial_no = adjustment.external_serial_no or adjustment.adjustment_no
    payload = _build_red_query_payload(application, adjustment)
    external_record = _create_external_record(
        db,
        application,
        adjustment=adjustment,
        operation_type="QUERY",
        serial_no=serial_no,
        request_id=request_id,
        request_payload=payload,
        operator_id=operator_id,
    )
    try:
        response = BaiwangInvoiceClient().query_invoice_result(payload, request_id=request_id)
        external_record.response_payload = response
        success = _extract_query_item(response, application)
        if success is None:
            if response.get("success") is True:
                _apply_red_flush_success(db, application, adjustment, {}, operator_id)
                red_application = _red_flush_application_for_adjustment(db, adjustment)
                if red_application is not None and not red_application.invoice_no:
                    sync_red_invoice_number(db, application, adjustment, operator_id=operator_id)
                external_record.status = "SUCCEEDED"
                external_record.completed_at = _now()
                db.add(application)
                db.add(adjustment)
                db.add(external_record)
                db.flush()
                return external_record
            code, message = _error_message(response)
            raise AppError(code or "BAIWANG-RED-QUERY-FAILED-001", message or "百望红冲结果查询未返回成功结果", 502)
        query_status = str(success.get("status") or "").strip()
        if query_status == "02":
            message = str(success.get("errorMessage") or success.get("statusMessage") or "百望红冲失败").strip()
            raise AppError("BAIWANG-RED-RESULT-FAILED", message, 502)
        if _is_invoice_result(success) or query_status == "01":
            _apply_red_flush_success(db, application, adjustment, success, operator_id)
            red_application = _red_flush_application_for_adjustment(db, adjustment)
            if red_application is not None and not red_application.invoice_no:
                sync_red_invoice_number(db, application, adjustment, operator_id=operator_id)
            external_record.status = "SUCCEEDED"
        else:
            adjustment.external_status = "PROCESSING"
            adjustment.external_error_code = None
            adjustment.external_error_message = None
            external_record.status = "PROCESSING"
        external_record.completed_at = _now()
    except AppError as exc:
        has_accepted_serial_no = bool(adjustment.external_serial_no)
        is_red_result_failed = exc.code == "BAIWANG-RED-RESULT-FAILED"
        adjustment.external_status = "FAILED" if is_red_result_failed else ("PROCESSING" if has_accepted_serial_no or exc.code == "BAIWANG-HTTP-001" else "FAILED")
        adjustment.external_error_code = exc.code
        adjustment.external_error_message = exc.message
        application.status = "PENDING_RED_FLUSH"
        application.red_flush_status = "PENDING_RED_FLUSH"
        application.external_error_code = exc.code
        application.external_error_message = exc.message
        application.exception_reason = exc.message if is_red_result_failed or not has_accepted_serial_no else None
        external_record.status = adjustment.external_status
        external_record.error_code = exc.code
        external_record.error_message = exc.message
        external_record.completed_at = _now()
    adjustment.updated_by = operator_id
    application.updated_by = operator_id
    external_record.updated_by = operator_id
    db.add(adjustment)
    db.add(application)
    db.add(external_record)
    db.flush()
    return external_record


def serialize_external_record(row: FinanceInvoiceExternalRecord) -> dict[str, Any]:
    """Serialize one Baiwang third-party record."""
    return {
        "id": row.id,
        "applicationId": row.application_id,
        "adjustmentId": row.adjustment_id,
        "operationType": row.operation_type,
        "externalPlatform": row.external_platform,
        "serialNo": row.serial_no,
        "requestId": row.request_id,
        "status": row.status,
        "errorCode": row.error_code,
        "errorMessage": row.error_message,
        "retryCount": row.retry_count,
        "submittedAt": row.submitted_at.isoformat() if row.submitted_at else None,
        "completedAt": row.completed_at.isoformat() if row.completed_at else None,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
    }


def _decode_callback_data(payload: dict[str, Any]) -> dict[str, Any]:
    """Return Baiwang callback business data from top-level data/response payload."""
    data = payload.get("data")
    if isinstance(data, str):
        text = data.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise AppError("BAIWANG-CALLBACK-DATA-001", "百望回调data不是合法JSON", 400) from exc
        if not isinstance(parsed, dict):
            raise AppError("BAIWANG-CALLBACK-DATA-002", "百望回调data必须是JSON对象", 400)
        return parsed
    if isinstance(data, dict):
        return data
    response = payload.get("response")
    if isinstance(response, dict):
        rows = response.get("success")
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            return rows[0]
        return response
    return payload


def _find_callback_external_record(
    db: Session,
    payload: dict[str, Any],
    data: dict[str, Any],
) -> FinanceInvoiceExternalRecord | None:
    """Find the latest external record matched by callback identifiers."""
    request_id = str(payload.get("requestId") or payload.get("request_id") or "").strip()
    serial_no = str(data.get("serialNo") or data.get("billNo") or payload.get("serialNo") or payload.get("serial_no") or "").strip()
    order_no = str(data.get("orderNo") or payload.get("orderNo") or payload.get("order_no") or "").strip()
    query = db.query(FinanceInvoiceExternalRecord)
    if request_id:
        matched = query.filter(FinanceInvoiceExternalRecord.request_id == request_id).order_by(FinanceInvoiceExternalRecord.id.desc()).first()
        if matched is not None:
            return matched
    if serial_no:
        matched = query.filter(FinanceInvoiceExternalRecord.serial_no == serial_no).order_by(FinanceInvoiceExternalRecord.id.desc()).first()
        if matched is not None:
            return matched
    if order_no:
        matched = query.filter(FinanceInvoiceExternalRecord.serial_no == order_no).order_by(FinanceInvoiceExternalRecord.id.desc()).first()
        if matched is not None:
            return matched
    return None


def _find_callback_application(db: Session, data: dict[str, Any], record: FinanceInvoiceExternalRecord | None) -> FinanceInvoiceApplication | None:
    """Find one invoice application matched by callback data."""
    if record is not None:
        return db.query(FinanceInvoiceApplication).filter(FinanceInvoiceApplication.id == record.application_id).first()
    order_no = str(data.get("orderNo") or "").strip()
    serial_no = str(data.get("serialNo") or data.get("billNo") or "").strip()
    invoice_type = str(data.get("invoiceType") or "").strip()
    if order_no:
        direct = (
            db.query(FinanceInvoiceApplication)
            .filter(FinanceInvoiceApplication.application_no == order_no, FinanceInvoiceApplication.is_deleted.is_(False))
            .first()
        )
        if direct is not None:
            return direct
        adjustment = (
            db.query(FinanceInvoiceAdjustmentRecord)
            .filter(FinanceInvoiceAdjustmentRecord.adjustment_no == order_no, FinanceInvoiceAdjustmentRecord.is_deleted.is_(False))
            .first()
        )
        if adjustment is not None:
            red_application = _red_flush_application_for_adjustment(db, adjustment)
            if red_application is not None:
                return red_application
            if invoice_type == "2":
                return db.query(FinanceInvoiceApplication).filter(FinanceInvoiceApplication.id == adjustment.application_id).first()
    if serial_no:
        return (
            db.query(FinanceInvoiceApplication)
            .filter(FinanceInvoiceApplication.external_serial_no == serial_no, FinanceInvoiceApplication.is_deleted.is_(False))
            .first()
        )
    return None


def _apply_callback_failure(application: FinanceInvoiceApplication, record: FinanceInvoiceExternalRecord | None, data: dict[str, Any]) -> None:
    """Apply one failed Baiwang callback result."""
    code = str(data.get("errorCode") or data.get("code") or "").strip() or "BAIWANG-CALLBACK-FAILED"
    message = str(data.get("errorMessage") or data.get("statusMessage") or data.get("message") or "百望开票回调失败").strip()
    application.external_status = "FAILED"
    application.external_error_code = code
    application.external_error_message = message
    application.exception_reason = message
    if application.status in {"PENDING_ISSUE", "PENDING_RED_FLUSH"}:
        application.status = "EXCEPTION"
    if record is not None:
        record.status = "FAILED"
        record.error_code = code
        record.error_message = message
        record.completed_at = _now()


def _apply_callback_success(db: Session, application: FinanceInvoiceApplication, record: FinanceInvoiceExternalRecord | None, data: dict[str, Any]) -> None:
    """Apply one successful Baiwang callback result to blue or red invoice records."""
    invoice_type = str(data.get("invoiceType") or "").strip()
    if record is not None and record.operation_type == "RED_FLUSH" and application.source_type != "RED_FLUSH":
        adjustment = db.query(FinanceInvoiceAdjustmentRecord).filter(FinanceInvoiceAdjustmentRecord.id == record.adjustment_id).first()
        if adjustment is not None:
            _apply_red_flush_success(db, application, adjustment, data, application.updated_by)
        application.external_status = "SUCCEEDED"
        application.external_error_code = None
        application.external_error_message = None
        application.exception_reason = None
    elif application.source_type == "RED_FLUSH" or invoice_type == "2":
        adjustment = None
        if application.source_table == "finance_invoice_adjustment_records" and application.source_id:
            adjustment = db.query(FinanceInvoiceAdjustmentRecord).filter(FinanceInvoiceAdjustmentRecord.id == application.source_id).first()
        elif record and record.adjustment_id:
            adjustment = db.query(FinanceInvoiceAdjustmentRecord).filter(FinanceInvoiceAdjustmentRecord.id == record.adjustment_id).first()
        if adjustment is not None:
            _apply_red_invoice_number(application, adjustment, data, application.updated_by)
        application.status = "RED_FLUSHED"
        application.issued_amount = application.invoice_amount
        application.issued_at = application.issued_at or _now()
        application.external_status = "SUCCEEDED"
        application.external_error_code = None
        application.external_error_message = None
        application.exception_reason = None
    else:
        _apply_issue_success(db, application, data, application.updated_by)
    if record is not None:
        record.status = "SUCCEEDED"
        record.completed_at = _now()


def handle_baiwang_invoice_callback(db: Session, payload: dict[str, Any], verify_token: str | None) -> dict[str, Any]:
    """Handle one idempotent Baiwang invoice callback."""
    client = BaiwangInvoiceClient()
    if not client.verify_callback(payload, verify_token):
        raise AppError("BAIWANG-CALLBACK-SIGN-001", "百望回调校验失败", 403)
    data = _decode_callback_data(payload)
    record = _find_callback_external_record(db, payload, data)
    application = _find_callback_application(db, data, record)
    if application is None:
        raise AppError("BAIWANG-CALLBACK-APPLICATION-404", "未找到百望回调对应的开票申请", 404)
    if record is not None:
        record.callback_payload = payload
    callback_type = str(payload.get("type") or "").strip()
    status = str(data.get("status") or "").strip()
    if (record is not None and record.status == "SUCCEEDED") and (application.invoice_no or callback_type != "01"):
        db.add(record)
        db.commit()
        return {"success": True, "code": "0", "message": "success"}
    if callback_type == "02" or status == "02":
        _apply_callback_failure(application, record, data)
    else:
        _apply_callback_success(db, application, record, data)
    if record is not None:
        db.add(record)
    db.add(application)
    db.commit()
    return {"success": True, "code": "0", "message": "success"}
