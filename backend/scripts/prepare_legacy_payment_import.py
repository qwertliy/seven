from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from analyze_legacy_payment_ledger import (
    DEFAULT_FILES,
    DETAIL_SHEET_NAME,
    apply_name_order_match,
    apply_old_identity_mapping,
    best_order_match,
    build_headers,
    build_id_only_allocation_plan,
    classify_business_note_tags,
    collect_summary_ledger_rows,
    detect_business_note_tags,
    extract_latest_date_text,
    find_summary_sheet_name,
    has_refund_marker,
    is_appraisal_project,
    is_numeric_id_card_suffix,
    load_current_order_index,
    lookup_student_by_old_identity,
    money_value,
    normalize_text,
    order_report_fields,
    original_row_values,
    product_match_score,
    row_has_data,
    row_value,
    serializable,
    service_first_order_amount,
    split_id_card,
    zero_amount_action,
)


DEFAULT_PLAN_OUTPUT = Path("../rb_local/tmp/legacy_payment_report/legacy_payment_import_plan.json")
DEFAULT_SUMMARY_OUTPUT = Path("../rb_local/tmp/legacy_payment_report/legacy_payment_import_plan_summary.md")
IMPORT_BATCH_PREFIX = "LEGACYPAY"


def money(value: Any) -> Decimal:
    """Return a normalized Decimal money value."""
    return Decimal(str(value or "0.00")).quantize(Decimal("0.01"))


def money_text(value: Any) -> str:
    """Return a stable string representation for one money value."""
    return f"{money(value):.2f}"


def stable_hash(kind: str, payload: dict[str, Any]) -> str:
    """Build one stable source hash for idempotent legacy import planning."""
    normalized = json.dumps(serializable(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(f"{kind}:{normalized}".encode("utf-8")).hexdigest()[:24]


def source_identity(row: dict[str, Any]) -> dict[str, Any]:
    """Return the source row identity fields shared by all import actions."""
    return {
        "sourceFile": row.get("sourceFile", ""),
        "sourceSheet": row.get("sourceSheet", ""),
        "row": row.get("row"),
        "studentName": row.get("studentName", ""),
        "rawIdCard": row.get("rawIdCard", ""),
        "baseIdCard": row.get("baseIdCard", ""),
        "idCardSuffix": row.get("idCardSuffix", ""),
    }


def row_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    """Return row snapshot data for source_snapshot/raw_payload fields."""
    keys = [
        "sourceFile",
        "sourceSheet",
        "row",
        "studentName",
        "rawIdCard",
        "baseIdCard",
        "idCardSuffix",
        "paymentProject",
        "classType",
        "salesperson",
        "channel",
        "paymentDate",
        "receiptAccount",
        "courseFeeAmount",
        "appraisalFeeAmount",
        "otherAmount",
        "totalAmount",
        "examUnpaidAmount",
        "invoiceDateRaw",
        "invoiceDate",
        "invoiceAmount",
        "rebateDateRaw",
        "rebateDate",
        "rebateAmount",
        "appraisalFeeRequestDateRaw",
        "appraisalFeeRequestDate",
        "refundTags",
        "invoiceTags",
    ]
    snapshot = {key: serializable(row.get(key)) for key in keys if key in row}
    if row.get("originalRow"):
        snapshot["originalRow"] = serializable(row["originalRow"])
    return snapshot


def row_owner_name(row: dict[str, Any] | None) -> str:
    """Return the legacy business owner name for one ledger row."""
    if not row:
        return ""
    return normalize_text(row.get("salesperson"))


def row_receipt_account_name(row: dict[str, Any] | None) -> str:
    """Return the legacy receipt account name for one ledger row."""
    if not row:
        return ""
    return normalize_text(row.get("receiptAccount"))


def rows_owner_name(rows: list[dict[str, Any]]) -> str:
    """Return the most frequent non-empty legacy business owner name."""
    names = [row_owner_name(row) for row in rows]
    names = [name for name in names if name]
    if not names:
        return ""
    return Counter(names).most_common(1)[0][0]


def rows_receipt_account_name(rows: list[dict[str, Any]]) -> str:
    """Return the most frequent non-empty legacy receipt account name."""
    names = [row_receipt_account_name(row) for row in rows]
    names = [name for name in names if name]
    if not names:
        return ""
    return Counter(names).most_common(1)[0][0]


def rows_fallback_receipt_account_name(rows: list[dict[str, Any]]) -> str:
    """Return a fallback receipt account name from mixed summary and detail rows."""
    summary_name = rows_receipt_account_name(rows)
    if summary_name:
        return summary_name
    detail_names = [normalize_text(row.get("payChannel")) for row in rows if normalize_text(row.get("payChannel"))]
    if not detail_names:
        return ""
    return Counter(detail_names).most_common(1)[0][0]


def compact_source_row(row: dict[str, Any]) -> dict[str, Any]:
    """Return one source row summary while preserving original ledger row data."""
    return {
        **source_identity(row),
        "paymentProject": row.get("paymentProject", ""),
        "salesperson": row_owner_name(row),
        "channel": normalize_text(row.get("channel")),
        "receiptAccount": row_receipt_account_name(row),
        "courseFeeAmount": money_text(row.get("courseFeeAmount")),
        "appraisalFeeAmount": money_text(row.get("appraisalFeeAmount")),
        "otherAmount": money_text(row.get("otherAmount")),
        "totalAmount": money_text(row.get("totalAmount")),
        "examUnpaidAmount": money_text(row.get("examUnpaidAmount")),
        "orderIncomeAmount": money_text(order_income_amount(row)),
        "appraisalFeeOnly": is_appraisal_fee_only_row(row),
        "originalRow": serializable(row.get("originalRow") or {}),
    }


def collect_detail_ledger_rows(paths: list[Path]) -> list[dict[str, Any]]:
    """Collect normalized 收款明细 rows for fund ledger import planning."""
    rows: list[dict[str, Any]] = []
    for path in paths:
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            if DETAIL_SHEET_NAME not in workbook.sheetnames:
                continue
            worksheet = workbook[DETAIL_SHEET_NAME]
            header_row = next(worksheet.iter_rows(min_row=1, max_row=1, values_only=True))
            columns = build_headers(header_row)
            for row_number, raw_row in enumerate(worksheet.iter_rows(min_row=2, values_only=True), start=2):
                if not row_has_data(raw_row):
                    continue
                id_info = split_id_card(row_value(raw_row, columns, "身份证号码"))
                payment_date_raw = row_value(raw_row, columns, "缴费日期") or row_value(raw_row, columns, "鉴定费交费日期")
                classified = classify_business_note_tags(detect_business_note_tags(raw_row))
                total = money_value(row_value(raw_row, columns, "合计")) or Decimal("0.00")
                row_text = " ".join(normalize_text(value) for value in raw_row if value not in (None, ""))
                rows.append(
                    {
                        "sourceFile": path.name,
                        "sourceSheet": DETAIL_SHEET_NAME,
                        "row": row_number,
                        "studentName": normalize_text(row_value(raw_row, columns, "缴款人")),
                        "rawIdCard": id_info["raw"],
                        "baseIdCard": id_info["base"],
                        "idCardSuffix": id_info["suffix"],
                        "classType": normalize_text(row_value(raw_row, columns, "班级类型")),
                        "paymentDateRaw": normalize_text(payment_date_raw),
                        "paymentDate": extract_latest_date_text(payment_date_raw),
                        "receiptAccount": normalize_text(row_value(raw_row, columns, "到账账户")),
                        "salesperson": normalize_text(row_value(raw_row, columns, "业务员")),
                        "channel": normalize_text(row_value(raw_row, columns, "渠道")),
                        "courseFeeAmount": money_value(row_value(raw_row, columns, "培训费")) or Decimal("0.00"),
                        "appraisalFeeAmount": money_value(row_value(raw_row, columns, "鉴定费")) or Decimal("0.00"),
                        "otherAmount": money_value(row_value(raw_row, columns, "其他")) or Decimal("0.00"),
                        "totalAmount": total,
                        "refundTags": classified["refundTags"],
                        "invoiceTags": classified["invoiceTags"],
                        "rowText": row_text[:500],
                        "originalRow": original_row_values(header_row, raw_row),
                    }
                )
        finally:
            workbook.close()
    return rows


def match_orders_for_row(
    row: dict[str, Any],
    *,
    base_totals: dict[str, Decimal],
    index: dict[str, Any],
    old_identity_cache: dict[str, list[dict[str, str]]],
) -> dict[str, Any]:
    """Resolve current-system order matches for one normalized summary row."""
    students_by_id = index["studentsByIdCard"]
    orders_by_id = index["ordersByIdCard"]
    orders_by_name = index["ordersByStudentName"]
    base_id_card = row.get("baseIdCard", "")
    if not base_id_card:
        name_orders = orders_by_name.get(normalize_text(row.get("studentName"))) or []
        if len(name_orders) == 1:
            return {
                "status": "NUMERIC_SUFFIX_NAME_MATCH" if is_numeric_id_card_suffix(row.get("idCardSuffix", "")) else "NO_ID_NAME_MATCH",
                "orders": name_orders,
                "order": name_orders[0],
                "row": apply_name_order_match(row, name_orders[0]),
            }
        return {"status": "CREATE_SPECIAL_LEDGER", "orders": [], "order": None, "row": row}

    is_zero_refund = row["totalAmount"] == Decimal("0.00") and row["refundTags"]
    is_zero_net = base_totals.get(base_id_card) == Decimal("0.00")
    if (is_zero_refund or is_zero_net) and is_appraisal_project(row["paymentProject"]):
        return {
            "status": "SKIP_APPRAISAL_ZERO_REFUND" if is_zero_refund else "SKIP_APPRAISAL_ZERO_NET_ID",
            "orders": [],
            "order": None,
            "row": row,
        }

    match_id_card = base_id_card
    mapped_student: dict[str, str] | None = None
    numeric_suffix_name_order: dict[str, Any] | None = None
    if is_numeric_id_card_suffix(row.get("idCardSuffix", "")):
        name_orders = orders_by_name.get(normalize_text(row.get("studentName"))) or []
        if len(name_orders) == 1:
            numeric_suffix_name_order = name_orders[0]

    if not numeric_suffix_name_order and not students_by_id.get(match_id_card):
        for mapped in lookup_student_by_old_identity(match_id_card, old_identity_cache):
            mapped_id_card = mapped["identity_num"]
            if students_by_id.get(mapped_id_card) or orders_by_id.get(mapped_id_card):
                mapped_student = mapped
                match_id_card = mapped_id_card
                break

    name_matched_order: dict[str, Any] | None = None
    orders = [numeric_suffix_name_order] if numeric_suffix_name_order else (orders_by_id.get(match_id_card) or [])
    if not orders and not mapped_student and not students_by_id.get(match_id_card):
        name_orders = orders_by_name.get(normalize_text(row.get("studentName"))) or []
        if len(name_orders) == 1:
            name_matched_order = name_orders[0]
            orders = name_orders

    row_with_mapping = apply_name_order_match(apply_old_identity_mapping(row, mapped_student), name_matched_order)
    if not orders:
        if students_by_id.get(match_id_card):
            return {"status": "NO_ORDER", "orders": [], "order": None, "row": row_with_mapping}
        return {
            "status": "CREATE_SPECIAL_LEDGER_NO_STUDENT",
            "orders": [],
            "order": None,
            "row": {
                **row_with_mapping,
                "specialLedgerReason": "系统无学员，后续学员进入后人工创建关联流水",
            },
        }

    best = best_order_match(row, orders)
    if best is None:
        return {"status": "NO_ORDER", "orders": orders, "order": None, "row": row_with_mapping}

    order = best["order"]
    matched_row = {
        **row_with_mapping,
        **order_report_fields(order),
        "productScore": best["productScore"],
        "amountMatch": best["amountMatch"],
    }
    if numeric_suffix_name_order:
        matched_row["proposedAction"] = "MATCH_NUMERIC_SUFFIX_UNIQUE_NAME_ORDER_USE_SYSTEM"
    if name_matched_order:
        matched_row["proposedAction"] = "MATCH_UNIQUE_NAME_ORDER_ADJUST_TO_LEDGER"
    product_matched = best["productScore"] >= 2 or best["productScore"] >= 80
    if is_zero_refund or is_zero_net or row["totalAmount"] == Decimal("0.00"):
        action = zero_amount_action(row)
        if action == "MARK_REFUNDED_ORDER":
            return {"status": "ZERO_MARK_REFUNDED_ORDER", "orders": orders, "order": order, "row": matched_row}
        if row.get("examUnpaidAmount", Decimal("0.00")) > Decimal("0.00"):
            return {"status": "ZERO_SERVICE_FIRST_RECEIVABLE", "orders": orders, "order": order, "row": matched_row}
        return {"status": "ZERO_MARK_FREE_SERVICE_ORDER", "orders": orders, "order": order, "row": matched_row}
    if numeric_suffix_name_order:
        return {"status": "NUMERIC_SUFFIX_NAME_MATCH", "orders": orders, "order": order, "row": matched_row}
    if name_matched_order:
        return {"status": "NAME_UNIQUE_ORDER_MATCH", "orders": orders, "order": order, "row": matched_row}
    if best["amountMatch"] and product_matched:
        status = "STRONG_MATCH"
    elif best["amountMatch"]:
        status = "AMOUNT_ONLY_MATCH"
    elif product_matched:
        status = "PRODUCT_ONLY_MATCH"
    elif len(orders) == 1:
        status = "SINGLE_ORDER_ID_MATCH"
    else:
        status = "ID_ONLY_ALLOCATE_BY_ORDER_AMOUNT"
    return {"status": status, "orders": orders, "order": order, "row": matched_row}


def payment_status_for_amount(total_amount: Decimal, paid_amount: Decimal) -> str:
    """Return the target C-order payment status for one amount pair."""
    if total_amount <= 0:
        return "FREE_SERVICE"
    if paid_amount >= total_amount:
        return "PAID"
    if paid_amount > 0:
        return "PARTIAL"
    return "UNPAID"


def order_status_for_amount(total_amount: Decimal, paid_amount: Decimal, *, service_first: bool = False) -> str:
    """Return the target C-order lifecycle status for one amount pair."""
    if total_amount <= 0:
        return "FREE_SERVICE"
    if paid_amount >= total_amount:
        return "PAID"
    if paid_amount > 0:
        return "PARTIAL_PAID"
    return "EFFECTIVE_PENDING_PAYMENT" if service_first else "PENDING_PAY"


def service_first_for_amount(paid_amount: Decimal, unpaid_amount: Decimal) -> bool:
    """Return whether 已考未收 should be represented as a service-first order."""
    return unpaid_amount > 0 and paid_amount <= 0


def order_correction_action(row: dict[str, Any], order: dict[str, Any], status: str, batch_no: str) -> dict[str, Any]:
    """Build one order correction action from a matched summary row."""
    if status == "ZERO_MARK_REFUNDED_ORDER" or has_refund_marker(row):
        target = {
            "amount": money_text(row.get("totalAmount")),
            "paidAmount": money_text(row.get("totalAmount")),
            "refundedAmount": money_text(row.get("totalAmount")),
            "paymentStatus": "REFUNDED",
            "status": "REFUNDED",
            "refundStatus": "REFUNDED",
            "orderEffectStatus": "INVALID",
            "orderEffectReason": "REFUND_STUDENT",
        }
        action = "修正为退费订单"
    elif row.get("examUnpaidAmount", Decimal("0.00")) > Decimal("0.00"):
        target_amount = service_first_order_amount(row)
        paid_amount = money(row.get("totalAmount"))
        unpaid_amount = money(row.get("examUnpaidAmount"))
        service_first = service_first_for_amount(paid_amount, unpaid_amount)
        target = {
            "amount": money_text(target_amount),
            "paidAmount": money_text(paid_amount),
            "unpaidAmount": money_text(unpaid_amount),
            "paymentStatus": payment_status_for_amount(target_amount, paid_amount),
            "status": order_status_for_amount(target_amount, paid_amount, service_first=service_first),
            "serviceFirst": service_first,
            "serviceFirstReason": f"历史台账已考未收补录，批次 {batch_no}" if service_first else None,
        }
        action = "修正为先服务后收费订单" if service_first else "修正为部分支付订单"
    elif status == "ZERO_MARK_FREE_SERVICE_ORDER" or row.get("totalAmount") == Decimal("0.00"):
        target = {
            "amount": "0.00",
            "paidAmount": "0.00",
            "unpaidAmount": "0.00",
            "paymentStatus": "FREE_SERVICE",
            "status": "FREE_SERVICE",
        }
        action = "修正为免费服务订单"
    else:
        target = {
            "amount": money_text(row.get("totalAmount")),
            "paidAmount": money_text(row.get("totalAmount")),
            "unpaidAmount": "0.00",
            "paymentStatus": "PAID" if money(row.get("totalAmount")) > 0 else "FREE_SERVICE",
            "status": "PAID" if money(row.get("totalAmount")) > 0 else "FREE_SERVICE",
        }
        action = "按台账金额修正订单"
    payload = {
        "kind": "ORDER_CORRECTION",
        "action": action,
        "source": compact_source_row(row),
        "legacySourceHash": stable_hash("ORDER_CORRECTION", {**source_identity(row), "orderId": order["id"]}),
        "orderId": order["id"],
        "orderNo": order["order_no"],
        "ownerName": row_owner_name(row),
        "receiptAccountName": row_receipt_account_name(row),
        "before": {
            "amount": money_text(order.get("amount")),
            "paidAmount": money_text(order.get("paid_amount")),
            "paymentStatus": order.get("payment_status"),
            "status": order.get("status"),
        },
        "target": target,
    }
    return payload


def is_appraisal_fee_disbursement_row(row: dict[str, Any]) -> bool:
    """Return whether one summary row represents an appraisal-fee payout clue."""
    return bool(row.get("appraisalFeeRequestDate")) and money(row.get("appraisalFeeAmount")) > 0


def is_appraisal_fee_only_row(row: dict[str, Any]) -> bool:
    """Return whether one summary row should not increase order revenue amount."""
    appraisal_amount = money(row.get("appraisalFeeAmount"))
    if appraisal_amount <= 0:
        return False
    has_no_other_fee = money(row.get("courseFeeAmount")) == 0 and money(row.get("otherAmount")) == 0
    return has_no_other_fee and abs(money(row.get("totalAmount")) - appraisal_amount) <= Decimal("1.00")


def order_income_amount(row: dict[str, Any]) -> Decimal:
    """Return the amount that should contribute to the corrected order amount."""
    if is_appraisal_fee_only_row(row):
        return Decimal("0.00")
    return money(row.get("totalAmount"))


def appraisal_fee_payment_action(row: dict[str, Any], order: dict[str, Any], batch_no: str) -> dict[str, Any]:
    """Build one historical paid appraisal-fee expense action."""
    amount = money(row.get("appraisalFeeAmount"))
    return {
        "kind": "APPRAISAL_FEE_PAYMENT",
        "action": "补录历史鉴定费代缴支出",
        "source": source_identity(row),
        "legacySourceHash": stable_hash(
            "APPRAISAL_FEE_PAYMENT",
            {
                **source_identity(row),
                "orderId": order["id"],
                "amount": amount,
                "date": row.get("appraisalFeeRequestDate"),
            },
        ),
        "targetTables": [
            "finance_appraisal_fee_applications",
            "finance_appraisal_fee_application_items",
            "finance_fund_ledgers",
        ],
        "orderId": order["id"],
        "orderNo": order["order_no"],
        "amount": money_text(amount),
        "paidAt": row.get("appraisalFeeRequestDate"),
        "ownerName": row_owner_name(row),
        "approvalStatus": "APPROVED",
        "paymentStatus": "PAID",
        "sourceSnapshot": {"legacyImportBatchNo": batch_no, "legacyRow": row_snapshot(row)},
    }


def grouped_order_correction_action(order: dict[str, Any], rows: list[dict[str, Any]], batch_no: str) -> dict[str, Any] | None:
    """Build one aggregated order correction action for all rows mapped to one order."""
    if not rows:
        return None
    income_rows = [row for row in rows if order_income_amount(row) != 0]
    has_refund = any(has_refund_marker(row) for row in rows)
    has_service_first = any(money(row.get("examUnpaidAmount")) > 0 for row in rows)
    income_amount = sum((order_income_amount(row) for row in rows), Decimal("0.00"))
    exam_unpaid_amount = sum((money(row.get("examUnpaidAmount")) for row in rows), Decimal("0.00"))

    if has_refund:
        positive_income = sum((max(order_income_amount(row), Decimal("0.00")) for row in rows), Decimal("0.00"))
        target_amount = positive_income if positive_income > 0 else max(income_amount, Decimal("0.00"))
        target = {
            "amount": money_text(target_amount),
            "paidAmount": money_text(target_amount),
            "refundedAmount": money_text(target_amount),
            "paymentStatus": "REFUNDED",
            "status": "REFUNDED",
            "refundStatus": "REFUNDED",
            "orderEffectStatus": "INVALID",
            "orderEffectReason": "REFUND_STUDENT",
        }
        action = "按聚合台账修正为退费订单"
    elif has_service_first:
        target_amount = income_amount + exam_unpaid_amount
        service_first = service_first_for_amount(income_amount, exam_unpaid_amount)
        target = {
            "amount": money_text(target_amount),
            "paidAmount": money_text(income_amount),
            "unpaidAmount": money_text(exam_unpaid_amount),
            "paymentStatus": payment_status_for_amount(target_amount, income_amount),
            "status": order_status_for_amount(target_amount, income_amount, service_first=service_first),
            "serviceFirst": service_first,
            "serviceFirstReason": f"历史台账已考未收补录，批次 {batch_no}" if service_first else None,
        }
        action = "按聚合台账修正为先服务后收费订单" if service_first else "按聚合台账修正为部分支付订单"
    elif income_amount == 0:
        target = {
            "amount": "0.00",
            "paidAmount": "0.00",
            "unpaidAmount": "0.00",
            "paymentStatus": "FREE_SERVICE",
            "status": "FREE_SERVICE",
        }
        action = "按聚合台账修正为免费服务订单"
    else:
        target = {
            "amount": money_text(income_amount),
            "paidAmount": money_text(income_amount),
            "unpaidAmount": "0.00",
            "paymentStatus": "PAID" if income_amount > 0 else "FREE_SERVICE",
            "status": "PAID" if income_amount > 0 else "FREE_SERVICE",
        }
        action = "按聚合台账金额修正订单"
    source_rows = [compact_source_row(row) for row in rows]
    receipt_account_name = rows_fallback_receipt_account_name(rows)
    return {
        "kind": "ORDER_CORRECTION",
        "action": action,
        "source": source_rows[0],
        "sources": source_rows,
        "legacySourceHash": stable_hash("ORDER_CORRECTION_GROUP", {"orderId": order["id"], "sources": source_rows}),
        "orderId": order["id"],
        "orderNo": order["order_no"],
        "ownerName": rows_owner_name(rows),
        "receiptAccountName": receipt_account_name,
        "before": {
            "amount": money_text(order.get("amount")),
            "paidAmount": money_text(order.get("paid_amount")),
            "paymentStatus": order.get("payment_status"),
            "status": order.get("status"),
        },
        "target": target,
        "aggregation": {
            "sourceRowCount": len(rows),
            "incomeRowCount": len(income_rows),
            "appraisalFeeOnlyRowCount": sum(1 for row in rows if is_appraisal_fee_only_row(row)),
            "incomeAmount": money_text(income_amount),
            "examUnpaidAmount": money_text(exam_unpaid_amount),
        },
    }


def receivable_order_correction_row(row: dict[str, Any]) -> dict[str, Any]:
    """Build an order correction row that contributes 已考未收 without duplicating received income."""
    return {
        **row,
        "courseFeeAmount": Decimal("0.00"),
        "appraisalFeeAmount": Decimal("0.00"),
        "otherAmount": Decimal("0.00"),
        "totalAmount": Decimal("0.00"),
        "orderIncomeAmount": "0.00",
        "appraisalFeeOnly": False,
    }


def receivable_action(row: dict[str, Any], order: dict[str, Any], batch_no: str) -> dict[str, Any]:
    """Build one receivable import action for 已考未收."""
    amount = money(row.get("examUnpaidAmount"))
    return {
        "kind": "RECEIVABLE",
        "action": "生成已考未收应收账款",
        "source": source_identity(row),
        "legacySourceHash": stable_hash("RECEIVABLE", {**source_identity(row), "orderId": order["id"], "amount": amount}),
        "targetTable": "finance_receivables",
        "orderId": order["id"],
        "orderNo": order["order_no"],
        "ownerName": row_owner_name(row),
        "totalAmount": money_text(amount),
        "receivedAmount": "0.00",
        "outstandingAmount": money_text(amount),
        "status": "PENDING",
        "sourceSnapshot": {"legacyImportBatchNo": batch_no, "legacyRow": row_snapshot(row)},
    }


def invoice_action(row: dict[str, Any], order: dict[str, Any], batch_no: str) -> dict[str, Any] | None:
    """Build one historical invoice import action when the row has invoice data."""
    if has_refund_marker(row) or not row.get("invoiceDate") or money(row.get("invoiceAmount")) <= 0:
        return None
    amount = money(row.get("invoiceAmount"))
    return {
        "kind": "INVOICE",
        "action": "补录历史开票记录",
        "source": source_identity(row),
        "legacySourceHash": stable_hash("INVOICE", {**source_identity(row), "orderId": order["id"], "amount": amount, "date": row.get("invoiceDate")}),
        "targetTables": ["finance_invoice_approval_requests", "finance_invoice_applications", "finance_invoice_application_items"],
        "orderId": order["id"],
        "orderNo": order["order_no"],
        "ownerName": row_owner_name(row),
        "invoiceAmount": money_text(amount),
        "issuedAmount": money_text(amount),
        "issuedAt": row.get("invoiceDate"),
        "status": "ISSUED",
        "externalStatus": "LEGACY_IMPORTED",
        "sourceSnapshot": {"legacyImportBatchNo": batch_no, "legacyRow": row_snapshot(row)},
    }


def rebate_action(row: dict[str, Any], order: dict[str, Any], batch_no: str) -> dict[str, Any] | None:
    """Build one historical rebate payable/payment action when the row has rebate data."""
    if has_refund_marker(row) or not row.get("rebateDate") or money(row.get("rebateAmount")) <= 0:
        return None
    amount = money(row.get("rebateAmount"))
    return {
        "kind": "REBATE_PAYABLE",
        "action": "补录历史返费应付/付款记录",
        "source": source_identity(row),
        "legacySourceHash": stable_hash("REBATE", {**source_identity(row), "orderId": order["id"], "amount": amount, "date": row.get("rebateDate")}),
        "targetTables": ["finance_rebate_applications", "finance_rebate_application_items", "finance_fund_ledgers"],
        "orderId": order["id"],
        "orderNo": order["order_no"],
        "ownerName": row_owner_name(row),
        "rebateAmount": money_text(amount),
        "approvalStatus": "APPROVED",
        "paymentStatus": "PAID",
        "paidAt": row.get("rebateDate"),
        "sourceSnapshot": {"legacyImportBatchNo": batch_no, "legacyRow": row_snapshot(row)},
    }


def special_ledger_action(row: dict[str, Any], batch_no: str, reason: str) -> dict[str, Any]:
    """Build one special unmatched ledger action for rows that cannot bind an order."""
    amount = money(row.get("totalAmount"))
    return {
        "kind": "SPECIAL_LEDGER",
        "action": "生成特殊未匹配流水",
        "source": source_identity(row),
        "legacySourceHash": stable_hash("SPECIAL_LEDGER", {**source_identity(row), "amount": amount, "reason": reason}),
        "targetTable": "finance_fund_ledgers",
        "direction": "INCOME" if amount >= 0 else "EXPENSE",
        "amount": money_text(abs(amount)),
        "matchStatus": "UNMATCHED",
        "confirmStatus": "CONFIRMED",
        "ownerName": row_owner_name(row),
        "reason": reason,
        "rawPayload": {"legacyImportBatchNo": batch_no, "legacyRow": row_snapshot(row)},
    }


def fund_ledger_action(row: dict[str, Any], order: dict[str, Any] | None, batch_no: str, reason: str = "") -> dict[str, Any] | None:
    """Build one fund ledger action from 收款明细."""
    amount = money(row.get("totalAmount"))
    if amount == 0:
        return None
    direction = "INCOME" if amount > 0 else "EXPENSE"
    source_payload = {**source_identity(row), "amount": amount, "paymentDate": row.get("paymentDate"), "orderId": order.get("id") if order else None}
    return {
        "kind": "FUND_LEDGER",
        "action": "补录历史资金流水" if order else "补录历史特殊资金流水",
        "source": source_identity(row),
        "legacySourceHash": stable_hash("FUND_LEDGER", source_payload),
        "targetTable": "finance_fund_ledgers",
        "direction": direction,
        "amount": money_text(abs(amount)),
        "occurredAt": row.get("paymentDate") or row.get("paymentDateRaw"),
        "orderId": order.get("id") if order else None,
        "orderNo": order.get("order_no") if order else None,
        "ownerName": row_owner_name(row),
        "counterpartyName": row.get("studentName"),
        "payChannel": row.get("receiptAccount"),
        "matchStatus": "MATCHED" if order else "UNMATCHED",
        "confirmStatus": "CONFIRMED",
        "allocationTarget": "C_ORDER" if order else None,
        "allocationAmount": money_text(abs(amount)) if order else "0.00",
        "reason": reason,
        "rawPayload": {"legacyImportBatchNo": batch_no, "legacyRow": row_snapshot(row)},
    }


def detail_order_correction_row(row: dict[str, Any]) -> dict[str, Any]:
    """Convert one detail ledger row into an order-correction-friendly row."""
    return {
        "sourceFile": row.get("sourceFile", ""),
        "sourceSheet": row.get("sourceSheet", ""),
        "row": row.get("row"),
        "studentName": row.get("studentName", ""),
        "rawIdCard": row.get("rawIdCard", ""),
        "baseIdCard": row.get("baseIdCard", ""),
        "idCardSuffix": row.get("idCardSuffix", ""),
        "paymentProject": row.get("classType", ""),
        "classType": row.get("classType", ""),
        "salesperson": row.get("salesperson", ""),
        "channel": row.get("channel", ""),
        "receiptAccount": row.get("receiptAccount", ""),
        "paymentDateRaw": row.get("paymentDateRaw", ""),
        "paymentDate": row.get("paymentDate", ""),
        "courseFeeAmount": row.get("courseFeeAmount", Decimal("0.00")),
        "appraisalFeeAmount": row.get("appraisalFeeAmount", Decimal("0.00")),
        "otherAmount": row.get("otherAmount", Decimal("0.00")),
        "totalAmount": row.get("totalAmount", Decimal("0.00")),
        "examUnpaidAmount": row.get("examUnpaidAmount", Decimal("0.00")),
        "refundTags": row.get("refundTags", []),
        "invoiceTags": row.get("invoiceTags", []),
        "originalRow": row.get("originalRow", {}),
    }


def resolve_detail_order(row: dict[str, Any], index: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """Resolve an order candidate for one 收款明细 row."""
    orders_by_id = index["ordersByIdCard"]
    orders_by_name = index["ordersByStudentName"]
    orders = orders_by_id.get(row.get("baseIdCard", "")) or []
    if len(orders) == 1:
        return orders[0], "身份证唯一订单"
    if len(orders) > 1:
        best = max(
            orders,
            key=lambda item: product_match_score(row.get("classType", ""), item.get("product_name") or ""),
        )
        score = product_match_score(row.get("classType", ""), best.get("product_name") or "")
        if score > 0:
            return best, "身份证多订单按班级类型匹配"
        return None, "身份证多订单待汇总分配"
    name_orders = orders_by_name.get(normalize_text(row.get("studentName"))) or []
    if len(name_orders) == 1:
        return name_orders[0], "姓名唯一订单"
    return None, "未匹配订单，生成特殊流水"


def build_import_plan(paths: list[Path], batch_no: str) -> dict[str, Any]:
    """Build a dry-run legacy payment import plan without database writes."""
    summary_rows: list[dict[str, Any]] = []
    for path in paths:
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            summary_sheet = find_summary_sheet_name(workbook)
        finally:
            workbook.close()
        summary_rows.extend(collect_summary_ledger_rows(path, summary_sheet))
    detail_rows = collect_detail_ledger_rows(paths)
    index = load_current_order_index()
    detail_row_keys = {
        (
            normalize_text(row.get("studentName")),
            normalize_text(row.get("baseIdCard")),
            money(row.get("totalAmount")),
            normalize_text(row.get("paymentDate")),
        )
        for row in detail_rows
    }
    base_totals: dict[str, Decimal] = {}
    for row in summary_rows:
        if row["baseIdCard"]:
            base_totals[row["baseIdCard"]] = base_totals.get(row["baseIdCard"], Decimal("0.00")) + row["totalAmount"]

    old_identity_cache: dict[str, list[dict[str, str]]] = {}
    actions: list[dict[str, Any]] = []
    order_correction_groups: dict[int, dict[str, Any]] = {}
    detail_order_correction_groups: dict[int, list[dict[str, Any]]] = {}
    status_counter: Counter[str] = Counter()
    for row in summary_rows:
        match = match_orders_for_row(row, base_totals=base_totals, index=index, old_identity_cache=old_identity_cache)
        status = match["status"]
        matched_row = match["row"]
        status_counter[status] += 1
        if status.startswith("SKIP_"):
            continue
        order = match.get("order")
        if matched_row.get("sourceSheet") == "202401起收款汇总":
            if is_appraisal_fee_disbursement_row(row):
                actions.append(appraisal_fee_payment_action(matched_row, order, batch_no)) if order else None
            if money(row.get("examUnpaidAmount")) > 0 and order is not None:
                actions.append(receivable_action(matched_row, order, batch_no))
                order_correction_groups.setdefault(int(order["id"]), {"order": order, "rows": []})["rows"].append(
                    receivable_order_correction_row(matched_row)
                )
            invoice = invoice_action(matched_row, order, batch_no) if order is not None else None
            if invoice:
                actions.append(invoice)
            rebate = rebate_action(matched_row, order, batch_no) if order is not None else None
            if rebate:
                actions.append(rebate)
            continue
        if order is None:
            actions.append(
                special_ledger_action(
                    matched_row,
                    batch_no,
                    matched_row.get("specialLedgerReason") or ("系统有学员但无订单" if status == "NO_ORDER" else "台账行无法匹配系统订单"),
                )
            )
            continue
        if status == "ID_ONLY_ALLOCATE_BY_ORDER_AMOUNT":
            for item in build_id_only_allocation_plan(row, match["orders"]):
                allocated = money(item.get("targetOrderAmount"))
                target_order = next((candidate for candidate in match["orders"] if candidate.get("order_no") == item.get("orderNo")), order)
                allocated_row = {**matched_row, "totalAmount": allocated}
                order_correction_groups.setdefault(
                    int(target_order["id"]),
                    {"order": target_order, "rows": []},
                )["rows"].append(allocated_row)
        else:
            order_correction_groups.setdefault(int(order["id"]), {"order": order, "rows": []})["rows"].append(matched_row)
        if is_appraisal_fee_disbursement_row(row):
            actions.append(appraisal_fee_payment_action(matched_row, order, batch_no))
        if money(row.get("examUnpaidAmount")) > 0:
            actions.append(receivable_action(matched_row, order, batch_no))
        invoice = invoice_action(matched_row, order, batch_no)
        if invoice:
            actions.append(invoice)
        rebate = rebate_action(matched_row, order, batch_no)
        if rebate:
            actions.append(rebate)

    for row in detail_rows:
        order, _reason = resolve_detail_order(row, index)
        if order is None:
            continue
        order_correction_groups.setdefault(int(order["id"]), {"order": order, "rows": []})["rows"].append(detail_order_correction_row(row))

    for group in order_correction_groups.values():
        action = grouped_order_correction_action(group["order"], group["rows"], batch_no)
        if action:
            actions.append(action)

    fund_ledger_rows = 0
    special_fund_ledger_rows = 0
    skipped_zero_fund_rows = 0
    for row in detail_rows:
        order, reason = resolve_detail_order(row, index)
        action = fund_ledger_action(row, order, batch_no, reason)
        if action is None:
            skipped_zero_fund_rows += 1
            continue
        if order:
            fund_ledger_rows += 1
        else:
            special_fund_ledger_rows += 1
        actions.append(action)

    order_conflicts = detect_order_correction_conflicts(actions)
    action_counter = Counter(action["kind"] for action in actions)
    return {
        "batchNo": batch_no,
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "dryRun": True,
        "files": [str(path) for path in paths],
        "summary": {
            "summaryRows": len(summary_rows),
            "detailRows": len(detail_rows),
            "statusCounts": dict(status_counter),
            "actionCounts": dict(action_counter),
            "fundLedgerRows": fund_ledger_rows,
            "specialFundLedgerRows": special_fund_ledger_rows,
            "skippedZeroFundRows": skipped_zero_fund_rows,
            "uniqueActionHashes": len({action["legacySourceHash"] for action in actions}),
            "duplicateActionHashes": len(actions) - len({action["legacySourceHash"] for action in actions}),
            "orderCorrectionConflictOrders": len(order_conflicts),
            "orderCorrectionConflictActions": sum(len(item["actions"]) for item in order_conflicts),
            "executeBlocked": bool(order_conflicts),
        },
        "orderCorrectionConflicts": order_conflicts,
        "orderCorrectionConflictSamples": order_conflicts[:200],
        "actions": actions,
    }


def detect_order_correction_conflicts(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return orders that have multiple incompatible correction targets."""
    grouped: dict[int, list[dict[str, Any]]] = {}
    for action in actions:
        if action.get("kind") != "ORDER_CORRECTION" or action.get("orderId") is None:
            continue
        grouped.setdefault(int(action["orderId"]), []).append(action)

    conflicts: list[dict[str, Any]] = []
    for order_id, rows in grouped.items():
        targets = {
            json.dumps(row.get("target") or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            for row in rows
        }
        if len(targets) <= 1:
            continue
        conflicts.append(
            {
                "orderId": order_id,
                "orderNo": rows[0].get("orderNo"),
                "actionCount": len(rows),
                "targetCount": len(targets),
                "actions": [
                    {
                        "legacySourceHash": row.get("legacySourceHash"),
                        "source": row.get("source"),
                        "action": row.get("action"),
                        "target": row.get("target"),
                    }
                    for row in rows[:10]
                ],
            }
        )
    return sorted(conflicts, key=lambda item: (-int(item["actionCount"]), str(item.get("orderNo") or "")))


def render_summary_markdown(plan: dict[str, Any]) -> str:
    """Render a compact Chinese Markdown summary for one import plan."""
    lines = [
        "# 历史缴费台账导入计划",
        "",
        f"- 批次号：`{plan['batchNo']}`",
        f"- 生成时间：`{plan['generatedAt']}`",
        "- 是否写库：`否，当前为 dry-run`",
        f"- 来源文件：{ '、'.join(Path(item).name for item in plan['files']) }",
        "",
        "## 汇总",
    ]
    summary = plan["summary"]
    for label, key in [
        ("汇总表行数", "summaryRows"),
        ("收款明细行数", "detailRows"),
        ("普通资金流水", "fundLedgerRows"),
        ("特殊资金流水", "specialFundLedgerRows"),
        ("零金额资金流水跳过", "skippedZeroFundRows"),
        ("动作总数", None),
        ("唯一动作哈希", "uniqueActionHashes"),
        ("重复动作哈希", "duplicateActionHashes"),
        ("订单修正冲突订单数", "orderCorrectionConflictOrders"),
        ("订单修正冲突动作数", "orderCorrectionConflictActions"),
    ]:
        value = len(plan["actions"]) if key is None else summary.get(key, 0)
        lines.append(f"- {label}：`{value}`")
    if summary.get("executeBlocked"):
        lines.append("- 执行状态：`阻断，存在同一订单多个不同修正目标`")
    lines.extend(["", "## 动作类型"])
    for kind, count in sorted(summary["actionCounts"].items()):
        lines.append(f"- `{kind}`：`{count}`")
    lines.extend(["", "## 匹配状态"])
    for status, count in sorted(summary["statusCounts"].items(), key=lambda item: -item[1]):
        lines.append(f"- `{status}`：`{count}`")
    conflict_samples = plan.get("orderCorrectionConflictSamples") or []
    if conflict_samples:
        lines.extend(["", "## 订单修正冲突样例"])
        for item in conflict_samples[:20]:
            lines.append(
                f"- 订单 `{item.get('orderNo')}` / ID `{item.get('orderId')}`："
                f"`{item.get('actionCount')}` 条动作，`{item.get('targetCount')}` 个不同目标"
            )
    lines.extend(
        [
            "",
            "## 说明",
            "",
            "- 本计划没有写入数据库。",
            (
                "- 当前存在订单修正冲突，不允许执行订单修正入库；需先确认同一订单对应多条台账记录的合并或取舍规则。"
                if summary.get("executeBlocked")
                else "- 当前未发现订单修正目标冲突。"
            ),
            "- 后续执行入库前，需要补充 `--execute` 写库逻辑、批次操作日志和回滚清单。",
            "- 历史开票、返费按已发生事实补录，不触发百望实时开票和现有审批流。",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    """Generate a dry-run import plan for legacy payment ledgers."""
    parser = argparse.ArgumentParser(description="Prepare a dry-run legacy payment import plan")
    parser.add_argument("--file", action="append", dest="files", help="XLSX file path; can be provided multiple times")
    parser.add_argument("--output", default=str(DEFAULT_PLAN_OUTPUT), help="JSON plan output path")
    parser.add_argument("--summary-output", default=str(DEFAULT_SUMMARY_OUTPUT), help="Markdown summary output path")
    parser.add_argument("--batch-no", help="Stable import batch number; generated when omitted")
    parser.add_argument("--execute", action="store_true", help="Reserved for future database writes; currently blocked")
    args = parser.parse_args()
    if args.execute:
        raise SystemExit("--execute 写库逻辑尚未开放；请先审核 dry-run 导入计划。")
    input_files = [Path(file_path) for file_path in (args.files or DEFAULT_FILES)]
    batch_no = args.batch_no or f"{IMPORT_BATCH_PREFIX}{datetime.now().strftime('%Y%m%d%H%M%S')}"
    plan = build_import_plan(input_files, batch_no)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(serializable(plan), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary_path = Path(args.summary_output)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(render_summary_markdown(serializable(plan)), encoding="utf-8")
    print(json.dumps(serializable({"output": str(output_path), "summaryOutput": str(summary_path), "summary": plan["summary"]}), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
