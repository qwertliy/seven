from __future__ import annotations

from calendar import monthrange
from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
import json
import re

from sqlalchemy import and_, case, exists, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance
from app.models.auth import SystemConfig, UnifiedUser
from app.models.business import (
    COrder,
    COrderFeeItem,
    CPaymentOrder,
    CPaymentRecord,
    Contract,
    ContractEntity,
    FinanceAppraisalFeeAdvancePayment,
    FinanceAppraisalFeeApplication,
    FinanceAppraisalFeeApplicationItem,
    FinanceFundLedgerAllocation,
    FinanceFundLedger,
    FinanceInvoiceAdjustmentRecord,
    FinanceInvoiceApplication,
    FinanceInvoiceApplicationItem,
    FinanceInvoiceApprovalRequest,
    FinanceInvoiceApprovalRequestItem,
    FinanceInvoiceExternalRecord,
    FinanceReceivable,
    FinanceRebateApplication,
    FinanceRebateApplicationItem,
    FinanceSupplierExpense,
    FinanceSupplierExpenseApplication,
    FinanceSupplierExpenseApplicationItem,
    Student,
    SystemInvoiceSubject,
    SystemPaymentChannelConfig,
    SystemReceiptAccount,
    SystemOrderChannel,
    SystemOrderChannelProductPrice,
    SystemSupplier,
    SystemSupplierPaymentAccount,
)
from app.models.education_lifecycle import EducationExamArrangement, EducationExamScore
from app.models.product import CourseProduct, CourseProductFeeComponent, CourseProductSku, CourseSku
from app.services.approval_engine import (
    _create_action_log,
    _generate_instance_no,
    _get_start_node,
    _next_runtime_steps,
    _notify_pending_approval_tasks,
    _resolve_user_role_codes,
    validate_approval_dsl,
)
from app.services.crm import _get_scope_user_ids, _get_user_profile_map
from app.services.crm_c import (
    _apply_related_scope,
    _scope_visible_user_ids_from_payload,
    c_order_fund_ledger_match_amount,
    ensure_c_order_effective_side_effects,
    _generate_biz_no,
    _money,
    _normalize_text,
    sync_c_order_low_price_effect_status,
)
from app.services.data_scope import resolve_operation_data_scope
from app.services.feishu_approval import sync_feishu_approval_instance_after_commit
from app.services.c_order_refunds import (
    confirm_finance_refund_application,
    count_pending_finance_refund_applications,
    fail_finance_refund_application,
    get_finance_refund_application_detail,
    handle_refund_approval_finished,
    list_finance_refund_applications,
)

INVOICE_TAX_NO_PATTERN = re.compile(r"^(?:[0-9A-Z]{15}|[0-9A-Z]{18}|[0-9A-Z]{20})$")

FUND_DIRECTION_LABELS = {
    "INCOME": "收入",
    "EXPENSE": "支出",
}

APPRAISAL_FEE_NOT_REQUIRED_TYPES = {"MAKEUP", "FREE_RETAKE"}
APPRAISAL_FEE_ADVANCE_ALLOWED_REASONS = {"订单未包含鉴定费", "鉴定费支出次数已满", "鉴定费已支出"}

FUND_BIZ_TYPE_LABELS = {
    "C_ORDER_PAYMENT": "订单收款",
    "C_ORDER_PAYMENT_DEPOSIT": "订单定金",
    "C_ORDER_PAYMENT_TAIL": "订单尾款",
    "B_CONTRACT_PAYMENT": "B端合同收款",
    "MANUAL_INCOME": "人工收款",
    "BANK_IMPORT": "银行流水导入",
    "APPRAISAL_ADVANCE": "鉴定费预收",
    "PRODUCT_CHANGE_EXTRA_PAYMENT": "产品变更补款",
    "PRODUCT_CHANGE_REFUND": "产品变更退费",
    "C_ORDER_REFUND": "订单退费",
    "REBATE_PAYMENT": "返费支出",
    "APPRAISAL_FEE_PAYMENT": "鉴定费支出",
    "SUPPLIER_EXPENSE": "供应商支出",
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

C_ORDER_INVOICE_APPLY_PERMISSION = "crm:c-deal:invoice-apply"


def _is_special_rebate_channel(channel: SystemOrderChannel | None) -> bool:
    """Return whether one channel is the built-in special rebate channel."""
    return bool(channel and (channel.channel_code == "SPECIAL" or channel.channel_type == "SPECIAL"))


def _appraisal_fee_not_required_reason(makeup_type: str | None) -> str | None:
    """Return appraisal fee no-payout reason for exam types that do not require payout."""
    normalized = (makeup_type or "NORMAL").strip().upper()
    if normalized not in APPRAISAL_FEE_NOT_REQUIRED_TYPES:
        return None
    return "当前考试无需支出鉴定费"

RECEIVABLE_TYPE_LABELS = {
    "B_CONTRACT": "B端合同应收",
    "C_ORDER": "订单应收",
    "APPRAISAL_ADVANCE": "鉴定费预收",
    "SUPPLIER_REFUND": "供应商退款应收",
    "REBATE_RECOVERY": "退费追回返费应收",
    "OTHER": "其他应收",
}

RECEIVABLE_STATUS_LABELS = {
    "PENDING": "待收",
    "PARTIAL_RECEIVED": "部分收款",
    "OVERDUE": "已逾期",
    "SETTLED": "已结清",
    "CLOSED": "已关闭",
}

DEAL_PAY_METHOD_LABELS = {
    "ONLINE": "在线支付",
    "SCAN_PAY": "扫码支付",
    "BANK_TRANSFER": "对公转账",
    "FREE_SERVICE": "免费服务",
}

PAY_METHOD_LABELS = {
    **DEAL_PAY_METHOD_LABELS,
    "CHINAUMS_BILLS_QR": "银联商务二维码",
    "SIMULATED": "模拟支付",
    "MANUAL": "手工录入",
    "FULL": "全额退费",
    "BY_SKU": "按SKU退费",
    "PARTIAL": "部分退费",
    "wechat": "微信",
    "alipay": "支付宝",
    "bank": "银行转账",
}
LEDGER_DEAL_PAY_METHODS = {"SCAN_PAY", "BANK_TRANSFER"}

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

APPRAISAL_ITEM_SOURCE_TYPE_LABELS = {
    "ORDER_FEE_ITEM": "产品订单",
    "ADVANCE_PAYMENT": "代缴鉴定费",
}

REBATE_BIZ_TYPE = "finance_rebate"
APPRAISAL_FEE_BIZ_TYPE = "finance_appraisal_fee"
INVOICE_BIZ_TYPE = "finance_invoice"
REBATE_APPROVAL_CODE = "FINANCE_REBATE_APPROVAL"
SUPPLIER_EXPENSE_BIZ_TYPE = "finance_supplier_expense"
APPRAISAL_FEE_APPROVAL_CODE = "FINANCE_APPRAISAL_FEE_APPROVAL"
INVOICE_APPROVAL_CODE = "FINANCE_INVOICE_APPROVAL"
SPECIAL_CHANNEL_DEFAULT_REBATE_AMOUNT = Decimal("200.00")
DEFAULT_APPRAISAL_ORG_NAME = "消防设施操作员鉴定站"
APPRAISAL_ADVANCE_TARGET_TYPE = "APPRAISAL_FEE_ADVANCE"

INVOICE_TYPE_LABELS = {
    "NORMAL": "普票",
    "SPECIAL": "专票",
}
DEFAULT_INVOICE_SUBJECTS = ["瀚联", "锦辉", "公共学校"]
INVOICE_SUBJECT_CONFIG_KEY = "finance.invoice_subjects"

INVOICE_APPROVAL_STATUS_LABELS = {
    "PENDING_APPROVAL": "待审批",
    "APPROVING": "审批中",
    "APPROVED": "审批通过",
    "APPROVAL_REJECTED": "审批驳回",
    "CANCELLED": "已取消",
    "CONVERTED": "已转开票申请",
}

INVOICE_APPLICATION_STATUS_LABELS = {
    "PENDING_ISSUE": "待开票",
    "ISSUED": "已开票",
    "PENDING_RED_FLUSH": "待红冲",
    "VOIDED": "已作废",
    "RED_FLUSHED": "已红冲",
    "PARTIAL_RED_FLUSHED": "部分红冲",
    "EXCEPTION": "异常",
}


def _mask_account_no(value: str | None) -> str | None:
    """Mask one bank account number for finance ledger display."""
    normalized = "".join((value or "").split())
    if not normalized:
        return None
    if len(normalized) <= 8:
        return normalized[:1] + "*" * max(len(normalized) - 2, 0) + normalized[-1:]
    return f"{normalized[:4]}{'*' * (len(normalized) - 8)}{normalized[-4:]}"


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


def _parse_month_range(month: str | None) -> tuple[datetime, datetime]:
    """Return one month range by YYYY-MM text or fallback to previous month."""
    if not month:
        return _previous_month_range()
    text = month.strip()
    if not text:
        return _previous_month_range()
    try:
        year_text, month_text = text.split("-", 1)
        year = int(year_text)
        month_num = int(month_text)
        if month_num < 1 or month_num > 12:
            raise ValueError
    except ValueError as exc:
        raise AppError("FINANCE-REBATE-MONTH-001", "月份格式不正确，请使用YYYY-MM", 400) from exc
    start = datetime(year, month_num, 1, tzinfo=UTC)
    end_day = monthrange(year, month_num)[1]
    end = datetime(year, month_num, end_day, 23, 59, 59, tzinfo=UTC)
    return start, end


def _serialize_fund_ledger(db: Session, row: FinanceFundLedger, owner_name: str | None) -> dict:
    """Serialize one fund ledger row."""
    subject_display = _safe_invoice_subject_snapshot_from_ledger(db, row)
    source_order_id = row.order_id
    source_order_no = None
    if row.source_table == "finance_appraisal_fee_advance_payments" and row.source_id:
        advance_payment = (
            db.query(FinanceAppraisalFeeAdvancePayment)
            .filter(
                FinanceAppraisalFeeAdvancePayment.id == row.source_id,
                FinanceAppraisalFeeAdvancePayment.is_deleted.is_(False),
            )
            .first()
        )
        if advance_payment is not None:
            source_order_id = advance_payment.source_order_id
            source_order_no = advance_payment.source_order_no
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
        "sourceOrderId": source_order_id,
        "sourceOrderNo": source_order_no,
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
        "businessSubjectId": subject_display.get("invoiceSubjectId"),
        "businessSubjectName": subject_display.get("invoiceSubjectName"),
        "businessSubjectSnapshot": subject_display.get("subjectSnapshot") or {},
        "transactionNo": row.transaction_no,
        "ownerId": row.owner_id,
        "ownerName": owner_name,
        "channelId": row.channel_id,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "rawPayload": row.raw_payload or {},
    }


def _serialize_receivable(row: FinanceReceivable, owner_name: str | None, ledger_no: str | None = None) -> dict:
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
        "paymentMethod": row.payment_method,
        "paymentMethodLabel": DEAL_PAY_METHOD_LABELS.get(row.payment_method or "", row.payment_method),
        "approvalInstanceId": row.approval_instance_id,
        "fundLedgerId": row.fund_ledger_id,
        "ledgerNo": ledger_no,
        "orderId": row.order_id,
    }


def _receivable_status(received_amount: object | None, outstanding_amount: object | None) -> str:
    """Return receivable status from received and outstanding amounts."""
    received = _to_decimal(received_amount)
    outstanding = _to_decimal(outstanding_amount)
    if outstanding <= Decimal("0"):
        return "SETTLED"
    if received > Decimal("0"):
        return "PARTIAL_RECEIVED"
    return "PENDING"


def create_or_update_order_receivable(
    db: Session,
    order: COrder,
    operator: UnifiedUser | None,
    *,
    trigger: str = "ORDER_RECEIVABLE",
    approval_instance_id: int | None = None,
    source_snapshot_extra: dict[str, Any] | None = None,
    remark: str | None = None,
) -> FinanceReceivable:
    """Create or update the receivable generated by one C-end order."""
    existing = (
        db.query(FinanceReceivable)
        .filter(
            FinanceReceivable.source_table == "c_orders",
            FinanceReceivable.source_id == order.id,
            FinanceReceivable.is_deleted.is_(False),
        )
        .first()
    )
    total_amount = _to_decimal(order.amount)
    received_amount = _to_decimal(order.paid_amount)
    outstanding_amount = max(total_amount - received_amount, Decimal("0"))
    snapshot = {
        "orderNo": order.order_no,
        "studentName": order.customer_name,
        "phone": order.phone,
        "productName": order.product_name,
        "amount": float(total_amount),
        "paidAmount": float(received_amount),
        "dealPayMethod": DEAL_PAY_METHOD_LABELS.get(order.deal_pay_method or "", order.deal_pay_method),
        "serviceFirstApprovalInstanceId": order.service_first_approval_instance_id,
        "serviceFirstReason": order.service_first_reason,
        "receivableTrigger": trigger,
    }
    if source_snapshot_extra:
        snapshot.update(source_snapshot_extra)
    operator_id = operator.id if operator else (order.updated_by or order.created_by or 1)
    next_approval_instance_id = approval_instance_id or order.service_first_approval_instance_id
    next_remark = _normalize_text(remark) or order.service_first_reason
    if existing is None:
        existing = FinanceReceivable(
            receivable_no=_generate_biz_no(db, FinanceReceivable, "receivable_no", "FR"),
            receivable_type="C_ORDER",
            source_table="c_orders",
            source_id=order.id,
            source_no=order.order_no,
            payer_type="STUDENT" if order.student_id else "CUSTOMER",
            payer_id=order.student_id or order.customer_id,
            payer_name=order.customer_name,
            student_id=order.student_id,
            customer_id=order.customer_id,
            order_id=order.id,
            contract_id=None,
            total_amount=float(total_amount),
            received_amount=float(received_amount),
            outstanding_amount=float(outstanding_amount),
            status=_receivable_status(received_amount, outstanding_amount),
            owner_id=order.owner_id,
            source_snapshot=snapshot,
            payment_method=order.deal_pay_method,
            approval_instance_id=next_approval_instance_id,
            created_by=operator_id,
            updated_by=operator_id,
            remark=next_remark,
        )
    else:
        existing.payer_type = "STUDENT" if order.student_id else "CUSTOMER"
        existing.payer_id = order.student_id or order.customer_id
        existing.payer_name = order.customer_name
        existing.student_id = order.student_id
        existing.customer_id = order.customer_id
        existing.order_id = order.id
        existing.total_amount = float(total_amount)
        existing.received_amount = float(received_amount)
        existing.outstanding_amount = float(outstanding_amount)
        existing.status = _receivable_status(received_amount, outstanding_amount)
        existing.owner_id = order.owner_id
        existing.source_snapshot = snapshot
        existing.payment_method = order.deal_pay_method
        existing.approval_instance_id = existing.approval_instance_id or next_approval_instance_id
        existing.remark = existing.remark or next_remark
        existing.updated_by = operator_id
    db.add(existing)
    db.flush()
    return existing


def create_or_update_service_first_receivable(db: Session, order: COrder, operator: UnifiedUser | None) -> FinanceReceivable:
    """Create or update the receivable generated by a service-first C-end order."""
    return create_or_update_order_receivable(
        db,
        order,
        operator,
        trigger="SERVICE_FIRST_APPROVED",
        approval_instance_id=order.service_first_approval_instance_id,
        remark=order.service_first_reason,
    )


def activate_service_first_order(db: Session, order: COrder, operator: UnifiedUser | None) -> FinanceReceivable:
    """Activate a service-first order, bind/create student, and create receivable."""
    order.status = "EFFECTIVE_PENDING_PAYMENT" if _money(order.paid_amount) < _money(order.amount) else "PAID"
    order.unpaid_amount = max(_money(order.amount) - _money(order.paid_amount), 0)
    order.payment_status = "PAID" if order.unpaid_amount <= 0 else "PARTIAL" if _money(order.paid_amount) > 0 else "UNPAID"
    order.updated_by = operator.id if operator else (order.updated_by or order.created_by or 1)
    db.add(order)
    db.flush()
    ensure_c_order_effective_side_effects(db, order, operator, source="SERVICE_FIRST_APPROVED")
    return create_or_update_service_first_receivable(db, order, operator)


def sync_order_receivable_after_payment(db: Session, order: COrder, operator: UnifiedUser | None = None, fund_ledger: FinanceFundLedger | None = None) -> FinanceReceivable | None:
    """Synchronize an order receivable after payment changes."""
    receivable = (
        db.query(FinanceReceivable)
        .filter(FinanceReceivable.source_table == "c_orders", FinanceReceivable.source_id == order.id, FinanceReceivable.is_deleted.is_(False))
        .first()
    )
    if receivable is None:
        if not (
            order.service_first or (_to_decimal(order.paid_amount) > Decimal("0") and _to_decimal(order.unpaid_amount) > Decimal("0"))
        ):
            return None
        receivable = (
            create_or_update_service_first_receivable(db, order, operator)
            if order.service_first
            else create_or_update_order_receivable(db, order, operator, trigger="PARTIAL_PAYMENT_TAIL")
        )
    else:
        total_amount = _to_decimal(order.amount)
        received_amount = _to_decimal(order.paid_amount)
        outstanding_amount = max(total_amount - received_amount, Decimal("0"))
        receivable.total_amount = float(total_amount)
        receivable.received_amount = float(received_amount)
        receivable.outstanding_amount = float(outstanding_amount)
        receivable.status = _receivable_status(received_amount, outstanding_amount)
        receivable.last_received_at = _now_iso() if received_amount > Decimal("0") else receivable.last_received_at
        receivable.fund_ledger_id = fund_ledger.id if fund_ledger else receivable.fund_ledger_id
        receivable.updated_by = operator.id if operator else (order.updated_by or order.created_by or 1)
        db.add(receivable)
        db.flush()
    return receivable


def close_order_receivable_after_cancel(db: Session, order: COrder, operator: UnifiedUser | None, reason: str | None) -> FinanceReceivable | None:
    """Close an unpaid order receivable after the order is canceled."""
    receivable = (
        db.query(FinanceReceivable)
        .filter(FinanceReceivable.source_table == "c_orders", FinanceReceivable.source_id == order.id, FinanceReceivable.is_deleted.is_(False))
        .first()
    )
    if receivable is None or receivable.status == "SETTLED":
        return receivable
    close_reason = f"订单取消自动关闭应收：{_normalize_text(reason) or '-'}"
    receivable.outstanding_amount = 0
    receivable.status = "CLOSED"
    receivable.closed_at = _now_iso()
    receivable.close_reason = close_reason
    receivable.updated_by = operator.id if operator else (order.updated_by or order.created_by or 1)
    receivable.source_snapshot = {
        **(receivable.source_snapshot or {}),
        "closedByOrderCancel": True,
        "orderCancelReason": _normalize_text(reason),
        "orderCanceledAt": order.canceled_at.isoformat() if getattr(order, "canceled_at", None) else None,
    }
    db.add(receivable)
    db.flush()
    return receivable


def _serialize_fund_allocation(row: FinanceFundLedgerAllocation, ledger: FinanceFundLedger | None = None, operator_name: str | None = None) -> dict:
    """Serialize one fund ledger allocation row."""
    return {
        "id": row.id,
        "fundLedgerId": row.fund_ledger_id,
        "ledgerNo": ledger.ledger_no if ledger else None,
        "targetType": row.target_type,
        "targetId": row.target_id,
        "targetNo": row.target_no,
        "allocatedAmount": _to_float(row.allocated_amount),
        "allocatedAt": row.allocated_at.isoformat() if row.allocated_at else None,
        "allocatedBy": row.allocated_by,
        "allocatedByName": operator_name,
        "allocationSourceType": row.allocation_source_type,
        "allocationSourceId": row.allocation_source_id,
        "ledgerAmountSnapshot": _to_float(row.ledger_amount_snapshot),
        "ledgerUnsettledBefore": _to_float(row.ledger_unsettled_before),
        "ledgerUnsettledAfter": _to_float(row.ledger_unsettled_after),
        "targetOutstandingBefore": _to_float(row.target_outstanding_before),
        "targetOutstandingAfter": _to_float(row.target_outstanding_after),
        "sourceSnapshot": row.source_snapshot or {},
        "ownerId": row.owner_id,
        "remark": row.remark,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
    }


def _serialize_contract_channel_ledger(db: Session, row: FinanceFundLedger, related_contract: Contract | None = None) -> dict:
    """Serialize one fund ledger shown in a contract's channel payment records."""
    invoice_candidate = _direct_ledger_invoice_candidate(db, row)
    subject_display = _safe_invoice_subject_snapshot_from_ledger(db, row)
    return {
        "id": row.id,
        "fundLedgerId": row.id,
        "ledgerNo": row.ledger_no,
        "targetType": "CHANNEL",
        "targetId": row.channel_id,
        "targetNo": row.source_no,
        "allocatedAmount": _to_float(row.settled_amount),
        "allocatedAt": row.updated_at.isoformat() if row.updated_at else None,
        "ledgerAmount": _to_float(row.amount),
        "ledgerUnsettledAmount": _to_float(row.unsettled_amount),
        "invoiceAvailableAmount": invoice_candidate.get("availableAmount"),
        "accountName": row.account_name,
        "accountNoMasked": row.account_no_masked,
        "businessSubjectId": subject_display.get("invoiceSubjectId"),
        "businessSubjectName": subject_display.get("invoiceSubjectName"),
        "businessSubjectSnapshot": subject_display.get("subjectSnapshot") or {},
        "counterpartyName": row.counterparty_name,
        "payMethod": row.pay_method,
        "payMethodLabel": PAY_METHOD_LABELS.get(row.pay_method or "", row.pay_method),
        "transactionNo": row.transaction_no,
        "occurredAt": row.occurred_at.isoformat() if row.occurred_at else None,
        "sourceSnapshot": row.raw_payload or {},
        "ownerId": row.owner_id,
        "relatedContractId": related_contract.id if related_contract else None,
        "relatedContractNo": related_contract.contract_no if related_contract else None,
        "relatedContractName": related_contract.contract_name if related_contract else None,
        "remark": row.remark,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
    }


def _assert_related_visible(owner_id: int | None, created_by: int | None, visible_user_ids: set[int] | None, message: str = "当前数据无权限访问") -> None:
    """Raise if one related object is outside the current user's scope."""
    if visible_user_ids is None:
        return
    candidates = {candidate for candidate in [owner_id, created_by] if candidate is not None}
    if candidates.isdisjoint(visible_user_ids):
        raise AppError("AUTH-FORBIDDEN-003", message, 403)


def _parse_occurred_at(value: str) -> datetime:
    """Parse one frontend datetime string into timezone-aware datetime."""
    text = (value or "").strip()
    if not text:
        raise AppError("FINANCE-LEDGER-OCCURRED-001", "到账时间不能为空", 400)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError("FINANCE-LEDGER-OCCURRED-002", "到账时间格式不正确", 400) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _parse_datetime(value: str | None, field_name: str = "时间") -> datetime | None:
    """Parse one optional frontend datetime string."""
    if value is None:
        return None
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError("FINANCE-DATETIME-001", f"{field_name}格式不正确", 400) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _finance_fund_ledger_base_query(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    direction: str | None = None,
    biz_type: str | None = None,
    match_status: str | None = None,
    occurred_at_start: str | None = None,
    occurred_at_end: str | None = None,
):
    """Build the shared finance fund ledger query for list and statistics."""
    query = db.query(FinanceFundLedger).filter(FinanceFundLedger.is_deleted.is_(False))
    query = _apply_related_scope(
        query,
        FinanceFundLedger.owner_id,
        FinanceFundLedger.created_by,
        _get_scope_user_ids(db, current_user, "finance:fund-ledger:view")[1],
    )
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                FinanceFundLedger.ledger_no.ilike(pattern),
                FinanceFundLedger.source_no.ilike(pattern),
                FinanceFundLedger.counterparty_name.ilike(pattern),
                FinanceFundLedger.transaction_no.ilike(pattern),
            )
        )
    if direction:
        query = query.filter(FinanceFundLedger.direction == direction)
    if biz_type:
        query = query.filter(FinanceFundLedger.biz_type == biz_type)
    if match_status:
        query = query.filter(FinanceFundLedger.match_status == match_status)
    start_at = _parse_datetime(occurred_at_start, "交易开始时间")
    end_at = _parse_datetime(occurred_at_end, "交易结束时间")
    if start_at:
        query = query.filter(FinanceFundLedger.occurred_at >= start_at)
    if end_at:
        query = query.filter(FinanceFundLedger.occurred_at <= end_at)
    return query


def _finance_fund_ledger_stats(db: Session, query) -> dict[str, float]:
    """Calculate fund ledger statistics for the current filtered scope."""
    ledger_scope = query.with_entities(FinanceFundLedger.id.label("id")).subquery()
    scoped_query = db.query(FinanceFundLedger).join(ledger_scope, FinanceFundLedger.id == ledger_scope.c.id)
    total_amount, total_income, total_expense = scoped_query.with_entities(
        func.coalesce(func.sum(FinanceFundLedger.amount), 0),
        func.coalesce(func.sum(case((FinanceFundLedger.direction == "INCOME", FinanceFundLedger.amount), else_=0)), 0),
        func.coalesce(func.sum(case((FinanceFundLedger.direction == "EXPENSE", FinanceFundLedger.amount), else_=0)), 0),
    ).one()
    direct_order_has_exam = exists().where(
        and_(
            EducationExamScore.order_id == FinanceFundLedger.order_id,
            EducationExamScore.order_id.isnot(None),
        )
    )
    ledger_has_order_allocation = exists().where(
        and_(
            FinanceFundLedgerAllocation.fund_ledger_id == FinanceFundLedger.id,
            FinanceFundLedgerAllocation.target_type == "C_ORDER",
            FinanceFundLedgerAllocation.is_deleted.is_(False),
        )
    )
    direct_confirmed_income = (
        scoped_query.filter(
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedger.order_id.isnot(None),
            direct_order_has_exam,
            ~ledger_has_order_allocation,
        )
        .with_entities(func.coalesce(func.sum(FinanceFundLedger.amount), 0))
        .scalar()
    )
    allocation_order_has_exam = exists().where(
        and_(
            EducationExamScore.order_id == FinanceFundLedgerAllocation.target_id,
            EducationExamScore.order_id.isnot(None),
        )
    )
    allocation_confirmed_income = (
        db.query(func.coalesce(func.sum(FinanceFundLedgerAllocation.allocated_amount), 0))
        .select_from(FinanceFundLedgerAllocation)
        .join(FinanceFundLedger, FinanceFundLedger.id == FinanceFundLedgerAllocation.fund_ledger_id)
        .join(ledger_scope, FinanceFundLedger.id == ledger_scope.c.id)
        .filter(
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedgerAllocation.target_type == "C_ORDER",
            FinanceFundLedgerAllocation.is_deleted.is_(False),
            allocation_order_has_exam,
        )
        .scalar()
    )
    return {
        "totalAmount": _to_float(total_amount),
        "totalIncome": _to_float(total_income),
        "totalExpense": _to_float(total_expense),
        "confirmedIncome": _to_float(_to_decimal(direct_confirmed_income) + _to_decimal(allocation_confirmed_income)),
    }


def _receipt_account_or_404(db: Session, receipt_account_id: int) -> SystemReceiptAccount:
    """Fetch one active receipt account or raise."""
    account = (
        db.query(SystemReceiptAccount)
        .filter(SystemReceiptAccount.id == receipt_account_id, SystemReceiptAccount.is_deleted.is_(False), SystemReceiptAccount.status == "ACTIVE")
        .first()
    )
    if account is None:
        raise AppError("FINANCE-LEDGER-RECEIPT-ACCOUNT-001", "请选择启用中的到账账户", 400)
    return account


def _receipt_account_identity(account: SystemReceiptAccount) -> tuple[str | None, str | None]:
    """Return normalized ledger account identity for one receipt account."""
    return account.account_name, account.account_no_masked or _mask_account_no(account.account_no)


def _receipt_account_snapshot(account: SystemReceiptAccount) -> dict[str, Any]:
    """Build a stable receipt-account snapshot for payment-related order fields."""
    return {
        "id": account.id,
        "accountName": account.account_name,
        "bankName": account.bank_name,
        "accountNoMasked": account.account_no_masked or _mask_account_no(account.account_no),
        "accountType": account.account_type,
        "businessSubjectId": account.business_subject_id,
        "businessSubjectName": account.business_subject_name,
        "businessSubjectSnapshot": account.business_subject_snapshot,
    }


def _business_subject_snapshot(subject: SystemInvoiceSubject | None) -> dict[str, Any] | None:
    """Build a stable business-subject snapshot for payment-related order fields."""
    if subject is None:
        return None
    return {
        "id": subject.id,
        "subjectCode": subject.subject_code,
        "subjectName": subject.subject_name,
        "shortName": subject.short_name,
        "sellerTaxNo": subject.seller_tax_no,
        "defaultTaxRate": float(subject.default_tax_rate or 0),
        "goodsCode": subject.goods_code,
        "normalInvoiceTypeCode": subject.normal_invoice_type_code,
        "specialInvoiceTypeCode": subject.special_invoice_type_code,
        "sellerAddress": subject.seller_address,
        "sellerPhone": subject.seller_phone,
        "sellerBankName": subject.seller_bank_name,
        "sellerBankAccount": subject.seller_bank_account,
    }


def _normalize_receipt_account_type(account_type: str | None) -> str | None:
    """Normalize legacy receipt account types to the configured payment type."""
    if not account_type:
        return None
    normalized = account_type.strip().upper()
    return "BANK_TRANSFER" if normalized == "BANK" else normalized


def _receipt_accounts_for_subject(
    db: Session,
    account: SystemReceiptAccount,
    *,
    account_type: str | None = None,
) -> list[SystemReceiptAccount]:
    """Return active receipt accounts under the same business subject."""
    normalized_account_type = _normalize_receipt_account_type(account_type)
    if account.business_subject_id is None:
        rows = [account]
        if normalized_account_type is not None:
            rows = [row for row in rows if _normalize_receipt_account_type(row.account_type) == normalized_account_type]
        return rows
    query = (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.business_subject_id == account.business_subject_id,
            SystemReceiptAccount.is_deleted.is_(False),
            SystemReceiptAccount.status == "ACTIVE",
        )
    )
    if normalized_account_type is not None:
        if normalized_account_type == "BANK_TRANSFER":
            query = query.filter(SystemReceiptAccount.account_type.in_(["BANK_TRANSFER", "BANK"]))
        else:
            query = query.filter(SystemReceiptAccount.account_type == normalized_account_type)
    return query.all()


def _ledger_account_matches_receipt_subject(db: Session, ledger: FinanceFundLedger, account: SystemReceiptAccount) -> bool:
    """Return whether one ledger belongs to the business subject of the receipt account."""
    if account.business_subject_id is not None:
        raw_payload = ledger.raw_payload if isinstance(ledger.raw_payload, dict) else {}
        raw_subject_id = raw_payload.get("businessSubjectId") or raw_payload.get("business_subject_id")
        if raw_subject_id is not None:
            try:
                raw_account_type = _normalize_receipt_account_type(raw_payload.get("accountType") or raw_payload.get("account_type"))
                expected_account_type = _normalize_receipt_account_type(account.account_type)
                if int(raw_subject_id) == int(account.business_subject_id) and (
                    raw_account_type is None or raw_account_type == expected_account_type
                ):
                    return True
            except (TypeError, ValueError):
                pass
    for subject_account in _receipt_accounts_for_subject(db, account):
        account_name, account_no_masked = _receipt_account_identity(subject_account)
        if account_name and ledger.account_name != account_name:
            continue
        if account_no_masked and ledger.account_no_masked != account_no_masked:
            continue
        return True
    return False


def _receipt_account_from_ledger(db: Session, ledger: FinanceFundLedger) -> SystemReceiptAccount | None:
    """Resolve the active receipt account represented by one fund ledger."""
    raw_payload = ledger.raw_payload if isinstance(ledger.raw_payload, dict) else {}
    raw_account_id = raw_payload.get("receiptAccountId") or raw_payload.get("receipt_account_id")
    if raw_account_id is not None:
        try:
            account = (
                db.query(SystemReceiptAccount)
                .filter(
                    SystemReceiptAccount.id == int(raw_account_id),
                    SystemReceiptAccount.is_deleted.is_(False),
                    SystemReceiptAccount.status == "ACTIVE",
                )
                .first()
            )
            if account is not None:
                return account
        except (TypeError, ValueError):
            pass
    account_name = _normalize_text(ledger.account_name)
    account_no_masked = _normalize_text(ledger.account_no_masked)
    if not account_name and not account_no_masked:
        return None
    query = db.query(SystemReceiptAccount).filter(
        SystemReceiptAccount.is_deleted.is_(False),
        SystemReceiptAccount.status == "ACTIVE",
    )
    if account_name:
        query = query.filter(SystemReceiptAccount.account_name == account_name)
    if account_no_masked:
        query = query.filter(SystemReceiptAccount.account_no_masked == account_no_masked)
    return query.order_by(SystemReceiptAccount.is_default.desc(), SystemReceiptAccount.id.desc()).first()


def _sync_order_bank_transfer_fields_from_ledger(db: Session, order: COrder, ledger: FinanceFundLedger) -> None:
    """Backfill order payment method and receipt subject fields from a matched fund ledger."""
    account = _receipt_account_from_ledger(db, ledger)
    order.deal_pay_method = "BANK_TRANSFER"
    if account is not None:
        order.receipt_account_id = account.id
        order.receipt_account_snapshot = _receipt_account_snapshot(account)
        if account.business_subject_id is not None:
            subject = (
                db.query(SystemInvoiceSubject)
                .filter(
                    SystemInvoiceSubject.id == account.business_subject_id,
                    SystemInvoiceSubject.is_deleted.is_(False),
                )
                .first()
            )
            order.payment_business_subject_id = account.business_subject_id
            order.payment_business_subject_name = account.business_subject_name or (subject.subject_name if subject else None)
            order.payment_business_subject_snapshot = account.business_subject_snapshot or _business_subject_snapshot(subject)
    elif isinstance(ledger.raw_payload, dict):
        subject_id = ledger.raw_payload.get("businessSubjectId") or ledger.raw_payload.get("business_subject_id")
        try:
            subject_id_int = int(subject_id) if subject_id is not None else None
        except (TypeError, ValueError):
            subject_id_int = None
        if subject_id_int is not None:
            subject = (
                db.query(SystemInvoiceSubject)
                .filter(SystemInvoiceSubject.id == subject_id_int, SystemInvoiceSubject.is_deleted.is_(False))
                .first()
            )
            order.payment_business_subject_id = subject_id_int
            order.payment_business_subject_name = subject.subject_name if subject else order.payment_business_subject_name
            order.payment_business_subject_snapshot = _business_subject_snapshot(subject) or order.payment_business_subject_snapshot


def _order_receipt_account_or_none(db: Session, order: COrder) -> SystemReceiptAccount | None:
    """Resolve the active receipt account configured for one order."""
    if not order.receipt_account_id:
        return None
    return _receipt_account_or_404(db, order.receipt_account_id)


def _apply_receipt_subject_filter(query, db: Session, account: SystemReceiptAccount):
    """Filter ledgers to the receipt account's business subject instead of one account only."""
    return _apply_business_subject_filter(
        query,
        db,
        account.business_subject_id,
        fallback_account=account,
        account_type=account.account_type,
    )


def _apply_business_subject_filter(
    query,
    db: Session,
    business_subject_id: int | None,
    *,
    fallback_account: SystemReceiptAccount | None = None,
    account_type: str | None = None,
):
    """Filter ledgers to one business subject using subject metadata and receipt accounts."""
    account_filters = []
    normalized_account_type = _normalize_receipt_account_type(account_type)
    if business_subject_id is not None:
        subject_account_query = db.query(SystemReceiptAccount).filter(
            SystemReceiptAccount.business_subject_id == business_subject_id,
            SystemReceiptAccount.is_deleted.is_(False),
            SystemReceiptAccount.status == "ACTIVE",
        )
        if normalized_account_type == "BANK_TRANSFER":
            subject_account_query = subject_account_query.filter(SystemReceiptAccount.account_type.in_(["BANK_TRANSFER", "BANK"]))
        elif normalized_account_type is not None:
            subject_account_query = subject_account_query.filter(SystemReceiptAccount.account_type == normalized_account_type)
        subject_accounts = subject_account_query.all()
    elif fallback_account is not None:
        subject_accounts = _receipt_accounts_for_subject(db, fallback_account, account_type=normalized_account_type)
    else:
        subject_accounts = []
    for subject_account in subject_accounts:
        account_name, account_no_masked = _receipt_account_identity(subject_account)
        conditions = []
        if account_name:
            conditions.append(FinanceFundLedger.account_name == account_name)
        if account_no_masked:
            conditions.append(FinanceFundLedger.account_no_masked == account_no_masked)
        if conditions:
            account_filters.append(and_(*conditions))
    raw_filters = []
    if business_subject_id is not None:
        subject_conditions = [
            FinanceFundLedger.raw_payload["businessSubjectId"].as_string() == str(business_subject_id),
            FinanceFundLedger.raw_payload["business_subject_id"].as_string() == str(business_subject_id),
        ]
        if normalized_account_type is not None:
            subject_conditions = [
                and_(
                    condition,
                    or_(
                        FinanceFundLedger.raw_payload["accountType"].as_string() == normalized_account_type,
                        FinanceFundLedger.raw_payload["account_type"].as_string() == normalized_account_type,
                    ),
                )
                for condition in subject_conditions
            ]
        raw_filters.extend(
            subject_conditions
        )
    filters = [*account_filters, *raw_filters]
    if not filters:
        return query
    return query.filter(or_(*filters))


def create_income_fund_ledger(
    db: Session,
    current_user: UnifiedUser,
    *,
    receipt_account_id: int,
    channel_id: int | None = None,
    amount: float,
    occurred_at: str,
    counterparty_name: str | None = None,
    transaction_no: str | None = None,
    source_no: str | None = None,
    remark: str | None = None,
) -> dict:
    """Create one manually entered income fund ledger."""
    account = _receipt_account_or_404(db, receipt_account_id)
    channel = None
    if channel_id is not None:
        channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == channel_id, SystemOrderChannel.is_deleted.is_(False)).first()
        if channel is None:
            raise AppError("FINANCE-LEDGER-CHANNEL-001", "关联渠道不存在", 404)
    amount_decimal = _to_decimal(amount)
    if amount_decimal <= Decimal("0"):
        raise AppError("FINANCE-LEDGER-AMOUNT-001", "流水金额必须大于0", 400)
    account_type = _normalize_receipt_account_type(account.account_type) or "BANK_TRANSFER"
    ledger = FinanceFundLedger(
        ledger_no=_generate_biz_no(db, FinanceFundLedger, "ledger_no", "FL"),
        direction="INCOME",
        amount=float(amount_decimal),
        occurred_at=_parse_occurred_at(occurred_at),
        biz_type="MANUAL_INCOME",
        source_table="manual_income",
        source_no=_normalize_text(source_no),
        counterparty_name=_normalize_text(counterparty_name),
        enterprise_id=channel.source_id if channel and channel.source_type == "B_CONTRACT" else None,
        channel_id=channel.id if channel else None,
        pay_method=account_type,
        pay_channel=account_type,
        account_name=account.account_name,
        account_no_masked=account.account_no_masked or _mask_account_no(account.account_no),
        transaction_no=_normalize_text(transaction_no),
        match_status="UNMATCHED",
        confirm_status="CONFIRMED",
        settled_amount=0,
        unsettled_amount=float(amount_decimal),
        raw_payload={
            "receiptAccountId": account.id,
            "accountType": account_type,
            "bankName": account.bank_name,
            "businessSubjectId": account.business_subject_id,
            "businessSubjectName": account.business_subject_name,
            "channelId": channel.id if channel else None,
            "channelName": channel.channel_name if channel else None,
        },
        owner_id=current_user.id,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(remark),
    )
    db.add(ledger)
    db.flush()
    set_audit_target("finance_fund_ledger", ledger.id, ledger.ledger_no)
    set_audit_content(f"添加收款流水【{ledger.ledger_no}】，金额 {float(amount_decimal):.2f} 元")
    set_audit_diff(
        {
            "ledgerNo": ledger.ledger_no,
            "receiptAccountId": account.id,
            "channelId": channel.id if channel else None,
            "channelName": channel.channel_name if channel else None,
            "amount": float(amount_decimal),
            "counterpartyName": ledger.counterparty_name,
            "transactionNo": ledger.transaction_no,
        }
    )
    db.commit()
    db.refresh(ledger)
    return _serialize_fund_ledger(db, ledger, current_user.real_name)


def _matchable_fund_ledgers_query(
    db: Session,
    current_user: UnifiedUser,
    *,
    receipt_account_id: int | None = None,
    business_subject_id: int | None = None,
    account_type: str | None = None,
    channel_id: int | None = None,
    keyword: str | None = None,
    ledger_no: str | None = None,
):
    """Build a scoped query for income ledgers that still have available amount."""
    query = db.query(FinanceFundLedger).filter(
        FinanceFundLedger.is_deleted.is_(False),
        FinanceFundLedger.direction == "INCOME",
        FinanceFundLedger.confirm_status != "VOIDED",
        FinanceFundLedger.match_status.in_(["UNMATCHED", "PARTIAL_MATCHED"]),
        FinanceFundLedger.unsettled_amount > 0,
    )
    query = _apply_related_scope(
        query,
        FinanceFundLedger.owner_id,
        FinanceFundLedger.created_by,
        _get_scope_user_ids(db, current_user, "finance:fund-ledger:view")[1],
    )
    if receipt_account_id is not None:
        account = _receipt_account_or_404(db, receipt_account_id)
        query = _apply_receipt_subject_filter(query, db, account)
    elif business_subject_id is not None:
        query = _apply_business_subject_filter(query, db, business_subject_id, account_type=account_type)
    if channel_id is not None:
        query = query.filter(or_(FinanceFundLedger.channel_id.is_(None), FinanceFundLedger.channel_id == channel_id))
    if ledger_no:
        query = query.filter(FinanceFundLedger.ledger_no == ledger_no.strip())
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                FinanceFundLedger.ledger_no.ilike(pattern),
                FinanceFundLedger.source_no.ilike(pattern),
                FinanceFundLedger.counterparty_name.ilike(pattern),
                FinanceFundLedger.transaction_no.ilike(pattern),
            )
        )
    return query


def list_matchable_fund_ledgers(
    db: Session,
    current_user: UnifiedUser,
    *,
    receipt_account_id: int | None = None,
    business_subject_id: int | None = None,
    account_type: str | None = None,
    channel_id: int | None = None,
    keyword: str | None = None,
    ledger_no: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List income fund ledgers that can still be allocated."""
    query = _matchable_fund_ledgers_query(
        db,
        current_user,
        receipt_account_id=receipt_account_id,
        business_subject_id=business_subject_id,
        account_type=account_type,
        channel_id=channel_id,
        keyword=keyword,
        ledger_no=ledger_no,
    )
    total = query.count()
    rows = query.order_by(FinanceFundLedger.occurred_at.desc().nullslast(), FinanceFundLedger.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [_serialize_fund_ledger(db, row, user_map.get(row.owner_id, {}).get("name")) for row in rows], total


def list_channel_matchable_fund_ledgers(
    db: Session,
    current_user: UnifiedUser,
    *,
    channel_id: int,
    keyword: str | None = None,
    ledger_no: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List matchable income ledgers available for one channel."""
    _ = channel_id
    query = _matchable_fund_ledgers_query(db, current_user, keyword=keyword, ledger_no=ledger_no)
    total = query.count()
    rows = query.order_by(FinanceFundLedger.occurred_at.desc().nullslast(), FinanceFundLedger.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [_serialize_fund_ledger(db, row, user_map.get(row.owner_id, {}).get("name")) for row in rows], total


def _get_target_for_allocation(db: Session, target_type: str, target_id: int):
    """Return target object, target number, owner and outstanding amount for allocation."""
    normalized = target_type.strip().upper()
    if normalized == "C_ORDER":
        order = db.query(COrder).filter(COrder.id == target_id, COrder.is_deleted.is_(False)).first()
        if order is None:
            raise AppError("FINANCE-ALLOC-TARGET-001", "订单不存在", 404)
        outstanding = max(_to_decimal(order.amount) - _to_decimal(order.paid_amount), Decimal("0"))
        return normalized, order, order.order_no, order.owner_id, order.created_by, outstanding
    if normalized == "FINANCE_RECEIVABLE":
        receivable = db.query(FinanceReceivable).filter(FinanceReceivable.id == target_id, FinanceReceivable.is_deleted.is_(False)).first()
        if receivable is None:
            raise AppError("FINANCE-ALLOC-TARGET-002", "应收账款不存在", 404)
        return normalized, receivable, receivable.receivable_no, receivable.owner_id, receivable.created_by, _to_decimal(receivable.outstanding_amount)
    if normalized == "CHANNEL":
        channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == target_id, SystemOrderChannel.is_deleted.is_(False)).first()
        if channel is None:
            raise AppError("FINANCE-ALLOC-TARGET-003", "渠道不存在", 404)
        return normalized, channel, channel.channel_code, channel.created_by, channel.created_by, Decimal("999999999999.99")
    raise AppError("FINANCE-ALLOC-TARGET-004", "流水关联对象类型不支持", 400)


def _sync_target_after_allocation(db: Session, target_type: str, target: object, amount: Decimal, ledger: FinanceFundLedger, operator: UnifiedUser) -> None:
    """Apply allocated amount to target object's payment fields."""
    now = _now_iso()
    if target_type == "C_ORDER":
        order = target
        order.paid_amount = float(_to_decimal(order.paid_amount) + amount)
        order.unpaid_amount = float(max(_to_decimal(order.amount) - _to_decimal(order.paid_amount), Decimal("0")))
        order.payment_status = "PAID" if _to_decimal(order.unpaid_amount) <= Decimal("0") else "PARTIAL"
        order.status = "PAID" if order.payment_status == "PAID" else "EFFECTIVE_PENDING_PAYMENT" if order.service_first else "PARTIAL_PAID" if _to_decimal(order.paid_amount) > Decimal("0") else "PENDING_PAY"
        sync_c_order_low_price_effect_status(db, order)
        order.paid_at = now.isoformat()
        if order.payment_status == "PAID":
            ensure_c_order_effective_side_effects(db, order, operator, source="FUND_LEDGER_ALLOCATION")
        order.updated_by = operator.id
        db.add(order)
        sync_order_receivable_after_payment(db, order, fund_ledger=ledger)
    elif target_type == "FINANCE_RECEIVABLE":
        receivable = target
        receivable.received_amount = float(_to_decimal(receivable.received_amount) + amount)
        receivable.outstanding_amount = float(max(_to_decimal(receivable.total_amount) - _to_decimal(receivable.received_amount), Decimal("0")))
        receivable.status = _receivable_status(receivable.received_amount, receivable.outstanding_amount)
        receivable.last_received_at = now
        receivable.fund_ledger_id = ledger.id
        receivable.updated_by = operator.id
        db.add(receivable)
        if receivable.order_id:
            order = db.query(COrder).filter(COrder.id == receivable.order_id, COrder.is_deleted.is_(False)).first()
            if order is not None:
                _sync_order_bank_transfer_fields_from_ledger(db, order, ledger)
                _sync_target_after_allocation(db, "C_ORDER", order, amount, ledger, operator)


def allocate_fund_ledger(
    db: Session,
    ledger_id: int,
    *,
    target_type: str,
    target_id: int,
    allocated_amount: float,
    current_user: UnifiedUser,
    remark: str | None = None,
    allocation_source_type: str = "DIRECT",
    allocation_source_id: int | None = None,
    commit: bool = True,
) -> FinanceFundLedgerAllocation:
    """Allocate part of one fund ledger to a business target."""
    ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        raise AppError("FINANCE-LEDGER-NOT_FOUND-001", "资金流水不存在", 404)
    visible_user_ids = _get_scope_user_ids(db, current_user, "finance:fund-ledger:view")[1]
    _assert_related_visible(ledger.owner_id, ledger.created_by, visible_user_ids, "当前流水无权限访问")
    if ledger.direction != "INCOME" or ledger.confirm_status == "VOIDED":
        raise AppError("FINANCE-ALLOC-LEDGER-001", "请选择有效的收入流水", 400)
    amount = _to_decimal(allocated_amount)
    if amount <= Decimal("0"):
        raise AppError("FINANCE-ALLOC-AMOUNT-001", "分配金额必须大于0", 400)
    if amount > _to_decimal(ledger.unsettled_amount):
        raise AppError("FINANCE-ALLOC-AMOUNT-002", "流水剩余可匹配金额不足以覆盖本次成交金额", 400)

    normalized_target_type, target, target_no, owner_id, created_by, target_outstanding = _get_target_for_allocation(db, target_type, target_id)
    if amount > target_outstanding:
        raise AppError("FINANCE-ALLOC-AMOUNT-003", "分配金额不能超过目标对象未收金额", 400)
    if normalized_target_type == "FINANCE_RECEIVABLE":
        _assert_related_visible(owner_id, created_by, _get_scope_user_ids(db, current_user, "finance:receivable:view")[1])

    ledger_unsettled_before = _to_decimal(ledger.unsettled_amount)
    target_outstanding_before = target_outstanding
    ledger.settled_amount = float(_to_decimal(ledger.settled_amount) + amount)
    ledger.unsettled_amount = float(max(_to_decimal(ledger.amount) - _to_decimal(ledger.settled_amount), Decimal("0")))
    ledger.match_status = "MATCHED" if _to_decimal(ledger.unsettled_amount) <= Decimal("0") else "PARTIAL_MATCHED"
    ledger.updated_by = current_user.id
    db.add(ledger)
    _sync_target_after_allocation(db, normalized_target_type, target, amount, ledger, current_user)
    allocation = FinanceFundLedgerAllocation(
        fund_ledger_id=ledger.id,
        target_type=normalized_target_type,
        target_id=target_id,
        target_no=target_no,
        allocated_amount=float(amount),
        allocated_at=_now_iso(),
        allocated_by=current_user.id,
        allocation_source_type=allocation_source_type,
        allocation_source_id=allocation_source_id,
        ledger_amount_snapshot=float(_to_decimal(ledger.amount)),
        ledger_unsettled_before=float(ledger_unsettled_before),
        ledger_unsettled_after=float(_to_decimal(ledger.unsettled_amount)),
        target_outstanding_before=float(target_outstanding_before),
        target_outstanding_after=float(max(target_outstanding_before - amount, Decimal("0"))),
        source_snapshot={"ledgerNo": ledger.ledger_no, "targetNo": target_no},
        owner_id=owner_id,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(remark),
    )
    db.add(allocation)
    db.flush()
    set_audit_target("finance_fund_ledger", ledger.id, ledger.ledger_no)
    set_audit_content(f"分配资金流水【{ledger.ledger_no}】到【{target_no}】，金额 {float(amount):.2f} 元")
    set_audit_diff(
        {
            "ledgerNo": ledger.ledger_no,
            "targetType": normalized_target_type,
            "targetNo": target_no,
            "allocatedAmount": float(amount),
            "ledgerUnsettledBefore": float(ledger_unsettled_before),
            "ledgerUnsettledAfter": float(_to_decimal(ledger.unsettled_amount)),
        }
    )
    if commit:
        db.commit()
        db.refresh(allocation)
    return allocation


def _contract_channel_id(db: Session, contract_id: int) -> int | None:
    """Return the channel id generated by one B-end contract."""
    contract = db.query(Contract).filter(Contract.id == contract_id, Contract.is_deleted.is_(False)).first()
    if contract is not None and contract.entity_id:
        channel_id = (
            db.query(SystemOrderChannel.id)
            .filter(
                SystemOrderChannel.entity_id == contract.entity_id,
                SystemOrderChannel.is_deleted.is_(False),
            )
            .scalar()
        )
        if channel_id is not None:
            return channel_id
    return (
        db.query(SystemOrderChannel.id)
        .filter(
            SystemOrderChannel.source_type == "B_CONTRACT",
            SystemOrderChannel.source_id == contract_id,
            SystemOrderChannel.is_deleted.is_(False),
        )
        .scalar()
    )


def allocate_order_bank_transfer_ledger(
    db: Session,
    order: COrder,
    channel: SystemOrderChannel | None,
    *,
    fund_ledger_id: int,
    allocated_amount: float,
    current_user: UnifiedUser,
    remark: str | None = None,
    commit: bool = True,
) -> FinanceFundLedgerAllocation:
    """Allocate one bank-transfer ledger to an order and bind the ledger to its channel."""
    ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        raise AppError("FINANCE-LEDGER-NOT_FOUND-001", "资金流水不存在", 404)
    account = _order_receipt_account_or_none(db, order)
    if account is not None and not _ledger_account_matches_receipt_subject(db, ledger, account):
        raise AppError("FINANCE-ALLOC-LEDGER-ACCOUNT-001", "请选择当前收款主体下的收款流水", 400)
    allocation = allocate_fund_ledger(
        db,
        fund_ledger_id,
        target_type="C_ORDER",
        target_id=order.id,
        allocated_amount=allocated_amount,
        current_user=current_user,
        remark=remark,
        allocation_source_type="C_ORDER_CONFIRM",
        commit=False,
    )
    if channel is not None and ledger.channel_id is None:
        ledger.channel_id = channel.id
        ledger.updated_by = current_user.id
        db.add(ledger)
    if commit:
        db.commit()
        db.refresh(allocation)
    return allocation


def link_c_order_fund_ledger(
    db: Session,
    order_id: int,
    *,
    fund_ledger_id: int | None,
    current_user: UnifiedUser,
    remark: str | None = None,
) -> dict[str, Any]:
    """Directly associate one income ledger with one C-end order."""
    order = (
        _filter_operation_scoped_orders(db, current_user, "crm:c-deal:fund-ledger-apply")
        .filter(COrder.id == order_id)
        .first()
    )
    if order is None:
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-404", "订单不存在", 404)
    if order.deal_pay_method not in LEDGER_DEAL_PAY_METHODS:
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-001", "只有扫码支付和对公转账订单可以关联流水", 400)
    if order.payment_status != "UNPAID":
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-009", "只有未支付订单可以关联流水", 400)
    if fund_ledger_id is None:
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-002", "请选择收款流水", 400)
    ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-003", "选择的收款流水不存在", 404)
    account = _order_receipt_account_or_none(db, order)
    if account is not None and not _ledger_account_matches_receipt_subject(db, ledger, account):
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-004", "请选择当前收款主体下的收款流水", 400)
    channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == order.channel_id, SystemOrderChannel.is_deleted.is_(False)).first() if order.channel_id else None
    if _to_decimal(ledger.unsettled_amount) <= Decimal("0"):
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-007", "流水剩余可匹配金额不足", 400)
    match_amount = _to_decimal(c_order_fund_ledger_match_amount(order))
    if _to_decimal(ledger.unsettled_amount) < match_amount:
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-008", "流水剩余可匹配金额不足以覆盖本次匹配金额", 400)
    order.fund_ledger_id = ledger.id
    order.fund_ledger_snapshot = {
        "id": ledger.id,
        "ledgerNo": ledger.ledger_no,
        "amount": _money(ledger.amount),
        "unsettledAmount": _money(ledger.unsettled_amount),
        "counterpartyName": ledger.counterparty_name,
        "accountName": ledger.account_name,
        "accountNoMasked": ledger.account_no_masked,
        "transactionNo": ledger.transaction_no,
        "occurredAt": ledger.occurred_at.isoformat() if ledger.occurred_at else None,
    }
    order.fund_ledger_approval_status = "APPROVED"
    db.add(order)
    allocation = allocate_order_bank_transfer_ledger(
        db,
        order,
        channel,
        fund_ledger_id=ledger.id,
        allocated_amount=match_amount,
        current_user=current_user,
        remark=_normalize_text(remark),
        commit=False,
    )
    set_audit_target("c_order", order.id, order.order_no)
    set_audit_content(f"关联订单【{order.order_no}】收款流水【{ledger.ledger_no}】，金额 {float(match_amount):.2f} 元")
    set_audit_diff(
        {
            "orderNo": order.order_no,
            "fundLedgerId": ledger.id,
            "fundLedgerNo": ledger.ledger_no,
            "allocatedAmount": float(match_amount),
            "remark": _normalize_text(remark),
        }
    )
    _sync_order_invoice_status(db, order.id, current_user.id)
    db.commit()
    db.refresh(order)
    return {
        "order": order,
        "fundLedgerId": ledger.id,
        "allocationId": allocation.id,
    }


def batch_link_c_order_fund_ledger(
    db: Session,
    order_ids: list[int],
    *,
    fund_ledger_id: int,
    current_user: UnifiedUser,
    remark: str | None = None,
) -> dict[str, Any]:
    """Directly associate one income ledger with multiple C-end orders."""
    normalized_order_ids = list(dict.fromkeys(int(order_id) for order_id in order_ids))
    if not normalized_order_ids:
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-BATCH-001", "请选择要关联流水的订单", 400)
    orders = (
        _filter_operation_scoped_orders(db, current_user, "crm:c-deal:fund-ledger-apply")
        .filter(COrder.id.in_(normalized_order_ids))
        .all()
    )
    order_map = {order.id: order for order in orders}
    if len(order_map) != len(normalized_order_ids):
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-BATCH-002", "存在不可访问或不存在的订单", 404)
    ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-BATCH-003", "选择的收款流水不存在", 404)
    total_amount = Decimal("0")
    results = []
    channels_by_order: dict[int, SystemOrderChannel | None] = {}
    for order_id in normalized_order_ids:
        order = order_map[order_id]
        if order.deal_pay_method not in LEDGER_DEAL_PAY_METHODS:
            raise AppError("FINANCE-C-ORDER-FUND-LEDGER-BATCH-004", f"订单【{order.order_no}】不是扫码支付或对公转账订单", 400)
        if order.payment_status != "UNPAID":
            raise AppError("FINANCE-C-ORDER-FUND-LEDGER-BATCH-009", f"订单【{order.order_no}】不是未支付订单", 400)
        channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == order.channel_id, SystemOrderChannel.is_deleted.is_(False)).first() if order.channel_id else None
        channels_by_order[order.id] = channel
        account = _order_receipt_account_or_none(db, order)
        if account is not None and not _ledger_account_matches_receipt_subject(db, ledger, account):
            raise AppError("FINANCE-C-ORDER-FUND-LEDGER-BATCH-005", f"订单【{order.order_no}】请选择当前收款主体下的收款流水", 400)
        total_amount += _to_decimal(c_order_fund_ledger_match_amount(order))
    if _to_decimal(ledger.unsettled_amount) < total_amount:
        raise AppError("FINANCE-C-ORDER-FUND-LEDGER-BATCH-008", "流水剩余可匹配金额不足以覆盖所选订单金额", 400)
    for order_id in normalized_order_ids:
        order = order_map[order_id]
        order.fund_ledger_id = ledger.id
        order.fund_ledger_snapshot = {
            "id": ledger.id,
            "ledgerNo": ledger.ledger_no,
            "amount": _money(ledger.amount),
            "unsettledAmount": _money(ledger.unsettled_amount),
            "counterpartyName": ledger.counterparty_name,
            "accountName": ledger.account_name,
            "accountNoMasked": ledger.account_no_masked,
            "transactionNo": ledger.transaction_no,
            "occurredAt": ledger.occurred_at.isoformat() if ledger.occurred_at else None,
        }
        order.fund_ledger_approval_status = "APPROVED"
        db.add(order)
        match_amount = _to_decimal(c_order_fund_ledger_match_amount(order))
        allocation = allocate_order_bank_transfer_ledger(
            db,
            order,
            channels_by_order.get(order.id),
            fund_ledger_id=ledger.id,
            allocated_amount=match_amount,
            current_user=current_user,
            remark=_normalize_text(remark),
            commit=False,
        )
        results.append({
            "orderId": order.id,
            "orderNo": order.order_no,
            "fundLedgerId": ledger.id,
            "allocationId": allocation.id,
            "allocatedAmount": float(match_amount),
        })
    set_audit_target("c_order", None, f"批量关联订单流水{len(results)}单")
    set_audit_content(f"批量关联订单流水【{ledger.ledger_no}】，订单 {len(results)} 单，金额 {float(total_amount):.2f} 元")
    set_audit_diff(
        {
            "fundLedgerId": ledger.id,
            "ledgerNo": ledger.ledger_no,
            "orderNos": [item["orderNo"] for item in results],
            "totalAmount": float(total_amount),
            "remark": _normalize_text(remark),
        }
    )
    for order_id in normalized_order_ids:
        _sync_order_invoice_status(db, order_id, current_user.id)
    db.commit()
    return {"items": results, "fundLedgerId": fund_ledger_id, "ledgerNo": ledger.ledger_no, "totalAmount": float(total_amount)}


def list_fund_ledger_allocations(db: Session, ledger_id: int, current_user: UnifiedUser) -> list[dict]:
    """List allocation records for one fund ledger."""
    ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        raise AppError("FINANCE-LEDGER-NOT_FOUND-001", "资金流水不存在", 404)
    _assert_related_visible(ledger.owner_id, ledger.created_by, _get_scope_user_ids(db, current_user, "finance:fund-ledger:view")[1], "当前流水无权限访问")
    rows = (
        db.query(FinanceFundLedgerAllocation)
        .filter(FinanceFundLedgerAllocation.fund_ledger_id == ledger_id, FinanceFundLedgerAllocation.is_deleted.is_(False))
        .order_by(FinanceFundLedgerAllocation.allocated_at.desc(), FinanceFundLedgerAllocation.id.desc())
        .all()
    )
    user_map = _get_user_profile_map(db, {row.allocated_by for row in rows if row.allocated_by})
    return [_serialize_fund_allocation(row, ledger, user_map.get(row.allocated_by, {}).get("name")) for row in rows]


def list_contract_fund_allocations(db: Session, contract_id: int, current_user: UnifiedUser) -> list[dict]:
    """List fund ledger allocations linked to a B-end contract through its channel."""
    contract = db.query(Contract).filter(Contract.id == contract_id, Contract.is_deleted.is_(False)).first()
    if contract is None:
        raise AppError("CRM-CONTRACT-NOT_FOUND-001", "合同不存在", 404)
    _assert_related_visible(contract.owner_id, contract.created_by, _get_scope_user_ids(db, current_user, "crm:contract")[1])
    channel_id = _contract_channel_id(db, contract_id)
    if channel_id is None:
        return []
    rows = (
        db.query(FinanceFundLedger)
        .filter(
            FinanceFundLedger.channel_id == channel_id,
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedger.is_deleted.is_(False),
        )
        .order_by(FinanceFundLedger.occurred_at.desc().nullslast(), FinanceFundLedger.id.desc())
        .all()
    )
    return [_serialize_contract_channel_ledger(db, row) for row in rows]


def list_channel_fund_ledgers(db: Session, channel_id: int, current_user: UnifiedUser) -> list[dict]:
    """List income fund ledgers linked to one order channel."""
    channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == channel_id, SystemOrderChannel.is_deleted.is_(False)).first()
    if channel is None:
        raise AppError("SYSTEM-ORDER-CHANNEL-NOT_FOUND-001", "渠道不存在", 404)
    _ = current_user
    related_contracts: list[Contract] = []
    if channel.entity_id:
        related_contracts = (
            db.query(Contract)
            .filter(Contract.entity_id == channel.entity_id, Contract.is_deleted.is_(False))
            .order_by(Contract.created_at.desc().nullslast(), Contract.id.desc())
            .all()
        )
    elif channel.source_type == "B_CONTRACT" and channel.source_id:
        contract = db.query(Contract).filter(Contract.id == channel.source_id, Contract.is_deleted.is_(False)).first()
        related_contracts = [contract] if contract else []
    contract_by_id = {contract.id: contract for contract in related_contracts}
    contract_by_no = {contract.contract_no: contract for contract in related_contracts if contract.contract_no}
    fallback_contract = related_contracts[0] if len(related_contracts) == 1 else None
    rows = (
        db.query(FinanceFundLedger)
        .filter(
            FinanceFundLedger.channel_id == channel.id,
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedger.is_deleted.is_(False),
        )
        .order_by(FinanceFundLedger.occurred_at.desc().nullslast(), FinanceFundLedger.id.desc())
        .all()
    )
    ledger_ids = [row.id for row in rows]
    ledger_order_ids: dict[int, set[int]] = {row.id: set() for row in rows}
    if ledger_ids:
        allocations = (
            db.query(FinanceFundLedgerAllocation.fund_ledger_id, FinanceFundLedgerAllocation.target_id)
            .filter(
                FinanceFundLedgerAllocation.fund_ledger_id.in_(ledger_ids),
                FinanceFundLedgerAllocation.target_type == "C_ORDER",
                FinanceFundLedgerAllocation.is_deleted.is_(False),
            )
            .all()
        )
        for fund_ledger_id, target_id in allocations:
            if target_id:
                ledger_order_ids.setdefault(fund_ledger_id, set()).add(target_id)
        direct_orders = (
            db.query(COrder.id, COrder.fund_ledger_id)
            .filter(COrder.fund_ledger_id.in_(ledger_ids), COrder.is_deleted.is_(False))
            .all()
        )
        for order_id, fund_ledger_id in direct_orders:
            ledger_order_ids.setdefault(fund_ledger_id, set()).add(order_id)
    order_ids = {order_id for ids in ledger_order_ids.values() for order_id in ids}
    order_product_map = {
        order_id: product_id
        for order_id, product_id in db.query(COrder.id, COrder.product_id)
        .filter(COrder.id.in_(order_ids), COrder.is_deleted.is_(False))
        .all()
    } if order_ids else {}
    price_contract_map = {
        product_id: contract_id
        for product_id, contract_id in db.query(SystemOrderChannelProductPrice.product_id, SystemOrderChannelProductPrice.contract_id)
        .filter(
            SystemOrderChannelProductPrice.channel_id == channel.id,
            SystemOrderChannelProductPrice.is_deleted.is_(False),
            SystemOrderChannelProductPrice.contract_id.isnot(None),
        )
        .all()
    }
    ledger_contract_map: dict[int, Contract] = {}
    for ledger_id, ids in ledger_order_ids.items():
        contract_ids = {
            price_contract_map[product_id]
            for product_id in (order_product_map.get(order_id) for order_id in ids)
            if product_id in price_contract_map
        }
        if len(contract_ids) == 1:
            contract = contract_by_id.get(next(iter(contract_ids)))
            if contract is not None:
                ledger_contract_map[ledger_id] = contract
    return [
        _serialize_contract_channel_ledger(db, row, contract_by_no.get(row.source_no or "") or ledger_contract_map.get(row.id) or fallback_contract)
        for row in rows
    ]


def _active_invoice_application_statuses() -> set[str]:
    """Return invoice application statuses that occupy invoice amount."""
    return {"PENDING_ISSUE", "ISSUED", "PENDING_RED_FLUSH", "PARTIAL_RED_FLUSHED", "EXCEPTION"}


def _active_invoice_request_statuses() -> set[str]:
    """Return invoice approval request statuses that occupy invoice amount."""
    return {"PENDING_APPROVAL", "APPROVING"}


def _sum_invoice_item_amount(db: Session, *, order_id: int | None = None, allocation_id: int | None = None) -> Decimal:
    """Sum effective issued invoice item amount."""
    query = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApplicationItem.invoice_amount - FinanceInvoiceApplicationItem.red_flushed_amount), 0))
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(list(_active_invoice_application_statuses())),
        )
    )
    if order_id is not None:
        query = query.filter(FinanceInvoiceApplicationItem.order_id == order_id)
    if allocation_id is not None:
        query = query.filter(FinanceInvoiceApplicationItem.allocation_id == allocation_id)
    total = _to_decimal(query.scalar())
    if order_id is not None and allocation_id is None:
        direct_total = (
            db.query(func.coalesce(func.sum(FinanceInvoiceApplication.invoice_amount - FinanceInvoiceApplication.red_flushed_amount), 0))
            .filter(
                FinanceInvoiceApplication.is_deleted.is_(False),
                FinanceInvoiceApplication.source_table == "c_orders",
                FinanceInvoiceApplication.source_id == order_id,
                FinanceInvoiceApplication.status.in_(list(_active_invoice_application_statuses())),
                ~exists()
                .where(FinanceInvoiceApplicationItem.application_id == FinanceInvoiceApplication.id)
                .where(FinanceInvoiceApplicationItem.is_deleted.is_(False)),
            )
            .scalar()
        )
        total += _to_decimal(direct_total)
    return total


def _order_has_red_flushed_invoice(db: Session, order_id: int) -> bool:
    """Return whether one order has completed red-flush invoice records."""
    item_exists = (
        db.query(FinanceInvoiceApplicationItem.id)
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplicationItem.order_id == order_id,
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status == "RED_FLUSHED",
        )
        .first()
    )
    if item_exists is not None:
        return True
    direct_exists = (
        db.query(FinanceInvoiceApplication.id)
        .filter(
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.source_table == "c_orders",
            FinanceInvoiceApplication.source_id == order_id,
            FinanceInvoiceApplication.status == "RED_FLUSHED",
            ~exists()
            .where(FinanceInvoiceApplicationItem.application_id == FinanceInvoiceApplication.id)
            .where(FinanceInvoiceApplicationItem.is_deleted.is_(False)),
        )
        .first()
    )
    return direct_exists is not None


def _sum_direct_ledger_invoice_item_amount(db: Session, fund_ledger_id: int) -> Decimal:
    """Sum issued invoice amount for a direct channel ledger."""
    query = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApplicationItem.invoice_amount - FinanceInvoiceApplicationItem.red_flushed_amount), 0))
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplicationItem.fund_ledger_id == fund_ledger_id,
            FinanceInvoiceApplicationItem.allocation_id.is_(None),
            FinanceInvoiceApplicationItem.order_id.is_(None),
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(list(_active_invoice_application_statuses())),
        )
    )
    return _to_decimal(query.scalar())


def _ledger_linked_order_ids(db: Session, fund_ledger_id: int) -> list[int]:
    """List order ids linked to one fund ledger allocation."""
    allocation_order_ids = {
        int(row[0])
        for row in (
        db.query(FinanceFundLedgerAllocation.target_id)
        .filter(
            FinanceFundLedgerAllocation.fund_ledger_id == fund_ledger_id,
            FinanceFundLedgerAllocation.target_type == "C_ORDER",
            FinanceFundLedgerAllocation.is_deleted.is_(False),
        )
        .distinct()
        .all()
        )
        if row[0]
    }
    direct_order_ids = {
        int(row[0])
        for row in db.query(COrder.id)
        .filter(COrder.fund_ledger_id == fund_ledger_id, COrder.is_deleted.is_(False))
        .distinct()
        .all()
        if row[0]
    }
    return sorted(allocation_order_ids | direct_order_ids)


def _sum_contract_ledger_invoice_item_amount(db: Session, fund_ledger_id: int, order_ids: list[int] | None = None) -> Decimal:
    """Sum issued invoice amount occupied by one contract ledger and its linked orders."""
    conditions = [FinanceInvoiceApplicationItem.fund_ledger_id == fund_ledger_id]
    if order_ids:
        conditions.append(FinanceInvoiceApplicationItem.order_id.in_(order_ids))
    query = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApplicationItem.invoice_amount - FinanceInvoiceApplicationItem.red_flushed_amount), 0))
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(list(_active_invoice_application_statuses())),
            or_(*conditions),
        )
    )
    return _to_decimal(query.scalar())


def _sum_invoice_request_amount(
    db: Session,
    *,
    order_id: int | None = None,
    allocation_id: int | None = None,
    exclude_request_id: int | None = None,
) -> Decimal:
    """Sum active approval request amount not yet converted to application."""
    query = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApprovalRequestItem.requested_amount), 0))
        .join(FinanceInvoiceApprovalRequest, FinanceInvoiceApprovalRequest.id == FinanceInvoiceApprovalRequestItem.request_id)
        .filter(
            FinanceInvoiceApprovalRequestItem.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.approval_status.in_(list(_active_invoice_request_statuses())),
        )
    )
    if order_id is not None:
        query = query.filter(FinanceInvoiceApprovalRequestItem.order_id == order_id)
    if allocation_id is not None:
        query = query.filter(FinanceInvoiceApprovalRequestItem.allocation_id == allocation_id)
    if exclude_request_id is not None:
        query = query.filter(FinanceInvoiceApprovalRequest.id != exclude_request_id)
    return _to_decimal(query.scalar())


def _sum_order_ledger_invoice_item_amount(db: Session, order_id: int, fund_ledger_id: int, allocation_id: int | None = None) -> Decimal:
    """Sum issued invoice amount for one order receipt ledger source."""
    query = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApplicationItem.invoice_amount - FinanceInvoiceApplicationItem.red_flushed_amount), 0))
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplicationItem.order_id == order_id,
            FinanceInvoiceApplicationItem.fund_ledger_id == fund_ledger_id,
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(list(_active_invoice_application_statuses())),
        )
    )
    if allocation_id is None:
        query = query.filter(FinanceInvoiceApplicationItem.allocation_id.is_(None))
    else:
        query = query.filter(FinanceInvoiceApplicationItem.allocation_id == allocation_id)
    return _to_decimal(query.scalar())


def _sum_order_ledger_invoice_request_amount(db: Session, order_id: int, fund_ledger_id: int, allocation_id: int | None = None) -> Decimal:
    """Sum active approval amount for one order receipt ledger source."""
    query = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApprovalRequestItem.requested_amount), 0))
        .join(FinanceInvoiceApprovalRequest, FinanceInvoiceApprovalRequest.id == FinanceInvoiceApprovalRequestItem.request_id)
        .filter(
            FinanceInvoiceApprovalRequestItem.is_deleted.is_(False),
            FinanceInvoiceApprovalRequestItem.order_id == order_id,
            FinanceInvoiceApprovalRequestItem.fund_ledger_id == fund_ledger_id,
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.approval_status.in_(list(_active_invoice_request_statuses())),
        )
    )
    if allocation_id is None:
        query = query.filter(FinanceInvoiceApprovalRequestItem.allocation_id.is_(None))
    else:
        query = query.filter(FinanceInvoiceApprovalRequestItem.allocation_id == allocation_id)
    return _to_decimal(query.scalar())


def _sum_direct_ledger_invoice_request_amount(db: Session, fund_ledger_id: int, *, exclude_request_id: int | None = None) -> Decimal:
    """Sum active approval request amount for a direct channel ledger."""
    query = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApprovalRequestItem.requested_amount), 0))
        .join(FinanceInvoiceApprovalRequest, FinanceInvoiceApprovalRequest.id == FinanceInvoiceApprovalRequestItem.request_id)
        .filter(
            FinanceInvoiceApprovalRequestItem.is_deleted.is_(False),
            FinanceInvoiceApprovalRequestItem.fund_ledger_id == fund_ledger_id,
            FinanceInvoiceApprovalRequestItem.allocation_id.is_(None),
            FinanceInvoiceApprovalRequestItem.order_id.is_(None),
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.approval_status.in_(list(_active_invoice_request_statuses())),
        )
    )
    if exclude_request_id is not None:
        query = query.filter(FinanceInvoiceApprovalRequest.id != exclude_request_id)
    return _to_decimal(query.scalar())


def _sum_contract_ledger_invoice_request_amount(
    db: Session,
    fund_ledger_id: int,
    order_ids: list[int] | None = None,
    *,
    exclude_request_id: int | None = None,
) -> Decimal:
    """Sum active approval amount occupied by one contract ledger and its linked orders."""
    conditions = [FinanceInvoiceApprovalRequestItem.fund_ledger_id == fund_ledger_id]
    if order_ids:
        conditions.append(FinanceInvoiceApprovalRequestItem.order_id.in_(order_ids))
    query = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApprovalRequestItem.requested_amount), 0))
        .join(FinanceInvoiceApprovalRequest, FinanceInvoiceApprovalRequest.id == FinanceInvoiceApprovalRequestItem.request_id)
        .filter(
            FinanceInvoiceApprovalRequestItem.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.approval_status.in_(list(_active_invoice_request_statuses())),
            or_(*conditions),
        )
    )
    if exclude_request_id is not None:
        query = query.filter(FinanceInvoiceApprovalRequest.id != exclude_request_id)
    return _to_decimal(query.scalar())


def _sync_order_invoice_status(db: Session, order_id: int | None, operator_id: int | None = None) -> None:
    """Recalculate and store one order invoice status."""
    if not order_id:
        return
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        return
    issued = _sum_invoice_item_amount(db, order_id=order.id)
    approving = _sum_invoice_request_amount(db, order_id=order.id)
    base_amount = _to_decimal(order.amount if order.payment_status == "UNPAID" else order.paid_amount)
    if approving > Decimal("0"):
        status = "INVOICE_APPROVING"
    elif issued <= Decimal("0") and _order_has_red_flushed_invoice(db, order.id):
        status = "RED_FLUSHED"
    elif issued <= Decimal("0"):
        status = "NOT_INVOICED"
    elif issued >= base_amount and base_amount > Decimal("0"):
        status = "INVOICED"
    else:
        status = "PARTIAL_INVOICED"
    order.invoice_status = status
    order.updated_by = operator_id
    db.add(order)


def _normalize_invoice_subjects(values: list[str]) -> list[str]:
    """Normalize and de-duplicate invoice subject names."""
    subjects: list[str] = []
    for value in values:
        text = _normalize_text(value)
        if text and text not in subjects:
            subjects.append(text)
    if not subjects:
        raise AppError("FINANCE-INVOICE-SUBJECT-001", "请至少配置一个开票主体", 400)
    return subjects


def get_invoice_subject_options(db: Session) -> list[str]:
    """Return active invoice subject names from structured settings or legacy config."""
    structured = (
        db.query(SystemInvoiceSubject)
        .filter(SystemInvoiceSubject.status == "ACTIVE", SystemInvoiceSubject.is_deleted.is_(False))
        .order_by(SystemInvoiceSubject.sort_order.asc(), SystemInvoiceSubject.id.asc())
        .all()
    )
    if structured:
        return [item.subject_name for item in structured]
    row = (
        db.query(SystemConfig)
        .filter(
            SystemConfig.config_key == INVOICE_SUBJECT_CONFIG_KEY,
            SystemConfig.status == "ACTIVE",
        )
        .first()
    )
    if row is None:
        return DEFAULT_INVOICE_SUBJECTS
    try:
        parsed = json.loads(row.config_value or "[]")
    except json.JSONDecodeError:
        parsed = []
    if not isinstance(parsed, list):
        parsed = []
    return _normalize_invoice_subjects([str(item) for item in parsed]) if parsed else DEFAULT_INVOICE_SUBJECTS


def _serialize_invoice_subject(row: SystemInvoiceSubject) -> dict[str, Any]:
    """Serialize one business subject with invoice configuration."""
    return {
        "id": row.id,
        "subjectCode": row.subject_code,
        "subjectName": row.subject_name,
        "shortName": row.short_name,
        "legalPerson": row.legal_person,
        "businessLicenseNo": row.business_license_no,
        "registeredAddress": row.registered_address,
        "registeredPhone": row.registered_phone,
        "bankName": row.bank_name,
        "bankAccount": row.bank_account,
        "bankAccountName": row.bank_account_name,
        "sellerTaxNo": row.seller_tax_no,
        "taxUserName": row.tax_user_name,
        "orgCode": row.org_code,
        "businessCode": row.business_code,
        "normalInvoiceTypeCode": row.normal_invoice_type_code,
        "specialInvoiceTypeCode": row.special_invoice_type_code,
        "defaultTaxRate": float(row.default_tax_rate or 0),
        "goodsCode": row.goods_code,
        "invoiceTerminalCode": row.invoice_terminal_code,
        "taxDiskNo": row.tax_disk_no,
        "drawer": row.drawer,
        "checker": row.checker,
        "payee": row.payee,
        "sellerAddress": row.seller_address,
        "sellerPhone": row.seller_phone,
        "sellerBankName": row.seller_bank_name,
        "sellerBankAccount": row.seller_bank_account,
        "paperInvoiceFlag": row.paper_invoice_flag,
        "autoSendPdfToStudent": bool(row.auto_send_pdf_to_student),
        "isDefault": bool(row.is_default),
        "sortOrder": row.sort_order,
        "status": row.status,
        "remark": row.remark,
    }


def list_invoice_subject_settings(db: Session) -> list[dict[str, Any]]:
    """List structured invoice subject settings."""
    rows = (
        db.query(SystemInvoiceSubject)
        .filter(SystemInvoiceSubject.is_deleted.is_(False))
        .order_by(SystemInvoiceSubject.sort_order.asc(), SystemInvoiceSubject.id.asc())
        .all()
    )
    return [_serialize_invoice_subject(row) for row in rows]


def business_subject_snapshot(row: SystemInvoiceSubject | None) -> dict[str, Any] | None:
    """Build an immutable business subject snapshot."""
    if row is None:
        return None
    return _serialize_invoice_subject(row)


def get_default_business_subject(db: Session) -> SystemInvoiceSubject | None:
    """Return the default active business subject."""
    return (
        db.query(SystemInvoiceSubject)
        .filter(SystemInvoiceSubject.status == "ACTIVE", SystemInvoiceSubject.is_deleted.is_(False))
        .order_by(SystemInvoiceSubject.is_default.desc(), SystemInvoiceSubject.sort_order.asc(), SystemInvoiceSubject.id.asc())
        .first()
    )


def list_business_subjects(
    db: Session,
    *,
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List business subjects with pagination."""
    query = db.query(SystemInvoiceSubject).filter(SystemInvoiceSubject.is_deleted.is_(False))
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(
            or_(
                SystemInvoiceSubject.subject_name.ilike(pattern),
                SystemInvoiceSubject.subject_code.ilike(pattern),
                SystemInvoiceSubject.short_name.ilike(pattern),
                SystemInvoiceSubject.seller_tax_no.ilike(pattern),
            )
        )
    if status:
        query = query.filter(SystemInvoiceSubject.status == status)
    total = query.count()
    rows = (
        query.order_by(SystemInvoiceSubject.is_default.desc(), SystemInvoiceSubject.sort_order.asc(), SystemInvoiceSubject.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return [_serialize_invoice_subject(row) for row in rows], total


def list_business_subject_options(db: Session) -> list[dict[str, Any]]:
    """List active business subjects for selectors."""
    rows = (
        db.query(SystemInvoiceSubject)
        .filter(SystemInvoiceSubject.status == "ACTIVE", SystemInvoiceSubject.is_deleted.is_(False))
        .order_by(SystemInvoiceSubject.is_default.desc(), SystemInvoiceSubject.sort_order.asc(), SystemInvoiceSubject.id.asc())
        .all()
    )
    return [_serialize_invoice_subject(row) for row in rows]


def list_payment_business_subject_options(db: Session) -> list[dict[str, Any]]:
    """List active business subjects that have active online payment configs."""
    has_active_payment_config = exists().where(
        SystemPaymentChannelConfig.business_subject_id == SystemInvoiceSubject.id,
        SystemPaymentChannelConfig.channel_type == "CHINAUMS_BILLS_QR",
        SystemPaymentChannelConfig.status == "ACTIVE",
        SystemPaymentChannelConfig.is_deleted.is_(False),
    )
    rows = (
        db.query(SystemInvoiceSubject)
        .filter(
            SystemInvoiceSubject.status == "ACTIVE",
            SystemInvoiceSubject.is_deleted.is_(False),
            has_active_payment_config,
        )
        .order_by(SystemInvoiceSubject.is_default.desc(), SystemInvoiceSubject.sort_order.asc(), SystemInvoiceSubject.id.asc())
        .all()
    )
    return [_serialize_invoice_subject(row) for row in rows]


def _apply_business_subject_payload(row: SystemInvoiceSubject, payload, current_user: UnifiedUser) -> None:
    """Apply one business subject payload onto a model."""
    status = (payload.status or "ACTIVE").upper()
    if status not in {"ACTIVE", "DISABLED"}:
        raise AppError("SETTINGS-BUSINESS-SUBJECT-STATUS-001", "主体状态不合法", 400)
    row.subject_name = _normalize_text(payload.subject_name) or ""
    row.short_name = _normalize_text(payload.short_name) or row.subject_name
    row.legal_person = _normalize_text(payload.legal_person)
    row.business_license_no = _normalize_text(payload.business_license_no)
    row.registered_address = _normalize_text(payload.registered_address)
    row.registered_phone = _normalize_text(payload.registered_phone)
    row.bank_name = _normalize_text(payload.bank_name)
    row.bank_account = _normalize_text(payload.bank_account)
    row.bank_account_name = _normalize_text(payload.bank_account_name) or row.subject_name
    row.seller_tax_no = _normalize_text(payload.seller_tax_no) or ""
    row.tax_user_name = _normalize_text(payload.tax_user_name)
    row.org_code = _normalize_text(payload.org_code)
    row.business_code = _normalize_text(payload.business_code)
    row.normal_invoice_type_code = _normalize_text(payload.normal_invoice_type_code) or "02"
    row.special_invoice_type_code = _normalize_text(payload.special_invoice_type_code) or "01"
    row.default_tax_rate = payload.default_tax_rate
    row.goods_code = _normalize_text(payload.goods_code) or ""
    row.invoice_terminal_code = _normalize_text(payload.invoice_terminal_code)
    row.tax_disk_no = _normalize_text(payload.tax_disk_no)
    row.drawer = _normalize_text(payload.drawer)
    row.checker = _normalize_text(payload.checker)
    row.payee = _normalize_text(payload.payee)
    row.seller_address = _normalize_text(payload.seller_address) or row.registered_address
    row.seller_phone = _normalize_text(payload.seller_phone) or row.registered_phone
    row.seller_bank_name = _normalize_text(payload.seller_bank_name) or row.bank_name
    row.seller_bank_account = _normalize_text(payload.seller_bank_account) or row.bank_account
    row.paper_invoice_flag = (_normalize_text(payload.paper_invoice_flag) or "N").upper()
    row.auto_send_pdf_to_student = bool(payload.auto_send_pdf_to_student)
    row.is_default = bool(payload.is_default)
    row.sort_order = payload.sort_order or 0
    row.status = status
    row.remark = _normalize_text(payload.remark)
    row.updated_by = current_user.id


def _unset_other_default_business_subjects(db: Session, *, except_id: int | None = None) -> None:
    """Keep only one active default business subject."""
    query = db.query(SystemInvoiceSubject).filter(SystemInvoiceSubject.is_deleted.is_(False), SystemInvoiceSubject.is_default.is_(True))
    if except_id is not None:
        query = query.filter(SystemInvoiceSubject.id != except_id)
    query.update({"is_default": False}, synchronize_session=False)


def create_business_subject(db: Session, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create one business subject."""
    row = SystemInvoiceSubject(
        subject_code=_normalize_text(payload.subject_code) or _generate_biz_no(db, SystemInvoiceSubject, "subject_code", "SUBJ"),
        created_by=current_user.id,
    )
    _apply_business_subject_payload(row, payload, current_user)
    db.add(row)
    db.flush()
    if row.is_default:
        _unset_other_default_business_subjects(db, except_id=row.id)
    db.commit()
    db.refresh(row)
    result = _serialize_invoice_subject(row)
    set_audit_target("system_business_subject", row.id, row.subject_name)
    set_audit_content(f"新增主体【{row.subject_name}】")
    set_audit_diff(result)
    return result


def update_business_subject(db: Session, subject_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Update one business subject."""
    row = db.query(SystemInvoiceSubject).filter(SystemInvoiceSubject.id == subject_id, SystemInvoiceSubject.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("SETTINGS-BUSINESS-SUBJECT-404", "主体不存在", 404)
    before = _serialize_invoice_subject(row)
    _apply_business_subject_payload(row, payload, current_user)
    db.add(row)
    db.flush()
    if row.is_default:
        _unset_other_default_business_subjects(db, except_id=row.id)
    db.commit()
    db.refresh(row)
    after = _serialize_invoice_subject(row)
    set_audit_target("system_business_subject", row.id, row.subject_name)
    set_audit_content(f"编辑主体【{row.subject_name}】")
    set_audit_diff({"before": before, "after": after})
    return after


def update_business_subject_status(db: Session, subject_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Enable or disable one business subject."""
    status = payload.status.upper()
    if status not in {"ACTIVE", "DISABLED"}:
        raise AppError("SETTINGS-BUSINESS-SUBJECT-STATUS-002", "主体状态不合法", 400)
    row = db.query(SystemInvoiceSubject).filter(SystemInvoiceSubject.id == subject_id, SystemInvoiceSubject.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("SETTINGS-BUSINESS-SUBJECT-404", "主体不存在", 404)
    before_status = row.status
    row.status = status
    row.updated_by = current_user.id
    if status == "DISABLED":
        row.is_default = False
    db.add(row)
    db.commit()
    db.refresh(row)
    set_audit_target("system_business_subject", row.id, row.subject_name)
    set_audit_content(f"{'启用' if status == 'ACTIVE' else '停用'}主体【{row.subject_name}】")
    set_audit_diff({"beforeStatus": before_status, "afterStatus": status})
    return _serialize_invoice_subject(row)


def set_default_business_subject(db: Session, subject_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Set one active business subject as default."""
    row = (
        db.query(SystemInvoiceSubject)
        .filter(SystemInvoiceSubject.id == subject_id, SystemInvoiceSubject.is_deleted.is_(False), SystemInvoiceSubject.status == "ACTIVE")
        .first()
    )
    if row is None:
        raise AppError("SETTINGS-BUSINESS-SUBJECT-DEFAULT-001", "请选择启用中的主体", 400)
    _unset_other_default_business_subjects(db, except_id=row.id)
    row.is_default = True
    row.updated_by = current_user.id
    db.add(row)
    db.commit()
    db.refresh(row)
    set_audit_target("system_business_subject", row.id, row.subject_name)
    set_audit_content(f"设置默认主体【{row.subject_name}】")
    set_audit_diff({"subjectId": row.id, "subjectName": row.subject_name})
    return _serialize_invoice_subject(row)


def _serialize_payment_channel_config(row: SystemPaymentChannelConfig) -> dict[str, Any]:
    """Serialize one online payment channel configuration."""
    receipt_snapshot = row.receipt_account_snapshot if isinstance(row.receipt_account_snapshot, dict) else {}
    return {
        "id": row.id,
        "businessSubjectId": row.business_subject_id,
        "businessSubjectName": getattr(row, "business_subject_name", None),
        "receiptAccountId": row.receipt_account_id,
        "receiptAccountName": receipt_snapshot.get("accountName"),
        "receiptAccountSnapshot": receipt_snapshot or None,
        "configCode": row.config_code,
        "configName": row.config_name,
        "channelType": row.channel_type,
        "merchantNo": row.merchant_no,
        "terminalNo": row.terminal_no,
        "msgSrcId": row.msg_src_id,
        "notifyUrl": row.notify_url,
        "returnUrl": row.return_url,
        "settings": row.settings or {},
        "isDefault": bool(row.is_default),
        "status": row.status,
        "sortOrder": row.sort_order,
        "remark": row.remark,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _serialize_payment_channel_config_with_subject(row: SystemPaymentChannelConfig, subject_name: str | None = None) -> dict[str, Any]:
    """Serialize one payment config and attach subject display name."""
    data = _serialize_payment_channel_config(row)
    data["businessSubjectName"] = subject_name
    return data


def list_payment_channel_configs(
    db: Session,
    *,
    keyword: str | None = None,
    status: str | None = None,
    business_subject_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List online payment channel configurations with pagination."""
    query = (
        db.query(SystemPaymentChannelConfig, SystemInvoiceSubject.subject_name)
        .outerjoin(SystemInvoiceSubject, SystemInvoiceSubject.id == SystemPaymentChannelConfig.business_subject_id)
        .filter(SystemPaymentChannelConfig.is_deleted.is_(False))
    )
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                SystemPaymentChannelConfig.config_code.ilike(pattern),
                SystemPaymentChannelConfig.config_name.ilike(pattern),
                SystemPaymentChannelConfig.merchant_no.ilike(pattern),
                SystemInvoiceSubject.subject_name.ilike(pattern),
            )
        )
    if status:
        query = query.filter(SystemPaymentChannelConfig.status == status)
    if business_subject_id is not None:
        query = query.filter(SystemPaymentChannelConfig.business_subject_id == business_subject_id)
    total = query.count()
    rows = (
        query.order_by(SystemPaymentChannelConfig.is_default.desc(), SystemPaymentChannelConfig.sort_order.asc(), SystemPaymentChannelConfig.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return [_serialize_payment_channel_config_with_subject(row, subject_name) for row, subject_name in rows], total


def _active_business_subject_or_error(db: Session, subject_id: int) -> SystemInvoiceSubject:
    """Fetch one active business subject for payment configuration."""
    subject = (
        db.query(SystemInvoiceSubject)
        .filter(SystemInvoiceSubject.id == subject_id, SystemInvoiceSubject.status == "ACTIVE", SystemInvoiceSubject.is_deleted.is_(False))
        .first()
    )
    if subject is None:
        raise AppError("SETTINGS-PAYMENT-CONFIG-SUBJECT-001", "请选择启用中的主体", 400)
    return subject


def _payment_config_receipt_account_snapshot(row: SystemReceiptAccount) -> dict[str, Any]:
    """Build a receipt account snapshot stored on an online payment config."""
    return {
        "id": row.id,
        "businessSubjectId": row.business_subject_id,
        "businessSubjectName": row.business_subject_name,
        "accountName": row.account_name,
        "bankName": row.bank_name,
        "accountNoMasked": row.account_no_masked,
        "accountType": row.account_type,
    }


def _active_receipt_account_for_payment_config(db: Session, subject_id: int, receipt_account_id: int | None) -> SystemReceiptAccount:
    """Fetch and validate the receipt account bound to one online payment config."""
    if receipt_account_id is None:
        raise AppError("SETTINGS-PAYMENT-CONFIG-RECEIPT-001", "请选择在线支付入账收款账户", 400)
    account = (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.id == receipt_account_id,
            SystemReceiptAccount.status == "ACTIVE",
            SystemReceiptAccount.is_deleted.is_(False),
        )
        .first()
    )
    if account is None:
        raise AppError("SETTINGS-PAYMENT-CONFIG-RECEIPT-002", "请选择启用中的收款账户", 400)
    if account.business_subject_id != subject_id:
        raise AppError("SETTINGS-PAYMENT-CONFIG-RECEIPT-003", "收款账户所属主体必须与支付配置主体一致", 400)
    return account


def _apply_payment_channel_config_payload(row: SystemPaymentChannelConfig, payload, current_user: UnifiedUser, receipt_account: SystemReceiptAccount) -> None:
    """Apply one payment channel configuration payload onto a model."""
    status = (payload.status or "ACTIVE").upper()
    if status not in {"ACTIVE", "DISABLED"}:
        raise AppError("SETTINGS-PAYMENT-CONFIG-STATUS-001", "支付配置状态不合法", 400)
    settings = payload.settings or {}
    required_settings = {
        "apiBase": "接口地址",
        "appId": "开放平台 App ID",
        "appKey": "开放平台 App Key",
        "commKey": "通讯密钥",
        "instMid": "业务类型",
        "env": "环境",
    }
    missing_settings = [label for key, label in required_settings.items() if not _normalize_text(settings.get(key))]
    required_fields = {
        "merchantNo": (payload.merchant_no, "商户号"),
        "terminalNo": (payload.terminal_no, "终端号"),
        "msgSrcId": (payload.msg_src_id, "来源号"),
        "notifyUrl": (payload.notify_url, "回调地址"),
        "returnUrl": (payload.return_url, "返回地址"),
    }
    missing_fields = [label for value, label in required_fields.values() if not _normalize_text(value)]
    if missing_fields or missing_settings:
        raise AppError("SETTINGS-PAYMENT-CONFIG-REQUIRED-001", f"银联商务配置不完整：{', '.join(missing_fields + missing_settings)}", 400)
    row.business_subject_id = payload.business_subject_id
    row.receipt_account_id = receipt_account.id
    row.receipt_account_snapshot = _payment_config_receipt_account_snapshot(receipt_account)
    row.config_name = _normalize_text(payload.config_name) or ""
    row.channel_type = (_normalize_text(payload.channel_type) or "CHINAUMS_BILLS_QR").upper()
    row.merchant_no = _normalize_text(payload.merchant_no)
    row.terminal_no = _normalize_text(payload.terminal_no)
    row.msg_src_id = _normalize_text(payload.msg_src_id)
    row.notify_url = _normalize_text(payload.notify_url)
    row.return_url = _normalize_text(payload.return_url)
    row.settings = settings
    row.is_default = bool(payload.is_default)
    row.status = status
    row.sort_order = payload.sort_order or 0
    row.remark = _normalize_text(payload.remark)
    row.updated_by = current_user.id


def _assert_payment_config_subject_available(db: Session, subject_id: int, *, except_id: int | None = None) -> None:
    """Ensure one subject has not been bound to another online payment config."""
    query = db.query(SystemPaymentChannelConfig.id).filter(
        SystemPaymentChannelConfig.business_subject_id == subject_id,
        SystemPaymentChannelConfig.channel_type == "CHINAUMS_BILLS_QR",
        SystemPaymentChannelConfig.is_deleted.is_(False),
    )
    if except_id is not None:
        query = query.filter(SystemPaymentChannelConfig.id != except_id)
    if query.first() is not None:
        raise AppError("SETTINGS-PAYMENT-CONFIG-SUBJECT-002", "该主体已配置在线支付参数，不能重复配置", 400)


def _unset_other_default_payment_configs(db: Session, *, subject_id: int, except_id: int | None = None) -> None:
    """Keep one default payment config under each business subject."""
    query = db.query(SystemPaymentChannelConfig).filter(
        SystemPaymentChannelConfig.business_subject_id == subject_id,
        SystemPaymentChannelConfig.is_deleted.is_(False),
        SystemPaymentChannelConfig.is_default.is_(True),
    )
    if except_id is not None:
        query = query.filter(SystemPaymentChannelConfig.id != except_id)
    query.update({"is_default": False}, synchronize_session=False)


def _payment_channel_config_code_exists(db: Session, config_code: str, *, except_id: int | None = None) -> bool:
    """Return whether one payment channel config code already exists."""
    query = db.query(SystemPaymentChannelConfig.id).filter(
        SystemPaymentChannelConfig.config_code == config_code,
        SystemPaymentChannelConfig.is_deleted.is_(False),
    )
    if except_id is not None:
        query = query.filter(SystemPaymentChannelConfig.id != except_id)
    return query.first() is not None


def create_payment_channel_config(db: Session, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create one online payment channel configuration."""
    subject = _active_business_subject_or_error(db, payload.business_subject_id)
    receipt_account = _active_receipt_account_for_payment_config(db, payload.business_subject_id, payload.receipt_account_id)
    _assert_payment_config_subject_available(db, payload.business_subject_id)
    config_code = _normalize_text(payload.config_code)
    if config_code and _payment_channel_config_code_exists(db, config_code):
        raise AppError("SETTINGS-PAYMENT-CONFIG-CODE-001", "配置编码已存在", 400)
    row = SystemPaymentChannelConfig(
        config_code=config_code or _generate_biz_no(db, SystemPaymentChannelConfig, "config_code", "PAYCFG"),
        created_by=current_user.id,
    )
    _apply_payment_channel_config_payload(row, payload, current_user, receipt_account)
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("SETTINGS-PAYMENT-CONFIG-CODE-001", "配置编码已存在", 400) from exc
    if row.is_default:
        _unset_other_default_payment_configs(db, subject_id=row.business_subject_id, except_id=row.id)
    db.commit()
    db.refresh(row)
    result = _serialize_payment_channel_config_with_subject(row, subject.subject_name)
    set_audit_target("system_payment_channel_config", row.id, row.config_name)
    set_audit_content(f"新增在线支付配置【{row.config_name}】")
    set_audit_diff(result)
    return result


def update_payment_channel_config(db: Session, config_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Update one online payment channel configuration."""
    row = db.query(SystemPaymentChannelConfig).filter(SystemPaymentChannelConfig.id == config_id, SystemPaymentChannelConfig.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("SETTINGS-PAYMENT-CONFIG-404", "在线支付配置不存在", 404)
    subject = _active_business_subject_or_error(db, payload.business_subject_id)
    receipt_account = _active_receipt_account_for_payment_config(db, payload.business_subject_id, payload.receipt_account_id)
    before = _serialize_payment_channel_config(row)
    _assert_payment_config_subject_available(db, payload.business_subject_id, except_id=row.id)
    if payload.config_code:
        config_code = _normalize_text(payload.config_code)
        if config_code and _payment_channel_config_code_exists(db, config_code, except_id=row.id):
            raise AppError("SETTINGS-PAYMENT-CONFIG-CODE-001", "配置编码已存在", 400)
        row.config_code = config_code or row.config_code
    _apply_payment_channel_config_payload(row, payload, current_user, receipt_account)
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("SETTINGS-PAYMENT-CONFIG-CODE-001", "配置编码已存在", 400) from exc
    if row.is_default:
        _unset_other_default_payment_configs(db, subject_id=row.business_subject_id, except_id=row.id)
    db.commit()
    db.refresh(row)
    after = _serialize_payment_channel_config_with_subject(row, subject.subject_name)
    set_audit_target("system_payment_channel_config", row.id, row.config_name)
    set_audit_content(f"编辑在线支付配置【{row.config_name}】")
    set_audit_diff({"before": before, "after": after})
    return after


def update_payment_channel_config_status(db: Session, config_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Enable or disable one online payment channel configuration."""
    status = payload.status.upper()
    if status not in {"ACTIVE", "DISABLED"}:
        raise AppError("SETTINGS-PAYMENT-CONFIG-STATUS-002", "支付配置状态不合法", 400)
    row = db.query(SystemPaymentChannelConfig).filter(SystemPaymentChannelConfig.id == config_id, SystemPaymentChannelConfig.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("SETTINGS-PAYMENT-CONFIG-404", "在线支付配置不存在", 404)
    before_status = row.status
    row.status = status
    row.updated_by = current_user.id
    if status == "DISABLED":
        row.is_default = False
    db.add(row)
    db.commit()
    db.refresh(row)
    set_audit_target("system_payment_channel_config", row.id, row.config_name)
    set_audit_content(f"{'启用' if status == 'ACTIVE' else '停用'}在线支付配置【{row.config_name}】")
    set_audit_diff({"beforeStatus": before_status, "afterStatus": status})
    return _serialize_payment_channel_config(row)


def set_default_payment_channel_config(db: Session, config_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Set one active online payment config as subject default."""
    row = (
        db.query(SystemPaymentChannelConfig)
        .filter(SystemPaymentChannelConfig.id == config_id, SystemPaymentChannelConfig.status == "ACTIVE", SystemPaymentChannelConfig.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("SETTINGS-PAYMENT-CONFIG-DEFAULT-001", "请选择启用中的在线支付配置", 400)
    _unset_other_default_payment_configs(db, subject_id=row.business_subject_id, except_id=row.id)
    row.is_default = True
    row.updated_by = current_user.id
    db.add(row)
    db.commit()
    db.refresh(row)
    set_audit_target("system_payment_channel_config", row.id, row.config_name)
    set_audit_content(f"设置默认在线支付配置【{row.config_name}】")
    set_audit_diff({"configId": row.id, "configName": row.config_name, "businessSubjectId": row.business_subject_id})
    return _serialize_payment_channel_config(row)


def update_invoice_subject_options(db: Session, payload, current_user: UnifiedUser) -> list[dict[str, Any]]:
    """Replace structured invoice subject settings."""
    subjects = payload.subjects
    normalized_names = _normalize_invoice_subjects([item.subject_name for item in subjects])
    if len(normalized_names) != len(subjects):
        raise AppError("FINANCE-INVOICE-SUBJECT-004", "开票主体名称不能重复", 400)
    rows = {row.id: row for row in db.query(SystemInvoiceSubject).filter(SystemInvoiceSubject.is_deleted.is_(False)).all()}
    touched_ids: set[int] = set()
    default_count = sum(1 for item in subjects if item.is_default and item.status == "ACTIVE")
    if default_count > 1:
        raise AppError("FINANCE-INVOICE-SUBJECT-005", "只能设置一个默认开票主体", 400)
    for index, item in enumerate(subjects):
        row = rows.get(item.id) if item.id else None
        if row is None:
            row = SystemInvoiceSubject(
                subject_code=_normalize_text(item.subject_code) or _generate_biz_no(db, SystemInvoiceSubject, "subject_code", "INVSUB"),
                created_by=current_user.id,
            )
        row.subject_name = _normalize_text(item.subject_name) or ""
        row.seller_tax_no = _normalize_text(item.seller_tax_no) or ""
        row.tax_user_name = _normalize_text(item.tax_user_name)
        row.org_code = _normalize_text(item.org_code)
        row.business_code = _normalize_text(item.business_code)
        row.normal_invoice_type_code = _normalize_text(item.normal_invoice_type_code) or "02"
        row.special_invoice_type_code = _normalize_text(item.special_invoice_type_code) or "01"
        row.default_tax_rate = item.default_tax_rate
        row.goods_code = _normalize_text(item.goods_code) or ""
        row.invoice_terminal_code = _normalize_text(item.invoice_terminal_code)
        row.tax_disk_no = _normalize_text(item.tax_disk_no)
        row.drawer = _normalize_text(item.drawer)
        row.checker = _normalize_text(item.checker)
        row.payee = _normalize_text(item.payee)
        row.seller_address = _normalize_text(item.seller_address)
        row.seller_phone = _normalize_text(item.seller_phone)
        row.seller_bank_name = _normalize_text(item.seller_bank_name)
        row.seller_bank_account = _normalize_text(item.seller_bank_account)
        row.paper_invoice_flag = (_normalize_text(item.paper_invoice_flag) or "N").upper()
        row.auto_send_pdf_to_student = bool(item.auto_send_pdf_to_student)
        row.is_default = bool(item.is_default)
        row.sort_order = item.sort_order or index
        row.status = (item.status or "ACTIVE").upper()
        row.remark = _normalize_text(item.remark)
        row.updated_by = current_user.id
        db.add(row)
        db.flush()
        touched_ids.add(row.id)
    for row_id, row in rows.items():
        if row_id not in touched_ids:
            row.is_deleted = True
            row.updated_by = current_user.id
            db.add(row)
    legacy_row = db.query(SystemConfig).filter(SystemConfig.config_key == INVOICE_SUBJECT_CONFIG_KEY).first()
    if legacy_row is not None:
        legacy_row.config_value = json.dumps(normalized_names, ensure_ascii=False)
        legacy_row.updated_by = current_user.id
        db.add(legacy_row)
    db.commit()
    result = list_invoice_subject_settings(db)
    set_audit_target("system_invoice_subject", ",".join(str(item["id"]) for item in result), "开票主体配置")
    set_audit_content(f"更新开票主体配置：{'、'.join(normalized_names)}")
    set_audit_diff({"subjects": result})
    return result


def _validate_invoice_subject(db: Session, payload) -> dict[str, Any]:
    """Validate and build seller invoice subject snapshot."""
    subject_name = _normalize_text(getattr(payload, "invoice_subject_name", None))
    if not subject_name:
        raise AppError("FINANCE-INVOICE-SUBJECT-002", "请选择开票主体", 400)
    subject = (
        db.query(SystemInvoiceSubject)
        .filter(
            SystemInvoiceSubject.subject_name == subject_name,
            SystemInvoiceSubject.status == "ACTIVE",
            SystemInvoiceSubject.is_deleted.is_(False),
        )
        .first()
    )
    if subject is None:
        raise AppError("FINANCE-INVOICE-SUBJECT-003", "开票主体不在系统配置范围内", 400)
    return {
        "invoiceSubjectId": subject.id,
        "invoiceSubjectName": subject.subject_name,
        "sellerTaxNo": subject.seller_tax_no,
        "sellerAddress": subject.seller_address,
        "sellerPhone": subject.seller_phone,
        "sellerBankName": subject.seller_bank_name,
        "sellerBankAccount": subject.seller_bank_account,
        "subjectSnapshot": _serialize_invoice_subject(subject),
    }


def _invoice_subject_snapshot_from_subject(db: Session, subject_id: int | None) -> dict[str, Any]:
    """Build seller invoice snapshot from a business subject id."""
    if subject_id is None:
        raise AppError("FINANCE-INVOICE-SUBJECT-004", "开票主体来源缺失，请先确认订单或收款主体", 400)
    subject = (
        db.query(SystemInvoiceSubject)
        .filter(
            SystemInvoiceSubject.id == subject_id,
            SystemInvoiceSubject.status == "ACTIVE",
            SystemInvoiceSubject.is_deleted.is_(False),
        )
        .first()
    )
    if subject is None:
        raise AppError("FINANCE-INVOICE-SUBJECT-005", "支付主体未配置或已停用，无法提交开票申请", 400)
    return {
        "invoiceSubjectId": subject.id,
        "invoiceSubjectName": subject.subject_name,
        "sellerTaxNo": subject.seller_tax_no,
        "sellerAddress": subject.seller_address,
        "sellerPhone": subject.seller_phone,
        "sellerBankName": subject.seller_bank_name,
        "sellerBankAccount": subject.seller_bank_account,
        "subjectSnapshot": _serialize_invoice_subject(subject),
    }


def _receipt_account_candidates_for_ledger(db: Session, ledger: FinanceFundLedger) -> list[SystemReceiptAccount]:
    """Find receipt account candidates from one ledger's account fields."""
    raw_payload = ledger.raw_payload if isinstance(ledger.raw_payload, dict) else {}
    receipt_account_id = raw_payload.get("receiptAccountId") or raw_payload.get("receipt_account_id")
    if receipt_account_id:
        account = (
            db.query(SystemReceiptAccount)
            .filter(
                SystemReceiptAccount.id == int(receipt_account_id),
                SystemReceiptAccount.is_deleted.is_(False),
                SystemReceiptAccount.status == "ACTIVE",
            )
            .first()
        )
        return [account] if account is not None else []
    if ledger.biz_type == "PRODUCT_CHANGE_EXTRA_PAYMENT" and ledger.order_id:
        order_receipt_account_id = (
            db.query(COrder.receipt_account_id)
            .filter(
                COrder.id == ledger.order_id,
                COrder.is_deleted.is_(False),
            )
            .scalar()
        )
        if order_receipt_account_id:
            account = (
                db.query(SystemReceiptAccount)
                .filter(
                    SystemReceiptAccount.id == order_receipt_account_id,
                    SystemReceiptAccount.is_deleted.is_(False),
                    SystemReceiptAccount.status == "ACTIVE",
                )
                .first()
            )
            if account is not None:
                return [account]
    account_name = _normalize_text(ledger.account_name)
    if not account_name:
        return []
    rows = (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.account_name == account_name,
            SystemReceiptAccount.is_deleted.is_(False),
            SystemReceiptAccount.status == "ACTIVE",
        )
        .all()
    )
    if ledger.account_no_masked:
        matched = [row for row in rows if (row.account_no_masked or _mask_account_no(row.account_no)) == ledger.account_no_masked]
        if matched:
            return matched
    return rows


def _invoice_subject_snapshot_from_receipt_account(db: Session, account: SystemReceiptAccount | None, *, source_label: str) -> dict[str, Any]:
    """Build seller invoice snapshot from a receipt account's business subject."""
    if account is None:
        raise AppError("FINANCE-INVOICE-SUBJECT-008", f"{source_label}未匹配到启用中的到账账户，无法确定开票主体", 400)
    if account.business_subject_id is None:
        raise AppError("FINANCE-INVOICE-SUBJECT-009", f"到账账户【{account.account_name}】未配置主体，无法开票", 400)
    return _invoice_subject_snapshot_from_subject(db, account.business_subject_id)


def _invoice_subject_snapshot_from_ledger(db: Session, ledger: FinanceFundLedger) -> dict[str, Any]:
    """Build seller invoice snapshot from one ledger's receipt account."""
    candidates = _receipt_account_candidates_for_ledger(db, ledger)
    if len(candidates) > 1:
        raise AppError("FINANCE-INVOICE-SUBJECT-010", f"流水【{ledger.ledger_no}】到账账户匹配到多个配置，请先补齐账号后再开票", 400)
    return _invoice_subject_snapshot_from_receipt_account(db, candidates[0] if candidates else None, source_label=f"流水【{ledger.ledger_no}】")


def _safe_invoice_subject_snapshot_from_ledger(db: Session, ledger: FinanceFundLedger) -> dict[str, Any]:
    """Return a ledger subject snapshot for display without blocking list pages."""
    try:
        return _invoice_subject_snapshot_from_ledger(db, ledger)
    except AppError:
        return {}


def _payment_order_subject_id(db: Session, payment_order: CPaymentOrder) -> int | None:
    """Return the business subject id configured on one payment order."""
    if payment_order.business_subject_id:
        return payment_order.business_subject_id
    if payment_order.payment_config_id:
        return (
            db.query(SystemPaymentChannelConfig.business_subject_id)
            .filter(
                SystemPaymentChannelConfig.id == payment_order.payment_config_id,
                SystemPaymentChannelConfig.is_deleted.is_(False),
            )
            .scalar()
        )
    snapshot = payment_order.payment_config_snapshot if isinstance(payment_order.payment_config_snapshot, dict) else {}
    return snapshot.get("businessSubjectId")


def _invoice_subject_snapshot_from_payment_orders(db: Session, order: COrder) -> dict[str, Any] | None:
    """Build seller invoice snapshot from the order's online payment source."""
    payment_orders = (
        db.query(CPaymentOrder)
        .filter(CPaymentOrder.order_id == order.id)
        .order_by(CPaymentOrder.paid_at.desc().nullslast(), CPaymentOrder.id.desc())
        .all()
    )
    subject_ids = {int(subject_id) for subject_id in (_payment_order_subject_id(db, row) for row in payment_orders) if subject_id}
    if len(subject_ids) > 1:
        raise AppError("FINANCE-INVOICE-SUBJECT-007", "该订单关联的在线支付主体不一致，请拆分或修正支付记录后再开票", 400)
    if not subject_ids:
        return None
    return _invoice_subject_snapshot_from_subject(db, next(iter(subject_ids)))


def _invoice_subject_snapshot_from_order_payment_subject(db: Session, order: COrder) -> dict[str, Any] | None:
    """Build seller invoice snapshot from the subject saved on one order."""
    if not order.payment_business_subject_id:
        return None
    return _invoice_subject_snapshot_from_subject(db, order.payment_business_subject_id)


def _invoice_subject_snapshot_from_order_source(db: Session, order: COrder) -> dict[str, Any]:
    """Build seller invoice snapshot from ledger receipt account or online payment."""
    receipt_account_candidates = []
    if order.receipt_account_id:
        receipt_account_candidates.append(_receipt_account_or_404(db, order.receipt_account_id))
    if isinstance(order.receipt_account_snapshot, dict):
        snapshot_account_id = order.receipt_account_snapshot.get("id")
        if snapshot_account_id and (not receipt_account_candidates or receipt_account_candidates[0].id != int(snapshot_account_id)):
            snapshot_account = (
                db.query(SystemReceiptAccount)
                .filter(
                    SystemReceiptAccount.id == int(snapshot_account_id),
                    SystemReceiptAccount.is_deleted.is_(False),
                    SystemReceiptAccount.status == "ACTIVE",
                )
                .first()
            )
            if snapshot_account is not None:
                receipt_account_candidates.append(snapshot_account)
    if receipt_account_candidates:
        if len(receipt_account_candidates) > 1:
            subject_ids = {account.business_subject_id for account in receipt_account_candidates if account.business_subject_id}
            if len(subject_ids) > 1:
                raise AppError("FINANCE-INVOICE-SUBJECT-011", "订单到账账户主体不一致，请先修正到账账户配置后再开票", 400)
        return _invoice_subject_snapshot_from_receipt_account(db, receipt_account_candidates[0], source_label=f"订单【{order.order_no}】")
    ledgers = (
        db.query(FinanceFundLedger)
        .outerjoin(FinanceFundLedgerAllocation, FinanceFundLedgerAllocation.fund_ledger_id == FinanceFundLedger.id)
        .filter(
            FinanceFundLedger.is_deleted.is_(False),
            FinanceFundLedger.direction == "INCOME",
            or_(
                FinanceFundLedger.order_id == order.id,
                and_(
                    FinanceFundLedgerAllocation.target_type == "C_ORDER",
                    FinanceFundLedgerAllocation.target_id == order.id,
                    FinanceFundLedgerAllocation.is_deleted.is_(False),
                ),
            ),
        )
        .all()
    )
    ledger_snapshots = [_invoice_subject_snapshot_from_ledger(db, ledger) for ledger in ledgers]
    ledger_subject_ids = {item["invoiceSubjectId"] for item in ledger_snapshots}
    if len(ledger_subject_ids) > 1:
        raise AppError("FINANCE-INVOICE-SUBJECT-007", "该订单关联的收款流水主体不一致，请拆分或修正流水后再开票", 400)
    if ledger_snapshots:
        return ledger_snapshots[0]
    payment_snapshot = _invoice_subject_snapshot_from_payment_orders(db, order)
    if payment_snapshot is not None:
        return payment_snapshot
    order_payment_snapshot = _invoice_subject_snapshot_from_order_payment_subject(db, order)
    if order_payment_snapshot is not None:
        return order_payment_snapshot
    raise AppError("FINANCE-INVOICE-SUBJECT-004", "开票主体来源缺失，请先确认到账账户或在线支付主体", 400)


def _assert_single_business_subject(subject_ids: set[int | None]) -> int:
    """Return the only business subject id or fail when mixed."""
    if any(subject_id is None for subject_id in subject_ids):
        raise AppError("FINANCE-INVOICE-SUBJECT-006", "所选开票明细缺少支付主体，请先补齐主体配置", 400)
    normalized = {subject_id for subject_id in subject_ids if subject_id is not None}
    if not normalized:
        raise AppError("FINANCE-INVOICE-SUBJECT-006", "所选开票明细缺少支付主体，请先补齐主体配置", 400)
    if len(normalized) > 1:
        raise AppError("FINANCE-INVOICE-SUBJECT-007", "所选开票明细支付主体不一致，不能合并开票", 400)
    return next(iter(normalized))


def _validate_invoice_tax_fields(payload, seller_snapshot: dict[str, Any] | None = None) -> None:
    """Validate invoice title and tax fields."""
    _ = seller_snapshot
    title_type = (payload.title_type or "PERSONAL").upper()
    invoice_type = (payload.invoice_type or "").upper()
    tax_no = _normalize_text(payload.tax_no)
    if not _normalize_text(payload.invoice_title):
        raise AppError("FINANCE-INVOICE-TITLE-001", "请填写发票抬头", 400)
    if invoice_type not in INVOICE_TYPE_LABELS:
        raise AppError("FINANCE-INVOICE-TYPE-001", "发票类型不支持", 400)
    if title_type == "ENTERPRISE" and not tax_no:
        raise AppError("FINANCE-INVOICE-TAX-001", "企业抬头必须填写纳税人识别号", 400)
    if title_type == "ENTERPRISE" and tax_no and not INVOICE_TAX_NO_PATTERN.fullmatch(tax_no.upper()):
        raise AppError("FINANCE-INVOICE-TAX-003", "纳税人识别号格式不正确，请输入 15、18 或 20 位大写字母或数字", 400)
    if invoice_type == "SPECIAL":
        missing = []
        if title_type != "ENTERPRISE":
            missing.append("专票必须选择企业抬头")
        for value, label in [
            (tax_no, "纳税人识别号"),
        ]:
            if not _normalize_text(value):
                missing.append(label)
        if missing:
            raise AppError("FINANCE-INVOICE-TAX-002", f"专票信息不完整：{'、'.join(missing)}", 400)
    from app.services.invoice_platform import InvoicePlatformName, get_invoice_platform_name

    if get_invoice_platform_name() == InvoicePlatformName.FAPIAOYUN and not (
        _normalize_text(getattr(payload, "buyer_email", None)) or _normalize_text(getattr(payload, "buyer_mobile", None))
    ):
        raise AppError("FINANCE-INVOICE-BUYER-CONTACT-001", "请填写购买方邮箱或接收手机号", 400)


def _validate_invoice_subject_for_current_platform(seller_snapshot: dict[str, Any] | None) -> None:
    """Validate platform-specific invoice subject config before creating an approval request."""
    from app.services.invoice_platform import InvoicePlatformName, get_invoice_platform_name

    if get_invoice_platform_name() != InvoicePlatformName.FAPIAOYUN:
        return
    subject_snapshot = (seller_snapshot or {}).get("subjectSnapshot")
    subject_snapshot = subject_snapshot if isinstance(subject_snapshot, dict) else {}
    checks = [
        (subject_snapshot.get("subjectName") or (seller_snapshot or {}).get("invoiceSubjectName"), "开票主体未配置销方名称"),
        (subject_snapshot.get("sellerTaxNo") or (seller_snapshot or {}).get("sellerTaxNo"), "开票主体未配置纳税人识别号"),
        (subject_snapshot.get("goodsCode"), "开票主体未配置培训费税收分类编码"),
        (subject_snapshot.get("drawer"), "开票主体未配置开票人"),
    ]
    for value, message in checks:
        if not _normalize_text(value):
            raise AppError("FINANCE-INVOICE-SUBJECT-FAPIAOYUN-001", message, 400)


def _order_person_id_no_for_invoice(db: Session, order: COrder) -> str | None:
    """Return the best available personal ID number for one order invoice."""
    if order.student_id:
        student = db.query(Student.id_card_no).filter(Student.id == order.student_id, Student.is_deleted.is_(False)).first()
        if student and _normalize_text(student.id_card_no):
            return _normalize_text(student.id_card_no)
    snapshot = order.student_material_snapshot if isinstance(order.student_material_snapshot, dict) else {}
    snapshot_id_no = _normalize_text(snapshot.get("idCardNo") or snapshot.get("id_card_no"))
    if snapshot_id_no:
        return snapshot_id_no
    if order.phone:
        phone_student = db.query(Student.id_card_no).filter(Student.phone == order.phone, Student.is_deleted.is_(False)).first()
        if phone_student and _normalize_text(phone_student.id_card_no):
            return _normalize_text(phone_student.id_card_no)
    return None


def _order_buyer_mobile_for_invoice(db: Session, order: COrder) -> str | None:
    """Return the best available buyer mobile for one order invoice."""
    if _normalize_text(order.phone):
        return _normalize_text(order.phone)
    if order.student_id:
        student = db.query(Student.phone).filter(Student.id == order.student_id, Student.is_deleted.is_(False)).first()
        if student and _normalize_text(student.phone):
            return _normalize_text(student.phone)
    snapshot = order.student_material_snapshot if isinstance(order.student_material_snapshot, dict) else {}
    snapshot_phone = _normalize_text(snapshot.get("phone") or snapshot.get("mobile") or snapshot.get("studentPhone"))
    if snapshot_phone:
        return snapshot_phone
    return None


def _order_invoice_quantity(db: Session, order: COrder | None) -> int:
    """Return the actual invoice quantity for one order's configured product items."""
    if order is None or not order.product_id:
        return 1
    quantity = (
        db.query(func.coalesce(func.sum(CourseProductSku.quantity), 0))
        .join(CourseSku, CourseProductSku.sku_id == CourseSku.id)
        .filter(
            CourseProductSku.product_id == order.product_id,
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


def _order_income_ledger_sources(db: Session, order: COrder) -> list[tuple[FinanceFundLedger, FinanceFundLedgerAllocation | None]]:
    """List receipt ledger sources that funded one order."""
    direct_ledgers = (
        db.query(FinanceFundLedger)
        .filter(
            FinanceFundLedger.order_id == order.id,
            FinanceFundLedger.is_deleted.is_(False),
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedger.confirm_status == "CONFIRMED",
        )
        .order_by(FinanceFundLedger.occurred_at.asc().nullslast(), FinanceFundLedger.id.asc())
        .all()
    )
    sources: list[tuple[FinanceFundLedger, FinanceFundLedgerAllocation | None]] = [(ledger, None) for ledger in direct_ledgers]
    direct_ids = {ledger.id for ledger in direct_ledgers}
    allocation_rows = (
        db.query(FinanceFundLedgerAllocation, FinanceFundLedger)
        .join(FinanceFundLedger, FinanceFundLedger.id == FinanceFundLedgerAllocation.fund_ledger_id)
        .filter(
            FinanceFundLedgerAllocation.target_type == "C_ORDER",
            FinanceFundLedgerAllocation.target_id == order.id,
            FinanceFundLedgerAllocation.is_deleted.is_(False),
            FinanceFundLedger.is_deleted.is_(False),
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedger.confirm_status == "CONFIRMED",
        )
        .order_by(FinanceFundLedger.occurred_at.asc().nullslast(), FinanceFundLedger.id.asc(), FinanceFundLedgerAllocation.id.asc())
        .all()
    )
    for allocation, ledger in allocation_rows:
        if ledger.id in direct_ids:
            continue
        sources.append((ledger, allocation))
    return sources


def _order_ledger_invoice_candidate(
    db: Session,
    order: COrder,
    ledger: FinanceFundLedger,
    allocation: FinanceFundLedgerAllocation | None = None,
    *,
    extra_issued_amount: Decimal | None = None,
) -> dict[str, Any]:
    """Build one order invoice candidate from a concrete receipt ledger."""
    received = _to_decimal(allocation.allocated_amount if allocation is not None else ledger.amount)
    issued = min(
        received,
        _sum_order_ledger_invoice_item_amount(db, order.id, ledger.id, allocation.id if allocation is not None else None)
        + max(_to_decimal(extra_issued_amount), Decimal("0.00")),
    )
    approving = _sum_order_ledger_invoice_request_amount(db, order.id, ledger.id, allocation.id if allocation is not None else None)
    source_available = max(received - issued - approving, Decimal("0.00"))
    order_available = max(
        _to_decimal(order.paid_amount) - _sum_invoice_item_amount(db, order_id=order.id) - _sum_invoice_request_amount(db, order_id=order.id),
        Decimal("0.00"),
    )
    available = min(source_available, order_available)
    person_id_no = _order_person_id_no_for_invoice(db, order)
    order_quantity = _order_invoice_quantity(db, order)
    seller_snapshot = _invoice_subject_snapshot_from_ledger(db, ledger)
    return {
        "sourceType": "ORDER_LEDGER",
        "sourceKey": f"allocation-{allocation.id}" if allocation is not None else f"ledger-{ledger.id}",
        "fundLedgerId": ledger.id,
        "ledgerNo": ledger.ledger_no,
        "allocationId": allocation.id if allocation is not None else None,
        "occurredAt": ledger.occurred_at.isoformat() if ledger.occurred_at else None,
        "accountName": ledger.account_name,
        "accountNoMasked": ledger.account_no_masked,
        "orderId": order.id,
        "orderNo": order.order_no,
        "studentId": order.student_id,
        "personIdNo": person_id_no,
        "customerId": order.customer_id,
        "studentName": order.customer_name,
        "phone": order.phone,
        "productId": order.product_id,
        "productName": order.product_name,
        "orderQuantity": order_quantity,
        "orderAmount": _money(order.amount),
        "receivedAmount": _money(received),
        "issuedAmount": _money(issued),
        "approvingAmount": _money(approving),
        "availableAmount": _money(available),
        "businessSubjectId": seller_snapshot["invoiceSubjectId"],
        "businessSubjectName": seller_snapshot["invoiceSubjectName"],
        "businessSubjectSnapshot": seller_snapshot["subjectSnapshot"],
        "paymentStatus": order.payment_status,
        "invoiceStatus": order.invoice_status if order.invoice_status not in {None, "", "NONE"} else "NOT_INVOICED",
        "paidAt": order.paid_at,
        "createdAt": order.created_at.isoformat() if order.created_at else None,
    }


def _order_invoice_candidate(db: Session, order: COrder) -> dict[str, Any]:
    """Build one order invoice candidate with realtime amount calculation."""
    received = _to_decimal(order.paid_amount)
    issued = _sum_invoice_item_amount(db, order_id=order.id)
    approving = _sum_invoice_request_amount(db, order_id=order.id)
    available = max(received - issued - approving, Decimal("0.00"))
    person_id_no = _order_person_id_no_for_invoice(db, order)
    order_quantity = _order_invoice_quantity(db, order)
    seller_snapshot = _invoice_subject_snapshot_from_order_source(db, order)
    return {
        "sourceType": "ORDER_PAYMENT",
        "sourceKey": f"order-{order.id}",
        "fundLedgerId": None,
        "ledgerNo": None,
        "allocationId": None,
        "occurredAt": None,
        "accountName": None,
        "accountNoMasked": None,
        "orderId": order.id,
        "orderNo": order.order_no,
        "studentId": order.student_id,
        "personIdNo": person_id_no,
        "customerId": order.customer_id,
        "studentName": order.customer_name,
        "phone": order.phone,
        "productId": order.product_id,
        "productName": order.product_name,
        "orderQuantity": order_quantity,
        "orderAmount": _money(order.amount),
        "receivedAmount": _money(received),
        "issuedAmount": _money(issued),
        "approvingAmount": _money(approving),
        "availableAmount": _money(available),
        "businessSubjectId": seller_snapshot["invoiceSubjectId"],
        "businessSubjectName": seller_snapshot["invoiceSubjectName"],
        "businessSubjectSnapshot": seller_snapshot["subjectSnapshot"],
        "paymentStatus": order.payment_status,
        "invoiceStatus": order.invoice_status if order.invoice_status not in {None, "", "NONE"} else "NOT_INVOICED",
        "paidAt": order.paid_at,
        "createdAt": order.created_at.isoformat() if order.created_at else None,
    }


def _order_invoice_candidates(db: Session, order: COrder) -> list[dict[str, Any]]:
    """Build invoice candidates for one order, split by receipt ledger when available."""
    ledger_sources = _order_income_ledger_sources(db, order)
    if ledger_sources:
        issued_by_source = [
            _sum_order_ledger_invoice_item_amount(db, order.id, ledger.id, allocation.id if allocation is not None else None)
            for ledger, allocation in ledger_sources
        ]
        unassigned_issued = max(_sum_invoice_item_amount(db, order_id=order.id) - sum(issued_by_source, Decimal("0.00")), Decimal("0.00"))
        candidates: list[dict[str, Any]] = []
        for ledger, allocation in ledger_sources:
            received = _to_decimal(allocation.allocated_amount if allocation is not None else ledger.amount)
            source_issued = _sum_order_ledger_invoice_item_amount(db, order.id, ledger.id, allocation.id if allocation is not None else None)
            extra_issued = min(max(received - source_issued, Decimal("0.00")), unassigned_issued)
            unassigned_issued = max(unassigned_issued - extra_issued, Decimal("0.00"))
            candidates.append(_order_ledger_invoice_candidate(db, order, ledger, allocation, extra_issued_amount=extra_issued))
        return candidates
    return [_order_invoice_candidate(db, order)]


def _order_invoice_candidate_for_payload_item(db: Session, order: COrder, payload_item) -> dict[str, Any]:
    """Resolve the invoice candidate selected by one order invoice payload item."""
    candidates = _order_invoice_candidates(db, order)
    fund_ledger_id = getattr(payload_item, "fund_ledger_id", None)
    allocation_id = getattr(payload_item, "allocation_id", None)
    if fund_ledger_id is None:
        if len(candidates) == 1:
            return candidates[0]
        raise AppError("FINANCE-INVOICE-SUBJECT-007", "该订单存在多笔收款流水，请按流水选择开票主体后再提交", 400)
    for candidate in candidates:
        if candidate.get("fundLedgerId") != int(fund_ledger_id):
            continue
        candidate_allocation_id = candidate.get("allocationId")
        if allocation_id is None and candidate_allocation_id is None:
            return candidate
        if allocation_id is not None and candidate_allocation_id == int(allocation_id):
            return candidate
    raise AppError("FINANCE-INVOICE-LEDGER-404", f"订单【{order.order_no}】未找到对应收款流水", 404)


def list_finance_invoice_order_candidates(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    order_ids: list[int] | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List order invoice candidates."""
    query = _filter_operation_scoped_orders(db, current_user, C_ORDER_INVOICE_APPLY_PERMISSION)
    if order_ids:
        query = query.filter(COrder.id.in_(order_ids))
    else:
        query = query.filter(COrder.paid_amount > 0)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(or_(COrder.order_no.ilike(pattern), COrder.customer_name.ilike(pattern), COrder.phone.ilike(pattern), COrder.product_name.ilike(pattern)))
    total = query.count()
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    items: list[dict[str, Any]] = []
    for row in rows:
        items.extend(_order_invoice_candidates(db, row))
    return items, total


def _allocation_invoice_candidate(db: Session, allocation: FinanceFundLedgerAllocation, ledger: FinanceFundLedger, order: COrder | None) -> dict[str, Any]:
    """Build one ledger allocation invoice candidate."""
    received = _to_decimal(allocation.allocated_amount)
    issued = _sum_invoice_item_amount(db, allocation_id=allocation.id)
    approving = _sum_invoice_request_amount(db, allocation_id=allocation.id)
    allocation_available = max(received - issued - approving, Decimal("0.00"))
    if order is not None:
        order_received = _to_decimal(order.paid_amount)
        order_issued = _sum_invoice_item_amount(db, order_id=order.id)
        order_approving = _sum_invoice_request_amount(db, order_id=order.id)
        allocation_available = min(allocation_available, max(order_received - order_issued - order_approving, Decimal("0.00")))
    seller_snapshot = _invoice_subject_snapshot_from_ledger(db, ledger)
    return {
        "sourceType": "LEDGER_ALLOCATION",
        "sourceKey": f"allocation-{allocation.id}",
        "allocationId": allocation.id,
        "fundLedgerId": ledger.id,
        "ledgerNo": ledger.ledger_no,
        "occurredAt": ledger.occurred_at.isoformat() if ledger.occurred_at else None,
        "counterpartyName": ledger.counterparty_name,
        "ledgerAmount": _money(ledger.amount),
        "allocatedAmount": _money(allocation.allocated_amount),
        "orderId": order.id if order else None,
        "orderNo": order.order_no if order else allocation.target_no,
        "studentName": order.customer_name if order else None,
        "phone": order.phone if order else None,
        "orderQuantity": _order_invoice_quantity(db, order) if order else 1,
        "businessSubjectId": seller_snapshot["invoiceSubjectId"],
        "businessSubjectName": seller_snapshot["invoiceSubjectName"],
        "businessSubjectSnapshot": seller_snapshot["subjectSnapshot"],
        "issuedAmount": _money(issued),
        "approvingAmount": _money(approving),
        "availableAmount": _money(allocation_available),
    }


def _direct_ledger_invoice_candidate(db: Session, ledger: FinanceFundLedger) -> dict[str, Any]:
    """Build one direct channel ledger invoice candidate."""
    received = _to_decimal(ledger.amount)
    linked_order_ids = _ledger_linked_order_ids(db, ledger.id)
    issued = _sum_contract_ledger_invoice_item_amount(db, ledger.id, linked_order_ids)
    approving = _sum_contract_ledger_invoice_request_amount(db, ledger.id, linked_order_ids)
    available = max(received - issued - approving, Decimal("0.00"))
    order_no = None
    if linked_order_ids:
        order_nos = [
            row[0]
            for row in db.query(COrder.order_no)
            .filter(COrder.id.in_(linked_order_ids), COrder.is_deleted.is_(False))
            .order_by(COrder.id.asc())
            .all()
            if row[0]
        ]
        order_no = order_nos[0] if len(order_nos) == 1 else f"已关联{len(order_nos)}单"
    seller_snapshot = _invoice_subject_snapshot_from_ledger(db, ledger)
    return {
        "sourceType": "CHANNEL_LEDGER",
        "sourceKey": f"ledger-{ledger.id}",
        "allocationId": None,
        "fundLedgerId": ledger.id,
        "ledgerNo": ledger.ledger_no,
        "occurredAt": ledger.occurred_at.isoformat() if ledger.occurred_at else None,
        "counterpartyName": ledger.counterparty_name,
        "ledgerAmount": _money(ledger.amount),
        "allocatedAmount": _money(ledger.amount),
        "orderId": None,
        "orderNo": order_no,
        "studentName": None,
        "phone": None,
        "orderQuantity": len(linked_order_ids) or 1,
        "businessSubjectId": seller_snapshot["invoiceSubjectId"],
        "businessSubjectName": seller_snapshot["invoiceSubjectName"],
        "businessSubjectSnapshot": seller_snapshot["subjectSnapshot"],
        "issuedAmount": _money(issued),
        "approvingAmount": _money(approving),
        "availableAmount": _money(available),
    }


def list_finance_invoice_contract_ledger_candidates(
    db: Session,
    contract_id: int,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    only_available: bool = True,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List contract ledger allocation candidates for unified invoice."""
    contract = db.query(Contract).filter(Contract.id == contract_id, Contract.is_deleted.is_(False)).first()
    if contract is None:
        raise AppError("FINANCE-INVOICE-CONTRACT-404", "合同不存在", 404)
    _assert_related_visible(contract.owner_id, contract.created_by, _get_scope_user_ids(db, current_user, "crm:contract")[1])
    channel_id = _contract_channel_id(db, contract.id)
    ledger_scope_conditions = [FinanceFundLedger.contract_id == contract.id]
    if channel_id is not None:
        ledger_scope_conditions.append(FinanceFundLedger.channel_id == channel_id)
    query = db.query(FinanceFundLedger).filter(
        FinanceFundLedger.is_deleted.is_(False),
        FinanceFundLedger.direction == "INCOME",
        FinanceFundLedger.confirm_status == "CONFIRMED",
        or_(*ledger_scope_conditions),
    )
    if keyword:
        pattern = f"%{keyword.strip()}%"
        allocation_ledger_ids_query = (
            db.query(FinanceFundLedgerAllocation.fund_ledger_id)
            .filter(
                FinanceFundLedgerAllocation.is_deleted.is_(False),
                FinanceFundLedgerAllocation.target_no.ilike(pattern),
            )
            .distinct()
        )
        query = query.filter(
            or_(
                FinanceFundLedger.ledger_no.ilike(pattern),
                FinanceFundLedger.counterparty_name.ilike(pattern),
                FinanceFundLedger.source_no.ilike(pattern),
                FinanceFundLedger.id.in_(allocation_ledger_ids_query),
            )
        )
    ledgers = query.order_by(FinanceFundLedger.occurred_at.desc().nullslast(), FinanceFundLedger.id.desc()).all()
    items = [_direct_ledger_invoice_candidate(db, ledger) for ledger in ledgers]
    if only_available:
        items = [item for item in items if _to_decimal(item["availableAmount"]) > Decimal("0")]
    total = len(items)
    start = (page - 1) * page_size
    return items[start : start + page_size], total


def list_finance_invoice_channel_ledger_candidates(
    db: Session,
    channel_id: int,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    only_available: bool = True,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List channel income ledger candidates for unified invoice."""
    _ = current_user
    channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == channel_id, SystemOrderChannel.is_deleted.is_(False)).first()
    if channel is None:
        raise AppError("FINANCE-INVOICE-CHANNEL-404", "渠道不存在", 404)
    query = db.query(FinanceFundLedger).filter(
        FinanceFundLedger.channel_id == channel.id,
        FinanceFundLedger.is_deleted.is_(False),
        FinanceFundLedger.direction == "INCOME",
        FinanceFundLedger.confirm_status == "CONFIRMED",
    )
    if keyword:
        pattern = f"%{keyword.strip()}%"
        allocation_ledger_ids_query = (
            db.query(FinanceFundLedgerAllocation.fund_ledger_id)
            .filter(
                FinanceFundLedgerAllocation.is_deleted.is_(False),
                FinanceFundLedgerAllocation.target_no.ilike(pattern),
            )
            .distinct()
        )
        query = query.filter(
            or_(
                FinanceFundLedger.ledger_no.ilike(pattern),
                FinanceFundLedger.counterparty_name.ilike(pattern),
                FinanceFundLedger.source_no.ilike(pattern),
                FinanceFundLedger.id.in_(allocation_ledger_ids_query),
            )
        )
    ledgers = query.order_by(FinanceFundLedger.occurred_at.desc().nullslast(), FinanceFundLedger.id.desc()).all()
    items = [_direct_ledger_invoice_candidate(db, ledger) for ledger in ledgers]
    if only_available:
        items = [item for item in items if _to_decimal(item["availableAmount"]) > Decimal("0")]
    total = len(items)
    start = (page - 1) * page_size
    return items[start : start + page_size], total


def bind_fund_ledger_to_channel(
    db: Session,
    *,
    ledger_id: int,
    channel_id: int,
    current_user: UnifiedUser,
    remark: str | None = None,
) -> FinanceFundLedger:
    """Bind an unbound or same-channel fund ledger to one order channel without consuming amount."""
    ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        raise AppError("FINANCE-LEDGER-NOT_FOUND-001", "资金流水不存在", 404)
    channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == channel_id, SystemOrderChannel.is_deleted.is_(False)).first()
    if channel is None:
        raise AppError("FINANCE-LEDGER-CHANNEL-001", "关联渠道不存在", 404)
    _assert_related_visible(ledger.owner_id, ledger.created_by, _get_scope_user_ids(db, current_user, "finance:fund-ledger:view")[1], "当前流水无权限访问")
    ledger.channel_id = channel.id
    raw_payload = ledger.raw_payload if isinstance(ledger.raw_payload, dict) else {}
    ledger.raw_payload = {**raw_payload, "channelId": channel.id, "channelName": channel.channel_name}
    if remark:
        ledger.remark = _normalize_text(remark)
    ledger.updated_by = current_user.id
    db.add(ledger)
    db.flush()
    set_audit_target("finance_fund_ledger", ledger.id, ledger.ledger_no)
    set_audit_content(f"关联收款流水【{ledger.ledger_no}】到渠道【{channel.channel_name}】")
    set_audit_diff({"ledgerNo": ledger.ledger_no, "channelId": channel.id, "channelName": channel.channel_name})
    db.commit()
    db.refresh(ledger)
    return ledger


def _channel_map_by_ids(db: Session, channel_ids: set[int]) -> dict[int, SystemOrderChannel]:
    """Return order channels keyed by id."""
    if not channel_ids:
        return {}
    return {
        row.id: row
        for row in db.query(SystemOrderChannel)
        .filter(SystemOrderChannel.id.in_(list(channel_ids)), SystemOrderChannel.is_deleted.is_(False))
        .all()
    }


def _serialize_rebate_item(
    item: FinanceRebateApplicationItem,
    channel: SystemOrderChannel | None = None,
    student_id_card_map: dict[int, str | None] | None = None,
) -> dict:
    """Serialize one rebate application item."""
    id_card_no = student_id_card_map.get(item.student_id) if student_id_card_map and item.student_id else None
    return {
        "id": item.id,
        "applicationId": item.application_id,
        "orderId": item.order_id,
        "orderNo": item.order_no,
        "studentId": item.student_id,
        "idCardNo": id_card_no,
        "customerId": item.customer_id,
        "studentNameSnapshot": item.student_name_snapshot,
        "phoneSnapshot": item.phone_snapshot,
        "productId": item.product_id,
        "productNameSnapshot": item.product_name_snapshot,
        "orderAmount": _to_float(item.order_amount),
        "channelId": item.channel_id,
        "channelName": channel.channel_name if channel else None,
        "channelType": channel.channel_type if channel else None,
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


def _rebate_application_invoice_files(row: FinanceRebateApplication, item_rows: list[FinanceRebateApplicationItem] | None = None) -> list[dict]:
    """Return application-level rebate invoice files with item-level fallback."""
    source_snapshot = row.source_snapshot if isinstance(row.source_snapshot, dict) else {}
    invoice_files = source_snapshot.get("invoiceFiles")
    if isinstance(invoice_files, list):
        return [item for item in invoice_files if isinstance(item, dict)]
    legacy_files: list[dict] = []
    seen_keys: set[str] = set()
    for item in item_rows or []:
        for document in item.invoice_files or []:
            if not isinstance(document, dict):
                continue
            document_key = _file_asset_identity(document)
            if document_key and document_key in seen_keys:
                continue
            if document_key:
                seen_keys.add(document_key)
            legacy_files.append(document)
    return legacy_files


def _file_asset_identity(document: dict) -> str:
    """Return a stable comparable identity for one uploaded file asset."""
    return str(document.get("key") or document.get("url") or document.get("name") or "")


def _serialize_rebate_snapshot_item(item: FinanceRebateApplicationItem, channel: SystemOrderChannel | None = None) -> dict[str, Any]:
    """Serialize one rebate item for approval snapshot display."""
    source_snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
    order_snapshot = source_snapshot.get("order") if isinstance(source_snapshot.get("order"), dict) else {}
    base_amount = order_snapshot.get("rebateBaseAmount")
    return {
        "orderNo": item.order_no,
        "studentId": item.student_id,
        "studentName": item.student_name_snapshot,
        "phone": item.phone_snapshot,
        "productName": item.product_name_snapshot,
        "channelName": channel.channel_name if channel else None,
        "channelType": channel.channel_type if channel else None,
        "orderAmount": _to_float(item.order_amount),
        "baseAmount": _to_float(base_amount) if base_amount is not None else _to_float(item.order_amount),
        "defaultRebateAmount": _to_float(item.default_rebate_amount) if item.default_rebate_amount is not None else None,
        "rebateAmount": _to_float(item.rebate_amount),
        "amountModified": item.amount_modified,
        "amountRemark": item.amount_remark,
        "transferScreenshotFiles": item.transfer_screenshot_files or [],
    }


def assert_rebate_file_access(db: Session, application_id: int, key: str, current_user: UnifiedUser) -> None:
    """Validate whether the current user can read one rebate attachment key."""
    application = (
        db.query(FinanceRebateApplication)
        .filter(FinanceRebateApplication.id == application_id, FinanceRebateApplication.is_deleted.is_(False))
        .first()
    )
    if application is None:
        raise AppError("FINANCE-REBATE-NOT_FOUND-001", "返费支出不存在", 404)
    visible_user_ids = _get_scope_user_ids(db, current_user, "finance:rebate-application:view")[1]
    if visible_user_ids is not None and {candidate for candidate in [application.owner_id, application.created_by] if candidate is not None}.isdisjoint(visible_user_ids):
        raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)
    item_rows = _get_rebate_items(db, application.id)
    application_invoice_files = _rebate_application_invoice_files(application, item_rows)
    document_keys = {
        str(document.get("key") or "")
        for document in application_invoice_files
        if isinstance(document, dict)
    }
    document_keys.update({
        str(document.get("key") or "")
        for row in item_rows
        for document in (row.invoice_files or []) + (row.transfer_screenshot_files or [])
        if isinstance(document, dict)
    })
    if key not in document_keys:
        raise AppError("STORAGE-FILE-FORBIDDEN-001", "文件不属于当前业务记录", 403)


def assert_invoice_file_access(db: Session, application_id: int, key: str, current_user: UnifiedUser) -> None:
    """Validate whether the current user can read one invoice attachment key."""
    application = _get_invoice_application_or_404(db, application_id)
    try:
        _assert_related_visible(application.owner_id, application.created_by, _get_scope_user_ids(db, current_user, "finance:invoice-application:detail")[1])
    except AppError:
        request_owner_id = (
            db.query(FinanceInvoiceApprovalRequest.created_by)
            .filter(
                FinanceInvoiceApprovalRequest.id == application.request_id,
                FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            )
            .scalar()
        )
        if request_owner_id != current_user.id:
            raise
    document_keys = {
        str(document.get("key") or "")
        for document in (application.invoice_files or []) + (application.red_flush_files or [])
        if isinstance(document, dict)
    }
    if key not in document_keys:
        raise AppError("STORAGE-FILE-FORBIDDEN-001", "文件不属于当前业务记录", 403)
    set_audit_target("finance_invoice_application", application.id, application.application_no)
    set_audit_content(f"下载开票申请【{application.application_no}】发票文件")
    set_audit_diff({"applicationNo": application.application_no, "fileKey": key})


def _serialize_rebate_application(
    row: FinanceRebateApplication,
    owner_name: str | None,
    finance_processor_name: str | None = None,
    *,
    items: list[FinanceRebateApplicationItem] | None = None,
    channel_map: dict[int, SystemOrderChannel] | None = None,
    student_id_card_map: dict[int, str | None] | None = None,
) -> dict:
    """Serialize one rebate application."""
    item_rows = items or []
    invoice_files = _rebate_application_invoice_files(row, item_rows)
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
        "invoiceFiles": invoice_files,
        "sourceSnapshot": row.source_snapshot or {},
        "items": [_serialize_rebate_item(item, (channel_map or {}).get(item.channel_id), student_id_card_map) for item in item_rows],
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _filter_visible_orders(db: Session, current_user: UnifiedUser, module: str = "crm:c-deal:list"):
    """Return a query limited by related order permissions."""
    query = db.query(COrder).filter(COrder.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, module)
    return _apply_related_scope(query, COrder.owner_id, COrder.created_by, visible_user_ids)


def _filter_operation_scoped_orders(db: Session, current_user: UnifiedUser, permission_code: str, fallback_module: str = "crm:c-deal:list"):
    """Return a C-order query limited by one operation permission's data scope."""
    query = db.query(COrder).filter(COrder.is_deleted.is_(False))
    operation_scope = resolve_operation_data_scope(db, current_user, permission_code, fallback_module)
    visible_user_ids = _scope_visible_user_ids_from_payload(db, current_user, operation_scope)
    return _apply_related_scope(query, COrder.owner_id, COrder.created_by, visible_user_ids)


def _serialize_supplier_account_snapshot(account: SystemSupplierPaymentAccount) -> dict[str, Any]:
    """Build a supplier payment account snapshot for approval and payable records."""
    return {
        "id": account.id,
        "supplierId": account.supplier_id,
        "accountName": account.account_name,
        "taxpayerNo": account.taxpayer_no,
        "accountNo": account.account_no,
        "bankName": account.bank_name,
        "isDefault": bool(account.is_default),
    }


def _format_supplier_account_snapshot(snapshot: dict[str, Any] | None) -> str:
    """Format one supplier payment account snapshot for table display."""
    if not isinstance(snapshot, dict) or not snapshot:
        return "-"
    account_name = snapshot.get("accountName") or snapshot.get("account_name") or "-"
    taxpayer_no = snapshot.get("taxpayerNo") or snapshot.get("taxpayer_no") or "-"
    account_no = snapshot.get("accountNo") or snapshot.get("account_no") or "-"
    bank_name = snapshot.get("bankName") or snapshot.get("bank_name") or "-"
    return f"户名：{account_name}；纳税人识别号：{taxpayer_no}；账户：{account_no}；开户行：{bank_name}"


def _invoice_tax_payload(payload, seller_snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build common invoice tax payload."""
    seller_snapshot = seller_snapshot or {}
    return {
        "invoiceTitle": _normalize_text(payload.invoice_title),
        "titleType": (payload.title_type or "PERSONAL").upper(),
        "taxNo": (_normalize_text(payload.tax_no) or "").upper() or None,
        "personIdNo": _normalize_text(getattr(payload, "person_id_no", None)),
        "invoiceType": (payload.invoice_type or "").upper(),
        "invoiceTypeLabel": INVOICE_TYPE_LABELS.get((payload.invoice_type or "").upper(), payload.invoice_type),
        "buyerAddress": _normalize_text(payload.buyer_address),
        "buyerPhone": _normalize_text(payload.buyer_phone),
        "buyerBankName": _normalize_text(payload.buyer_bank_name),
        "buyerBankAccount": _normalize_text(payload.buyer_bank_account),
        "buyerEmail": _normalize_text(payload.buyer_email),
        "buyerMobile": _normalize_text(payload.buyer_mobile),
        **seller_snapshot,
    }


def _apply_invoice_tax_fields(row, payload, seller_snapshot: dict[str, Any] | None = None) -> None:
    """Copy invoice tax fields into one ORM row."""
    seller_snapshot = seller_snapshot or {}
    row.invoice_title = _normalize_text(payload.invoice_title) or ""
    row.title_type = (payload.title_type or "PERSONAL").upper()
    row.tax_no = (_normalize_text(payload.tax_no) or "").upper() or None
    row.person_id_no = _normalize_text(getattr(payload, "person_id_no", None))
    row.invoice_type = (payload.invoice_type or "").upper()
    row.buyer_address = _normalize_text(payload.buyer_address)
    row.buyer_phone = _normalize_text(payload.buyer_phone)
    row.buyer_bank_name = _normalize_text(payload.buyer_bank_name)
    row.buyer_bank_account = _normalize_text(payload.buyer_bank_account)
    row.buyer_email = _normalize_text(payload.buyer_email)
    row.buyer_mobile = _normalize_text(payload.buyer_mobile)
    row.invoice_subject_id = seller_snapshot.get("invoiceSubjectId") or getattr(payload, "invoice_subject_id", None)
    row.invoice_subject_name = seller_snapshot.get("invoiceSubjectName")
    row.invoice_subject_snapshot = seller_snapshot.get("subjectSnapshot")
    row.seller_tax_no_snapshot = seller_snapshot.get("sellerTaxNo")
    row.seller_address_snapshot = seller_snapshot.get("sellerAddress")
    row.seller_phone_snapshot = seller_snapshot.get("sellerPhone")
    row.seller_bank_name_snapshot = seller_snapshot.get("sellerBankName")
    row.seller_bank_account_snapshot = seller_snapshot.get("sellerBankAccount")


def _build_invoice_request_snapshot(request: FinanceInvoiceApprovalRequest, items: list[FinanceInvoiceApprovalRequestItem]) -> dict[str, Any]:
    """Build approval snapshot for invoice request."""
    source_snapshot = request.source_snapshot if isinstance(request.source_snapshot, dict) else {}
    tax_snapshot = source_snapshot.get("tax") if isinstance(source_snapshot.get("tax"), dict) else {}
    use_item_invoice_info = request.batch_invoice_mode == "INDEPENDENT"
    invoice_items: list[dict[str, Any]] = []
    for item in items:
        item_snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
        invoice_info = item_snapshot.get("invoiceInfo") if isinstance(item_snapshot.get("invoiceInfo"), dict) else {}
        invoice_items.append(
            {
                "itemType": item.item_type,
                "orderNo": item.order_no,
                "ledgerNo": item.ledger_no,
                "ledgerAmount": item_snapshot.get("ledgerAmount"),
                "contractNo": item.contract_no,
                "channelName": item_snapshot.get("channelName"),
                "counterpartyName": item_snapshot.get("counterpartyName"),
                "occurredAt": item_snapshot.get("occurredAt"),
                "studentId": item.student_id,
                "studentName": item.student_name_snapshot,
                "phone": item.phone_snapshot,
                "productName": item.product_name_snapshot,
                "invoiceTitle": invoice_info.get("invoiceTitle") if invoice_info else None,
                "invoiceTypeLabel": INVOICE_TYPE_LABELS.get(invoice_info.get("invoiceType"), invoice_info.get("invoiceType")) if invoice_info else None,
                "remark": item.remark,
                "receivedAmount": _money(item.received_amount),
                "issuedAmount": _money(item.issued_amount),
                "approvingAmount": _money(item.approving_amount),
                "availableAmount": _money(item.available_amount),
                "requestedAmount": _money(item.requested_amount),
            }
        )
    return {
        "requestNo": request.request_no,
        "applicationMode": request.application_mode,
        "batchInvoiceMode": request.batch_invoice_mode,
        "sourceType": request.source_type,
        "sourceNo": request.source_no,
        "invoiceSubjectName": request.invoice_subject_name,
        "invoiceTitle": "每单单独填写" if use_item_invoice_info else request.invoice_title,
        "titleType": "MULTIPLE" if use_item_invoice_info else request.title_type,
        "taxNo": None if use_item_invoice_info else request.tax_no,
        "personIdNo": None if use_item_invoice_info else request.person_id_no,
        "invoiceType": "MULTIPLE" if use_item_invoice_info else request.invoice_type,
        "invoiceTypeLabel": "每单单独填写" if use_item_invoice_info else INVOICE_TYPE_LABELS.get(request.invoice_type, request.invoice_type),
        "receivedAmount": _money(request.received_amount),
        "issuedAmount": _money(request.issued_amount),
        "approvingAmount": _money(request.approving_amount),
        "availableAmount": _money(request.available_amount),
        "requestedAmount": _money(request.requested_amount),
        "advanceInvoice": bool(request.advance_invoice),
        "advanceAmount": _money(request.advance_amount),
        "advanceReason": request.advance_reason,
        "remark": request.remark,
        "invoiceItems": invoice_items,
    }


def _submit_invoice_approval(db: Session, request: FinanceInvoiceApprovalRequest, applicant: UnifiedUser, items: list[FinanceInvoiceApprovalRequestItem]) -> ApprovalInstance:
    """Create one invoice approval instance."""
    definition = (
        db.query(ApprovalDefinition)
        .filter(ApprovalDefinition.biz_type == INVOICE_BIZ_TYPE, ApprovalDefinition.status == "ACTIVE", ApprovalDefinition.is_deleted.is_(False))
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("FINANCE-INVOICE-APPROVAL-001", "未找到启用中的开票审批定义", 400)
    version = db.query(ApprovalDefinitionVersion).filter(ApprovalDefinitionVersion.id == definition.current_version_id).first()
    if version is None:
        raise AppError("FINANCE-INVOICE-APPROVAL-002", "开票审批版本不存在", 400)
    validate_approval_dsl(version.dsl_json)
    title_prefix = "提前开票审批" if request.advance_invoice else "普通开票审批"
    title = f"{title_prefix} - {request.source_no or request.request_no} - ¥{_money(request.requested_amount):.2f}"
    if request.advance_invoice:
        title += f" - 提前¥{_money(request.advance_amount):.2f}"
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type=INVOICE_BIZ_TYPE,
        biz_id=request.id,
        biz_code=request.request_no,
        title=title,
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source="MANUAL",
        snapshot_json=_build_invoice_request_snapshot(request, items),
        variables_json={
            "requestNo": request.request_no,
            "sourceNo": request.source_no,
            "requestedAmount": _money(request.requested_amount),
            "advanceInvoice": bool(request.advance_invoice),
            "advanceAmount": _money(request.advance_amount),
            "sourceType": request.source_type,
            "applicationMode": request.application_mode,
            "applicantDepartmentId": applicant.department_id,
            "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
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
    runtime = _next_runtime_steps(db=db, instance=instance, version=version, current_node_key=start_node["key"], applicant=applicant, operator=applicant)
    _create_action_log(db, instance.id, "SUBMIT", applicant.id, applicant.real_name, None, "RUNNING", request.remark)
    request.approval_instance_id = instance.id
    request.approval_status = "APPROVING" if not runtime["finished"] else "APPROVED"
    request.updated_by = applicant.id
    db.add(request)
    _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=applicant.id)
    return instance


def _request_header_values(payload, seller_snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build normalized invoice request header values."""
    tax_payload = _invoice_tax_payload(payload, seller_snapshot)
    return {
        "invoice_title": tax_payload["invoiceTitle"] or "",
        "title_type": tax_payload["titleType"],
        "tax_no": tax_payload["taxNo"],
        "person_id_no": tax_payload["personIdNo"],
        "invoice_type": tax_payload["invoiceType"],
        "buyer_address": tax_payload["buyerAddress"],
        "buyer_phone": tax_payload["buyerPhone"],
        "buyer_bank_name": tax_payload["buyerBankName"],
        "buyer_bank_account": tax_payload["buyerBankAccount"],
        "buyer_email": tax_payload["buyerEmail"],
        "buyer_mobile": tax_payload["buyerMobile"],
        "invoice_subject_id": tax_payload.get("invoiceSubjectId") or getattr(payload, "invoice_subject_id", None),
        "invoice_subject_name": tax_payload.get("invoiceSubjectName"),
        "invoice_subject_snapshot": tax_payload.get("subjectSnapshot"),
        "seller_tax_no_snapshot": tax_payload.get("sellerTaxNo"),
        "seller_address_snapshot": tax_payload.get("sellerAddress"),
        "seller_phone_snapshot": tax_payload.get("sellerPhone"),
        "seller_bank_name_snapshot": tax_payload.get("sellerBankName"),
        "seller_bank_account_snapshot": tax_payload.get("sellerBankAccount"),
    }


def _camel_invoice_field(field: str) -> str:
    """Return lower-camel alias for one invoice payload field."""
    parts = field.split("_")
    return parts[0] + "".join(part.capitalize() for part in parts[1:])


def _invoice_payload_from_item(base_payload, item: FinanceInvoiceApprovalRequestItem):
    """Build a lightweight payload with per-item invoice info fallback."""
    source_snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
    invoice_info = source_snapshot.get("invoiceInfo") if isinstance(source_snapshot.get("invoiceInfo"), dict) else {}

    class _Payload:
        pass

    payload = _Payload()
    for field in [
        "invoice_title",
        "title_type",
        "tax_no",
        "person_id_no",
        "invoice_type",
        "buyer_address",
        "buyer_phone",
        "buyer_bank_name",
        "buyer_bank_account",
        "buyer_email",
        "buyer_mobile",
        "invoice_subject_id",
    ]:
        camel = _camel_invoice_field(field)
        setattr(payload, field, invoice_info.get(camel, getattr(base_payload, field, None)))
    return payload


def _invoice_info_snapshot(payload) -> dict[str, Any]:
    """Build one serializable invoice info snapshot."""
    return {
        "invoiceTitle": _normalize_text(payload.invoice_title),
        "titleType": (payload.title_type or "PERSONAL").upper(),
        "taxNo": (_normalize_text(payload.tax_no) or "").upper() or None,
        "personIdNo": _normalize_text(getattr(payload, "person_id_no", None)),
        "invoiceType": (payload.invoice_type or "").upper(),
        "buyerAddress": _normalize_text(payload.buyer_address),
        "buyerPhone": _normalize_text(payload.buyer_phone),
        "buyerBankName": _normalize_text(payload.buyer_bank_name),
        "buyerBankAccount": _normalize_text(payload.buyer_bank_account),
        "buyerEmail": _normalize_text(payload.buyer_email),
        "buyerMobile": _normalize_text(payload.buyer_mobile),
    }


def _invoice_info_snapshot_from_order_item(base_payload, payload_item, *, use_base_fallback: bool = True) -> dict[str, Any]:
    """Build per-order invoice info with explicit item values taking priority."""
    fallback = base_payload if use_base_fallback else None
    source = {
        "invoiceTitle": _normalize_text(payload_item.invoice_title) or (fallback and _normalize_text(fallback.invoice_title)),
        "titleType": (payload_item.title_type or (fallback and fallback.title_type) or "PERSONAL").upper(),
        "taxNo": ((_normalize_text(payload_item.tax_no) or (fallback and _normalize_text(fallback.tax_no))) or "").upper() or None,
        "personIdNo": _normalize_text(getattr(payload_item, "person_id_no", None)) or (fallback and _normalize_text(getattr(fallback, "person_id_no", None))),
        "invoiceType": (payload_item.invoice_type or (fallback and fallback.invoice_type) or "").upper(),
        "buyerAddress": _normalize_text(payload_item.buyer_address) or (fallback and _normalize_text(fallback.buyer_address)),
        "buyerPhone": _normalize_text(payload_item.buyer_phone) or (fallback and _normalize_text(fallback.buyer_phone)),
        "buyerBankName": _normalize_text(payload_item.buyer_bank_name) or (fallback and _normalize_text(fallback.buyer_bank_name)),
        "buyerBankAccount": _normalize_text(payload_item.buyer_bank_account) or (fallback and _normalize_text(fallback.buyer_bank_account)),
        "buyerEmail": _normalize_text(payload_item.buyer_email) or (fallback and _normalize_text(fallback.buyer_email)),
        "buyerMobile": _normalize_text(payload_item.buyer_mobile) or (fallback and _normalize_text(fallback.buyer_mobile)),
    }
    return source


def _create_invoice_request(
    db: Session,
    current_user: UnifiedUser,
    payload,
    *,
    application_mode: str,
    batch_invoice_mode: str | None,
    source_type: str,
    source_table: str,
    source_id: int | None,
    source_no: str | None,
    items: list[FinanceInvoiceApprovalRequestItem],
    seller_snapshot: dict[str, Any] | None = None,
    extra_source_snapshot: dict[str, Any] | None = None,
) -> FinanceInvoiceApprovalRequest:
    """Create invoice approval request and attach prepared items."""
    requested_amount = sum((_to_decimal(item.requested_amount) for item in items), Decimal("0.00"))
    received_amount = sum((_to_decimal(item.received_amount) for item in items), Decimal("0.00"))
    issued_amount = sum((_to_decimal(item.issued_amount) for item in items), Decimal("0.00"))
    approving_amount = sum((_to_decimal(item.approving_amount) for item in items), Decimal("0.00"))
    available_amount = sum((_to_decimal(item.available_amount) for item in items), Decimal("0.00"))
    advance_amount = max(requested_amount - max(available_amount, Decimal("0.00")), Decimal("0.00")) if payload.advance_invoice else Decimal("0.00")
    if requested_amount <= Decimal("0"):
        raise AppError("FINANCE-INVOICE-AMOUNT-001", "本次申请金额必须大于0", 400)
    if not payload.advance_invoice:
        for item in items:
            if _to_decimal(item.requested_amount) > _to_decimal(item.available_amount):
                raise AppError("FINANCE-INVOICE-AMOUNT-002", f"【{item.order_no or item.ledger_no or item.source_no}】可开票金额不足", 400)
    if payload.advance_invoice and not _normalize_text(payload.advance_reason):
        raise AppError("FINANCE-INVOICE-ADVANCE-001", "提前开票必须填写原因", 400)
    seller_snapshot = seller_snapshot or {}
    header = _request_header_values(payload, seller_snapshot)
    source_snapshot = {"tax": _invoice_tax_payload(payload, seller_snapshot), "itemCount": len(items)}
    if extra_source_snapshot:
        source_snapshot.update(extra_source_snapshot)
    request = FinanceInvoiceApprovalRequest(
        request_no=_generate_biz_no(db, FinanceInvoiceApprovalRequest, "request_no", "KPSQ"),
        application_mode=application_mode,
        batch_invoice_mode=batch_invoice_mode,
        source_type=source_type,
        source_table=source_table,
        source_id=source_id,
        source_no=source_no,
        order_id=items[0].order_id if len(items) == 1 else None,
        contract_id=items[0].contract_id if len(items) == 1 else None,
        fund_ledger_id=items[0].fund_ledger_id if len(items) == 1 else None,
        enterprise_id=items[0].enterprise_id if items else None,
        customer_id=items[0].customer_id if len(items) == 1 else None,
        student_id=items[0].student_id if len(items) == 1 else None,
        received_amount=float(received_amount),
        issued_amount=float(issued_amount),
        approving_amount=float(approving_amount),
        available_amount=float(available_amount),
        requested_amount=float(requested_amount),
        advance_invoice=bool(payload.advance_invoice),
        advance_amount=float(advance_amount),
        advance_reason=_normalize_text(payload.advance_reason),
        approval_status="PENDING_APPROVAL",
        applicant_id=current_user.id,
        applied_at=_now_iso(),
        owner_id=current_user.id,
        source_snapshot=source_snapshot,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=None if batch_invoice_mode == "INDEPENDENT" else _normalize_text(payload.remark),
        **header,
    )
    db.add(request)
    db.flush()
    for item in items:
        item.request_id = request.id
        item.created_by = current_user.id
        item.updated_by = current_user.id
        db.add(item)
    db.flush()
    return request


def submit_finance_invoice_order_approval_request(db: Session, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create an order invoice approval request."""
    application_mode = payload.application_mode.upper()
    batch_invoice_mode = payload.batch_invoice_mode.upper() if payload.batch_invoice_mode else None
    if application_mode not in {"SINGLE", "BATCH"}:
        raise AppError("FINANCE-INVOICE-MODE-001", "成交订单开票模式不支持", 400)
    if application_mode == "BATCH" and batch_invoice_mode not in {"INDEPENDENT", "UNIFIED"}:
        raise AppError("FINANCE-INVOICE-MODE-002", "批量开票请选择独立开票或统一开票", 400)
    order_ids = [int(item.order_id) for item in payload.items]
    unique_order_ids = sorted(set(order_ids))
    orders = _filter_operation_scoped_orders(db, current_user, C_ORDER_INVOICE_APPLY_PERMISSION).filter(COrder.id.in_(unique_order_ids)).all()
    order_map = {order.id: order for order in orders}
    if len(order_map) != len(unique_order_ids):
        raise AppError("FINANCE-INVOICE-ORDER-404", "存在不可访问或不存在的订单", 404)
    selected_candidates = [
        (payload_item, order_map[int(payload_item.order_id)], _order_invoice_candidate_for_payload_item(db, order_map[int(payload_item.order_id)], payload_item))
        for payload_item in payload.items
    ]
    payload.advance_invoice = bool(payload.advance_invoice) or any(
        _to_decimal(payload_item.requested_amount) > _to_decimal(candidate["availableAmount"])
        for payload_item, _, candidate in selected_candidates
    )
    for payload_item, order, _candidate in selected_candidates:
        if not _normalize_text(payload_item.buyer_mobile):
            payload_item.buyer_mobile = _order_buyer_mobile_for_invoice(db, order)
    if not _normalize_text(getattr(payload, "buyer_mobile", None)) and len(selected_candidates) == 1:
        payload.buyer_mobile = selected_candidates[0][0].buyer_mobile
    subject_id = _assert_single_business_subject(
        {candidate.get("businessSubjectId") for _, _, candidate in selected_candidates}
    )
    seller_snapshot = _invoice_subject_snapshot_from_subject(db, subject_id)
    if batch_invoice_mode == "INDEPENDENT":
        for payload_item in payload.items:
            item_payload = _invoice_payload_from_item(
                payload,
                FinanceInvoiceApprovalRequestItem(
                    source_snapshot={"invoiceInfo": _invoice_info_snapshot_from_order_item(payload, payload_item)}
                ),
            )
            _validate_invoice_tax_fields(item_payload, seller_snapshot)
    else:
        _validate_invoice_tax_fields(payload, seller_snapshot)
    _validate_invoice_subject_for_current_platform(seller_snapshot)
    if payload.advance_invoice:
        if not _normalize_text(payload.advance_reason):
            raise AppError("FINANCE-INVOICE-ADVANCE-001", "提前开票必须填写原因", 400)
    items: list[FinanceInvoiceApprovalRequestItem] = []
    for payload_item, order, candidate in selected_candidates:
        fund_ledger_id = candidate.get("fundLedgerId")
        allocation_id = candidate.get("allocationId")
        item = FinanceInvoiceApprovalRequestItem(
            item_type="ORDER_LEDGER" if fund_ledger_id else "ORDER",
            source_table="finance_fund_ledgers" if fund_ledger_id else "c_orders",
            source_id=fund_ledger_id or order.id,
            source_no=candidate.get("ledgerNo") or order.order_no,
            order_id=order.id,
            order_no=order.order_no,
            student_id=order.student_id,
            student_name_snapshot=order.customer_name,
            phone_snapshot=order.phone,
            customer_id=order.customer_id,
            customer_name_snapshot=order.customer_name,
            product_id=order.product_id,
            product_name_snapshot=order.product_name,
            fund_ledger_id=fund_ledger_id,
            ledger_no=candidate.get("ledgerNo"),
            allocation_id=allocation_id,
            received_amount=candidate["receivedAmount"],
            issued_amount=candidate["issuedAmount"],
            approving_amount=candidate["approvingAmount"],
            available_amount=candidate["availableAmount"],
            requested_amount=float(_to_decimal(payload_item.requested_amount)),
            remark=_normalize_text(payload_item.remark) if batch_invoice_mode == "INDEPENDENT" else None,
            source_snapshot={
                **candidate,
                "invoiceInfo": _invoice_info_snapshot_from_order_item(
                    payload,
                    payload_item,
                    use_base_fallback=batch_invoice_mode != "INDEPENDENT",
                ),
            },
        )
        items.append(item)
    if not payload.advance_invoice:
        for order_id in unique_order_ids:
            order_requested = sum((_to_decimal(item.requested_amount) for item in items if item.order_id == order_id), Decimal("0.00"))
            order = order_map[order_id]
            order_available = max(
                _to_decimal(order.paid_amount) - _sum_invoice_item_amount(db, order_id=order_id) - _sum_invoice_request_amount(db, order_id=order_id),
                Decimal("0.00"),
            )
            if order_requested > order_available:
                raise AppError("FINANCE-INVOICE-AMOUNT-003", f"订单【{order.order_no}】可开票金额不足", 400)
    source_no = items[0].order_no if len(items) == 1 else f"成交订单{len(unique_order_ids)}单{len(items)}笔"
    try:
        request = _create_invoice_request(
            db,
            current_user,
            payload,
            application_mode=application_mode,
            batch_invoice_mode=batch_invoice_mode,
            source_type="C_ORDER" if len(items) == 1 else "C_ORDER_BATCH",
            source_table="c_orders",
            source_id=items[0].order_id if len(items) == 1 else None,
            source_no=source_no,
            items=items,
            seller_snapshot=seller_snapshot,
        )
        instance = _submit_invoice_approval(db, request, current_user, items)
        for item in items:
            _sync_order_invoice_status(db, item.order_id, current_user.id)
        db.commit()
        sync_feishu_approval_instance_after_commit(
            db,
            instance_id=instance.id,
            source="finance_invoice",
        )
    except Exception:
        db.rollback()
        raise
    db.refresh(request)
    set_audit_target("finance_invoice_approval_request", request.id, request.request_no)
    set_audit_content(f"提交开票审批【{request.request_no}】，金额：¥{_money(request.requested_amount)}")
    set_audit_diff({"requestNo": request.request_no, "approvalInstanceId": instance.id, "itemCount": len(items), "requestedAmount": _money(request.requested_amount)})
    return get_finance_invoice_approval_request_detail(db, request.id, current_user)


def submit_finance_invoice_contract_approval_request(db: Session, contract_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create a contract ledger unified invoice approval request."""
    contract = db.query(Contract).filter(Contract.id == contract_id, Contract.is_deleted.is_(False)).first()
    if contract is None:
        raise AppError("FINANCE-INVOICE-CONTRACT-404", "合同不存在", 404)
    _assert_related_visible(contract.owner_id, contract.created_by, _get_scope_user_ids(db, current_user, "crm:contract")[1])
    payload.advance_invoice = False
    _validate_invoice_tax_fields(payload)
    ledger_ids = [int(item.fund_ledger_id) for item in payload.items]
    if len(ledger_ids) != len(set(ledger_ids)):
        raise AppError("FINANCE-INVOICE-SOURCE-DUPLICATE-001", "开票流水来源不能重复选择", 400)
    channel_id = _contract_channel_id(db, contract.id)
    ledger_scope_conditions = [FinanceFundLedger.contract_id == contract.id]
    if channel_id is not None:
        ledger_scope_conditions.append(FinanceFundLedger.channel_id == channel_id)
    ledgers = (
        db.query(FinanceFundLedger)
        .filter(
            FinanceFundLedger.id.in_(ledger_ids),
            FinanceFundLedger.is_deleted.is_(False),
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedger.confirm_status == "CONFIRMED",
            or_(*ledger_scope_conditions),
        )
        .all()
    )
    ledger_map = {ledger.id: ledger for ledger in ledgers}
    if len(ledger_map) != len(set(ledger_ids)):
        raise AppError("FINANCE-INVOICE-LEDGER-404", "存在不可开票或不属于当前合同渠道的收款流水", 404)
    subject_id = _assert_single_business_subject({_invoice_subject_snapshot_from_ledger(db, ledger)["invoiceSubjectId"] for ledger in ledger_map.values()})
    seller_snapshot = _invoice_subject_snapshot_from_subject(db, subject_id)
    _validate_invoice_subject_for_current_platform(seller_snapshot)
    items: list[FinanceInvoiceApprovalRequestItem] = []
    for payload_item in payload.items:
        ledger = ledger_map[int(payload_item.fund_ledger_id)]
        candidate = _direct_ledger_invoice_candidate(db, ledger)
        item = FinanceInvoiceApprovalRequestItem(
            item_type="CHANNEL_LEDGER",
            source_table="finance_fund_ledgers",
            source_id=ledger.id,
            source_no=ledger.ledger_no,
            order_id=None,
            order_no=None,
            contract_id=contract.id,
            contract_no=contract.contract_no,
            fund_ledger_id=ledger.id,
            ledger_no=ledger.ledger_no,
            allocation_id=None,
            enterprise_id=contract.enterprise_id,
            enterprise_name_snapshot=contract.entity_name_snapshot,
            received_amount=candidate["allocatedAmount"],
            issued_amount=candidate["issuedAmount"],
            approving_amount=candidate["approvingAmount"],
            available_amount=candidate["availableAmount"],
            requested_amount=float(_to_decimal(payload_item.requested_amount)),
            source_snapshot=candidate,
        )
        items.append(item)
    try:
        request = _create_invoice_request(
            db,
            current_user,
            payload,
            application_mode="UNIFIED",
            batch_invoice_mode="UNIFIED",
            source_type="CONTRACT_UNIFIED",
            source_table="contracts",
            source_id=contract.id,
            source_no=contract.contract_no,
            items=items,
            seller_snapshot=seller_snapshot,
        )
        instance = _submit_invoice_approval(db, request, current_user, items)
        for item in items:
            if item.order_id:
                _sync_order_invoice_status(db, item.order_id, current_user.id)
        db.commit()
        sync_feishu_approval_instance_after_commit(
            db,
            instance_id=instance.id,
            source="finance_invoice",
        )
    except Exception:
        db.rollback()
        raise
    db.refresh(request)
    set_audit_target("finance_invoice_approval_request", request.id, request.request_no)
    set_audit_content(f"提交渠道合同【{contract.contract_no}】统一开票审批【{request.request_no}】，金额：¥{_money(request.requested_amount)}")
    set_audit_diff({"requestNo": request.request_no, "contractNo": contract.contract_no, "approvalInstanceId": instance.id, "itemCount": len(items), "requestedAmount": _money(request.requested_amount)})
    return get_finance_invoice_approval_request_detail(db, request.id, current_user)


def submit_finance_invoice_channel_approval_request(db: Session, channel_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create a channel ledger unified invoice approval request."""
    channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == channel_id, SystemOrderChannel.is_deleted.is_(False)).first()
    if channel is None:
        raise AppError("FINANCE-INVOICE-CHANNEL-404", "渠道不存在", 404)
    entity = db.query(ContractEntity).filter(ContractEntity.id == channel.entity_id, ContractEntity.is_deleted.is_(False)).first() if channel.entity_id else None
    payload.advance_invoice = False
    _validate_invoice_tax_fields(payload)
    ledger_ids = [int(item.fund_ledger_id) for item in payload.items]
    if len(ledger_ids) != len(set(ledger_ids)):
        raise AppError("FINANCE-INVOICE-SOURCE-DUPLICATE-001", "开票流水来源不能重复选择", 400)
    ledgers = (
        db.query(FinanceFundLedger)
        .filter(
            FinanceFundLedger.id.in_(ledger_ids),
            FinanceFundLedger.channel_id == channel.id,
            FinanceFundLedger.is_deleted.is_(False),
            FinanceFundLedger.direction == "INCOME",
            FinanceFundLedger.confirm_status == "CONFIRMED",
        )
        .all()
    )
    ledger_map = {ledger.id: ledger for ledger in ledgers}
    if len(ledger_map) != len(set(ledger_ids)):
        raise AppError("FINANCE-INVOICE-LEDGER-404", "存在不可开票或不属于当前渠道的收款流水", 404)
    subject_id = _assert_single_business_subject({_invoice_subject_snapshot_from_ledger(db, ledger)["invoiceSubjectId"] for ledger in ledger_map.values()})
    seller_snapshot = _invoice_subject_snapshot_from_subject(db, subject_id)
    _validate_invoice_subject_for_current_platform(seller_snapshot)
    items: list[FinanceInvoiceApprovalRequestItem] = []
    for payload_item in payload.items:
        ledger = ledger_map[int(payload_item.fund_ledger_id)]
        candidate = _direct_ledger_invoice_candidate(db, ledger)
        item = FinanceInvoiceApprovalRequestItem(
            item_type="CHANNEL_LEDGER",
            source_table="finance_fund_ledgers",
            source_id=ledger.id,
            source_no=ledger.ledger_no,
            order_id=None,
            order_no=None,
            contract_id=None,
            contract_no=None,
            fund_ledger_id=ledger.id,
            ledger_no=ledger.ledger_no,
            allocation_id=None,
            enterprise_id=entity.enterprise_id if entity else ledger.enterprise_id,
            enterprise_name_snapshot=entity.entity_name if entity else ledger.counterparty_name,
            received_amount=candidate["allocatedAmount"],
            issued_amount=candidate["issuedAmount"],
            approving_amount=candidate["approvingAmount"],
            available_amount=candidate["availableAmount"],
            requested_amount=float(_to_decimal(payload_item.requested_amount)),
            source_snapshot={
                **candidate,
                "channelId": channel.id,
                "channelCode": channel.channel_code,
                "channelName": channel.channel_name,
            },
        )
        items.append(item)
    try:
        request = _create_invoice_request(
            db,
            current_user,
            payload,
            application_mode="UNIFIED",
            batch_invoice_mode="UNIFIED",
            source_type="CHANNEL_UNIFIED",
            source_table="system_order_channels",
            source_id=channel.id,
            source_no=channel.channel_code,
            items=items,
            seller_snapshot=seller_snapshot,
            extra_source_snapshot={
                "channelId": channel.id,
                "channelCode": channel.channel_code,
                "channelName": channel.channel_name,
            },
        )
        instance = _submit_invoice_approval(db, request, current_user, items)
        db.commit()
        sync_feishu_approval_instance_after_commit(
            db,
            instance_id=instance.id,
            source="finance_invoice",
        )
    except Exception:
        db.rollback()
        raise
    db.refresh(request)
    set_audit_target("finance_invoice_approval_request", request.id, request.request_no)
    set_audit_content(f"提交渠道【{channel.channel_name}】统一开票审批【{request.request_no}】，金额：¥{_money(request.requested_amount)}")
    set_audit_diff({"requestNo": request.request_no, "channelId": channel.id, "channelCode": channel.channel_code, "approvalInstanceId": instance.id, "itemCount": len(items), "requestedAmount": _money(request.requested_amount)})
    return get_finance_invoice_approval_request_detail(db, request.id, current_user)


def _get_invoice_request_items(db: Session, request_id: int) -> list[FinanceInvoiceApprovalRequestItem]:
    """List one invoice approval request's items."""
    return (
        db.query(FinanceInvoiceApprovalRequestItem)
        .filter(FinanceInvoiceApprovalRequestItem.request_id == request_id, FinanceInvoiceApprovalRequestItem.is_deleted.is_(False))
        .order_by(FinanceInvoiceApprovalRequestItem.id.asc())
        .all()
    )


def _serialize_invoice_request_item(row: FinanceInvoiceApprovalRequestItem) -> dict[str, Any]:
    """Serialize one invoice request item."""
    return {
        "id": row.id,
        "requestId": row.request_id,
        "itemType": row.item_type,
        "orderId": row.order_id,
        "orderNo": row.order_no,
        "contractId": row.contract_id,
        "contractNo": row.contract_no,
        "fundLedgerId": row.fund_ledger_id,
        "ledgerNo": row.ledger_no,
        "allocationId": row.allocation_id,
        "studentId": row.student_id,
        "studentNameSnapshot": row.student_name_snapshot,
        "phoneSnapshot": row.phone_snapshot,
        "customerId": row.customer_id,
        "customerNameSnapshot": row.customer_name_snapshot,
        "enterpriseId": row.enterprise_id,
        "enterpriseNameSnapshot": row.enterprise_name_snapshot,
        "productId": row.product_id,
        "productNameSnapshot": row.product_name_snapshot,
        "receivedAmount": _money(row.received_amount),
        "issuedAmount": _money(row.issued_amount),
        "approvingAmount": _money(row.approving_amount),
        "availableAmount": _money(row.available_amount),
        "requestedAmount": _money(row.requested_amount),
        "remark": row.remark,
        "sourceSnapshot": row.source_snapshot or {},
    }


def _serialize_invoice_request(row: FinanceInvoiceApprovalRequest, items: list[FinanceInvoiceApprovalRequestItem] | None = None) -> dict[str, Any]:
    """Serialize one invoice approval request."""
    return {
        "id": row.id,
        "requestNo": row.request_no,
        "applicationMode": row.application_mode,
        "batchInvoiceMode": row.batch_invoice_mode,
        "sourceType": row.source_type,
        "sourceNo": row.source_no,
        "invoiceTitle": row.invoice_title,
        "titleType": row.title_type,
        "taxNo": row.tax_no,
        "personIdNo": row.person_id_no,
        "invoiceSubjectName": row.invoice_subject_name,
        "invoiceType": row.invoice_type,
        "invoiceTypeLabel": INVOICE_TYPE_LABELS.get(row.invoice_type, row.invoice_type),
        "requestedAmount": _money(row.requested_amount),
        "advanceInvoice": bool(row.advance_invoice),
        "advanceAmount": _money(row.advance_amount),
        "advanceReason": row.advance_reason,
        "approvalStatus": row.approval_status,
        "approvalStatusLabel": INVOICE_APPROVAL_STATUS_LABELS.get(row.approval_status, row.approval_status),
        "approvalInstanceId": row.approval_instance_id,
        "applicationId": row.application_id,
        "items": [_serialize_invoice_request_item(item) for item in (items or [])],
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def get_finance_invoice_approval_request_detail(db: Session, request_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Get invoice approval request detail."""
    row = db.query(FinanceInvoiceApprovalRequest).filter(FinanceInvoiceApprovalRequest.id == request_id, FinanceInvoiceApprovalRequest.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("FINANCE-INVOICE-REQUEST-404", "开票审批请求不存在", 404)
    _assert_related_visible(row.owner_id, row.created_by, _get_scope_user_ids(db, current_user, "finance:invoice-application:view")[1])
    return _serialize_invoice_request(row, _get_invoice_request_items(db, row.id))


def _copy_invoice_application_header(application: FinanceInvoiceApplication, request: FinanceInvoiceApprovalRequest) -> None:
    """Copy request header fields into invoice application."""
    for field in [
        "approval_instance_id",
        "application_mode",
        "batch_invoice_mode",
        "source_type",
        "source_table",
        "source_id",
        "source_no",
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
        "invoice_type",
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
        "owner_id",
    ]:
        setattr(application, field, getattr(request, field))


def _create_invoice_application_from_items(
    db: Session,
    request: FinanceInvoiceApprovalRequest,
    items: list[FinanceInvoiceApprovalRequestItem],
    operator_id: int,
) -> FinanceInvoiceApplication:
    """Create one formal invoice application from request items."""
    total_amount = sum((_to_decimal(item.requested_amount) for item in items), Decimal("0.00"))
    application = FinanceInvoiceApplication(
        application_no=_generate_biz_no(db, FinanceInvoiceApplication, "application_no", "KP"),
        request_id=request.id,
        invoice_amount=float(total_amount),
        issued_amount=0,
        status="PENDING_ISSUE",
        source_snapshot={"requestNo": request.request_no, "itemCount": len(items)},
        created_by=operator_id,
        updated_by=operator_id,
        remark=items[0].remark if len(items) == 1 and request.batch_invoice_mode == "INDEPENDENT" else request.remark,
    )
    _copy_invoice_application_header(application, request)
    if len(items) == 1 and request.batch_invoice_mode == "INDEPENDENT":
        item_payload = _invoice_payload_from_item(request, items[0])
        _apply_invoice_tax_fields(
            application,
            item_payload,
            {
                "invoiceSubjectId": request.invoice_subject_id,
                "invoiceSubjectName": request.invoice_subject_name,
                "subjectSnapshot": request.invoice_subject_snapshot,
                "sellerTaxNo": request.seller_tax_no_snapshot,
                "sellerAddress": request.seller_address_snapshot,
                "sellerPhone": request.seller_phone_snapshot,
                "sellerBankName": request.seller_bank_name_snapshot,
                "sellerBankAccount": request.seller_bank_account_snapshot,
            },
        )
    application.student_mobile_snapshot = application.buyer_mobile
    if len(items) == 1:
        application.order_id = items[0].order_id
        application.contract_id = items[0].contract_id
        application.fund_ledger_id = items[0].fund_ledger_id
        application.customer_id = items[0].customer_id
        application.student_id = items[0].student_id
        application.enterprise_id = items[0].enterprise_id
        application.source_table = items[0].source_table
        application.source_id = items[0].source_id
        application.source_no = items[0].source_no
    db.add(application)
    db.flush()
    for request_item in items:
        app_item = FinanceInvoiceApplicationItem(
            application_id=application.id,
            request_item_id=request_item.id,
            item_type=request_item.item_type,
            source_table=request_item.source_table,
            source_id=request_item.source_id,
            source_no=request_item.source_no,
            order_id=request_item.order_id,
            order_no=request_item.order_no,
            contract_id=request_item.contract_id,
            contract_no=request_item.contract_no,
            fund_ledger_id=request_item.fund_ledger_id,
            ledger_no=request_item.ledger_no,
            allocation_id=request_item.allocation_id,
            student_id=request_item.student_id,
            student_name_snapshot=request_item.student_name_snapshot,
            phone_snapshot=request_item.phone_snapshot,
            customer_id=request_item.customer_id,
            customer_name_snapshot=request_item.customer_name_snapshot,
            enterprise_id=request_item.enterprise_id,
            enterprise_name_snapshot=request_item.enterprise_name_snapshot,
            product_id=request_item.product_id,
            product_name_snapshot=request_item.product_name_snapshot,
            invoice_amount=request_item.requested_amount,
            issued_amount=0,
            red_flushed_amount=0,
            source_snapshot=request_item.source_snapshot,
            created_by=operator_id,
            updated_by=operator_id,
            remark=request_item.remark,
        )
        db.add(app_item)
    db.flush()
    return application


def _sync_advance_invoice_receivables(
    db: Session,
    request: FinanceInvoiceApprovalRequest,
    items: list[FinanceInvoiceApprovalRequestItem],
    applications: list[FinanceInvoiceApplication],
    operator: UnifiedUser,
) -> None:
    """Create or update order receivables produced by unpaid advance invoices."""
    if not request.advance_invoice:
        return
    order_ids = sorted({item.order_id for item in items if item.order_id})
    if not order_ids:
        return
    application_refs = [
        {"applicationId": application.id, "applicationNo": application.application_no, "invoiceAmount": _money(application.invoice_amount)}
        for application in applications
    ]
    orders = (
        db.query(COrder)
        .filter(COrder.id.in_(order_ids), COrder.is_deleted.is_(False))
        .all()
    )
    order_map = {order.id: order for order in orders}
    for order_id in order_ids:
        order = order_map.get(order_id)
        if order is None:
            continue
        if _to_decimal(order.paid_amount) >= _to_decimal(order.amount):
            continue
        order_items = [item for item in items if item.order_id == order_id]
        requested_amount = sum((_to_decimal(item.requested_amount) for item in order_items), Decimal("0.00"))
        create_or_update_order_receivable(
            db,
            order,
            operator,
            trigger="ADVANCE_INVOICE_APPROVED",
            approval_instance_id=request.approval_instance_id,
            source_snapshot_extra={
                "advanceInvoice": True,
                "invoiceRequestId": request.id,
                "invoiceRequestNo": request.request_no,
                "invoiceRequestedAmount": float(_money(requested_amount)),
                "invoiceApplications": application_refs,
            },
            remark=request.advance_reason or request.remark,
        )


def _validate_invoice_request_before_convert(db: Session, request: FinanceInvoiceApprovalRequest, items: list[FinanceInvoiceApprovalRequestItem]) -> None:
    """Validate request amounts before converting to applications."""
    if request.advance_invoice:
        return
    for item in items:
        if item.order_id:
            available = max(
                _to_decimal(item.received_amount)
                - _sum_invoice_item_amount(db, order_id=item.order_id)
                - _sum_invoice_request_amount(db, order_id=item.order_id, exclude_request_id=request.id),
                Decimal("0.00"),
            )
        elif item.allocation_id:
            available = max(
                _to_decimal(item.received_amount)
                - _sum_invoice_item_amount(db, allocation_id=item.allocation_id)
                - _sum_invoice_request_amount(db, allocation_id=item.allocation_id, exclude_request_id=request.id),
                Decimal("0.00"),
            )
        elif item.fund_ledger_id:
            linked_order_ids = _ledger_linked_order_ids(db, item.fund_ledger_id)
            available = max(
                _to_decimal(item.received_amount)
                - _sum_contract_ledger_invoice_item_amount(db, item.fund_ledger_id, linked_order_ids)
                - _sum_contract_ledger_invoice_request_amount(db, item.fund_ledger_id, linked_order_ids, exclude_request_id=request.id),
                Decimal("0.00"),
            )
        else:
            available = _to_decimal(item.available_amount)
        if _to_decimal(item.requested_amount) > available:
            raise AppError("FINANCE-INVOICE-CONVERT-AMOUNT-001", f"【{item.order_no or item.ledger_no or item.source_no}】可开票金额不足，无法生成开票申请", 409)


def handle_invoice_approval_finished(db: Session, instance: ApprovalInstance, target_status: str, operator: UnifiedUser) -> None:
    """Apply invoice request business state after approval finishes."""
    request = db.query(FinanceInvoiceApprovalRequest).filter(FinanceInvoiceApprovalRequest.id == instance.biz_id, FinanceInvoiceApprovalRequest.is_deleted.is_(False)).first()
    if request is None:
        return
    items = _get_invoice_request_items(db, request.id)
    if target_status == "REJECTED":
        request.approval_status = "APPROVAL_REJECTED"
    elif target_status == "CANCELED":
        request.approval_status = "CANCELLED"
    elif target_status == "APPROVED":
        try:
            _validate_invoice_request_before_convert(db, request, items)
            if request.application_mode == "BATCH" and request.batch_invoice_mode == "INDEPENDENT":
                applications = [_create_invoice_application_from_items(db, request, [item], operator.id) for item in items]
                request.application_id = applications[0].id if applications else None
            else:
                application = _create_invoice_application_from_items(db, request, items, operator.id)
                applications = [application]
                request.application_id = application.id
            _sync_advance_invoice_receivables(db, request, items, applications, operator)
            from app.services.invoice_platform_service import execute_auto_issue

            for application in applications:
                execute_auto_issue(db, application, operator_id=operator.id)
            request.approval_status = "CONVERTED"
            request.approved_at = _now_iso()
            request.converted_at = _now_iso()
        except AppError as exc:
            request.approval_status = "APPROVED"
            request.source_snapshot = {**(request.source_snapshot or {}), "convertError": exc.message}
    request.updated_by = operator.id
    db.add(request)
    for item in items:
        _sync_order_invoice_status(db, item.order_id, operator.id)


def _get_invoice_application_or_404(db: Session, application_id: int) -> FinanceInvoiceApplication:
    """Fetch one invoice application or raise 404."""
    row = db.query(FinanceInvoiceApplication).filter(FinanceInvoiceApplication.id == application_id, FinanceInvoiceApplication.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("FINANCE-INVOICE-APPLICATION-404", "开票申请不存在", 404)
    return row


def _get_invoice_application_items(db: Session, application_id: int) -> list[FinanceInvoiceApplicationItem]:
    """List one invoice application's items."""
    return (
        db.query(FinanceInvoiceApplicationItem)
        .filter(FinanceInvoiceApplicationItem.application_id == application_id, FinanceInvoiceApplicationItem.is_deleted.is_(False))
        .order_by(FinanceInvoiceApplicationItem.id.asc())
        .all()
    )


def _invoice_item_student_profile_map(db: Session, items: list[FinanceInvoiceApplicationItem]) -> dict[int, dict[str, str | None]]:
    """Return order student profiles used by invoice application items."""
    order_ids = {item.order_id for item in items if item.order_id}
    order_profile_map: dict[int, dict[str, str | None]] = {}
    if order_ids:
        order_rows = (
            db.query(COrder.id, COrder.customer_name, Student.student_name, Student.id_card_no)
            .outerjoin(Student, and_(Student.id == COrder.student_id, Student.is_deleted.is_(False)))
            .filter(COrder.id.in_(order_ids), COrder.is_deleted.is_(False))
            .all()
        )
        order_profile_map = {
            order_id: {"studentName": student_name or customer_name, "idCardNo": id_card_no}
            for order_id, customer_name, student_name, id_card_no in order_rows
        }

    student_ids = {
        item.student_id
        for item in items
        if item.student_id and (not item.order_id or item.order_id not in order_profile_map)
    }
    student_profile_map: dict[int, dict[str, str | None]] = {}
    if student_ids:
        student_rows = (
            db.query(Student.id, Student.student_name, Student.id_card_no)
            .filter(Student.id.in_(student_ids), Student.is_deleted.is_(False))
            .all()
        )
        student_profile_map = {
            student_id: {"studentName": student_name, "idCardNo": id_card_no}
            for student_id, student_name, id_card_no in student_rows
        }

    result: dict[int, dict[str, str | None]] = {}
    for item in items:
        profile = order_profile_map.get(item.order_id) if item.order_id else None
        if profile is None and item.student_id:
            profile = student_profile_map.get(item.student_id)
        if profile is not None:
            result[item.id] = profile
    return result


def _serialize_invoice_application_item(row: FinanceInvoiceApplicationItem, student_profile_map: dict[int, dict[str, str | None]] | None = None) -> dict[str, Any]:
    """Serialize one invoice application item."""
    source_snapshot = row.source_snapshot if isinstance(row.source_snapshot, dict) else {}
    invoice_info = source_snapshot.get("invoiceInfo") if isinstance(source_snapshot.get("invoiceInfo"), dict) else {}
    student_profile = student_profile_map.get(row.id, {}) if student_profile_map else {}
    id_card_no = (
        source_snapshot.get("personIdNo")
        or source_snapshot.get("idCardNo")
        or source_snapshot.get("id_card_no")
        or invoice_info.get("personIdNo")
        or invoice_info.get("idCardNo")
    )
    if not id_card_no:
        id_card_no = student_profile.get("idCardNo")
    student_name_snapshot = student_profile.get("studentName") or row.student_name_snapshot
    return {
        "id": row.id,
        "applicationId": row.application_id,
        "itemType": row.item_type,
        "orderId": row.order_id,
        "orderNo": row.order_no,
        "contractId": row.contract_id,
        "contractNo": row.contract_no,
        "fundLedgerId": row.fund_ledger_id,
        "ledgerNo": row.ledger_no,
        "allocationId": row.allocation_id,
        "studentId": row.student_id,
        "idCardNo": id_card_no,
        "studentNameSnapshot": student_name_snapshot,
        "phoneSnapshot": row.phone_snapshot,
        "productNameSnapshot": row.product_name_snapshot,
        "invoiceAmount": _money(row.invoice_amount),
        "issuedAmount": _money(row.issued_amount),
        "redFlushedAmount": _money(row.red_flushed_amount),
        "remark": row.remark,
        "sourceSnapshot": source_snapshot,
    }


def _invoice_application_file_urls(row: FinanceInvoiceApplication) -> dict[str, str | None]:
    """Return normalized invoice file urls grouped by platform file type."""
    result: dict[str, str | None] = {
        "invoiceFileUrl": None,
        "invoiceImageUrl": None,
        "invoicePdfFileUrl": None,
        "invoiceXmlFileUrl": None,
    }
    file_type_to_key = {
        "FILE": "invoiceFileUrl",
        "IMAGE": "invoiceImageUrl",
        "PDF": "invoicePdfFileUrl",
        "XML": "invoiceXmlFileUrl",
    }
    for file_item in row.invoice_files or []:
        if not isinstance(file_item, dict):
            continue
        url = str(file_item.get("url") or "").strip()
        if not url:
            continue
        source_key = str(file_item.get("sourceKey") or "").strip()
        if source_key in result and not result[source_key]:
            result[source_key] = url
            continue
        normalized_type = str(file_item.get("type") or "").strip().upper()
        target_key = file_type_to_key.get(normalized_type)
        if target_key and not result[target_key]:
            result[target_key] = url
    if row.e_invoice_url and not result["invoicePdfFileUrl"]:
        result["invoicePdfFileUrl"] = row.e_invoice_url
    return result


def _serialize_invoice_application(
    row: FinanceInvoiceApplication,
    items: list[FinanceInvoiceApplicationItem] | None = None,
    student_profile_map: dict[int, dict[str, str | None]] | None = None,
) -> dict[str, Any]:
    """Serialize one invoice application."""
    file_urls = _invoice_application_file_urls(row)
    return {
        "id": row.id,
        "applicationNo": row.application_no,
        "requestId": row.request_id,
        "approvalInstanceId": row.approval_instance_id,
        "applicationMode": row.application_mode,
        "batchInvoiceMode": row.batch_invoice_mode,
        "sourceType": row.source_type,
        "sourceNo": row.source_no,
        "invoiceTitle": row.invoice_title,
        "titleType": row.title_type,
        "taxNo": row.tax_no,
        "personIdNo": row.person_id_no,
        "buyerPhone": row.buyer_phone,
        "buyerMobile": row.buyer_mobile,
        "buyerEmail": row.buyer_email,
        "buyerAddress": row.buyer_address,
        "buyerBankName": row.buyer_bank_name,
        "buyerBankAccount": row.buyer_bank_account,
        "invoiceSubjectName": row.invoice_subject_name,
        "invoiceSubjectSnapshot": row.invoice_subject_snapshot or {},
        "invoiceType": row.invoice_type,
        "invoiceTypeLabel": INVOICE_TYPE_LABELS.get(row.invoice_type, row.invoice_type),
        "invoiceAmount": _money(row.invoice_amount),
        "issuedAmount": _money(row.issued_amount),
        "status": row.status,
        "statusLabel": INVOICE_APPLICATION_STATUS_LABELS.get(row.status, row.status),
        "invoiceNo": row.invoice_no,
        "invoiceCode": row.invoice_code,
        "issuedAt": row.issued_at.isoformat() if row.issued_at else None,
        "invoiceFiles": row.invoice_files or [],
        "externalPlatform": row.external_platform,
        "externalSerialNo": row.external_serial_no,
        "externalRequestId": row.external_request_id,
        "externalStatus": row.external_status,
        "externalErrorCode": row.external_error_code,
        "externalErrorMessage": row.external_error_message,
        "eInvoiceUrl": row.e_invoice_url,
        **file_urls,
        "invoiceQrCode": row.invoice_qr_code,
        "pdfStatus": row.pdf_status,
        "pdfFetchedAt": row.pdf_fetched_at.isoformat() if row.pdf_fetched_at else None,
        "studentMobileSnapshot": row.student_mobile_snapshot,
        "redConfirmUuid": row.red_confirm_uuid,
        "redInfoNo": row.red_info_no,
        "redIssueReason": row.red_issue_reason,
        "redFlushedAmount": _money(row.red_flushed_amount),
        "redFlushStatus": row.red_flush_status,
        "redFlushReason": row.red_flush_reason,
        "redFlushInvoiceNo": row.red_flush_invoice_no,
        "redFlushFiles": row.red_flush_files or [],
        "voidedAt": row.voided_at.isoformat() if row.voided_at else None,
        "voidReason": row.void_reason,
        "exceptionReason": row.exception_reason,
        "remark": row.remark,
        "items": [_serialize_invoice_application_item(item, student_profile_map) for item in (items or [])],
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _serialize_related_invoice_application(row: FinanceInvoiceApplication) -> dict[str, Any]:
    """Serialize one related blue or red invoice record for the detail drawer."""
    return {
        "id": row.id,
        "applicationNo": row.application_no,
        "sourceType": row.source_type,
        "invoiceNo": row.invoice_no,
        "invoiceCode": row.invoice_code,
        "invoiceAmount": _money(row.invoice_amount),
        "status": row.status,
        "statusLabel": INVOICE_APPLICATION_STATUS_LABELS.get(row.status, row.status),
        "issuedAt": row.issued_at.isoformat() if row.issued_at else None,
    }


def _invoice_application_related_records(db: Session, row: FinanceInvoiceApplication) -> dict[str, list[dict[str, Any]]]:
    """Return related blue/red invoice records for one invoice detail."""
    snapshot = row.source_snapshot if isinstance(row.source_snapshot, dict) else {}
    if row.source_type == "RED_FLUSH":
        original_id = snapshot.get("originalApplicationId")
        if not original_id:
            return {"blueInvoices": [], "redInvoices": []}
        blue = db.query(FinanceInvoiceApplication).filter(FinanceInvoiceApplication.id == original_id, FinanceInvoiceApplication.is_deleted.is_(False)).first()
        return {"blueInvoices": [_serialize_related_invoice_application(blue)] if blue else [], "redInvoices": []}
    adjustments = (
        db.query(FinanceInvoiceAdjustmentRecord.id)
        .filter(
            FinanceInvoiceAdjustmentRecord.application_id == row.id,
            FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
            FinanceInvoiceAdjustmentRecord.status == "DONE",
            FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
        )
        .all()
    )
    adjustment_ids = [item.id for item in adjustments]
    if not adjustment_ids:
        return {"blueInvoices": [], "redInvoices": []}
    red_rows = (
        db.query(FinanceInvoiceApplication)
        .filter(
            FinanceInvoiceApplication.source_table == "finance_invoice_adjustment_records",
            FinanceInvoiceApplication.source_id.in_(adjustment_ids),
            FinanceInvoiceApplication.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApplication.created_at.desc(), FinanceInvoiceApplication.id.desc())
        .all()
    )
    return {"blueInvoices": [], "redInvoices": [_serialize_related_invoice_application(item) for item in red_rows]}


def list_finance_invoice_applications(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    source_type: str | None = None,
    status: str | None = None,
    statuses: list[str] | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    issued_from: str | None = None,
    issued_to: str | None = None,
    mine: bool = False,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int, dict[str, int]]:
    """List finance invoice applications."""
    query = db.query(FinanceInvoiceApplication).filter(FinanceInvoiceApplication.is_deleted.is_(False))
    if mine:
        query = query.join(
            FinanceInvoiceApprovalRequest,
            FinanceInvoiceApprovalRequest.id == FinanceInvoiceApplication.request_id,
        ).filter(
            FinanceInvoiceApprovalRequest.created_by == current_user.id,
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
        )
    else:
        query = _apply_related_scope(query, FinanceInvoiceApplication.owner_id, FinanceInvoiceApplication.created_by, _get_scope_user_ids(db, current_user, "finance:invoice-application:view")[1])
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(or_(FinanceInvoiceApplication.application_no.ilike(pattern), FinanceInvoiceApplication.source_no.ilike(pattern), FinanceInvoiceApplication.invoice_title.ilike(pattern), FinanceInvoiceApplication.tax_no.ilike(pattern), FinanceInvoiceApplication.invoice_no.ilike(pattern)))
    if source_type:
        query = query.filter(FinanceInvoiceApplication.source_type == source_type)
    created_start = _parse_datetime(created_from, "申请开始时间")
    if created_start:
        query = query.filter(FinanceInvoiceApplication.created_at >= created_start)
    created_end = _parse_datetime(created_to, "申请结束时间")
    if created_end:
        if len(created_to or "") <= 10:
            query = query.filter(FinanceInvoiceApplication.created_at < created_end + timedelta(days=1))
        else:
            query = query.filter(FinanceInvoiceApplication.created_at <= created_end)
    issued_start = _parse_datetime(issued_from, "开票开始时间")
    if issued_start:
        query = query.filter(FinanceInvoiceApplication.issued_at >= issued_start)
    issued_end = _parse_datetime(issued_to, "开票结束时间")
    if issued_end:
        if len(issued_to or "") <= 10:
            query = query.filter(FinanceInvoiceApplication.issued_at < issued_end + timedelta(days=1))
        else:
            query = query.filter(FinanceInvoiceApplication.issued_at <= issued_end)
    stats_query = query
    stats = {
        "totalCount": stats_query.count(),
        "pendingIssueCount": stats_query.filter(FinanceInvoiceApplication.status == "PENDING_ISSUE").count(),
        "issuedCount": stats_query.filter(FinanceInvoiceApplication.status == "ISSUED").count(),
        "pendingRedFlushCount": stats_query.filter(FinanceInvoiceApplication.status == "PENDING_RED_FLUSH").count(),
        "redFlushedCount": stats_query.filter(FinanceInvoiceApplication.status.in_(["RED_FLUSHED", "PARTIAL_RED_FLUSHED"])).count(),
        "exceptionCount": stats_query.filter(FinanceInvoiceApplication.status == "EXCEPTION").count(),
        "issuedAmount": _money(
            stats_query.with_entities(
                func.coalesce(
                    func.sum(
                        case(
                            (FinanceInvoiceApplication.status == "ISSUED", FinanceInvoiceApplication.issued_amount),
                            (
                                FinanceInvoiceApplication.status == "PARTIAL_RED_FLUSHED",
                                FinanceInvoiceApplication.issued_amount - FinanceInvoiceApplication.red_flushed_amount,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                )
            )
            .scalar()
        ),
        "unissuedAmount": _money(
            stats_query.filter(FinanceInvoiceApplication.status.in_(["PENDING_ISSUE", "PENDING_RED_FLUSH", "EXCEPTION"]))
            .with_entities(func.coalesce(func.sum(FinanceInvoiceApplication.invoice_amount), 0))
            .scalar()
        ),
    }
    if status:
        query = query.filter(FinanceInvoiceApplication.status == status)
    elif statuses:
        query = query.filter(FinanceInvoiceApplication.status.in_([item for item in statuses if item]))
    total = query.count()
    priority_order = case(
        (FinanceInvoiceApplication.status == "PENDING_ISSUE", 0),
        (FinanceInvoiceApplication.status == "EXCEPTION", 1),
        (FinanceInvoiceApplication.status == "PENDING_RED_FLUSH", 2),
        else_=3,
    )
    rows = query.order_by(priority_order.asc(), FinanceInvoiceApplication.created_at.desc(), FinanceInvoiceApplication.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    request_owner_map: dict[int, int | None] = {}
    request_ids = [row.request_id for row in rows if row.request_id]
    if request_ids:
        request_owner_map = {
            request_id: created_by
            for request_id, created_by in db.query(FinanceInvoiceApprovalRequest.id, FinanceInvoiceApprovalRequest.created_by)
            .filter(FinanceInvoiceApprovalRequest.id.in_(request_ids), FinanceInvoiceApprovalRequest.is_deleted.is_(False))
            .all()
        }
    user_map = _get_user_profile_map(db, {created_by for created_by in request_owner_map.values() if created_by})
    return [
        {
            **_serialize_invoice_application(row),
            "applicantId": request_owner_map.get(row.request_id),
            "applicantName": user_map.get(request_owner_map.get(row.request_id) or -1, {}).get("name"),
        }
        for row in rows
    ], total, stats


def get_finance_invoice_application_detail(db: Session, application_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Get finance invoice application detail."""
    row = _get_invoice_application_or_404(db, application_id)
    _assert_related_visible(row.owner_id, row.created_by, _get_scope_user_ids(db, current_user, "finance:invoice-application:detail")[1])
    items = _get_invoice_application_items(db, row.id)
    result = _serialize_invoice_application(row, items, _invoice_item_student_profile_map(db, items))
    request_owner_id = (
        db.query(FinanceInvoiceApprovalRequest.created_by)
        .filter(
            FinanceInvoiceApprovalRequest.id == row.request_id,
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
        )
        .scalar()
    )
    result["applicantId"] = request_owner_id
    if request_owner_id:
        result["applicantName"] = _get_user_profile_map(db, {request_owner_id}).get(request_owner_id, {}).get("name")
    result["relatedInvoices"] = _invoice_application_related_records(db, row)
    return result


def get_my_finance_invoice_application_detail(db: Session, application_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Get detail for one invoice application submitted by the current user."""
    row = _get_invoice_application_or_404(db, application_id)
    request_owner_id = (
        db.query(FinanceInvoiceApprovalRequest.created_by)
        .filter(
            FinanceInvoiceApprovalRequest.id == row.request_id,
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
        )
        .scalar()
    )
    if request_owner_id != current_user.id:
        raise AppError("INVOICE-APPLICATION-FORBIDDEN-001", "只能查看本人提交的发票申请", 403)
    items = _get_invoice_application_items(db, row.id)
    result = _serialize_invoice_application(row, items, _invoice_item_student_profile_map(db, items))
    result["applicantId"] = request_owner_id
    result["applicantName"] = _get_user_profile_map(db, {request_owner_id}).get(request_owner_id, {}).get("name") if request_owner_id else None
    result["relatedInvoices"] = _invoice_application_related_records(db, row)
    return result


def _refresh_invoice_application_subject_snapshot(db: Session, application: FinanceInvoiceApplication) -> None:
    """Refresh one failed invoice application's seller snapshot from current subject config."""
    if not application.invoice_subject_id:
        return
    seller_snapshot = _invoice_subject_snapshot_from_subject(db, application.invoice_subject_id)
    application.invoice_subject_name = seller_snapshot.get("invoiceSubjectName")
    application.invoice_subject_snapshot = seller_snapshot.get("subjectSnapshot")
    application.seller_tax_no_snapshot = seller_snapshot.get("sellerTaxNo")
    application.seller_address_snapshot = seller_snapshot.get("sellerAddress")
    application.seller_phone_snapshot = seller_snapshot.get("sellerPhone")
    application.seller_bank_name_snapshot = seller_snapshot.get("sellerBankName")
    application.seller_bank_account_snapshot = seller_snapshot.get("sellerBankAccount")


def retry_auto_issue_finance_invoice_application(db: Session, application_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Retry one failed automatic invoice issue."""
    application = _get_invoice_application_or_404(db, application_id)
    _assert_related_visible(application.owner_id, application.created_by, _get_scope_user_ids(db, current_user, "finance:invoice-application:retry-auto-issue")[1])
    if application.status not in {"PENDING_ISSUE", "EXCEPTION"} or application.external_status not in {"NOT_SUBMITTED", "FAILED"}:
        raise AppError("INVOICE-RETRY-STATUS-001", "当前开票申请不可重试自动开票", 400)
    from app.services.invoice_platform_service import execute_auto_issue

    _refresh_invoice_application_subject_snapshot(db, application)
    execute_auto_issue(db, application, operator_id=current_user.id)
    db.commit()
    set_audit_target("finance_invoice_application", application.id, application.application_no)
    set_audit_content(f"重试开票申请【{application.application_no}】自动开票")
    set_audit_diff({"applicationNo": application.application_no, "externalStatus": application.external_status})
    return get_finance_invoice_application_detail(db, application.id, current_user)


def retry_auto_red_flush_finance_invoice_application(db: Session, application_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Retry the latest pending refund-triggered red flush."""
    application = _get_invoice_application_or_404(db, application_id)
    _assert_related_visible(application.owner_id, application.created_by, _get_scope_user_ids(db, current_user, "finance:invoice-application:retry-auto-red-flush")[1])
    adjustment = (
        db.query(FinanceInvoiceAdjustmentRecord)
        .filter(
            FinanceInvoiceAdjustmentRecord.application_id == application.id,
            FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
            FinanceInvoiceAdjustmentRecord.status == "PENDING",
            FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceAdjustmentRecord.created_at.desc(), FinanceInvoiceAdjustmentRecord.id.desc())
        .first()
    )
    if adjustment is None:
        raise AppError("INVOICE-RED-RETRY-404", "未找到待重试的自动红冲记录", 404)
    if adjustment.external_status in {"SUBMITTING", "PROCESSING", "SUCCEEDED"}:
        raise AppError("INVOICE-RED-RETRY-STATUS-001", "当前自动红冲正在处理或已经完成，不可重复提交", 409)
    from app.services.invoice_platform_service import execute_auto_red_flush

    adjustment.external_serial_no = None
    adjustment.external_request_id = None
    adjustment.external_error_code = None
    adjustment.external_error_message = None
    adjustment.red_issue_reason = "01"
    application.red_issue_reason = "01"
    execute_auto_red_flush(db, application, adjustment, operator_id=current_user.id)
    db.commit()
    set_audit_target("finance_invoice_application", application.id, application.application_no)
    set_audit_content(f"重试开票申请【{application.application_no}】自动红冲")
    set_audit_diff({"applicationNo": application.application_no, "adjustmentNo": adjustment.adjustment_no, "externalStatus": adjustment.external_status})
    return get_finance_invoice_application_detail(db, application.id, current_user)


def _assert_my_invoice_application(db: Session, application: FinanceInvoiceApplication, current_user: UnifiedUser) -> None:
    """Ensure one invoice application belongs to the current applicant."""
    request_owner_id = (
        db.query(FinanceInvoiceApprovalRequest.created_by)
        .filter(
            FinanceInvoiceApprovalRequest.id == application.request_id,
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
        )
        .scalar()
    )
    if request_owner_id != current_user.id:
        raise AppError("INVOICE-APPLICATION-FORBIDDEN-001", "只能操作本人提交的发票申请", 403)


def _create_reissue_request_item(original_item: FinanceInvoiceApplicationItem, payload) -> FinanceInvoiceApprovalRequestItem:
    """Create one invoice approval request item from an original invoice item."""
    source_snapshot = original_item.source_snapshot if isinstance(original_item.source_snapshot, dict) else {}
    source_snapshot = {**source_snapshot, "invoiceInfo": _invoice_info_snapshot(payload)}
    return FinanceInvoiceApprovalRequestItem(
        item_type=original_item.item_type,
        source_table=original_item.source_table,
        source_id=original_item.source_id,
        source_no=original_item.source_no,
        order_id=original_item.order_id,
        order_no=original_item.order_no,
        contract_id=original_item.contract_id,
        contract_no=original_item.contract_no,
        fund_ledger_id=original_item.fund_ledger_id,
        ledger_no=original_item.ledger_no,
        allocation_id=original_item.allocation_id,
        student_id=original_item.student_id,
        student_name_snapshot=original_item.student_name_snapshot,
        phone_snapshot=original_item.phone_snapshot,
        customer_id=original_item.customer_id,
        customer_name_snapshot=original_item.customer_name_snapshot,
        enterprise_id=original_item.enterprise_id,
        enterprise_name_snapshot=original_item.enterprise_name_snapshot,
        product_id=original_item.product_id,
        product_name_snapshot=original_item.product_name_snapshot,
        received_amount=original_item.invoice_amount,
        issued_amount=0,
        approving_amount=0,
        available_amount=original_item.invoice_amount,
        requested_amount=original_item.invoice_amount,
        source_snapshot=source_snapshot,
        remark=original_item.remark,
    )


def reissue_my_finance_invoice_application(db: Session, application_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Red-flush one issued personal invoice and create a replacement invoice."""
    application = _get_invoice_application_or_404(db, application_id)
    _assert_my_invoice_application(db, application, current_user)
    if application.source_type == "RED_FLUSH" or _to_decimal(application.invoice_amount) <= Decimal("0"):
        raise AppError("INVOICE-REISSUE-SOURCE-001", "红冲发票不可重开", 400)
    if application.source_type not in {"C_ORDER", "C_ORDER_BATCH"}:
        raise AppError("INVOICE-REISSUE-SOURCE-002", "仅支持成交订单发票重开", 400)
    if application.status != "ISSUED":
        raise AppError("INVOICE-REISSUE-STATUS-001", "仅已开票且未红冲的发票可重开", 400)
    remaining = max(_to_decimal(application.issued_amount) - _to_decimal(application.red_flushed_amount), Decimal("0.00"))
    if remaining <= Decimal("0.00") or remaining != _to_decimal(application.issued_amount):
        raise AppError("INVOICE-REISSUE-AMOUNT-001", "当前发票已红冲或部分红冲，不可重开", 400)
    if (application.external_platform or "").upper() != "FAPIAOYUN" or not application.external_serial_no:
        raise AppError("INVOICE-REISSUE-PLATFORM-001", "当前发票不支持自动红冲重开", 400)
    pending_adjustment = (
        db.query(FinanceInvoiceAdjustmentRecord.id)
        .filter(
            FinanceInvoiceAdjustmentRecord.application_id == application.id,
            FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
            FinanceInvoiceAdjustmentRecord.status == "PENDING",
            FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
        )
        .first()
    )
    if pending_adjustment is not None:
        raise AppError("INVOICE-REISSUE-PENDING-001", "当前发票已有进行中的红冲，不可重复重开", 409)
    items = _get_invoice_application_items(db, application.id)
    if not items or any(not item.order_id for item in items):
        raise AppError("INVOICE-REISSUE-ITEM-001", "原发票缺少订单明细，无法重开", 400)
    _validate_invoice_tax_fields(payload, {
        "invoiceSubjectId": application.invoice_subject_id,
        "invoiceSubjectName": application.invoice_subject_name,
        "subjectSnapshot": application.invoice_subject_snapshot,
        "sellerTaxNo": application.seller_tax_no_snapshot,
        "sellerAddress": application.seller_address_snapshot,
        "sellerPhone": application.seller_phone_snapshot,
        "sellerBankName": application.seller_bank_name_snapshot,
        "sellerBankAccount": application.seller_bank_account_snapshot,
    })
    item_amounts = [{"itemId": item.id, "amount": float(_to_decimal(item.issued_amount) - _to_decimal(item.red_flushed_amount))} for item in items]
    reason = _normalize_text(payload.reason) or "用户申请发票重开"
    try:
        application.red_flush_status = "PENDING_RED_FLUSH"
        application.status = "PENDING_RED_FLUSH"
        application.red_flush_reason = reason
        application.red_issue_reason = "01"
        application.updated_by = current_user.id
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no=_generate_biz_no(db, FinanceInvoiceAdjustmentRecord, "adjustment_no", "KPTZ"),
            adjustment_type="RED_FLUSH",
            trigger_type="REISSUE",
            trigger_source_table="finance_invoice_applications",
            trigger_source_no=application.application_no,
            amount=float(remaining),
            original_invoice_no=application.invoice_no,
            reason=reason,
            status="PENDING",
            external_status="NOT_SUBMITTED",
            red_issue_reason="01",
            source_snapshot={"itemAmounts": item_amounts, "reissue": True},
            created_by=current_user.id,
            updated_by=current_user.id,
        )
        db.add(application)
        db.add(adjustment)
        db.flush()
        reissue_items = [_create_reissue_request_item(item, payload) for item in items]
        request = _create_invoice_request(
            db,
            current_user,
            payload,
            application_mode=application.application_mode,
            batch_invoice_mode=application.batch_invoice_mode,
            source_type=application.source_type,
            source_table=application.source_table or "c_orders",
            source_id=application.source_id,
            source_no=application.source_no,
            items=reissue_items,
            seller_snapshot={
                "invoiceSubjectId": application.invoice_subject_id,
                "invoiceSubjectName": application.invoice_subject_name,
                "subjectSnapshot": application.invoice_subject_snapshot,
                "sellerTaxNo": application.seller_tax_no_snapshot,
                "sellerAddress": application.seller_address_snapshot,
                "sellerPhone": application.seller_phone_snapshot,
                "sellerBankName": application.seller_bank_name_snapshot,
                "sellerBankAccount": application.seller_bank_account_snapshot,
            },
            extra_source_snapshot={
                "reissue": True,
                "originalApplicationId": application.id,
                "originalApplicationNo": application.application_no,
                "redFlushAdjustmentId": adjustment.id,
                "redFlushAdjustmentNo": adjustment.adjustment_no,
            },
        )
        request.approval_status = "CONVERTED"
        request.approved_at = _now_iso()
        request.converted_at = _now_iso()
        request.approval_instance_id = application.approval_instance_id
        reissue_application = _create_invoice_application_from_items(db, request, reissue_items, current_user.id)
        reissue_application.approval_instance_id = application.approval_instance_id
        reissue_application.source_snapshot = {
            **(reissue_application.source_snapshot or {}),
            "reissue": True,
            "originalApplicationId": application.id,
            "originalApplicationNo": application.application_no,
            "redFlushAdjustmentId": adjustment.id,
            "redFlushAdjustmentNo": adjustment.adjustment_no,
        }
        request.application_id = reissue_application.id
        for item in items:
            _sync_order_invoice_status(db, item.order_id, current_user.id)
        from app.services.invoice_platform_service import execute_auto_issue, execute_auto_red_flush

        red_record = execute_auto_red_flush(db, application, adjustment, operator_id=current_user.id)
        if (red_record is not None and red_record.status == "FAILED") or adjustment.external_status == "FAILED":
            raise AppError("INVOICE-REISSUE-RED-FLUSH-FAILED", adjustment.external_error_message or "自动红冲提交失败，暂不可重开", 502)
        _refresh_invoice_application_subject_snapshot(db, reissue_application)
        execute_auto_issue(db, reissue_application, operator_id=current_user.id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    set_audit_target("finance_invoice_application", application.id, application.application_no)
    set_audit_content(f"重开发票【{application.application_no}】，自动红冲后生成新开票申请【{reissue_application.application_no}】")
    set_audit_diff({
        "originalApplicationNo": application.application_no,
        "redFlushAdjustmentNo": adjustment.adjustment_no,
        "reissueApplicationNo": reissue_application.application_no,
        "amount": _money(remaining),
        "reason": reason,
    })
    return get_my_finance_invoice_application_detail(db, reissue_application.id, current_user)


def sync_invoice_application_status(db: Session, application_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Synchronize one invoice application status."""
    application = _get_invoice_application_or_404(db, application_id)
    _assert_related_visible(application.owner_id, application.created_by, _get_scope_user_ids(db, current_user, "finance:invoice-application:sync-status")[1])
    pending_red_adjustment = (
        db.query(FinanceInvoiceAdjustmentRecord)
        .filter(
            FinanceInvoiceAdjustmentRecord.application_id == application.id,
            FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
            FinanceInvoiceAdjustmentRecord.status == "PENDING",
            FinanceInvoiceAdjustmentRecord.external_status.in_(["SUBMITTING", "PROCESSING", "FAILED"]),
            FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceAdjustmentRecord.updated_at.desc().nullslast(), FinanceInvoiceAdjustmentRecord.id.desc())
        .first()
    )
    from app.services.invoice_platform_service import sync_invoice_result, sync_red_flush_result, sync_red_invoice_number

    if application.source_table == "finance_invoice_adjustment_records" and application.source_id:
        adjustment = (
            db.query(FinanceInvoiceAdjustmentRecord)
            .filter(
                FinanceInvoiceAdjustmentRecord.id == application.source_id,
                FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
                FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
            )
            .first()
        )
        if adjustment is None:
            raise AppError("INVOICE-RED-SYNC-ADJUSTMENT-404", "未找到红票关联的红冲调整记录", 404)
        blue_application = _get_invoice_application_or_404(db, adjustment.application_id)
        sync_red_invoice_number(db, blue_application, adjustment, operator_id=current_user.id)
        db.commit()
        set_audit_target("finance_invoice_application", application.id, application.application_no)
        set_audit_content(f"同步红冲发票【{application.application_no}】红票号码")
        set_audit_diff({"applicationNo": application.application_no, "externalStatus": application.external_status, "status": application.status})
        return get_finance_invoice_application_detail(db, application.id, current_user)

    if pending_red_adjustment is not None:
        sync_red_flush_result(db, application, pending_red_adjustment, operator_id=current_user.id)
    else:
        done_red_adjustments = (
            db.query(FinanceInvoiceAdjustmentRecord)
            .filter(
                FinanceInvoiceAdjustmentRecord.application_id == application.id,
                FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
                FinanceInvoiceAdjustmentRecord.status == "DONE",
                FinanceInvoiceAdjustmentRecord.external_status == "SUCCEEDED",
                FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
            )
            .order_by(FinanceInvoiceAdjustmentRecord.updated_at.desc().nullslast(), FinanceInvoiceAdjustmentRecord.id.desc())
            .all()
        )
        red_number_synced = False
        for adjustment in done_red_adjustments:
            red_application = (
                db.query(FinanceInvoiceApplication)
                .filter(
                    FinanceInvoiceApplication.source_table == "finance_invoice_adjustment_records",
                    FinanceInvoiceApplication.source_id == adjustment.id,
                    FinanceInvoiceApplication.is_deleted.is_(False),
                )
                .first()
            )
            if red_application is not None and (not red_application.invoice_no or not red_application.e_invoice_url):
                if (red_application.external_platform or application.external_platform or "").upper() == "FAPIAOYUN":
                    continue
                sync_red_invoice_number(db, application, adjustment, operator_id=current_user.id)
                red_number_synced = True
                break
        if not red_number_synced:
            sync_invoice_result(db, application, operator_id=current_user.id)
    db.commit()
    set_audit_target("finance_invoice_application", application.id, application.application_no)
    set_audit_content(f"同步开票申请【{application.application_no}】开票结果")
    set_audit_diff({"applicationNo": application.application_no, "externalStatus": application.external_status, "status": application.status})
    return get_finance_invoice_application_detail(db, application.id, current_user)


def list_invoice_external_records(db: Session, application_id: int, current_user: UnifiedUser) -> list[dict[str, Any]]:
    """List invoice platform call records for one visible invoice application."""
    application = _get_invoice_application_or_404(db, application_id)
    _assert_related_visible(application.owner_id, application.created_by, _get_scope_user_ids(db, current_user, "finance:invoice-application:external-record")[1])
    from app.services.invoice_common import serialize_external_record

    if application.source_table == "finance_invoice_adjustment_records" and application.source_id:
        rows = (
            db.query(FinanceInvoiceExternalRecord)
            .filter(FinanceInvoiceExternalRecord.adjustment_id == application.source_id)
            .order_by(FinanceInvoiceExternalRecord.created_at.desc(), FinanceInvoiceExternalRecord.id.desc())
            .all()
        )
        return [serialize_external_record(row) for row in rows]
    rows = (
        db.query(FinanceInvoiceExternalRecord)
        .filter(FinanceInvoiceExternalRecord.application_id == application.id)
        .order_by(FinanceInvoiceExternalRecord.created_at.desc(), FinanceInvoiceExternalRecord.id.desc())
        .all()
    )
    return [serialize_external_record(row) for row in rows]


def issue_finance_invoice_application(db: Session, application_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Confirm one invoice application as issued."""
    application = _get_invoice_application_or_404(db, application_id)
    if application.status not in {"PENDING_ISSUE", "EXCEPTION"}:
        raise AppError("FINANCE-INVOICE-ISSUE-STATUS-001", "当前开票申请不可确认开票", 400)
    amount = _to_decimal(payload.issued_amount)
    if amount != _to_decimal(application.invoice_amount):
        raise AppError("FINANCE-INVOICE-ISSUE-AMOUNT-001", "一张开票申请必须一次性按申请金额开票", 400)
    duplicate = (
        db.query(FinanceInvoiceApplication.id)
        .filter(
            FinanceInvoiceApplication.invoice_no == payload.invoice_no,
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.id != application.id,
        )
        .first()
    )
    if duplicate:
        raise AppError("FINANCE-INVOICE-ISSUE-NO-001", "发票号码已存在", 409)
    items = _get_invoice_application_items(db, application.id)
    application.invoice_no = _normalize_text(payload.invoice_no)
    application.invoice_code = _normalize_text(payload.invoice_code)
    application.issued_at = _parse_datetime(payload.issued_at, "开票时间")
    application.issued_amount = float(amount)
    application.invoice_files = payload.invoice_files or []
    application.status = "ISSUED"
    application.issuer_id = current_user.id
    application.updated_by = current_user.id
    application.remark = _normalize_text(payload.remark) or application.remark
    db.add(application)
    for item in items:
        item.issued_amount = item.invoice_amount
        item.updated_by = current_user.id
        db.add(item)
    db.flush()
    for item in items:
        _sync_order_invoice_status(db, item.order_id, current_user.id)
    db.commit()
    db.refresh(application)
    set_audit_target("finance_invoice_application", application.id, application.application_no)
    set_audit_content(f"财务确认开票申请【{application.application_no}】已开票，发票号码：{application.invoice_no}，开票金额：¥{_money(application.issued_amount)}")
    set_audit_diff({"applicationNo": application.application_no, "invoiceNo": application.invoice_no, "issuedAmount": _money(application.issued_amount)})
    return get_finance_invoice_application_detail(db, application.id, current_user)


def red_flush_finance_invoice_application(db: Session, application_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Red-flush one issued invoice application."""
    application = _get_invoice_application_or_404(db, application_id)
    if application.status not in {"ISSUED", "PARTIAL_RED_FLUSHED", "PENDING_RED_FLUSH"}:
        raise AppError("FINANCE-INVOICE-RED-STATUS-001", "当前开票申请不可红冲", 400)
    amount = _to_decimal(payload.amount)
    remaining = max(_to_decimal(application.issued_amount) - _to_decimal(application.red_flushed_amount), Decimal("0"))
    if amount > remaining:
        raise AppError("FINANCE-INVOICE-RED-AMOUNT-001", "红冲金额不能超过剩余有效开票金额", 400)
    items = _get_invoice_application_items(db, application.id)
    ratio = amount / remaining if remaining > Decimal("0") else Decimal("0")
    for item in items:
        item_remaining = max(_to_decimal(item.issued_amount) - _to_decimal(item.red_flushed_amount), Decimal("0"))
        item.red_flushed_amount = float(_to_decimal(item.red_flushed_amount) + (item_remaining * ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        item.updated_by = current_user.id
        db.add(item)
    application.red_flushed_amount = float(_to_decimal(application.red_flushed_amount) + amount)
    application.red_flush_status = "RED_FLUSHED" if _to_decimal(application.red_flushed_amount) >= _to_decimal(application.issued_amount) else "PARTIAL_RED_FLUSHED"
    application.status = application.red_flush_status
    application.red_flush_reason = _normalize_text(payload.reason)
    application.red_flush_invoice_no = _normalize_text(payload.red_flush_invoice_no)
    application.red_flush_files = payload.red_flush_files or []
    application.red_flushed_at = _now_iso()
    application.red_flushed_by = current_user.id
    application.updated_by = current_user.id
    adjustment = FinanceInvoiceAdjustmentRecord(
        application_id=application.id,
        adjustment_no=_generate_biz_no(db, FinanceInvoiceAdjustmentRecord, "adjustment_no", "KPTZ"),
        adjustment_type="RED_FLUSH",
        trigger_type=(payload.trigger_type or "MANUAL").upper(),
        amount=float(amount),
        original_invoice_no=application.invoice_no,
        adjustment_invoice_no=application.red_flush_invoice_no,
        reason=application.red_flush_reason,
        files=application.red_flush_files,
        status="DONE",
        processed_at=_now_iso(),
        processed_by=current_user.id,
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(application)
    db.add(adjustment)
    db.query(FinanceInvoiceAdjustmentRecord).filter(
        FinanceInvoiceAdjustmentRecord.application_id == application.id,
        FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
        FinanceInvoiceAdjustmentRecord.status == "PENDING",
        FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
    ).update(
        {
            FinanceInvoiceAdjustmentRecord.status: "DONE",
            FinanceInvoiceAdjustmentRecord.processed_at: _now_iso(),
            FinanceInvoiceAdjustmentRecord.processed_by: current_user.id,
            FinanceInvoiceAdjustmentRecord.updated_by: current_user.id,
        },
        synchronize_session=False,
    )
    db.flush()
    for item in items:
        _sync_order_invoice_status(db, item.order_id, current_user.id)
    db.commit()
    set_audit_target("finance_invoice_application", application.id, application.application_no)
    set_audit_content(f"手动冲红开票申请【{application.application_no}】，红票号码：{application.red_flush_invoice_no}，冲红金额：¥{_money(amount)}")
    set_audit_diff({
        "applicationNo": application.application_no,
        "amount": _money(amount),
        "redFlushInvoiceNo": application.red_flush_invoice_no,
        "reason": application.red_flush_reason,
    })
    return get_finance_invoice_application_detail(db, application.id, current_user)


def online_red_flush_finance_invoice_application(db: Session, application_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Submit one issued invoice application to the online invoice platform for red-flush."""
    application = _get_invoice_application_or_404(db, application_id)
    _assert_related_visible(application.owner_id, application.created_by, _get_scope_user_ids(db, current_user, "finance:invoice-application:red-flush")[1])
    if application.status not in {"ISSUED", "PARTIAL_RED_FLUSHED"}:
        raise AppError("FINANCE-INVOICE-ONLINE-RED-STATUS-001", "当前开票申请不可发起线上红冲", 400)
    if (application.external_platform or "").upper() != "FAPIAOYUN":
        raise AppError("FINANCE-INVOICE-ONLINE-RED-PLATFORM-001", "仅发票云线上开票支持发起线上红冲", 400)
    if not application.external_serial_no:
        raise AppError("FINANCE-INVOICE-ONLINE-RED-SERIAL-001", "当前发票缺少发票云流水号，无法发起线上红冲", 400)
    amount = _to_decimal(payload.amount)
    remaining = max(_to_decimal(application.issued_amount) - _to_decimal(application.red_flushed_amount), Decimal("0"))
    if amount > remaining:
        raise AppError("FINANCE-INVOICE-ONLINE-RED-AMOUNT-001", "红冲金额不能超过剩余有效开票金额", 400)
    pending_adjustment = (
        db.query(FinanceInvoiceAdjustmentRecord.id)
        .filter(
            FinanceInvoiceAdjustmentRecord.application_id == application.id,
            FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
            FinanceInvoiceAdjustmentRecord.status == "PENDING",
            FinanceInvoiceAdjustmentRecord.external_status.in_(["NOT_SUBMITTED", "SUBMITTING", "PROCESSING"]),
            FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
        )
        .first()
    )
    if pending_adjustment is not None:
        raise AppError("FINANCE-INVOICE-ONLINE-RED-PENDING-001", "当前发票已有进行中的线上红冲，请勿重复提交", 409)
    items = _get_invoice_application_items(db, application.id)
    item_amounts: list[dict[str, Any]] = []
    remaining_to_allocate = amount
    eligible_items = [
        item
        for item in items
        if _to_decimal(item.issued_amount) - _to_decimal(item.red_flushed_amount) > Decimal("0")
    ]
    total_item_remaining = sum(
        (_to_decimal(item.issued_amount) - _to_decimal(item.red_flushed_amount) for item in eligible_items),
        Decimal("0.00"),
    )
    for index, item in enumerate(eligible_items):
        item_remaining = _to_decimal(item.issued_amount) - _to_decimal(item.red_flushed_amount)
        item_amount = (
            remaining_to_allocate
            if index == len(eligible_items) - 1
            else min((amount * item_remaining / total_item_remaining).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), remaining_to_allocate)
        )
        if item_amount > Decimal("0"):
            item_amounts.append({"itemId": item.id, "amount": float(item_amount)})
            remaining_to_allocate -= item_amount
    application.red_flush_status = "PENDING_RED_FLUSH"
    application.status = "PENDING_RED_FLUSH"
    application.red_flush_reason = _normalize_text(payload.reason)
    application.red_issue_reason = "01"
    application.updated_by = current_user.id
    adjustment = FinanceInvoiceAdjustmentRecord(
        application_id=application.id,
        adjustment_no=_generate_biz_no(db, FinanceInvoiceAdjustmentRecord, "adjustment_no", "KPTZ"),
        adjustment_type="RED_FLUSH",
        trigger_type="MANUAL_ONLINE",
        amount=float(amount),
        original_invoice_no=application.invoice_no,
        reason=application.red_flush_reason,
        status="PENDING",
        external_status="NOT_SUBMITTED",
        red_issue_reason="01",
        source_snapshot={"itemAmounts": item_amounts},
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(application)
    db.add(adjustment)
    db.flush()
    from app.services.invoice_platform_service import execute_auto_red_flush

    execute_auto_red_flush(db, application, adjustment, operator_id=current_user.id)
    db.commit()
    set_audit_target("finance_invoice_application", application.id, application.application_no)
    set_audit_content(f"发起开票申请【{application.application_no}】线上红冲，红冲金额：¥{_money(amount)}")
    set_audit_diff({"applicationNo": application.application_no, "amount": _money(amount), "adjustmentNo": adjustment.adjustment_no, "externalStatus": adjustment.external_status})
    return get_finance_invoice_application_detail(db, application.id, current_user)


def void_finance_invoice_application(db: Session, application_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Void one issued invoice application."""
    application = _get_invoice_application_or_404(db, application_id)
    if application.status != "ISSUED":
        raise AppError("FINANCE-INVOICE-VOID-STATUS-001", "当前开票申请不可作废", 400)
    items = _get_invoice_application_items(db, application.id)
    application.status = "VOIDED"
    application.void_reason = _normalize_text(payload.reason)
    application.voided_at = _now_iso()
    application.voided_by = current_user.id
    application.red_flushed_amount = application.issued_amount
    application.updated_by = current_user.id
    for item in items:
        item.red_flushed_amount = item.issued_amount
        item.updated_by = current_user.id
        db.add(item)
    adjustment = FinanceInvoiceAdjustmentRecord(
        application_id=application.id,
        adjustment_no=_generate_biz_no(db, FinanceInvoiceAdjustmentRecord, "adjustment_no", "KPTZ"),
        adjustment_type="VOID",
        trigger_type="MANUAL",
        amount=application.issued_amount,
        original_invoice_no=application.invoice_no,
        reason=application.void_reason,
        files=payload.files or [],
        status="DONE",
        processed_at=_now_iso(),
        processed_by=current_user.id,
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(application)
    db.add(adjustment)
    db.flush()
    for item in items:
        _sync_order_invoice_status(db, item.order_id, current_user.id)
    db.commit()
    set_audit_target("finance_invoice_application", application.id, application.application_no)
    set_audit_content(f"作废开票申请【{application.application_no}】，发票号码：{application.invoice_no}")
    set_audit_diff({"applicationNo": application.application_no, "invoiceNo": application.invoice_no, "reason": application.void_reason})
    return get_finance_invoice_application_detail(db, application.id, current_user)


def _auto_red_flush_order_invoices(
    db: Session,
    *,
    order_id: int,
    amount: object,
    reason: str,
    trigger_type: str,
    trigger_source_table: str | None,
    trigger_source_no: str | None,
    audit_content: str,
    operator: UnifiedUser,
) -> set[int]:
    """Automatically create and execute red-flush tasks for one order."""
    remaining = _to_decimal(amount)
    if remaining <= Decimal("0"):
        return set()
    rows = (
        db.query(FinanceInvoiceApplicationItem, FinanceInvoiceApplication)
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.order_id == order_id,
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(["ISSUED", "PARTIAL_RED_FLUSHED", "PENDING_RED_FLUSH"]),
        )
        .order_by(FinanceInvoiceApplication.issued_at.asc().nullsfirst(), FinanceInvoiceApplication.id.asc())
        .all()
    )
    touched_application_ids: set[int] = set()
    grouped: list[tuple[FinanceInvoiceApplication, list[FinanceInvoiceApplicationItem]]] = []
    for item, application in rows:
        if grouped and grouped[-1][0].id == application.id:
            grouped[-1][1].append(item)
        else:
            grouped.append((application, [item]))
    for application, items in grouped:
        if remaining <= Decimal("0"):
            break
        if application.status == "PENDING_RED_FLUSH":
            continue
        item_amounts: list[dict[str, Any]] = []
        mark_amount = Decimal("0.00")
        for item in items:
            if remaining <= Decimal("0"):
                break
            item_remaining = max(_to_decimal(item.issued_amount) - _to_decimal(item.red_flushed_amount), Decimal("0"))
            if item_remaining <= Decimal("0"):
                continue
            item_mark_amount = min(item_remaining, remaining)
            item_amounts.append({"itemId": item.id, "amount": float(item_mark_amount)})
            mark_amount += item_mark_amount
            remaining -= item_mark_amount
        if mark_amount <= Decimal("0.00"):
            continue
        application.red_flush_status = "PENDING_RED_FLUSH"
        application.status = "PENDING_RED_FLUSH"
        application.red_flush_reason = reason
        application.red_issue_reason = "01"
        application.updated_by = operator.id
        db.add(application)
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no=_generate_biz_no(db, FinanceInvoiceAdjustmentRecord, "adjustment_no", "KPTZ"),
            adjustment_type="RED_FLUSH",
            trigger_type=trigger_type,
            trigger_source_table=trigger_source_table,
            trigger_source_no=trigger_source_no,
            amount=float(mark_amount),
            original_invoice_no=application.invoice_no,
            reason=application.red_flush_reason,
            status="PENDING",
            external_status="NOT_SUBMITTED",
            red_issue_reason="01",
            source_snapshot={"itemAmounts": item_amounts},
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(adjustment)
        db.flush()
        from app.services.invoice_platform_service import execute_auto_red_flush

        execute_auto_red_flush(db, application, adjustment, operator_id=operator.id)
        touched_application_ids.add(application.id)
    if touched_application_ids:
        _sync_order_invoice_status(db, order_id, operator.id)
        set_audit_target("c_order", order_id, trigger_source_no)
        set_audit_content(audit_content)
        set_audit_diff({"orderId": order_id, "triggerType": trigger_type, "triggerSourceNo": trigger_source_no, "pendingRedFlushApplicationIds": sorted(touched_application_ids)})
    return touched_application_ids


def auto_adjust_invoices_after_refund(db: Session, *, order_id: int, refund_amount: object, refund_application_no: str | None, operator: UnifiedUser) -> None:
    """Automatically create and execute refund-triggered invoice red-flush tasks."""
    _auto_red_flush_order_invoices(
        db,
        order_id=order_id,
        amount=refund_amount,
        reason=f"学员退费自动红冲，退费申请：{refund_application_no or '-'}",
        trigger_type="REFUND",
        trigger_source_table="finance_refund_applications",
        trigger_source_no=refund_application_no,
        audit_content=f"学员退费后自动执行订单发票红冲，退费申请：{refund_application_no or '-'}",
        operator=operator,
    )


def auto_adjust_invoices_after_order_cancel(db: Session, *, order: COrder, reason: str | None, operator: UnifiedUser) -> set[int]:
    """Automatically red-flush issued invoices after an unpaid order is canceled."""
    amount = _sum_invoice_item_amount(db, order_id=order.id)
    return _auto_red_flush_order_invoices(
        db,
        order_id=order.id,
        amount=amount,
        reason=f"订单取消自动红冲，取消原因：{_normalize_text(reason) or '-'}",
        trigger_type="ORDER_CANCEL",
        trigger_source_table="c_orders",
        trigger_source_no=order.order_no,
        audit_content=f"订单【{order.order_no}】取消后自动执行发票红冲",
        operator=operator,
    )


def _student_material_snapshot(order: COrder) -> dict[str, Any]:
    """Return the student material snapshot carried by one order."""
    return order.student_material_snapshot if isinstance(order.student_material_snapshot, dict) else {}


def _gender_display(value: object | None) -> str | None:
    """Normalize common gender values to Chinese display text."""
    text = str(value or "").strip()
    if not text:
        return None
    mapping = {
        "1": "男",
        "M": "男",
        "MALE": "男",
        "男": "男",
        "2": "女",
        "F": "女",
        "FEMALE": "女",
        "女": "女",
        "0": "未知",
        "UNKNOWN": "未知",
    }
    return mapping.get(text.upper(), text)


def _active_supplier_expense_order_ids(db: Session) -> set[int]:
    """Return order ids that already have active supplier expense or application rows."""
    expense_rows = (
        db.query(FinanceSupplierExpense.order_id)
        .filter(FinanceSupplierExpense.is_deleted.is_(False), FinanceSupplierExpense.order_id.isnot(None))
        .all()
    )
    application_rows = (
        db.query(FinanceSupplierExpenseApplicationItem.order_id)
        .join(FinanceSupplierExpenseApplication, FinanceSupplierExpenseApplicationItem.application_id == FinanceSupplierExpenseApplication.id)
        .filter(
            FinanceSupplierExpenseApplicationItem.is_deleted.is_(False),
            FinanceSupplierExpenseApplication.is_deleted.is_(False),
            FinanceSupplierExpenseApplication.approval_status.in_(["PENDING_APPROVAL", "APPROVING", "APPROVED"]),
        )
        .all()
    )
    return {int(row[0]) for row in expense_rows + application_rows if row[0] is not None}


def _is_supplier_expense_candidate(order: COrder) -> bool:
    """Return whether an order has reached supplier expense application conditions."""
    if not order.supplier_id or order.supplier_price_snapshot is None:
        return False
    if order.order_effect_status and order.order_effect_status != "VALID":
        return False
    if order.payment_status in {"PAID", "FREE_SERVICE"}:
        return True
    if _money(order.paid_amount) > 0:
        return True
    if order.service_first and order.service_first_approval_status == "APPROVED":
        return True
    if order.free_service_approval_status == "APPROVED":
        return True
    if order.fund_ledger_id and order.fund_ledger_approval_status in {None, "APPROVED"}:
        return True
    return False


def _serialize_supplier_expense_candidate(order: COrder, supplier: SystemSupplier | None, default_account: SystemSupplierPaymentAccount | None) -> dict[str, Any]:
    """Serialize one supplier expense candidate order."""
    student_snapshot = _student_material_snapshot(order)
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "studentId": order.student_id,
        "customerId": order.customer_id,
        "customerName": order.customer_name,
        "phone": order.phone,
        "gender": student_snapshot.get("sexLabel") or _gender_display(student_snapshot.get("sex") or student_snapshot.get("gender")),
        "idCardNo": student_snapshot.get("idCardNo") or student_snapshot.get("id_card_no"),
        "productId": order.product_id,
        "productName": order.product_name,
        "orderAmount": _money(order.amount),
        "paidAmount": _money(order.paid_amount),
        "supplierId": order.supplier_id,
        "supplierName": order.supplier_name_snapshot or (supplier.supplier_name if supplier else None),
        "supplierProductPriceId": order.supplier_product_price_id,
        "supplierProductName": order.supplier_product_name_snapshot,
        "defaultPayableAmount": _money(order.supplier_price_snapshot),
        "defaultAccountId": default_account.id if default_account else None,
        "defaultAccountName": default_account.account_name if default_account else None,
        "paidAt": order.paid_at,
        "createdAt": order.created_at.isoformat() if order.created_at else None,
    }


def list_finance_supplier_expense_application_candidates(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    supplier_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List candidate orders for supplier expense applications."""
    query = _filter_visible_orders(db, current_user, "education:student-order:menu").filter(COrder.supplier_id.isnot(None), COrder.supplier_price_snapshot.isnot(None))
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                COrder.order_no.ilike(pattern),
                COrder.customer_name.ilike(pattern),
                COrder.phone.ilike(pattern),
                COrder.product_name.ilike(pattern),
                COrder.supplier_name_snapshot.ilike(pattern),
            )
        )
    if supplier_id:
        query = query.filter(COrder.supplier_id == supplier_id)
    active_order_ids = _active_supplier_expense_order_ids(db)
    if active_order_ids:
        query = query.filter(~COrder.id.in_(active_order_ids))
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).all()
    filtered_rows = [row for row in rows if _is_supplier_expense_candidate(row)]
    total = len(filtered_rows)
    page_rows = filtered_rows[(page - 1) * page_size : page * page_size]
    supplier_ids = {row.supplier_id for row in page_rows if row.supplier_id}
    suppliers = {
        row.id: row
        for row in db.query(SystemSupplier).filter(SystemSupplier.id.in_(list(supplier_ids) or [-1]), SystemSupplier.is_deleted.is_(False)).all()
    }
    default_accounts = {
        row.supplier_id: row
        for row in db.query(SystemSupplierPaymentAccount)
        .filter(
            SystemSupplierPaymentAccount.supplier_id.in_(list(supplier_ids) or [-1]),
            SystemSupplierPaymentAccount.is_deleted.is_(False),
            SystemSupplierPaymentAccount.status == "ACTIVE",
            SystemSupplierPaymentAccount.is_default.is_(True),
        )
        .all()
    }
    return [_serialize_supplier_expense_candidate(row, suppliers.get(row.supplier_id), default_accounts.get(row.supplier_id)) for row in page_rows], total


def _appraisal_fee_item_query(db: Session):
    """Return the base query for active order appraisal fee items."""
    return db.query(COrderFeeItem).filter(
        COrderFeeItem.is_deleted.is_(False),
        COrderFeeItem.component_type == "APPRAISAL_FEE",
        COrderFeeItem.payable_required.is_(True),
    )


def _appraisal_fee_config_amounts(db: Session, product_ids: list[int]) -> dict[int, Decimal]:
    """Return current active appraisal fee config amounts keyed by product id."""
    if not product_ids:
        return {}
    rows = (
        db.query(CourseProductFeeComponent)
        .filter(
            CourseProductFeeComponent.product_id.in_(product_ids),
            CourseProductFeeComponent.component_type == "APPRAISAL_FEE",
            CourseProductFeeComponent.payable_required.is_(True),
            CourseProductFeeComponent.status == "ACTIVE",
            CourseProductFeeComponent.is_deleted.is_(False),
        )
        .order_by(CourseProductFeeComponent.product_id.asc(), CourseProductFeeComponent.id.asc())
        .all()
    )
    result: dict[int, Decimal] = {}
    for row in rows:
        if row.product_id not in result and row.amount is not None:
            result[row.product_id] = _money(row.amount)
    return result


def _candidate_appraisal_fee_amount(order: COrder, fee_item: COrderFeeItem | None, configured_amounts: dict[int, Decimal]) -> Decimal:
    """Return the appraisal fee amount that should be used for one payout candidate."""
    if order.product_id and order.product_id in configured_amounts:
        return configured_amounts[order.product_id]
    return _money(fee_item.amount if fee_item else 0)


def _latest_exam_arrangements_by_order(db: Session, order_ids: list[int]) -> dict[int, EducationExamArrangement]:
    """Return latest exam arrangement rows keyed by order id."""
    if not order_ids:
        return {}
    rows = (
        db.query(EducationExamArrangement)
        .filter(EducationExamArrangement.order_id.in_(order_ids))
        .order_by(
            EducationExamArrangement.order_id.asc(),
            EducationExamArrangement.round_no.desc(),
            EducationExamArrangement.payment_no.desc(),
            EducationExamArrangement.attempt_no.desc(),
            EducationExamArrangement.updated_at.desc().nullslast(),
            EducationExamArrangement.id.desc(),
        )
        .all()
    )
    result: dict[int, EducationExamArrangement] = {}
    for row in rows:
        if row.order_id and row.order_id not in result:
            result[row.order_id] = row
    return result


def _receipt_account_subject_id(db: Session, receipt_account_id: int | None) -> int | None:
    """Return the business subject id configured on one active receipt account."""
    if receipt_account_id is None:
        return None
    account = (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.id == receipt_account_id,
            SystemReceiptAccount.is_deleted.is_(False),
            SystemReceiptAccount.status == "ACTIVE",
        )
        .first()
    )
    if account is None:
        return None
    return account.business_subject_id


def _receipt_account_subject_id_from_snapshot(snapshot: dict | None) -> int | None:
    """Return the business subject id stored in one receipt account snapshot."""
    if not isinstance(snapshot, dict):
        return None
    value = snapshot.get("businessSubjectId") or snapshot.get("business_subject_id")
    try:
        return int(value) if value else None
    except (TypeError, ValueError):
        return None


def _coerce_mapping(value: Any) -> dict[str, Any]:
    """Return a dict for JSON-like mapping values."""
    return value if isinstance(value, dict) else {}


def _receipt_account_subject_id_from_ledger(db: Session, ledger: FinanceFundLedger) -> int | None:
    """Return the business subject id resolved from one fund ledger's receipt account."""
    raw_payload = _coerce_mapping(ledger.raw_payload)
    subject_id = _receipt_account_subject_id(db, raw_payload.get("receiptAccountId") or raw_payload.get("receipt_account_id"))
    if subject_id:
        return subject_id
    account_name = _normalize_text(ledger.account_name)
    if not account_name:
        return None
    rows = (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.account_name == account_name,
            SystemReceiptAccount.is_deleted.is_(False),
            SystemReceiptAccount.status == "ACTIVE",
        )
        .all()
    )
    if ledger.account_no_masked:
        rows = [row for row in rows if row.account_no_masked == ledger.account_no_masked]
    subject_ids = {int(row.business_subject_id) for row in rows if row.business_subject_id}
    if len(subject_ids) > 1:
        raise AppError("FINANCE-APPRAISAL-SUBJECT-003", f"订单收款流水【{ledger.ledger_no}】到账账户匹配到多个主体，请先补齐账号后再申请鉴定费支出", 400)
    return next(iter(subject_ids)) if subject_ids else None


def _payment_subject_id_from_order_receipts(db: Session, order: COrder) -> int | None:
    """Return the unique business subject id from one order's receipt account or ledgers."""
    subject_ids: set[int] = set()
    for subject_id in (
        _receipt_account_subject_id(db, order.receipt_account_id),
        _receipt_account_subject_id_from_snapshot(order.receipt_account_snapshot),
    ):
        if subject_id:
            subject_ids.add(int(subject_id))
    ledgers = (
        db.query(FinanceFundLedger)
        .outerjoin(FinanceFundLedgerAllocation, FinanceFundLedgerAllocation.fund_ledger_id == FinanceFundLedger.id)
        .filter(
            FinanceFundLedger.is_deleted.is_(False),
            FinanceFundLedger.direction == "INCOME",
            or_(
                FinanceFundLedger.id == order.fund_ledger_id,
                FinanceFundLedger.order_id == order.id,
                and_(
                    FinanceFundLedgerAllocation.target_type == "C_ORDER",
                    FinanceFundLedgerAllocation.target_id == order.id,
                    FinanceFundLedgerAllocation.is_deleted.is_(False),
                ),
            ),
        )
        .all()
    )
    for ledger in ledgers:
        subject_id = _receipt_account_subject_id_from_ledger(db, ledger)
        if subject_id:
            subject_ids.add(int(subject_id))
    if len(subject_ids) > 1:
        raise AppError("FINANCE-APPRAISAL-SUBJECT-004", "订单关联的收款主体不一致，请先拆分或修正订单收款记录", 400)
    return next(iter(subject_ids)) if subject_ids else None


def _payment_subject_id_from_order_payments(db: Session, order_id: int) -> int | None:
    """Return the unique business subject id used by one order's online payments."""
    payment_orders = (
        db.query(CPaymentOrder)
        .filter(CPaymentOrder.order_id == order_id)
        .order_by(CPaymentOrder.paid_at.desc().nullslast(), CPaymentOrder.id.desc())
        .all()
    )
    subject_ids = {int(subject_id) for subject_id in (_payment_order_subject_id(db, row) for row in payment_orders) if subject_id}
    if len(subject_ids) > 1:
        raise AppError("FINANCE-APPRAISAL-SUBJECT-002", "订单关联的支付主体不一致，请先拆分或修正订单支付记录", 400)
    return next(iter(subject_ids)) if subject_ids else None


def _payment_subject_snapshot_for_order(db: Session, order: COrder) -> dict[str, Any] | None:
    """Resolve the business subject used by one order for appraisal payout grouping."""
    subject_id = _payment_subject_id_from_order_payments(db, order.id) or _payment_subject_id_from_order_receipts(db, order)
    if subject_id is None:
        return None
    subject = (
        db.query(SystemInvoiceSubject)
        .filter(SystemInvoiceSubject.id == subject_id, SystemInvoiceSubject.is_deleted.is_(False))
        .first()
    )
    return {"id": subject_id, "name": subject.subject_name if subject else None}


def _candidate_exam_site(arrangement: EducationExamArrangement | None) -> str | None:
    """Return the exam site text for one appraisal candidate."""
    return _normalize_text(arrangement.exam_site if arrangement else None)


def _appraisal_order_payload(
    order: COrder,
    student: Student | None,
    fee_item: COrderFeeItem | None,
    arrangement: EducationExamArrangement | None,
    *,
    appraisal_org_name: str | None,
    business_subject: dict[str, Any] | None,
    fee_amount: Decimal | None = None,
    eligible: bool,
    reason: str | None = None,
) -> dict[str, Any]:
    """Serialize one appraisal payout candidate row."""
    return {
        "sourceType": "ORDER_FEE_ITEM",
        "orderId": order.id,
        "orderNo": order.order_no,
        "studentId": student.id if student else order.student_id,
        "studentName": student.student_name if student else order.customer_name,
        "idCardNo": student.id_card_no if student else None,
        "studentPhone": student.phone if student else order.phone,
        "productId": order.product_id,
        "productName": order.product_name,
        "orderFeeItemId": fee_item.id if fee_item else None,
        "feeComponentCode": fee_item.component_code if fee_item else None,
        "feeAmount": _to_float(fee_amount) if fee_amount is not None else (_to_float(fee_item.amount) if fee_item else 0),
        "payoutLimit": int(fee_item.payout_limit or 1) if fee_item else 0,
        "payoutCount": int(fee_item.payout_count or 0) if fee_item else 0,
        "payoutRoundNo": int((fee_item.payout_count or 0) + 1) if fee_item else None,
        "payoutStatus": fee_item.payout_status if fee_item else None,
        "payableStatus": fee_item.payable_status if fee_item else None,
        "appraisalOrgName": appraisal_org_name,
        "examSite": _candidate_exam_site(arrangement),
        "examArrangementId": arrangement.id if arrangement else None,
        "businessSubjectId": business_subject.get("id") if business_subject else None,
        "businessSubjectName": business_subject.get("name") if business_subject else None,
        "eligible": eligible,
        "reason": reason,
    }


def _appraisal_advance_payload(
    order: COrder,
    student: Student | None,
    advance: FinanceAppraisalFeeAdvancePayment | None,
    arrangement: EducationExamArrangement | None,
    *,
    appraisal_org_name: str | None,
    business_subject: dict[str, Any] | None,
    eligible: bool,
    reason: str | None = None,
) -> dict[str, Any]:
    """Serialize one appraisal payout candidate backed by an advance payment document."""
    return {
        "sourceType": "ADVANCE_PAYMENT",
        "advancePaymentId": advance.id if advance else None,
        "advanceNo": advance.advance_no if advance else None,
        "orderId": order.id,
        "orderNo": order.order_no,
        "studentId": student.id if student else order.student_id,
        "studentName": student.student_name if student else order.customer_name,
        "idCardNo": student.id_card_no if student else None,
        "studentPhone": student.phone if student else order.phone,
        "productId": order.product_id,
        "productName": order.product_name,
        "orderFeeItemId": None,
        "feeComponentCode": "APPRAISAL_FEE",
        "feeAmount": _to_float(advance.amount) if advance else 0,
        "payoutLimit": int(advance.payout_limit or 1) if advance else 0,
        "payoutCount": int(advance.payout_count or 0) if advance else 0,
        "payoutRoundNo": int((advance.payout_count or 0) + 1) if advance else None,
        "payoutStatus": advance.payout_status if advance else None,
        "payableStatus": None,
        "appraisalOrgName": appraisal_org_name,
        "examSite": _candidate_exam_site(arrangement),
        "examArrangementId": arrangement.id if arrangement else None,
        "businessSubjectId": business_subject.get("id") if business_subject else None,
        "businessSubjectName": business_subject.get("name") if business_subject else None,
        "eligible": eligible,
        "reason": reason,
    }


def _site_amount_summary(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build fee amount summary grouped by exam site."""
    grouped: dict[str, dict[str, Any]] = {}
    for item in items:
        site_name = _normalize_text(item.get("examSite")) or "未填写考试站点"
        entry = grouped.setdefault(site_name, {"examSite": site_name, "totalAmount": Decimal("0.00"), "itemCount": 0})
        entry["totalAmount"] += _to_decimal(item.get("feeAmount"))
        entry["itemCount"] += 1
    return [
        {"examSite": key, "totalAmount": float(_money(value["totalAmount"])), "itemCount": value["itemCount"]}
        for key, value in grouped.items()
    ]


def _business_subject_groups(eligible: list[dict[str, Any]], ineligible: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build candidate groups by order payment business subject."""
    grouped: dict[str, dict[str, Any]] = {}
    for item in [*eligible, *ineligible]:
        subject_id = item.get("businessSubjectId")
        key = str(subject_id) if subject_id else "UNKNOWN"
        entry = grouped.setdefault(
            key,
            {
                "businessSubjectId": subject_id,
                "businessSubjectName": item.get("businessSubjectName") or "未识别支付主体",
                "eligibleItems": [],
                "ineligibleItems": [],
            },
        )
        if item.get("eligible"):
            entry["eligibleItems"].append(item)
        else:
            entry["ineligibleItems"].append(item)
    groups: list[dict[str, Any]] = []
    for entry in grouped.values():
        eligible_items = entry["eligibleItems"]
        ineligible_items = entry["ineligibleItems"]
        total_amount = sum((_to_decimal(item.get("feeAmount")) for item in eligible_items), Decimal("0.00"))
        groups.append(
            {
                **entry,
                "eligibleCount": len(eligible_items),
                "ineligibleCount": len(ineligible_items),
                "totalAmount": float(_money(total_amount)),
                "siteSummaries": _site_amount_summary(eligible_items),
            }
        )
    return sorted(groups, key=lambda item: (0 if item.get("businessSubjectId") else 1, str(item.get("businessSubjectName") or "")))


def _appraisal_fee_candidates(
    db: Session,
    current_user: UnifiedUser,
    order_ids: list[int],
    *,
    appraisal_org_name: str | None = None,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[int, COrderFeeItem],
    dict[int, FinanceAppraisalFeeAdvancePayment],
    dict[int, COrder],
    dict[int, Student],
    dict[int, EducationExamArrangement],
]:
    """Build eligible and ineligible appraisal payout candidates."""
    unique_order_ids = list(dict.fromkeys(int(item) for item in order_ids if item))
    if not unique_order_ids:
        return [], [], {}, {}, {}, {}, {}
    orders = _filter_visible_orders(db, current_user, "education:lifecycle:fire-operator:menu").filter(COrder.id.in_(unique_order_ids)).all()
    order_map = {order.id: order for order in orders}
    student_map = {
        item.id: item
        for item in db.query(Student)
        .filter(Student.id.in_([order.student_id for order in orders if order.student_id] or [-1]), Student.is_deleted.is_(False))
        .all()
    }
    arrangement_map = _latest_exam_arrangements_by_order(db, list(order_map))
    arrangement_ids = [item.id for item in arrangement_map.values() if item.id is not None]
    application_rows = (
        db.query(FinanceAppraisalFeeApplicationItem, FinanceAppraisalFeeApplication)
        .join(FinanceAppraisalFeeApplication, FinanceAppraisalFeeApplication.id == FinanceAppraisalFeeApplicationItem.application_id)
        .filter(
            FinanceAppraisalFeeApplicationItem.order_id.in_(list(order_map) or [-1]),
            FinanceAppraisalFeeApplicationItem.exam_arrangement_id.in_(arrangement_ids or [-1]),
            FinanceAppraisalFeeApplicationItem.is_deleted.is_(False),
            FinanceAppraisalFeeApplication.is_deleted.is_(False),
            or_(
                FinanceAppraisalFeeApplication.payment_status == "PAID",
                FinanceAppraisalFeeApplication.approval_status.in_(["PENDING_APPROVAL", "APPROVING", "APPROVED"]),
            ),
        )
        .all()
    )
    paid_arrangement_keys: set[tuple[int, int]] = set()
    pending_arrangement_keys: set[tuple[int, int]] = set()
    for application_item, application in application_rows:
        if application_item.exam_arrangement_id is None:
            continue
        key = (application_item.order_id, application_item.exam_arrangement_id)
        if application.payment_status == "PAID":
            paid_arrangement_keys.add(key)
        else:
            pending_arrangement_keys.add(key)
    fee_rows = (
        _appraisal_fee_item_query(db)
        .filter(COrderFeeItem.order_id.in_(list(order_map) or [-1]))
        .order_by(COrderFeeItem.order_id.asc(), COrderFeeItem.id.asc())
        .all()
    )
    fee_map: dict[int, COrderFeeItem] = {}
    for row in fee_rows:
        if row.order_id not in fee_map:
            fee_map[row.order_id] = row
    configured_amounts = _appraisal_fee_config_amounts(db, [order.product_id for order in order_map.values() if order.product_id])
    advance_rows = (
        db.query(FinanceAppraisalFeeAdvancePayment)
        .filter(
            FinanceAppraisalFeeAdvancePayment.source_order_id.in_(list(order_map) or [-1]),
            FinanceAppraisalFeeAdvancePayment.is_deleted.is_(False),
            FinanceAppraisalFeeAdvancePayment.payment_status == "PAID",
        )
        .order_by(FinanceAppraisalFeeAdvancePayment.source_order_id.asc(), FinanceAppraisalFeeAdvancePayment.id.desc())
        .all()
    )
    advance_map: dict[int, FinanceAppraisalFeeAdvancePayment] = {}
    for row in advance_rows:
        arrangement = arrangement_map.get(row.source_order_id)
        if arrangement and row.exam_arrangement_id and row.exam_arrangement_id != arrangement.id:
            continue
        if row.source_order_id not in advance_map:
            advance_map[row.source_order_id] = row

    eligible: list[dict[str, Any]] = []
    ineligible: list[dict[str, Any]] = []
    for order_id in unique_order_ids:
        order = order_map.get(order_id)
        if order is None:
            ineligible.append(
                {
                    "orderId": order_id,
                    "eligible": False,
                    "reason": "订单不存在或无权限访问",
                }
            )
            continue
        student = student_map.get(order.student_id) if order.student_id else None
        arrangement = arrangement_map.get(order.id)
        fee_item = fee_map.get(order.id)
        advance = advance_map.get(order.id)
        business_subject = _payment_subject_snapshot_for_order(db, order)
        arrangement_key = (order.id, arrangement.id) if arrangement and arrangement.id else None
        reason = None
        not_required_reason = _appraisal_fee_not_required_reason(arrangement.makeup_type if arrangement else None)
        if not_required_reason:
            reason = not_required_reason
        elif business_subject is None:
            reason = "订单未找到支付主体，无法申请鉴定费支出"
        elif fee_item is None and advance is None:
            reason = "订单未包含鉴定费"
        elif arrangement_key and arrangement_key in paid_arrangement_keys:
            reason = "当前考试鉴定费已支出"
        elif arrangement_key and arrangement_key in pending_arrangement_keys:
            reason = "当前考试已有审批中或待付款的鉴定费支出"
        elif advance is not None:
            if advance.exam_arrangement_id and arrangement and advance.exam_arrangement_id != arrangement.id:
                reason = "代缴鉴定费不属于当前考试"
            elif int(advance.payout_count or 0) >= int(advance.payout_limit or 1):
                reason = "鉴定费支出次数已满"
            elif advance.payout_status in {"APPROVING", "PENDING_PAYMENT"}:
                reason = "已存在审批中或待付款的鉴定费支出"
            elif advance.payout_status == "PAID":
                reason = "鉴定费已支出"
        elif fee_item is not None:
            if int(fee_item.payout_count or 0) >= int(fee_item.payout_limit or 1):
                reason = "鉴定费支出次数已满"
            elif fee_item.payout_status in {"PENDING_APPROVAL", "APPROVING", "APPROVED_PENDING_PAY"} or fee_item.payable_status in {"APPROVING", "PENDING_PAYMENT"}:
                reason = "已存在审批中或待付款的鉴定费支出"
        if advance is not None and (not advance.exam_arrangement_id or not arrangement or advance.exam_arrangement_id == arrangement.id):
            row = _appraisal_advance_payload(order, student, advance, arrangement, appraisal_org_name=appraisal_org_name, business_subject=business_subject, eligible=reason is None, reason=reason)
        else:
            row = _appraisal_order_payload(order, student, fee_item, arrangement, appraisal_org_name=appraisal_org_name, business_subject=business_subject, fee_amount=_candidate_appraisal_fee_amount(order, fee_item, configured_amounts), eligible=reason is None, reason=reason)
        if reason is None:
            eligible.append(row)
        else:
            ineligible.append(row)
    return eligible, ineligible, fee_map, advance_map, order_map, student_map, arrangement_map


def preview_finance_appraisal_fee_application(
    db: Session,
    current_user: UnifiedUser,
    order_ids: list[int],
    *,
    appraisal_org_name: str | None = None,
) -> dict[str, Any]:
    """Preview appraisal fee payout candidates for selected orders."""
    eligible, ineligible, _fee_map, _advance_map, _order_map, _student_map, _arrangement_map = _appraisal_fee_candidates(
        db,
        current_user,
        order_ids,
        appraisal_org_name=_normalize_text(appraisal_org_name),
    )
    total_amount = sum((_to_decimal(item.get("feeAmount")) for item in eligible), Decimal("0.00"))
    groups = _business_subject_groups(eligible, ineligible)
    return {
        "eligibleItems": eligible,
        "ineligibleItems": ineligible,
        "eligibleCount": len(eligible),
        "ineligibleCount": len(ineligible),
        "totalAmount": float(total_amount),
        "siteSummaries": _site_amount_summary(eligible),
        "businessSubjectGroups": groups,
    }


def _channel_prices_for_orders(db: Session, channel_ids: list[int]) -> dict[tuple[int, int], SystemOrderChannelProductPrice]:
    """Return channel price rows keyed by channel id and product id."""
    if not channel_ids:
        return {}
    query = (
        db.query(SystemOrderChannelProductPrice)
        .filter(SystemOrderChannelProductPrice.channel_id.in_(channel_ids), SystemOrderChannelProductPrice.is_deleted.is_(False))
    )
    rows = query.all()
    return {
        (row.channel_id, row.product_id): row
        for row in rows
        if row.channel_id is not None and row.product_id is not None
    }


def _special_channel_default_rebate_amount(commission_base_amount: float | Decimal) -> float:
    """Return the default rebate amount for special channels."""
    return _money(min(_to_decimal(commission_base_amount), SPECIAL_CHANNEL_DEFAULT_REBATE_AMOUNT))


def _order_rebate_base_amount(order: COrder) -> float:
    """Return the order amount used to calculate channel rebate."""
    if order.commission_base_amount is not None:
        return _money(order.commission_base_amount)
    return _money(order.amount)


def _serialize_candidate_order(
    order: COrder,
    channel: SystemOrderChannel | None,
    price: SystemOrderChannelProductPrice | None,
    *,
    channel_missing: bool,
) -> dict[str, Any]:
    """Serialize one candidate rebate order."""
    rebate_base_amount = _order_rebate_base_amount(order)
    if channel is None:
        default_rebate_amount = None
        validation_message = "请选择渠道后再计算返费"
    elif _is_special_rebate_channel(channel):
        default_rebate_amount = _special_channel_default_rebate_amount(rebate_base_amount)
        validation_message = None
    elif price is None:
        default_rebate_amount = None
        validation_message = "未设置底价无法返费，请联系管理员"
    else:
        default_rebate_amount = max(0.0, rebate_base_amount - _money(price.base_price))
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
        "rebateBaseAmount": rebate_base_amount,
        "channelId": order.channel_id if order.channel_id else channel.id if channel else None,
        "channelName": channel.channel_name if channel else None,
        "channelType": channel.channel_type if channel else None,
        "isSpecialChannel": _is_special_rebate_channel(channel),
        "channelMissing": channel_missing,
        "channelBasePrice": _money(price.base_price) if price else None,
        "defaultRebateAmount": default_rebate_amount,
        "validationMessage": validation_message,
        "paidAt": order.paid_at,
        "createdAt": order.created_at.isoformat() if order.created_at else None,
    }


def _rebate_application_active_order_ids(db: Session) -> set[int]:
    """Return order ids that already have active rebate applications."""
    rows = (
        db.query(FinanceRebateApplicationItem.order_id)
        .join(FinanceRebateApplication, FinanceRebateApplication.id == FinanceRebateApplicationItem.application_id)
        .filter(
            FinanceRebateApplication.is_deleted.is_(False),
            FinanceRebateApplicationItem.is_deleted.is_(False),
            FinanceRebateApplication.approval_status.in_(["PENDING_APPROVAL", "APPROVING", "APPROVED"]),
            FinanceRebateApplication.payment_status != "CANCELLED",
        )
        .distinct()
        .all()
    )
    return {row[0] for row in rows if row[0]}


def list_finance_fund_ledgers(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    direction: str | None = None,
    biz_type: str | None = None,
    match_status: str | None = None,
    occurred_at_start: str | None = None,
    occurred_at_end: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List finance fund ledgers with related-data scope."""
    query = _finance_fund_ledger_base_query(
        db,
        current_user,
        keyword=keyword,
        direction=direction,
        biz_type=biz_type,
        match_status=match_status,
        occurred_at_start=occurred_at_start,
        occurred_at_end=occurred_at_end,
    )
    stats = _finance_fund_ledger_stats(db, query)
    total = query.count()
    rows = query.order_by(FinanceFundLedger.occurred_at.desc().nullslast(), FinanceFundLedger.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [_serialize_fund_ledger(db, row, user_map.get(row.owner_id, {}).get("name")) for row in rows], total, stats


def get_finance_fund_ledger_detail(db: Session, ledger_id: int, current_user: UnifiedUser):
    """Get one finance fund ledger detail."""
    row = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("FINANCE-LEDGER-NOT_FOUND-001", "资金流水不存在", 404)
    _assert_related_visible(row.owner_id, row.created_by, _get_scope_user_ids(db, current_user, "finance:fund-ledger:view")[1], "当前流水无权限访问")
    user_map = _get_user_profile_map(db, {row.owner_id} if row.owner_id else set())
    return _serialize_fund_ledger(db, row, user_map.get(row.owner_id, {}).get("name"))


def list_finance_receivables(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    receivable_type: str | None = None,
    status: str | None = None,
    order_id: int | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List finance receivables with related-data scope."""
    query = db.query(FinanceReceivable).filter(FinanceReceivable.is_deleted.is_(False))
    query = _apply_related_scope(
        query,
        FinanceReceivable.owner_id,
        FinanceReceivable.created_by,
        _get_scope_user_ids(db, current_user, "finance:receivable:view")[1],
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
    if order_id is not None:
        query = query.filter(FinanceReceivable.order_id == order_id)
    created_start = _parse_datetime(created_from, "申请开始时间")
    if created_start:
        query = query.filter(FinanceReceivable.created_at >= created_start)
    created_end = _parse_datetime(created_to, "申请结束时间")
    if created_end:
        if len(created_to or "") <= 10:
            query = query.filter(FinanceReceivable.created_at < created_end + timedelta(days=1))
        else:
            query = query.filter(FinanceReceivable.created_at <= created_end)
    total = query.count()
    rows = query.order_by(FinanceReceivable.created_at.desc(), FinanceReceivable.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [_serialize_receivable(row, user_map.get(row.owner_id, {}).get("name")) for row in rows], total


def get_finance_receivable_detail(db: Session, receivable_id: int, current_user: UnifiedUser):
    """Get one finance receivable detail."""
    row = db.query(FinanceReceivable).filter(FinanceReceivable.id == receivable_id, FinanceReceivable.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("FINANCE-RECEIVABLE-NOT_FOUND-001", "应收账款不存在", 404)
    visible_user_ids = _get_scope_user_ids(db, current_user, "finance:receivable:view")[1]
    if visible_user_ids is not None and {candidate for candidate in [row.owner_id, row.created_by] if candidate is not None}.isdisjoint(visible_user_ids):
        raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)
    user_map = _get_user_profile_map(db, {row.owner_id} if row.owner_id else set())
    ledger_no = None
    if row.fund_ledger_id:
        ledger_no = (
            db.query(FinanceFundLedger.ledger_no)
            .filter(FinanceFundLedger.id == row.fund_ledger_id, FinanceFundLedger.is_deleted.is_(False))
            .scalar()
        )
    return _serialize_receivable(row, user_map.get(row.owner_id, {}).get("name"), ledger_no)


def list_receivable_match_ledgers(
    db: Session,
    receivable_id: int,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    ledger_no: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List income fund ledgers that can be matched to one receivable."""
    receivable = db.query(FinanceReceivable).filter(FinanceReceivable.id == receivable_id, FinanceReceivable.is_deleted.is_(False)).first()
    if receivable is None:
        raise AppError("FINANCE-RECEIVABLE-NOT_FOUND-001", "应收账款不存在", 404)
    receivable_visible_user_ids = _get_scope_user_ids(db, current_user, "finance:receivable:view")[1]
    if receivable_visible_user_ids is not None and {candidate for candidate in [receivable.owner_id, receivable.created_by] if candidate is not None}.isdisjoint(receivable_visible_user_ids):
        raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)
    receipt_account_id = None
    order = None
    if receivable.order_id:
        order = db.query(COrder).filter(COrder.id == receivable.order_id, COrder.is_deleted.is_(False)).first()
        receipt_account_id = order.receipt_account_id if order else None
    query = _matchable_fund_ledgers_query(db, current_user, receipt_account_id=receipt_account_id, keyword=keyword, ledger_no=ledger_no)
    total = query.count()
    rows = query.order_by(FinanceFundLedger.occurred_at.desc().nullslast(), FinanceFundLedger.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [_serialize_fund_ledger(db, row, user_map.get(row.owner_id, {}).get("name")) for row in rows], total


def confirm_receivable_income(
    db: Session,
    receivable_id: int,
    *,
    fund_ledger_id: int,
    settled_amount: float,
    remark: str | None,
    current_user: UnifiedUser,
) -> dict:
    """Confirm income for one bank-transfer receivable."""
    receivable = db.query(FinanceReceivable).filter(FinanceReceivable.id == receivable_id, FinanceReceivable.is_deleted.is_(False)).first()
    if receivable is None:
        raise AppError("FINANCE-RECEIVABLE-NOT_FOUND-001", "应收账款不存在", 404)
    receivable_visible_user_ids = _get_scope_user_ids(db, current_user, "finance:receivable:view")[1]
    if receivable_visible_user_ids is not None and {candidate for candidate in [receivable.owner_id, receivable.created_by] if candidate is not None}.isdisjoint(receivable_visible_user_ids):
        raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)
    if receivable.status == "SETTLED" or _to_decimal(receivable.outstanding_amount) <= Decimal("0"):
        raise AppError("FINANCE-RECEIVABLE-INCOME-001", "该应收已结清", 409)
    if receivable.payment_method and receivable.payment_method != "BANK_TRANSFER":
        raise AppError("FINANCE-RECEIVABLE-INCOME-002", "只有对公转账应收可以手动确认收入", 400)
    order = db.query(COrder).filter(COrder.id == receivable.order_id, COrder.is_deleted.is_(False)).first() if receivable.order_id else None
    if receivable.receivable_type == "C_ORDER" and order is None:
        raise AppError("FINANCE-RECEIVABLE-INCOME-003", "应收账款未关联有效订单", 400)
    ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        raise AppError("FINANCE-RECEIVABLE-INCOME-LEDGER-404", "资金流水不存在", 404)
    if order:
        account = _order_receipt_account_or_none(db, order)
        if account is not None and not _ledger_account_matches_receipt_subject(db, ledger, account):
            raise AppError("FINANCE-RECEIVABLE-INCOME-LEDGER-ACCOUNT-001", "请选择订单收款主体下的收款流水", 400)
    if order and order.channel_id and ledger.channel_id is None:
        ledger.channel_id = order.channel_id
        ledger.updated_by = current_user.id
        db.add(ledger)
    receivable.payment_method = "BANK_TRANSFER"
    receivable.updated_by = current_user.id
    db.add(receivable)
    allocation = allocate_fund_ledger(
        db,
        fund_ledger_id,
        target_type="FINANCE_RECEIVABLE",
        target_id=receivable.id,
        allocated_amount=settled_amount,
        current_user=current_user,
        remark=remark,
        allocation_source_type="RECEIVABLE_CONFIRM_INCOME",
        commit=False,
    )
    set_audit_target("finance_receivable", receivable.id, receivable.receivable_no)
    set_audit_content(f"确认应收收入【{receivable.receivable_no}】，匹配资金流水【{allocation.source_snapshot.get('ledgerNo')}】，金额 {float(settled_amount):.2f} 元")
    set_audit_diff(
        {
            "receivableNo": receivable.receivable_no,
            "ledgerNo": allocation.source_snapshot.get("ledgerNo"),
            "settledAmount": float(settled_amount),
            "paymentMethod": "BANK_TRANSFER",
            "remark": _normalize_text(remark),
        }
    )
    db.commit()
    db.refresh(receivable)
    user_map = _get_user_profile_map(db, {receivable.owner_id} if receivable.owner_id else set())
    return _serialize_receivable(receivable, user_map.get(receivable.owner_id, {}).get("name"))


def batch_confirm_order_tail_receivables(
    db: Session,
    *,
    order_ids: list[int],
    fund_ledger_id: int,
    remark: str | None,
    current_user: UnifiedUser,
) -> dict:
    """Confirm multiple order receivables with one income fund ledger."""
    normalized_order_ids = list(dict.fromkeys(int(order_id) for order_id in order_ids))
    if not normalized_order_ids:
        raise AppError("FINANCE-RECEIVABLE-BATCH-INCOME-ORDER-001", "请选择要关联尾款的订单", 400)
    ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        raise AppError("FINANCE-RECEIVABLE-INCOME-LEDGER-404", "资金流水不存在", 404)
    if ledger.direction != "INCOME" or ledger.confirm_status == "VOIDED" or _to_decimal(ledger.unsettled_amount) <= Decimal("0"):
        raise AppError("FINANCE-RECEIVABLE-BATCH-INCOME-LEDGER-001", "请选择未匹配完的收入流水", 400)

    orders = (
        db.query(COrder)
        .filter(COrder.id.in_(normalized_order_ids), COrder.is_deleted.is_(False))
        .all()
    )
    order_map = {order.id: order for order in orders}
    missing_ids = [order_id for order_id in normalized_order_ids if order_id not in order_map]
    if missing_ids:
        raise AppError("FINANCE-RECEIVABLE-BATCH-INCOME-ORDER-404", f"订单不存在：{missing_ids[:5]}", 404)

    visible_user_ids = _get_scope_user_ids(db, current_user, "finance:receivable:view")[1]
    receivable_rows: list[tuple[COrder, FinanceReceivable, Decimal]] = []
    receipt_accounts_by_order: dict[int, SystemReceiptAccount] = {}
    receipt_subject_ids: set[int] = set()
    fallback_receipt_account_ids: set[int] = set()
    for order in orders:
        account = _order_receipt_account_or_none(db, order)
        if account is None:
            continue
        receipt_accounts_by_order[order.id] = account
        if account.business_subject_id is not None:
            receipt_subject_ids.add(account.business_subject_id)
        else:
            fallback_receipt_account_ids.add(account.id)
    if len(receipt_subject_ids) > 1 or (receipt_subject_ids and fallback_receipt_account_ids) or len(fallback_receipt_account_ids) > 1:
        raise AppError("FINANCE-RECEIVABLE-BATCH-INCOME-ACCOUNT-001", "请选择收款主体一致的订单批量关联流水", 400)
    for order in orders:
        account = receipt_accounts_by_order.get(order.id)
        if account is not None and not _ledger_account_matches_receipt_subject(db, ledger, account):
            raise AppError("FINANCE-RECEIVABLE-BATCH-INCOME-ACCOUNT-002", f"订单【{order.order_no}】请选择当前收款主体下的收款流水", 400)
    channel_id = next((order.channel_id for order in orders if order.channel_id), None)

    for order_id in normalized_order_ids:
        order = order_map[order_id]
        receivable = (
            db.query(FinanceReceivable)
            .filter(
                FinanceReceivable.order_id == order.id,
                FinanceReceivable.receivable_type == "C_ORDER",
                FinanceReceivable.is_deleted.is_(False),
                FinanceReceivable.status != "SETTLED",
                FinanceReceivable.outstanding_amount > 0,
            )
            .order_by(FinanceReceivable.created_at.desc().nullslast(), FinanceReceivable.id.desc())
            .first()
        )
        if receivable is None:
            raise AppError("FINANCE-RECEIVABLE-BATCH-INCOME-RECEIVABLE-404", f"订单【{order.order_no}】未找到未结清应收", 404)
        paid_amount = _to_decimal(order.paid_amount)
        outstanding_amount = max(_to_decimal(order.amount) - paid_amount, Decimal("0"))
        can_confirm_partial_tail = order.status == "PARTIAL_PAID" and paid_amount > Decimal("0") and outstanding_amount > Decimal("0")
        can_confirm_effective_receivable = (
            order.status == "EFFECTIVE_PENDING_PAYMENT"
            and order.payment_status in {"UNPAID", "PARTIAL"}
            and _to_decimal(receivable.outstanding_amount) > Decimal("0")
        )
        if not (can_confirm_partial_tail or can_confirm_effective_receivable):
            raise AppError("FINANCE-RECEIVABLE-BATCH-INCOME-ORDER-STATUS-001", f"订单【{order.order_no}】不是可关联流水的待收款订单", 400)
        if visible_user_ids is not None and {candidate for candidate in [receivable.owner_id, receivable.created_by] if candidate is not None}.isdisjoint(visible_user_ids):
            raise AppError("AUTH-FORBIDDEN-003", f"订单【{order.order_no}】尾款应收无权限访问", 403)
        if receivable.payment_method and receivable.payment_method != "BANK_TRANSFER":
            raise AppError("FINANCE-RECEIVABLE-BATCH-INCOME-PAYMENT-METHOD-001", f"订单【{order.order_no}】应收不是对公转账收款方式", 400)
        receivable_rows.append((order, receivable, _to_decimal(receivable.outstanding_amount)))

    total_amount = sum((amount for _, _, amount in receivable_rows), Decimal("0"))
    if total_amount <= Decimal("0"):
        raise AppError("FINANCE-RECEIVABLE-BATCH-INCOME-AMOUNT-001", "本次批量关联金额必须大于0", 400)
    if total_amount > _to_decimal(ledger.unsettled_amount):
        raise AppError("FINANCE-RECEIVABLE-BATCH-INCOME-AMOUNT-002", "所选流水未匹配金额不足以覆盖全部尾款", 400)
    if channel_id and ledger.channel_id is None:
        ledger.channel_id = channel_id
        ledger.updated_by = current_user.id
        db.add(ledger)

    results = []
    for order, receivable, amount in receivable_rows:
        receivable.payment_method = "BANK_TRANSFER"
        receivable.updated_by = current_user.id
        db.add(receivable)
        allocation = allocate_fund_ledger(
            db,
            fund_ledger_id,
            target_type="FINANCE_RECEIVABLE",
            target_id=receivable.id,
            allocated_amount=float(amount),
            current_user=current_user,
            remark=remark,
            allocation_source_type="RECEIVABLE_BATCH_CONFIRM_INCOME",
            commit=False,
        )
        results.append(
            {
                "orderId": order.id,
                "orderNo": order.order_no,
                "receivableId": receivable.id,
                "receivableNo": receivable.receivable_no,
                "allocatedAmount": float(amount),
                "allocationId": allocation.id,
            }
        )
    set_audit_target("finance_receivable", None, f"批量尾款应收{len(results)}笔")
    set_audit_content(f"批量关联尾款流水【{ledger.ledger_no}】，订单 {len(results)} 笔，金额 {float(total_amount):.2f} 元")
    set_audit_diff(
        {
            "fundLedgerId": ledger.id,
            "ledgerNo": ledger.ledger_no,
            "orderNos": [item["orderNo"] for item in results],
            "totalAmount": float(total_amount),
            "paymentMethod": "BANK_TRANSFER",
            "remark": _normalize_text(remark),
        }
    )
    db.commit()
    return {"fundLedgerId": ledger.id, "ledgerNo": ledger.ledger_no, "totalAmount": float(total_amount), "items": results}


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
    start, end = _parse_month_range(month)
    query = query.filter(COrder.paid_at.isnot(None))
    query = query.filter(COrder.paid_at >= start.isoformat()[:10], COrder.paid_at <= end.isoformat()[:10] + "T23:59:59")
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(or_(COrder.order_no.ilike(pattern), COrder.customer_name.ilike(pattern), COrder.phone.ilike(pattern)))
    if missing_channel is True:
        query = query.filter(COrder.channel_id.is_(None))
    if missing_channel is False:
        query = query.filter(COrder.channel_id.isnot(None))
        query = (
            query.join(SystemOrderChannel, SystemOrderChannel.id == COrder.channel_id)
            .outerjoin(
                SystemOrderChannelProductPrice,
                and_(
                    SystemOrderChannelProductPrice.channel_id == COrder.channel_id,
                    SystemOrderChannelProductPrice.product_id == COrder.product_id,
                    SystemOrderChannelProductPrice.is_deleted.is_(False),
                ),
            )
            .filter(
                SystemOrderChannel.is_deleted.is_(False),
                or_(
                    and_(
                        or_(SystemOrderChannel.channel_code == "SPECIAL", SystemOrderChannel.channel_type == "SPECIAL"),
                        func.coalesce(COrder.commission_base_amount, COrder.amount) > 0,
                    ),
                    and_(
                        SystemOrderChannel.channel_code != "SPECIAL",
                        SystemOrderChannel.channel_type != "SPECIAL",
                        func.coalesce(COrder.commission_base_amount, COrder.amount) > SystemOrderChannelProductPrice.base_price,
                    ),
                ),
            )
        )
    active_order_ids = _rebate_application_active_order_ids(db)
    if active_order_ids:
        query = query.filter(~COrder.id.in_(active_order_ids))
    total = query.count()
    rows = query.order_by(COrder.paid_at.desc().nullslast(), COrder.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    channel_ids = [row.channel_id for row in rows if row.channel_id]
    channel_map = {row.id: row for row in db.query(SystemOrderChannel).filter(SystemOrderChannel.id.in_(channel_ids or [-1])).all()}
    price_map = _channel_prices_for_orders(db, channel_ids)
    return [
        _serialize_candidate_order(
            row,
            channel_map.get(row.channel_id) if row.channel_id else None,
            price_map.get((row.channel_id, row.product_id)) if row.channel_id and row.product_id else None,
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


def _build_rebate_item_from_order(
    db: Session,
    order: COrder,
    channel: SystemOrderChannel | None,
    payload_item,
) -> FinanceRebateApplicationItem:
    """Build one rebate item from order and chosen channel."""
    if channel is None:
        raise AppError("FINANCE-REBATE-CHANNEL-001", f"订单【{order.order_no}】请选择渠道后再提交返费", 400)
    product_id = order.product_id
    is_special_channel = _is_special_rebate_channel(channel)
    channel_price = (
        db.query(SystemOrderChannelProductPrice)
        .filter(
            SystemOrderChannelProductPrice.channel_id == channel.id,
            SystemOrderChannelProductPrice.product_id == product_id,
            SystemOrderChannelProductPrice.is_deleted.is_(False),
        )
        .first()
    )
    if channel_price is None and not is_special_channel:
        raise AppError("FINANCE-REBATE-PRICE-001", f"订单【{order.order_no}】当前产品未配置该渠道，不能申请返费", 400)
    rebate_base_amount = _order_rebate_base_amount(order)
    default_amount = (
        _special_channel_default_rebate_amount(rebate_base_amount)
        if is_special_channel
        else max(0.0, rebate_base_amount - _money(channel_price.base_price))
    )
    rebate_amount = (
        _to_decimal(payload_item.get("rebate_amount"))
        if payload_item.get("rebate_amount") is not None
        else _to_decimal(default_amount)
    )
    if rebate_amount < 0:
        raise AppError("FINANCE-REBATE-AMOUNT-001", "返费金额不能小于0", 400)
    if not is_special_channel and rebate_amount > _to_decimal(default_amount):
        raise AppError("FINANCE-REBATE-AMOUNT-002", f"订单【{order.order_no}】返费金额不能超过默认返费金额", 400)
    if is_special_channel and rebate_amount > _to_decimal(rebate_base_amount):
        raise AppError("FINANCE-REBATE-AMOUNT-003", f"特殊渠道订单【{order.order_no}】返费金额不能超过返费基数", 400)
    transfer_screenshot_files = payload_item.get("transfer_screenshot_files") or []
    if is_special_channel and not transfer_screenshot_files:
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
        channel_base_price_snapshot=_money(channel_price.base_price) if channel_price else None,
        default_rebate_amount=_money(default_amount),
        rebate_amount=rebate_amount,
        amount_modified=bool(payload_item.get("amount_modified", False)),
        amount_remark=_normalize_text(payload_item.get("amount_remark")),
        invoice_files=[],
        transfer_screenshot_files=transfer_screenshot_files,
        validation_status="PENDING",
        validation_message=None,
        source_snapshot={
            "order": {
                "orderNo": order.order_no,
                "paidAt": order.paid_at,
                "channelId": order.channel_id,
                "rebateBaseAmount": rebate_base_amount,
            }
        },
        created_by=order.created_by,
        updated_by=order.updated_by,
    )


def create_finance_rebate_application(db: Session, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create one rebate application draft."""
    application, item_rows = _create_rebate_application_rows(db, payload, current_user)
    db.commit()
    db.refresh(application)
    item_rows = _get_rebate_items(db, application.id)
    channel_map = _channel_map_by_ids(db, {item.channel_id for item in item_rows if item.channel_id})
    set_audit_target("finance_rebate_application", application.id, application.application_no)
    set_audit_content(f"新增返费支出【{application.application_no}】")
    set_audit_diff({
        "applicationNo": application.application_no,
        "rebateAmount": _money(application.rebate_amount),
        "orderCount": len(item_rows),
        "invoiceCount": len(_rebate_application_invoice_files(application, item_rows)),
    })
    return _serialize_rebate_application(application, current_user.real_name, items=item_rows, channel_map=channel_map)


def _create_rebate_application_rows(db: Session, payload, current_user: UnifiedUser) -> tuple[FinanceRebateApplication, list[FinanceRebateApplicationItem]]:
    """Build and flush one rebate application and its item rows without committing."""
    if not payload.items:
        raise AppError("FINANCE-REBATE-ITEMS-001", "请至少选择一个返费订单", 400)
    invoice_files = payload.invoice_files or []
    if not invoice_files:
        legacy_invoice_files = [
            document
            for payload_item in payload.items
            for document in (payload_item.invoice_files or [])
            if isinstance(document, dict)
        ]
        invoice_files = legacy_invoice_files
    if not invoice_files:
        raise AppError("FINANCE-REBATE-INVOICE-001", "请上传本次返费申请发票", 400)
    invoice_file_identities = {
        _file_asset_identity(document)
        for document in invoice_files
        if isinstance(document, dict) and _file_asset_identity(document)
    }
    if not invoice_file_identities:
        raise AppError("FINANCE-REBATE-INVOICE-004", "发票文件信息不完整", 400)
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
    base_amount = sum((_to_decimal(_order_rebate_base_amount(order_map[item.order_id])) for item in item_rows), Decimal("0.00"))
    rebate_rate = float(rebate_amount / base_amount) if base_amount > Decimal("0") else None
    period_month = None
    for item in item_rows:
        order_snapshot = item.source_snapshot.get("order") if isinstance(item.source_snapshot, dict) else None
        if isinstance(order_snapshot, dict):
            paid_at = order_snapshot.get("paidAt")
            if paid_at:
                paid_at_text = str(paid_at)
                if len(paid_at_text) >= 7:
                    period_month = paid_at_text[:7]
                    break
    application_no = _generate_biz_no(db, FinanceRebateApplication, "application_no", "RB")
    source_no = (payload.source_no or "").strip() or application_no
    application = FinanceRebateApplication(
        application_no=application_no,
        rebate_type=payload.rebate_type.upper(),
        source_biz_type="CHANNEL",
        source_table="c_orders",
        source_id=item_rows[0].order_id if item_rows else None,
        source_no=source_no,
        payee_type="CHANNEL",
        payee_id=item_rows[0].channel_id if item_rows and item_rows[0].channel_id else None,
        payee_name=channels.get(item_rows[0].channel_id).channel_name if item_rows and item_rows[0].channel_id and channels.get(item_rows[0].channel_id) else None,
        rebate_amount=rebate_amount,
        base_amount=base_amount if base_amount > Decimal("0") else None,
        rebate_rate=rebate_rate,
        rebate_reason=_normalize_text(payload.rebate_reason),
        approval_status="PENDING_APPROVAL",
        payment_status="PENDING_PAYMENT",
        owner_id=current_user.id,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
        source_snapshot={
            "sourceNo": source_no,
            "itemCount": len(item_rows),
            "periodMonth": period_month,
            "invoiceFiles": invoice_files,
            "invoiceCount": len(invoice_files),
        },
    )
    db.add(application)
    db.flush()
    for item in item_rows:
        item.application_id = application.id
        item.updated_by = current_user.id
        db.add(item)
    db.flush()
    return application, item_rows


def submit_finance_rebate_application_request(db: Session, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create one rebate application and submit it to approval in one step."""
    try:
        application, item_rows = _create_rebate_application_rows(db, payload, current_user)
        instance = _submit_rebate_approval(db, application, current_user, item_rows=item_rows)
        db.add(application)
        db.commit()
        sync_feishu_approval_instance_after_commit(
            db,
            instance_id=instance.id,
            source="finance_rebate",
        )
    except Exception:
        db.rollback()
        raise
    db.refresh(application)
    set_audit_target("finance_rebate_application", application.id, application.application_no)
    set_audit_content(f"提交返费申请并发起审批【{application.application_no}】")
    set_audit_diff({
        "applicationNo": application.application_no,
        "approvalInstanceId": instance.id,
        "orderCount": len(item_rows),
        "invoiceCount": len(_rebate_application_invoice_files(application, item_rows)),
        "rebateAmount": _money(application.rebate_amount),
    })
    return get_finance_rebate_application_detail(db, application.id, current_user)


def _get_supplier_expense_application_or_404(db: Session, application_id: int) -> FinanceSupplierExpenseApplication:
    """Fetch one supplier expense application or raise 404."""
    row = (
        db.query(FinanceSupplierExpenseApplication)
        .filter(FinanceSupplierExpenseApplication.id == application_id, FinanceSupplierExpenseApplication.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("FINANCE-SUPPLIER-EXPENSE-APPLICATION-404", "供应商支出申请不存在", 404)
    return row


def _get_supplier_expense_application_items(db: Session, application_id: int) -> list[FinanceSupplierExpenseApplicationItem]:
    """List supplier expense application items."""
    return (
        db.query(FinanceSupplierExpenseApplicationItem)
        .filter(
            FinanceSupplierExpenseApplicationItem.application_id == application_id,
            FinanceSupplierExpenseApplicationItem.is_deleted.is_(False),
        )
        .order_by(FinanceSupplierExpenseApplicationItem.id.asc())
        .all()
    )


def _serialize_supplier_expense_application_item(row: FinanceSupplierExpenseApplicationItem) -> dict[str, Any]:
    """Serialize one supplier expense application item."""
    return {
        "id": row.id,
        "applicationId": row.application_id,
        "orderId": row.order_id,
        "orderNo": row.order_no,
        "studentId": row.student_id,
        "customerId": row.customer_id,
        "studentNameSnapshot": row.student_name_snapshot,
        "phoneSnapshot": row.phone_snapshot,
        "productId": row.product_id,
        "productNameSnapshot": row.product_name_snapshot,
        "supplierProductPriceId": row.supplier_product_price_id,
        "defaultPayableAmount": _money(row.default_payable_amount),
        "actualPayableAmount": _money(row.actual_payable_amount),
        "expenseId": row.expense_id,
        "sourceSnapshot": row.source_snapshot or {},
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _serialize_supplier_expense_application(
    row: FinanceSupplierExpenseApplication,
    owner_name: str | None = None,
    *,
    items: list[FinanceSupplierExpenseApplicationItem] | None = None,
) -> dict[str, Any]:
    """Serialize one supplier expense application."""
    return {
        "id": row.id,
        "applicationNo": row.application_no,
        "supplierId": row.supplier_id,
        "supplierNameSnapshot": row.supplier_name_snapshot,
        "payeeAccountId": row.payee_account_id,
        "payeeAccountSnapshot": row.payee_account_snapshot or {},
        "orderCount": row.order_count,
        "totalAmount": _money(row.total_amount),
        "approvalStatus": row.approval_status,
        "approvalStatusLabel": REBATE_APPROVAL_STATUS_LABELS.get(row.approval_status, row.approval_status),
        "approvalInstanceId": row.approval_instance_id,
        "paymentStatus": row.payment_status,
        "paymentStatusLabel": REBATE_PAYMENT_STATUS_LABELS.get(row.payment_status, row.payment_status),
        "ownerId": row.owner_id,
        "ownerName": owner_name,
        "sourceSnapshot": row.source_snapshot or {},
        "items": [_serialize_supplier_expense_application_item(item) for item in (items or [])],
        "remark": row.remark,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _serialize_supplier_expense_snapshot_item(row: FinanceSupplierExpenseApplicationItem) -> dict[str, Any]:
    """Serialize one supplier expense item for approval snapshot display."""
    snapshot = row.source_snapshot if isinstance(row.source_snapshot, dict) else {}
    payee_account = snapshot.get("payeeAccount") if isinstance(snapshot.get("payeeAccount"), dict) else {}
    return {
        "orderNo": row.order_no,
        "studentId": row.student_id,
        "studentName": snapshot.get("studentName") or row.student_name_snapshot,
        "gender": snapshot.get("gender"),
        "idCardNo": snapshot.get("idCardNo"),
        "phone": row.phone_snapshot,
        "productName": snapshot.get("productName") or row.product_name_snapshot,
        "supplierId": snapshot.get("supplierId"),
        "supplierName": snapshot.get("supplierName"),
        "payeeAccount": payee_account,
        "payeeAccountText": snapshot.get("payeeAccountText") or _format_supplier_account_snapshot(payee_account),
        "groupKey": snapshot.get("groupKey"),
        "groupTotal": snapshot.get("groupTotal"),
        "defaultPayableAmount": _money(row.default_payable_amount),
        "actualPayableAmount": _money(row.actual_payable_amount),
    }


def submit_finance_supplier_expense_application_request(db: Session, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create one supplier expense application and submit approval."""
    if not payload.order_ids:
        raise AppError("FINANCE-SUPPLIER-EXPENSE-APPLICATION-ORDER-001", "请至少选择一个订单", 400)
    order_ids = [int(order_id) for order_id in payload.order_ids]
    orders = _filter_visible_orders(db, current_user, "education:student-order:menu").filter(COrder.id.in_(order_ids)).all()
    order_map = {order.id: order for order in orders}
    if len(order_map) != len(set(order_ids)):
        raise AppError("FINANCE-SUPPLIER-EXPENSE-APPLICATION-ORDER-404", "存在不可访问或不存在的订单", 404)
    ordered_rows = [order_map[order_id] for order_id in order_ids]
    active_order_ids = _active_supplier_expense_order_ids(db)
    for order in ordered_rows:
        if order.id in active_order_ids:
            raise AppError("FINANCE-SUPPLIER-EXPENSE-APPLICATION-DUP-001", f"订单【{order.order_no}】已存在供应商支出或审批中申请", 409)
        if not _is_supplier_expense_candidate(order):
            raise AppError("FINANCE-SUPPLIER-EXPENSE-APPLICATION-CANDIDATE-001", f"订单【{order.order_no}】暂不可申请供应商支出", 400)
    grouped_orders: dict[int, list[COrder]] = {}
    for order in ordered_rows:
        if not order.supplier_id:
            raise AppError("FINANCE-SUPPLIER-EXPENSE-APPLICATION-SUPPLIER-001", f"订单【{order.order_no}】未绑定供应商", 400)
        grouped_orders.setdefault(int(order.supplier_id), []).append(order)
    supplier_rows = {
        row.id: row
        for row in db.query(SystemSupplier).filter(SystemSupplier.id.in_(list(grouped_orders)), SystemSupplier.is_deleted.is_(False)).all()
    }
    if len(supplier_rows) != len(grouped_orders):
        raise AppError("FINANCE-SUPPLIER-EXPENSE-APPLICATION-SUPPLIER-404", "存在不可用的供应商", 404)
    account_ids = payload.payee_account_ids or {}
    if len(grouped_orders) == 1 and payload.payee_account_id and not account_ids:
        only_supplier_id = next(iter(grouped_orders))
        account_ids = {only_supplier_id: payload.payee_account_id}
    missing_suppliers = [supplier_rows[supplier_id].supplier_name for supplier_id in grouped_orders if not account_ids.get(supplier_id)]
    if missing_suppliers:
        raise AppError("FINANCE-SUPPLIER-EXPENSE-APPLICATION-ACCOUNT-001", f"请选择供应商【{'、'.join(missing_suppliers)}】的收款账户", 400)
    account_id_values = [int(account_ids[supplier_id]) for supplier_id in grouped_orders]
    if len(set(account_id_values)) != len(account_id_values):
        raise AppError("FINANCE-SUPPLIER-EXPENSE-APPLICATION-ACCOUNT-002", "不同供应商不能选择同一个收款账户", 400)
    accounts = {
        row.id: row
        for row in db.query(SystemSupplierPaymentAccount)
        .filter(
            SystemSupplierPaymentAccount.id.in_(account_id_values),
            SystemSupplierPaymentAccount.status == "ACTIVE",
            SystemSupplierPaymentAccount.is_deleted.is_(False),
        )
        .all()
    }
    account_snapshots: dict[int, dict[str, Any]] = {}
    for supplier_id in grouped_orders:
        account_id = int(account_ids[supplier_id])
        account = accounts.get(account_id)
        if account is None or account.supplier_id != supplier_id:
            raise AppError("FINANCE-SUPPLIER-EXPENSE-APPLICATION-ACCOUNT-404", f"请选择供应商【{supplier_rows[supplier_id].supplier_name}】的有效收款账户", 404)
        account_snapshots[supplier_id] = _serialize_supplier_account_snapshot(account)
    group_totals = {
        supplier_id: sum((_to_decimal(order.supplier_price_snapshot) for order in supplier_orders), Decimal("0.00"))
        for supplier_id, supplier_orders in grouped_orders.items()
    }
    total_amount = sum(group_totals.values(), Decimal("0.00"))
    primary_supplier_id = int(next(iter(grouped_orders)))
    multi_supplier = len(grouped_orders) > 1
    supplier_groups = [
        {
            "supplierId": supplier_id,
            "supplierName": supplier_rows[supplier_id].supplier_name,
            "orderCount": len(grouped_orders[supplier_id]),
            "totalAmount": _money(group_totals[supplier_id]),
            "payeeAccount": account_snapshots[supplier_id],
            "payeeAccountText": _format_supplier_account_snapshot(account_snapshots[supplier_id]),
        }
        for supplier_id in grouped_orders
    ]
    try:
        application = FinanceSupplierExpenseApplication(
            application_no=_generate_biz_no(db, FinanceSupplierExpenseApplication, "application_no", "GYSZC"),
            supplier_id=primary_supplier_id,
            supplier_name_snapshot="多供应商" if multi_supplier else supplier_rows[primary_supplier_id].supplier_name,
            payee_account_id=None if multi_supplier else int(account_ids[primary_supplier_id]),
            payee_account_snapshot={"supplierGroups": supplier_groups} if multi_supplier else account_snapshots[primary_supplier_id],
            order_count=len(ordered_rows),
            total_amount=float(total_amount),
            approval_status="PENDING_APPROVAL",
            payment_status="PENDING_PAYMENT",
            owner_id=current_user.id,
            source_snapshot={
                "supplierCount": len(grouped_orders),
                "supplierGroups": supplier_groups,
                "orderCount": len(ordered_rows),
                "totalAmount": _money(total_amount),
            },
            created_by=current_user.id,
            updated_by=current_user.id,
            remark=_normalize_text(payload.remark),
        )
        db.add(application)
        db.flush()
        item_rows: list[FinanceSupplierExpenseApplicationItem] = []
        for order in ordered_rows:
            supplier_id = int(order.supplier_id)
            supplier = supplier_rows[supplier_id]
            account_snapshot = account_snapshots[supplier_id]
            student_snapshot = _student_material_snapshot(order)
            amount = _to_decimal(order.supplier_price_snapshot)
            group_key = f"supplier:{supplier_id}:account:{account_snapshot.get('id')}"
            item = FinanceSupplierExpenseApplicationItem(
                application_id=application.id,
                order_id=order.id,
                order_no=order.order_no,
                student_id=order.student_id,
                customer_id=order.customer_id,
                student_name_snapshot=order.customer_name,
                phone_snapshot=order.phone,
                product_id=order.product_id,
                product_name_snapshot=order.product_name,
                supplier_product_price_id=order.supplier_product_price_id,
                default_payable_amount=float(amount),
                actual_payable_amount=float(amount),
                source_snapshot={
                    "orderNo": order.order_no,
                    "studentName": order.customer_name,
                    "gender": student_snapshot.get("sexLabel") or _gender_display(student_snapshot.get("sex") or student_snapshot.get("gender")),
                    "idCardNo": student_snapshot.get("idCardNo") or student_snapshot.get("id_card_no"),
                    "phone": order.phone,
                    "productName": order.product_name,
                    "supplierId": supplier.id,
                    "supplierName": supplier.supplier_name,
                    "supplierProductName": order.supplier_product_name_snapshot,
                    "supplierPrice": float(amount),
                    "payeeAccount": account_snapshot,
                    "payeeAccountText": _format_supplier_account_snapshot(account_snapshot),
                    "groupKey": group_key,
                    "groupTotal": _money(group_totals[supplier_id]),
                },
                created_by=current_user.id,
                updated_by=current_user.id,
            )
            db.add(item)
            item_rows.append(item)
        db.flush()
        instance = _submit_supplier_expense_approval(db, application, current_user, item_rows=item_rows)
        if application.approval_status == "APPROVED":
            handle_supplier_expense_approval_finished(db, instance, "APPROVED", current_user)
        db.add(application)
        db.commit()
        sync_feishu_approval_instance_after_commit(
            db,
            instance_id=instance.id,
            source="finance_supplier_expense",
        )
    except Exception:
        db.rollback()
        raise
    db.refresh(application)
    set_audit_target("finance_supplier_expense_application", application.id, application.application_no)
    set_audit_content(f"提交供应商支出申请【{application.application_no}】，供应商【{application.supplier_name_snapshot}】，订单数量：{len(item_rows)}")
    set_audit_diff({
        "applicationNo": application.application_no,
        "approvalInstanceId": instance.id,
        "supplierName": application.supplier_name_snapshot,
        "supplierCount": len(grouped_orders),
        "orderCount": len(item_rows),
        "totalAmount": _money(application.total_amount),
    })
    return get_finance_supplier_expense_application_detail(db, application.id, current_user)


def _submit_supplier_expense_approval(
    db: Session,
    item: FinanceSupplierExpenseApplication,
    applicant: UnifiedUser,
    *,
    item_rows: list[FinanceSupplierExpenseApplicationItem] | None = None,
) -> ApprovalInstance:
    """Create an approval instance for one supplier expense application."""
    item_rows = item_rows if item_rows is not None else _get_supplier_expense_application_items(db, item.id)
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == SUPPLIER_EXPENSE_BIZ_TYPE,
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("FINANCE-SUPPLIER-EXPENSE-APPROVAL-001", "未找到启用中的供应商支出审批定义", 400)
    version = db.query(ApprovalDefinitionVersion).filter(ApprovalDefinitionVersion.id == definition.current_version_id).first()
    if version is None:
        raise AppError("FINANCE-SUPPLIER-EXPENSE-APPROVAL-002", "供应商支出审批版本不存在", 400)
    validate_approval_dsl(version.dsl_json)
    snapshot_items = [_serialize_supplier_expense_snapshot_item(row) for row in item_rows]
    supplier_groups = []
    source_snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
    raw_supplier_groups = source_snapshot.get("supplierGroups")
    if isinstance(raw_supplier_groups, list):
        supplier_groups = [row for row in raw_supplier_groups if isinstance(row, dict)]
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type=SUPPLIER_EXPENSE_BIZ_TYPE,
        biz_id=item.id,
        biz_code=item.application_no,
        title=f"供应商支出申请 - {item.application_no} - {item.supplier_name_snapshot}",
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source="MANUAL",
        snapshot_json={
            "applicationNo": item.application_no,
            "supplierName": item.supplier_name_snapshot,
            "supplierGroups": supplier_groups,
            "orderCount": item.order_count,
            "totalAmount": _money(item.total_amount),
            "supplierExpenseItems": snapshot_items,
        },
        variables_json={
            "applicationNo": item.application_no,
            "supplierId": item.supplier_id,
            "orderCount": item.order_count,
            "totalAmount": _money(item.total_amount),
            "applicantDepartmentId": applicant.department_id,
            "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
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
    _create_action_log(db, instance.id, "SUBMIT", applicant.id, applicant.real_name, None, "RUNNING", item.remark)
    item.approval_instance_id = instance.id
    item.approval_status = "APPROVING" if not runtime["finished"] else "APPROVED"
    item.updated_by = applicant.id
    db.add(item)
    _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=applicant.id)
    return instance


def _submit_rebate_approval(
    db: Session,
    item: FinanceRebateApplication,
    applicant: UnifiedUser,
    *,
    item_rows: list[FinanceRebateApplicationItem] | None = None,
) -> ApprovalInstance:
    """Create an approval instance for one rebate application."""
    item_rows = item_rows if item_rows is not None else _get_rebate_items(db, item.id)
    channel_map = _channel_map_by_ids(db, {row.channel_id for row in item_rows if row.channel_id})
    rebate_items_snapshot = [_serialize_rebate_snapshot_item(row, channel_map.get(row.channel_id)) for row in item_rows]
    invoice_files = _rebate_application_invoice_files(item, item_rows)
    period_month = None
    for row in item_rows:
        order_snapshot = row.source_snapshot.get("order") if isinstance(row.source_snapshot, dict) else None
        if isinstance(order_snapshot, dict):
            paid_at = order_snapshot.get("paidAt")
            if paid_at:
                paid_at_text = str(paid_at)
                if len(paid_at_text) >= 7:
                    period_month = paid_at_text[:7]
                    break
    order_count = len(item_rows)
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
            "baseAmount": _money(item.base_amount) if item.base_amount is not None else None,
            "rebateRate": _money(item.rebate_rate) if item.rebate_rate is not None else None,
            "orderCount": order_count,
            "periodMonth": period_month,
            "invoiceFiles": invoice_files,
            "invoiceCount": len(invoice_files),
            "rebateItems": rebate_items_snapshot,
        },
        variables_json={
            "applicationNo": item.application_no,
            "sourceNo": item.source_no,
            "rebateAmount": _money(item.rebate_amount),
            "baseAmount": _money(item.base_amount) if item.base_amount is not None else None,
            "rebateRate": _money(item.rebate_rate) if item.rebate_rate is not None else None,
            "orderCount": order_count,
            "periodMonth": period_month,
            "applicantDepartmentId": applicant.department_id,
            "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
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
    sync_feishu_approval_instance_after_commit(
        db,
        instance_id=instance.id,
        source="finance_rebate",
    )
    db.refresh(application)
    set_audit_target("finance_rebate_application", application.id, application.application_no)
    set_audit_content(f"提交返费审批【{application.application_no}】")
    set_audit_diff({"applicationNo": application.application_no, "approvalInstanceId": instance.id, "remark": _normalize_text(remark)})
    return get_finance_rebate_application_detail(db, application.id, current_user)


def _create_or_update_rebate_fund_ledger(
    db: Session,
    application: FinanceRebateApplication,
    operator_id: int,
    *,
    confirmed: bool,
) -> FinanceFundLedger:
    """Create or update one finance fund ledger row for a rebate application."""
    ledger = None
    if application.fund_ledger_id:
        ledger = (
            db.query(FinanceFundLedger)
            .filter(FinanceFundLedger.id == application.fund_ledger_id, FinanceFundLedger.is_deleted.is_(False))
            .first()
        )
    if ledger is None:
        ledger = (
            db.query(FinanceFundLedger)
            .filter(
                FinanceFundLedger.source_table == "finance_rebate_applications",
                FinanceFundLedger.source_id == application.id,
                FinanceFundLedger.is_deleted.is_(False),
            )
            .first()
        )
    confirm_status = "CONFIRMED" if confirmed else "PENDING"
    match_status = "MATCHED" if confirmed else "UNMATCHED"
    settled_amount = application.rebate_amount if confirmed else 0
    unsettled_amount = 0 if confirmed else application.rebate_amount
    if ledger is not None:
        ledger.amount = application.rebate_amount
        ledger.occurred_at = _now_iso() if confirmed else (ledger.occurred_at or application.updated_at or _now_iso())
        ledger.counterparty_type = application.payee_type or "CHANNEL"
        ledger.counterparty_id = application.payee_id
        ledger.counterparty_name = application.payee_name
        ledger.channel_id = application.payee_id if application.payee_type == "CHANNEL" else None
        ledger.account_name = application.payee_name
        ledger.match_status = match_status
        ledger.confirm_status = confirm_status
        ledger.settled_amount = settled_amount
        ledger.unsettled_amount = unsettled_amount
        ledger.owner_id = application.owner_id
        ledger.updated_by = operator_id
        ledger.remark = "返费待付款" if not confirmed else f"返费付款，申请单号：{application.application_no}"
        db.add(ledger)
        db.flush()
        return ledger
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
        channel_id=application.payee_id if application.payee_type == "CHANNEL" else None,
        pay_method="BANK_TRANSFER",
        pay_channel="MANUAL",
        account_name=application.payee_name,
        account_no_masked=None,
        transaction_no=None,
        match_status=match_status,
        confirm_status=confirm_status,
        settled_amount=settled_amount,
        unsettled_amount=unsettled_amount,
        owner_id=application.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark="返费待付款" if not confirmed else f"返费付款，申请单号：{application.application_no}",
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
    ledger = _create_or_update_rebate_fund_ledger(db, application, current_user.id, confirmed=True)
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


def _get_appraisal_application_or_404(db: Session, application_id: int) -> FinanceAppraisalFeeApplication:
    """Fetch one appraisal fee application or raise a 404 error."""
    row = (
        db.query(FinanceAppraisalFeeApplication)
        .filter(FinanceAppraisalFeeApplication.id == application_id, FinanceAppraisalFeeApplication.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("FINANCE-APPRAISAL-NOT_FOUND-001", "鉴定费支出不存在", 404)
    return row


def _get_appraisal_items(db: Session, application_id: int) -> list[FinanceAppraisalFeeApplicationItem]:
    """Return active appraisal fee application items."""
    return (
        db.query(FinanceAppraisalFeeApplicationItem)
        .filter(
            FinanceAppraisalFeeApplicationItem.application_id == application_id,
            FinanceAppraisalFeeApplicationItem.is_deleted.is_(False),
        )
        .order_by(FinanceAppraisalFeeApplicationItem.id.asc())
        .all()
    )


def _serialize_appraisal_item(
    item: FinanceAppraisalFeeApplicationItem,
    student_id_card_map: dict[int, str | None] | None = None,
) -> dict[str, Any]:
    """Serialize one appraisal fee application item."""
    id_card_no = student_id_card_map.get(item.student_id) if student_id_card_map and item.student_id else None
    return {
        "id": item.id,
        "applicationId": item.application_id,
        "orderId": item.order_id,
        "orderNo": item.order_no,
        "studentId": item.student_id,
        "studentName": item.student_name_snapshot,
        "idCardNo": id_card_no,
        "studentPhone": item.phone_snapshot,
        "productId": item.product_id,
        "productName": item.product_name_snapshot,
        "sourceType": item.source_type,
        "orderFeeItemId": item.order_fee_item_id,
        "advancePaymentId": item.advance_payment_id,
        "feeComponentCode": item.fee_component_code,
        "feeAmount": _to_float(item.fee_amount),
        "payoutRoundNo": item.payout_round_no,
        "appraisalOrgName": item.appraisal_org_name,
        "examArrangementId": item.exam_arrangement_id,
        "examSite": _coerce_mapping(item.source_snapshot).get("examSite"),
        "validationStatus": item.validation_status,
        "validationMessage": item.validation_message,
        "paymentStatus": item.payment_status,
        "paidAt": item.paid_at.isoformat() if item.paid_at else None,
        "sourceSnapshot": item.source_snapshot or {},
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _serialize_appraisal_snapshot_item(
    item: FinanceAppraisalFeeApplicationItem,
    student_id_card_map: dict[int, str | None] | None = None,
) -> dict[str, Any]:
    """Serialize one appraisal fee item for approval snapshot display."""
    source_snapshot = _coerce_mapping(item.source_snapshot)
    id_card_no = source_snapshot.get("idCardNo") or source_snapshot.get("id_card_no")
    if not id_card_no and student_id_card_map and item.student_id:
        id_card_no = student_id_card_map.get(item.student_id)
    return {
        "orderNo": item.order_no,
        "sourceType": item.source_type,
        "advancePaymentId": item.advance_payment_id,
        "studentId": item.student_id,
        "studentName": item.student_name_snapshot,
        "idCardNo": id_card_no,
        "phone": item.phone_snapshot,
        "certificateName": source_snapshot.get("certificateName"),
        "feeAmount": _to_float(item.fee_amount),
        "payoutRoundNo": item.payout_round_no,
        "examSite": source_snapshot.get("examSite"),
    }


def _appraisal_site_summaries_from_items(items: list[FinanceAppraisalFeeApplicationItem]) -> list[dict[str, Any]]:
    """Build site amount summaries from persisted appraisal fee items."""
    return _site_amount_summary(
        [
            {
                "examSite": _coerce_mapping(item.source_snapshot).get("examSite"),
                "feeAmount": item.fee_amount,
            }
            for item in items
        ]
    )


def _unique_preview(values: list[dict[str, Any]], max_count: int = 3) -> list[dict[str, Any]]:
    """Return a de-duplicated preview list with stable order."""
    previews: list[dict[str, Any]] = []
    seen: set[str] = set()
    for value in values:
        key = "|".join(str(value.get(field) or "") for field in sorted(value))
        if key in seen:
            continue
        seen.add(key)
        previews.append(value)
        if len(previews) >= max_count:
            break
    return previews


def _build_appraisal_student_previews(
    row: FinanceAppraisalFeeApplication,
    items: list[FinanceAppraisalFeeApplicationItem],
) -> list[dict[str, Any]]:
    """Build compact student previews for an appraisal application list row."""
    values = [
        {
            "studentId": item.student_id,
            "studentName": item.student_name_snapshot,
            "studentPhone": item.phone_snapshot,
        }
        for item in items
        if item.student_id or item.student_name_snapshot or item.phone_snapshot
    ]
    if not values and (row.student_id or row.student_name or row.student_phone):
        values.append(
            {
                "studentId": row.student_id,
                "studentName": row.student_name,
                "studentPhone": row.student_phone,
            }
        )
    return _unique_preview(values)


def _build_appraisal_order_previews(
    row: FinanceAppraisalFeeApplication,
    items: list[FinanceAppraisalFeeApplicationItem],
) -> list[dict[str, Any]]:
    """Build compact order previews for an appraisal application list row."""
    values = [
        {"orderId": item.order_id, "orderNo": item.order_no}
        for item in items
        if item.order_id or item.order_no
    ]
    if not values and (row.order_id or row.order_no):
        values.append({"orderId": row.order_id, "orderNo": row.order_no})
    return _unique_preview(values)


def _serialize_appraisal_application(
    row: FinanceAppraisalFeeApplication,
    owner_name: str | None,
    processor_name: str | None = None,
    *,
    items: list[FinanceAppraisalFeeApplicationItem] | None = None,
    student_id_card_map: dict[int, str | None] | None = None,
) -> dict[str, Any]:
    """Serialize one appraisal fee application."""
    item_rows = items or []
    total_amount = row.total_amount if row.total_amount is not None else row.fee_amount
    student_count = len(
        {
            item.student_id if item.student_id is not None else f"{item.student_name_snapshot or ''}|{item.phone_snapshot or ''}"
            for item in item_rows
            if item.student_id is not None or item.student_name_snapshot or item.phone_snapshot
        }
    )
    order_count = len({item.order_id if item.order_id is not None else item.order_no for item in item_rows if item.order_id is not None or item.order_no})
    return {
        "id": row.id,
        "applicationNo": row.application_no,
        "sourceType": row.source_type,
        "sourceBatchId": row.source_batch_id,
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
        "businessSubjectId": row.business_subject_id,
        "businessSubjectName": row.business_subject_name,
        "payeeType": row.payee_type,
        "payeeId": row.payee_id,
        "payeeName": row.payee_name,
        "feeAmount": _to_float(row.fee_amount),
        "totalAmount": _to_float(total_amount),
        "itemCount": row.item_count,
        "studentCount": student_count or row.item_count or 1,
        "orderCount": order_count or row.item_count or 1,
        "studentPreviewItems": _build_appraisal_student_previews(row, item_rows),
        "orderPreviewItems": _build_appraisal_order_previews(row, item_rows),
        "siteSummaries": _appraisal_site_summaries_from_items(item_rows),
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
        "processorName": processor_name,
        "failureReason": row.failure_reason,
        "ownerId": row.owner_id,
        "ownerName": owner_name,
        "sourceSnapshot": row.source_snapshot or {},
        "items": [_serialize_appraisal_item(item, student_id_card_map) for item in item_rows],
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _reset_appraisal_fee_item_after_release(item: COrderFeeItem, operator_id: int) -> None:
    """Release one appraisal fee item after its application is rejected or canceled."""
    item.payable_biz_type = None
    item.payable_biz_id = None
    if int(item.payout_count or 0) >= int(item.payout_limit or 1):
        item.payout_status = "PAID"
        item.payable_status = "PAID"
    elif int(item.payout_count or 0) > 0:
        item.payout_status = "PARTIAL"
        item.payable_status = "PENDING"
    else:
        item.payout_status = "NONE"
        item.payable_status = "PENDING"
    item.updated_by = operator_id


def _reset_appraisal_advance_after_release(item: FinanceAppraisalFeeAdvancePayment, operator_id: int) -> None:
    """Release one advance payment document after its payout application ends."""
    if int(item.payout_count or 0) >= int(item.payout_limit or 1):
        item.payout_status = "PAID"
    elif int(item.payout_count or 0) > 0:
        item.payout_status = "PARTIAL"
    elif item.payment_status == "PAID":
        item.payout_status = "PENDING_PAYOUT"
    else:
        item.payout_status = "WAIT_PAYMENT"
    item.updated_by = operator_id


def create_finance_appraisal_fee_application_from_orders(
    db: Session,
    current_user: UnifiedUser,
    *,
    order_ids: list[int],
    appraisal_org_name: str | None = None,
    apply_reason: str | None = None,
) -> dict[str, Any]:
    """Create appraisal fee payout applications grouped by payment business subject."""
    normalized_org_name = _normalize_text(appraisal_org_name) or DEFAULT_APPRAISAL_ORG_NAME
    eligible, ineligible, fee_map, advance_map, order_map, student_map, arrangement_map = _appraisal_fee_candidates(
        db,
        current_user,
        order_ids,
        appraisal_org_name=normalized_org_name,
    )
    if not eligible:
        first_reason = ineligible[0].get("reason") if ineligible else "没有可申请的鉴定费订单"
        raise AppError("FINANCE-APPRAISAL-CREATE-001", str(first_reason), 400)

    grouped: dict[int, list[dict[str, Any]]] = {}
    for candidate in eligible:
        subject_id = candidate.get("businessSubjectId")
        if not subject_id:
            continue
        grouped.setdefault(int(subject_id), []).append(candidate)
    if not grouped:
        raise AppError("FINANCE-APPRAISAL-CREATE-002", "可申请订单未识别到支付主体，无法创建鉴定费支出审批", 400)

    created: list[tuple[FinanceAppraisalFeeApplication, ApprovalInstance, list[FinanceAppraisalFeeApplicationItem]]] = []
    for subject_id, candidates in grouped.items():
        total_amount = sum((_to_decimal(item["feeAmount"]) for item in candidates), Decimal("0.00"))
        first = candidates[0]
        subject_name = _normalize_text(first.get("businessSubjectName")) or str(subject_id)
        application = FinanceAppraisalFeeApplication(
            application_no=_generate_biz_no(db, FinanceAppraisalFeeApplication, "application_no", "AF"),
            source_type="EXAM_SHORTLIST_IMPORT",
            fee_type="APPRAISAL_FEE",
            student_id=first.get("studentId"),
            student_name=first.get("studentName"),
            student_phone=first.get("studentPhone"),
            order_id=first.get("orderId"),
            order_no=first.get("orderNo"),
            appraisal_org_name=normalized_org_name,
            business_subject_id=subject_id,
            business_subject_name=subject_name,
            payee_type="APPRAISAL_ORG",
            payee_name=normalized_org_name,
            fee_amount=float(total_amount),
            total_amount=float(total_amount),
            item_count=len(candidates),
            apply_reason=_normalize_text(apply_reason),
            approval_status="PENDING_APPROVAL",
            payment_status="PENDING_PAYMENT",
            owner_id=current_user.id,
            created_by=current_user.id,
            updated_by=current_user.id,
            source_snapshot={
                "orderIds": [item["orderId"] for item in candidates],
                "allOrderIds": [item["orderId"] for item in eligible],
                "ineligibleItems": ineligible,
                "source": "exam_shortlist_import",
                "businessSubjectId": subject_id,
                "businessSubjectName": subject_name,
                "siteSummaries": _site_amount_summary(candidates),
            },
        )
        db.add(application)
        db.flush()

        item_rows: list[FinanceAppraisalFeeApplicationItem] = []
        for candidate in candidates:
            order = order_map[int(candidate["orderId"])]
            source_type = str(candidate.get("sourceType") or "ORDER_FEE_ITEM")
            fee_item = fee_map.get(int(candidate["orderId"]))
            advance = advance_map.get(int(candidate["orderId"]))
            student = student_map.get(order.student_id) if order.student_id else None
            arrangement = arrangement_map.get(order.id)
            application_item = FinanceAppraisalFeeApplicationItem(
                application_id=application.id,
                source_type=source_type,
                order_id=order.id,
                order_no=order.order_no,
                student_id=student.id if student else order.student_id,
                student_name_snapshot=student.student_name if student else order.customer_name,
                phone_snapshot=student.phone if student else order.phone,
                product_id=order.product_id,
                product_name_snapshot=order.product_name,
                order_fee_item_id=fee_item.id if fee_item else None,
                advance_payment_id=advance.id if advance else None,
                fee_component_code=fee_item.component_code if fee_item else "APPRAISAL_FEE",
                fee_amount=_money(candidate.get("feeAmount")),
                payout_round_no=int(((fee_item.payout_count if fee_item else advance.payout_count) or 0) + 1),
                appraisal_org_name=normalized_org_name,
                exam_arrangement_id=arrangement.id if arrangement else None,
                validation_status="PASSED",
                payment_status="PENDING_PAYMENT",
                source_snapshot={
                    "orderNo": order.order_no,
                    "sourceType": source_type,
                    "feeItemId": fee_item.id if fee_item else None,
                    "advancePaymentId": advance.id if advance else None,
                    "advanceNo": advance.advance_no if advance else None,
                    "idCardNo": student.id_card_no if student else None,
                    "certificateName": order.certificate_name,
                    "payoutLimit": fee_item.payout_limit if fee_item else advance.payout_limit,
                    "payoutCountBefore": fee_item.payout_count if fee_item else advance.payout_count,
                    "arrangementId": arrangement.id if arrangement else None,
                    "examSite": candidate.get("examSite"),
                    "businessSubjectId": subject_id,
                    "businessSubjectName": subject_name,
                },
                created_by=current_user.id,
                updated_by=current_user.id,
            )
            if fee_item is not None:
                fee_item.payout_status = "APPROVING"
                fee_item.payable_status = "APPROVING"
                fee_item.payable_biz_type = APPRAISAL_FEE_BIZ_TYPE
                fee_item.payable_biz_id = application.id
                fee_item.last_appraisal_application_id = application.id
                fee_item.updated_by = current_user.id
                db.add(fee_item)
            if advance is not None:
                advance.payout_status = "APPROVING"
                advance.last_appraisal_application_id = application.id
                advance.updated_by = current_user.id
                db.add(advance)
            db.add(application_item)
            item_rows.append(application_item)
        db.flush()
        instance = _submit_appraisal_fee_approval(db, application, current_user, item_rows=item_rows)
        db.add(application)
        created.append((application, instance, item_rows))
    db.commit()
    for _application, instance, _rows in created:
        sync_feishu_approval_instance_after_commit(
            db,
            instance_id=instance.id,
            source="finance_appraisal_fee",
        )
    application_ids = [application.id for application, _instance, _rows in created]
    applications = [get_finance_appraisal_fee_application_detail(db, application_id, current_user) for application_id in application_ids]
    total_amount = sum((_to_decimal(item["feeAmount"]) for item in eligible), Decimal("0.00"))
    set_audit_target("finance_appraisal_fee_application", application_ids[0] if len(application_ids) == 1 else None, "鉴定费支出")
    set_audit_content(f"按支付主体发起鉴定费支出申请 {len(applications)} 单，共 {len(eligible)} 人，金额 {_money(total_amount):.2f} 元")
    set_audit_diff(
        {
            "applicationNos": [item["applicationNo"] for item in applications],
            "itemCount": len(eligible),
            "totalAmount": float(_money(total_amount)),
            "businessSubjectCount": len(applications),
        }
    )
    return {"applications": applications, "applicationCount": len(applications), "totalAmount": float(_money(total_amount))}


def _submit_appraisal_fee_approval(
    db: Session,
    item: FinanceAppraisalFeeApplication,
    applicant: UnifiedUser,
    *,
    item_rows: list[FinanceAppraisalFeeApplicationItem] | None = None,
) -> ApprovalInstance:
    """Create an approval instance for one appraisal fee payout application."""
    item_rows = item_rows if item_rows is not None else _get_appraisal_items(db, item.id)
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == APPRAISAL_FEE_BIZ_TYPE,
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("FINANCE-APPRAISAL-APPROVAL-001", "未找到启用中的鉴定费支出审批定义", 400)
    version = db.query(ApprovalDefinitionVersion).filter(ApprovalDefinitionVersion.id == definition.current_version_id).first()
    if version is None:
        raise AppError("FINANCE-APPRAISAL-APPROVAL-002", "鉴定费支出审批版本不存在", 400)
    validate_approval_dsl(version.dsl_json)
    total_amount = item.total_amount if item.total_amount is not None else item.fee_amount
    student_id_card_map = {
        student.id: student.id_card_no
        for student in db.query(Student.id, Student.id_card_no)
        .filter(
            Student.id.in_([row.student_id for row in item_rows if row.student_id] or [-1]),
            Student.is_deleted.is_(False),
        )
        .all()
    }
    snapshot_items = [_serialize_appraisal_snapshot_item(row, student_id_card_map) for row in item_rows]
    site_summaries = _appraisal_site_summaries_from_items(item_rows)
    site_names = [summary["examSite"] for summary in site_summaries if summary.get("examSite")]
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type=APPRAISAL_FEE_BIZ_TYPE,
        biz_id=item.id,
        biz_code=item.application_no,
        title=f"鉴定费支出申请 - {item.business_subject_name or '未识别主体'} - {len(item_rows)}人 - ¥{_money(total_amount):.2f}",
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source="MANUAL",
        snapshot_json={
            "applicationNo": item.application_no,
            "appraisalOrgName": "、".join(site_names) if site_names else None,
            "businessSubjectName": item.business_subject_name,
            "totalAmount": _money(total_amount),
            "itemCount": len(item_rows),
            "applyReason": item.apply_reason,
            "siteSummaries": site_summaries,
            "appraisalFeeItems": snapshot_items,
        },
        variables_json={
            "applicationNo": item.application_no,
            "amount": _money(total_amount),
            "totalAmount": _money(total_amount),
            "itemCount": len(item_rows),
            "businessSubjectId": item.business_subject_id,
            "businessSubjectName": item.business_subject_name,
            "businessSubject": item.business_subject_name,
            "applicantDepartmentId": applicant.department_id,
            "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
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
    _create_action_log(db, instance.id, "SUBMIT", applicant.id, applicant.real_name, None, "RUNNING", item.apply_reason)
    item.approval_instance_id = instance.id
    item.approval_status = "APPROVING" if not runtime["finished"] else "APPROVED"
    item.payment_status = "PENDING_PAYMENT"
    item.updated_by = applicant.id
    db.add(item)
    _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=applicant.id)
    return instance


def _create_or_update_appraisal_fund_ledger(
    db: Session,
    application: FinanceAppraisalFeeApplication,
    operator_id: int,
    *,
    confirmed: bool,
) -> FinanceFundLedger:
    """Create or update one expense ledger for an appraisal fee application."""
    amount = application.total_amount if application.total_amount is not None else application.fee_amount
    ledger = None
    if application.fund_ledger_id:
        ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == application.fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        ledger = (
            db.query(FinanceFundLedger)
            .filter(
                FinanceFundLedger.source_table == "finance_appraisal_fee_applications",
                FinanceFundLedger.source_id == application.id,
                FinanceFundLedger.is_deleted.is_(False),
            )
            .first()
        )
    confirm_status = "CONFIRMED" if confirmed else "PENDING"
    match_status = "MATCHED" if confirmed else "UNMATCHED"
    settled_amount = amount if confirmed else 0
    unsettled_amount = 0 if confirmed else amount
    if ledger is None:
        ledger = FinanceFundLedger(
            ledger_no=_generate_biz_no(db, FinanceFundLedger, "ledger_no", "FL"),
            direction="EXPENSE",
            biz_type="APPRAISAL_FEE_PAYMENT",
            source_table="finance_appraisal_fee_applications",
            source_id=application.id,
            source_no=application.application_no,
            created_by=operator_id,
        )
    ledger.amount = amount
    ledger.occurred_at = _now_iso() if confirmed else (ledger.occurred_at or application.updated_at or _now_iso())
    ledger.counterparty_type = application.payee_type or "APPRAISAL_ORG"
    ledger.counterparty_id = application.payee_id
    ledger.counterparty_name = application.payee_name or application.appraisal_org_name
    ledger.pay_method = "BANK_TRANSFER"
    ledger.pay_channel = "MANUAL"
    ledger.account_name = application.payee_name or application.appraisal_org_name
    ledger.match_status = match_status
    ledger.confirm_status = confirm_status
    ledger.settled_amount = settled_amount
    ledger.unsettled_amount = unsettled_amount
    ledger.owner_id = application.owner_id
    ledger.updated_by = operator_id
    ledger.remark = "鉴定费待付款" if not confirmed else f"鉴定费付款，申请单号：{application.application_no}"
    db.add(ledger)
    db.flush()
    return ledger


def handle_appraisal_fee_approval_finished(db: Session, instance: ApprovalInstance, target_status: str, operator: UnifiedUser) -> None:
    """Apply appraisal fee application state after approval finishes."""
    application = db.query(FinanceAppraisalFeeApplication).filter(FinanceAppraisalFeeApplication.id == instance.biz_id, FinanceAppraisalFeeApplication.is_deleted.is_(False)).first()
    if application is None:
        return
    items = _get_appraisal_items(db, application.id)
    fee_item_ids = [item.order_fee_item_id for item in items if item.order_fee_item_id]
    advance_ids = [item.advance_payment_id for item in items if item.advance_payment_id]
    fee_items = {
        item.id: item
        for item in db.query(COrderFeeItem)
        .filter(COrderFeeItem.id.in_(fee_item_ids or [-1]), COrderFeeItem.is_deleted.is_(False))
        .all()
    }
    advance_items = {
        item.id: item
        for item in db.query(FinanceAppraisalFeeAdvancePayment)
        .filter(FinanceAppraisalFeeAdvancePayment.id.in_(advance_ids or [-1]), FinanceAppraisalFeeAdvancePayment.is_deleted.is_(False))
        .all()
    }
    if target_status == "REJECTED":
        application.approval_status = "APPROVAL_REJECTED"
        application.payment_status = "CANCELLED"
        for row in items:
            row.payment_status = "CANCELLED"
            row.updated_by = operator.id
            db.add(row)
            fee_item = fee_items.get(row.order_fee_item_id)
            if fee_item:
                _reset_appraisal_fee_item_after_release(fee_item, operator.id)
                db.add(fee_item)
            advance = advance_items.get(row.advance_payment_id)
            if advance:
                _reset_appraisal_advance_after_release(advance, operator.id)
                db.add(advance)
    elif target_status == "CANCELED":
        application.approval_status = "CANCELLED"
        application.payment_status = "CANCELLED"
        for row in items:
            row.payment_status = "CANCELLED"
            row.updated_by = operator.id
            db.add(row)
            fee_item = fee_items.get(row.order_fee_item_id)
            if fee_item:
                _reset_appraisal_fee_item_after_release(fee_item, operator.id)
                db.add(fee_item)
            advance = advance_items.get(row.advance_payment_id)
            if advance:
                _reset_appraisal_advance_after_release(advance, operator.id)
                db.add(advance)
    elif target_status == "APPROVED":
        application.approval_status = "APPROVED"
        application.payment_status = "PENDING_PAYMENT"
        ledger = _create_or_update_appraisal_fund_ledger(db, application, operator.id, confirmed=False)
        application.fund_ledger_id = ledger.id
        for row in items:
            row.payment_status = "PENDING_PAYMENT"
            row.updated_by = operator.id
            db.add(row)
            fee_item = fee_items.get(row.order_fee_item_id)
            if fee_item:
                fee_item.payout_status = "APPROVED_PENDING_PAY"
                fee_item.payable_status = "PENDING_PAYMENT"
                fee_item.payable_biz_type = APPRAISAL_FEE_BIZ_TYPE
                fee_item.payable_biz_id = application.id
                fee_item.last_appraisal_application_id = application.id
                fee_item.updated_by = operator.id
                db.add(fee_item)
            advance = advance_items.get(row.advance_payment_id)
            if advance:
                advance.payout_status = "PENDING_PAYMENT"
                advance.last_appraisal_application_id = application.id
                advance.updated_by = operator.id
                db.add(advance)
    application.updated_by = operator.id
    db.add(application)


def pay_finance_appraisal_fee_application(db: Session, application_id: int, current_user: UnifiedUser, remark: str | None = None) -> dict[str, Any]:
    """Confirm appraisal fee payment and mark related order fee items as paid."""
    application = _get_appraisal_application_or_404(db, application_id)
    if application.approval_status != "APPROVED":
        raise AppError("FINANCE-APPRAISAL-PAY-001", "鉴定费支出未审批通过，不能付款", 400)
    if application.payment_status == "PAID":
        raise AppError("FINANCE-APPRAISAL-PAY-002", "鉴定费支出已付款", 409)
    items = _get_appraisal_items(db, application.id)
    if not items:
        raise AppError("FINANCE-APPRAISAL-PAY-003", "鉴定费支出明细为空", 400)
    ledger = _create_or_update_appraisal_fund_ledger(db, application, current_user.id, confirmed=True)
    now = _now_iso()
    fee_item_ids = [item.order_fee_item_id for item in items if item.order_fee_item_id]
    advance_ids = [item.advance_payment_id for item in items if item.advance_payment_id]
    fee_items = {
        item.id: item
        for item in db.query(COrderFeeItem)
        .filter(COrderFeeItem.id.in_(fee_item_ids or [-1]), COrderFeeItem.is_deleted.is_(False))
        .all()
    }
    advance_items = {
        item.id: item
        for item in db.query(FinanceAppraisalFeeAdvancePayment)
        .filter(FinanceAppraisalFeeAdvancePayment.id.in_(advance_ids or [-1]), FinanceAppraisalFeeAdvancePayment.is_deleted.is_(False))
        .all()
    }
    for row in items:
        row.payment_status = "PAID"
        row.paid_at = now
        row.updated_by = current_user.id
        db.add(row)
        fee_item = fee_items.get(row.order_fee_item_id)
        if fee_item is not None:
            fee_item.payout_count = int(fee_item.payout_count or 0) + 1
            fee_item.payout_status = "PAID" if int(fee_item.payout_count or 0) >= int(fee_item.payout_limit or 1) else "PARTIAL"
            fee_item.payable_status = "PAID" if fee_item.payout_status == "PAID" else "PENDING"
            fee_item.payable_biz_type = None
            fee_item.payable_biz_id = None
            fee_item.last_appraisal_application_id = application.id
            fee_item.last_paid_at = now
            fee_item.updated_by = current_user.id
            db.add(fee_item)
        advance = advance_items.get(row.advance_payment_id)
        if advance is not None:
            advance.payout_count = int(advance.payout_count or 0) + 1
            advance.payout_status = "PAID" if int(advance.payout_count or 0) >= int(advance.payout_limit or 1) else "PARTIAL"
            advance.last_appraisal_application_id = application.id
            advance.last_paid_at = now
            advance.updated_by = current_user.id
            db.add(advance)
    amount = application.total_amount if application.total_amount is not None else application.fee_amount
    application.payment_status = "PAID"
    application.paid_amount = amount
    application.paid_at = now
    application.processor_id = current_user.id
    application.fund_ledger_id = ledger.id
    application.updated_by = current_user.id
    application.remark = _normalize_text(remark) or application.remark
    db.add(application)
    db.commit()
    db.refresh(application)
    set_audit_target("finance_appraisal_fee_application", application.id, application.application_no)
    set_audit_content(f"确认鉴定费付款【{application.application_no}】，付款金额 {_money(amount):.2f} 元")
    set_audit_diff({"applicationNo": application.application_no, "ledgerNo": ledger.ledger_no, "amount": _money(amount), "itemCount": len(items)})
    return get_finance_appraisal_fee_application_detail(db, application.id, current_user)


def serialize_appraisal_fee_advance_payment(item: FinanceAppraisalFeeAdvancePayment) -> dict[str, Any]:
    """Serialize one appraisal fee advance payment document."""
    return {
        "id": item.id,
        "advancePaymentId": item.id,
        "advanceNo": item.advance_no,
        "sourceOrderId": item.source_order_id,
        "sourceOrderNo": item.source_order_no,
        "studentId": item.student_id,
        "customerId": item.customer_id,
        "studentName": item.student_name_snapshot,
        "studentPhone": item.phone_snapshot,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name,
        "examArrangementId": item.exam_arrangement_id,
        "amount": _to_float(item.amount),
        "paidAmount": _to_float(item.paid_amount),
        "paymentStatus": item.payment_status,
        "payoutStatus": item.payout_status,
        "payoutCount": item.payout_count,
        "payoutLimit": item.payout_limit,
        "paymentOrderId": item.payment_order_id,
        "paymentRecordId": item.payment_record_id,
        "fundLedgerId": item.fund_ledger_id,
        "lastAppraisalApplicationId": item.last_appraisal_application_id,
        "paidAt": item.paid_at.isoformat() if item.paid_at else None,
        "lastPaidAt": item.last_paid_at.isoformat() if item.last_paid_at else None,
        "ownerId": item.owner_id,
        "sourceSnapshot": item.source_snapshot or {},
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def get_appraisal_fee_advance_payment_or_404(db: Session, advance_payment_id: int) -> FinanceAppraisalFeeAdvancePayment:
    """Fetch one active appraisal fee advance payment or raise a 404 error."""
    row = (
        db.query(FinanceAppraisalFeeAdvancePayment)
        .filter(FinanceAppraisalFeeAdvancePayment.id == advance_payment_id, FinanceAppraisalFeeAdvancePayment.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("FINANCE-APPRAISAL-ADVANCE-404", "代缴鉴定费单据不存在", 404)
    return row


def assert_appraisal_fee_advance_access(db: Session, current_user: UnifiedUser, item: FinanceAppraisalFeeAdvancePayment) -> None:
    """Ensure the current user can access one appraisal advance payment document."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:lifecycle:fire-operator:menu")
    scoped = _apply_related_scope(
        db.query(FinanceAppraisalFeeAdvancePayment).filter(
            FinanceAppraisalFeeAdvancePayment.id == item.id,
            FinanceAppraisalFeeAdvancePayment.is_deleted.is_(False),
        ),
        FinanceAppraisalFeeAdvancePayment.owner_id,
        FinanceAppraisalFeeAdvancePayment.created_by,
        visible_user_ids,
    ).first()
    if scoped is None:
        raise AppError("AUTH-FORBIDDEN-003", "当前代缴鉴定费单据无权限访问", 403)


def create_appraisal_fee_advance_payment(db: Session, current_user: UnifiedUser, order_id: int, amount: float | None = None, remark: str | None = None) -> dict[str, Any]:
    """Create an independent appraisal fee advance payment document for student online payment."""
    source_order = _filter_visible_orders(db, current_user, "education:lifecycle:fire-operator:menu").filter(COrder.id == order_id).first()
    if source_order is None:
        raise AppError("FINANCE-APPRAISAL-ADVANCE-ORDER-404", "订单不存在或无权限访问", 404)
    eligible, ineligible, _fee_map, _advance_map, _order_map, _student_map, arrangement_map = _appraisal_fee_candidates(db, current_user, [source_order.id])
    arrangement = arrangement_map.get(source_order.id)
    if eligible:
        raise AppError("FINANCE-APPRAISAL-ADVANCE-ORDER-001", "该订单鉴定费尚可申请支出，不需要发起代缴", 400)
    reason = str(ineligible[0].get("reason")) if ineligible else ""
    if reason not in APPRAISAL_FEE_ADVANCE_ALLOWED_REASONS:
        raise AppError("FINANCE-APPRAISAL-ADVANCE-ORDER-002", reason or "当前订单不能发起代缴鉴定费", 400)
    advance_amount = _to_decimal(amount if amount is not None else 295)
    if advance_amount <= Decimal("0"):
        raise AppError("FINANCE-APPRAISAL-ADVANCE-AMOUNT-001", "代缴鉴定费金额必须大于0", 400)
    existing = (
        db.query(FinanceAppraisalFeeAdvancePayment)
        .filter(
            FinanceAppraisalFeeAdvancePayment.source_order_id == source_order.id,
            FinanceAppraisalFeeAdvancePayment.exam_arrangement_id == (arrangement.id if arrangement else None),
            FinanceAppraisalFeeAdvancePayment.payment_status != "PAID",
            FinanceAppraisalFeeAdvancePayment.is_deleted.is_(False),
        )
        .order_by(FinanceAppraisalFeeAdvancePayment.id.desc())
        .first()
    )
    if existing is not None:
        set_audit_target("finance_appraisal_fee_advance_payment", existing.id, existing.advance_no)
        set_audit_content(f"复用订单【{source_order.order_no}】代缴鉴定费单据【{existing.advance_no}】")
        return {**serialize_appraisal_fee_advance_payment(existing), "reused": True}
    item = FinanceAppraisalFeeAdvancePayment(
        advance_no=_generate_biz_no(db, FinanceAppraisalFeeAdvancePayment, "advance_no", "AFAP"),
        source_order_id=source_order.id,
        source_order_no=source_order.order_no,
        student_id=source_order.student_id,
        customer_id=source_order.customer_id,
        student_name_snapshot=source_order.customer_name,
        phone_snapshot=source_order.phone,
        certificate_id=source_order.certificate_id,
        certificate_name=source_order.certificate_name,
        exam_arrangement_id=arrangement.id if arrangement else None,
        amount=float(advance_amount),
        paid_amount=0,
        payment_status="UNPAID",
        payout_status="WAIT_PAYMENT",
        payout_count=0,
        payout_limit=1,
        owner_id=source_order.owner_id,
        source_snapshot={
            "sourceOrderId": source_order.id,
            "sourceOrderNo": source_order.order_no,
            "productId": source_order.product_id,
            "productName": source_order.product_name,
            "examArrangementId": arrangement.id if arrangement else None,
        },
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(remark),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("finance_appraisal_fee_advance_payment", item.id, item.advance_no)
    set_audit_content(f"为订单【{source_order.order_no}】创建代缴鉴定费单据【{item.advance_no}】，金额 {_money(advance_amount):.2f} 元")
    set_audit_diff({"sourceOrderNo": source_order.order_no, "advanceNo": item.advance_no, "amount": _money(advance_amount)})
    return {**serialize_appraisal_fee_advance_payment(item), "reused": False}


def list_finance_rebate_applications(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    approval_status: str | None = None,
    payment_status: str | None = None,
    only_approved: bool = True,
    created_from: str | None = None,
    created_to: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List rebate applications with related-data scope."""
    query = db.query(FinanceRebateApplication).filter(FinanceRebateApplication.is_deleted.is_(False))
    query = _apply_related_scope(
        query,
        FinanceRebateApplication.owner_id,
        FinanceRebateApplication.created_by,
        _get_scope_user_ids(db, current_user, "finance:rebate-application:view")[1],
    )
    if keyword:
        normalized_keyword = keyword.strip()
        if normalized_keyword:
            like = f"%{normalized_keyword}%"
            detail_match = exists().where(
                and_(
                    FinanceRebateApplicationItem.application_id == FinanceRebateApplication.id,
                    FinanceRebateApplicationItem.is_deleted.is_(False),
                    or_(
                        FinanceRebateApplicationItem.order_no.ilike(like),
                        FinanceRebateApplicationItem.phone_snapshot.ilike(like),
                        exists().where(
                            and_(
                                Student.id == FinanceRebateApplicationItem.student_id,
                                Student.is_deleted.is_(False),
                                Student.id_card_no.ilike(like),
                            )
                        ),
                    ),
                )
            )
            query = query.filter(
                or_(
                    FinanceRebateApplication.application_no.ilike(like),
                    FinanceRebateApplication.source_no.ilike(like),
                    FinanceRebateApplication.payee_name.ilike(like),
                    detail_match,
                )
            )
    if only_approved:
        query = query.filter(FinanceRebateApplication.approval_status == "APPROVED")
    if approval_status:
        query = query.filter(FinanceRebateApplication.approval_status == approval_status)
    if payment_status:
        query = query.filter(FinanceRebateApplication.payment_status == payment_status)
    created_start = _parse_datetime(created_from, "申请开始时间")
    if created_start:
        query = query.filter(FinanceRebateApplication.created_at >= created_start)
    created_end = _parse_datetime(created_to, "申请结束时间")
    if created_end:
        if len(created_to or "") <= 10:
            query = query.filter(FinanceRebateApplication.created_at < created_end + timedelta(days=1))
        else:
            query = query.filter(FinanceRebateApplication.created_at <= created_end)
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
    channel_map = _channel_map_by_ids(db, {item.channel_id for item in items if item.channel_id})
    student_id_card_map = {
        student.id: student.id_card_no
        for student in db.query(Student.id, Student.id_card_no)
        .filter(Student.id.in_({item.student_id for item in items if item.student_id} or {-1}), Student.is_deleted.is_(False))
        .all()
    }
    return [
        _serialize_rebate_application(
            row,
            owner_map.get(row.owner_id, {}).get("name"),
            finance_map.get(row.finance_processor_id, {}).get("name"),
            items=item_map.get(row.id, []),
            channel_map=channel_map,
            student_id_card_map=student_id_card_map,
        )
        for row in rows
    ], total


def count_pending_finance_rebate_applications(db: Session, current_user: UnifiedUser) -> int:
    """Count approved rebate applications that still need payment confirmation."""
    query = db.query(FinanceRebateApplication.id).filter(
        FinanceRebateApplication.approval_status == "APPROVED",
        FinanceRebateApplication.payment_status != "PAID",
        FinanceRebateApplication.is_deleted.is_(False),
    )
    query = _apply_related_scope(
        query,
        FinanceRebateApplication.owner_id,
        FinanceRebateApplication.created_by,
        _get_scope_user_ids(db, current_user, "finance:rebate-application:view")[1],
    )
    return query.count()


def count_pending_finance_appraisal_fee_applications(db: Session, current_user: UnifiedUser) -> int:
    """Count approved appraisal fee applications that still need payment confirmation."""
    query = db.query(FinanceAppraisalFeeApplication.id).filter(
        FinanceAppraisalFeeApplication.approval_status == "APPROVED",
        FinanceAppraisalFeeApplication.payment_status.in_(["PENDING_PAYMENT", "PAYING", "PAY_FAILED"]),
        FinanceAppraisalFeeApplication.is_deleted.is_(False),
    )
    query = _apply_related_scope(
        query,
        FinanceAppraisalFeeApplication.owner_id,
        FinanceAppraisalFeeApplication.created_by,
        _get_scope_user_ids(db, current_user, "finance:appraisal-fee-application:view")[1],
    )
    return query.count()


def count_pending_finance_invoice_applications(db: Session, current_user: UnifiedUser) -> int:
    """Count invoice applications requiring finance attention."""
    query = db.query(FinanceInvoiceApplication.id).filter(
        FinanceInvoiceApplication.status.in_(["PENDING_ISSUE", "EXCEPTION", "PENDING_RED_FLUSH"]),
        FinanceInvoiceApplication.is_deleted.is_(False),
    )
    query = _apply_related_scope(
        query,
        FinanceInvoiceApplication.owner_id,
        FinanceInvoiceApplication.created_by,
        _get_scope_user_ids(db, current_user, "finance:invoice-application:view")[1],
    )
    return query.count()


def _build_appraisal_application_query(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    approval_status: str | None = None,
    payment_status: str | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
):
    """Build the scoped appraisal fee application query used by list and export."""
    query = db.query(FinanceAppraisalFeeApplication).filter(FinanceAppraisalFeeApplication.is_deleted.is_(False))
    query = _apply_related_scope(
        query,
        FinanceAppraisalFeeApplication.owner_id,
        FinanceAppraisalFeeApplication.created_by,
        _get_scope_user_ids(db, current_user, "finance:appraisal-fee-application:view")[1],
    )
    if keyword:
        normalized_keyword = keyword.strip()
        if normalized_keyword:
            like = f"%{normalized_keyword}%"
            detail_match = exists().where(
                and_(
                    FinanceAppraisalFeeApplicationItem.application_id == FinanceAppraisalFeeApplication.id,
                    FinanceAppraisalFeeApplicationItem.is_deleted.is_(False),
                    or_(
                        FinanceAppraisalFeeApplicationItem.order_no.ilike(like),
                        FinanceAppraisalFeeApplicationItem.student_name_snapshot.ilike(like),
                        FinanceAppraisalFeeApplicationItem.phone_snapshot.ilike(like),
                        FinanceAppraisalFeeApplicationItem.product_name_snapshot.ilike(like),
                    ),
                )
            )
            query = query.filter(
                or_(
                    FinanceAppraisalFeeApplication.application_no.ilike(like),
                    FinanceAppraisalFeeApplication.order_no.ilike(like),
                    FinanceAppraisalFeeApplication.student_name.ilike(like),
                    FinanceAppraisalFeeApplication.student_phone.ilike(like),
                    FinanceAppraisalFeeApplication.payee_name.ilike(like),
                    detail_match,
                )
            )
    if approval_status:
        query = query.filter(FinanceAppraisalFeeApplication.approval_status == approval_status)
    if payment_status:
        query = query.filter(FinanceAppraisalFeeApplication.payment_status == payment_status)
    created_start = _parse_datetime(created_from, "申请开始时间")
    if created_start:
        query = query.filter(FinanceAppraisalFeeApplication.created_at >= created_start)
    created_end = _parse_datetime(created_to, "申请结束时间")
    if created_end:
        if len(created_to or "") <= 10:
            query = query.filter(FinanceAppraisalFeeApplication.created_at < created_end + timedelta(days=1))
        else:
            query = query.filter(FinanceAppraisalFeeApplication.created_at <= created_end)
    return query


def get_finance_rebate_application_detail(db: Session, application_id: int, current_user: UnifiedUser):
    """Get one rebate application detail."""
    row = _get_rebate_application_or_404(db, application_id)
    visible_user_ids = _get_scope_user_ids(db, current_user, "finance:rebate-application:view")[1]
    if visible_user_ids is not None and {candidate for candidate in [row.owner_id, row.created_by] if candidate is not None}.isdisjoint(visible_user_ids):
        raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)
    item_rows = _get_rebate_items(db, row.id)
    owner_map = _get_user_profile_map(db, {value for value in [row.owner_id, row.finance_processor_id] if value})
    channel_map = _channel_map_by_ids(db, {item.channel_id for item in item_rows if item.channel_id})
    student_id_card_map = {
        student.id: student.id_card_no
        for student in db.query(Student.id, Student.id_card_no)
        .filter(Student.id.in_({item.student_id for item in item_rows if item.student_id} or {-1}), Student.is_deleted.is_(False))
        .all()
    }
    return _serialize_rebate_application(
        row,
        owner_map.get(row.owner_id, {}).get("name"),
        owner_map.get(row.finance_processor_id, {}).get("name"),
        items=item_rows,
        channel_map=channel_map,
        student_id_card_map=student_id_card_map,
    )


def list_finance_appraisal_fee_applications(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    approval_status: str | None = None,
    payment_status: str | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    """List appraisal fee applications with related-data scope."""
    query = _build_appraisal_application_query(
        db,
        current_user,
        keyword=keyword,
        approval_status=approval_status,
        payment_status=payment_status,
        created_from=created_from,
        created_to=created_to,
    )
    total = query.count()
    rows = query.order_by(FinanceAppraisalFeeApplication.created_at.desc(), FinanceAppraisalFeeApplication.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    item_rows = (
        db.query(FinanceAppraisalFeeApplicationItem)
        .filter(
            FinanceAppraisalFeeApplicationItem.application_id.in_([row.id for row in rows] or [-1]),
            FinanceAppraisalFeeApplicationItem.is_deleted.is_(False),
        )
        .order_by(FinanceAppraisalFeeApplicationItem.id.asc())
        .all()
    )
    item_map: dict[int, list[FinanceAppraisalFeeApplicationItem]] = {}
    for item in item_rows:
        item_map.setdefault(item.application_id, []).append(item)
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    processor_map = _get_user_profile_map(db, {row.processor_id for row in rows if row.processor_id})
    return [
        _serialize_appraisal_application(
            row,
            owner_map.get(row.owner_id, {}).get("name"),
            processor_map.get(row.processor_id, {}).get("name"),
            items=item_map.get(row.id, []),
        )
        for row in rows
    ], total


def export_finance_appraisal_fee_applications(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    approval_status: str | None = None,
    payment_status: str | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    limit: int = 50000,
) -> tuple[list[dict[str, Any]], int]:
    """Return appraisal fee application detail rows for CSV export."""
    query = _build_appraisal_application_query(
        db,
        current_user,
        keyword=keyword,
        approval_status=approval_status,
        payment_status=payment_status,
        created_from=created_from,
        created_to=created_to,
    )
    applications = query.order_by(FinanceAppraisalFeeApplication.created_at.desc(), FinanceAppraisalFeeApplication.id.desc()).limit(limit).all()
    items = (
        db.query(FinanceAppraisalFeeApplicationItem, FinanceAppraisalFeeApplication)
        .join(FinanceAppraisalFeeApplication, FinanceAppraisalFeeApplication.id == FinanceAppraisalFeeApplicationItem.application_id)
        .filter(
            FinanceAppraisalFeeApplicationItem.application_id.in_([row.id for row in applications] or [-1]),
            FinanceAppraisalFeeApplicationItem.is_deleted.is_(False),
            FinanceAppraisalFeeApplication.is_deleted.is_(False),
        )
        .order_by(FinanceAppraisalFeeApplication.created_at.desc(), FinanceAppraisalFeeApplication.id.desc(), FinanceAppraisalFeeApplicationItem.id.asc())
        .all()
    )
    rows = [
        {
            "申请单号": application.application_no,
            "审批状态": APPRAISAL_APPROVAL_STATUS_LABELS.get(application.approval_status, application.approval_status),
            "付款状态": APPRAISAL_PAYMENT_STATUS_LABELS.get(application.payment_status, application.payment_status),
            "总金额": f"{_to_decimal(application.total_amount if application.total_amount is not None else application.fee_amount):.2f}",
            "学员人数": application.item_count,
            "订单号": item.order_no,
            "学员姓名": item.student_name_snapshot,
            "手机号": item.phone_snapshot,
            "产品": item.product_name_snapshot,
            "来源": APPRAISAL_ITEM_SOURCE_TYPE_LABELS.get(item.source_type, item.source_type),
            "鉴定费金额": f"{_to_decimal(item.fee_amount):.2f}",
            "支出次数": f"第{item.payout_round_no or 1}次",
            "明细付款状态": APPRAISAL_PAYMENT_STATUS_LABELS.get(item.payment_status, item.payment_status),
            "鉴定站": item.appraisal_org_name,
            "申请时间": application.created_at.isoformat() if application.created_at else "",
            "付款时间": application.paid_at.isoformat() if application.paid_at else "",
        }
        for item, application in items
    ]
    set_audit_target("finance_appraisal_fee_application", None, "鉴定费支出")
    set_audit_content(f"导出鉴定费支出列表，共 {len(rows)} 条明细")
    set_audit_diff(
        {
            "keyword": keyword,
            "approvalStatus": approval_status,
            "paymentStatus": payment_status,
            "applicationCount": len(applications),
            "detailCount": len(rows),
            "limit": limit,
        }
    )
    return rows, len(applications)


def get_finance_appraisal_fee_application_detail(db: Session, application_id: int, current_user: UnifiedUser):
    """Get one appraisal fee application detail."""
    row = _get_appraisal_application_or_404(db, application_id)
    visible_user_ids = _get_scope_user_ids(db, current_user, "finance:appraisal-fee-application:view")[1]
    if visible_user_ids is not None and {candidate for candidate in [row.owner_id, row.created_by] if candidate is not None}.isdisjoint(visible_user_ids):
        raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)
    item_rows = _get_appraisal_items(db, row.id)
    student_id_card_map = {
        student.id: student.id_card_no
        for student in db.query(Student.id, Student.id_card_no)
        .filter(Student.id.in_([item.student_id for item in item_rows if item.student_id] or [-1]), Student.is_deleted.is_(False))
        .all()
    }
    owner_map = _get_user_profile_map(db, {value for value in [row.owner_id, row.created_by, row.processor_id] if value})
    return _serialize_appraisal_application(
        row,
        owner_map.get(row.owner_id, {}).get("name"),
        owner_map.get(row.processor_id, {}).get("name"),
        items=item_rows,
        student_id_card_map=student_id_card_map,
    )


def export_finance_appraisal_fee_application_detail(
    db: Session,
    application_id: int,
    current_user: UnifiedUser,
) -> list[dict[str, Any]]:
    """Return one appraisal fee application's student detail rows for Excel export."""
    detail = get_finance_appraisal_fee_application_detail(db, application_id, current_user)
    rows = [
        {
            "studentName": item.get("studentName"),
            "idCardNo": item.get("idCardNo"),
            "studentPhone": item.get("studentPhone"),
            "productName": item.get("productName"),
            "feeAmount": item.get("feeAmount"),
        }
        for item in detail.get("items", [])
    ]
    set_audit_target("finance_appraisal_fee_application", application_id, detail.get("applicationNo"))
    set_audit_content(f"导出鉴定费支出明细【{detail.get('applicationNo')}】，共 {len(rows)} 条")
    set_audit_diff({"applicationNo": detail.get("applicationNo"), "detailCount": len(rows)})
    return rows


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
        ledger = _create_or_update_rebate_fund_ledger(db, item, operator.id, confirmed=False)
        item.fund_ledger_id = ledger.id
    item.updated_by = operator.id
    db.add(item)


def _create_supplier_expense_from_application(
    db: Session,
    application: FinanceSupplierExpenseApplication,
    items: list[FinanceSupplierExpenseApplicationItem],
    operator_id: int,
) -> FinanceSupplierExpense:
    """Create or reuse one supplier expense payable document from an approved application."""
    existing = (
        db.query(FinanceSupplierExpense)
        .filter(
            FinanceSupplierExpense.application_id == application.id,
            FinanceSupplierExpense.application_item_id.is_(None),
            FinanceSupplierExpense.is_deleted.is_(False),
        )
        .first()
    )
    if existing is not None:
        for item in items:
            item.expense_id = existing.id
            item.updated_by = operator_id
            db.add(item)
        return existing
    source_snapshot = application.source_snapshot if isinstance(application.source_snapshot, dict) else {}
    supplier_groups = source_snapshot.get("supplierGroups") if isinstance(source_snapshot.get("supplierGroups"), list) else []
    first_item = items[0] if items else None
    first_snapshot = first_item.source_snapshot if first_item and isinstance(first_item.source_snapshot, dict) else {}
    first_payee_account = first_snapshot.get("payeeAccount") if isinstance(first_snapshot.get("payeeAccount"), dict) else None
    total_amount = sum((_to_decimal(item.actual_payable_amount) for item in items), Decimal("0.00"))
    order_ids = [item.order_id for item in items if item.order_id]
    order_nos = [item.order_no for item in items if item.order_no]
    expense = FinanceSupplierExpense(
        expense_no=_generate_biz_no(db, FinanceSupplierExpense, "expense_no", "GYSCB"),
        application_id=application.id,
        application_item_id=None,
        source_table="finance_supplier_expense_applications",
        source_id=application.id,
        source_no=application.application_no,
        order_id=first_item.order_id if len(items) == 1 and first_item else None,
        order_no=first_item.order_no if len(items) == 1 and first_item else None,
        student_id=first_item.student_id if len(items) == 1 and first_item else None,
        customer_id=first_item.customer_id if len(items) == 1 and first_item else None,
        student_name_snapshot=first_item.student_name_snapshot if len(items) == 1 and first_item else None,
        phone_snapshot=first_item.phone_snapshot if len(items) == 1 and first_item else None,
        product_id=first_item.product_id if len(items) == 1 and first_item else None,
        product_name_snapshot=first_item.product_name_snapshot if len(items) == 1 and first_item else None,
        supplier_id=application.supplier_id,
        supplier_name_snapshot=application.supplier_name_snapshot,
        supplier_product_price_id=first_item.supplier_product_price_id if len(items) == 1 and first_item else None,
        payee_account_id=application.payee_account_id or (first_payee_account or {}).get("id"),
        payee_account_snapshot=application.payee_account_snapshot or first_payee_account,
        default_payable_amount=float(total_amount),
        actual_payable_amount=float(total_amount),
        paid_amount=0,
        payment_status="PENDING_PAYMENT",
        owner_id=application.owner_id,
        source_snapshot={
            "applicationNo": application.application_no,
            "applicationId": application.id,
            "orderIds": order_ids,
            "orderNos": order_nos,
            "orderCount": len(items),
            "supplierGroups": supplier_groups,
        },
        created_by=operator_id,
        updated_by=operator_id,
        remark=f"供应商支出申请【{application.application_no}】审批通过后创建",
    )
    db.add(expense)
    db.flush()
    for item in items:
        item.expense_id = expense.id
        item.updated_by = operator_id
        db.add(item)
    return expense


def handle_supplier_expense_approval_finished(db: Session, instance: ApprovalInstance, target_status: str, operator: UnifiedUser) -> None:
    """Apply supplier expense application business state after approval finishes."""
    item = (
        db.query(FinanceSupplierExpenseApplication)
        .filter(FinanceSupplierExpenseApplication.id == instance.biz_id, FinanceSupplierExpenseApplication.is_deleted.is_(False))
        .first()
    )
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
        rows = _get_supplier_expense_application_items(db, item.id)
        _create_supplier_expense_from_application(db, item, rows, operator.id)
    item.updated_by = operator.id
    db.add(item)


def list_finance_supplier_expense_applications(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None,
    approval_status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    """List supplier expense applications."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student-order:menu")
    query = db.query(FinanceSupplierExpenseApplication).filter(FinanceSupplierExpenseApplication.is_deleted.is_(False))
    query = _apply_related_scope(query, FinanceSupplierExpenseApplication.owner_id, FinanceSupplierExpenseApplication.created_by, visible_user_ids)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                FinanceSupplierExpenseApplication.application_no.ilike(pattern),
                FinanceSupplierExpenseApplication.supplier_name_snapshot.ilike(pattern),
            )
        )
    if approval_status:
        query = query.filter(FinanceSupplierExpenseApplication.approval_status == approval_status)
    total = query.count()
    rows = query.order_by(FinanceSupplierExpenseApplication.created_at.desc(), FinanceSupplierExpenseApplication.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [_serialize_supplier_expense_application(row, user_map.get(row.owner_id, {}).get("name")) for row in rows], total


def get_finance_supplier_expense_application_detail(db: Session, application_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Get one supplier expense application detail."""
    row = _get_supplier_expense_application_or_404(db, application_id)
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student-order:menu")
    if visible_user_ids is not None and row.owner_id not in visible_user_ids and row.created_by not in visible_user_ids:
        raise AppError("COMMON-FORBIDDEN", "无权访问该供应商支出申请", 403)
    items = _get_supplier_expense_application_items(db, row.id)
    user_map = _get_user_profile_map(db, {row.owner_id} if row.owner_id else set())
    return _serialize_supplier_expense_application(row, user_map.get(row.owner_id, {}).get("name"), items=items)
