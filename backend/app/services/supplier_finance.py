from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import (
    COrder,
    FinanceFundLedger,
    FinanceReceivable,
    FinanceRefundApplication,
    FinanceSupplierExpense,
    FinanceSupplierExpenseApplication,
    FinanceSupplierExpenseApplicationItem,
)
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


def _parse_optional_datetime(value: str | None, field_name: str = "时间") -> datetime | None:
    """Parse one optional frontend datetime string."""
    if value is None:
        return None
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError("FINANCE-SUPPLIER-DATETIME-001", f"{field_name}格式不正确", 400) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _get_supplier_expense_items(db: Session, expense: FinanceSupplierExpense) -> list[FinanceSupplierExpenseApplicationItem]:
    """Return supplier expense detail items linked to one payable document."""
    if expense.application_id:
        return (
            db.query(FinanceSupplierExpenseApplicationItem)
            .filter(
                FinanceSupplierExpenseApplicationItem.application_id == expense.application_id,
                FinanceSupplierExpenseApplicationItem.is_deleted.is_(False),
            )
            .order_by(FinanceSupplierExpenseApplicationItem.id.asc())
            .all()
        )
    if expense.application_item_id:
        return (
            db.query(FinanceSupplierExpenseApplicationItem)
            .filter(
                FinanceSupplierExpenseApplicationItem.id == expense.application_item_id,
                FinanceSupplierExpenseApplicationItem.is_deleted.is_(False),
            )
            .order_by(FinanceSupplierExpenseApplicationItem.id.asc())
            .all()
        )
    return []


def _account_text(snapshot: dict[str, Any] | None) -> str:
    """Format one supplier payment account snapshot."""
    if not isinstance(snapshot, dict) or not snapshot:
        return "-"
    account_name = snapshot.get("accountName") or snapshot.get("account_name") or "-"
    taxpayer_no = snapshot.get("taxpayerNo") or snapshot.get("taxpayer_no") or "-"
    account_no = snapshot.get("accountNo") or snapshot.get("account_no") or "-"
    bank_name = snapshot.get("bankName") or snapshot.get("bank_name") or "-"
    return f"户名：{account_name}；纳税人识别号：{taxpayer_no}；账户：{account_no}；开户行：{bank_name}"


def _serialize_supplier_expense_item(item: FinanceSupplierExpenseApplicationItem) -> dict[str, Any]:
    """Serialize one supplier expense document detail item."""
    snapshot = item.source_snapshot if isinstance(item.source_snapshot, dict) else {}
    payee_account = snapshot.get("payeeAccount") if isinstance(snapshot.get("payeeAccount"), dict) else {}
    return {
        "id": item.id,
        "applicationId": item.application_id,
        "orderId": item.order_id,
        "orderNo": item.order_no,
        "studentId": item.student_id,
        "customerId": item.customer_id,
        "studentName": snapshot.get("studentName") or item.student_name_snapshot,
        "gender": snapshot.get("gender"),
        "idCardNo": snapshot.get("idCardNo"),
        "phone": item.phone_snapshot,
        "productId": item.product_id,
        "productName": snapshot.get("productName") or item.product_name_snapshot,
        "supplierId": snapshot.get("supplierId"),
        "supplierName": snapshot.get("supplierName"),
        "payeeAccount": payee_account,
        "payeeAccountText": snapshot.get("payeeAccountText") or _account_text(payee_account),
        "groupKey": snapshot.get("groupKey"),
        "groupTotal": snapshot.get("groupTotal"),
        "defaultPayableAmount": _money(item.default_payable_amount),
        "actualPayableAmount": _money(item.actual_payable_amount),
        "paymentStatus": snapshot.get("paymentStatus"),
        "paidAt": snapshot.get("paidAt"),
        "expenseId": item.expense_id,
        "sourceSnapshot": snapshot,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _serialize_supplier_expense(
    row: FinanceSupplierExpense,
    owner_name: str | None = None,
    processor_name: str | None = None,
    *,
    items: list[FinanceSupplierExpenseApplicationItem] | None = None,
) -> dict[str, Any]:
    """Serialize one supplier expense row."""
    item_rows = items or []
    serialized_items = [_serialize_supplier_expense_item(item) for item in item_rows]
    if not serialized_items and (row.order_id or row.order_no or row.student_name_snapshot):
        serialized_items = [
            {
                "id": row.application_item_id or row.id,
                "applicationId": row.application_id,
                "orderId": row.order_id,
                "orderNo": row.order_no,
                "studentId": row.student_id,
                "customerId": row.customer_id,
                "studentName": row.student_name_snapshot,
                "gender": None,
                "idCardNo": None,
                "phone": row.phone_snapshot,
                "productId": row.product_id,
                "productName": row.product_name_snapshot,
                "supplierId": row.supplier_id,
                "supplierName": row.supplier_name_snapshot,
                "payeeAccount": row.payee_account_snapshot or {},
                "payeeAccountText": _account_text(row.payee_account_snapshot or {}),
                "groupKey": f"expense:{row.id}",
                "groupTotal": _money(row.actual_payable_amount),
                "defaultPayableAmount": _money(row.default_payable_amount),
                "actualPayableAmount": _money(row.actual_payable_amount),
                "paymentStatus": row.payment_status,
                "paidAt": row.paid_at.isoformat() if row.paid_at else None,
                "expenseId": row.id,
                "sourceSnapshot": row.source_snapshot or {},
                "createdAt": row.created_at.isoformat() if row.created_at else None,
                "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
            }
        ]
    order_count = len({item.order_id if item.order_id is not None else item.order_no for item in item_rows if item.order_id is not None or item.order_no})
    if not order_count:
        snapshot = row.source_snapshot if isinstance(row.source_snapshot, dict) else {}
        order_count = int(snapshot.get("orderCount") or (1 if row.order_id or row.order_no else 0))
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
        "applicationId": getattr(row, "application_id", None),
        "applicationItemId": getattr(row, "application_item_id", None),
        "payeeAccountId": getattr(row, "payee_account_id", None),
        "payeeAccountSnapshot": getattr(row, "payee_account_snapshot", None) or {},
        "orderCount": order_count,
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
        "items": serialized_items,
        "remark": row.remark,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def create_supplier_expense_for_order(db: Session, order: COrder, operator: UnifiedUser | None = None) -> FinanceSupplierExpense | None:
    """Keep the legacy hook inert because supplier expenses now require approval."""
    _ = db, order, operator
    return None


def list_finance_supplier_expenses(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None,
    payment_status: str | None,
    paid_from: str | None = None,
    paid_to: str | None = None,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    """List supplier expense payable documents using related order data scope."""
    visible_order_ids = _apply_c_order_scope(db.query(COrder.id), current_user, db).statement
    visible_application_ids = (
        db.query(FinanceSupplierExpenseApplicationItem.application_id)
        .filter(
            FinanceSupplierExpenseApplicationItem.order_id.in_(visible_order_ids),
            FinanceSupplierExpenseApplicationItem.is_deleted.is_(False),
        )
        .distinct()
    )
    query = db.query(FinanceSupplierExpense).filter(FinanceSupplierExpense.is_deleted.is_(False))
    query = query.filter(or_(FinanceSupplierExpense.application_id.in_(visible_application_ids), FinanceSupplierExpense.order_id.in_(visible_order_ids)))
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            or_(
                FinanceSupplierExpense.expense_no.ilike(like),
                FinanceSupplierExpense.source_no.ilike(like),
                FinanceSupplierExpense.order_no.ilike(like),
                FinanceSupplierExpense.student_name_snapshot.ilike(like),
                FinanceSupplierExpense.phone_snapshot.ilike(like),
                FinanceSupplierExpense.supplier_name_snapshot.ilike(like),
            )
        )
    if payment_status:
        query = query.filter(FinanceSupplierExpense.payment_status == payment_status)
    paid_start = _parse_optional_datetime(paid_from, "付款开始时间")
    if paid_start:
        query = query.filter(FinanceSupplierExpense.paid_at >= paid_start)
    paid_end = _parse_optional_datetime(paid_to, "付款结束时间")
    if paid_end:
        if len(paid_to or "") <= 10:
            query = query.filter(FinanceSupplierExpense.paid_at < paid_end + timedelta(days=1))
        else:
            query = query.filter(FinanceSupplierExpense.paid_at <= paid_end)
    total = query.count()
    rows = query.order_by(FinanceSupplierExpense.created_at.desc(), FinanceSupplierExpense.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    application_ids = [row.application_id for row in rows if row.application_id]
    item_rows = (
        db.query(FinanceSupplierExpenseApplicationItem)
        .filter(FinanceSupplierExpenseApplicationItem.application_id.in_(application_ids or [-1]), FinanceSupplierExpenseApplicationItem.is_deleted.is_(False))
        .order_by(FinanceSupplierExpenseApplicationItem.id.asc())
        .all()
    )
    item_map: dict[int, list[FinanceSupplierExpenseApplicationItem]] = {}
    for item in item_rows:
        item_map.setdefault(item.application_id, []).append(item)
    user_map = _get_user_profile_map(db, {user_id for row in rows for user_id in (row.owner_id, row.processor_id) if user_id})
    return [
        _serialize_supplier_expense(
            row,
            user_map.get(row.owner_id, {}).get("name"),
            user_map.get(row.processor_id, {}).get("name"),
            items=item_map.get(row.application_id or -1),
        )
        for row in rows
    ], total


def get_finance_supplier_expense_detail(db: Session, expense_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Get one supplier expense detail."""
    row = db.query(FinanceSupplierExpense).filter(FinanceSupplierExpense.id == expense_id, FinanceSupplierExpense.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("FINANCE-SUPPLIER-EXPENSE-404", "供应商支出不存在", 404)
    items = _get_supplier_expense_items(db, row)
    if items:
        visible_order_ids = {item.id for item in _apply_c_order_scope(db.query(COrder.id), current_user, db).filter(COrder.id.in_([item.order_id for item in items if item.order_id] or [-1])).all()}
        item_order_ids = {item.order_id for item in items if item.order_id}
        if item_order_ids and item_order_ids.isdisjoint(visible_order_ids):
            raise AppError("COMMON-FORBIDDEN", "无权访问该供应商支出", 403)
    elif row.order_id:
        visible = _apply_c_order_scope(db.query(COrder.id), current_user, db).filter(COrder.id == row.order_id).first()
        if visible is None:
            raise AppError("COMMON-FORBIDDEN", "无权访问该供应商支出", 403)
    user_map = _get_user_profile_map(db, {row.owner_id, row.processor_id} - {None})
    return _serialize_supplier_expense(row, user_map.get(row.owner_id, {}).get("name"), user_map.get(row.processor_id, {}).get("name"), items=items)


def _create_supplier_payment_ledger(db: Session, expense: FinanceSupplierExpense, operator_id: int) -> FinanceFundLedger:
    """Create one expense fund ledger for a paid supplier expense."""
    ledger = None
    if expense.fund_ledger_id:
        ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == expense.fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        ledger = (
            db.query(FinanceFundLedger)
            .filter(
                FinanceFundLedger.source_table == "finance_supplier_expenses",
                FinanceFundLedger.source_id == expense.id,
                FinanceFundLedger.is_deleted.is_(False),
            )
            .first()
        )
    if ledger is None:
        ledger = FinanceFundLedger(
            ledger_no=_generate_biz_no(db, FinanceFundLedger, "ledger_no", "FL"),
            direction="EXPENSE",
            biz_type="SUPPLIER_EXPENSE",
            source_table="finance_supplier_expenses",
            source_id=expense.id,
            source_no=expense.expense_no,
            created_by=operator_id,
        )
    ledger.amount = expense.actual_payable_amount
    ledger.occurred_at = expense.paid_at or datetime.now(UTC)
    ledger.counterparty_type = "SUPPLIER"
    ledger.counterparty_id = expense.supplier_id
    ledger.counterparty_name = expense.supplier_name_snapshot
    ledger.student_id = expense.student_id
    ledger.customer_id = expense.customer_id
    ledger.order_id = expense.order_id
    ledger.pay_method = "BANK_TRANSFER"
    ledger.pay_channel = "OFFLINE"
    ledger.match_status = "CONFIRMED"
    ledger.confirm_status = "CONFIRMED"
    ledger.settled_amount = expense.actual_payable_amount
    ledger.unsettled_amount = 0
    ledger.owner_id = expense.owner_id
    ledger.updated_by = operator_id
    ledger.remark = f"供应商支出付款，来源单号：{expense.expense_no}"
    db.add(ledger)
    db.flush()
    return ledger


def _assert_supplier_expense_visible(db: Session, expense: FinanceSupplierExpense, current_user: UnifiedUser) -> None:
    """Ensure current user can access one supplier expense document."""
    items = _get_supplier_expense_items(db, expense)
    if items:
        visible_order = (
            _apply_c_order_scope(db.query(COrder.id), current_user, db)
            .filter(COrder.id.in_([item.order_id for item in items if item.order_id] or [-1]))
            .first()
        )
        if visible_order is None:
            raise AppError("COMMON-FORBIDDEN", "无权处理该供应商支出", 403)
    elif expense.order_id:
        visible = _apply_c_order_scope(db.query(COrder.id), current_user, db).filter(COrder.id == expense.order_id).first()
        if visible is None:
            raise AppError("COMMON-FORBIDDEN", "无权处理该供应商支出", 403)


def export_finance_supplier_expense_detail(
    db: Session,
    expense_id: int,
    current_user: UnifiedUser,
) -> list[dict[str, Any]]:
    """Return one supplier expense document detail rows for Excel export."""
    detail = get_finance_supplier_expense_detail(db, expense_id, current_user)
    rows = [
        {
            "studentName": item.get("studentName"),
            "gender": item.get("gender"),
            "idCardNo": item.get("idCardNo"),
            "phone": item.get("phone"),
            "productName": item.get("productName"),
            "cooperationPrice": item.get("defaultPayableAmount"),
            "supplierName": item.get("supplierName"),
            "payeeAccount": item.get("payeeAccountText"),
            "groupTotal": item.get("groupTotal"),
        }
        for item in detail.get("items", [])
    ]
    if not rows:
        rows.append(
            {
                "studentName": detail.get("studentNameSnapshot"),
                "gender": None,
                "idCardNo": None,
                "phone": detail.get("phoneSnapshot"),
                "productName": detail.get("productNameSnapshot"),
                "cooperationPrice": detail.get("defaultPayableAmount"),
                "supplierName": detail.get("supplierNameSnapshot"),
                "payeeAccount": _account_text(detail.get("payeeAccountSnapshot") if isinstance(detail.get("payeeAccountSnapshot"), dict) else None),
                "groupTotal": detail.get("actualPayableAmount"),
            }
        )
    set_audit_target("finance_supplier_expense", expense_id, detail.get("expenseNo"))
    set_audit_content(f"导出供应商支出明细【{detail.get('expenseNo')}】，共 {len(rows)} 条")
    set_audit_diff({"expenseNo": detail.get("expenseNo"), "detailCount": len(rows)})
    return rows


def _sync_supplier_expense_application_payment(db: Session, expense: FinanceSupplierExpense, operator_id: int, paid_at: datetime) -> None:
    """Sync payment state back to supplier expense application and items."""
    if not expense.application_id:
        return
    application = (
        db.query(FinanceSupplierExpenseApplication)
        .filter(FinanceSupplierExpenseApplication.id == expense.application_id, FinanceSupplierExpenseApplication.is_deleted.is_(False))
        .first()
    )
    if application is None:
        return
    application.payment_status = "PAID"
    application.updated_by = operator_id
    db.add(application)
    rows = _get_supplier_expense_items(db, expense)
    for row in rows:
        snapshot = row.source_snapshot if isinstance(row.source_snapshot, dict) else {}
        snapshot = {**snapshot, "paymentStatus": "PAID", "paidAt": paid_at.isoformat()}
        row.source_snapshot = snapshot
        row.updated_by = operator_id
        db.add(row)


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
    _assert_supplier_expense_visible(db, row, current_user)
    amount = _to_decimal(actual_payable_amount if actual_payable_amount is not None else row.actual_payable_amount)
    if amount < 0:
        raise AppError("FINANCE-SUPPLIER-EXPENSE-AMOUNT-001", "实际付款金额不能小于0", 400)
    paid_at_value = _parse_datetime(paid_at)
    row.actual_payable_amount = float(amount)
    row.paid_amount = float(amount)
    row.payment_status = "PAID"
    row.paid_at = paid_at_value
    row.processor_id = current_user.id
    row.updated_by = current_user.id
    row.remark = _normalize_text(remark)
    db.add(row)
    db.flush()
    ledger = _create_supplier_payment_ledger(db, row, current_user.id)
    row.fund_ledger_id = ledger.id
    _sync_supplier_expense_application_payment(db, row, current_user.id, paid_at_value)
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
    if existing_expense is None:
        existing_expense = (
            db.query(FinanceSupplierExpense)
            .join(FinanceSupplierExpenseApplicationItem, FinanceSupplierExpenseApplicationItem.expense_id == FinanceSupplierExpense.id)
            .filter(
                FinanceSupplierExpenseApplicationItem.order_id == order.id,
                FinanceSupplierExpenseApplicationItem.is_deleted.is_(False),
                FinanceSupplierExpense.is_deleted.is_(False),
            )
            .order_by(FinanceSupplierExpense.id.desc())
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
    visible_order_ids = _apply_c_order_scope(db.query(COrder.id), current_user, db).statement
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
