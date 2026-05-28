from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import (
    COrder,
    FinanceSupplierExpense,
    FinanceSupplierExpenseApplication,
    FinanceSupplierExpenseApplicationItem,
    SystemSupplier,
    SystemSupplierPaymentAccount,
    SystemSupplierProductPrice,
)
from app.models.product import CourseProduct
from app.services.crm import _get_user_profile_map
from app.services.crm_c import _generate_biz_no, _money, _normalize_text


SUPPLIER_TYPE_PREFIX = {
    "OUTSOURCED_TRAINING": "WP",
    "PRACTICE_SITE": "SC",
    "APPRAISAL_ORG": "JD",
    "SERVICE_PROVIDER": "FW",
    "OTHER": "QT",
}

SUPPLIER_TYPE_LABELS = {
    "OUTSOURCED_TRAINING": "外培机构",
    "PRACTICE_SITE": "实操场地",
    "APPRAISAL_ORG": "鉴定机构",
    "SERVICE_PROVIDER": "服务商",
    "OTHER": "其他",
}

SUPPLIER_STATUS_LABELS = {
    "DRAFT": "待完善",
    "ACTIVE": "合作中",
    "DISABLED": "已停用",
}

SUPPLIER_PRICE_STATUS_LABELS = {
    "ACTIVE": "生效中",
    "DISABLED": "已停用",
    "EXPIRED": "已失效",
}

SUPPLIER_PAYMENT_ACCOUNT_STATUS_LABELS = {
    "ACTIVE": "启用",
    "DISABLED": "停用",
}


def _to_decimal(value: object | None) -> Decimal:
    """Convert one numeric value into a two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _parse_datetime(value: str | None) -> datetime | None:
    """Parse an ISO datetime string into an aware datetime."""
    normalized = _normalize_text(value)
    if not normalized:
        return None
    try:
        parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError("SYSTEM-SUPPLIER-DATETIME-001", "时间格式不正确", 400) from exc
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def generate_supplier_code(db: Session, supplier_type: str) -> str:
    """Generate one readable supplier code with type semantics."""
    normalized_type = (supplier_type or "OTHER").strip().upper()
    type_prefix = SUPPLIER_TYPE_PREFIX.get(normalized_type, "QT")
    prefix = f"GYS{type_prefix}"
    count = db.query(SystemSupplier.id).filter(SystemSupplier.supplier_code.like(f"{prefix}%")).count()
    while True:
        count += 1
        candidate = f"{prefix}{count:06d}"
        exists = db.query(SystemSupplier.id).filter(SystemSupplier.supplier_code == candidate).first()
        if exists is None:
            return candidate


def _get_supplier_or_404(db: Session, supplier_id: int) -> SystemSupplier:
    """Fetch one supplier or raise 404."""
    row = db.query(SystemSupplier).filter(SystemSupplier.id == supplier_id, SystemSupplier.is_deleted.is_(False)).first()
    if row is None:
        raise AppError("SYSTEM-SUPPLIER-404", "供应商不存在", 404)
    return row


def _get_product_or_404(db: Session, product_id: int) -> CourseProduct:
    """Fetch one course product or raise 404."""
    product = db.query(CourseProduct).filter(CourseProduct.id == product_id, CourseProduct.is_deleted.is_(False)).first()
    if product is None:
        raise AppError("SYSTEM-SUPPLIER-PRODUCT-404", "产品不存在", 404)
    return product


def _serialize_price(row: SystemSupplierProductPrice) -> dict[str, Any]:
    """Serialize one supplier product price row."""
    return {
        "id": row.id,
        "supplierId": row.supplier_id,
        "productId": row.product_id,
        "productNameSnapshot": row.product_name_snapshot,
        "supplyPrice": _money(row.supply_price),
        "priceUnit": row.price_unit,
        "effectiveStartAt": row.effective_start_at.isoformat() if row.effective_start_at else None,
        "effectiveEndAt": row.effective_end_at.isoformat() if row.effective_end_at else None,
        "status": row.status,
        "statusLabel": SUPPLIER_PRICE_STATUS_LABELS.get(row.status, row.status),
        "remark": row.remark,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _serialize_payment_account(row: SystemSupplierPaymentAccount) -> dict[str, Any]:
    """Serialize one supplier payment account row."""
    return {
        "id": row.id,
        "supplierId": row.supplier_id,
        "accountName": row.account_name,
        "taxpayerNo": row.taxpayer_no,
        "accountNo": row.account_no,
        "bankName": row.bank_name,
        "isDefault": bool(row.is_default),
        "status": row.status,
        "statusLabel": SUPPLIER_PAYMENT_ACCOUNT_STATUS_LABELS.get(row.status, row.status),
        "remark": row.remark,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def serialize_supplier_payment_account_snapshot(row: SystemSupplierPaymentAccount) -> dict[str, Any]:
    """Build an immutable supplier payment account snapshot."""
    return {
        "id": row.id,
        "supplierId": row.supplier_id,
        "accountName": row.account_name,
        "taxpayerNo": row.taxpayer_no,
        "accountNo": row.account_no,
        "bankName": row.bank_name,
        "isDefault": bool(row.is_default),
    }


def _serialize_supplier(row: SystemSupplier, prices: list[SystemSupplierProductPrice] | None = None, owner_name: str | None = None) -> dict[str, Any]:
    """Serialize one supplier row."""
    return {
        "id": row.id,
        "supplierCode": row.supplier_code,
        "supplierName": row.supplier_name,
        "supplierType": row.supplier_type,
        "supplierTypeLabel": SUPPLIER_TYPE_LABELS.get(row.supplier_type, row.supplier_type),
        "unifiedSocialCreditCode": row.unified_social_credit_code,
        "contactName": row.contact_name,
        "contactPhone": row.contact_phone,
        "address": row.address,
        "settlementCycle": row.settlement_cycle,
        "paymentAccountSnapshot": row.payment_account_snapshot or {},
        "paymentAccounts": [],
        "qualificationFiles": row.qualification_files or [],
        "ownerId": row.owner_id,
        "ownerName": owner_name,
        "status": row.status,
        "statusLabel": SUPPLIER_STATUS_LABELS.get(row.status, row.status),
        "remark": row.remark,
        "productPriceCount": len(prices or []),
        "productPrices": [_serialize_price(price) for price in (prices or [])],
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _get_payment_account_or_404(db: Session, supplier_id: int, account_id: int) -> SystemSupplierPaymentAccount:
    """Fetch one supplier payment account or raise 404."""
    row = (
        db.query(SystemSupplierPaymentAccount)
        .filter(
            SystemSupplierPaymentAccount.id == account_id,
            SystemSupplierPaymentAccount.supplier_id == supplier_id,
            SystemSupplierPaymentAccount.is_deleted.is_(False),
        )
        .first()
    )
    if row is None:
        raise AppError("SYSTEM-SUPPLIER-PAYMENT-ACCOUNT-404", "供应商收款账户不存在", 404)
    return row


def _clear_default_payment_accounts(db: Session, supplier_id: int, operator_id: int) -> None:
    """Clear default flag from all payment accounts of one supplier."""
    rows = (
        db.query(SystemSupplierPaymentAccount)
        .filter(
            SystemSupplierPaymentAccount.supplier_id == supplier_id,
            SystemSupplierPaymentAccount.is_deleted.is_(False),
            SystemSupplierPaymentAccount.is_default.is_(True),
        )
        .all()
    )
    for row in rows:
        row.is_default = False
        row.updated_by = operator_id
        db.add(row)


def _normalize_price_payloads(db: Session, payloads: list) -> list[dict[str, Any]]:
    """Normalize and validate supplier product price payloads."""
    result: list[dict[str, Any]] = []
    seen: set[int] = set()
    for payload in payloads:
        product_id = int(payload.product_id)
        if product_id in seen:
            raise AppError("SYSTEM-SUPPLIER-PRICE-DUP-001", "同一个供应商不能重复配置同一产品价格", 400)
        seen.add(product_id)
        product = _get_product_or_404(db, product_id)
        supply_price = _to_decimal(payload.supply_price)
        if supply_price < 0:
            raise AppError("SYSTEM-SUPPLIER-PRICE-AMOUNT-001", "供应价格不能小于0", 400)
        if product.sale_price is not None and supply_price > _to_decimal(product.sale_price):
            raise AppError("SYSTEM-SUPPLIER-PRICE-AMOUNT-002", f"供应价格不能高于产品销售价【{_money(product.sale_price)}】", 400)
        result.append(
            {
                "product_id": product.id,
                "product_name_snapshot": product.product_name,
                "supply_price": float(supply_price),
                "price_unit": _normalize_text(payload.price_unit) or "人",
                "effective_start_at": _parse_datetime(payload.effective_start_at),
                "effective_end_at": _parse_datetime(payload.effective_end_at),
                "status": (payload.status or "ACTIVE").strip().upper(),
                "remark": _normalize_text(payload.remark),
            }
        )
    return result


def _replace_supplier_prices(db: Session, supplier: SystemSupplier, payloads: list, operator_id: int) -> list[SystemSupplierProductPrice]:
    """Replace all active price rows for one supplier."""
    rows = db.query(SystemSupplierProductPrice).filter(SystemSupplierProductPrice.supplier_id == supplier.id, SystemSupplierProductPrice.is_deleted.is_(False)).all()
    for row in rows:
        row.is_deleted = True
        row.updated_by = operator_id
        db.add(row)
    new_rows: list[SystemSupplierProductPrice] = []
    for payload in _normalize_price_payloads(db, payloads):
        row = SystemSupplierProductPrice(
            supplier_id=supplier.id,
            created_by=operator_id,
            updated_by=operator_id,
            **payload,
        )
        db.add(row)
        new_rows.append(row)
    db.flush()
    return new_rows


def list_system_suppliers(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None,
    supplier_type: str | None,
    status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    """List supplier master data."""
    query = db.query(SystemSupplier).filter(SystemSupplier.is_deleted.is_(False))
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            or_(
                SystemSupplier.supplier_code.ilike(like),
                SystemSupplier.supplier_name.ilike(like),
                SystemSupplier.contact_name.ilike(like),
                SystemSupplier.contact_phone.ilike(like),
                SystemSupplier.unified_social_credit_code.ilike(like),
            )
        )
    if supplier_type:
        query = query.filter(SystemSupplier.supplier_type == supplier_type)
    if status:
        query = query.filter(SystemSupplier.status == status)
    total = query.count()
    rows = query.order_by(SystemSupplier.created_at.desc(), SystemSupplier.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    price_rows = (
        db.query(SystemSupplierProductPrice)
        .filter(SystemSupplierProductPrice.supplier_id.in_([row.id for row in rows] or [-1]), SystemSupplierProductPrice.is_deleted.is_(False))
        .order_by(SystemSupplierProductPrice.id.asc())
        .all()
    )
    price_map: dict[int, list[SystemSupplierProductPrice]] = {}
    for price in price_rows:
        price_map.setdefault(price.supplier_id, []).append(price)
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [_serialize_supplier(row, price_map.get(row.id, []), owner_map.get(row.owner_id, {}).get("name")) for row in rows], total


def list_system_supplier_options(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    product_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List active supplier product prices for order selection."""
    query = (
        db.query(SystemSupplierProductPrice, SystemSupplier)
        .join(SystemSupplier, SystemSupplierProductPrice.supplier_id == SystemSupplier.id)
        .filter(
            SystemSupplierProductPrice.is_deleted.is_(False),
            SystemSupplierProductPrice.status == "ACTIVE",
            SystemSupplier.is_deleted.is_(False),
            SystemSupplier.status == "ACTIVE",
        )
    )
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(SystemSupplier.supplier_name.ilike(like), SystemSupplierProductPrice.product_name_snapshot.ilike(like)))
    if product_id:
        query = query.filter(SystemSupplierProductPrice.product_id == product_id)
    total = query.count()
    rows = query.order_by(SystemSupplier.supplier_name.asc(), SystemSupplierProductPrice.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return [
        {
            "id": price.id,
            "supplierId": supplier.id,
            "supplierName": supplier.supplier_name,
            "supplierType": supplier.supplier_type,
            "supplierTypeLabel": SUPPLIER_TYPE_LABELS.get(supplier.supplier_type, supplier.supplier_type),
            "productId": price.product_id,
            "productNameSnapshot": price.product_name_snapshot,
            "supplyPrice": _money(price.supply_price),
            "priceUnit": price.price_unit,
        }
        for price, supplier in rows
    ], total


def get_system_supplier_detail(db: Session, supplier_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Get one supplier detail."""
    row = _get_supplier_or_404(db, supplier_id)
    prices = (
        db.query(SystemSupplierProductPrice)
        .filter(SystemSupplierProductPrice.supplier_id == row.id, SystemSupplierProductPrice.is_deleted.is_(False))
        .order_by(SystemSupplierProductPrice.id.asc())
        .all()
    )
    owner_map = _get_user_profile_map(db, {row.owner_id} if row.owner_id else set())
    account_rows = list_system_supplier_payment_account_rows(db, supplier_id)
    data = _serialize_supplier(row, prices, owner_map.get(row.owner_id, {}).get("name"))
    data["paymentAccounts"] = [_serialize_payment_account(account) for account in account_rows]
    return data


def list_system_supplier_payment_account_rows(db: Session, supplier_id: int) -> list[SystemSupplierPaymentAccount]:
    """List payment account rows for one supplier."""
    return (
        db.query(SystemSupplierPaymentAccount)
        .filter(SystemSupplierPaymentAccount.supplier_id == supplier_id, SystemSupplierPaymentAccount.is_deleted.is_(False))
        .order_by(SystemSupplierPaymentAccount.is_default.desc(), SystemSupplierPaymentAccount.id.asc())
        .all()
    )


def list_system_supplier_payment_accounts(db: Session, supplier_id: int, current_user: UnifiedUser) -> list[dict[str, Any]]:
    """List payment accounts for one supplier."""
    _ = current_user
    _get_supplier_or_404(db, supplier_id)
    return [_serialize_payment_account(row) for row in list_system_supplier_payment_account_rows(db, supplier_id)]


def _supplier_expense_summary_map(db: Session, order_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Return supplier expense summaries keyed by order id."""
    if not order_ids:
        return {}
    expense_rows = (
        db.query(FinanceSupplierExpense)
        .filter(FinanceSupplierExpense.order_id.in_(order_ids), FinanceSupplierExpense.is_deleted.is_(False))
        .order_by(FinanceSupplierExpense.order_id.asc(), FinanceSupplierExpense.created_at.desc(), FinanceSupplierExpense.id.desc())
        .all()
    )
    application_rows = (
        db.query(FinanceSupplierExpenseApplicationItem, FinanceSupplierExpenseApplication)
        .join(FinanceSupplierExpenseApplication, FinanceSupplierExpenseApplication.id == FinanceSupplierExpenseApplicationItem.application_id)
        .filter(
            FinanceSupplierExpenseApplicationItem.order_id.in_(order_ids),
            FinanceSupplierExpenseApplicationItem.is_deleted.is_(False),
            FinanceSupplierExpenseApplication.is_deleted.is_(False),
        )
        .order_by(FinanceSupplierExpenseApplicationItem.order_id.asc(), FinanceSupplierExpenseApplication.created_at.desc(), FinanceSupplierExpenseApplication.id.desc())
        .all()
    )
    summary: dict[int, dict[str, Any]] = {}
    for row in expense_rows:
        summary.setdefault(
            row.order_id,
            {
                "supplierExpenseId": row.id,
                "supplierExpenseNo": row.expense_no,
                "supplierExpensePaymentStatus": row.payment_status,
                "supplierExpenseApplicationId": row.application_id,
                "supplierExpenseApplicationNo": None,
                "supplierExpenseApprovalStatus": None,
            },
        )
    for item, application in application_rows:
        current = summary.setdefault(item.order_id, {})
        current.update(
            {
                "supplierExpenseApplicationId": application.id,
                "supplierExpenseApplicationNo": application.application_no,
                "supplierExpenseApprovalStatus": application.approval_status,
            }
        )
        if item.expense_id and not current.get("supplierExpenseId"):
            current["supplierExpenseId"] = item.expense_id
    return summary


def _serialize_supplier_order(row: COrder, owner_name: str | None, expense_summary: dict[str, Any] | None) -> dict[str, Any]:
    """Serialize one order bound to a supplier."""
    expense_summary = expense_summary or {}
    return {
        "id": row.id,
        "orderNo": row.order_no,
        "studentId": row.student_id,
        "customerId": row.customer_id,
        "customerName": row.customer_name,
        "phone": row.phone,
        "productId": row.product_id,
        "productName": row.product_name,
        "amount": _money(row.amount),
        "paidAmount": _money(row.paid_amount),
        "paymentStatus": row.payment_status,
        "status": row.status,
        "refundStatus": row.refund_status,
        "orderEffectStatus": row.order_effect_status,
        "supplierId": row.supplier_id,
        "supplierProductPriceId": row.supplier_product_price_id,
        "supplierProductNameSnapshot": row.supplier_product_name_snapshot,
        "supplierPriceSnapshot": _money(row.supplier_price_snapshot),
        "supplierPriceUnitSnapshot": row.supplier_price_unit_snapshot,
        "supplierExpenseId": expense_summary.get("supplierExpenseId"),
        "supplierExpenseNo": expense_summary.get("supplierExpenseNo"),
        "supplierExpensePaymentStatus": expense_summary.get("supplierExpensePaymentStatus"),
        "supplierExpenseApplicationId": expense_summary.get("supplierExpenseApplicationId"),
        "supplierExpenseApplicationNo": expense_summary.get("supplierExpenseApplicationNo"),
        "supplierExpenseApprovalStatus": expense_summary.get("supplierExpenseApprovalStatus"),
        "ownerId": row.owner_id,
        "ownerName": owner_name,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "paidAt": row.paid_at,
    }


def list_system_supplier_orders(
    db: Session,
    supplier_id: int,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List C-end orders bound to one supplier."""
    _ = current_user
    supplier = _get_supplier_or_404(db, supplier_id)
    query = db.query(COrder).filter(COrder.supplier_id == supplier.id, COrder.is_deleted.is_(False))
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                COrder.order_no.ilike(like),
                COrder.customer_name.ilike(like),
                COrder.phone.ilike(like),
                COrder.product_name.ilike(like),
            )
        )
    total = query.count()
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    expense_map = _supplier_expense_summary_map(db, [row.id for row in rows])
    return [
        _serialize_supplier_order(row, owner_map.get(row.owner_id or -1, {}).get("name"), expense_map.get(row.id))
        for row in rows
    ], total


def create_system_supplier_payment_account(db: Session, supplier_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create one supplier payment account."""
    supplier = _get_supplier_or_404(db, supplier_id)
    existing_count = (
        db.query(SystemSupplierPaymentAccount.id)
        .filter(SystemSupplierPaymentAccount.supplier_id == supplier_id, SystemSupplierPaymentAccount.is_deleted.is_(False))
        .count()
    )
    is_default = bool(payload.is_default) or existing_count == 0
    if is_default:
        _clear_default_payment_accounts(db, supplier_id, current_user.id)
    row = SystemSupplierPaymentAccount(
        supplier_id=supplier_id,
        account_name=_normalize_text(payload.account_name) or "",
        taxpayer_no=_normalize_text(payload.taxpayer_no),
        account_no=_normalize_text(payload.account_no) or "",
        bank_name=_normalize_text(payload.bank_name) or "",
        is_default=is_default,
        status=(payload.status or "ACTIVE").strip().upper(),
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    set_audit_target("system_supplier_payment_account", row.id, row.account_name)
    set_audit_content(f"新增供应商【{supplier.supplier_name}】收款账户【{row.account_name}】")
    set_audit_diff({"supplierCode": supplier.supplier_code, "accountName": row.account_name, "bankName": row.bank_name, "isDefault": row.is_default})
    return _serialize_payment_account(row)


def update_system_supplier_payment_account(db: Session, supplier_id: int, account_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Update one supplier payment account."""
    supplier = _get_supplier_or_404(db, supplier_id)
    row = _get_payment_account_or_404(db, supplier_id, account_id)
    before = _serialize_payment_account(row)
    is_default = bool(payload.is_default)
    if is_default:
        _clear_default_payment_accounts(db, supplier_id, current_user.id)
    row.account_name = _normalize_text(payload.account_name) or row.account_name
    row.taxpayer_no = _normalize_text(payload.taxpayer_no)
    row.account_no = _normalize_text(payload.account_no) or row.account_no
    row.bank_name = _normalize_text(payload.bank_name) or row.bank_name
    row.is_default = is_default
    row.status = (payload.status or row.status).strip().upper()
    row.remark = _normalize_text(payload.remark)
    row.updated_by = current_user.id
    db.add(row)
    db.commit()
    db.refresh(row)
    set_audit_target("system_supplier_payment_account", row.id, row.account_name)
    set_audit_content(f"编辑供应商【{supplier.supplier_name}】收款账户【{row.account_name}】")
    set_audit_diff({"before": before, "after": _serialize_payment_account(row)})
    return _serialize_payment_account(row)


def delete_system_supplier_payment_account(db: Session, supplier_id: int, account_id: int, current_user: UnifiedUser) -> None:
    """Soft delete one supplier payment account."""
    supplier = _get_supplier_or_404(db, supplier_id)
    row = _get_payment_account_or_404(db, supplier_id, account_id)
    row.is_deleted = True
    row.is_default = False
    row.updated_by = current_user.id
    db.add(row)
    db.commit()
    set_audit_target("system_supplier_payment_account", row.id, row.account_name)
    set_audit_content(f"删除供应商【{supplier.supplier_name}】收款账户【{row.account_name}】")
    set_audit_diff({"supplierCode": supplier.supplier_code, "accountName": row.account_name})


def set_system_supplier_payment_account_default(db: Session, supplier_id: int, account_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Set one supplier payment account as default."""
    supplier = _get_supplier_or_404(db, supplier_id)
    row = _get_payment_account_or_404(db, supplier_id, account_id)
    if row.status != "ACTIVE":
        raise AppError("SYSTEM-SUPPLIER-PAYMENT-ACCOUNT-STATUS-001", "只有启用账户可以设为默认账户", 400)
    _clear_default_payment_accounts(db, supplier_id, current_user.id)
    row.is_default = True
    row.updated_by = current_user.id
    db.add(row)
    db.commit()
    db.refresh(row)
    set_audit_target("system_supplier_payment_account", row.id, row.account_name)
    set_audit_content(f"设置供应商【{supplier.supplier_name}】默认收款账户【{row.account_name}】")
    set_audit_diff({"supplierCode": supplier.supplier_code, "defaultAccountId": row.id, "accountName": row.account_name})
    return _serialize_payment_account(row)


def create_system_supplier(db: Session, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create one supplier and optional product prices."""
    supplier_type = (payload.supplier_type or "OTHER").strip().upper()
    row = SystemSupplier(
        supplier_code=generate_supplier_code(db, supplier_type),
        supplier_name=_normalize_text(payload.supplier_name) or "",
        supplier_type=supplier_type,
        unified_social_credit_code=_normalize_text(payload.unified_social_credit_code),
        contact_name=_normalize_text(payload.contact_name),
        contact_phone=_normalize_text(payload.contact_phone),
        address=_normalize_text(payload.address),
        settlement_cycle=_normalize_text(payload.settlement_cycle),
        payment_account_snapshot=payload.payment_account_snapshot or None,
        qualification_files=payload.qualification_files or [],
        owner_id=payload.owner_id or current_user.id,
        status=(payload.status or "ACTIVE").strip().upper(),
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    db.add(row)
    db.flush()
    prices = _replace_supplier_prices(db, row, payload.product_prices, current_user.id) if payload.product_prices else []
    db.commit()
    db.refresh(row)
    set_audit_target("system_supplier", row.id, row.supplier_code)
    set_audit_content(f"新增供应商【{row.supplier_name}】，供应商编号：{row.supplier_code}")
    set_audit_diff({"supplierCode": row.supplier_code, "supplierName": row.supplier_name, "productPriceCount": len(prices)})
    return get_system_supplier_detail(db, row.id, current_user)


def update_system_supplier(db: Session, supplier_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Update one supplier and replace product prices."""
    row = _get_supplier_or_404(db, supplier_id)
    before = _serialize_supplier(row)
    row.supplier_name = _normalize_text(payload.supplier_name) or row.supplier_name
    row.supplier_type = (payload.supplier_type or row.supplier_type).strip().upper()
    row.unified_social_credit_code = _normalize_text(payload.unified_social_credit_code)
    row.contact_name = _normalize_text(payload.contact_name)
    row.contact_phone = _normalize_text(payload.contact_phone)
    row.address = _normalize_text(payload.address)
    row.settlement_cycle = _normalize_text(payload.settlement_cycle)
    row.payment_account_snapshot = payload.payment_account_snapshot or None
    row.qualification_files = payload.qualification_files or []
    row.owner_id = payload.owner_id or row.owner_id
    row.status = (payload.status or row.status).strip().upper()
    row.remark = _normalize_text(payload.remark)
    row.updated_by = current_user.id
    db.add(row)
    prices = _replace_supplier_prices(db, row, payload.product_prices, current_user.id)
    db.commit()
    db.refresh(row)
    set_audit_target("system_supplier", row.id, row.supplier_code)
    set_audit_content(f"编辑供应商【{row.supplier_name}】")
    set_audit_diff({"before": before, "after": _serialize_supplier(row, prices)})
    return get_system_supplier_detail(db, row.id, current_user)


def set_system_supplier_status(db: Session, supplier_id: int, status: str, current_user: UnifiedUser) -> dict[str, Any]:
    """Enable or disable one supplier."""
    row = _get_supplier_or_404(db, supplier_id)
    before_status = row.status
    row.status = status
    row.updated_by = current_user.id
    db.add(row)
    db.commit()
    db.refresh(row)
    set_audit_target("system_supplier", row.id, row.supplier_code)
    action_name = "启用" if status == "ACTIVE" else "停用"
    set_audit_content(f"{action_name}供应商【{row.supplier_name}】")
    set_audit_diff({"beforeStatus": before_status, "afterStatus": row.status})
    return get_system_supplier_detail(db, row.id, current_user)


def save_system_supplier_prices(db: Session, supplier_id: int, payloads: list, current_user: UnifiedUser) -> dict[str, Any]:
    """Replace supplier product prices."""
    row = _get_supplier_or_404(db, supplier_id)
    prices = _replace_supplier_prices(db, row, payloads, current_user.id)
    db.commit()
    set_audit_target("system_supplier", row.id, row.supplier_code)
    set_audit_content(f"配置供应商【{row.supplier_name}】供应产品价格")
    set_audit_diff({"supplierCode": row.supplier_code, "productPriceCount": len(prices)})
    return get_system_supplier_detail(db, row.id, current_user)
