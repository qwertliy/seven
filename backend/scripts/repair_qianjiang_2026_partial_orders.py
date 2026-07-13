from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal
from app.models.auth import SystemLog
from app.models.business import COrder, COrderFeeItem, Customer, FinanceReceivable, Student
from app.services.finance import create_or_update_order_receivable

DEFAULT_INPUT_FILE = Path("/Users/mazhaolin/Downloads/副本黔江2026年需要补交费用的学员.xlsx")
DEFAULT_BATCH_NO = "QIANJIANG2026SUPPLEMENT"
DEFAULT_OPERATOR_ID = 1
ORDER_AMOUNT = Decimal("2580.00")
TRAINING_FEE_AMOUNT = Decimal("2480.00")
EXAM_FEE_AMOUNT = Decimal("100.00")
TRAINING_PAID_AMOUNT = Decimal("100.00")
EXAM_PAID_AMOUNT = Decimal("100.00")
ORDER_PAID_AMOUNT = TRAINING_PAID_AMOUNT + EXAM_PAID_AMOUNT
RECEIVABLE_TOTAL_AMOUNT = Decimal("2380.00")
SCRIPT_SOURCE = "repair_qianjiang_2026_partial_orders"


@dataclass(frozen=True)
class InputStudent:
    """One student row parsed from the source workbook."""

    row_no: int
    sequence_no: str
    profession: str
    student_name: str
    id_card_no: str
    phone: str
    law_score: str
    practice_score: str
    source_remark: str
    payment_unit: str


@dataclass
class MatchResult:
    """Preview or execution result for one input row."""

    row_no: int
    sequence_no: str
    student_name: str
    phone: str
    id_card_no: str
    status: str
    reason: str
    matched_order_ids: list[int]
    order_no: str | None = None
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None
    receivable_no: str | None = None


@dataclass
class RepairSummary:
    """Whole-script summary for terminal output and optional JSON export."""

    dry_run: bool
    input_file: str
    batch_no: str
    total_rows: int
    matched_rows: int
    repaired_rows: int
    skipped_rows: int
    error_rows: int
    order_amount: str
    order_paid_amount: str
    receivable_total_amount: str
    results: list[MatchResult]


def _money(value: object | None) -> Decimal:
    """Convert a nullable money value to a two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _money_text(value: object | None) -> str:
    """Return a stable two-decimal money string."""
    return f"{_money(value):.2f}"


def _cell_text(value: object | None) -> str:
    """Normalize one Excel cell value into display text."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _normalize_phone(value: object | None) -> str:
    """Normalize a phone-like value to digits only."""
    text = _cell_text(value)
    if text.endswith(".0"):
        text = text[:-2]
    return "".join(char for char in text if char.isdigit())


def _normalize_id_card(value: object | None) -> str:
    """Normalize an ID-card value while preserving trailing X."""
    text = _cell_text(value).upper()
    if text.endswith(".0"):
        text = text[:-2]
    return text.replace(" ", "")


def _read_input_students(path: Path) -> list[InputStudent]:
    """Read source workbook rows from the first worksheet."""
    try:
        import openpyxl
    except ImportError as exc:
        raise RuntimeError("缺少 openpyxl，请使用 backend/.venv/bin/python 执行本脚本") from exc

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    worksheet = workbook.worksheets[0]
    rows: list[InputStudent] = []
    for excel_row_no, row in enumerate(
        worksheet.iter_rows(min_row=2, max_row=worksheet.max_row, max_col=9, values_only=True),
        start=2,
    ):
        if not any(_cell_text(value) for value in row):
            continue
        student_name = _cell_text(row[2])
        phone = _normalize_phone(row[4])
        id_card_no = _normalize_id_card(row[3])
        if not student_name and not phone and not id_card_no:
            continue
        rows.append(
            InputStudent(
                row_no=excel_row_no,
                sequence_no=_cell_text(row[0]),
                profession=_cell_text(row[1]),
                student_name=student_name,
                id_card_no=id_card_no,
                phone=phone,
                law_score=_cell_text(row[5]),
                practice_score=_cell_text(row[6]),
                source_remark=_cell_text(row[7]),
                payment_unit=_cell_text(row[8]),
            )
        )
    return rows


def _order_snapshot(order: COrder) -> dict[str, Any]:
    """Return important payment fields for one order."""
    return {
        "id": order.id,
        "orderNo": order.order_no,
        "studentName": order.customer_name,
        "phone": order.phone,
        "amount": _money_text(order.amount),
        "paidAmount": _money_text(order.paid_amount),
        "receivableAmount": _money_text(order.receivable_amount),
        "unpaidAmount": _money_text(order.unpaid_amount),
        "paymentStatus": order.payment_status,
        "status": order.status,
        "dealPayMethod": order.deal_pay_method,
        "serviceFirst": bool(order.service_first),
    }


def _matching_orders_query(db: Session, item: InputStudent) -> list[COrder]:
    """Return active orders matching one input student by phone, name, or ID-card."""
    conditions = []
    if item.phone:
        conditions.extend(
            [
                COrder.phone == item.phone,
                sa.exists().where(
                    sa.and_(
                        Student.id == COrder.student_id,
                        Student.phone == item.phone,
                        Student.is_deleted.is_(False),
                    )
                ),
            ]
        )
    if item.id_card_no:
        conditions.extend(
            [
                sa.exists().where(
                    sa.and_(
                        Student.id == COrder.student_id,
                        func.upper(Student.id_card_no) == item.id_card_no,
                        Student.is_deleted.is_(False),
                    )
                ),
                sa.exists().where(
                    sa.and_(
                        Customer.id == COrder.customer_id,
                        func.upper(Customer.id_card_no) == item.id_card_no,
                        Customer.is_deleted.is_(False),
                    )
                ),
            ]
        )
    if item.student_name:
        conditions.append(COrder.customer_name == item.student_name)
    if not conditions:
        return []
    query = db.query(COrder).filter(COrder.is_deleted.is_(False), or_(*conditions))
    if item.profession:
        query = query.filter(
            or_(
                COrder.product_name.ilike(f"%{item.profession}%"),
                COrder.course_name.ilike(f"%{item.profession}%"),
                COrder.certificate_name.ilike(f"%{item.profession}%"),
            )
        )
    orders = query.order_by(COrder.created_at.desc(), COrder.id.desc()).all()
    return _filter_strong_matches(orders, item)


def _filter_strong_matches(orders: list[COrder], item: InputStudent) -> list[COrder]:
    """Keep only orders that match at least two available identity signals when possible."""
    strong: list[COrder] = []
    for order in orders:
        score = 0
        if item.phone and _normalize_phone(order.phone) == item.phone:
            score += 1
        if item.student_name and order.customer_name == item.student_name:
            score += 1
        snapshot = order.student_material_snapshot if isinstance(order.student_material_snapshot, dict) else {}
        snapshot_id_card = _normalize_id_card(snapshot.get("idCardNo"))
        if item.id_card_no and snapshot_id_card == item.id_card_no:
            score += 1
        if score >= 2 or (score >= 1 and not item.student_name and not item.phone):
            strong.append(order)
    return strong or orders


def _ensure_single_match(db: Session, item: InputStudent) -> tuple[COrder | None, list[int], str | None]:
    """Find exactly one target order for one input row."""
    orders = _matching_orders_query(db, item)
    if not orders:
        return None, [], "未匹配到订单"
    active_orders = [
        order
        for order in orders
        if order.status not in {"CANCELLED", "CANCELED", "REFUNDED"} and order.payment_status != "REFUNDED"
    ]
    candidate_orders = active_orders or orders
    if len(candidate_orders) > 1:
        paid_candidates = [order for order in candidate_orders if order.payment_status == "PAID"]
        if len(paid_candidates) == 1:
            return paid_candidates[0], [order.id for order in candidate_orders], None
        return None, [order.id for order in candidate_orders], "匹配到多条订单，请人工确认"
    return candidate_orders[0], [candidate_orders[0].id], None


def _fee_snapshot(item: InputStudent, batch_no: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a source snapshot stored on repaired fee items."""
    payload = {
        "source": SCRIPT_SOURCE,
        "batchNo": batch_no,
        "excelRowNo": item.row_no,
        "sequenceNo": item.sequence_no,
        "profession": item.profession,
        "studentName": item.student_name,
        "phone": item.phone,
        "idCardNo": item.id_card_no,
        "lawScore": item.law_score,
        "practiceScore": item.practice_score,
        "sourceRemark": item.source_remark,
        "paymentUnit": item.payment_unit,
    }
    if extra:
        payload.update(extra)
    return payload


def _soft_delete_other_fee_items(db: Session, order: COrder, operator_id: int, batch_no: str) -> None:
    """Soft-delete active fee items outside the target training/exam fee rows."""
    active_items = (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False))
        .all()
    )
    target_codes = {f"QJTRAIN{order.id}", f"QJEXAM{order.id}"}
    for fee in active_items:
        if fee.component_code in target_codes:
            continue
        snapshot = dict(fee.snapshot_json or {})
        snapshot["supersededBy"] = SCRIPT_SOURCE
        snapshot["supersededBatchNo"] = batch_no
        fee.snapshot_json = snapshot
        fee.is_deleted = True
        fee.updated_by = operator_id
        fee.remark = "黔江2026补交费用修正：替换为培训费/考试费明细"
        db.add(fee)


def _upsert_fee_item(
    db: Session,
    order: COrder,
    item: InputStudent,
    *,
    batch_no: str,
    operator_id: int,
    component_code: str,
    component_name: str,
    component_type: str,
    amount: Decimal,
    paid_amount: Decimal,
    payable_required: bool,
    payable_type: str,
    payable_status: str,
    payout_count: int,
    payout_status: str,
    extra_snapshot: dict[str, Any] | None = None,
) -> COrderFeeItem:
    """Create or update one target order fee item."""
    fee = (
        db.query(COrderFeeItem)
        .filter(
            COrderFeeItem.order_id == order.id,
            COrderFeeItem.component_code == component_code,
        )
        .order_by(COrderFeeItem.id.desc())
        .first()
    )
    if fee is None:
        fee = COrderFeeItem(
            order_id=order.id,
            component_code=component_code,
            created_by=operator_id,
        )
    fee.product_id = order.product_id
    fee.source_component_id = None
    fee.component_name = component_name
    fee.component_type = component_type
    fee.amount = float(amount)
    fee.paid_amount = float(paid_amount)
    fee.refunded_amount = 0
    fee.revenue_included = component_name == "培训费"
    fee.commission_included = component_name == "培训费"
    fee.refundable = True
    fee.payable_required = payable_required
    fee.payable_type = payable_type
    fee.payable_status = payable_status
    fee.payout_limit = 1
    fee.payout_count = payout_count
    fee.payout_status = payout_status
    fee.last_paid_at = fee.last_paid_at or (datetime.now(timezone.utc) if payout_count else None)
    fee.payee_type = fee.payee_type
    fee.payee_id = fee.payee_id
    fee.payee_name = fee.payee_name
    fee.payee_snapshot = fee.payee_snapshot or {}
    fee.snapshot_json = _fee_snapshot(item, batch_no, extra_snapshot)
    fee.owner_id = order.owner_id
    fee.is_deleted = False
    fee.updated_by = operator_id
    fee.remark = "黔江2026补交费用修正"
    db.add(fee)
    return fee


def _repair_order(db: Session, order: COrder, item: InputStudent, *, operator_id: int, batch_no: str) -> FinanceReceivable:
    """Apply the order, fee item, and receivable correction for one matched row."""
    order.amount = float(ORDER_AMOUNT)
    order.paid_amount = float(ORDER_PAID_AMOUNT)
    order.receivable_amount = float(RECEIVABLE_TOTAL_AMOUNT)
    order.unpaid_amount = float(RECEIVABLE_TOTAL_AMOUNT)
    order.revenue_amount = float(TRAINING_FEE_AMOUNT)
    order.commission_base_amount = float(TRAINING_FEE_AMOUNT)
    order.payment_status = "PARTIAL"
    order.status = "PARTIAL_PAID"
    order.service_first = False
    order.service_first_approval_status = None
    order.service_first_approval_instance_id = None
    order.service_first_approved_at = None
    order.service_first_reason = None
    order.expire_at = None
    order.updated_by = operator_id
    order.remark = _append_remark(order.remark, "黔江2026补交费用修正：成交金额2580，已收200，应收2380")
    db.add(order)
    db.flush()

    _soft_delete_other_fee_items(db, order, operator_id, batch_no)
    _upsert_fee_item(
        db,
        order,
        item,
        batch_no=batch_no,
        operator_id=operator_id,
        component_code=f"QJTRAIN{order.id}",
        component_name="培训费",
        component_type="COURSE_FEE",
        amount=TRAINING_FEE_AMOUNT,
        paid_amount=TRAINING_PAID_AMOUNT,
        payable_required=False,
        payable_type="NONE",
        payable_status="NONE",
        payout_count=0,
        payout_status="NONE",
        extra_snapshot={"receivedAmount": float(TRAINING_PAID_AMOUNT)},
    )
    _upsert_fee_item(
        db,
        order,
        item,
        batch_no=batch_no,
        operator_id=operator_id,
        component_code=f"QJEXAM{order.id}",
        component_name="考试费",
        component_type="APPRAISAL_FEE",
        amount=EXAM_FEE_AMOUNT,
        paid_amount=EXAM_PAID_AMOUNT,
        payable_required=True,
        payable_type="APPRAISAL_FEE",
        payable_status="PAID",
        payout_count=1,
        payout_status="PAID",
        extra_snapshot={"receivedAmount": float(EXAM_PAID_AMOUNT), "paidOutAmount": float(EXAM_FEE_AMOUNT)},
    )
    db.flush()

    receivable = create_or_update_order_receivable(
        db,
        order,
        None,
        trigger="QIANJIANG_2026_SUPPLEMENT",
        source_snapshot_extra={
            "batchNo": batch_no,
            "source": SCRIPT_SOURCE,
            "excelRowNo": item.row_no,
            "targetReceivableAmount": float(RECEIVABLE_TOTAL_AMOUNT),
            "trainingFeeAmount": float(TRAINING_FEE_AMOUNT),
            "examFeeAmount": float(EXAM_FEE_AMOUNT),
            "examFeePaidOutAmount": float(EXAM_FEE_AMOUNT),
        },
        remark="黔江2026补交费用应收账款",
    )
    receivable.total_amount = float(RECEIVABLE_TOTAL_AMOUNT)
    receivable.received_amount = 0
    receivable.outstanding_amount = float(RECEIVABLE_TOTAL_AMOUNT)
    receivable.status = "PENDING"
    receivable.updated_by = operator_id
    receivable.remark = "黔江2026补交费用应收账款"
    db.add(receivable)
    db.flush()
    return receivable


def _append_remark(current: str | None, addition: str) -> str:
    """Append one remark fragment without repeating it."""
    current_text = (current or "").strip()
    if addition in current_text:
        return current_text
    return f"{current_text}；{addition}" if current_text else addition


def _write_script_operation_log(
    db: Session,
    *,
    operator_id: int,
    batch_no: str,
    input_file: Path,
    repaired_count: int,
    results: list[MatchResult],
) -> None:
    """Write one operation log row for the script execution."""
    item = SystemLog(
        request_id=f"QJ2026:{datetime.now(timezone.utc):%Y%m%d%H%M%S}",
        module="finance",
        module_name="财务管理",
        action="finance:receivable:repair-qianjiang-2026",
        operation_type="UPDATE",
        content=f"黔江2026补交费用订单修正，共处理 {repaired_count} 单",
        operator_id=operator_id,
        operator_name=f"脚本操作人{operator_id}",
        target_type="c_order",
        target_id=batch_no[:64],
        target_name="黔江2026补交费用订单",
        request_method="SCRIPT",
        request_path=str(input_file),
        request_params=json.dumps({"batchNo": batch_no, "inputFile": str(input_file)}, ensure_ascii=False),
        diff_data=json.dumps(
            {
                "batchNo": batch_no,
                "repairedCount": repaired_count,
                "orderAmount": _money_text(ORDER_AMOUNT),
                "orderPaidAmount": _money_text(ORDER_PAID_AMOUNT),
                "receivableAmount": _money_text(RECEIVABLE_TOTAL_AMOUNT),
                "orders": [
                    {"orderNo": result.order_no, "studentName": result.student_name, "phone": result.phone}
                    for result in results
                    if result.status == "REPAIRED"
                ],
            },
            ensure_ascii=False,
        ),
        success=True,
        status_code=200,
        result_code="SUCCESS",
        result_message="脚本执行成功",
        source="SCRIPT",
        duration_ms=0,
        is_sensitive=True,
    )
    db.add(item)


def repair_orders(
    *,
    input_file: Path,
    dry_run: bool,
    operator_id: int,
    batch_no: str,
) -> RepairSummary:
    """Run preview or execute repair for all input students."""
    students = _read_input_students(input_file)
    results: list[MatchResult] = []
    repaired_count = 0
    db = SessionLocal()
    try:
        for item in students:
            order, matched_ids, error = _ensure_single_match(db, item)
            if error or order is None:
                results.append(
                    MatchResult(
                        row_no=item.row_no,
                        sequence_no=item.sequence_no,
                        student_name=item.student_name,
                        phone=item.phone,
                        id_card_no=item.id_card_no,
                        status="ERROR",
                        reason=error or "未知匹配错误",
                        matched_order_ids=matched_ids,
                    )
                )
                continue
            before = _order_snapshot(order)
            after = {
                **before,
                "amount": _money_text(ORDER_AMOUNT),
                "paidAmount": _money_text(ORDER_PAID_AMOUNT),
                "receivableAmount": _money_text(RECEIVABLE_TOTAL_AMOUNT),
                "unpaidAmount": _money_text(RECEIVABLE_TOTAL_AMOUNT),
                "paymentStatus": "PARTIAL",
                "status": "PARTIAL_PAID",
            }
            receivable_no = None
            if not dry_run:
                receivable = _repair_order(db, order, item, operator_id=operator_id, batch_no=batch_no)
                receivable_no = receivable.receivable_no
                repaired_count += 1
            results.append(
                MatchResult(
                    row_no=item.row_no,
                    sequence_no=item.sequence_no,
                    student_name=item.student_name,
                    phone=item.phone,
                    id_card_no=item.id_card_no,
                    status="MATCHED" if dry_run else "REPAIRED",
                    reason="预览匹配成功" if dry_run else "已修正",
                    matched_order_ids=matched_ids,
                    order_no=order.order_no,
                    before=before,
                    after=after,
                    receivable_no=receivable_no,
                )
            )
        if dry_run:
            db.rollback()
        else:
            if any(result.status == "ERROR" for result in results):
                db.rollback()
                raise RuntimeError("存在未匹配或多匹配行，已回滚；请先处理异常后再执行 --apply")
            _write_script_operation_log(
                db,
                operator_id=operator_id,
                batch_no=batch_no,
                input_file=input_file,
                repaired_count=repaired_count,
                results=results,
            )
            db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    matched_rows = sum(1 for result in results if result.status in {"MATCHED", "REPAIRED"})
    error_rows = sum(1 for result in results if result.status == "ERROR")
    return RepairSummary(
        dry_run=dry_run,
        input_file=str(input_file),
        batch_no=batch_no,
        total_rows=len(students),
        matched_rows=matched_rows,
        repaired_rows=repaired_count,
        skipped_rows=0,
        error_rows=error_rows,
        order_amount=_money_text(ORDER_AMOUNT),
        order_paid_amount=_money_text(ORDER_PAID_AMOUNT),
        receivable_total_amount=_money_text(RECEIVABLE_TOTAL_AMOUNT),
        results=results,
    )


def _write_output(summary: RepairSummary, output: Path | None) -> None:
    """Write summary JSON to disk when requested."""
    if output is None:
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(summary)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _print_summary(summary: RepairSummary) -> None:
    """Print a compact terminal summary."""
    print(json.dumps({key: value for key, value in asdict(summary).items() if key != "results"}, ensure_ascii=False, indent=2))
    if summary.error_rows:
        print("\n异常行：")
        for result in summary.results:
            if result.status == "ERROR":
                print(
                    f"- Excel第{result.row_no}行 {result.student_name} {result.phone}："
                    f"{result.reason}，匹配订单ID={result.matched_order_ids}"
                )


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="修正黔江2026补交费用学员订单为部分支付并生成尾款应收")
    parser.add_argument("--file", type=Path, default=DEFAULT_INPUT_FILE, help="源 Excel 文件路径")
    parser.add_argument("--output", type=Path, default=None, help="可选：输出预览/执行结果 JSON")
    parser.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="操作人用户 ID")
    parser.add_argument("--batch-no", default=DEFAULT_BATCH_NO, help="修正批次号")
    parser.add_argument("--apply", action="store_true", help="实际写库；不传时仅 dry-run 预览")
    return parser.parse_args()


def main() -> None:
    """Run the command line entrypoint."""
    args = parse_args()
    if not args.file.exists():
        raise FileNotFoundError(f"源文件不存在：{args.file}")
    summary = repair_orders(
        input_file=args.file,
        dry_run=not args.apply,
        operator_id=args.operator_id,
        batch_no=args.batch_no,
    )
    _write_output(summary, args.output)
    _print_summary(summary)


if __name__ == "__main__":
    main()
