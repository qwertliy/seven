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

from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal
from app.models.auth import SystemLog
from app.models.business import COrder, COrderFeeItem
from app.services.finance import create_or_update_order_receivable


DEFAULT_OPERATOR_ID = 1
SCRIPT_NAME = "repair_free_service_order_to_pending"


@dataclass
class OrderSnapshot:
    """Serializable snapshot of payment and approval fields changed by this script."""

    id: int
    order_no: str
    customer_name: str
    phone: str | None
    product_name: str
    amount: str
    paid_amount: str
    unpaid_amount: str
    receivable_amount: str
    revenue_amount: str
    commission_base_amount: str
    payment_status: str
    status: str
    free_service_approval_status: str | None
    free_service_approval_instance_id: int | None
    service_first: bool
    service_first_approval_status: str | None
    service_first_approval_instance_id: int | None
    service_first_reason: str | None
    order_effect_status: str
    order_effect_reason: str | None
    remark: str | None


@dataclass
class RepairResult:
    """Preview or execution result for one order repair."""

    dry_run: bool
    order_id: int
    order_no: str
    amount: str
    before: OrderSnapshot
    after: OrderSnapshot
    receivable_no: str | None
    rebuilt_fee_item_ids: list[int]
    message: str


def _money(value: object | None) -> Decimal:
    """Convert nullable money input to a two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _money_text(value: object | None) -> str:
    """Return a stable two-decimal money string."""
    return f"{_money(value):.2f}"


def _jsonable(value: Any) -> Any:
    """Convert dataclass and Decimal values to JSON-friendly primitives."""
    if hasattr(value, "__dataclass_fields__"):
        return _jsonable(asdict(value))
    if isinstance(value, Decimal):
        return _money_text(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(item) for item in value]
    return value


def _order_snapshot(order: COrder) -> OrderSnapshot:
    """Build a snapshot for dry-run output and operation logs."""
    return OrderSnapshot(
        id=order.id,
        order_no=order.order_no,
        customer_name=order.customer_name,
        phone=order.phone,
        product_name=order.product_name,
        amount=_money_text(order.amount),
        paid_amount=_money_text(order.paid_amount),
        unpaid_amount=_money_text(order.unpaid_amount),
        receivable_amount=_money_text(order.receivable_amount),
        revenue_amount=_money_text(order.revenue_amount),
        commission_base_amount=_money_text(order.commission_base_amount),
        payment_status=order.payment_status,
        status=order.status,
        free_service_approval_status=order.free_service_approval_status,
        free_service_approval_instance_id=order.free_service_approval_instance_id,
        service_first=bool(order.service_first),
        service_first_approval_status=order.service_first_approval_status,
        service_first_approval_instance_id=order.service_first_approval_instance_id,
        service_first_reason=order.service_first_reason,
        order_effect_status=order.order_effect_status,
        order_effect_reason=order.order_effect_reason,
        remark=order.remark,
    )


def _append_remark(current: str | None, addition: str) -> str:
    """Append one remark fragment without duplicating it."""
    current_text = (current or "").strip()
    if addition in current_text:
        return current_text
    return f"{current_text}；{addition}" if current_text else addition


def _get_order(db: Session, *, order_id: int | None, order_no: str | None) -> COrder:
    """Return one active C-end order by ID or order number."""
    query = db.query(COrder).filter(COrder.is_deleted.is_(False))
    if order_id is not None:
        order = query.filter(COrder.id == order_id).first()
    elif order_no:
        order = query.filter(COrder.order_no == order_no).first()
    else:
        raise ValueError("必须提供 --order-id 或 --order-no")
    if order is None:
        raise ValueError(f"未找到订单：{order_id or order_no}")
    return order


def _validate_order(order: COrder, amount: Decimal, *, allow_non_free: bool) -> None:
    """Validate that one order can be safely converted to pending payment."""
    if amount <= Decimal("0.00"):
        raise ValueError("--amount 必须大于 0")
    if not allow_non_free and order.payment_status != "FREE_SERVICE" and order.status != "FREE_SERVICE":
        raise ValueError(
            f"订单当前不是免费服务状态：payment_status={order.payment_status}, status={order.status}；"
            "如确认要强制修正，请追加 --allow-non-free"
        )
    if _money(order.paid_amount) > Decimal("0.00"):
        paid_amount = _money_text(order.paid_amount)
        raise ValueError(f"订单已有收款金额 {paid_amount}，为避免覆盖实收数据已停止")
    refunded = _money(order.refunded_amount) > Decimal("0.00")
    if refunded or order.payment_status == "REFUNDED" or order.status == "REFUNDED":
        raise ValueError("订单存在退费状态或退费金额，不能直接转待支付")


def _rebuild_training_fee_item(db: Session, order: COrder, amount: Decimal, operator_id: int) -> list[int]:
    """Soft-delete existing fee items and create one training fee item for the target amount."""
    existing_items = (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False))
        .order_by(COrderFeeItem.id.asc())
        .all()
    )
    for item in existing_items:
        item.is_deleted = True
        item.updated_by = operator_id
        item.remark = _append_remark(item.remark, "免费服务转待支付脚本：旧费用项已软删除")
        db.add(item)

    fee_item = COrderFeeItem(
        order_id=order.id,
        product_id=order.product_id,
        source_component_id=None,
        component_code=f"FSPENDING{order.id}",
        component_name="培训费",
        component_type="COURSE_FEE",
        amount=float(amount),
        paid_amount=0,
        refunded_amount=0,
        revenue_included=True,
        commission_included=True,
        refundable=True,
        payable_required=False,
        payable_type="NONE",
        payable_status="NONE",
        payout_limit=1,
        payout_count=0,
        payout_status="NONE",
        snapshot_json={"source": SCRIPT_NAME, "targetAmount": float(amount)},
        owner_id=order.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark="免费服务订单转待支付：重建培训费明细",
    )
    db.add(fee_item)
    db.flush()
    return [fee_item.id]


def _write_operation_log(
    db: Session,
    *,
    operator_id: int,
    order: COrder,
    amount: Decimal,
    before: OrderSnapshot,
    after: OrderSnapshot,
    receivable_no: str | None,
    rebuilt_fee_item_ids: list[int],
) -> None:
    """Write one script-level operation log for the order repair."""
    request_source = f"{order.id}:{order.order_no}:{datetime.now(timezone.utc).isoformat()}"
    request_hash = hashlib.sha1(request_source.encode()).hexdigest()[:12]
    log = SystemLog(
        request_id=f"FSPENDING:{request_hash}",
        module="crm_c",
        module_name="C端订单",
        action="crm_c:order:repair-free-service-to-pending",
        operation_type="UPDATE",
        content=f"免费服务订单【{order.order_no}】修正为待支付，成交金额 {_money_text(amount)}",
        operator_id=operator_id,
        operator_name=f"脚本操作人{operator_id}",
        target_type="c_order",
        target_id=str(order.id),
        target_name=order.order_no,
        request_method="SCRIPT",
        request_path=f"backend/scripts/{SCRIPT_NAME}.py",
        request_params=json.dumps({"orderNo": order.order_no, "amount": _money_text(amount)}, ensure_ascii=False),
        diff_data=json.dumps(
            {
                "before": _jsonable(before),
                "after": _jsonable(after),
                "receivableNo": receivable_no,
                "rebuiltFeeItemIds": rebuilt_fee_item_ids,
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
    db.add(log)


def repair_order(
    *,
    order_id: int | None = None,
    order_no: str | None = None,
    amount: str,
    operator_id: int = DEFAULT_OPERATOR_ID,
    allow_non_free: bool = False,
    rebuild_fees: bool = False,
    dry_run: bool = True,
) -> RepairResult:
    """Convert one free-service C-end order to an unpaid pending-payment order."""
    target_amount = _money(amount)
    db = SessionLocal()
    try:
        order = _get_order(db, order_id=order_id, order_no=order_no)
        _validate_order(order, target_amount, allow_non_free=allow_non_free)
        before = _order_snapshot(order)

        order.amount = float(target_amount)
        order.paid_amount = 0
        order.unpaid_amount = float(target_amount)
        order.receivable_amount = float(target_amount)
        order.revenue_amount = float(target_amount)
        order.commission_base_amount = float(target_amount)
        order.payment_status = "UNPAID"
        order.status = "PENDING_PAY"
        order.free_service_approval_status = None
        order.free_service_approval_instance_id = None
        order.service_first = False
        order.service_first_approval_status = None
        order.service_first_approval_instance_id = None
        order.service_first_approved_at = None
        order.service_first_reason = None
        order.service_first_attachment_files = []
        order.expire_at = None
        order.updated_by = operator_id
        remark = f"免费服务转待支付修正：成交金额{_money_text(target_amount)}"
        order.remark = _append_remark(order.remark, remark)
        db.add(order)
        db.flush()

        rebuilt_fee_item_ids = _rebuild_training_fee_item(db, order, target_amount, operator_id) if rebuild_fees else []
        receivable = create_or_update_order_receivable(
            db,
            order,
            None,
            trigger="FREE_SERVICE_TO_PENDING_REPAIR",
            source_snapshot_extra={"source": SCRIPT_NAME, "targetAmount": float(target_amount)},
            remark="免费服务订单转待支付应收账款",
        )
        receivable.total_amount = float(target_amount)
        receivable.received_amount = 0
        receivable.outstanding_amount = float(target_amount)
        receivable.status = "PENDING"
        receivable.updated_by = operator_id
        receivable.remark = "免费服务订单转待支付应收账款"
        db.add(receivable)
        db.flush()

        after = _order_snapshot(order)
        result = RepairResult(
            dry_run=dry_run,
            order_id=order.id,
            order_no=order.order_no,
            amount=_money_text(target_amount),
            before=before,
            after=after,
            receivable_no=receivable.receivable_no,
            rebuilt_fee_item_ids=rebuilt_fee_item_ids,
            message=(
                f"订单【{order.order_no}】将从免费服务修正为待支付，"
                f"成交金额 {_money_text(target_amount)}"
            ),
        )
        if dry_run:
            db.rollback()
            result.message = f"[DRY-RUN 未写库] {result.message}；确认无误后追加 --execute 再执行。"
        else:
            _write_operation_log(
                db,
                operator_id=operator_id,
                order=order,
                amount=target_amount,
                before=before,
                after=after,
                receivable_no=receivable.receivable_no,
                rebuilt_fee_item_ids=rebuilt_fee_item_ids,
            )
            db.commit()
            result.message = f"[已写库] {result.message}"
        return result
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _write_output(result: RepairResult, output: Path | None) -> None:
    """Write result JSON to disk when requested."""
    if output is None:
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(_jsonable(result), ensure_ascii=False, indent=2), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="将免费服务 C 端订单修正为待支付订单并设置成交金额",
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--order-id", type=int, help="订单 ID；与 --order-no 二选一")
    target.add_argument("--order-no", help="订单号；与 --order-id 二选一")
    parser.add_argument("--amount", required=True, help="目标成交金额，必须大于 0")
    parser.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="操作人用户 ID，默认 1")
    parser.add_argument(
        "--allow-non-free",
        action="store_true",
        help="允许修正非免费服务状态订单；仍会拒绝已有收款/退费订单",
    )
    parser.add_argument("--rebuild-fees", action="store_true", help="软删原费用项并重建一条培训费明细")
    parser.add_argument("--output", type=Path, help="可选：输出预览/执行结果 JSON")
    parser.add_argument("--execute", action="store_true", help="实际写库；不传时仅 dry-run 预览")
    return parser.parse_args()


def main() -> None:
    """Run the command line entrypoint."""
    args = parse_args()
    result = repair_order(
        order_id=args.order_id,
        order_no=args.order_no,
        amount=args.amount,
        operator_id=args.operator_id,
        allow_non_free=args.allow_non_free,
        rebuild_fees=args.rebuild_fees,
        dry_run=not args.execute,
    )
    _write_output(result, args.output)
    print(json.dumps(_jsonable(result), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
