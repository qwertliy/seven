from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import COrder, FinanceFundLedger, FinanceReceivable, FinanceSupplierExpense, FinanceRefundApplication
from app.services.crm import _get_user_profile_map
from app.services.crm_c import _apply_c_order_scope, _generate_biz_no, _money, _normalize_text


SUPPLIER_EXPENSE_STATUS_LABELS = {
    "PENDING_PAYMENT": "待付款",
    "PAID": "已付款",
    "CLOSED": "已关闭",
}


def _to_decimal(value: object | None) -> Decimal:
    """Convert one numeric value into a two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _parse_datetime(value: str | None) -> datetime:
    """Parse a datetime string or return current UTC time."""
    normalized = _normalize_text(value)
    if not normalized:
        return datetime.now(UTC)
    try:
        parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError("SUPPLIER-FINANCE-DATETIME-001", "时间格式不正确", 400) from exc
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _serialize_supplier_expense(row: FinanceSupplierExpense, owner_name: str | None = None, processor_name: str | None = None) -> dict[str, Any]:
    """Serialize one supplier expense row."""
    return {
        "id": row.id,
        "expenseNo": row.expense_no,
        "sourceTable": row.source_table,
        "sourceId": row.source_id,
        "sourceNo": row.source_no,
        "orderId": row.order_id,
        "orderNo": row.order_no,
        "studentId": row.student_id,
        "customerId": row.customer_id,
        "studentNameSnapshot": row.student_name_snapshot,
        "phoneSnapshot": row.phone_snapshot,
        "productId": row.product_id,
        "productNameSnapshot": row.product_name_snapshot,
        "supplierId": row.supplier_id,
        "supplierNameSnapshot": row.supplier_name_snapshot,
        "supplierProductPriceId": row.supplier_product_price_id,
        "defaultPayableAmount": _money(row.default_payable_amount),
        "actualPayableAmount": _money(row.actual_payable_amount),
        "paidAmount": _money(row.paid_amount),
        "paymentStatus": row.payment_status,
        "paymentStatusLabel": SUPPLIER_EXPENSE_STATUS_LABELS.get(row.payment_status, row.payment_status),
        "paidAt": row.paid_at.isoformat() if row.paid_at else None,
        "processorId": row.processor_id,
        "processorName": processor_name,
        "fundLedgerId": row.fund_ledger_id,
        "ownerId": row.owner_id,
        "ownerName": owner_name,
        "sourceSnapshot": row.source_snapshot or {},
        "remark": row.remark,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def create_supplier_expense_for_order(db: Session, order: COrder, operator: UnifiedUser | None = None) -> FinanceSupplierExpense | None:
    """Create a supplier expense for an effective supplier-bound order."""
    if not order.supplier_id or not order.supplier_price_snapshot:
        return None
    existing = (
        db.query(FinanceSupplierExpense)
        .filter(FinanceSupplierExpense.source_table == "c_orders", FinanceSupplierExpense.source_id == order.id, FinanceSupplierExpense.is_deleted.is_(False))
        .first()
    )
    if existing is not None:
        return existing
    operator_id = operator.id if operator else (order.updated_by or order.created_by or 1)
    amount = _to_decimal(order.supplier_price_snapshot)
    expense = FinanceSupplierExpense(
        expense_no=_generate_biz_no(db, FinanceSupplierExpense, "expense_no", "GYSCB"),
        source_table="c_orders",
        source_id=order.id,
        source_no=order.order_no,
        order_id=order.id,
        order_no=order.order_no,
        student_id=order.student_id,
        customer_id=order.customer_id,
        student_name_snapshot=order.customer_name,
        phone_snapshot=order.phone,
        product_id=order.product_id,
        product_name_snapshot=order.product_name,
        supplier_id=order.supplier_id,
        supplier_name_snapshot=order.supplier_name_snapshot,
        supplier_product_price_id=order.supplier_product_price_id,
        default_payable_amount=float(amount),
        actual_payable_amount=float(amount),
        paid_amount=0,
        payment_status="PENDING_PAYMENT",
        owner_id=order.owner_id,
        source_snapshot={
            "orderNo": order.order_no,
            "studentName": order.customer_name,
            "phone": order.phone,
            "productName": order.product_name,
            "supplierName": order.supplier_name_snapshot,
            "supplierPrice": float(amount),
        },
        created_by=operator_id,
        updated_by=operator_id,
        remark="订单生效后自动创建供应商支出",
    )
    db.add(expense)
    db.flush()
    set_audit_target("finance_supplier_expense", expense.id, expense.expense_no)
    set_audit_content(f"订单【{order.order_no}】生效后创建供应商支出【{expense.expense_no}】，应付金额：¥{_money(expense.actual_payable_amount)}")
    set_audit_diff({"orderNo": order.order_no, "expenseNo": expense.expense_no, "supplierName": expense.supplier_name_snapshot, "amount": _money(expense.actual_payable_amount)})
    return expense


def list_finance_supplier_expenses(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None,
    payment_status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    """List supplier expenses using related order data scope."""
    visible_order_ids = _apply_c_order_scope(db.query(COrder.id), current_user, db).subquery()
    query = db.query(FinanceSupplierExpense).filter(
        FinanceSupplierExpense.order_id.in_(visible_order_ids),
        FinanceSupplierExpense.is_deleted.is_(False),
    )
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            or_(
                FinanceSupplierExpense.expense_no.ilike(like),
                FinanceSupplierExpense.order_no.ilike(like),
                FinanceSupplierExpense.student_name_snapshot.ilike(like),
                FinanceSupplierExpense.phone_snapshot.ilike(like),
                FinanceSupplierExpense.supplier_name_snapshot.ilike(like),
            )
        )
    if payment_status:
        query = query.filter(FinanceSupplierExpense.payment_status == payment_status)
    total = query.count()
    rows = query.order_by(FinanceSupplierExpense.created_at.desc(), FinanceSupplierExpense.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_map = _get_user_profile_map(db, {user_id for row in rows for user_id in (row.owner_id, row.processor_id) if user_id})
    return [
        _serialize_supplier_expense(row, user_map.get(row.owner_id, {}).get("name"), user_map.get(row.processor_id, {}).get("name"))
        for row in rows
    ], total


def get_finance_supplier_expense_detail(db: Session, expense_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Get one supplier expense detail."""
    row = db.query(FinanceSupplierExpense).filter(FinanceSupplierExpense.id == expense_id, FinanceSupplierExpense.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("FINANCE-SUPPLIER-EXPENSE-404", "供应商支出不存在", 404)
    if row.order_id:
        visible = _apply_c_order_scope(db.query(COrder.id), current_user, db).filter(COrder.id == row.order_id).first()
        if visible is None:
            raise AppError("COMMON-FORBIDDEN", "无权访问该供应商支出", 403)
    user_map = _get_user_profile_map(db, {row.owner_id, row.processor_id} - {None})
    return _serialize_supplier_expense(row, user_map.get(row.owner_id, {}).get("name"), user_map.get(row.processor_id, {}).get("name"))


def _create_supplier_payment_ledger(db: Session, expense: FinanceSupplierExpense, operator_id: int) -> FinanceFundLedger:
    """Create one expense fund ledger for a paid supplier expense."""
    ledger = FinanceFundLedger(
        ledger_no=_generate_biz_no(db, FinanceFundLedger, "ledger_no", "FL"),
        direction="EXPENSE",
        amount=expense.actual_payable_amount,
        occurred_at=expense.paid_at or datetime.now(UTC),
        biz_type="SUPPLIER_EXPENSE",
        source_table="finance_supplier_expenses",
        source_id=expense.id,
        source_no=expense.expense_no,
        counterparty_type="SUPPLIER",
        counterparty_id=expense.supplier_id,
        counterparty_name=expense.supplier_name_snapshot,
        student_id=expense.student_id,
        customer_id=expense.customer_id,
        order_id=expense.order_id,
        pay_method="BANK_TRANSFER",
        pay_channel="OFFLINE",
        match_status="CONFIRMED",
        confirm_status="CONFIRMED",
        settled_amount=expense.actual_payable_amount,
        unsettled_amount=0,
        owner_id=expense.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark=f"供应商支出付款，来源单号：{expense.expense_no}",
    )
    db.add(ledger)
    db.flush()
    return ledger


def pay_finance_supplier_expense(
    db: Session,
    expense_id: int,
    current_user: UnifiedUser,
    *,
    actual_payable_amount: float | None,
    paid_at: str | None,
    payment_method: str | None,
    remark: str | None,
) -> dict[str, Any]:
    """Confirm payment for one supplier expense."""
    row = db.query(FinanceSupplierExpense).filter(FinanceSupplierExpense.id == expense_id, FinanceSupplierExpense.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("FINANCE-SUPPLIER-EXPENSE-404", "供应商支出不存在", 404)
    if row.payment_status == "PAID":
        raise AppError("FINANCE-SUPPLIER-EXPENSE-PAID-001", "供应商支出已付款", 409)
    if row.order_id:
        visible = _apply_c_order_scope(db.query(COrder.id), current_user, db).filter(COrder.id == row.order_id).first()
        if visible is None:
            raise AppError("COMMON-FORBIDDEN", "无权处理该供应商支出", 403)
    amount = _to_decimal(actual_payable_amount if actual_payable_amount is not None else row.actual_payable_amount)
    if amount < 0:
        raise AppError("FINANCE-SUPPLIER-EXPENSE-AMOUNT-001", "实际付款金额不能小于0", 400)
    row.actual_payable_amount = float(amount)
    row.paid_amount = float(amount)
    row.payment_status = "PAID"
    row.paid_at = _parse_datetime(paid_at)
    row.processor_id = current_user.id
    row.updated_by = current_user.id
    row.remark = _normalize_text(remark)
    db.add(row)
    db.flush()
    ledger = _create_supplier_payment_ledger(db, row, current_user.id)
    row.fund_ledger_id = ledger.id
    db.add(row)
    db.commit()
    db.refresh(row)
    set_audit_target("finance_supplier_expense", row.id, row.expense_no)
    set_audit_content(f"财务确认供应商支出【{row.expense_no}】已付款，付款金额：¥{_money(row.paid_amount)}")
    set_audit_diff({"expenseNo": row.expense_no, "supplierName": row.supplier_name_snapshot, "paidAmount": _money(row.paid_amount), "fundLedgerNo": ledger.ledger_no, "paymentMethod": payment_method})
    return get_finance_supplier_expense_detail(db, row.id, current_user)


def create_supplier_refund_receivable_for_application(
    db: Session,
    item: FinanceRefundApplication,
    order: COrder,
    operator: UnifiedUser | int,
) -> FinanceReceivable | None:
    """Create supplier refund receivable after refund approval passes."""
    operator_id = operator if isinstance(operator, int) else operator.id
    if not order.supplier_id or not order.supplier_price_snapshot:
        return None
    if item.supplier_refund_receivable_id:
        return db.query(FinanceReceivable).filter(FinanceReceivable.id == item.supplier_refund_receivable_id).first()
    existing_expense = (
        db.query(FinanceSupplierExpense)
        .filter(FinanceSupplierExpense.source_table == "c_orders", FinanceSupplierExpense.source_id == order.id, FinanceSupplierExpense.is_deleted.is_(False))
        .first()
    )
    amount = _to_decimal(order.supplier_price_snapshot)
    receivable = FinanceReceivable(
        receivable_no=_generate_biz_no(db, FinanceReceivable, "receivable_no", "FR"),
        receivable_type="SUPPLIER_REFUND",
        source_table="finance_refund_applications",
        source_id=item.id,
        source_no=item.application_no,
        payer_type="SUPPLIER",
        payer_id=order.supplier_id,
        payer_name=order.supplier_name_snapshot,
        student_id=order.student_id,
        customer_id=order.customer_id,
        order_id=order.id,
        total_amount=float(amount),
        received_amount=0,
        outstanding_amount=float(amount),
        status="PENDING",
        owner_id=order.owner_id,
        source_snapshot={
            "applicationNo": item.application_no,
            "orderNo": order.order_no,
            "supplierName": order.supplier_name_snapshot,
            "supplierPrice": float(amount),
            "refundAmount": _money(item.refund_amount),
        },
        payment_method=None,
        created_by=operator_id,
        updated_by=operator_id,
        remark="退费审批通过后自动创建供应商退款应收",
    )
    db.add(receivable)
    db.flush()
    item.supplier_id = order.supplier_id
    item.supplier_name_snapshot = order.supplier_name_snapshot
    item.supplier_expense_id = existing_expense.id if existing_expense else None
    item.supplier_refund_receivable_id = receivable.id
    item.supplier_price_snapshot = float(amount)
    item.supplier_refund_default_amount = float(amount)
    item.updated_by = operator_id
    order.updated_by = operator_id
    db.add(item)
    db.add(order)
    db.flush()
    set_audit_target("finance_receivable", receivable.id, receivable.receivable_no)
    set_audit_content(f"退费审批通过后为订单【{order.order_no}】创建供应商退款应收【{receivable.receivable_no}】，默认应收：¥{_money(receivable.total_amount)}")
    set_audit_diff({"orderNo": order.order_no, "applicationNo": item.application_no, "receivableNo": receivable.receivable_no, "supplierName": receivable.payer_name, "amount": _money(receivable.total_amount)})
    return receivable


def confirm_supplier_refund_receivable(
    db: Session,
    receivable_id: int,
    current_user: UnifiedUser,
    *,
    actual_refund_amount: float,
    received_at: str | None,
    payment_method: str | None,
    remark: str | None,
) -> tuple[FinanceRefundApplication, COrder, bool]:
    """Confirm supplier refund receivable and return whether auto refund should continue."""
    receivable = db.query(FinanceReceivable).filter(FinanceReceivable.id == receivable_id, FinanceReceivable.is_deleted.is_(False)).first()
    if receivable is None or receivable.receivable_type != "SUPPLIER_REFUND":
        raise AppError("FINANCE-SUPPLIER-REFUND-404", "供应商退款应收不存在", 404)
    item = (
        db.query(FinanceRefundApplication)
        .filter(FinanceRefundApplication.supplier_refund_receivable_id == receivable.id, FinanceRefundApplication.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("FINANCE-SUPPLIER-REFUND-APPLICATION-404", "供应商退款关联的退费申请不存在", 404)
    order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("FINANCE-SUPPLIER-REFUND-ORDER-404", "订单不存在", 404)
    visible = _apply_c_order_scope(db.query(COrder.id), current_user, db).filter(COrder.id == order.id).first()
    if visible is None:
        raise AppError("COMMON-FORBIDDEN", "无权处理该供应商退款应收", 403)
    amount = _to_decimal(actual_refund_amount)
    if amount < 0:
        raise AppError("FINANCE-SUPPLIER-REFUND-AMOUNT-001", "供应商实际退款金额不能小于0", 400)
    default_amount = _to_decimal(item.supplier_refund_default_amount or receivable.total_amount)
    if amount > default_amount and not _normalize_text(remark):
        raise AppError("FINANCE-SUPPLIER-REFUND-REMARK-001", "供应商实际退款金额大于默认应退金额时必须填写备注", 400)
    receivable.received_amount = float(amount)
    receivable.outstanding_amount = 0
    receivable.status = "SETTLED"
    receivable.last_received_at = _parse_datetime(received_at)
    receivable.payment_method = _normalize_text(payment_method)
    receivable.updated_by = current_user.id
    receivable.remark = _normalize_text(remark)
    item.supplier_refund_actual_amount = float(amount)
    item.supplier_refund_confirmed_at = receivable.last_received_at
    item.supplier_refund_processor_id = current_user.id
    item.updated_by = current_user.id
    should_auto_refund = item.refund_source_type != "LEGACY_SYNC"
    item.refund_status = "REFUNDING" if should_auto_refund else "FINANCE_PENDING"
    order.refund_status = item.refund_status
    order.updated_by = current_user.id
    db.add(receivable)
    db.add(item)
    db.add(order)
    db.flush()
    set_audit_target("finance_receivable", receivable.id, receivable.receivable_no)
    set_audit_content(f"财务确认供应商【{receivable.payer_name}】实际退款：¥{_money(amount)}，学员退费金额按申请金额 ¥{_money(item.refund_amount)} 执行")
    set_audit_diff({"receivableNo": receivable.receivable_no, "applicationNo": item.application_no, "supplierRefundAmount": _money(amount), "studentRefundAmount": _money(item.refund_amount)})
    return item, order, should_auto_refund


def count_pending_supplier_refund_receivables(db: Session, current_user: UnifiedUser) -> int:
    """Count supplier refund receivables waiting for finance confirmation."""
    visible_order_ids = _apply_c_order_scope(db.query(COrder.id), current_user, db).subquery()
    return (
        db.query(FinanceReceivable.id)
        .join(FinanceRefundApplication, FinanceRefundApplication.supplier_refund_receivable_id == FinanceReceivable.id)
        .filter(
            FinanceReceivable.order_id.in_(visible_order_ids),
            FinanceReceivable.receivable_type == "SUPPLIER_REFUND",
            FinanceReceivable.status != "SETTLED",
            FinanceReceivable.is_deleted.is_(False),
            FinanceRefundApplication.refund_status.in_(["FINANCE_PENDING", "PENDING_REFUND", "REFUNDING", "SUPPLIER_REFUND_PENDING"]),
            FinanceRefundApplication.is_deleted.is_(False),
        )
        .count()
    )
