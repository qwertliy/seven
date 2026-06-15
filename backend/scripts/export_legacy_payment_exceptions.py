from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from analyze_legacy_payment_ledger import (
    DEFAULT_FILES,
    analyze_current_database_match,
    collect_summary_ledger_rows,
    serializable,
)


OUTPUT_FILE = Path("../rb_local/tmp/legacy_payment_report/legacy_payment_review_items_2021_2026.xlsx")
MAX_SAMPLE_LIMIT = 200_000

FIELD_LABELS = {
    "sourceFile": "来源文件",
    "sourceSheet": "来源工作表",
    "row": "表格行号",
    "studentName": "学员姓名",
    "rawIdCard": "原始身份证号",
    "baseIdCard": "基础身份证号",
    "idCardSuffix": "身份证后缀",
    "paymentProject": "缴款项目",
    "courseFeeAmount": "培训费",
    "appraisalFeeAmount": "鉴定费",
    "otherAmount": "其他费用",
    "totalAmount": "合计金额",
    "examUnpaidAmount": "已考未收金额",
    "invoiceDateRaw": "原始开票日期",
    "invoiceDate": "取最新开票日期",
    "invoiceAmount": "开票金额",
    "rebateDateRaw": "原始返费日期",
    "rebateDate": "取最新返费日期",
    "rebateAmount": "返费金额",
    "targetOrderAmount": "目标订单金额",
    "receivableAmount": "应收账款金额",
    "allocationPlan": "订单分配计划",
    "specialLedgerReason": "特殊流水原因",
    "refundTags": "退款/退学标签",
    "invoiceTags": "发票状态标签",
    "rowText": "整行文本",
    "oldIdentityBaseIdCard": "台账旧身份证",
    "mappedStudentName": "接口返回姓名",
    "mappedBaseIdCard": "接口返回新身份证",
    "mappedPhoneNumber": "接口返回手机号",
    "nameMatchKey": "姓名匹配键",
    "nameMatchedStudentName": "系统学员姓名",
    "nameMatchedCustomerName": "订单客户名",
    "studentId": "系统学员主键",
    "systemStudentName": "系统学员姓名",
    "systemStudentPhone": "系统学员手机号",
    "systemIdCard": "系统身份证号",
    "systemOrderCount": "系统订单数",
    "orderId": "订单主键",
    "orderNo": "订单编号",
    "orderProductName": "系统订单产品",
    "orderAmount": "订单金额",
    "orderPaidAmount": "订单已付金额",
    "legacyCostAmount": "已迁移费用金额",
    "legacyCostPaidAmount": "已迁移已付金额",
    "orderPaymentStatus": "订单付款状态",
    "orderStatus": "订单状态",
    "productScore": "产品匹配分",
    "amountMatch": "金额是否匹配",
    "proposedAction": "拟处理动作",
}

VALUE_LABELS = {
    "PAID": "已付款",
    "UNPAID": "未付款",
    "PARTIAL_PAID": "部分付款",
    "PENDING_PAY": "待付款",
    "CANCELLED": "已取消",
    "REFUNDED": "已退费",
    "MARK_REFUNDED_ORDER": "修正为退费订单",
    "MARK_FREE_SERVICE_ORDER": "修正为免费服务订单",
    "ZERO_AMOUNT_REVIEW": "零金额待人工复核",
    "ADJUST_ORDER_AMOUNT_TO_LEDGER": "按台账金额修正订单",
    "MATCH_UNIQUE_ID_ORDER_ADJUST_TO_LEDGER": "身份证唯一订单直接匹配并按台账修正",
    "MATCH_UNIQUE_NAME_ORDER_ADJUST_TO_LEDGER": "姓名唯一订单直接匹配并按台账修正",
    "MATCH_NO_ID_UNIQUE_NAME_ORDER_ADJUST_TO_LEDGER": "无身份证按姓名唯一订单匹配并按台账修正",
    "MATCH_NUMERIC_SUFFIX_UNIQUE_NAME_ORDER_USE_SYSTEM": "数字身份证后缀按姓名唯一订单匹配，以系统为准",
    "CREATE_SPECIAL_LEDGER": "生成特殊流水",
    "CREATE_SPECIAL_LEDGER_NO_STUDENT": "系统无学员，生成特殊流水",
    "CREATE_RECEIVABLE_AND_MARK_SERVICE_FIRST": "生成应收账款并设置先服务后收费",
    "CREATE_RECEIVABLE_NEEDS_ORDER": "需先补订单再生成应收账款",
    "CREATE_RECEIVABLE_NEEDS_STUDENT_ORDER": "需先补学员和订单再生成应收账款",
    "MARK_SERVICE_FIRST_AND_CREATE_RECEIVABLE": "设置先服务后收费并生成应收账款",
    "USE_SYSTEM_ORDER_PRODUCT": "以系统订单产品为准",
    "ALLOCATE_ID_ONLY_BY_EXISTING_ORDER_AMOUNT": "仅身份证匹配按现有订单金额分配",
    "IMPORT_INVOICE_RECORD": "导入开票记录",
    "IMPORT_REBATE_RECORD": "导入返费记录",
}

COMMON_COLUMNS = [
    "sourceFile",
    "sourceSheet",
    "row",
    "studentName",
    "rawIdCard",
    "baseIdCard",
    "idCardSuffix",
    "paymentProject",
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
    "targetOrderAmount",
    "receivableAmount",
    "refundTags",
    "invoiceTags",
    "rowText",
    "oldIdentityBaseIdCard",
    "mappedStudentName",
    "mappedBaseIdCard",
    "mappedPhoneNumber",
    "nameMatchKey",
    "nameMatchedStudentName",
    "nameMatchedCustomerName",
    "studentId",
    "systemStudentName",
    "systemStudentPhone",
    "systemIdCard",
    "systemOrderCount",
    "orderId",
    "orderNo",
    "orderProductName",
    "orderAmount",
    "orderPaidAmount",
    "legacyCostAmount",
    "legacyCostPaidAmount",
    "orderPaymentStatus",
    "orderStatus",
    "productScore",
    "amountMatch",
    "proposedAction",
    "allocationPlan",
    "specialLedgerReason",
]

SHEET_DEFINITIONS = [
    ("数字身份证后缀姓名匹配", "numericSuffixNameMatchSamples", "身份证后缀为纯数字时，按缴款人姓名匹配系统唯一订单，匹配成功后以系统订单和身份证信息为准。"),
    ("数字身份证后缀未匹配", "numericIdCardSuffixRows", "身份证后缀为纯数字且姓名未匹配系统唯一订单，保留人工处理。"),
    ("无身份证姓名匹配", "noIdNameMatchSamples", "无法提取基础身份证号时，按缴款人姓名匹配当前系统唯一订单。"),
    ("无身份证特殊流水", "specialLedgerSamples", "无法提取基础身份证号且姓名未匹配唯一订单，导入时生成特殊流水。"),
    ("零金额先服务后收费", "zeroAmountServiceFirstSamples", "合计为 0 且已考未收有金额，订单金额取已考未收金额并生成应收账款。"),
    ("有学员无订单", "noOrderSamples", "当前系统有学员，但未匹配到订单。"),
    ("旧身份证接口匹配", "oldIdentityMappedMatchSamples", "当前系统未按台账身份证匹配到学员时，通过旧身份接口取得新身份证后匹配到订单。"),
    ("姓名唯一订单匹配", "nameUniqueOrderMatchSamples", "身份证和旧身份接口均未匹配时，按学员姓名查到当前系统唯一订单，视为可对应。"),
    ("身份证唯一订单匹配", "singleOrderIdMatchSamples", "同一身份证在系统只有一个订单，缴款项目/产品名不作为阻断条件，直接匹配该订单并按台账修正。"),
    ("仅身份证匹配分配", "idOnlyAllocationSamples", "同一身份证下多个订单无法按产品/金额定位时，按现有订单金额分配台账金额，不足修正剩余金额，剩余为 0 改免费服务。"),
    ("按台账金额修正订单", "productOnlyMatchSamples", "身份证和产品已匹配，金额不一致时以台账金额为准修正系统订单和费用。"),
    ("金额匹配产品用系统产品", "amountOnlyMatchSamples", "身份证和金额匹配但产品名未充分匹配；导入时以系统订单产品为准。"),
    ("已考未收生成应收", "receivableServiceFirstSamples", "已考未收金额大于 0 且已匹配订单；导入时生成应收账款，并将订单设置为先服务后收费。"),
    ("已考未收未匹配订单", "receivableNoOrderSamples", "已考未收金额大于 0 但未匹配到可绑定订单；需先补学员/订单再生成应收。"),
    ("开票记录导入", "invoiceImportSamples", "非退学/退费订单，存在开票日期和开票金额；日期多值时取最新日期导入开票记录。"),
    ("返费记录导入", "rebateImportSamples", "非退学/退费订单，存在返费日期和返费金额；日期多值时取最新日期导入返费记录。"),
    ("鉴定费零净额跳过", "skippedZeroNetSamples", "鉴定费零净额，按规则跳过收入导入。"),
    ("鉴定费退款冲抵跳过", "skippedZeroRefundSamples", "鉴定费退款冲抵，按规则跳过收入导入。"),
    ("拟修正退费订单", "refundOrderCorrectionSamples", "非鉴定费且有退费/退学/退款标记，拟修正原订单为退费订单。"),
    ("拟修正免费服务订单", "freeServiceOrderCorrectionSamples", "非鉴定费且包含免费关键字，拟修正原订单为免费服务订单。"),
    ("系统有但台账无学员", "databaseStudentsNotInLedgerSamples", "当前系统存在有效身份证学员，但该基础身份证未出现在 2021-2026 台账汇总中。"),
]


def display_value(value: Any) -> Any:
    """Convert values to readable Excel cell values."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, list):
        return "、".join(str(VALUE_LABELS.get(str(item), item)) for item in value)
    value = serializable(value)
    if isinstance(value, dict):
        return "，".join(f"{FIELD_LABELS.get(str(key), key)}：{display_value(item)}" for key, item in value.items())
    text = str(value)
    return VALUE_LABELS.get(text, text)


def ordered_columns(rows: list[dict[str, Any]]) -> list[str]:
    """Return stable export columns for the given rows."""
    keys = set().union(*(row.keys() for row in rows)) if rows else set()
    ordered = [key for key in COMMON_COLUMNS if key in keys]
    return ordered + sorted(key for key in keys if key not in set(ordered))


def write_rows(ws: Any, title: str, note: str, rows: list[dict[str, Any]]) -> None:
    """Write one category sheet with headers, data rows, and basic formatting."""
    columns = ordered_columns(rows)
    ws["A1"] = title
    ws["A2"] = note
    ws["A3"] = f"共 {len(rows)} 行"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"].font = Font(color="666666")
    ws["A3"].font = Font(color="666666")
    if not columns:
        ws["A5"] = "暂无数据"
        return

    header_row = 5
    for col_index, key in enumerate(columns, start=1):
        cell = ws.cell(row=header_row, column=col_index, value=FIELD_LABELS.get(key, key))
        cell.font = Font(bold=True, color="1F2933")
        cell.fill = PatternFill("solid", fgColor="EDEBE3")
        cell.alignment = Alignment(vertical="top", wrap_text=False)

    for row_index, row in enumerate(rows, start=header_row + 1):
        for col_index, key in enumerate(columns, start=1):
            cell = ws.cell(row=row_index, column=col_index, value=display_value(row.get(key)))
            cell.alignment = Alignment(vertical="top", wrap_text=False)

    ws.freeze_panes = "A6"
    ws.auto_filter.ref = f"A5:{get_column_letter(len(columns))}{max(header_row + 1, header_row + len(rows))}"
    for col_index, key in enumerate(columns, start=1):
        width = 14
        if key in {"sourceFile", "sourceSheet", "paymentProject", "orderProductName"}:
            width = 28
        elif key in {"rawIdCard", "baseIdCard", "rowText"}:
            width = 34 if key != "rowText" else 72
        elif key in {"studentName", "orderNo", "refundTags", "invoiceTags", "proposedAction", "examUnpaidAmount"}:
            width = 18
        ws.column_dimensions[get_column_letter(col_index)].width = width


def build_exception_workbook() -> Path:
    """Build the full exception workbook from 2021-2026 legacy payment ledgers."""
    ledger_rows: list[dict[str, Any]] = []
    for file_path in DEFAULT_FILES:
        path = Path(file_path)
        ledger_rows.extend(collect_summary_ledger_rows(path))

    match = analyze_current_database_match(ledger_rows, MAX_SAMPLE_LIMIT)
    matched_numeric_rows = {
        (row.get("sourceFile"), row.get("sourceSheet"), row.get("row"))
        for row in match.get("numericSuffixNameMatchSamples", [])
    }
    match["numericIdCardSuffixRows"] = [
        row
        for row in ledger_rows
        if str(row.get("idCardSuffix") or "").isdigit()
        and (row.get("sourceFile"), row.get("sourceSheet"), row.get("row")) not in matched_numeric_rows
    ]
    workbook = Workbook()
    summary_ws = workbook.active
    summary_ws.title = "待处理汇总"
    summary_ws["A1"] = "历史缴费台账待处理数据导出"
    summary_ws["A2"] = "来源：2021-2023、2024-2026 两本台账；只读分析，不写入数据库。"
    summary_ws["A1"].font = Font(bold=True, size=14)
    summary_ws["A2"].font = Font(color="666666")
    summary_ws.append([])
    summary_ws.append(["分类", "行数", "说明"])
    for cell in summary_ws[4]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="EDEBE3")

    for sheet_title, sample_key, note in SHEET_DEFINITIONS:
        rows = match.get(sample_key, [])
        summary_ws.append([sheet_title, len(rows), note])
        ws = workbook.create_sheet(sheet_title)
        write_rows(ws, sheet_title, note, rows)

    summary_ws.column_dimensions["A"].width = 28
    summary_ws.column_dimensions["B"].width = 12
    summary_ws.column_dimensions["C"].width = 80
    summary_ws.freeze_panes = "A5"

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(OUTPUT_FILE)
    return OUTPUT_FILE


def main() -> None:
    """Run the exception workbook export."""
    output_file = build_exception_workbook()
    print(output_file.resolve())


if __name__ == "__main__":
    main()
