from __future__ import annotations

from calendar import monthrange
from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance
from app.models.auth import UnifiedUser
from app.models.business import (
    COrder,
    FinanceAppraisalFeeApplication,
    FinanceFundLedger,
    FinanceReceivable,
    FinanceRebateApplication,
    FinanceRebateApplicationItem,
    SystemOrderChannel,
    SystemOrderChannelProductPrice,
)
from app.models.product import CourseProduct
from app.services.approval_engine import (
    _create_action_log,
    _generate_instance_no,
    _get_start_node,
    _next_runtime_steps,
    _notify_pending_approval_tasks,
    validate_approval_dsl,
)
from app.services.crm import _get_scope_user_ids, _get_user_profile_map
from app.services.crm_c import _apply_related_scope, _generate_biz_no, _money, _normalize_text
from app.services.c_order_refunds import (
    confirm_finance_refund_application,
    count_pending_finance_refund_applications,
    fail_finance_refund_application,
    get_finance_refund_application_detail,
    handle_refund_approval_finished,
    list_finance_refund_applications,
)

FUND_DIRECTION_LABELS = {
    "INCOME": "收入",
    "EXPENSE": "支出",
}

FUND_BIZ_TYPE_LABELS = {
    "C_ORDER_PAYMENT": "C端订单收款",
    "B_CONTRACT_PAYMENT": "B端合同收款",
    "MANUAL_INCOME": "人工收款",
    "BANK_IMPORT": "银行流水导入",
    "C_ORDER_REFUND": "C端订单退费",
    "REBATE_PAYMENT": "返费支出",
    "APPRAISAL_FEE_PAYMENT": "鉴定费支出",
    "MANUAL_EXPENSE": "人工付款",
}

FUND_MATCH_STATUS_LABELS = {
    "UNMATCHED": "未匹配",
    "PARTIAL_MATCHED": "部分匹配",
    "MATCHED": "已匹配",
    "ABNORMAL": "异常",
}

FUND_CONFIRM_STATUS_LABELS = {
    "PENDING": "待确认",
    "CONFIRMED": "已确认",
    "VOIDED": "已作废",
}

RECEIVABLE_TYPE_LABELS = {
    "B_CONTRACT": "B端合同应收",
    "C_ORDER": "C端订单应收",
    "APPRAISAL_ADVANCE": "鉴定费预收",
    "OTHER": "其他应收",
}

RECEIVABLE_STATUS_LABELS = {
    "PENDING": "待收",
    "PARTIAL_RECEIVED": "部分收款",
    "OVERDUE": "已逾期",
    "SETTLED": "已结清",
    "CLOSED": "已关闭",
}

REBATE_APPROVAL_STATUS_LABELS = {
    "PENDING_APPROVAL": "待审批",
    "APPROVING": "审批中",
    "APPROVED": "审批通过",
    "APPROVAL_REJECTED": "审批驳回",
    "CANCELLED": "已取消",
}

REBATE_PAYMENT_STATUS_LABELS = {
    "PENDING_PAYMENT": "待付款",
    "PAYING": "付款中",
    "PAID": "已付款",
    "PAY_FAILED": "付款失败",
    "CANCELLED": "已取消",
}

APPRAISAL_APPROVAL_STATUS_LABELS = REBATE_APPROVAL_STATUS_LABELS
APPRAISAL_PAYMENT_STATUS_LABELS = REBATE_PAYMENT_STATUS_LABELS

REBATE_BIZ_TYPE = "finance_rebate"
REBATE_APPROVAL_CODE = "FINANCE_REBATE_APPROVAL"


def _to_float(value: object | None) -> float:
    """Convert one numeric value to float safely."""
    if value is None:
        return 0.0
    return float(value)


def _to_decimal(value: object | None) -> Decimal:
    """Convert a numeric value into two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _now_iso() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _previous_month_range(reference: datetime | None = None) -> tuple[datetime, datetime]:
    """Return previous calendar month's UTC datetime range."""
    current = reference or _now_iso()
    year = current.year
    month = current.month - 1
    if month <= 0:
        month = 12
        year -= 1
    start = datetime(year, month, 1, tzinfo=UTC)
    end_day = monthrange(year, month)[1]
    end = datetime(year, month, end_day, 23, 59, 59, tzinfo=UTC)
    return start, end


def _serialize_fund_ledger(row: FinanceFundLedger, owner_name: str | None) -> dict:
    """Serialize one fund ledger row."""
    return {
        "id": row.id,
        "ledgerNo": row.ledger_no,
        "direction": row.direction,
        "directionLabel": FUND_DIRECTION_LABELS.get(row.direction, row.direction),
        "amount": _to_float(row.amount),
        "occurredAt": row.occurred_at.isoformat() if row.occurred_at else None,
        "bizType": row.biz_type,
        "bizTypeLabel": FUND_BIZ_TYPE_LABELS.get(row.biz_type or "", row.biz_type),
        "sourceTable": row.source_table,
        "sourceId": row.source_id,
        "sourceNo": row.source_no,
        "counterpartyType": row.counterparty_type,
        "counterpartyName": row.counterparty_name,
        "matchStatus": row.match_status,
        "matchStatusLabel": FUND_MATCH_STATUS_LABELS.get(row.match_status, row.match_status),
        "confirmStatus": row.confirm_status,
        "confirmStatusLabel": FUND_CONFIRM_STATUS_LABELS.get(row.confirm_status, row.confirm_status),
        "settledAmount": _to_float(row.settled_amount),
        "unsettledAmount": _to_float(row.unsettled_amount),
        "payMethod": row.pay_method,
        "payChannel": row.pay_channel,
        "accountName": row.account_name,
        "accountNoMasked": row.account_no_masked,
        "transactionNo": row.transaction_no,
        "ownerId": row.owner_id,
        "ownerName": owner_name,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "rawPayload": row.raw_payload or {},
    }


def _serialize_receivable(row: FinanceReceivable, owner_name: str | None) -> dict:
    """Serialize one receivable row."""
    return {
        "id": row.id,
        "receivableNo": row.receivable_no,
        "receivableType": row.receivable_type,
        "receivableTypeLabel": RECEIVABLE_TYPE_LABELS.get(row.receivable_type, row.receivable_type),
        "sourceTable": row.source_table,
        "sourceId": row.source_id,
        "sourceNo": row.source_no,
        "payerType": row.payer_type,
        "payerName": row.payer_name,
        "totalAmount": _to_float(row.total_amount),
        "receivedAmount": _to_float(row.received_amount),
        "outstandingAmount": _to_float(row.outstanding_amount),
        "dueDate": row.due_date,
        "status": row.status,
        "statusLabel": RECEIVABLE_STATUS_LABELS.get(row.status, row.status),
        "lastReceivedAt": row.last_received_at.isoformat() if row.last_received_at else None,
        "ownerId": row.owner_id,
        "ownerName": owner_name,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "sourceSnapshot": row.source_snapshot or {},
    }


def _serialize_rebate_item(item: FinanceRebateApplicationItem) -> dict:
    """Serialize one rebate application item."""
    return {
        "id": item.id,
        "applicationId": item.application_id,
        "orderId": item.order_id,
        "orderNo": item.order_no,
        "studentId": item.student_id,
        "customerId": item.customer_id,
        "studentNameSnapshot": item.student_name_snapshot,
        "phoneSnapshot": item.phone_snapshot,
        "productId": item.product_id,
        "productNameSnapshot": item.product_name_snapshot,
        "orderAmount": _to_float(item.order_amount),
        "channelId": item.channel_id,
        "channelNameSnapshot": item.channel_name_snapshot,
        "channelTypeSnapshot": item.channel_type_snapshot,
        "channelBasePriceSnapshot": _to_float(item.channel_base_price_snapshot) if item.channel_base_price_snapshot is not None else None,
        "defaultRebateAmount": _to_float(item.default_rebate_amount) if item.default_rebate_amount is not None else None,
        "rebateAmount": _to_float(item.rebate_amount),
        "amountModified": item.amount_modified,
        "amountRemark": item.amount_remark,
        "invoiceFiles": item.invoice_files or [],
        "transferScreenshotFiles": item.transfer_screenshot_files or [],
        "validationStatus": item.validation_status,
        "validationMessage": item.validation_message,
        "sourceSnapshot": item.source_snapshot or {},
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _serialize_rebate_application(
    row: FinanceRebateApplication,
    owner_name: str | None,
    finance_processor_name: str | None = None,
    *,
    items: list[FinanceRebateApplicationItem] | None = None,
) -> dict:
    """Serialize one rebate application."""
    return {
        "id": row.id,
        "applicationNo": row.application_no,
        "rebateType": row.rebate_type,
        "sourceBizType": row.source_biz_type,
        "sourceTable": row.source_table,
        "sourceId": row.source_id,
        "sourceNo": row.source_no,
        "studentId": row.student_id,
        "customerId": row.customer_id,
        "enterpriseId": row.enterprise_id,
        "orderId": row.order_id,
        "contractId": row.contract_id,
        "payeeType": row.payee_type,
        "payeeId": row.payee_id,
        "payeeName": row.payee_name,
        "rebateAmount": _to_float(row.rebate_amount),
        "baseAmount": _to_float(row.base_amount) if row.base_amount is not None else None,
        "rebateRate": _to_float(row.rebate_rate) if row.rebate_rate is not None else None,
        "rebateReason": row.rebate_reason,
        "approvalStatus": row.approval_status,
        "approvalStatusLabel": REBATE_APPROVAL_STATUS_LABELS.get(row.approval_status, row.approval_status),
        "paymentStatus": row.payment_status,
        "paymentStatusLabel": REBATE_PAYMENT_STATUS_LABELS.get(row.payment_status, row.payment_status),
        "approvalInstanceId": row.approval_instance_id,
        "fundLedgerId": row.fund_ledger_id,
        "paidAmount": _to_float(row.paid_amount),
        "paidAt": row.paid_at.isoformat() if row.paid_at else None,
        "processorId": row.processor_id,
        "failureReason": row.failure_reason,
        "financeProcessedAt": row.finance_processed_at.isoformat() if row.finance_processed_at else None,
        "financeProcessorId": row.finance_processor_id,
        "financeProcessorName": finance_processor_name,
        "financeRemark": row.finance_remark,
        "ownerId": row.owner_id,
        "ownerName": owner_name,
        "sourceSnapshot": row.source_snapshot or {},
        "items": [_serialize_rebate_item(item) for item in (items or [])],
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _filter_visible_orders(db: Session, current_user: UnifiedUser):
    """Return a query limited by related order permissions."""
    query = db.query(COrder).filter(COrder.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "crm:c-deal:list")
    return _apply_related_scope(query, COrder.owner_id, COrder.created_by, visible_user_ids)


def _channel_prices_for_orders(db: Session, channel_ids: list[int], product_id: int | None = None) -> dict[int, SystemOrderChannelProductPrice]:
    """Return channel price rows keyed by channel id."""
    if not channel_ids:
        return {}
    query = (
        db.query(SystemOrderChannelProductPrice)
        .filter(SystemOrderChannelProductPrice.channel_id.in_(channel_ids), SystemOrderChannelProductPrice.is_deleted.is_(False))
    )
    if product_id is not None:
        query = query.filter(SystemOrderChannelProductPrice.product_id == product_id)
    rows = query.all()
    return {row.channel_id: row for row in rows}


def _serialize_candidate_order(
    order: COrder,
    channel: SystemOrderChannel | None,
    price: SystemOrderChannelProductPrice | None,
    *,
    channel_missing: bool,
) -> dict[str, Any]:
    """Serialize one candidate rebate order."""
    if channel is None:
        default_rebate_amount = None
        validation_message = "请选择渠道后再计算返费"
    elif channel.channel_type == "SPECIAL":
        default_rebate_amount = _money(order.amount)
        validation_message = None
    elif price is None:
        default_rebate_amount = None
        validation_message = "未设置底价无法反费，请联系管理员"
    else:
        default_rebate_amount = max(0.0, _money(order.amount) - _money(price.base_price))
        validation_message = None
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "customerName": order.customer_name,
        "phone": order.phone,
        "studentId": order.student_id,
        "productId": order.product_id,
        "productName": order.product_name,
        "orderAmount": _money(order.amount),
        "channelId": order.channel_id if order.channel_id else channel.id if channel else None,
        "channelName": order.channel_name_snapshot if order.channel_name_snapshot else channel.channel_name if channel else None,
        "channelType": order.channel_type_snapshot if order.channel_type_snapshot else channel.channel_type if channel else None,
        "channelMissing": channel_missing,
        "channelBasePrice": _money(price.base_price) if price else None,
        "defaultRebateAmount": default_rebate_amount,
        "validationMessage": validation_message,
        "createdAt": order.created_at.isoformat() if order.created_at else None,
    }


def list_finance_fund_ledgers(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    direction: str | None = None,
    biz_type: str | None = None,
    match_status: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List finance fund ledgers with related-data scope."""
    query = db.query(FinanceFundLedger).filter(FinanceFundLedger.is_deleted.is_(False))
    query = _apply_related_scope(
        query,
        FinanceFundLedger.owner_id,
        FinanceFundLedger.created_by,
        _get_scope_user_ids(db, current_user, "finance:fund-ledger:menu")[1],
    )
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                FinanceFundLedger.ledger_no.ilike(pattern),
                FinanceFundLedger.source_no.ilike(pattern),
                FinanceFundLedger.counterparty_name.ilike(pattern),
            )
        )
    if direction:
        query = query.filter(FinanceFundLedger.direction == direction)
    if biz_type:
        query = query.filter(FinanceFundLedger.biz_type == biz_type)
    if match_status:
        query = query.filter(FinanceFundLedger.match_status == match_status)
    total = query.count()
    rows = query.order_by(FinanceFundLedger.occurred_at.desc().nullslast(), FinanceFundLedger.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [_serialize_fund_ledger(row, user_map.get(row.owner_id, {}).get("name")) for row in rows], total


def get_finance_fund_ledger_detail(db: Session, ledger_id: int, current_user: UnifiedUser):
    """Get one finance fund ledger detail."""
    row = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("FINANCE-LEDGER-NOT_FOUND-001", "资金流水不存在", 404)
    user_map = _get_user_profile_map(db, {row.owner_id} if row.owner_id else set())
    return _serialize_fund_ledger(row, user_map.get(row.owner_id, {}).get("name"))


def list_finance_receivables(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    receivable_type: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List finance receivables with related-data scope."""
    query = db.query(FinanceReceivable).filter(FinanceReceivable.is_deleted.is_(False))
    query = _apply_related_scope(
        query,
        FinanceReceivable.owner_id,
        FinanceReceivable.created_by,
        _get_scope_user_ids(db, current_user, "finance:receivable:menu")[1],
    )
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                FinanceReceivable.receivable_no.ilike(pattern),
                FinanceReceivable.source_no.ilike(pattern),
                FinanceReceivable.payer_name.ilike(pattern),
            )
        )
    if receivable_type:
        query = query.filter(FinanceReceivable.receivable_type == receivable_type)
    if status:
        query = query.filter(FinanceReceivable.status == status)
    total = query.count()
    rows = query.order_by(FinanceReceivable.created_at.desc(), FinanceReceivable.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [_serialize_receivable(row, user_map.get(row.owner_id, {}).get("name")) for row in rows], total


def get_finance_receivable_detail(db: Session, receivable_id: int, current_user: UnifiedUser):
    """Get one finance receivable detail."""
    row = db.query(FinanceReceivable).filter(FinanceReceivable.id == receivable_id, FinanceReceivable.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("FINANCE-RECEIVABLE-NOT_FOUND-001", "应收账款不存在", 404)
    user_map = _get_user_profile_map(db, {row.owner_id} if row.owner_id else set())
    return _serialize_receivable(row, user_map.get(row.owner_id, {}).get("name"))


def list_finance_rebate_application_candidates(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    month: str | None = None,
    missing_channel: bool | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List rebate candidate orders."""
    query = _filter_visible_orders(db, current_user)
    if month:
        year, month_num = [int(part) for part in month.split("-")]
        start = datetime(year, month_num, 1, tzinfo=UTC)
        end = datetime(year + (1 if month_num == 12 else 0), 1 if month_num == 12 else month_num + 1, 1, tzinfo=UTC) - timedelta(microseconds=1)
    else:
        start, end = _previous_month_range()
    query = query.filter(COrder.created_at >= start, COrder.created_at <= end)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(or_(COrder.order_no.ilike(pattern), COrder.customer_name.ilike(pattern), COrder.phone.ilike(pattern)))
    if missing_channel is True:
        query = query.filter(COrder.channel_id.is_(None))
    if missing_channel is False:
        query = query.filter(COrder.channel_id.isnot(None))
    total = query.count()
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    channel_ids = [row.channel_id for row in rows if row.channel_id]
    channel_map = {row.id: row for row in db.query(SystemOrderChannel).filter(SystemOrderChannel.id.in_(channel_ids or [-1])).all()}
    price_map = _channel_prices_for_orders(db, channel_ids, None)
    return [
        _serialize_candidate_order(
            row,
            channel_map.get(row.channel_id) if row.channel_id else None,
            price_map.get(row.channel_id) if row.channel_id else None,
            channel_missing=row.channel_id is None,
        )
        for row in rows
    ], total


def _get_rebate_application_or_404(db: Session, application_id: int) -> FinanceRebateApplication:
    """Fetch one rebate application or raise 404."""
    row = db.query(FinanceRebateApplication).filter(FinanceRebateApplication.id == application_id, FinanceRebateApplication.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("FINANCE-REBATE-NOT_FOUND-001", "返费支出不存在", 404)
    return row


def _get_rebate_items(db: Session, application_id: int) -> list[FinanceRebateApplicationItem]:
    """List items for one rebate application."""
    return (
        db.query(FinanceRebateApplicationItem)
        .filter(FinanceRebateApplicationItem.application_id == application_id, FinanceRebateApplicationItem.is_deleted.is_(False))
        .order_by(FinanceRebateApplicationItem.id.asc())
        .all()
    )


def _build_rebate_item_from_order(db: Session, order: COrder, channel: SystemOrderChannel | None, payload_item) -> FinanceRebateApplicationItem:
    """Build one rebate item from order and chosen channel."""
    product_id = order.product_id
    channel_price = None
    if channel and channel.channel_type != "SPECIAL":
        channel_price = (
            db.query(SystemOrderChannelProductPrice)
            .filter(
                SystemOrderChannelProductPrice.channel_id == channel.id,
                SystemOrderChannelProductPrice.product_id == product_id,
                SystemOrderChannelProductPrice.is_deleted.is_(False),
            )
            .first()
        )
        if channel_price is None:
            raise AppError("FINANCE-REBATE-PRICE-001", "未设置底价无法反费，请联系管理员", 400)
    default_amount = _money(order.amount) if channel and channel.channel_type == "SPECIAL" else _money(order.amount) - (_money(channel_price.base_price) if channel_price else 0.0)
    rebate_amount = (
        _to_decimal(payload_item.get("rebate_amount"))
        if payload_item.get("rebate_amount") is not None
        else _to_decimal(default_amount)
    )
    if rebate_amount < 0:
        raise AppError("FINANCE-REBATE-AMOUNT-001", "返费金额不能小于0", 400)
    invoice_files = payload_item.get("invoice_files") or []
    transfer_screenshot_files = payload_item.get("transfer_screenshot_files") or []
    if not invoice_files:
        raise AppError("FINANCE-REBATE-INVOICE-001", f"订单【{order.order_no}】必须上传发票", 400)
    if channel and channel.channel_type == "SPECIAL" and not transfer_screenshot_files:
        raise AppError("FINANCE-REBATE-TRANSFER-001", f"特殊渠道订单【{order.order_no}】必须上传转账截图", 400)
    return FinanceRebateApplicationItem(
        order_id=order.id,
        order_no=order.order_no,
        student_id=order.student_id,
        customer_id=order.customer_id,
        student_name_snapshot=order.customer_name,
        phone_snapshot=order.phone,
        product_id=order.product_id,
        product_name_snapshot=order.product_name,
        order_amount=order.amount,
        channel_id=channel.id if channel else None,
        channel_name_snapshot=channel.channel_name if channel else None,
        channel_type_snapshot=channel.channel_type if channel else None,
        channel_base_price_snapshot=_money(channel_price.base_price) if channel_price else None,
        default_rebate_amount=_money(default_amount),
        rebate_amount=rebate_amount,
        amount_modified=bool(payload_item.get("amount_modified", False)),
        amount_remark=_normalize_text(payload_item.get("amount_remark")),
        invoice_files=invoice_files,
        transfer_screenshot_files=transfer_screenshot_files,
        validation_status="PENDING",
        validation_message=None,
        source_snapshot={"order": {"orderNo": order.order_no, "channelId": order.channel_id}},
        created_by=order.created_by,
        updated_by=order.updated_by,
    )


def create_finance_rebate_application(db: Session, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create one rebate application draft."""
    if not payload.items:
        raise AppError("FINANCE-REBATE-ITEMS-001", "请至少选择一个返费订单", 400)
    source_no = payload.source_no.strip()
    existing = db.query(FinanceRebateApplication).filter(FinanceRebateApplication.source_no == source_no, FinanceRebateApplication.is_deleted.is_(False)).first()
    if existing is not None:
        raise AppError("FINANCE-REBATE-DUP-001", "返费申请单号已存在", 409)
    order_ids = [int(item.order_id) for item in payload.items]
    orders = (
        _filter_visible_orders(db, current_user)
        .filter(COrder.id.in_(order_ids))
        .all()
    )
    order_map = {order.id: order for order in orders}
    if len(order_map) != len(set(order_ids)):
        raise AppError("FINANCE-REBATE-ORDER-404", "存在不可访问或不存在的订单", 404)
    channel_ids = {int(item.channel_id) for item in payload.items if item.channel_id is not None}
    channels = {
        item.id: item
        for item in db.query(SystemOrderChannel)
        .filter(SystemOrderChannel.id.in_(list(channel_ids) or [-1]), SystemOrderChannel.is_deleted.is_(False))
        .all()
    }
    item_rows: list[FinanceRebateApplicationItem] = []
    for payload_item in payload.items:
        order = order_map[int(payload_item.order_id)]
        channel = channels.get(int(payload_item.channel_id)) if payload_item.channel_id is not None else None
        item_rows.append(_build_rebate_item_from_order(db, order, channel, payload_item.model_dump(by_alias=False)))
    rebate_amount = sum((_to_decimal(item.rebate_amount) for item in item_rows), Decimal("0.00"))
    application = FinanceRebateApplication(
        application_no=_generate_biz_no(db, FinanceRebateApplication, "application_no", "RB"),
        rebate_type=payload.rebate_type.upper(),
        source_biz_type="CHANNEL",
        source_table="c_orders",
        source_id=item_rows[0].order_id if item_rows else None,
        source_no=source_no,
        payee_type="CHANNEL",
        payee_id=item_rows[0].channel_id if item_rows and item_rows[0].channel_id else None,
        payee_name=item_rows[0].channel_name_snapshot if item_rows else None,
        rebate_amount=rebate_amount,
        rebate_reason=_normalize_text(payload.rebate_reason),
        approval_status="PENDING_APPROVAL",
        payment_status="PENDING_PAYMENT",
        owner_id=current_user.id,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
        source_snapshot={"sourceNo": source_no, "itemCount": len(item_rows)},
    )
    db.add(application)
    db.flush()
    for item in item_rows:
        item.application_id = application.id
        item.updated_by = current_user.id
        db.add(item)
    db.commit()
    db.refresh(application)
    item_rows = _get_rebate_items(db, application.id)
    set_audit_target("finance_rebate_application", application.id, application.application_no)
    set_audit_content(f"新增返费支出【{application.application_no}】")
    set_audit_diff({"applicationNo": application.application_no, "rebateAmount": _money(application.rebate_amount), "orderCount": len(item_rows)})
    return _serialize_rebate_application(application, current_user.real_name, items=item_rows)


def _submit_rebate_approval(db: Session, item: FinanceRebateApplication, applicant: UnifiedUser) -> ApprovalInstance:
    """Create an approval instance for one rebate application."""
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == REBATE_BIZ_TYPE,
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("FINANCE-REBATE-APPROVAL-001", "未找到启用中的返费审批定义", 400)
    version = db.query(ApprovalDefinitionVersion).filter(ApprovalDefinitionVersion.id == definition.current_version_id).first()
    if version is None:
        raise AppError("FINANCE-REBATE-APPROVAL-002", "返费审批版本不存在", 400)
    validate_approval_dsl(version.dsl_json)
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type=REBATE_BIZ_TYPE,
        biz_id=item.id,
        biz_code=item.application_no,
        title=f"返费审批 - {item.source_no} - {item.payee_name}",
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source="MANUAL",
        snapshot_json={
            "applicationNo": item.application_no,
            "sourceNo": item.source_no,
            "payeeName": item.payee_name,
            "rebateAmount": _money(item.rebate_amount),
        },
        variables_json={
            "applicationNo": item.application_no,
            "sourceNo": item.source_no,
            "rebateAmount": _money(item.rebate_amount),
            "orderCount": db.query(FinanceRebateApplicationItem).filter(FinanceRebateApplicationItem.application_id == item.id, FinanceRebateApplicationItem.is_deleted.is_(False)).count(),
            "periodMonth": item.created_at.strftime("%Y-%m") if item.created_at else None,
            "applicantDepartmentId": applicant.department_id,
        },
        latest_action="SUBMIT",
        latest_action_at=_now_iso().isoformat(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now_iso().isoformat(),
        created_by=applicant.id,
        updated_by=applicant.id,
    )
    db.add(instance)
    db.flush()
    start_node = _get_start_node(version.dsl_json)
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=start_node["key"],
        applicant=applicant,
        operator=applicant,
    )
    _create_action_log(db, instance.id, "SUBMIT", applicant.id, applicant.real_name, None, "RUNNING", item.rebate_reason)
    item.approval_instance_id = instance.id
    item.approval_status = "APPROVING" if not runtime["finished"] else "APPROVED"
    item.payment_status = "PENDING_PAYMENT"
    item.updated_by = applicant.id
    db.add(item)
    _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=applicant.id)
    return instance


def submit_finance_rebate_application(db: Session, application_id: int, current_user: UnifiedUser, remark: str | None = None) -> dict[str, Any]:
    """Submit one rebate application to approval."""
    application = _get_rebate_application_or_404(db, application_id)
    if application.approval_status == "APPROVING":
        raise AppError("FINANCE-REBATE-SUBMIT-001", "该返费申请已在审批中", 409)
    items = _get_rebate_items(db, application.id)
    if not items:
        raise AppError("FINANCE-REBATE-SUBMIT-002", "请先添加返费订单明细", 400)
    instance = _submit_rebate_approval(db, application, current_user)
    db.add(application)
    db.commit()
    db.refresh(application)
    set_audit_target("finance_rebate_application", application.id, application.application_no)
    set_audit_content(f"提交返费审批【{application.application_no}】")
    set_audit_diff({"applicationNo": application.application_no, "approvalInstanceId": instance.id, "remark": _normalize_text(remark)})
    return get_finance_rebate_application_detail(db, application.id, current_user)


def _create_rebate_fund_ledger(db: Session, application: FinanceRebateApplication, operator_id: int) -> FinanceFundLedger:
    """Create one finance fund ledger row for a paid rebate application."""
    ledger = FinanceFundLedger(
        ledger_no=_generate_biz_no(db, FinanceFundLedger, "ledger_no", "FL"),
        direction="EXPENSE",
        amount=application.rebate_amount,
        occurred_at=_now_iso(),
        biz_type="REBATE_PAYMENT",
        source_table="finance_rebate_applications",
        source_id=application.id,
        source_no=application.application_no,
        counterparty_type=application.payee_type or "CHANNEL",
        counterparty_id=application.payee_id,
        counterparty_name=application.payee_name,
        pay_method="BANK_TRANSFER",
        pay_channel="MANUAL",
        account_name=application.payee_name,
        account_no_masked=None,
        transaction_no=None,
        match_status="MATCHED",
        confirm_status="CONFIRMED",
        settled_amount=application.rebate_amount,
        unsettled_amount=0,
        owner_id=application.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark=f"返费付款，来源单号：{application.application_no}",
    )
    db.add(ledger)
    db.flush()
    return ledger


def pay_finance_rebate_application(db: Session, application_id: int, current_user: UnifiedUser, remark: str | None = None) -> dict[str, Any]:
    """Confirm rebate payment."""
    application = _get_rebate_application_or_404(db, application_id)
    if application.approval_status != "APPROVED":
        raise AppError("FINANCE-REBATE-PAY-001", "返费申请未审批通过，不能付款", 400)
    if application.payment_status == "PAID":
        raise AppError("FINANCE-REBATE-PAY-002", "返费申请已付款", 409)
    ledger = _create_rebate_fund_ledger(db, application, current_user.id)
    application.payment_status = "PAID"
    application.paid_amount = application.rebate_amount
    application.paid_at = _now_iso()
    application.processor_id = current_user.id
    application.fund_ledger_id = ledger.id
    application.finance_processed_at = _now_iso()
    application.finance_processor_id = current_user.id
    application.finance_remark = _normalize_text(remark)
    application.updated_by = current_user.id
    db.add(application)
    db.commit()
    db.refresh(application)
    set_audit_target("finance_rebate_application", application.id, application.application_no)
    set_audit_content(f"确认返费付款【{application.application_no}】")
    set_audit_diff({"applicationNo": application.application_no, "ledgerNo": ledger.ledger_no, "amount": _money(application.rebate_amount)})
    return get_finance_rebate_application_detail(db, application.id, current_user)


def list_finance_rebate_applications(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    approval_status: str | None = None,
    payment_status: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List rebate applications with related-data scope."""
    query = db.query(FinanceRebateApplication).filter(FinanceRebateApplication.is_deleted.is_(False))
    query = _apply_related_scope(
        query,
        FinanceRebateApplication.owner_id,
        FinanceRebateApplication.created_by,
        _get_scope_user_ids(db, current_user, "finance:rebate-application:menu")[1],
    )
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(FinanceRebateApplication.application_no.ilike(like), FinanceRebateApplication.source_no.ilike(like), FinanceRebateApplication.payee_name.ilike(like)))
    if approval_status:
        query = query.filter(FinanceRebateApplication.approval_status == approval_status)
    if payment_status:
        query = query.filter(FinanceRebateApplication.payment_status == payment_status)
    total = query.count()
    rows = query.order_by(FinanceRebateApplication.created_at.desc(), FinanceRebateApplication.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    item_map = {
        item.application_id: []
        for item in db.query(FinanceRebateApplicationItem)
        .filter(FinanceRebateApplicationItem.application_id.in_([row.id for row in rows] or [-1]), FinanceRebateApplicationItem.is_deleted.is_(False))
        .order_by(FinanceRebateApplicationItem.id.asc())
        .all()
    }
    items = db.query(FinanceRebateApplicationItem).filter(FinanceRebateApplicationItem.application_id.in_([row.id for row in rows] or [-1]), FinanceRebateApplicationItem.is_deleted.is_(False)).order_by(FinanceRebateApplicationItem.id.asc()).all()
    for item in items:
        item_map.setdefault(item.application_id, []).append(item)
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    finance_map = _get_user_profile_map(db, {row.finance_processor_id for row in rows if row.finance_processor_id})
    return [
        _serialize_rebate_application(
            row,
            owner_map.get(row.owner_id, {}).get("name"),
            finance_map.get(row.finance_processor_id, {}).get("name"),
            items=item_map.get(row.id, []),
        )
        for row in rows
    ], total


def get_finance_rebate_application_detail(db: Session, application_id: int, current_user: UnifiedUser):
    """Get one rebate application detail."""
    row = _get_rebate_application_or_404(db, application_id)
    visible_user_ids = _get_scope_user_ids(db, current_user, "finance:rebate-application:menu")[1]
    if visible_user_ids is not None and {candidate for candidate in [row.owner_id, row.created_by] if candidate is not None}.isdisjoint(visible_user_ids):
        raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)
    item_rows = _get_rebate_items(db, row.id)
    owner_map = _get_user_profile_map(db, {value for value in [row.owner_id, row.finance_processor_id] if value})
    return _serialize_rebate_application(
        row,
        owner_map.get(row.owner_id, {}).get("name"),
        owner_map.get(row.finance_processor_id, {}).get("name"),
        items=item_rows,
    )


def list_finance_appraisal_fee_applications(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    approval_status: str | None = None,
    payment_status: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List appraisal fee applications with related-data scope."""
    query = db.query(FinanceAppraisalFeeApplication).filter(FinanceAppraisalFeeApplication.is_deleted.is_(False))
    query = _apply_related_scope(
        query,
        FinanceAppraisalFeeApplication.owner_id,
        FinanceAppraisalFeeApplication.created_by,
        _get_scope_user_ids(db, current_user, "finance:appraisal-fee-application:menu")[1],
    )
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(FinanceAppraisalFeeApplication.application_no.ilike(like), FinanceAppraisalFeeApplication.order_no.ilike(like), FinanceAppraisalFeeApplication.student_name.ilike(like), FinanceAppraisalFeeApplication.student_phone.ilike(like), FinanceAppraisalFeeApplication.payee_name.ilike(like)))
    if approval_status:
        query = query.filter(FinanceAppraisalFeeApplication.approval_status == approval_status)
    if payment_status:
        query = query.filter(FinanceAppraisalFeeApplication.payment_status == payment_status)
    total = query.count()
    rows = query.order_by(FinanceAppraisalFeeApplication.created_at.desc(), FinanceAppraisalFeeApplication.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    processor_map = _get_user_profile_map(db, {row.processor_id for row in rows if row.processor_id})
    return [
        {
            "id": row.id,
            "applicationNo": row.application_no,
            "feeType": row.fee_type,
            "studentId": row.student_id,
            "studentName": row.student_name,
            "studentPhone": row.student_phone,
            "orderId": row.order_id,
            "orderNo": row.order_no,
            "certificateId": row.certificate_id,
            "certificateName": row.certificate_name,
            "appraisalOrgId": row.appraisal_org_id,
            "appraisalOrgName": row.appraisal_org_name,
            "payeeType": row.payee_type,
            "payeeId": row.payee_id,
            "payeeName": row.payee_name,
            "feeAmount": _to_float(row.fee_amount),
            "applyReason": row.apply_reason,
            "approvalStatus": row.approval_status,
            "approvalStatusLabel": APPRAISAL_APPROVAL_STATUS_LABELS.get(row.approval_status, row.approval_status),
            "paymentStatus": row.payment_status,
            "paymentStatusLabel": APPRAISAL_PAYMENT_STATUS_LABELS.get(row.payment_status, row.payment_status),
            "approvalInstanceId": row.approval_instance_id,
            "fundLedgerId": row.fund_ledger_id,
            "paidAmount": _to_float(row.paid_amount),
            "paidAt": row.paid_at.isoformat() if row.paid_at else None,
            "processorId": row.processor_id,
            "failureReason": row.failure_reason,
            "ownerId": row.owner_id,
            "ownerName": owner_map.get(row.owner_id, {}).get("name"),
            "financeProcessorName": processor_map.get(row.processor_id, {}).get("name"),
            "sourceSnapshot": row.source_snapshot or {},
            "createdAt": row.created_at.isoformat() if row.created_at else None,
            "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
        }
        for row in rows
    ], total


def get_finance_appraisal_fee_application_detail(db: Session, application_id: int, current_user: UnifiedUser):
    """Get one appraisal fee application detail."""
    row = (
        db.query(FinanceAppraisalFeeApplication)
        .filter(FinanceAppraisalFeeApplication.id == application_id, FinanceAppraisalFeeApplication.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("FINANCE-APPRAISAL-NOT_FOUND-001", "鉴定费支出不存在", 404)
    visible_user_ids = _get_scope_user_ids(db, current_user, "finance:appraisal-fee-application:menu")[1]
    if visible_user_ids is not None and {candidate for candidate in [row.owner_id, row.created_by] if candidate is not None}.isdisjoint(visible_user_ids):
        raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)
    owner_map = _get_user_profile_map(db, {value for value in [row.owner_id, row.created_by] if value})
    return {
        "id": row.id,
        "applicationNo": row.application_no,
        "feeType": row.fee_type,
        "studentId": row.student_id,
        "studentName": row.student_name,
        "studentPhone": row.student_phone,
        "orderId": row.order_id,
        "orderNo": row.order_no,
        "certificateId": row.certificate_id,
        "certificateName": row.certificate_name,
        "appraisalOrgId": row.appraisal_org_id,
        "appraisalOrgName": row.appraisal_org_name,
        "payeeType": row.payee_type,
        "payeeId": row.payee_id,
        "payeeName": row.payee_name,
        "feeAmount": _to_float(row.fee_amount),
        "applyReason": row.apply_reason,
        "approvalStatus": row.approval_status,
        "approvalStatusLabel": APPRAISAL_APPROVAL_STATUS_LABELS.get(row.approval_status, row.approval_status),
        "paymentStatus": row.payment_status,
        "paymentStatusLabel": APPRAISAL_PAYMENT_STATUS_LABELS.get(row.payment_status, row.payment_status),
        "approvalInstanceId": row.approval_instance_id,
        "fundLedgerId": row.fund_ledger_id,
        "paidAmount": _to_float(row.paid_amount),
        "paidAt": row.paid_at.isoformat() if row.paid_at else None,
        "processorId": row.processor_id,
        "failureReason": row.failure_reason,
        "ownerId": row.owner_id,
        "ownerName": owner_map.get(row.owner_id, {}).get("name"),
        "sourceSnapshot": row.source_snapshot or {},
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def handle_rebate_approval_finished(db: Session, instance: ApprovalInstance, target_status: str, operator: UnifiedUser) -> None:
    """Apply rebate application business state after approval finishes."""
    item = db.query(FinanceRebateApplication).filter(FinanceRebateApplication.id == instance.biz_id, FinanceRebateApplication.is_deleted.is_(False)).first()
    if item is None:
        return
    if target_status == "REJECTED":
        item.approval_status = "APPROVAL_REJECTED"
        item.payment_status = "CANCELLED"
    elif target_status == "CANCELED":
        item.approval_status = "CANCELLED"
        item.payment_status = "CANCELLED"
    elif target_status == "APPROVED":
        item.approval_status = "APPROVED"
        item.payment_status = "PENDING_PAYMENT"
    item.updated_by = operator.id
    db.add(item)
