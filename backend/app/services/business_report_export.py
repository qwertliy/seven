from __future__ import annotations

import json
from collections import defaultdict
from copy import copy
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.services.business_reports import get_business_enrollment_report, get_business_report_work_type_settings


TITLE_FILL = PatternFill(fill_type="solid", fgColor="2F9E99")
HEADER_FILL = PatternFill(fill_type="solid", fgColor="4472C4")
SUBTOTAL_FILL = PatternFill(fill_type="solid", fgColor="D9EAF7")
DEPARTMENT_TOTAL_FILL = PatternFill(fill_type="solid", fgColor="4472C4")
GRAND_TOTAL_FILL = PatternFill(fill_type="solid", fgColor="2F9E99")

DEFAULT_FONT = Font(name="微软雅黑", size=11, color="1F2937")
BOLD_FONT = Font(name="微软雅黑", size=11, bold=True, color="0F172A")
TEAM_NAME_FONT = Font(name="微软雅黑", size=12, bold=True, color="0F172A")
WHITE_BOLD_FONT = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
RED_FONT = Font(name="微软雅黑", size=11, color="FF0000")
RED_BOLD_FONT = Font(name="微软雅黑", size=11, bold=True, color="FF0000")

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
RIGHT = Alignment(horizontal="right", vertical="center")

THIN_BLACK = Side(style="thin", color="000000")

DEFAULT_MONEY_FORMAT = "0.0000"
PERCENT_FORMAT = "0.00%"
INTEGER_FORMAT = "0"
TAIL_COLUMN_COUNT = 8
LEGACY_WORK_TYPE_FIELD_MAP = {
    "中级消防设施操作员": "intermediateCount",
    "中消": "intermediateCount",
    "高级消防设施操作员": "seniorCount",
    "高消": "seniorCount",
    "注册消防工程师": "registeredCount",
    "注消师": "registeredCount",
    "注消": "registeredCount",
    "电工": "electricianCount",
}


def _money_wan(value: object | None) -> float | None:
    """Convert yuan-scale value to ten-thousand-yuan display value."""
    amount = float(value or 0) / 10000
    return amount if amount else None


def _money_sum(rows: list[dict[str, Any]], key: str) -> float:
    """Sum one numeric key from a list of row dicts."""
    return float(sum(float(item.get(key) or 0) for item in rows))


def _is_market_department(department_name: str | None) -> bool:
    """Return whether a department should display group subtotals and targets."""
    return bool(department_name and "市场部" in department_name)


def _normalize_names(values: object | None) -> list[str]:
    """Normalize selected dynamic column names into a unique ordered list."""
    raw_items: list[Any] = []
    if isinstance(values, str) and values.strip():
        text = values.strip()
        try:
            parsed = json.loads(text)
            raw_items = parsed if isinstance(parsed, list) else [text]
        except json.JSONDecodeError:
            raw_items = [item.strip() for item in text.replace("，", ",").split(",")]
    elif isinstance(values, list):
        raw_items = values

    normalized: list[str] = []
    for item in raw_items:
        name = str(item).strip()
        if name and name not in normalized:
            normalized.append(name)
    return normalized


def _product_summary_names(report: dict[str, Any]) -> list[str]:
    """Read dynamic column names from report summaries as a final fallback."""
    names: list[str] = []
    for item in report.get("productSummaries") or []:
        name = str(item.get("key") or item.get("label") or "").strip()
        if name and name not in names:
            names.append(name)
    return names


def _build_work_type_count_map(row: dict[str, Any]) -> dict[str, int]:
    """Normalize one teacher row work-type count payload into a map."""
    count_map = {
        str(item.get("name") or ""): int(item.get("total") or 0)
        for item in row.get("workTypeCounts") or []
        if str(item.get("name") or "")
    }
    for name, field_name in LEGACY_WORK_TYPE_FIELD_MAP.items():
        if name not in count_map and row.get(field_name):
            count_map[name] = int(row.get(field_name) or 0)
    return count_map


def _target_wan(value: object | None, include_target: bool) -> float | None:
    """Return target amount in ten-thousand-yuan only when target calculation applies."""
    if not include_target:
        return None
    amount = _money_wan(value)
    return amount if amount and amount > 0 else None


def _build_row_values(
    *,
    department_name: str | None,
    group_name: str | None,
    teacher_name: str | None,
    work_type_names: list[str],
    work_type_counts: dict[str, int],
    venue_amount: object | None,
    student_count: object | None,
    performance_amount: object | None,
    refund_amount: object | None,
    after_refund_amount: object | None,
    target_amount: object | None,
    include_target: bool,
) -> list[Any]:
    """Build one teacher workbook row payload."""
    after_refund_wan = _money_wan(after_refund_amount)
    target_wan = _target_wan(target_amount, include_target)
    completion_rate = after_refund_wan / target_wan if target_wan and after_refund_wan is not None else None
    difference_amount = after_refund_wan - target_wan if target_wan and after_refund_wan is not None else None
    return [
        department_name,
        group_name,
        teacher_name,
        *[int(work_type_counts.get(name) or 0) or None for name in work_type_names],
        _money_wan(venue_amount),
        int(float(student_count or 0)) or None,
        _money_wan(performance_amount),
        _money_wan(refund_amount),
        after_refund_wan,
        target_wan,
        completion_rate,
        difference_amount,
    ]


def _style_cell(cell, *, fill=None, font=None, border=None, alignment=None, number_format=None) -> None:
    """Apply one style bundle to a single cell."""
    if fill is not None:
        cell.fill = fill
    if font is not None:
        cell.font = font
    if border is not None:
        cell.border = border
    if alignment is not None:
        cell.alignment = alignment
    if number_format is not None:
        cell.number_format = number_format


def _apply_table_border(ws, row_range: range, col_count: int) -> None:
    """Draw a black table border for the exported report."""
    table_border = Border(left=THIN_BLACK, right=THIN_BLACK, top=THIN_BLACK, bottom=THIN_BLACK)
    for row_idx in row_range:
        for col_idx in range(1, col_count + 1):
            cell = ws.cell(row_idx, col_idx)
            cell.border = table_border

    for merged_range in ws.merged_cells.ranges:
        min_col, min_row, max_col, max_row = merged_range.bounds
        for col_idx in range(min_col, max_col + 1):
            top_cell = ws.cell(min_row, col_idx)
            bottom_cell = ws.cell(max_row, col_idx)
            top_border = copy(top_cell.border)
            top_border.top = THIN_BLACK
            top_cell.border = top_border
            bottom_border = copy(bottom_cell.border)
            bottom_border.bottom = THIN_BLACK
            bottom_cell.border = bottom_border
        for row_idx in range(min_row, max_row + 1):
            left_cell = ws.cell(row_idx, min_col)
            right_cell = ws.cell(row_idx, max_col)
            left_border = copy(left_cell.border)
            left_border.left = THIN_BLACK
            left_cell.border = left_border
            right_border = copy(right_cell.border)
            right_border.right = THIN_BLACK
            right_cell.border = right_border


def _merge_header_cells(ws, last_col: int, dynamic_start_col: int, work_type_names: list[str]) -> None:
    """Build the two-row title/header band."""
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_col)
    _style_cell(ws.cell(1, 1), fill=TITLE_FILL, font=WHITE_BOLD_FONT, alignment=CENTER)

    ws.merge_cells(start_row=2, start_column=1, end_row=3, end_column=2)
    ws.merge_cells(start_row=2, start_column=3, end_row=3, end_column=3)
    ws.cell(2, 1).value = "团队"
    ws.cell(2, 3).value = "招生老师"

    for offset, title_text in enumerate(work_type_names):
        col_idx = dynamic_start_col + offset
        ws.merge_cells(start_row=2, start_column=col_idx, end_row=3, end_column=col_idx)
        ws.cell(2, col_idx).value = title_text

    tail_titles = [
        "合场招生金额（单位万元）",
        "招生总人数合计",
        "业绩合计（单位万元）",
        "当月退费（单位万元）",
        "退费后业绩合计（单位万元）",
        "招生目标金额（单位万元）",
        "完成率",
        "差额（单位万元）",
    ]
    tail_start = dynamic_start_col + len(work_type_names)
    for index, title_text in enumerate(tail_titles):
        col_idx = tail_start + index
        ws.merge_cells(start_row=2, start_column=col_idx, end_row=3, end_column=col_idx)
        ws.cell(2, col_idx).value = title_text

    for row_idx in (2, 3):
        for col_idx in range(1, last_col + 1):
            cell = ws.cell(row_idx, col_idx)
            if isinstance(cell, MergedCell):
                continue
            _style_cell(cell, fill=HEADER_FILL, font=WHITE_BOLD_FONT, alignment=CENTER)


def _style_data_row(ws, row_idx: int, last_col: int) -> None:
    """Style one teacher data row."""
    for col_idx in range(1, last_col + 1):
        cell = ws.cell(row_idx, col_idx)
        if isinstance(cell, MergedCell):
            continue
        if col_idx <= 2 and cell.value is not None:
            _style_cell(cell, font=TEAM_NAME_FONT, alignment=CENTER)
        else:
            _style_cell(cell, font=DEFAULT_FONT, alignment=LEFT if col_idx <= 3 else RIGHT)


def _style_total_row(ws, row_idx: int, last_col: int, fill: PatternFill, font: Font) -> None:
    """Style a subtotal or total row."""
    for col_idx in range(1, last_col + 1):
        cell = ws.cell(row_idx, col_idx)
        if isinstance(cell, MergedCell):
            continue
        _style_cell(cell, fill=fill, font=font, alignment=CENTER if col_idx <= 3 else RIGHT)


def _build_total_row_values(
    label: str,
    rows: list[dict[str, Any]],
    work_type_names: list[str],
    *,
    include_target: bool,
    label_column: int = 1,
) -> list[Any]:
    """Build one subtotal or total row."""
    work_type_map: dict[str, int] = defaultdict(int)
    for row in rows:
        for item in row.get("workTypeCounts") or []:
            name = str(item.get("name") or "")
            if name:
                work_type_map[name] += int(item.get("total") or 0)
        for name, field_name in LEGACY_WORK_TYPE_FIELD_MAP.items():
            if name not in work_type_map and row.get(field_name):
                work_type_map[name] += int(row.get(field_name) or 0)

    venue_amount = _money_sum(rows, "venueAmount")
    student_count = int(_money_sum(rows, "studentCount"))
    performance_amount = _money_sum(rows, "performanceAmount")
    refund_amount = _money_sum(rows, "refundAmount")
    after_refund_amount = _money_sum(rows, "afterRefundAmount")
    target_wan = _target_wan(_money_sum(rows, "targetAmount"), include_target)
    after_refund_wan = _money_wan(after_refund_amount)
    completion_rate = after_refund_wan / target_wan if target_wan and after_refund_wan is not None else None
    difference_amount = after_refund_wan - target_wan if target_wan and after_refund_wan is not None else None

    values = [
        None,
        None,
        None,
        *[int(work_type_map.get(name) or 0) or None for name in work_type_names],
        _money_wan(venue_amount),
        student_count or None,
        _money_wan(performance_amount),
        _money_wan(refund_amount),
        after_refund_wan,
        target_wan,
        completion_rate,
        difference_amount,
    ]
    values[label_column - 1] = label
    return values


def _apply_number_formats(ws, row_idx: int, dynamic_count: int) -> None:
    """Apply numeric formats for dynamic and fixed tail columns."""
    tail_start = 4 + dynamic_count
    for col_idx in range(4, 4 + dynamic_count):
        ws.cell(row_idx, col_idx).number_format = INTEGER_FORMAT

    ws.cell(row_idx, tail_start).number_format = DEFAULT_MONEY_FORMAT
    ws.cell(row_idx, tail_start + 1).number_format = INTEGER_FORMAT
    ws.cell(row_idx, tail_start + 2).number_format = DEFAULT_MONEY_FORMAT
    ws.cell(row_idx, tail_start + 3).number_format = DEFAULT_MONEY_FORMAT
    ws.cell(row_idx, tail_start + 4).number_format = DEFAULT_MONEY_FORMAT
    ws.cell(row_idx, tail_start + 5).number_format = DEFAULT_MONEY_FORMAT
    ws.cell(row_idx, tail_start + 6).number_format = PERCENT_FORMAT
    ws.cell(row_idx, tail_start + 7).number_format = DEFAULT_MONEY_FORMAT


def _write_row(
    ws,
    row_idx: int,
    values: list[Any],
    *,
    dynamic_count: int,
    total_type: str | None = None,
) -> None:
    """Write one row and apply formatting."""
    last_col = 3 + dynamic_count + TAIL_COLUMN_COUNT
    for col_idx, value in enumerate(values, start=1):
        cell = ws.cell(row_idx, col_idx)
        if isinstance(cell, MergedCell):
            continue
        cell.value = value

    _apply_number_formats(ws, row_idx, dynamic_count)

    if total_type == "subtotal":
        _style_total_row(ws, row_idx, last_col, SUBTOTAL_FILL, BOLD_FONT)
    elif total_type == "department":
        _style_total_row(ws, row_idx, last_col, DEPARTMENT_TOTAL_FILL, WHITE_BOLD_FONT)
    elif total_type == "grand":
        _style_total_row(ws, row_idx, last_col, GRAND_TOTAL_FILL, WHITE_BOLD_FONT)
    else:
        _style_data_row(ws, row_idx, last_col)

    difference_cell = ws.cell(row_idx, last_col)
    if not isinstance(difference_cell, MergedCell):
        difference_cell.font = RED_BOLD_FONT if total_type else RED_FONT


def _write_rows(
    ws,
    report: dict[str, Any],
    work_type_names: list[str],
) -> int:
    """Write all exported rows and return the last used column index."""
    dynamic_start_col = 4
    last_col = dynamic_start_col + len(work_type_names) + TAIL_COLUMN_COUNT - 1
    _merge_header_cells(ws, last_col, dynamic_start_col, work_type_names)
    ws.cell(1, 1).value = f"{report.get('month') or ''} 学生招生统计表".strip()
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 32
    ws.row_dimensions[3].height = 18

    department_order: list[str] = []
    department_map: dict[str, list[dict[str, Any]]] = {}
    for group in report.get("groups") or []:
        department_name = str(group.get("department") or "未分组部门")
        department_map.setdefault(department_name, [])
        if department_name not in department_order:
            department_order.append(department_name)
        department_map[department_name].append(group)

    row_idx = 4
    all_teachers: list[dict[str, Any]] = []
    for department_name in department_order:
        groups = department_map[department_name]
        department_start_row = row_idx
        department_teacher_rows: list[dict[str, Any]] = []
        market_department = _is_market_department(department_name)
        department_label_written = False

        for group in groups:
            group_name = str(group.get("groupName") or "未分组小组")
            teachers = list(group.get("teachers") or [])
            if not teachers:
                continue

            group_start_row = row_idx
            for index, teacher in enumerate(teachers):
                department_teacher_rows.append(teacher)
                work_map = _build_work_type_count_map(teacher)
                show_department = not department_label_written
                values = _build_row_values(
                    department_name=department_name if show_department else None,
                    group_name=group_name if market_department and index == 0 else None,
                    teacher_name=teacher.get("teacherName"),
                    work_type_names=work_type_names,
                    work_type_counts=work_map,
                    venue_amount=teacher.get("venueAmount"),
                    student_count=teacher.get("studentCount"),
                    performance_amount=teacher.get("performanceAmount"),
                    refund_amount=teacher.get("refundAmount"),
                    after_refund_amount=teacher.get("afterRefundAmount"),
                    target_amount=teacher.get("targetAmount"),
                    include_target=market_department,
                )
                _write_row(ws, row_idx, values, dynamic_count=len(work_type_names))
                department_label_written = True
                row_idx += 1

            if market_department:
                if len(teachers) > 1:
                    ws.merge_cells(start_row=group_start_row, start_column=2, end_row=row_idx - 1, end_column=2)
                subtotal_values = _build_total_row_values(
                    f"{group_name}合计",
                    teachers,
                    work_type_names,
                    include_target=True,
                    label_column=2,
                )
                _write_row(ws, row_idx, subtotal_values, dynamic_count=len(work_type_names), total_type="subtotal")
                ws.merge_cells(start_row=row_idx, start_column=2, end_row=row_idx, end_column=3)
                row_idx += 1

        if not department_teacher_rows:
            continue

        if market_department:
            ws.merge_cells(start_row=department_start_row, start_column=1, end_row=row_idx - 1, end_column=1)
        else:
            ws.merge_cells(start_row=department_start_row, start_column=1, end_row=row_idx - 1, end_column=2)

        department_total_values = _build_total_row_values(
            "部门合计",
            department_teacher_rows,
            work_type_names,
            include_target=market_department,
        )
        _write_row(ws, row_idx, department_total_values, dynamic_count=len(work_type_names), total_type="department")
        ws.merge_cells(start_row=row_idx, start_column=1, end_row=row_idx, end_column=3)
        row_idx += 1
        all_teachers.extend(department_teacher_rows)

    if all_teachers:
        grand_values = _build_total_row_values("学生招生总计", all_teachers, work_type_names, include_target=False)
        _write_row(ws, row_idx, grand_values, dynamic_count=len(work_type_names), total_type="grand")
        ws.merge_cells(start_row=row_idx, start_column=1, end_row=row_idx, end_column=3)
        row_idx += 1

    return last_col


def _set_column_widths(ws, last_col: int, dynamic_count: int, work_type_names: list[str]) -> None:
    """Set readable widths for fixed and dynamic export columns."""
    for col_idx in range(1, last_col + 1):
        column_letter = get_column_letter(col_idx)
        if col_idx == 1:
            width = 16
        elif col_idx == 2:
            width = 16
        elif col_idx == 3:
            width = 14
        elif 4 <= col_idx <= 3 + dynamic_count:
            label = work_type_names[col_idx - 4]
            width = max(12, min(24, len(label) * 1.7))
        else:
            tail_offset = col_idx - (4 + dynamic_count)
            width = [18, 14, 16, 16, 18, 18, 10, 14][tail_offset]
        ws.column_dimensions[column_letter].width = width


def export_business_enrollment_report(
    db: Session,
    year: int,
    month: int,
    *,
    department: str | None = None,
    group_name: str | None = None,
    keyword: str | None = None,
    selected_names: object | None = None,
) -> bytes:
    """Export the monthly business enrollment report as an xlsx workbook."""
    report = get_business_enrollment_report(
        db,
        year,
        month,
        department=department,
        group_name=group_name,
        keyword=keyword,
        selected_names=selected_names,
    )
    if not report:
        raise AppError("CRM-BUSINESS-REPORT-EXPORT-001", "招生看板导出失败", 500)

    work_type_settings = get_business_report_work_type_settings(db)
    work_type_names = (
        _normalize_names(selected_names)
        or _normalize_names(work_type_settings.get("selectedNames"))
        or _product_summary_names(report)
    )

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "月表"
    worksheet.sheet_view.showGridLines = False

    last_col = _write_rows(worksheet, report, work_type_names)
    _set_column_widths(worksheet, last_col, len(work_type_names), work_type_names)

    for row_idx in range(4, worksheet.max_row + 1):
        worksheet.row_dimensions[row_idx].height = 22

    _apply_table_border(worksheet, range(1, worksheet.max_row + 1), last_col)

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
