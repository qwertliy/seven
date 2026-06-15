from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
import warnings
from collections import Counter
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import text


DEFAULT_FILES = [
    "/Users/mazhaolin/Downloads/2021-2023瀚联缴费明细表.xlsx",
    "/Users/mazhaolin/Downloads/2024-2026瀚联缴费明细表.xlsx",
]
DETAIL_SHEET_NAME = "收款明细"
SUMMARY_SHEET_CANDIDATES = ("202401起收款汇总", "2021.10-2023.12合作")
TARGET_SHEETS = ("收款明细", "收款汇总")
HEADER_ALIASES = {
    "鉴定费（代收费）": "鉴定费",
    "鉴定费代收费": "鉴定费",
    "鉴定费申请日期": "鉴定费请款日期",
}
EXCEL_ERROR_VALUES = {"#N/A", "#VALUE!", "#REF!", "#DIV/0!", "#NAME?", "#NULL!", "#NUM!"}
REFUND_KEYWORDS = ("退学", "退费", "退款", "退班")
INVOICE_NOTE_KEYWORDS = ("作废", "红冲", "重开", "重开发票", "发票作废")
BUSINESS_NOTE_KEYWORDS = REFUND_KEYWORDS + INVOICE_NOTE_KEYWORDS
ID_CARD_RE = re.compile(r"^[1-9]\d{16}[\dXx]$")
ID_CARD_BASE_RE = re.compile(r"([1-9]\d{16}[\dXx])")
EXTRA_TRIM_CHARS = "\ufeff\u200b\u200c\u200d\u2060"
OLD_IDENTITY_LOOKUP_URL = "http://localhost:81/api/get_student_by_old_identity"
ID_CARD_CORRECTIONS = {
    "5110231987070113991": "511023198707013991",
    "51080219750222353": "510802197502223537",
    "50010498608070820": "500104198608070820",
    "4500223199106140621": "500223199106140621",
    "50024199608294519": "500241199608294519",
    "51230119720630026": "500232199002131882",
}


def normalize_text(value: Any) -> str:
    """Convert one worksheet cell value to a trimmed display string."""
    if value is None:
        return ""
    return str(value).strip().strip(EXTRA_TRIM_CHARS).strip()


def normalize_header(value: Any) -> str:
    """Normalize a worksheet header cell for stable column mapping."""
    return re.sub(r"\s+", "", normalize_text(value))


def mask_id_card(value: Any) -> str:
    """Return an ID card number for local-only analysis reports."""
    text = normalize_text(value)
    return text


def split_id_card(value: Any) -> dict[str, str]:
    """Split a ledger ID card cell into raw text, base ID card, and suffix marker."""
    raw = normalize_text(value).upper()
    corrected = ID_CARD_CORRECTIONS.get(raw)
    if corrected:
        return {"raw": raw, "base": corrected, "suffix": ""}
    match = ID_CARD_BASE_RE.search(raw)
    if not match:
        return {"raw": raw, "base": "", "suffix": raw}
    base = match.group(1)
    suffix = f"{raw[:match.start()]}{raw[match.end():]}".strip()
    return {"raw": raw, "base": base, "suffix": suffix}


def money_value(value: Any) -> Decimal | None:
    """Parse a worksheet value as money without accepting mixed business text."""
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float | Decimal):
        return Decimal(str(value)).quantize(Decimal("0.01"))
    text = normalize_text(value).replace(",", "").replace("￥", "").replace("¥", "")
    if not text:
        return None
    try:
        return Decimal(text).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def serializable(value: Any) -> Any:
    """Convert Python and Decimal values to JSON-serializable values."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: serializable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [serializable(item) for item in value]
    return value


def append_sample(bucket: list[dict[str, Any]], sample: dict[str, Any], limit: int) -> None:
    """Append a sample item while respecting the configured sample limit."""
    if len(bucket) < limit:
        bucket.append(sample)


def append_samples(bucket: list[dict[str, Any]], samples: list[dict[str, Any]], limit: int) -> None:
    """Append multiple sample items while respecting the configured sample limit."""
    for sample in samples:
        append_sample(bucket, sample, limit)


def source_label(path: Path) -> str:
    """Return a compact source name for report samples."""
    return path.name


def annotate_sample_sources(payload: dict[str, Any], file_label: str, sheet_label: str = "") -> None:
    """Add source file and sheet names to every sample list inside a report payload."""
    for key, value in payload.items():
        if not key.endswith("Samples") or not isinstance(value, list):
            continue
        for item in value:
            if isinstance(item, dict):
                item.setdefault("来源文件", file_label)
                if sheet_label:
                    item.setdefault("来源工作表", sheet_label)


def build_headers(row: tuple[Any, ...]) -> dict[str, int]:
    """Build a normalized header-to-column map from one worksheet row."""
    headers: dict[str, int] = {}
    for index, value in enumerate(row, start=1):
        header = normalize_header(value)
        if header:
            headers[header] = index
            canonical_header = HEADER_ALIASES.get(header)
            if canonical_header and canonical_header not in headers:
                headers[canonical_header] = index
    return headers


def original_row_values(header_row: tuple[Any, ...], row: tuple[Any, ...]) -> dict[str, Any]:
    """Return original worksheet values keyed by visible headers, ignoring blank-header columns."""
    values: dict[str, Any] = {}
    header_counts: Counter[str] = Counter()
    for index, header_value in enumerate(header_row):
        if not isinstance(header_value, str):
            continue
        header = normalize_text(header_value)
        if not header:
            continue
        header_counts[header] += 1
        key = header if header_counts[header] == 1 else f"{header}#{header_counts[header]}"
        cell_value = row[index] if index < len(row) else None
        values[key] = serializable(cell_value)
    return values


def row_value(row: tuple[Any, ...], columns: dict[str, int], header: str) -> Any:
    """Read one row value by normalized header name."""
    index = columns.get(normalize_header(header))
    if not index or index > len(row):
        return None
    return row[index - 1]


def row_has_data(row: tuple[Any, ...]) -> bool:
    """Return whether a worksheet row contains at least one non-empty value."""
    return any(value not in (None, "") for value in row)


def detect_business_note_tags(row: tuple[Any, ...]) -> list[str]:
    """Detect refund or invoice status keywords in one row."""
    text = " ".join(normalize_text(value) for value in row if value not in (None, ""))
    return [keyword for keyword in BUSINESS_NOTE_KEYWORDS if keyword in text]


def classify_business_note_tags(tags: list[str]) -> dict[str, list[str]]:
    """Classify business note tags into refund and invoice status groups."""
    refund_tags = [tag for tag in tags if tag in REFUND_KEYWORDS]
    invoice_tags = [tag for tag in tags if tag in INVOICE_NOTE_KEYWORDS]
    return {"refundTags": refund_tags, "invoiceTags": invoice_tags}


def clean_business_note_text(value: Any) -> dict[str, Any]:
    """Remove business note words from a mixed date/status cell."""
    raw = normalize_text(value)
    if not raw:
        return {"raw": "", "cleaned": "", "tags": []}
    tags = [keyword for keyword in BUSINESS_NOTE_KEYWORDS if keyword in raw]
    cleaned = raw
    for tag in tags:
        cleaned = cleaned.replace(tag, "")
    return {"raw": raw, "cleaned": cleaned.strip(), "tags": tags}


def extract_latest_date_text(value: Any) -> str:
    """Extract the latest date-like text from one mixed ledger cell."""
    raw = normalize_text(value)
    if not raw:
        return ""
    cleaned = clean_business_note_text(raw)["cleaned"]
    matches = re.findall(r"(?<!\d)(\d{4})[./-](\d{1,2})[./-](\d{1,2})(?!\d)", cleaned)
    dates: list[date] = []
    for year, month, day in matches:
        try:
            dates.append(date(int(year), int(month), int(day)))
        except ValueError:
            continue
    if not dates:
        return ""
    return max(dates).isoformat()


def has_refund_marker(row: dict[str, Any]) -> bool:
    """Return whether a normalized ledger row carries refund/dropout tags."""
    return bool(row.get("refundTags"))


def service_first_order_amount(row: dict[str, Any]) -> Decimal:
    """Return the target order amount for a service-first ledger row."""
    return Decimal(str(row.get("totalAmount") or "0.00")) + Decimal(str(row.get("examUnpaidAmount") or "0.00"))


def detect_named_error_cells(row: tuple[Any, ...], headers: dict[str, int]) -> list[dict[str, Any]]:
    """Return Excel formula error cells that belong to named business columns."""
    errors: list[dict[str, Any]] = []
    named_columns = {index: header for header, index in headers.items() if header}
    for index, value in enumerate(row, start=1):
        if index in named_columns and normalize_text(value) in EXCEL_ERROR_VALUES:
            errors.append({"column": index, "header": named_columns[index], "value": normalize_text(value)})
    return errors


def summarize_counter(counter: Counter[str], limit: int = 20) -> list[dict[str, Any]]:
    """Return the most common counter entries in a compact JSON shape."""
    return [{"value": value, "count": count} for value, count in counter.most_common(limit)]


def summarize_id_card_suffixes(counter: Counter[str], examples: dict[str, str]) -> list[dict[str, Any]]:
    """Return suffix counts, including the concrete ID card when one suffix appears once."""
    rows: list[dict[str, Any]] = []
    for suffix, count in counter.most_common():
        row: dict[str, Any] = {"后缀": suffix, "count": count}
        if count == 1:
            row["身份证号码"] = examples.get(suffix, "")
        rows.append(row)
    return rows


def is_numeric_id_card_suffix(value: str) -> bool:
    """Return whether an ID card suffix is purely numeric and likely needs manual correction."""
    return bool(value) and value.isdigit()


def normalize_match_text(value: Any) -> str:
    """Normalize product and class text for fuzzy ledger/order matching."""
    text_value = normalize_text(value)
    text_value = re.sub(r"[（）()【】\\[\\]{}]", "", text_value)
    text_value = re.sub(r"[\\s_+/、,，:：]", "-", text_value)
    for word in ["消防设施操作员", "消防设施操作", "操作员", "元规则", "规则"]:
        text_value = text_value.replace(word, "")
    return re.sub(r"-+", "-", text_value).strip("-").lower()


def match_tokens(value: Any) -> set[str]:
    """Split normalized product text into useful matching tokens."""
    normalized = normalize_match_text(value)
    tokens = {item for item in re.split(r"[-]", normalized) if item}
    return {item for item in tokens if item not in {"基础班", "班", "元", "消防", "设施"}}


def product_match_score(ledger_project: str, order_product: str) -> int:
    """Score how well a ledger project matches an order product name."""
    ledger_norm = normalize_match_text(ledger_project)
    order_norm = normalize_match_text(order_product)
    if not ledger_norm or not order_norm:
        return 0
    if ledger_norm == order_norm:
        return 100
    if ledger_norm in order_norm or order_norm in ledger_norm:
        return 80
    ledger_tokens = match_tokens(ledger_project)
    order_tokens = match_tokens(order_product)
    intersection_score = len(ledger_tokens.intersection(order_tokens))
    contained_score = sum(1 for token in ledger_tokens if token and token in order_norm)
    reverse_contained_score = sum(1 for token in order_tokens if token and token in ledger_norm)
    return max(intersection_score, contained_score, reverse_contained_score)


def is_appraisal_project(value: Any) -> bool:
    """Return whether a ledger project is only about appraisal fee handling."""
    text_value = normalize_text(value)
    return "鉴定费" in text_value and not any(keyword in text_value for keyword in ["基础班", "VIP", "监控", "维保", "实操", "冲刺", "电工", "保安", "救援"])


def has_free_keyword(row: dict[str, Any]) -> bool:
    """Return whether any ledger row display field contains 免费."""
    return any("免费" in normalize_text(value) for value in row.values())


def zero_amount_action(row: dict[str, Any]) -> str:
    """Resolve intended order correction for one zero-amount ledger row."""
    if row["refundTags"]:
        return "MARK_REFUNDED_ORDER"
    if has_free_keyword(row):
        return "MARK_FREE_SERVICE_ORDER"
    return "ZERO_AMOUNT_REVIEW"


def analyze_payment_detail_sheet(ws: Any, sample_limit: int) -> dict[str, Any]:
    """Analyze the 收款明细 sheet as payment ledger rows."""
    header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    columns = build_headers(header_row)
    money_columns = ["培训费", "鉴定费", "其他", "合计", "交行实际到账", "手续费"]
    money_totals: dict[str, Decimal] = {name: Decimal("0.00") for name in money_columns}
    money_invalid: Counter[str] = Counter()
    account_counter: Counter[str] = Counter()
    class_counter: Counter[str] = Counter()
    salesperson_counter: Counter[str] = Counter()
    base_id_card_counter: Counter[str] = Counter()
    id_card_suffix_counter: Counter[str] = Counter()
    id_card_suffix_examples: dict[str, str] = {}
    refund_note_counter: Counter[str] = Counter()
    invoice_note_counter: Counter[str] = Counter()
    refund_note_samples: list[dict[str, Any]] = []
    invoice_note_samples: list[dict[str, Any]] = []
    blank_value_samples: list[dict[str, Any]] = []
    unrecognized_id_samples: list[dict[str, Any]] = []
    numeric_suffix_samples: list[dict[str, Any]] = []
    base_id_total_amounts: dict[str, Decimal] = {}
    rows = 0
    blank_rows = 0
    unrecognized_id_rows = 0
    refund_note_rows = 0
    invoice_note_rows = 0

    for row_number, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not row_has_data(row):
            blank_rows += 1
            continue
        rows += 1
        id_info = split_id_card(row_value(row, columns, "身份证号码"))
        id_card = id_info["raw"]
        base_id_card = id_info["base"]
        payer = normalize_text(row_value(row, columns, "缴款人"))
        if base_id_card:
            base_id_card_counter[base_id_card] += 1
            if id_info["suffix"]:
                id_card_suffix_counter[id_info["suffix"]] += 1
                id_card_suffix_examples.setdefault(id_info["suffix"], id_card)
                if is_numeric_id_card_suffix(id_info["suffix"]):
                    numeric_suffix_samples.append(
                        {
                            "row": row_number,
                            "缴款人": payer,
                            "身份证号码": mask_id_card(id_card),
                            "基础身份证号": mask_id_card(base_id_card),
                            "身份证后缀": id_info["suffix"],
                            "班级类型": normalize_text(row_value(row, columns, "班级类型")),
                        }
                    )
        elif id_card:
            unrecognized_id_rows += 1
            if is_numeric_id_card_suffix(id_info["suffix"]):
                numeric_suffix_samples.append(
                    {
                        "row": row_number,
                        "缴款人": payer,
                        "身份证号码": mask_id_card(id_card),
                        "基础身份证号": "",
                        "身份证后缀": id_info["suffix"],
                        "班级类型": normalize_text(row_value(row, columns, "班级类型")),
                    }
                )
            append_sample(
                unrecognized_id_samples,
                {"row": row_number, "缴款人": payer, "身份证号码": mask_id_card(id_card)},
                sample_limit,
            )
        account = normalize_text(row_value(row, columns, "到账账户"))
        class_type = normalize_text(row_value(row, columns, "班级类型"))
        salesperson = normalize_text(row_value(row, columns, "业务员"))
        if account:
            account_counter[account] += 1
        if class_type:
            class_counter[class_type] += 1
        if salesperson:
            salesperson_counter[salesperson] += 1

        for name in money_columns:
            raw = row_value(row, columns, name)
            amount = money_value(raw)
            if amount is None:
                if raw not in (None, ""):
                    money_invalid[name] += 1
                continue
            money_totals[name] += amount
        row_total = money_value(row_value(row, columns, "合计")) or Decimal("0.00")
        if base_id_card:
            base_id_total_amounts[base_id_card] = base_id_total_amounts.get(base_id_card, Decimal("0.00")) + row_total

        error_cells = detect_named_error_cells(row, columns)
        if error_cells:
            append_sample(
                blank_value_samples,
                {
                    "row": row_number,
                    "缴款人": payer,
                    "身份证号码": mask_id_card(id_card),
                    "基础身份证号": mask_id_card(base_id_card),
                    "合计": serializable(row_total),
                    "按空值处理字段": error_cells,
                },
                sample_limit,
            )
        note_tags = detect_business_note_tags(row)
        classified = classify_business_note_tags(note_tags)
        if classified["refundTags"]:
            refund_note_rows += 1
            refund_note_counter.update(classified["refundTags"])
            append_sample(
                refund_note_samples,
                {
                    "row": row_number,
                    "缴款人": payer,
                    "身份证号码": mask_id_card(id_card),
                    "基础身份证号": mask_id_card(base_id_card),
                    "班级类型": class_type,
                    "合计": serializable(row_total),
                    "refundTags": classified["refundTags"],
                },
                sample_limit,
            )
        if classified["invoiceTags"]:
            invoice_note_rows += 1
            invoice_note_counter.update(classified["invoiceTags"])
            append_sample(
                invoice_note_samples,
                {
                    "row": row_number,
                    "缴款人": payer,
                    "身份证号码": mask_id_card(id_card),
                    "基础身份证号": mask_id_card(base_id_card),
                    "班级类型": class_type,
                    "合计": serializable(row_total),
                    "invoiceTags": classified["invoiceTags"],
                },
                sample_limit,
            )

    duplicate_id_cards = [
        {"身份证号码": mask_id_card(value), "count": count}
        for value, count in base_id_card_counter.most_common()
        if value and count > 1
    ][:sample_limit]
    return {
        "sheetName": ws.title,
        "headerRow": 1,
        "reportedMaxRow": ws.max_row,
        "reportedMaxColumn": ws.max_column,
        "headers": list(columns.keys()),
        "analyzedRows": rows,
        "blankRowsAfterHeader": blank_rows,
        "distinctBaseIdCards": len(base_id_card_counter),
        "duplicateBaseIdCardSamples": duplicate_id_cards,
        "idCardSuffixCounts": dict(id_card_suffix_counter),
        "idCardSuffixStats": summarize_id_card_suffixes(id_card_suffix_counter, id_card_suffix_examples),
        "numericIdCardSuffixSamples": numeric_suffix_samples,
        "unrecognizedIdCardRows": unrecognized_id_rows,
        "unrecognizedIdCardSamples": unrecognized_id_samples,
        "moneyTotals": money_totals,
        "invalidMoneyCellCounts": dict(money_invalid),
        "topReceiptAccounts": summarize_counter(account_counter),
        "topClassTypes": summarize_counter(class_counter),
        "topSalespersons": summarize_counter(salesperson_counter),
        "blankValueRows": len(blank_value_samples),
        "blankValueSamples": blank_value_samples,
        "refundNoteRows": refund_note_rows,
        "refundKeywordCounts": dict(refund_note_counter),
        "refundNoteSamples": refund_note_samples,
        "invoiceNoteRows": invoice_note_rows,
        "invoiceKeywordCounts": dict(invoice_note_counter),
        "invoiceNoteSamples": invoice_note_samples,
    }


def analyze_payment_summary_sheet(ws: Any, sample_limit: int) -> dict[str, Any]:
    """Analyze the 202401起收款汇总 sheet as business payment summary rows."""
    header_row = next(ws.iter_rows(min_row=2, max_row=2, max_col=80, values_only=True))
    columns = build_headers(header_row)
    money_columns = ["培训费", "鉴定费", "其他", "合计", "开票金额", "返费金额"]
    money_totals: dict[str, Decimal] = {name: Decimal("0.00") for name in money_columns}
    money_invalid: Counter[str] = Counter()
    project_counter: Counter[str] = Counter()
    owner_counter: Counter[str] = Counter()
    base_id_card_counter: Counter[str] = Counter()
    id_card_suffix_counter: Counter[str] = Counter()
    id_card_suffix_examples: dict[str, str] = {}
    receipt_account_counter: Counter[str] = Counter()
    refund_note_counter: Counter[str] = Counter()
    invoice_note_counter: Counter[str] = Counter()
    refund_note_samples: list[dict[str, Any]] = []
    invoice_note_samples: list[dict[str, Any]] = []
    cleaned_note_samples: list[dict[str, Any]] = []
    blank_value_samples: list[dict[str, Any]] = []
    unrecognized_id_samples: list[dict[str, Any]] = []
    numeric_suffix_samples: list[dict[str, Any]] = []
    zero_total_samples: list[dict[str, Any]] = []
    base_id_total_amounts: dict[str, Decimal] = {}
    rows = 0
    blank_rows = 0
    unrecognized_id_rows = 0
    refund_note_rows = 0
    invoice_note_rows = 0
    rows_with_zero_total = 0

    for row_number, row in enumerate(ws.iter_rows(min_row=3, max_col=80, values_only=True), start=3):
        if not row_has_data(row):
            blank_rows += 1
            continue
        rows += 1
        payer = normalize_text(row_value(row, columns, "缴款人"))
        id_info = split_id_card(row_value(row, columns, "身份证号码"))
        id_card = id_info["raw"]
        base_id_card = id_info["base"]
        project = normalize_text(row_value(row, columns, "缴款项目"))
        owner = normalize_text(row_value(row, columns, "业绩归属"))
        receipt_account = normalize_text(row_value(row, columns, "到账账户"))
        if base_id_card:
            base_id_card_counter[base_id_card] += 1
            if id_info["suffix"]:
                id_card_suffix_counter[id_info["suffix"]] += 1
                id_card_suffix_examples.setdefault(id_info["suffix"], id_card)
                if is_numeric_id_card_suffix(id_info["suffix"]):
                    numeric_suffix_samples.append(
                        {
                            "row": row_number,
                            "缴款人": payer,
                            "身份证号码": mask_id_card(id_card),
                            "基础身份证号": mask_id_card(base_id_card),
                            "身份证后缀": id_info["suffix"],
                            "缴款项目": project,
                        }
                    )
        elif id_card:
            unrecognized_id_rows += 1
            if is_numeric_id_card_suffix(id_info["suffix"]):
                numeric_suffix_samples.append(
                    {
                        "row": row_number,
                        "缴款人": payer,
                        "身份证号码": mask_id_card(id_card),
                        "基础身份证号": "",
                        "身份证后缀": id_info["suffix"],
                        "缴款项目": project,
                    }
                )
            append_sample(
                unrecognized_id_samples,
                {"row": row_number, "缴款人": payer, "身份证号码": mask_id_card(id_card), "缴款项目": project},
                sample_limit,
            )
        if project:
            project_counter[project] += 1
        if owner:
            owner_counter[owner] += 1
        if receipt_account:
            receipt_account_counter[receipt_account] += 1

        for name in money_columns:
            raw = row_value(row, columns, name)
            amount = money_value(raw)
            if amount is None:
                if raw not in (None, ""):
                    money_invalid[name] += 1
                continue
            money_totals[name] += amount

        total = money_value(row_value(row, columns, "合计"))
        if base_id_card:
            base_id_total_amounts[base_id_card] = base_id_total_amounts.get(base_id_card, Decimal("0.00")) + (total or Decimal("0.00"))
        if total is not None and total == 0:
            rows_with_zero_total += 1
            append_sample(
                zero_total_samples,
                {
                    "row": row_number,
                    "缴款人": payer,
                    "身份证号码": mask_id_card(id_card),
                    "基础身份证号": mask_id_card(base_id_card),
                    "缴款项目": project,
                },
                sample_limit,
            )

        error_cells = detect_named_error_cells(row, columns)
        if error_cells:
            append_sample(
                blank_value_samples,
                {
                    "row": row_number,
                    "缴款人": payer,
                    "身份证号码": mask_id_card(id_card),
                    "基础身份证号": mask_id_card(base_id_card),
                    "缴款项目": project,
                    "合计": serializable(total),
                    "按空值处理字段": error_cells,
                },
                sample_limit,
            )

        note_tags = detect_business_note_tags(row)
        classified = classify_business_note_tags(note_tags)
        for field_name in ["开票日期", "返费日期", "鉴定费请款日期", "已报名时间（确认收入）"]:
            cleaned = clean_business_note_text(row_value(row, columns, field_name))
            if cleaned["tags"]:
                append_sample(
                    cleaned_note_samples,
                    {
                        "row": row_number,
                        "字段": field_name,
                        "原值": cleaned["raw"],
                        "清洗后": cleaned["cleaned"],
                        "tags": cleaned["tags"],
                    },
                    sample_limit,
                )
        if classified["refundTags"]:
            refund_note_rows += 1
            refund_note_counter.update(classified["refundTags"])
            append_sample(
                refund_note_samples,
                {
                    "row": row_number,
                    "缴款人": payer,
                    "身份证号码": mask_id_card(id_card),
                    "基础身份证号": mask_id_card(base_id_card),
                    "缴款项目": project,
                    "合计": serializable(total),
                    "refundTags": classified["refundTags"],
                },
                sample_limit,
            )
        if classified["invoiceTags"]:
            invoice_note_rows += 1
            invoice_note_counter.update(classified["invoiceTags"])
            append_sample(
                invoice_note_samples,
                {
                    "row": row_number,
                    "缴款人": payer,
                    "身份证号码": mask_id_card(id_card),
                    "基础身份证号": mask_id_card(base_id_card),
                    "缴款项目": project,
                    "合计": serializable(total),
                    "invoiceTags": classified["invoiceTags"],
                },
                sample_limit,
            )

    duplicate_id_cards = [
        {"身份证号码": mask_id_card(value), "count": count}
        for value, count in base_id_card_counter.most_common()
        if value and count > 1
    ][:sample_limit]
    return {
        "sheetName": ws.title,
        "headerRow": 2,
        "reportedMaxRow": ws.max_row,
        "reportedMaxColumn": ws.max_column,
        "boundedReadMaxColumn": 80,
        "headers": list(columns.keys()),
        "analyzedRows": rows,
        "blankRowsAfterHeader": blank_rows,
        "distinctBaseIdCards": len(base_id_card_counter),
        "duplicateBaseIdCardSamples": duplicate_id_cards,
        "idCardSuffixCounts": dict(id_card_suffix_counter),
        "idCardSuffixStats": summarize_id_card_suffixes(id_card_suffix_counter, id_card_suffix_examples),
        "numericIdCardSuffixSamples": numeric_suffix_samples,
        "unrecognizedIdCardRows": unrecognized_id_rows,
        "unrecognizedIdCardSamples": unrecognized_id_samples,
        "moneyTotals": money_totals,
        "invalidMoneyCellCounts": dict(money_invalid),
        "topPaymentProjects": summarize_counter(project_counter),
        "topPerformanceOwners": summarize_counter(owner_counter),
        "topReceiptAccounts": summarize_counter(receipt_account_counter),
        "zeroTotalRows": rows_with_zero_total,
        "zeroTotalSamples": zero_total_samples,
        "blankValueRows": len(blank_value_samples),
        "blankValueSamples": blank_value_samples,
        "refundNoteRows": refund_note_rows,
        "refundKeywordCounts": dict(refund_note_counter),
        "refundNoteSamples": refund_note_samples,
        "invoiceNoteRows": invoice_note_rows,
        "invoiceKeywordCounts": dict(invoice_note_counter),
        "invoiceNoteSamples": invoice_note_samples,
        "cleanedBusinessNoteSamples": cleaned_note_samples,
    }


def find_summary_sheet_name(workbook: Any) -> str | None:
    """Find the business payment summary sheet in a legacy ledger workbook."""
    for sheet_name in SUMMARY_SHEET_CANDIDATES:
        if sheet_name in workbook.sheetnames:
            return sheet_name
    return None


def merge_counter_dicts(*items: dict[str, int]) -> dict[str, int]:
    """Merge multiple counter-like dictionaries."""
    counter: Counter[str] = Counter()
    for item in items:
        counter.update({key: int(value) for key, value in (item or {}).items()})
    return dict(counter)


def merge_money_totals(*items: dict[str, Any]) -> dict[str, Decimal]:
    """Merge multiple money total dictionaries."""
    totals: dict[str, Decimal] = {}
    for item in items:
        for key, value in (item or {}).items():
            totals[key] = totals.get(key, Decimal("0.00")) + Decimal(str(value or "0.00"))
    return totals


def summarize_top_rows(*rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge top distribution rows from multiple workbook reports."""
    counter: Counter[str] = Counter()
    for group in rows:
        for item in group or []:
            counter[normalize_text(item.get("value"))] += int(item.get("count") or 0)
    return summarize_counter(counter)


def merge_sheet_reports(sheet_name: str, reports: list[dict[str, Any]], sample_limit: int) -> dict[str, Any]:
    """Merge the same logical sheet report from multiple source workbooks."""
    merged: dict[str, Any] = {
        "sheetName": sheet_name,
        "sourceCount": len(reports),
        "sourceSheets": [
            {"来源文件": report.get("sourceFile", ""), "来源工作表": report.get("actualSheetName", report.get("sheetName", ""))}
            for report in reports
        ],
        "headers": sorted({header for report in reports for header in report.get("headers", [])}),
        "analyzedRows": sum(int(report.get("analyzedRows") or 0) for report in reports),
        "blankRowsAfterHeader": sum(int(report.get("blankRowsAfterHeader") or 0) for report in reports),
        "distinctBaseIdCards": sum(int(report.get("distinctBaseIdCards") or 0) for report in reports),
        "unrecognizedIdCardRows": sum(int(report.get("unrecognizedIdCardRows") or 0) for report in reports),
        "moneyTotals": merge_money_totals(*(report.get("moneyTotals", {}) for report in reports)),
        "invalidMoneyCellCounts": merge_counter_dicts(*(report.get("invalidMoneyCellCounts", {}) for report in reports)),
        "idCardSuffixCounts": merge_counter_dicts(*(report.get("idCardSuffixCounts", {}) for report in reports)),
        "zeroTotalRows": sum(int(report.get("zeroTotalRows") or 0) for report in reports),
        "blankValueRows": sum(int(report.get("blankValueRows") or 0) for report in reports),
        "refundNoteRows": sum(int(report.get("refundNoteRows") or 0) for report in reports),
        "refundKeywordCounts": merge_counter_dicts(*(report.get("refundKeywordCounts", {}) for report in reports)),
        "invoiceNoteRows": sum(int(report.get("invoiceNoteRows") or 0) for report in reports),
        "invoiceKeywordCounts": merge_counter_dicts(*(report.get("invoiceKeywordCounts", {}) for report in reports)),
    }
    for sample_key in [
        "duplicateBaseIdCardSamples",
        "idCardSuffixStats",
        "unrecognizedIdCardSamples",
        "zeroTotalSamples",
        "blankValueSamples",
        "refundNoteSamples",
        "invoiceNoteSamples",
        "cleanedBusinessNoteSamples",
    ]:
        merged[sample_key] = []
        for report in reports:
            append_samples(merged[sample_key], report.get(sample_key, []), sample_limit)
    merged["numericIdCardSuffixSamples"] = []
    for report in reports:
        merged["numericIdCardSuffixSamples"].extend(report.get("numericIdCardSuffixSamples", []))

    if sheet_name == "收款明细":
        merged["topReceiptAccounts"] = summarize_top_rows(*(report.get("topReceiptAccounts", []) for report in reports))
        merged["topClassTypes"] = summarize_top_rows(*(report.get("topClassTypes", []) for report in reports))
        merged["topSalespersons"] = summarize_top_rows(*(report.get("topSalespersons", []) for report in reports))
    else:
        merged["topPaymentProjects"] = summarize_top_rows(*(report.get("topPaymentProjects", []) for report in reports))
        merged["topPerformanceOwners"] = summarize_top_rows(*(report.get("topPerformanceOwners", []) for report in reports))
        merged["topReceiptAccounts"] = summarize_top_rows(*(report.get("topReceiptAccounts", []) for report in reports))
    return merged


def merge_cross_sheet_reports(reports: list[dict[str, Any]], sample_limit: int) -> dict[str, Any]:
    """Merge cross-sheet matching reports from multiple workbooks."""
    merged: dict[str, Any] = {
        "matchKey": "基础身份证号",
        "summaryRows": sum(int(report.get("summaryRows") or 0) for report in reports),
        "summaryRowsMatchedByBaseIdCard": sum(int(report.get("summaryRowsMatchedByBaseIdCard") or 0) for report in reports),
        "summaryDistinctBaseIdCards": sum(int(report.get("summaryDistinctBaseIdCards") or 0) for report in reports),
        "detailDistinctBaseIdCards": sum(int(report.get("detailDistinctBaseIdCards") or 0) for report in reports),
        "matchedDistinctBaseIdCards": sum(int(report.get("matchedDistinctBaseIdCards") or 0) for report in reports),
        "zeroRefundSummaryRows": sum(int(report.get("zeroRefundSummaryRows") or 0) for report in reports),
        "summaryOnlyBaseIdCardSamples": [],
        "zeroRefundOffsetSamples": [],
        "zeroRefundWithoutOffsetSamples": [],
    }
    for report in reports:
        append_samples(merged["summaryOnlyBaseIdCardSamples"], report.get("summaryOnlyBaseIdCardSamples", []), sample_limit)
        append_samples(merged["zeroRefundOffsetSamples"], report.get("zeroRefundOffsetSamples", []), sample_limit)
        append_samples(merged["zeroRefundWithoutOffsetSamples"], report.get("zeroRefundWithoutOffsetSamples", []), sample_limit)
    return merged


def analyze_workbook(path: Path, sample_limit: int) -> dict[str, Any]:
    """Analyze the first useful payment ledger sheets without mutating business data."""
    if not path.exists():
        raise FileNotFoundError(f"台账文件不存在：{path}")
    warnings.filterwarnings("ignore", message="Print area cannot be set")
    warnings.filterwarnings("ignore", message="Cell .* is marked as a date")
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        result: dict[str, Any] = {
            "file": str(path),
            "sourceFile": source_label(path),
            "availableSheets": workbook.sheetnames,
            "targetSheets": list(TARGET_SHEETS),
            "sheets": {},
        }
        if DETAIL_SHEET_NAME in workbook.sheetnames:
            detail_report = analyze_payment_detail_sheet(workbook[DETAIL_SHEET_NAME], sample_limit)
            detail_report["sourceFile"] = source_label(path)
            detail_report["actualSheetName"] = DETAIL_SHEET_NAME
            annotate_sample_sources(detail_report, source_label(path), DETAIL_SHEET_NAME)
            result["sheets"]["收款明细"] = detail_report
        else:
            result["sheets"]["收款明细"] = {"missing": True, "sourceFile": source_label(path)}

        summary_sheet_name = find_summary_sheet_name(workbook)
        result["summarySheetName"] = summary_sheet_name
        if summary_sheet_name:
            summary_report = analyze_payment_summary_sheet(workbook[summary_sheet_name], sample_limit)
            summary_report["sourceFile"] = source_label(path)
            summary_report["actualSheetName"] = summary_sheet_name
            annotate_sample_sources(summary_report, source_label(path), summary_sheet_name)
            result["sheets"]["收款汇总"] = summary_report
        else:
            result["sheets"]["收款汇总"] = {"missing": True, "sourceFile": source_label(path)}

        if DETAIL_SHEET_NAME in workbook.sheetnames and summary_sheet_name:
            result["crossSheetMatch"] = collect_sheet_identity_rows(path, summary_sheet_name, sample_limit)
            annotate_sample_sources(result["crossSheetMatch"], source_label(path))
        return serializable(result)
    finally:
        workbook.close()


def analyze_workbooks(paths: list[Path], sample_limit: int) -> dict[str, Any]:
    """Analyze multiple legacy ledger workbooks and produce one merged read-only report."""
    workbook_reports = [analyze_workbook(path, sample_limit) for path in paths]
    detail_reports = [
        report["sheets"]["收款明细"]
        for report in workbook_reports
        if not report["sheets"].get("收款明细", {}).get("missing")
    ]
    summary_reports = [
        report["sheets"]["收款汇总"]
        for report in workbook_reports
        if not report["sheets"].get("收款汇总", {}).get("missing")
    ]
    cross_reports = [report["crossSheetMatch"] for report in workbook_reports if report.get("crossSheetMatch")]
    summary_ledger_rows: list[dict[str, Any]] = []
    for path, workbook_report in zip(paths, workbook_reports, strict=True):
        summary_ledger_rows.extend(collect_summary_ledger_rows(path, workbook_report.get("summarySheetName")))

    result: dict[str, Any] = {
        "file": "、".join(str(path) for path in paths),
        "files": [str(path) for path in paths],
        "sourceFiles": [source_label(path) for path in paths],
        "availableSheetsByFile": [
            {"来源文件": report.get("sourceFile", ""), "工作表": report.get("availableSheets", [])}
            for report in workbook_reports
        ],
        "targetSheets": list(TARGET_SHEETS),
        "workbooks": workbook_reports,
        "sheets": {
            "收款明细": merge_sheet_reports("收款明细", detail_reports, sample_limit) if detail_reports else {"missing": True},
            "收款汇总": merge_sheet_reports("收款汇总", summary_reports, sample_limit) if summary_reports else {"missing": True},
        },
        "crossSheetMatch": merge_cross_sheet_reports(cross_reports, sample_limit) if cross_reports else {},
    }
    try:
        result["databaseMatch"] = analyze_current_database_match(summary_ledger_rows, sample_limit)
    except Exception as exc:  # noqa: BLE001 - report DB matching failure without blocking ledger analysis.
        result["databaseMatch"] = {"error": str(exc)}
    return serializable(result)


def collect_sheet_identity_rows(path: Path, summary_sheet_name: str, sample_limit: int) -> dict[str, Any]:
    """Collect bounded cross-sheet identity matching statistics by base ID card."""
    warnings.filterwarnings("ignore", message="Print area cannot be set")
    warnings.filterwarnings("ignore", message="Cell .* is marked as a date")
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        detail_ws = workbook["收款明细"]
        summary_ws = workbook[summary_sheet_name]
        detail_columns = build_headers(next(detail_ws.iter_rows(min_row=1, max_row=1, values_only=True)))
        summary_columns = build_headers(next(summary_ws.iter_rows(min_row=2, max_row=2, max_col=80, values_only=True)))
        detail_by_id: dict[str, dict[str, Any]] = {}
        for row_number, row in enumerate(detail_ws.iter_rows(min_row=2, values_only=True), start=2):
            if not row_has_data(row):
                continue
            id_info = split_id_card(row_value(row, detail_columns, "身份证号码"))
            base_id_card = id_info["base"]
            if not base_id_card:
                continue
            amount = money_value(row_value(row, detail_columns, "合计")) or Decimal("0.00")
            bucket = detail_by_id.setdefault(
                base_id_card,
                {"rows": 0, "sum": Decimal("0.00"), "positiveRows": 0, "negativeRows": 0},
            )
            bucket["rows"] += 1
            bucket["sum"] += amount
            if amount > 0:
                bucket["positiveRows"] += 1
            if amount < 0:
                bucket["negativeRows"] += 1

        summary_ids: set[str] = set()
        missing_samples: list[dict[str, Any]] = []
        zero_refund_offset_samples: list[dict[str, Any]] = []
        zero_refund_without_offset_samples: list[dict[str, Any]] = []
        zero_refund_rows = 0
        matched_summary_rows = 0
        total_summary_rows = 0
        for row_number, row in enumerate(summary_ws.iter_rows(min_row=3, max_col=80, values_only=True), start=3):
            if not row_has_data(row):
                continue
            total_summary_rows += 1
            id_info = split_id_card(row_value(row, summary_columns, "身份证号码"))
            base_id_card = id_info["base"]
            if not base_id_card:
                continue
            summary_ids.add(base_id_card)
            detail_bucket = detail_by_id.get(base_id_card)
            if detail_bucket:
                matched_summary_rows += 1
            else:
                append_sample(
                    missing_samples,
                    {
                        "row": row_number,
                        "缴款人": normalize_text(row_value(row, summary_columns, "缴款人")),
                        "基础身份证号": mask_id_card(base_id_card),
                        "缴款项目": normalize_text(row_value(row, summary_columns, "缴款项目")),
                    },
                    sample_limit,
                )

            total = money_value(row_value(row, summary_columns, "合计"))
            classified = classify_business_note_tags(detect_business_note_tags(row))
            if total == Decimal("0.00") and classified["refundTags"]:
                zero_refund_rows += 1
                sample = {
                    "row": row_number,
                    "缴款人": normalize_text(row_value(row, summary_columns, "缴款人")),
                    "基础身份证号": mask_id_card(base_id_card),
                    "缴款项目": normalize_text(row_value(row, summary_columns, "缴款项目")),
                    "汇总合计": "0.00",
                    "明细行数": detail_bucket["rows"] if detail_bucket else 0,
                    "明细合计": serializable(detail_bucket["sum"] if detail_bucket else None),
                    "明细正数行": detail_bucket["positiveRows"] if detail_bucket else 0,
                    "明细负数行": detail_bucket["negativeRows"] if detail_bucket else 0,
                    "refundTags": classified["refundTags"],
                }
                if detail_bucket and detail_bucket["positiveRows"] and detail_bucket["negativeRows"] and detail_bucket["sum"] == 0:
                    append_sample(zero_refund_offset_samples, sample, sample_limit)
                else:
                    append_sample(zero_refund_without_offset_samples, sample, sample_limit)

        matched_ids = summary_ids.intersection(detail_by_id.keys())
        return {
            "matchKey": "基础身份证号",
            "summaryRows": total_summary_rows,
            "summaryRowsMatchedByBaseIdCard": matched_summary_rows,
            "summaryDistinctBaseIdCards": len(summary_ids),
            "detailDistinctBaseIdCards": len(detail_by_id),
            "matchedDistinctBaseIdCards": len(matched_ids),
            "summaryOnlyBaseIdCardSamples": missing_samples,
            "zeroRefundSummaryRows": zero_refund_rows,
            "zeroRefundOffsetSamples": zero_refund_offset_samples,
            "zeroRefundWithoutOffsetSamples": zero_refund_without_offset_samples,
        }
    finally:
        workbook.close()


def collect_summary_ledger_rows(path: Path, summary_sheet_name: str | None = None) -> list[dict[str, Any]]:
    """Collect normalized rows from the payment summary sheet for database matching."""
    warnings.filterwarnings("ignore", message="Print area cannot be set")
    warnings.filterwarnings("ignore", message="Cell .* is marked as a date")
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        actual_summary_sheet_name = summary_sheet_name or find_summary_sheet_name(workbook)
        if not actual_summary_sheet_name:
            return []
        worksheet = workbook[actual_summary_sheet_name]
        header_row = next(worksheet.iter_rows(min_row=2, max_row=2, max_col=80, values_only=True))
        columns = build_headers(header_row)
        rows: list[dict[str, Any]] = []
        for row_number, row in enumerate(worksheet.iter_rows(min_row=3, max_col=80, values_only=True), start=3):
            if not row_has_data(row):
                continue
            id_info = split_id_card(row_value(row, columns, "身份证号码"))
            total = money_value(row_value(row, columns, "合计")) or Decimal("0.00")
            classified = classify_business_note_tags(detect_business_note_tags(row))
            row_text = " ".join(normalize_text(value) for value in row if value not in (None, ""))
            invoice_date_raw = row_value(row, columns, "开票日期")
            rebate_date_raw = row_value(row, columns, "返费日期")
            appraisal_fee_request_date_raw = row_value(row, columns, "鉴定费请款日期")
            rows.append(
                {
                    "row": row_number,
                    "sourceFile": source_label(path),
                    "sourceSheet": actual_summary_sheet_name,
                    "studentName": normalize_text(row_value(row, columns, "缴款人")),
                    "rawIdCard": id_info["raw"],
                    "baseIdCard": id_info["base"],
                    "idCardSuffix": id_info["suffix"],
                    "paymentProject": normalize_text(row_value(row, columns, "缴款项目")),
                    "salesperson": normalize_text(row_value(row, columns, "业务员") or row_value(row, columns, "业绩归属")),
                    "channel": normalize_text(row_value(row, columns, "渠道")),
                    "receiptAccount": normalize_text(row_value(row, columns, "到账账户")),
                    "courseFeeAmount": money_value(row_value(row, columns, "培训费")) or Decimal("0.00"),
                    "appraisalFeeAmount": money_value(row_value(row, columns, "鉴定费")) or Decimal("0.00"),
                    "otherAmount": money_value(row_value(row, columns, "其他")) or Decimal("0.00"),
                    "totalAmount": total,
                    "examUnpaidAmount": money_value(row_value(row, columns, "已考未收")) or Decimal("0.00"),
                    "invoiceDateRaw": normalize_text(invoice_date_raw),
                    "invoiceDate": extract_latest_date_text(invoice_date_raw),
                    "invoiceAmount": money_value(row_value(row, columns, "开票金额")) or Decimal("0.00"),
                    "rebateDateRaw": normalize_text(rebate_date_raw),
                    "rebateDate": extract_latest_date_text(rebate_date_raw),
                    "rebateAmount": money_value(row_value(row, columns, "返费金额")) or Decimal("0.00"),
                    "appraisalFeeRequestDateRaw": normalize_text(appraisal_fee_request_date_raw),
                    "appraisalFeeRequestDate": extract_latest_date_text(appraisal_fee_request_date_raw),
                    "refundTags": classified["refundTags"],
                    "invoiceTags": classified["invoiceTags"],
                    "rowText": row_text[:500],
                    "originalRow": original_row_values(header_row, row),
                }
            )
        return rows
    finally:
        workbook.close()


def load_current_order_index() -> dict[str, Any]:
    """Load current students, orders, and migrated costs aggregates for read-only matching."""
    from app.db.session import engine

    with engine.connect() as conn:
        student_rows = conn.execute(
            text(
                """
                SELECT id, student_name, id_card_no
                    , phone
                FROM students
                WHERE is_deleted = false
                  AND id_card_no IS NOT NULL
                  AND id_card_no <> ''
                """
            )
        ).mappings().all()
        order_rows = conn.execute(
            text(
                """
                WITH fee AS (
                    SELECT
                        order_id,
                        SUM(amount) AS fee_amount_sum,
                        SUM(paid_amount) AS fee_paid_sum,
                        SUM(amount) FILTER (WHERE component_code LIKE 'LEGACYCOST%') AS legacy_fee_amount_sum,
                        SUM(paid_amount) FILTER (WHERE component_code LIKE 'LEGACYCOST%') AS legacy_fee_paid_sum,
                        COUNT(*) FILTER (WHERE component_code LIKE 'LEGACYCOST%') AS legacy_fee_count
                    FROM c_order_fee_items
                    WHERE is_deleted = false
                    GROUP BY order_id
                )
                SELECT
                    o.id,
                    o.order_no,
                    o.student_id,
                    o.customer_name,
                    o.product_name,
                    o.amount,
                    o.paid_amount,
                    o.payment_status,
                    o.status,
                    o.source_type,
                    o.legacy_student_id,
                    o.legacy_student_num,
                    o.order_effect_status,
                    s.student_name,
                    s.id_card_no,
                    COALESCE(fee.fee_amount_sum, 0) AS fee_amount_sum,
                    COALESCE(fee.fee_paid_sum, 0) AS fee_paid_sum,
                    COALESCE(fee.legacy_fee_amount_sum, 0) AS legacy_fee_amount_sum,
                    COALESCE(fee.legacy_fee_paid_sum, 0) AS legacy_fee_paid_sum,
                    COALESCE(fee.legacy_fee_count, 0) AS legacy_fee_count
                FROM c_orders o
                LEFT JOIN students s ON s.id = o.student_id
                LEFT JOIN fee ON fee.order_id = o.id
                WHERE o.is_deleted = false
                """
            )
        ).mappings().all()

    students_by_id_card: dict[str, list[dict[str, Any]]] = {}
    for row in student_rows:
        id_info = split_id_card(row["id_card_no"])
        base_id_card = id_info["base"]
        if not base_id_card:
            continue
        item = dict(row)
        item["base_id_card_no"] = base_id_card
        students_by_id_card.setdefault(base_id_card, []).append(item)

    orders_by_id_card: dict[str, list[dict[str, Any]]] = {}
    orders_by_student_name: dict[str, list[dict[str, Any]]] = {}
    for row in order_rows:
        id_info = split_id_card(row["id_card_no"])
        base_id_card = id_info["base"]
        item = dict(row)
        for key in ["amount", "paid_amount", "fee_amount_sum", "fee_paid_sum", "legacy_fee_amount_sum", "legacy_fee_paid_sum"]:
            item[key] = Decimal(str(item.get(key) or "0.00")).quantize(Decimal("0.01"))
        if base_id_card:
            orders_by_id_card.setdefault(base_id_card, []).append(item)
        for name in {normalize_text(row["student_name"]), normalize_text(row["customer_name"])}:
            if name:
                orders_by_student_name.setdefault(name, []).append(item)
    for name, rows in list(orders_by_student_name.items()):
        deduped = {row["id"]: row for row in rows}
        orders_by_student_name[name] = list(deduped.values())
    return {
        "studentsByIdCard": students_by_id_card,
        "ordersByIdCard": orders_by_id_card,
        "ordersByStudentName": orders_by_student_name,
    }


def order_amount_matches(ledger_amount: Decimal, order: dict[str, Any]) -> bool:
    """Return whether one ledger amount matches current order or migrated costs amount."""
    amount_candidates = [
        order["amount"],
        order["paid_amount"],
        order["fee_amount_sum"],
        order["fee_paid_sum"],
        order["legacy_fee_amount_sum"],
        order["legacy_fee_paid_sum"],
    ]
    return any(abs(ledger_amount - amount) <= Decimal("1.00") for amount in amount_candidates)


def best_order_match(ledger_row: dict[str, Any], orders: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Find the best current order candidate for one ledger summary row."""
    best: dict[str, Any] | None = None
    for order in orders:
        product_score = product_match_score(ledger_row["paymentProject"], order.get("product_name") or "")
        amount_match = order_amount_matches(ledger_row["totalAmount"], order)
        score = product_score + (50 if amount_match else 0)
        candidate = {"order": order, "productScore": product_score, "amountMatch": amount_match, "score": score}
        if best is None or candidate["score"] > best["score"]:
            best = candidate
    return best


def lookup_student_by_old_identity(identity_num: str, cache: dict[str, list[dict[str, str]]]) -> list[dict[str, str]]:
    """Query old-system identity mapping API with a per-run cache."""
    if identity_num in cache:
        return cache[identity_num]
    url = f"{OLD_IDENTITY_LOOKUP_URL}?{urllib.parse.urlencode({'identity_num': identity_num})}"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        cache[identity_num] = []
        return []
    if payload.get("code") != 200 or not isinstance(payload.get("data"), list):
        cache[identity_num] = []
        return []
    rows: list[dict[str, str]] = []
    for item in payload["data"]:
        if not isinstance(item, dict):
            continue
        mapped_id = split_id_card(item.get("identity_num")).get("base", "")
        if not mapped_id:
            continue
        rows.append(
            {
                "name": normalize_text(item.get("name")),
                "identity_num": mapped_id,
                "phone_number": normalize_text(item.get("phone_number")),
            }
        )
    cache[identity_num] = rows
    return rows


def apply_old_identity_mapping(row: dict[str, Any], mapped: dict[str, str] | None) -> dict[str, Any]:
    """Attach old identity mapping fields to one report row."""
    if not mapped:
        return row
    return {
        **row,
        "oldIdentityBaseIdCard": row.get("baseIdCard", ""),
        "mappedStudentName": mapped.get("name", ""),
        "mappedBaseIdCard": mapped.get("identity_num", ""),
        "mappedPhoneNumber": mapped.get("phone_number", ""),
    }


def apply_name_order_match(row: dict[str, Any], order: dict[str, Any] | None) -> dict[str, Any]:
    """Attach name-only order matching fields to one report row."""
    if not order:
        return row
    return {
        **row,
        "nameMatchKey": normalize_text(row.get("studentName")),
        "nameMatchedStudentName": normalize_text(order.get("student_name")),
        "nameMatchedCustomerName": normalize_text(order.get("customer_name")),
    }


def order_report_fields(order: dict[str, Any]) -> dict[str, Any]:
    """Return common report fields for one matched order."""
    return {
        "orderId": order["id"],
        "orderNo": order["order_no"],
        "orderProductName": order["product_name"],
        "orderAmount": order["amount"],
        "orderPaidAmount": order["paid_amount"],
        "legacyCostAmount": order["legacy_fee_amount_sum"],
        "legacyCostPaidAmount": order["legacy_fee_paid_sum"],
        "orderPaymentStatus": order["payment_status"],
        "orderStatus": order["status"],
    }


def build_id_only_allocation_plan(row: dict[str, Any], orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Allocate one ID-only ledger amount across existing orders by current order amount."""
    remaining = Decimal(str(row.get("totalAmount") or "0.00"))
    plan: list[dict[str, Any]] = []
    sorted_orders = sorted(orders, key=lambda item: Decimal(str(item.get("amount") or "0.00")), reverse=True)
    for order in sorted_orders:
        current_amount = Decimal(str(order.get("amount") or "0.00"))
        if remaining <= 0:
            allocated = Decimal("0.00")
        elif current_amount <= 0:
            allocated = remaining
        else:
            allocated = min(remaining, current_amount)
        remaining -= allocated
        plan.append(
            {
                "orderNo": order.get("order_no"),
                "orderProductName": order.get("product_name"),
                "currentOrderAmount": current_amount,
                "allocatedLedgerAmount": allocated,
                "targetOrderAmount": allocated,
                "targetOrderType": "FREE_SERVICE" if allocated == 0 else "LEDGER_AMOUNT",
            }
        )
    if remaining > 0 and plan:
        plan[-1]["allocatedLedgerAmount"] = Decimal(str(plan[-1]["allocatedLedgerAmount"])) + remaining
        plan[-1]["targetOrderAmount"] = Decimal(str(plan[-1]["targetOrderAmount"])) + remaining
    return plan


def append_invoice_and_rebate_candidates(
    samples: dict[str, list[dict[str, Any]]],
    sample: dict[str, Any],
    sample_limit: int,
) -> tuple[bool, bool]:
    """Append invoice and rebate import candidates for a matched non-refund row."""
    if has_refund_marker(sample):
        return False, False
    has_invoice = False
    has_rebate = False
    if sample.get("invoiceDate") and sample.get("invoiceAmount", Decimal("0.00")) > Decimal("0.00"):
        append_sample(
            samples["invoiceImportSamples"],
            {**sample, "proposedAction": "IMPORT_INVOICE_RECORD"},
            sample_limit,
        )
        has_invoice = True
    if sample.get("rebateDate") and sample.get("rebateAmount", Decimal("0.00")) > Decimal("0.00"):
        append_sample(
            samples["rebateImportSamples"],
            {**sample, "proposedAction": "IMPORT_REBATE_RECORD"},
            sample_limit,
        )
        has_rebate = True
    return has_invoice, has_rebate


def build_database_students_missing_from_ledger_samples(
    students_by_id: dict[str, list[dict[str, Any]]],
    orders_by_id: dict[str, list[dict[str, Any]]],
    ledger_id_cards: set[str],
    sample_limit: int,
) -> tuple[int, int, list[dict[str, Any]]]:
    """Build current-system student rows whose ID cards are absent from the ledger summary."""
    missing_base_ids = sorted(set(students_by_id) - ledger_id_cards)
    rows: list[dict[str, Any]] = []
    student_count = 0
    for base_id_card in missing_base_ids:
        for student in students_by_id[base_id_card]:
            student_count += 1
            orders = orders_by_id.get(base_id_card) or []
            row = {
                "studentId": student.get("id"),
                "systemStudentName": student.get("student_name"),
                "systemStudentPhone": student.get("phone"),
                "systemIdCard": student.get("id_card_no"),
                "baseIdCard": base_id_card,
                "systemOrderCount": len(orders),
            }
            if orders:
                row.update(
                    {
                        "orderId": orders[0]["id"],
                        "orderNo": orders[0]["order_no"],
                        "orderProductName": orders[0]["product_name"],
                        "orderAmount": orders[0]["amount"],
                        "orderPaidAmount": orders[0]["paid_amount"],
                        "orderPaymentStatus": orders[0]["payment_status"],
                        "orderStatus": orders[0]["status"],
                    }
                )
            append_sample(rows, row, sample_limit)
    return len(missing_base_ids), student_count, rows


def analyze_current_database_match(ledger_rows: list[dict[str, Any]], sample_limit: int) -> dict[str, Any]:
    """Compare ledger summary rows with current database students and orders."""
    base_totals: dict[str, Decimal] = {}
    for row in ledger_rows:
        if row["baseIdCard"]:
            base_totals[row["baseIdCard"]] = base_totals.get(row["baseIdCard"], Decimal("0.00")) + row["totalAmount"]

    index = load_current_order_index()
    students_by_id = index["studentsByIdCard"]
    orders_by_id = index["ordersByIdCard"]
    orders_by_name = index["ordersByStudentName"]
    status_counter: Counter[str] = Counter()
    samples: dict[str, list[dict[str, Any]]] = {
        "strongMatchSamples": [],
        "oldIdentityMappedMatchSamples": [],
        "nameUniqueOrderMatchSamples": [],
        "numericSuffixNameMatchSamples": [],
        "noIdNameMatchSamples": [],
        "specialLedgerSamples": [],
        "singleOrderIdMatchSamples": [],
        "amountOnlyMatchSamples": [],
        "productOnlyMatchSamples": [],
        "idOnlyAllocationSamples": [],
        "noOrderSamples": [],
        "skippedNoIdSamples": [],
        "skippedZeroNetSamples": [],
        "skippedZeroRefundSamples": [],
        "refundOrderCorrectionSamples": [],
        "freeServiceOrderCorrectionSamples": [],
        "zeroAmountServiceFirstSamples": [],
        "zeroAmountNoOrderSamples": [],
        "receivableServiceFirstSamples": [],
        "receivableNoOrderSamples": [],
        "invoiceImportSamples": [],
        "rebateImportSamples": [],
    }
    candidate_rows = 0
    skipped_rows = 0
    matched_rows = 0
    ledger_id_cards: set[str] = set()
    matched_order_ids: set[int] = set()
    old_identity_cache: dict[str, list[dict[str, str]]] = {}
    old_identity_mapped_rows = 0
    old_identity_match_rows = 0
    name_unique_order_match_rows = 0
    numeric_suffix_name_match_rows = 0
    no_id_name_match_rows = 0
    special_ledger_rows = 0
    id_only_allocation_rows = 0
    invoice_import_rows = 0
    rebate_import_rows = 0

    for row in ledger_rows:
        base_id_card = row["baseIdCard"]
        if not base_id_card:
            candidate_rows += 1
            name_orders = orders_by_name.get(normalize_text(row.get("studentName"))) or []
            if len(name_orders) == 1:
                order = name_orders[0]
                matched_rows += 1
                matched_order_ids.add(order["id"])
                is_numeric_id_without_base = is_numeric_id_card_suffix(row.get("idCardSuffix", ""))
                sample = {
                    **apply_name_order_match(row, order),
                    **order_report_fields(order),
                    "proposedAction": (
                        "MATCH_NUMERIC_SUFFIX_UNIQUE_NAME_ORDER_USE_SYSTEM"
                        if is_numeric_id_without_base
                        else "MATCH_NO_ID_UNIQUE_NAME_ORDER_ADJUST_TO_LEDGER"
                    ),
                }
                if row.get("examUnpaidAmount", Decimal("0.00")) > Decimal("0.00"):
                    append_sample(
                        samples["receivableServiceFirstSamples"],
                        {
                            **sample,
                            "targetOrderAmount": service_first_order_amount(row),
                            "receivableAmount": row.get("examUnpaidAmount", Decimal("0.00")),
                            "proposedAction": "CREATE_RECEIVABLE_AND_MARK_SERVICE_FIRST",
                        },
                        sample_limit,
                    )
                has_invoice, has_rebate = append_invoice_and_rebate_candidates(samples, sample, sample_limit)
                if has_invoice:
                    invoice_import_rows += 1
                if has_rebate:
                    rebate_import_rows += 1
                if is_numeric_id_without_base:
                    numeric_suffix_name_match_rows += 1
                    append_sample(samples["numericSuffixNameMatchSamples"], sample, sample_limit)
                    status_counter["NUMERIC_SUFFIX_NAME_MATCH"] += 1
                else:
                    no_id_name_match_rows += 1
                    append_sample(samples["noIdNameMatchSamples"], sample, sample_limit)
                    status_counter["NO_ID_NAME_MATCH"] += 1
            else:
                special_ledger_rows += 1
                status_counter["CREATE_SPECIAL_LEDGER"] += 1
                append_sample(
                    samples["specialLedgerSamples"],
                    {**row, "proposedAction": "CREATE_SPECIAL_LEDGER"},
                    sample_limit,
                )
            continue
        ledger_id_cards.add(base_id_card)
        is_zero_refund = row["totalAmount"] == Decimal("0.00") and row["refundTags"]
        is_zero_net = base_totals.get(base_id_card) == Decimal("0.00")
        is_appraisal = is_appraisal_project(row["paymentProject"])
        if (is_zero_refund or is_zero_net) and is_appraisal:
            skipped_rows += 1
            if is_zero_refund:
                status_counter["SKIP_APPRAISAL_ZERO_REFUND"] += 1
                append_sample(samples["skippedZeroRefundSamples"], row, sample_limit)
            else:
                status_counter["SKIP_APPRAISAL_ZERO_NET_ID"] += 1
                append_sample(samples["skippedZeroNetSamples"], row, sample_limit)
            continue

        candidate_rows += 1
        match_id_card = base_id_card
        mapped_student: dict[str, str] | None = None
        numeric_suffix_name_order: dict[str, Any] | None = None
        if is_numeric_id_card_suffix(row.get("idCardSuffix", "")):
            name_orders = orders_by_name.get(normalize_text(row.get("studentName"))) or []
            if len(name_orders) == 1:
                numeric_suffix_name_order = name_orders[0]
        if not numeric_suffix_name_order and not students_by_id.get(match_id_card):
            mapped_students = lookup_student_by_old_identity(match_id_card, old_identity_cache)
            for mapped in mapped_students:
                mapped_id_card = mapped["identity_num"]
                if students_by_id.get(mapped_id_card) or orders_by_id.get(mapped_id_card):
                    mapped_student = mapped
                    match_id_card = mapped_id_card
                    old_identity_mapped_rows += 1
                    break

        name_matched_order: dict[str, Any] | None = None
        orders = [numeric_suffix_name_order] if numeric_suffix_name_order else (orders_by_id.get(match_id_card) or [])
        if not orders and not mapped_student and not students_by_id.get(match_id_card):
            name_orders = orders_by_name.get(normalize_text(row.get("studentName"))) or []
            if len(name_orders) == 1:
                name_matched_order = name_orders[0]
                orders = name_orders
        if not orders:
            row_with_mapping = apply_old_identity_mapping(row, mapped_student)
            if students_by_id.get(match_id_card):
                status_counter["NO_ORDER"] += 1
                append_sample(samples["noOrderSamples"], row_with_mapping, sample_limit)
                if row.get("examUnpaidAmount", Decimal("0.00")) > Decimal("0.00"):
                    receivable_sample = {**row_with_mapping, "proposedAction": "CREATE_RECEIVABLE_NEEDS_ORDER"}
                    append_sample(samples["receivableNoOrderSamples"], receivable_sample, sample_limit)
            else:
                status_counter["CREATE_SPECIAL_LEDGER_NO_STUDENT"] += 1
                special_ledger_rows += 1
                special_sample = {
                    **row_with_mapping,
                    "specialLedgerReason": "系统无学员，后续学员进入后人工创建关联流水",
                    "proposedAction": "CREATE_SPECIAL_LEDGER_NO_STUDENT",
                }
                append_sample(samples["specialLedgerSamples"], special_sample, sample_limit)
            continue

        best = best_order_match(row, orders)
        if best is None:
            status_counter["NO_ORDER"] += 1
            row_with_mapping = apply_old_identity_mapping(row, mapped_student)
            append_sample(samples["noOrderSamples"], row_with_mapping, sample_limit)
            if row.get("examUnpaidAmount", Decimal("0.00")) > Decimal("0.00"):
                receivable_sample = {**row_with_mapping, "proposedAction": "CREATE_RECEIVABLE_NEEDS_ORDER"}
                append_sample(samples["receivableNoOrderSamples"], receivable_sample, sample_limit)
            continue
        order = best["order"]
        matched_order_ids.add(order["id"])
        product_matched = best["productScore"] >= 2 or best["productScore"] >= 80
        sample = {
            **apply_name_order_match(apply_old_identity_mapping(row, mapped_student), name_matched_order),
            **order_report_fields(order),
            "productScore": best["productScore"],
            "amountMatch": best["amountMatch"],
        }
        if mapped_student:
            old_identity_match_rows += 1
            append_sample(samples["oldIdentityMappedMatchSamples"], sample, sample_limit)
        if name_matched_order:
            name_unique_order_match_rows += 1
            append_sample(samples["nameUniqueOrderMatchSamples"], sample, sample_limit)
        if numeric_suffix_name_order:
            numeric_suffix_name_match_rows += 1
            sample["proposedAction"] = "MATCH_NUMERIC_SUFFIX_UNIQUE_NAME_ORDER_USE_SYSTEM"
            append_sample(samples["numericSuffixNameMatchSamples"], sample, sample_limit)
        if row.get("examUnpaidAmount", Decimal("0.00")) > Decimal("0.00"):
            receivable_sample = {
                **sample,
                "targetOrderAmount": service_first_order_amount(row),
                "receivableAmount": row.get("examUnpaidAmount", Decimal("0.00")),
                "proposedAction": "CREATE_RECEIVABLE_AND_MARK_SERVICE_FIRST",
            }
            append_sample(samples["receivableServiceFirstSamples"], receivable_sample, sample_limit)
        has_invoice, has_rebate = append_invoice_and_rebate_candidates(samples, sample, sample_limit)
        if has_invoice:
            invoice_import_rows += 1
        if has_rebate:
            rebate_import_rows += 1
        if is_zero_refund or is_zero_net or row["totalAmount"] == Decimal("0.00"):
            action = zero_amount_action(row)
            sample["proposedAction"] = action
            if action == "MARK_REFUNDED_ORDER":
                matched_rows += 1
                status_counter["ZERO_MARK_REFUNDED_ORDER"] += 1
                append_sample(samples["refundOrderCorrectionSamples"], sample, sample_limit)
            elif action == "MARK_FREE_SERVICE_ORDER":
                matched_rows += 1
                status_counter["ZERO_MARK_FREE_SERVICE_ORDER"] += 1
                sample["targetOrderAmount"] = Decimal("0.00")
                append_sample(samples["freeServiceOrderCorrectionSamples"], sample, sample_limit)
            elif row.get("examUnpaidAmount", Decimal("0.00")) > Decimal("0.00"):
                matched_rows += 1
                status_counter["ZERO_SERVICE_FIRST_RECEIVABLE"] += 1
                service_first_sample = {
                    **sample,
                    "targetOrderAmount": service_first_order_amount(row),
                    "receivableAmount": row.get("examUnpaidAmount", Decimal("0.00")),
                    "proposedAction": "MARK_SERVICE_FIRST_AND_CREATE_RECEIVABLE",
                }
                append_sample(samples["zeroAmountServiceFirstSamples"], service_first_sample, sample_limit)
            else:
                matched_rows += 1
                status_counter["ZERO_MARK_FREE_SERVICE_ORDER"] += 1
                sample["targetOrderAmount"] = Decimal("0.00")
                sample["proposedAction"] = "MARK_FREE_SERVICE_ORDER"
                append_sample(samples["freeServiceOrderCorrectionSamples"], sample, sample_limit)
            continue
        if numeric_suffix_name_order:
            matched_rows += 1
            status_counter["NUMERIC_SUFFIX_NAME_MATCH"] += 1
            continue
        if name_matched_order:
            matched_rows += 1
            status_counter["NAME_UNIQUE_ORDER_MATCH"] += 1
            sample["proposedAction"] = "MATCH_UNIQUE_NAME_ORDER_ADJUST_TO_LEDGER"
            continue
        if best["amountMatch"] and product_matched:
            matched_rows += 1
            status_counter["STRONG_MATCH"] += 1
            append_sample(samples["strongMatchSamples"], sample, sample_limit)
        elif best["amountMatch"]:
            matched_rows += 1
            status_counter["AMOUNT_ONLY_MATCH"] += 1
            sample["proposedAction"] = "USE_SYSTEM_ORDER_PRODUCT"
            append_sample(samples["amountOnlyMatchSamples"], sample, sample_limit)
        elif product_matched:
            matched_rows += 1
            status_counter["PRODUCT_ONLY_MATCH"] += 1
            sample["proposedAction"] = "ADJUST_ORDER_AMOUNT_TO_LEDGER"
            append_sample(samples["productOnlyMatchSamples"], sample, sample_limit)
        elif len(orders) == 1:
            matched_rows += 1
            status_counter["SINGLE_ORDER_ID_MATCH"] += 1
            sample["proposedAction"] = "MATCH_UNIQUE_ID_ORDER_ADJUST_TO_LEDGER"
            append_sample(samples["singleOrderIdMatchSamples"], sample, sample_limit)
        else:
            matched_rows += 1
            id_only_allocation_rows += 1
            status_counter["ID_ONLY_ALLOCATE_BY_ORDER_AMOUNT"] += 1
            sample["allocationPlan"] = build_id_only_allocation_plan(row, orders)
            sample["proposedAction"] = "ALLOCATE_ID_ONLY_BY_EXISTING_ORDER_AMOUNT"
            append_sample(samples["idOnlyAllocationSamples"], sample, sample_limit)

    database_order_base_ids = set(orders_by_id.keys())
    database_student_base_ids = set(students_by_id.keys())
    missing_student_base_id_count, missing_student_count, missing_student_samples = build_database_students_missing_from_ledger_samples(
        students_by_id,
        orders_by_id,
        ledger_id_cards,
        sample_limit,
    )
    return {
        "standard": "2021-2026收款汇总",
        "matchKeys": ["基础身份证号", "缴款项目/产品名", "合计金额"],
        "ledgerRows": len(ledger_rows),
        "candidateRows": candidate_rows,
        "skippedRows": skipped_rows,
        "matchedRows": matched_rows,
        "statusCounts": dict(status_counter),
        "ledgerDistinctBaseIdCards": len(ledger_id_cards),
        "databaseDistinctOrderBaseIdCards": len(database_order_base_ids),
        "databaseDistinctStudentBaseIdCards": len(database_student_base_ids),
        "databaseOrderBaseIdsNotInLedger": len(database_order_base_ids - ledger_id_cards),
        "databaseStudentBaseIdsNotInLedger": missing_student_base_id_count,
        "databaseStudentRowsNotInLedger": missing_student_count,
        "matchedOrderCount": len(matched_order_ids),
        "oldIdentityMappedRows": old_identity_mapped_rows,
        "oldIdentityMatchedRows": old_identity_match_rows,
        "nameUniqueOrderMatchedRows": name_unique_order_match_rows,
        "numericSuffixNameMatchedRows": numeric_suffix_name_match_rows,
        "noIdNameMatchedRows": no_id_name_match_rows,
        "specialLedgerRows": special_ledger_rows,
        "idOnlyAllocationRows": id_only_allocation_rows,
        "invoiceImportRows": invoice_import_rows,
        "rebateImportRows": rebate_import_rows,
        "databaseStudentsNotInLedgerSamples": missing_student_samples,
        **samples,
    }


def main() -> None:
    """Run the read-only legacy payment ledger analyzer."""
    parser = argparse.ArgumentParser(description="Analyze legacy payment ledger workbook without database writes")
    parser.add_argument(
        "--file",
        action="append",
        dest="files",
        help="XLSX file path; can be provided multiple times. Defaults to 2021-2023 and 2024-2026 ledgers.",
    )
    parser.add_argument("--output", help="Optional JSON output path")
    parser.add_argument("--sample-limit", type=int, default=20, help="Max sample rows per anomaly bucket")
    args = parser.parse_args()
    input_files = [Path(file_path) for file_path in (args.files or DEFAULT_FILES)]
    result = analyze_workbooks(input_files, max(args.sample_limit, 0))
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(output + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
