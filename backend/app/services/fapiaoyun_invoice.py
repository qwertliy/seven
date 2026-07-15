from __future__ import annotations

from typing import Any
import uuid
from decimal import Decimal, InvalidOperation
import random
import time

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.business import FinanceInvoiceAdjustmentRecord, FinanceInvoiceApplication, FinanceInvoiceExternalRecord
from app.services.fapiaoyun_invoice_client import FapiaoyunInvoiceClient
from app.services.invoice_common import (
    TRAINING_GOODS_NAME,
    _amounts,
    _apply_issue_success,
    _apply_red_flush_success,
    _apply_red_invoice_number,
    _apply_submit_accepted,
    _application_invoice_quantity,
    _create_external_record,
    _create_red_flush_application,
    _find_callback_application,
    _find_callback_external_record,
    _money,
    _original_invoice_detail_snapshot,
    _now,
    _red_flush_application_for_adjustment,
    _rate_text,
    _subject_snapshot,
)


def _client() -> FapiaoyunInvoiceClient:
    """Return one Fapiaoyun platform client."""
    return FapiaoyunInvoiceClient()


def _external_platform() -> str:
    """Return current external platform label."""
    return "FAPIAOYUN"


def _invoice_type_code(application: FinanceInvoiceApplication) -> str:
    """Return the Fapiaoyun invoice type code for one application."""
    return "01" if application.invoice_type == "SPECIAL" else "02"


def _fpy_now_text() -> str:
    """Return one local datetime text for Fapiaoyun requests."""
    from datetime import datetime

    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _fpy_request_id() -> str:
    """Return one 16-digit Fapiaoyun request id."""
    return f"{int(time.time() * 1000)}{random.randint(0, 999):03d}"


def _build_fpy_buyer_property(application: FinanceInvoiceApplication) -> int:
    """Return the buyer property expected by Fapiaoyun."""
    return 0 if application.title_type == "ENTERPRISE" else 1


def _fpy_subject_snapshot(application: FinanceInvoiceApplication) -> dict[str, Any]:
    """Return and validate one Fapiaoyun invoice subject snapshot."""
    snapshot = _subject_snapshot(application)
    required_fields = [
        ("subjectName", "开票主体未配置销方名称"),
        ("drawer", "开票主体未配置开票人"),
    ]
    for field, message in required_fields:
        if not str(snapshot.get(field) or "").strip():
            raise AppError(f"FAPIAOYUN-INVOICE-SUBJECT-{field.upper()}", message, 400)
    return snapshot


def _fpy_is_full_red_flush(application: FinanceInvoiceApplication, adjustment: FinanceInvoiceAdjustmentRecord) -> bool:
    """Return whether the red flush covers the remaining issued amount."""
    issued_amount = _money(application.issued_amount or application.invoice_amount)
    red_flushed_amount = _money(application.red_flushed_amount)
    remaining_amount = max(issued_amount - red_flushed_amount, Decimal("0.00"))
    if remaining_amount <= Decimal("0.00"):
        remaining_amount = _money(application.invoice_amount)
    return _money(adjustment.amount) >= remaining_amount


def _fpy_red_reason(
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    goods_code: str | None = None,
    *,
    is_full_red_flush: bool | None = None,
) -> str:
    """Map local red reason to the Fapiaoyun direct-red code."""
    raw = str(adjustment.red_issue_reason or application.red_issue_reason or "").strip()
    mapping = {
        "1": "02",
        "2": "01",
        "3": "03",
        "4": "04",
        "01": "01",
        "02": "02",
        "03": "03",
        "04": "04",
    }
    mapped = mapping.get(raw)
    full_red_flush = _fpy_is_full_red_flush(application, adjustment) if is_full_red_flush is None else is_full_red_flush
    is_service_goods = str(goods_code or "").strip().startswith("3")
    if is_service_goods and full_red_flush:
        return "01"
    if not mapped:
        return "01" if full_red_flush else ("03" if is_service_goods else "02")
    if is_service_goods and mapped == "02":
        return "01" if full_red_flush else "03"
    if mapped == "01" and not full_red_flush:
        return "03" if is_service_goods else "02"
    return mapped


def _fpy_response_data(response: dict[str, Any]) -> dict[str, Any] | list[dict[str, Any]] | None:
    """Return the decoded Fapiaoyun business data."""
    data = response.get("decodedData")
    if isinstance(data, dict):
        return data
    if isinstance(data, list):
        rows = [row for row in data if isinstance(row, dict)]
        return rows if rows else None
    raw_data = response.get("data")
    if isinstance(raw_data, dict):
        return raw_data
    if isinstance(raw_data, list):
        rows = [row for row in raw_data if isinstance(row, dict)]
        return rows if rows else None
    if isinstance(raw_data, str):
        serial_no = raw_data.strip()
        return {"serialNo": serial_no} if serial_no else None
    return None


def _fpy_first_row(response: dict[str, Any]) -> dict[str, Any]:
    """Return the first decoded Fapiaoyun row."""
    data = _fpy_response_data(response)
    if isinstance(data, dict):
        return data
    if isinstance(data, list) and data:
        return data[0]
    return {}


def _fpy_error_message(response: dict[str, Any]) -> tuple[str | None, str | None]:
    """Extract one Fapiaoyun error code and message."""
    code = str(response.get("errorCode") or response.get("code") or "").strip()
    message = str(response.get("message") or response.get("errorMessage") or response.get("statusMessage") or "").strip()
    return code or None, message or None


def _fpy_rows(response: dict[str, Any]) -> list[dict[str, Any]]:
    """Return all decoded Fapiaoyun business rows."""
    data = _fpy_response_data(response)
    rows: list[dict[str, Any]] = []
    if isinstance(data, dict):
        invoice_list = data.get("invoiceList")
        if isinstance(invoice_list, list):
            rows.extend([row for row in invoice_list if isinstance(row, dict)])
        else:
            rows.append(data)
    elif isinstance(data, list):
        for row in data:
            if not isinstance(row, dict):
                continue
            invoice_list = row.get("invoiceList")
            if isinstance(invoice_list, list):
                rows.extend([item for item in invoice_list if isinstance(item, dict)])
            else:
                rows.append(row)
    return rows


def _fpy_first_business_row(response: dict[str, Any]) -> dict[str, Any]:
    """Return the first decoded Fapiaoyun business row."""
    rows = _fpy_rows(response)
    return rows[0] if rows else {}


def _fpy_invoice_file_url(row: dict[str, Any]) -> str:
    """Return the best electronic invoice file URL from one Fapiaoyun row."""
    return str(
        row.get("invoicePdfFileUrl")
        or row.get("invoiceFileUrl")
        or row.get("pdfUrl")
        or row.get("eInvoiceUrl")
        or row.get("invoiceImageUrl")
        or row.get("ofdFileUrl")
        or row.get("xmlFileUrl")
        or row.get("invoiceXmlFileUrl")
        or ""
    ).strip()


def _fpy_normalize_issue_row(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize one Fapiaoyun blue invoice row to the shared success shape."""
    invoice_url = _fpy_invoice_file_url(row)
    return {
        "serialNo": str(row.get("serialNo") or row.get("billNo") or row.get("orderNo") or "").strip(),
        "invoiceCode": str(row.get("invoiceCode") or "").strip(),
        "invoiceNo": str(row.get("invoiceNum") or row.get("invoiceNo") or row.get("electronicInvoiceNo") or "").strip(),
        "digitInvoiceNo": str(row.get("invoiceNum") or row.get("invoiceNo") or "").strip(),
        "electronicInvoiceNo": str(row.get("invoiceNum") or row.get("invoiceNo") or "").strip(),
        "eInvoiceUrl": invoice_url,
        "pdfUrl": str(row.get("invoicePdfFileUrl") or row.get("pdfUrl") or row.get("eInvoiceUrl") or "").strip(),
        "invoiceFileUrl": str(row.get("invoiceFileUrl") or "").strip(),
        "invoiceImageUrl": str(row.get("invoiceImageUrl") or "").strip(),
        "invoicePdfFileUrl": str(row.get("invoicePdfFileUrl") or row.get("pdfUrl") or row.get("eInvoiceUrl") or "").strip(),
        "invoiceXmlFileUrl": str(row.get("invoiceXmlFileUrl") or row.get("xmlFileUrl") or "").strip(),
        "xmlFileUrl": str(row.get("xmlFileUrl") or "").strip(),
        "ofdFileUrl": str(row.get("ofdFileUrl") or "").strip(),
        "invoiceTime": str(row.get("invoiceDate") or "").strip(),
        "invoiceStatus": str(row.get("invoiceStatus") or row.get("status") or "").strip(),
        "issueErrorMessage": str(row.get("issueErrorMessage") or "").strip(),
        "errorCode": str(row.get("errorCode") or row.get("code") or "").strip(),
        "errorMessage": str(row.get("errorMessage") or row.get("message") or "").strip(),
        "statusMessage": str(row.get("statusMessage") or "").strip(),
        "invoiceDetailList": row.get("invoiceDetail") or row.get("invoiceDetailList") or [],
    }


def _fpy_normalize_red_row(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize one Fapiaoyun red invoice row to the shared success shape."""
    normalized = _fpy_normalize_issue_row(row)
    normalized["redInfoSerialNo"] = str(row.get("redInfoBillNo") or "").strip()
    normalized["redConfirmSerialNo"] = str(row.get("govRedConfirmBillUuid") or "").strip()
    normalized["invoiceNo"] = normalized["invoiceNo"] or str(row.get("originalInvoiceNumber") or "").strip()
    normalized["digitInvoiceNo"] = normalized["digitInvoiceNo"] or normalized["invoiceNo"]
    return normalized


def _fpy_business_response(response: dict[str, Any]) -> dict[str, Any]:
    """Return the first row-style response payload or an empty dict."""
    row = _fpy_first_business_row(response)
    if not row:
        return {}
    return row


def _fpy_callback_log_payload(payload: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    """Return callback payload with decoded Fapiaoyun business data attached for diagnostics."""
    return {**payload, "decodedData": data}


def _fpy_preserve_request_serial_no(success: dict[str, Any], serial_no: str) -> dict[str, Any]:
    """Return success payload without replacing request serial number with Fapiaoyun message text."""
    normalized = dict(success)
    response_serial_no = str(normalized.get("serialNo") or "").strip()
    if not response_serial_no or response_serial_no != serial_no:
        normalized["serialNo"] = serial_no
    return normalized


def _fpy_red_query_payload(
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    red_application: FinanceInvoiceApplication | None = None,
) -> tuple[str, dict[str, Any]]:
    """Return Fapiaoyun query conditions for one red invoice request."""
    serial_no = (
        str((red_application.external_serial_no if red_application else "") or adjustment.external_serial_no or adjustment.adjustment_no or "")
        .strip()
    )
    snapshot = _subject_snapshot(application)
    payload: dict[str, Any] = {
        "sellerTaxpayerId": snapshot.get("sellerTaxNo") or application.tax_no,
        "serialNo": serial_no,
    }
    red_invoice_no = str((red_application.invoice_no if red_application else "") or adjustment.adjustment_invoice_no or "").strip()
    if red_invoice_no:
        payload["invoiceNum"] = red_invoice_no
    return serial_no, {key: value for key, value in payload.items() if value not in (None, "", [])}


def _fpy_is_invoice_not_found_message(message: str | None) -> bool:
    """Return whether one message says the queried invoice is not found."""
    text = str(message or "")
    return "发票不存在" in text or ("发票" in text and "不存在" in text)


def _apply_fpy_red_invoice_result(
    red_application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    success: dict[str, Any],
    operator_id: int | None,
) -> None:
    """Apply one Fapiaoyun red invoice result to the standalone red invoice application."""
    _apply_red_invoice_number(red_application, adjustment, success, operator_id)
    red_application.status = "RED_FLUSHED"
    red_application.issued_amount = red_application.invoice_amount
    red_application.issued_at = red_application.issued_at or _now()
    red_application.external_platform = _external_platform()
    red_application.external_status = "SUCCEEDED"
    red_application.external_error_code = None
    red_application.external_error_message = None
    red_application.exception_reason = None


def _fpy_success_payload(response: dict[str, Any], *, red: bool = False) -> dict[str, Any] | None:
    """Return the normalized Fapiaoyun success payload."""
    row = _fpy_first_business_row(response)
    if not row:
        if str(response.get("errorCode") or response.get("code") or "").strip() == "0" and (
            response.get("status") is True or response.get("success") is True
        ):
            data = response.get("data")
            if isinstance(data, str) and data.strip():
                return {"serialNo": data.strip()}
        return None
    return _fpy_normalize_red_row(row) if red else _fpy_normalize_issue_row(row)


def _build_fpy_invoice_detail(db: Session, application: FinanceInvoiceApplication) -> list[dict[str, Any]]:
    """Build the Fapiaoyun invoice detail list."""
    snapshot = _subject_snapshot(application)
    price, tax, _total = _amounts(application.invoice_amount, snapshot.get("defaultTaxRate"))
    quantity = Decimal(str(_application_invoice_quantity(db, application)))
    unit_price = (price / quantity).quantize(Decimal("0.00000001"))
    return [
        {
            "lineProperty": "0",
            "billSourceId": "1",
            "goodsName": TRAINING_GOODS_NAME,
            "revenueCode": snapshot.get("goodsCode"),
            "specification": snapshot.get("specification") or "培训费",
            "units": snapshot.get("units") or "次",
            "quantity": float(quantity),
            "price": float(unit_price),
            "amount": float(price),
            "taxRate": _rate_text(snapshot.get("defaultTaxRate")),
            "taxAmount": float(tax),
            "includeTaxFlag": 1,
        }
    ]


def _build_fpy_red_invoice_detail(db: Session, application: FinanceInvoiceApplication, adjustment: FinanceInvoiceAdjustmentRecord) -> list[dict[str, Any]]:
    """Build the Fapiaoyun red invoice detail list."""
    snapshot = _subject_snapshot(application)
    original_detail = _original_invoice_detail_snapshot(db, application)
    red_amount = _money(adjustment.amount)
    price, tax, _total = _amounts(red_amount, snapshot.get("defaultTaxRate"))
    try:
        quantity = Decimal(str(original_detail.get("quantity") or 1))
    except (InvalidOperation, ValueError):
        quantity = Decimal("1")
    red_quantity = -abs(quantity)
    row_no = str(
        original_detail.get("originaldetailRowNo")
        or original_detail.get("detailRowNo")
        or original_detail.get("goodsLineNo")
        or (int(original_detail.get("originalSeq")) + 1 if str(original_detail.get("originalSeq") or "").isdigit() else "")
        or "1"
    ).strip()
    try:
        row_no_num = int(row_no)
    except ValueError:
        row_no_num = 1
    return [
        {
            "lineProperty": "0",
            "originalSeq": max(row_no_num - 1, 0),
            "originaldetailRowNo": row_no,
            "billSourceId": str(original_detail.get("billSourceId") or ""),
            "goodsName": original_detail.get("goodsName") or TRAINING_GOODS_NAME,
            "revenueCode": original_detail.get("revenueCode") or snapshot.get("goodsCode"),
            "specification": original_detail.get("specification") or snapshot.get("specification") or "培训费",
            "units": original_detail.get("units") or snapshot.get("units") or "次",
            "quantity": float(red_quantity),
            "price": float(original_detail.get("price") or abs(price)),
            "amount": float(-price),
            "taxRate": _rate_text(original_detail.get("taxRate") or snapshot.get("defaultTaxRate")),
            "taxAmount": float(-tax),
        }
    ]


def _fpy_original_invoice_amounts(application: FinanceInvoiceApplication, original_detail: dict[str, Any], tax_rate: object) -> tuple[Decimal, Decimal]:
    """Return the original blue invoice price and tax amounts."""
    def detail_money(*keys: str) -> Decimal:
        for key in keys:
            value = original_detail.get(key)
            if value not in (None, ""):
                return abs(_money(value))
        return Decimal("0.00")

    price = detail_money("amount", "goodsTotalPrice")
    tax = detail_money("taxAmount", "goodsTotalTax")
    if price > Decimal("0.00"):
        return price, tax
    original_total = _money(application.issued_amount or application.invoice_amount)
    price, tax, _total = _amounts(original_total, tax_rate)
    return price, tax


def _build_fpy_issue_payload(db: Session, application: FinanceInvoiceApplication) -> dict[str, Any]:
    """Build one Fapiaoyun blue-invoice payload."""
    snapshot = _fpy_subject_snapshot(application)
    buyer_mobile = application.buyer_mobile or application.student_mobile_snapshot
    buyer_email = application.buyer_email
    payload: dict[str, Any] = {
        "serialNo": application.external_serial_no or application.application_no,
        "orgCode": snapshot.get("orgCode"),
        "invoiceProperty": 0,
        "invoiceType": _invoice_type_code(application),
        "account": snapshot.get("account"),
        "sellerName": snapshot.get("sellerName") or snapshot.get("subjectName"),
        "sellerTaxpayerId": snapshot.get("sellerTaxNo"),
        "sellerBank": snapshot.get("sellerBankName"),
        "sellerBankAccount": snapshot.get("sellerBankAccount"),
        "sellerAddress": snapshot.get("sellerAddress"),
        "sellerTel": snapshot.get("sellerPhone"),
        "drawer": snapshot.get("drawer"),
        "payee": snapshot.get("payee"),
        "reviewer": snapshot.get("checker"),
        "buyerName": application.invoice_title,
        "buyerTaxpayerId": application.tax_no,
        "buyerProperty": _build_fpy_buyer_property(application),
        "buyerAddress": application.buyer_address,
        "buyerTel": application.buyer_phone,
        "buyerBank": application.buyer_bank_name,
        "buyerBankAccount": application.buyer_bank_account,
        "buyerEmail": application.buyer_email,
        "buyerRecipientPhone": buyer_mobile,
        "buyerRecipientMail": buyer_email,
        "invoiceDetail": _build_fpy_invoice_detail(db, application),
        "autoInvoice": "1",
        "lineProperty": "0",
    }
    if application.title_type == "PERSONAL":
        payload["buyerCredentialsType"] = "201"
        payload["buyerCredentialsNo"] = application.person_id_no
        payload["naturalMark"] = "1"
    else:
        payload["naturalMark"] = "0"
    if application.remark:
        payload["remark"] = application.remark
    return {key: value for key, value in payload.items() if value not in (None, "", [])}


def _build_fpy_red_flush_payload(db: Session, application: FinanceInvoiceApplication, adjustment: FinanceInvoiceAdjustmentRecord) -> dict[str, Any]:
    """Build one Fapiaoyun red-flush payload."""
    snapshot = _fpy_subject_snapshot(application)
    original_detail = _original_invoice_detail_snapshot(db, application)
    goods_code = str(original_detail.get("revenueCode") or original_detail.get("goodsCode") or snapshot.get("goodsCode") or "").strip()
    original_price, original_tax = _fpy_original_invoice_amounts(application, original_detail, snapshot.get("defaultTaxRate"))
    is_full_red_flush = _fpy_is_full_red_flush(application, adjustment)
    payload: dict[str, Any] = {
        "serialNo": adjustment.external_serial_no or adjustment.adjustment_no,
        "orgCode": snapshot.get("orgCode"),
        "invoiceType": _invoice_type_code(application),
        "account": snapshot.get("account"),
        "sellerName": snapshot.get("sellerName") or snapshot.get("subjectName"),
        "sellerTaxpayerId": snapshot.get("sellerTaxNo"),
        "drawer": snapshot.get("drawer"),
        "invoiceNum": application.invoice_no,
        "invoiceCode": application.invoice_code,
        "originalIssueTime": application.issued_at.strftime("%Y-%m-%d %H:%M:%S") if application.issued_at else None,
        "originalInvoiceAmount": float(original_price),
        "originalTotalTaxAmount": float(original_tax),
        "redReason": _fpy_red_reason(application, adjustment, goods_code, is_full_red_flush=is_full_red_flush),
        "govRedConfirmBillUuid": application.red_confirm_uuid or None,
        "redInfoBillNo": application.red_info_no or None,
        "autoInvoice": "1",
        "lineProperty": "0",
    }
    if not is_full_red_flush:
        payload["invoiceDetail"] = _build_fpy_red_invoice_detail(db, application, adjustment)
    if application.remark:
        payload["remark"] = application.remark
    return {key: value for key, value in payload.items() if value not in (None, "", [])}


def _call_issue(db: Session, application: FinanceInvoiceApplication, *, operator_id: int | None = None) -> FinanceInvoiceExternalRecord:
    """Call the Fapiaoyun issue interface and persist results."""
    if application.status == "ISSUED":
        raise AppError("FAPIAOYUN-INVOICE-ISSUED-001", "开票申请已经开票成功", 409)
    if application.external_status in {"SUBMITTING", "PROCESSING", "SUCCEEDED"}:
        raise AppError("FAPIAOYUN-INVOICE-IDEMPOTENT-001", "开票申请正在处理或已成功", 409)
    request_id = _fpy_request_id()
    serial_no = application.external_serial_no or application.application_no
    application.external_platform = _external_platform()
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
        external_platform=_external_platform(),
    )
    try:
        payload = _build_fpy_issue_payload(db, application)
        external_record.request_payload = payload
        response = _client().issue_invoice(payload, request_id=request_id)
        external_record.response_payload = response
        success = _fpy_success_payload(response)
        if success is None:
            code, message = _fpy_error_message(response)
            if str(code or "").strip() == "0" and (response.get("status") is True or response.get("success") is True):
                success = {"serialNo": str(response.get("data") or "").strip()}
            else:
                raise AppError(code or "FAPIAOYUN-INVOICE-FAILED-001", message or "发票云开票未返回成功结果", 502)
        if success.get("invoiceNo") or success.get("invoiceCode") or success.get("eInvoiceUrl") or success.get("pdfUrl"):
            _apply_issue_success(db, application, success, operator_id)
            external_record.status = "SUCCEEDED"
        else:
            _apply_submit_accepted(application, success, operator_id)
            external_record.status = "PROCESSING"
        external_record.completed_at = _now()
    except AppError as exc:
        application.status = "EXCEPTION"
        application.external_status = "PROCESSING" if exc.code == "FAPIAOYUN-HTTP-001" else "FAILED"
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


def _call_red_flush(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Call the Fapiaoyun red-flush interface and persist results."""
    if adjustment.status == "DONE" or adjustment.external_status == "SUCCEEDED":
        raise AppError("FAPIAOYUN-RED-FLUSH-DONE-001", "红冲调整已经处理成功", 409)
    if adjustment.external_status in {"SUBMITTING", "PROCESSING"}:
        raise AppError("FAPIAOYUN-RED-FLUSH-IDEMPOTENT-001", "红冲调整正在处理中", 409)
    request_id = _fpy_request_id()
    serial_no = adjustment.adjustment_no
    adjustment.external_serial_no = serial_no
    adjustment.external_request_id = request_id
    adjustment.external_status = "SUBMITTING"
    adjustment.red_issue_reason = "01"
    adjustment.updated_by = operator_id
    db.add(adjustment)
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
        external_platform=_external_platform(),
    )
    try:
        payload = _build_fpy_red_flush_payload(db, application, adjustment)
        external_record.request_payload = payload
        response = _client().red_flush_invoice(payload, request_id=request_id)
        external_record.response_payload = response
        success = _fpy_success_payload(response, red=True)
        if success is None:
            code, message = _fpy_error_message(response)
            raise AppError(code or "FAPIAOYUN-RED-FLUSH-FAILED-001", message or "发票云红冲未返回成功结果", 502)
        success = _fpy_preserve_request_serial_no(success, serial_no)
        if "serialNo" in success:
            adjustment.external_serial_no = str(success.get("serialNo") or "").strip() or adjustment.external_serial_no
        _apply_red_flush_success(db, application, adjustment, success, operator_id)
        red_application = _red_flush_application_for_adjustment(db, adjustment)
        if red_application is not None and not red_application.invoice_no:
            red_application.external_platform = _external_platform()
            red_application.external_status = "PROCESSING"
            red_application.external_error_code = None
            red_application.external_error_message = None
            red_application.exception_reason = None
            db.add(red_application)
        if red_application is not None:
            red_application.external_platform = _external_platform()
            db.add(red_application)
        external_record.status = "SUCCEEDED"
        external_record.completed_at = _now()
    except AppError as exc:
        adjustment.status = "PENDING"
        adjustment.external_status = "PROCESSING" if exc.code == "FAPIAOYUN-HTTP-001" else "FAILED"
        adjustment.external_error_code = exc.code
        adjustment.external_error_message = exc.message
        application.status = "PENDING_RED_FLUSH"
        application.red_flush_status = "PENDING_RED_FLUSH"
        application.external_error_code = exc.code
        application.external_error_message = exc.message
        application.exception_reason = exc.message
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


def _call_sync_invoice(
    db: Session,
    application: FinanceInvoiceApplication,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Sync one Fapiaoyun blue invoice result."""
    if not application.external_serial_no and not application.application_no:
        raise AppError("FAPIAOYUN-QUERY-REQUEST-001", "开票申请缺少流水号，无法查询", 400)
    request_id = _fpy_request_id()
    serial_no = application.external_serial_no or application.application_no
    snapshot = _subject_snapshot(application)
    payload = {
        "sellerTaxpayerId": snapshot.get("sellerTaxNo") or application.tax_no,
        "serialNo": serial_no,
        "invoiceNum": application.invoice_no or None,
    }
    external_record = _create_external_record(
        db,
        application,
        operation_type="QUERY",
        serial_no=serial_no,
        request_id=request_id,
        request_payload=payload,
        operator_id=operator_id,
        external_platform=_external_platform(),
    )
    try:
        response = _client().query_invoice(payload, request_id=request_id)
        external_record.response_payload = response
        success = _fpy_success_payload(response)
        if success is None:
            code, message = _fpy_error_message(response)
            if str(code or "").strip() == "0" and (response.get("status") is True or response.get("success") is True):
                success = {"serialNo": serial_no}
            else:
                raise AppError(code or "FAPIAOYUN-QUERY-FAILED-001", message or "发票云开票结果查询未返回成功结果", 502)
        if str(success.get("invoiceStatus") or "").strip() == "4":
            message = str(success.get("issueErrorMessage") or "发票云开票失败").strip()
            raise AppError("FAPIAOYUN-INVOICE-RESULT-FAILED", message, 502)
        if success.get("invoiceNo") or success.get("invoiceCode") or success.get("eInvoiceUrl") or success.get("pdfUrl"):
            _apply_issue_success(db, application, success, operator_id)
            external_record.status = "SUCCEEDED"
        else:
            _apply_submit_accepted(application, success, operator_id)
            external_record.status = "PROCESSING"
        external_record.completed_at = _now()
    except AppError as exc:
        has_accepted_serial_no = bool(application.external_serial_no)
        is_invoice_result_failed = exc.code == "FAPIAOYUN-INVOICE-RESULT-FAILED"
        application.status = "EXCEPTION" if is_invoice_result_failed else application.status
        application.external_status = "FAILED" if is_invoice_result_failed else ("PROCESSING" if has_accepted_serial_no or exc.code == "FAPIAOYUN-HTTP-001" else "FAILED")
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


def _call_sync_red_flush(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Sync one Fapiaoyun red-flush result."""
    if not adjustment.external_serial_no and not adjustment.adjustment_no:
        raise AppError("FAPIAOYUN-RED-QUERY-REQUEST-001", "红冲调整缺少流水号，无法查询", 400)
    request_id = _fpy_request_id()
    serial_no, payload = _fpy_red_query_payload(application, adjustment)
    external_record = _create_external_record(
        db,
        application,
        adjustment=adjustment,
        operation_type="QUERY",
        serial_no=serial_no,
        request_id=request_id,
        request_payload=payload,
        operator_id=operator_id,
        external_platform=_external_platform(),
    )
    try:
        response = _client().query_invoice(payload, request_id=request_id)
        external_record.response_payload = response
        success = _fpy_success_payload(response, red=True)
        if success is None:
            if response.get("success") is True:
                _apply_red_flush_success(db, application, adjustment, {}, operator_id)
                red_application = _red_flush_application_for_adjustment(db, adjustment)
                if red_application is not None and not red_application.invoice_no:
                    red_application.external_platform = _external_platform()
                    red_application.external_status = "PROCESSING"
                    red_application.external_error_code = None
                    red_application.external_error_message = None
                    red_application.exception_reason = None
                    db.add(red_application)
                external_record.status = "SUCCEEDED"
                external_record.completed_at = _now()
                db.add(application)
                db.add(adjustment)
                db.add(external_record)
                db.flush()
                return external_record
            code, message = _fpy_error_message(response)
            raise AppError(code or "FAPIAOYUN-RED-QUERY-FAILED-001", message or "发票云红冲结果查询未返回成功结果", 502)
        if str(success.get("invoiceStatus") or "").strip() == "4":
            message = str(success.get("issueErrorMessage") or "发票云红冲失败").strip()
            raise AppError("FAPIAOYUN-RED-RESULT-FAILED", message, 502)
        if success.get("invoiceNo") or success.get("invoiceCode") or success.get("eInvoiceUrl") or success.get("pdfUrl") or str(success.get("invoiceStatus") or "").strip() in {"0", "2", "3"}:
            _apply_red_flush_success(db, application, adjustment, success, operator_id)
            red_application = _red_flush_application_for_adjustment(db, adjustment)
            if red_application is not None and not red_application.invoice_no:
                red_application.external_platform = _external_platform()
                red_application.external_status = "PROCESSING"
                red_application.external_error_code = None
                red_application.external_error_message = None
                red_application.exception_reason = None
                db.add(red_application)
            if red_application is not None:
                red_application.external_platform = _external_platform()
                db.add(red_application)
            external_record.status = "SUCCEEDED"
        else:
            adjustment.external_status = "PROCESSING"
            adjustment.external_error_code = None
            adjustment.external_error_message = None
            external_record.status = "PROCESSING"
        external_record.completed_at = _now()
    except AppError as exc:
        has_accepted_serial_no = bool(adjustment.external_serial_no)
        is_red_result_failed = exc.code == "FAPIAOYUN-RED-RESULT-FAILED"
        is_temporary_not_found = has_accepted_serial_no and _fpy_is_invoice_not_found_message(exc.message)
        adjustment.external_status = (
            "FAILED"
            if is_red_result_failed
            else ("PROCESSING" if is_temporary_not_found or has_accepted_serial_no or exc.code == "FAPIAOYUN-HTTP-001" else "FAILED")
        )
        adjustment.external_error_code = exc.code
        adjustment.external_error_message = None if is_temporary_not_found else exc.message
        application.status = "PENDING_RED_FLUSH"
        application.red_flush_status = "PENDING_RED_FLUSH"
        application.external_error_code = exc.code
        application.external_error_message = None if is_temporary_not_found else exc.message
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


def _call_sync_red_invoice_number(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Sync one Fapiaoyun red invoice number."""
    red_application = _red_flush_application_for_adjustment(db, adjustment)
    if red_application is None:
        raise AppError("FAPIAOYUN-RED-APPLICATION-404", "未找到红冲发票记录，无法回填红票号码", 404)
    request_id = _fpy_request_id()
    serial_no, payload = _fpy_red_query_payload(application, adjustment, red_application)
    external_record = _create_external_record(
        db,
        red_application,
        adjustment=adjustment,
        operation_type="QUERY",
        serial_no=serial_no,
        request_id=request_id,
        request_payload=payload,
        operator_id=operator_id,
        external_platform=_external_platform(),
    )
    red_application.external_platform = _external_platform()
    try:
        response = _client().query_invoice(payload, request_id=request_id)
        external_record.response_payload = response
        success = _fpy_success_payload(response, red=True)
        if success is None:
            if response.get("success") is True:
                external_record.status = "PROCESSING"
                red_application.external_status = "PROCESSING"
                red_application.external_error_code = None
                red_application.external_error_message = None
                red_application.exception_reason = None
            else:
                code, message = _fpy_error_message(response)
                raise AppError(code or "FAPIAOYUN-RED-QUERY-PAGE-FAILED-001", message or "发票云红票查询未返回成功结果", 502)
        else:
            if str(success.get("invoiceStatus") or "").strip() == "4":
                message = str(success.get("issueErrorMessage") or "发票云红票开具失败").strip()
                raise AppError("FAPIAOYUN-RED-QUERY-PAGE-RESULT-FAILED", message, 502)
            _apply_red_invoice_number(red_application, adjustment, success, operator_id)
            external_record.status = "SUCCEEDED" if red_application.invoice_no else "PROCESSING"
        external_record.completed_at = _now()
    except AppError as exc:
        is_temporary_not_found = bool(adjustment.external_serial_no) and _fpy_is_invoice_not_found_message(exc.message)
        external_record.status = "PROCESSING" if is_temporary_not_found else "FAILED"
        external_record.error_code = exc.code
        external_record.error_message = exc.message
        external_record.completed_at = _now()
        red_application.external_status = "PROCESSING" if is_temporary_not_found else red_application.external_status
        red_application.external_error_code = None if is_temporary_not_found else exc.code
        red_application.external_error_message = None if is_temporary_not_found else exc.message
        red_application.exception_reason = None if is_temporary_not_found else red_application.exception_reason
        adjustment.external_error_code = None if is_temporary_not_found else exc.code
        adjustment.external_error_message = None if is_temporary_not_found else exc.message
    red_application.updated_by = operator_id
    adjustment.updated_by = operator_id
    external_record.updated_by = operator_id
    db.add(red_application)
    db.add(adjustment)
    db.add(external_record)
    db.flush()
    return external_record


def execute_auto_issue(db: Session, application: FinanceInvoiceApplication, *, operator_id: int | None = None) -> FinanceInvoiceExternalRecord:
    """Automatically submit one approved invoice application to Fapiaoyun."""
    return _call_issue(db, application, operator_id=operator_id)


def execute_auto_red_flush(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Automatically submit one refund-triggered red invoice to Fapiaoyun."""
    return _call_red_flush(db, application, adjustment, operator_id=operator_id)


def sync_invoice_result(
    db: Session,
    application: FinanceInvoiceApplication,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Query Fapiaoyun issue result and update one application when final data is returned."""
    return _call_sync_invoice(db, application, operator_id=operator_id)


def sync_red_flush_result(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Query Fapiaoyun red-flush result and create the negative invoice record when final data is returned."""
    return _call_sync_red_flush(db, application, adjustment, operator_id=operator_id)


def sync_red_invoice_number(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> FinanceInvoiceExternalRecord:
    """Query Fapiaoyun red invoice number and fill the standalone red invoice number."""
    return _call_sync_red_invoice_number(db, application, adjustment, operator_id=operator_id)


def handle_invoice_callback(db: Session, payload: dict[str, Any], verify_token: str | None) -> dict[str, Any]:
    """Handle one idempotent Fapiaoyun invoice callback."""
    client = FapiaoyunInvoiceClient()
    data = client.handle_callback(payload, verify_token)
    callback_type = str(payload.get("interfaceCode") or payload.get("type") or "").strip().upper()
    record = _find_callback_external_record(db, payload, data)
    application = _find_callback_application(db, data, record)
    if application is None:
        raise AppError("FAPIAOYUN-CALLBACK-APPLICATION-404", "未找到发票云回调对应的开票申请", 404)
    if record is not None:
        record.callback_payload = _fpy_callback_log_payload(payload, data)
    status = str(data.get("invoiceStatus") or data.get("status") or "").strip()
    if (
        (record is not None and record.status == "SUCCEEDED")
        and record.operation_type != "RED_FLUSH"
        and (application.invoice_no or callback_type not in {"INVOICE.OPEN", "01", "ALLE.INVOICE.OPEN"})
    ):
        db.add(record)
        db.commit()
        return {"success": True, "code": "0", "message": "success"}
    if callback_type in {"INVOICE.CANCEL"} or status in {"4", "FAILED"}:
        code = str(data.get("errorCode") or data.get("code") or data.get("issueErrorMessage") or "").strip() or "FAPIAOYUN-CALLBACK-FAILED"
        message = str(data.get("errorMessage") or data.get("statusMessage") or data.get("message") or data.get("issueErrorMessage") or "发票云开票回调失败").strip()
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
    else:
        invoice_type = str(data.get("invoiceType") or "").strip()
        if record is not None and record.operation_type == "RED_FLUSH" and application.source_type != "RED_FLUSH":
            adjustment = db.query(FinanceInvoiceAdjustmentRecord).filter(FinanceInvoiceAdjustmentRecord.id == record.adjustment_id).first()
            if adjustment is not None:
                success = _fpy_normalize_red_row(data)
                _apply_red_flush_success(db, application, adjustment, success, application.updated_by)
                red_application = _red_flush_application_for_adjustment(db, adjustment)
                if red_application is not None:
                    _apply_fpy_red_invoice_result(red_application, adjustment, success, application.updated_by)
                    db.add(red_application)
            application.external_status = "SUCCEEDED"
            application.external_error_code = None
            application.external_error_message = None
            application.exception_reason = None
        elif application.source_type == "RED_FLUSH" or invoice_type == "1":
            adjustment = None
            if application.source_table == "finance_invoice_adjustment_records" and application.source_id:
                adjustment = db.query(FinanceInvoiceAdjustmentRecord).filter(FinanceInvoiceAdjustmentRecord.id == application.source_id).first()
            elif record and record.adjustment_id:
                adjustment = db.query(FinanceInvoiceAdjustmentRecord).filter(FinanceInvoiceAdjustmentRecord.id == record.adjustment_id).first()
            if adjustment is not None:
                _apply_red_invoice_number(application, adjustment, _fpy_normalize_red_row(data), application.updated_by)
            application.status = "RED_FLUSHED"
            application.issued_amount = application.invoice_amount
            application.issued_at = application.issued_at or _now()
            application.external_status = "SUCCEEDED"
            application.external_error_code = None
            application.external_error_message = None
            application.exception_reason = None
            application.external_platform = _external_platform()
        else:
            _apply_issue_success(db, application, _fpy_normalize_issue_row(data), application.updated_by)
    if record is not None:
        record.status = "SUCCEEDED"
        record.completed_at = _now()
        db.add(record)
    db.add(application)
    db.commit()
    return {"success": True, "code": "0", "message": "success"}
