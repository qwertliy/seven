from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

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


TRAINING_GOODS_NAME = "*非学历教育服务*培训费"
TRAINING_GOODS_RED_FALLBACK_NAME = "培训费"


def _now() -> datetime:
    """Return one timezone-aware current timestamp."""
    return datetime.now(UTC)


def _money(value: object | None) -> Decimal:
    """Normalize one value to a two-decimal monetary amount."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _money_text(value: Decimal) -> str:
    """Return one plain two-decimal money string."""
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
    """Return one plain tax-rate string."""
    return format(Decimal(str(value or 0)).normalize(), "f")


def _local_datetime_text(value: datetime | None = None) -> str:
    """Return one local datetime text."""
    target = value or _now()
    return target.strftime("%Y-%m-%d %H:%M:%S")


def _subject_snapshot(application: FinanceInvoiceApplication) -> dict[str, Any]:
    """Return the structured invoice subject snapshot or fail clearly."""
    snapshot = application.invoice_subject_snapshot if isinstance(application.invoice_subject_snapshot, dict) else {}
    if not snapshot.get("sellerTaxNo"):
        raise AppError("INVOICE-SUBJECT-001", "开票主体未配置纳税人识别号", 400)
    if not snapshot.get("goodsCode"):
        raise AppError("INVOICE-SUBJECT-002", "开票主体未配置培训费税收分类编码", 400)
    if Decimal(str(snapshot.get("defaultTaxRate") or 0)) < Decimal("0"):
        raise AppError("INVOICE-SUBJECT-003", "开票主体税率配置无效", 400)
    return snapshot


def _invoice_download_url(success: dict[str, Any]) -> str | None:
    """Return the best default download URL from one invoice success payload."""
    for key in ("invoicePdfFileUrl", "invoiceFileUrl", "pdfUrl", "eInvoiceUrl", "invoiceImageUrl", "invoiceXmlFileUrl", "xmlFileUrl", "ofdFileUrl"):
        value = str(success.get(key) or "").strip()
        if value:
            return value
    return None


def _first_invoice_file_url(success: dict[str, Any], *keys: str) -> str:
    """Return the first non-empty invoice file URL from known platform aliases."""
    for key in keys:
        value = str(success.get(key) or "").strip()
        if value:
            return value
    return ""


def _invoice_file_assets(success: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize invoice file urls into a reusable file asset list."""
    file_specs = [
        ("invoicePdfFileUrl", "发票PDF", "PDF", ("invoicePdfFileUrl", "pdfUrl", "eInvoiceUrl")),
        ("invoiceImageUrl", "发票图片", "IMAGE", ("invoiceImageUrl",)),
        ("invoiceXmlFileUrl", "发票XML", "XML", ("invoiceXmlFileUrl", "xmlFileUrl")),
        ("ofdFileUrl", "发票OFD", "OFD", ("ofdFileUrl",)),
        ("invoiceFileUrl", "原始文件", "FILE", ("invoiceFileUrl",)),
    ]
    assets: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for source_key, name, file_type, aliases in file_specs:
        value = _first_invoice_file_url(success, *aliases)
        if not value or value in seen_urls:
            continue
        seen_urls.add(value)
        assets.append({"name": name, "url": value, "type": file_type, "sourceKey": source_key})
    default_url = _invoice_download_url(success)
    if default_url and default_url not in seen_urls:
        assets.append({"name": "发票文件", "url": default_url, "type": "FILE", "sourceKey": "eInvoiceUrl"})
    return assets


def _amounts(amount: object, tax_rate: object) -> tuple[Decimal, Decimal, Decimal]:
    """Split one tax-inclusive amount into price, tax and price-tax total."""
    total = _money(amount)
    rate = Decimal(str(tax_rate or 0))
    price = (total / (Decimal("1") + rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tax = (total - price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return price, tax, total


def _invoice_type_code(application: FinanceInvoiceApplication, snapshot: dict[str, Any]) -> str:
    """Resolve the configured invoice type code."""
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


def _first_detail_from_key(payload: dict[str, Any], *keys: str) -> dict[str, Any]:
    """Return the first detail row from one of the known detail-list keys."""
    for key in keys:
        details = payload.get(key)
        if isinstance(details, list) and details and isinstance(details[0], dict):
            return details[0]
    return {}


def _first_invoice_detail_from_response_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Return the first invoice detail row from one stored response payload."""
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
        detail = _first_detail_from_key(row, "invoiceDetailList", "invoiceDetail")
        if detail:
            return detail
    return {}


def _first_invoice_detail_from_request_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Return the first invoice detail row from one stored issue request payload."""
    if not isinstance(payload, dict):
        return {}
    return _first_detail_from_key(payload, "invoiceDetail", "invoiceDetailList", "details")


def _invoice_detail_from_application_items(db: Session, application: FinanceInvoiceApplication) -> dict[str, Any]:
    """Build one invoice detail fallback from local application item snapshots."""
    item = (
        db.query(FinanceInvoiceApplicationItem)
        .filter(
            FinanceInvoiceApplicationItem.application_id == application.id,
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApplicationItem.id.asc())
        .first()
    )
    if item is None:
        return {}
    item_snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
    invoice_info = item_snapshot.get("invoiceInfo") if isinstance(item_snapshot.get("invoiceInfo"), dict) else {}
    snapshot = application.invoice_subject_snapshot if isinstance(application.invoice_subject_snapshot, dict) else {}
    product_name = str(
        invoice_info.get("goodsName")
        or invoice_info.get("projectName")
        or invoice_info.get("itemName")
        or item.product_name_snapshot
        or TRAINING_GOODS_NAME
    ).strip()
    if product_name and not product_name.startswith("*") and product_name != TRAINING_GOODS_NAME:
        product_name = f"*非学历教育服务*{product_name}"
    return {
        "detailRowNo": "1",
        "billSourceId": "1",
        "goodsName": product_name or TRAINING_GOODS_NAME,
        "revenueCode": snapshot.get("goodsCode"),
        "specification": snapshot.get("specification") or "培训费",
        "units": snapshot.get("units") or "次",
        "quantity": _application_invoice_quantity(db, application),
        "taxRate": snapshot.get("defaultTaxRate"),
    }


def _invoice_detail_from_issue_request(db: Session, application: FinanceInvoiceApplication) -> dict[str, Any]:
    """Return the first invoice detail row from the original platform issue request."""
    record = (
        db.query(FinanceInvoiceExternalRecord)
        .filter(
            FinanceInvoiceExternalRecord.application_id == application.id,
            FinanceInvoiceExternalRecord.operation_type == "ISSUE",
            FinanceInvoiceExternalRecord.request_payload.isnot(None),
        )
        .order_by(FinanceInvoiceExternalRecord.id.asc())
        .first()
    )
    if record is None:
        return {}
    return _first_invoice_detail_from_request_payload(record.request_payload)


def _normalize_original_invoice_detail(detail: dict[str, Any]) -> dict[str, Any]:
    """Normalize known issue-detail aliases to the names used by red-flush builders."""
    if not detail:
        return {}
    normalized = dict(detail)
    alias_map = {
        "amount": ("amount", "goodsTotalPrice"),
        "taxAmount": ("taxAmount", "goodsTotalTax"),
        "quantity": ("quantity", "goodsQuantity"),
        "price": ("price", "goodsPrice"),
        "taxRate": ("taxRate", "taxRateValue"),
        "goodsName": ("goodsName", "projectName", "itemName"),
        "revenueCode": ("revenueCode", "goodsCode", "taxClassificationCode"),
        "specification": ("specification", "specificationModel"),
        "units": ("units", "unit"),
    }
    for target, aliases in alias_map.items():
        if normalized.get(target) not in (None, ""):
            continue
        for alias in aliases:
            value = detail.get(alias)
            if value not in (None, ""):
                normalized[target] = value
                break
    if normalized.get("originaldetailRowNo") in (None, ""):
        normalized["originaldetailRowNo"] = normalized.get("detailRowNo") or normalized.get("goodsLineNo") or "1"
    return normalized


def _original_invoice_detail_snapshot(db: Session, application: FinanceInvoiceApplication) -> dict[str, Any]:
    """Return the best available original blue invoice detail for fast red matching."""
    source_snapshot = application.source_snapshot if isinstance(application.source_snapshot, dict) else {}
    details = source_snapshot.get("invoiceDetailList")
    if isinstance(details, list) and details and isinstance(details[0], dict):
        return _normalize_original_invoice_detail(details[0])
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
        detail = _first_invoice_detail_from_response_payload(record.response_payload)
        if detail:
            return _normalize_original_invoice_detail(detail)
    detail = _invoice_detail_from_issue_request(db, application)
    if detail:
        return _normalize_original_invoice_detail(detail)
    return _normalize_original_invoice_detail(_invoice_detail_from_application_items(db, application))


def _detail_money(detail: dict[str, Any], key: str) -> Decimal:
    """Return a positive money value from one invoice detail field."""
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
    external_platform: str = "FAPIAOYUN",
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


def _apply_submit_accepted(
    application: FinanceInvoiceApplication,
    success: dict[str, Any],
    operator_id: int | None,
) -> None:
    """Mark an invoice application as accepted by the platform but not yet issued."""
    serial_no = str(success.get("serialNo") or "").strip()
    if serial_no:
        application.external_serial_no = serial_no
    application.external_status = "PROCESSING"
    application.external_error_code = None
    application.external_error_message = None
    application.exception_reason = None
    application.updated_by = operator_id


def _apply_issue_success(db: Session, application: FinanceInvoiceApplication, success: dict[str, Any], operator_id: int | None) -> None:
    """Apply one successful positive invoice result."""
    application.invoice_code = str(success.get("invoiceCode") or "") or application.invoice_code
    application.invoice_no = str(success.get("invoiceNo") or success.get("digitInvoiceNo") or success.get("electronicInvoiceNo") or "") or application.invoice_no
    application.external_serial_no = str(success.get("serialNo") or "") or application.external_serial_no
    application.issued_amount = application.invoice_amount
    application.issued_at = _now()
    application.issuer_id = operator_id
    application.status = "ISSUED"
    application.external_status = "SUCCEEDED"
    application.e_invoice_url = _invoice_download_url(success)
    application.invoice_qr_code = str(success.get("invoiceQrCode") or "") or None
    application.invoice_files = _invoice_file_assets(success)
    details = success.get("invoiceDetailList")
    if isinstance(details, list) and details:
        source_snapshot = application.source_snapshot if isinstance(application.source_snapshot, dict) else {}
        application.source_snapshot = {**source_snapshot, "invoiceDetailList": details}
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
            raise AppError("INVOICE-RED-FLUSH-ALLOCATE-001", "红冲金额超过退费关联订单的剩余有效开票金额", 409)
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
        raise AppError("INVOICE-RED-FLUSH-ALLOCATE-002", "红冲金额超过发票剩余有效金额", 409)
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
    row.external_platform = str(success.get("externalPlatform") or source.external_platform or "FAPIAOYUN")
    row.external_serial_no = adjustment.external_serial_no
    row.external_request_id = adjustment.external_request_id
    row.external_status = adjustment.external_status
    row.external_error_code = adjustment.external_error_code
    row.external_error_message = adjustment.external_error_message
    row.exception_reason = adjustment.external_error_message if status == "EXCEPTION" else None
    row.e_invoice_url = _invoice_download_url(success)
    row.pdf_status = "PDF_READY" if row.e_invoice_url else ("NOT_REQUESTED" if status == "RED_FLUSHED" else "PDF_PENDING")
    row.pdf_fetched_at = _now() if row.e_invoice_url else None
    row.invoice_files = _invoice_file_assets(success)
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
        "invoiceDetailList": source_snapshot.get("invoiceDetailList"),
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
    """Apply red invoice number fields returned by the platform."""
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
    application.e_invoice_url = _invoice_download_url(success) or application.e_invoice_url
    invoice_files = _invoice_file_assets(success)
    if invoice_files:
        application.invoice_files = invoice_files
    application.pdf_status = "PDF_READY" if application.e_invoice_url else application.pdf_status
    application.pdf_fetched_at = _now() if application.e_invoice_url else application.pdf_fetched_at
    application.updated_by = operator_id
    adjustment.external_status = "SUCCEEDED"
    adjustment.external_error_code = None
    adjustment.external_error_message = None
    adjustment.updated_by = operator_id



def _apply_red_flush_success(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    success: dict[str, Any],
    operator_id: int | None,
) -> None:
    """Apply one successful red-flush result exactly once."""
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



def serialize_external_record(row: FinanceInvoiceExternalRecord) -> dict[str, Any]:
    """Serialize one invoice platform third-party record."""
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
