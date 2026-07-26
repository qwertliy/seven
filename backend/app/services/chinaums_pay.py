from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
import secrets
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import Customer, CContract, COrder, CPaymentNotification, CPaymentOrder, CPaymentRecord, CPaymentRefund, FinanceAppraisalFeeAdvancePayment, FinanceFundLedger, FinanceFundLedgerAllocation, SystemInvoiceSubject, SystemPaymentChannelConfig, SystemReceiptAccount
from app.models.certificate import Certificate
from app.models.product import CourseProduct
from app.schemas.chinaums_pay import ChinaumsBatchBillQrCodeCreateRequest, ChinaumsBillQrCodeCreateRequest, ChinaumsPaymentNotifyPayload, ChinaumsPaymentSyncRequest, ChinaumsRefundRequest
from app.services.chinaums_pay_client import ChinaumsPayClient
from app.services.crm_c import (
    _assert_c_order_access,
    _generate_biz_no,
    _lock_biz_no_sequence,
    _money,
    _normalize_text,
    _get_c_order_or_404,
    ensure_c_order_effective_side_effects,
    serialize_c_order,
    serialize_c_payment_record,
    sync_c_order_low_price_effect_status,
    sync_customer_deal_status,
)
from app.services.course_products import order_fee_item_map, sync_order_fee_item_payments, sync_order_fee_item_refunds
from app.services.c_order_events import order_status_snapshot, record_c_order_event
from app.services.fund_ledger_allocation_release import release_order_fund_ledger_allocations_after_refund

APPRAISAL_ADVANCE_TARGET_TYPE = "APPRAISAL_FEE_ADVANCE"
PRODUCT_CHANGE_TARGET_TYPE = "C_ORDER_PRODUCT_CHANGE"
C_ORDER_BATCH_TARGET_TYPE = "C_ORDER_BATCH"
PUBLIC_FRONTEND_PAYMENT_RETURN_URL = "https://fns.hlxfjy.cn/"


def _assert_payment_order_access(db: Session, current_user: UnifiedUser, order: COrder) -> None:
    """Allow normal C-order payment access."""
    _assert_c_order_access(db, current_user, order)


def _to_cent(value: object | None) -> int:
    """Convert one money value into integer cents."""
    decimal_value = Decimal(str(value or 0))
    return int((decimal_value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _from_cent(value: int | None) -> float:
    """Convert one cent amount into a float value."""
    return float(Decimal(str(value or 0)) / Decimal("100"))


def _order_customer(db: Session, order: COrder) -> Customer | None:
    """Return the order customer for serialization."""
    return db.query(Customer).filter(Customer.id == order.customer_id).first()


def _coerce_mapping(value: dict | str | None) -> dict:
    """Convert a JSON-like field into a mapping."""
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _payment_config_snapshot(row: SystemPaymentChannelConfig | None) -> dict:
    """Build one payment channel config snapshot for payment orders."""
    if row is None:
        return {}
    return {
        "id": row.id,
        "businessSubjectId": row.business_subject_id,
        "receiptAccountId": row.receipt_account_id,
        "receiptAccountSnapshot": row.receipt_account_snapshot,
        "configCode": row.config_code,
        "configName": row.config_name,
        "channelType": row.channel_type,
        "merchantNo": row.merchant_no,
        "terminalNo": row.terminal_no,
        "msgSrcId": row.msg_src_id,
        "notifyUrl": row.notify_url,
        "returnUrl": row.return_url,
        "settings": row.settings or {},
    }


def _business_subject_snapshot(row: SystemInvoiceSubject | None) -> dict:
    """Build a payment subject snapshot for online payment orders."""
    if row is None:
        return {}
    return {
        "id": row.id,
        "subjectCode": row.subject_code,
        "subjectName": row.subject_name,
        "sellerTaxNo": row.seller_tax_no,
        "defaultTaxRate": float(row.default_tax_rate or 0),
        "goodsCode": row.goods_code,
        "normalInvoiceTypeCode": row.normal_invoice_type_code,
        "specialInvoiceTypeCode": row.special_invoice_type_code,
        "sellerAddress": row.seller_address,
        "sellerPhone": row.seller_phone,
        "sellerBankName": row.seller_bank_name,
        "sellerBankAccount": row.seller_bank_account,
    }


def _active_subject_for_payment_config(db: Session, payment_config: SystemPaymentChannelConfig) -> SystemInvoiceSubject:
    """Return the active subject bound to one payment config."""
    subject = (
        db.query(SystemInvoiceSubject)
        .filter(
            SystemInvoiceSubject.id == payment_config.business_subject_id,
            SystemInvoiceSubject.status == "ACTIVE",
            SystemInvoiceSubject.is_deleted.is_(False),
        )
        .first()
    )
    if subject is None:
        raise AppError("CHINAUMS-PAY-SUBJECT-001", "支付配置所属主体未启用，不能生成支付码", 400)
    return subject


def _chinaums_client_from_snapshot(snapshot: dict | None = None) -> ChinaumsPayClient:
    """Create one Chinaums client from a stored payment config snapshot."""
    snapshot = snapshot or {}
    settings = _coerce_mapping(snapshot.get("settings"))
    overrides = {
        "chinaums_mid": snapshot.get("merchantNo"),
        "chinaums_tid": snapshot.get("terminalNo"),
        "chinaums_msg_src_id": snapshot.get("msgSrcId"),
        "chinaums_notify_url": snapshot.get("notifyUrl"),
        "chinaums_return_url": snapshot.get("returnUrl"),
        "chinaums_api_base": settings.get("apiBase"),
        "chinaums_app_id": settings.get("appId"),
        "chinaums_app_key": settings.get("appKey"),
        "chinaums_comm_key": settings.get("commKey"),
        "chinaums_inst_mid": settings.get("instMid"),
        "chinaums_env": settings.get("env"),
        "chinaums_request_timeout_seconds": settings.get("requestTimeoutSeconds"),
        "chinaums_order_payment_test_amount_cent": settings.get("orderPaymentTestAmountCent"),
    }
    return ChinaumsPayClient(overrides)


def _payment_config_snapshot_for_order(db: Session, payment_order: CPaymentOrder | None) -> dict:
    """Return the stored or current backend payment config snapshot for one payment order."""
    if payment_order is None:
        raise AppError("CHINAUMS-CONFIG-ORDER-001", "支付单不存在，无法读取银联商务配置", 404)
    snapshot = _coerce_mapping(payment_order.payment_config_snapshot)
    if snapshot:
        return snapshot
    payment_config: SystemPaymentChannelConfig | None = None
    if payment_order.payment_config_id:
        payment_config = (
            db.query(SystemPaymentChannelConfig)
            .filter(
                SystemPaymentChannelConfig.id == payment_order.payment_config_id,
                SystemPaymentChannelConfig.is_deleted.is_(False),
            )
            .first()
        )
    if payment_config is None and payment_order.business_subject_id:
        payment_config = _default_payment_config_for_subject(db, payment_order.business_subject_id)
    if payment_config is None:
        raise AppError("CHINAUMS-CONFIG-ORDER-002", "支付单未关联后台在线支付配置，请先补齐支付配置", 500)
    return _payment_config_snapshot(payment_config)


def _default_payment_config_for_subject(db: Session, subject_id: int | None) -> SystemPaymentChannelConfig | None:
    """Return the default active Chinaums payment config for one subject or globally."""
    query = db.query(SystemPaymentChannelConfig).filter(
        SystemPaymentChannelConfig.channel_type == "CHINAUMS_BILLS_QR",
        SystemPaymentChannelConfig.status == "ACTIVE",
        SystemPaymentChannelConfig.is_deleted.is_(False),
    )
    if subject_id is not None:
        query = query.filter(SystemPaymentChannelConfig.business_subject_id == subject_id)
    return query.order_by(SystemPaymentChannelConfig.is_default.desc(), SystemPaymentChannelConfig.sort_order.asc(), SystemPaymentChannelConfig.id.asc()).first()


def _payment_config_for_required_subject(db: Session, subject_id: int | None, *, missing_message: str) -> SystemPaymentChannelConfig:
    """Return an active Chinaums config for a required subject or raise a clear business error."""
    if subject_id is None:
        raise AppError("CHINAUMS-PAY-SUBJECT-002", missing_message, 400)
    payment_config = _default_payment_config_for_subject(db, subject_id)
    if payment_config is not None:
        return payment_config
    subject_name = _payment_subject_name(db, subject_id) or f"ID {subject_id}"
    raise AppError("CHINAUMS-PAY-CONFIG-001", f"主体【{subject_name}】不支持在线支付", 400)


def _assert_payment_config_receipt_account_configured(db: Session, payment_config: SystemPaymentChannelConfig) -> SystemReceiptAccount:
    """Return the active receipt account bound to a payment config or raise an error."""
    account = _active_receipt_account_by_id(db, payment_config.receipt_account_id)
    if account is None:
        raise AppError("CHINAUMS-PAY-CONFIG-RECEIPT-001", f"在线支付配置【{payment_config.config_name}】未绑定启用中的收款账户", 400)
    if account.business_subject_id != payment_config.business_subject_id:
        raise AppError("CHINAUMS-PAY-CONFIG-RECEIPT-002", f"在线支付配置【{payment_config.config_name}】绑定的收款账户主体不一致", 400)
    return account


def _parse_notify_raw_body(raw_body: dict | str | None) -> dict:
    """Normalize Chinaums notify payload into one mapping for validation and signature checks."""
    if raw_body is None:
        return {}
    if isinstance(raw_body, dict):
        return raw_body
    if isinstance(raw_body, str):
        try:
            parsed = json.loads(raw_body)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _active_payment_order(db: Session, order_id: int) -> CPaymentOrder | None:
    """Return the latest active payment order for one business order."""
    return (
        db.query(CPaymentOrder)
        .filter(
            CPaymentOrder.order_id == order_id,
            CPaymentOrder.status.in_(["INIT", "QR_CREATED", "WAIT_PAY"]),
        )
        .order_by(CPaymentOrder.id.desc())
        .first()
    )


def _can_reuse_order_payment_qrcode(
    payment_order: CPaymentOrder | None,
    *,
    amount_cent: int,
    payment_config_id: int | None,
    return_url: str,
) -> bool:
    """Return whether an existing order payment QR code matches this request."""
    return bool(
        payment_order
        and _is_future_datetime(payment_order.expire_at)
        and payment_order.bill_qrcode
        and payment_order.amount_cent == amount_cent
        and payment_order.payment_config_id == payment_config_id
        and _coerce_mapping(payment_order.request_payload).get("returnUrl") == return_url
    )


def _serialize_order_payment_qrcode(payment_order: CPaymentOrder) -> dict:
    """Serialize one order payment QR code response."""
    return {
        "paymentOrderId": payment_order.id,
        "paymentNo": payment_order.payment_no,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billQRCode": payment_order.bill_qrcode,
        "expireAt": payment_order.expire_at.isoformat() if payment_order.expire_at else None,
        "status": payment_order.status,
        "amountCent": payment_order.amount_cent,
    }


def _close_order_payment_order(db: Session, payment_order: CPaymentOrder, *, operator_id: int) -> None:
    """Mark one active order payment QR code as closed before creating a refreshed one."""
    payment_order.status = "CLOSED"
    payment_order.closed_at = datetime.now(UTC)
    payment_order.updated_by = operator_id
    db.add(payment_order)


def _latest_payment_order(db: Session, order_id: int) -> CPaymentOrder | None:
    """Return the latest payment order for one business order."""
    return db.query(CPaymentOrder).filter(CPaymentOrder.order_id == order_id).order_by(CPaymentOrder.id.desc()).first()


def _active_target_payment_order(db: Session, target_type: str, target_id: int) -> CPaymentOrder | None:
    """Return the latest active payment order for one generic target."""
    return (
        db.query(CPaymentOrder)
        .filter(
            CPaymentOrder.target_type == target_type,
            CPaymentOrder.target_id == target_id,
            CPaymentOrder.status.in_(["INIT", "QR_CREATED", "WAIT_PAY"]),
        )
        .order_by(CPaymentOrder.id.desc())
        .first()
    )


def _latest_target_payment_order(db: Session, target_type: str, target_id: int) -> CPaymentOrder | None:
    """Return the latest payment order for one generic target."""
    return (
        db.query(CPaymentOrder)
        .filter(CPaymentOrder.target_type == target_type, CPaymentOrder.target_id == target_id)
        .order_by(CPaymentOrder.id.desc())
        .first()
    )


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


def _latest_order_payment_subject_id(db: Session, order_id: int | None) -> int | None:
    """Return the subject id from the latest payment order for one C-order."""
    if not order_id:
        return None
    payment_order = _latest_payment_order(db, order_id)
    if payment_order is None:
        return None
    return _payment_order_subject_id(db, payment_order)


def _payment_subject_id_from_order_payments(db: Session, order_id: int) -> int | None:
    """Return the unique payment subject id used by one source order's payment orders."""
    payment_orders = (
        db.query(CPaymentOrder)
        .filter(CPaymentOrder.order_id == order_id)
        .order_by(CPaymentOrder.paid_at.desc().nullslast(), CPaymentOrder.id.desc())
        .all()
    )
    subject_ids = {int(subject_id) for subject_id in (_payment_order_subject_id(db, row) for row in payment_orders) if subject_id}
    if len(subject_ids) > 1:
        raise AppError("CHINAUMS-ADVANCE-PAY-SUBJECT-002", "原订单关联的支付主体不一致，请先拆分或修正原订单支付记录", 400)
    if not subject_ids:
        return None
    return next(iter(subject_ids))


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


def _receipt_account_from_snapshot(db: Session, snapshot: dict | None) -> SystemReceiptAccount | None:
    """Return one active receipt account resolved from a stored receipt-account snapshot."""
    if not isinstance(snapshot, dict):
        return None
    account_id = snapshot.get("id") or snapshot.get("receiptAccountId") or snapshot.get("receipt_account_id")
    try:
        normalized_account_id = int(account_id) if account_id else None
    except (TypeError, ValueError):
        normalized_account_id = None
    if normalized_account_id:
        account = (
            db.query(SystemReceiptAccount)
            .filter(
                SystemReceiptAccount.id == normalized_account_id,
                SystemReceiptAccount.is_deleted.is_(False),
                SystemReceiptAccount.status == "ACTIVE",
            )
            .first()
        )
        if account is not None:
            return account
    account_name = _normalize_text(snapshot.get("accountName") or snapshot.get("account_name"))
    if not account_name:
        return None
    rows = (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.account_name == account_name,
            SystemReceiptAccount.is_deleted.is_(False),
            SystemReceiptAccount.status == "ACTIVE",
        )
        .order_by(SystemReceiptAccount.is_default.desc(), SystemReceiptAccount.created_at.desc(), SystemReceiptAccount.id.desc())
        .all()
    )
    account_no_masked = _normalize_text(snapshot.get("accountNoMasked") or snapshot.get("account_no_masked"))
    if account_no_masked:
        rows = [row for row in rows if row.account_no_masked == account_no_masked]
    subject_ids = {int(row.business_subject_id) for row in rows if row.business_subject_id}
    if len(subject_ids) > 1:
        raise AppError("CHINAUMS-PAY-RECEIPT-SUBJECT-001", f"到账账户【{account_name}】匹配到多个支付主体，请先补齐订单到账账户后再生成支付码", 400)
    return rows[0] if rows else None


def _receipt_account_subject_id_from_snapshot(snapshot: dict | None) -> int | None:
    """Return the business subject id stored in one receipt account snapshot."""
    if not isinstance(snapshot, dict):
        return None
    value = snapshot.get("businessSubjectId") or snapshot.get("business_subject_id")
    try:
        return int(value) if value else None
    except (TypeError, ValueError):
        return None


def _payment_subject_name(db: Session, subject_id: int | None) -> str | None:
    """Return one active payment subject name by id."""
    if subject_id is None:
        return None
    return (
        db.query(SystemInvoiceSubject.subject_name)
        .filter(SystemInvoiceSubject.id == subject_id, SystemInvoiceSubject.is_deleted.is_(False))
        .scalar()
    )


def _order_payment_subject_id(db: Session, order: COrder, requested_subject_id: int | None = None) -> int | None:
    """Return the best payment subject id for one C-order QR payment request."""
    if requested_subject_id:
        return requested_subject_id
    receipt_subject_id = _receipt_account_subject_id(db, order.receipt_account_id)
    if receipt_subject_id:
        return receipt_subject_id
    snapshot_account = _receipt_account_from_snapshot(db, order.receipt_account_snapshot)
    if snapshot_account is not None and snapshot_account.business_subject_id:
        return snapshot_account.business_subject_id
    snapshot_subject_id = _receipt_account_subject_id_from_snapshot(order.receipt_account_snapshot)
    if snapshot_subject_id:
        return snapshot_subject_id
    return order.payment_business_subject_id or _latest_order_payment_subject_id(db, order.id)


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
        raise AppError("CHINAUMS-ADVANCE-PAY-SUBJECT-004", f"原订单收款流水【{ledger.ledger_no}】到账账户匹配到多个主体，请先补齐账号后再生成支付码", 400)
    return next(iter(subject_ids)) if subject_ids else None


def _receipt_account_for_subject(db: Session, subject_id: int | None) -> SystemReceiptAccount | None:
    """Return the active default receipt account for one business subject."""
    if subject_id is None:
        return None
    return (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.business_subject_id == subject_id,
            SystemReceiptAccount.is_deleted.is_(False),
            SystemReceiptAccount.status == "ACTIVE",
        )
        .order_by(SystemReceiptAccount.is_default.desc(), SystemReceiptAccount.created_at.desc(), SystemReceiptAccount.id.desc())
        .first()
    )


def _active_receipt_account_by_id(db: Session, receipt_account_id: int | None) -> SystemReceiptAccount | None:
    """Return one active receipt account by id."""
    if receipt_account_id is None:
        return None
    return (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.id == receipt_account_id,
            SystemReceiptAccount.is_deleted.is_(False),
            SystemReceiptAccount.status == "ACTIVE",
        )
        .first()
    )


def _receipt_account_from_payment_config_snapshot(db: Session, snapshot: dict | None) -> SystemReceiptAccount | None:
    """Return the receipt account bound on one payment config snapshot."""
    if not isinstance(snapshot, dict):
        return None
    return _active_receipt_account_by_id(db, snapshot.get("receiptAccountId")) or _receipt_account_from_snapshot(db, snapshot.get("receiptAccountSnapshot"))


def _payment_config_receipt_account(db: Session, payment_order: CPaymentOrder | None) -> SystemReceiptAccount | None:
    """Return the receipt account bound to one payment order's payment config."""
    if payment_order is None:
        return None
    snapshot_account = _receipt_account_from_payment_config_snapshot(db, _coerce_mapping(payment_order.payment_config_snapshot))
    if snapshot_account is not None:
        return snapshot_account
    if payment_order.payment_config_id:
        receipt_account_id = (
            db.query(SystemPaymentChannelConfig.receipt_account_id)
            .filter(
                SystemPaymentChannelConfig.id == payment_order.payment_config_id,
                SystemPaymentChannelConfig.is_deleted.is_(False),
            )
            .scalar()
        )
        account = _active_receipt_account_by_id(db, receipt_account_id)
        if account is not None:
            return account
    return None


def _payment_subject_id_from_order_receipts(db: Session, order: COrder) -> int | None:
    """Return the unique payment subject id from the source order's receipt account or ledgers."""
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
        raise AppError("CHINAUMS-ADVANCE-PAY-SUBJECT-003", "原订单关联的收款主体不一致，请先拆分或修正原订单收款记录", 400)
    return next(iter(subject_ids)) if subject_ids else None


def _payment_subject_id_from_source_order(db: Session, source_order: COrder) -> int | None:
    """Return the payment subject id from online payment records or receipt accounts."""
    return _payment_subject_id_from_order_payments(db, source_order.id) or _payment_subject_id_from_order_receipts(db, source_order)


def _advance_payment_config_for_source_order(db: Session, source_order: COrder) -> tuple[int, SystemPaymentChannelConfig]:
    """Return the payment subject id and active config for one advance-payment source order."""
    subject_id = _payment_subject_id_from_source_order(db, source_order)
    if subject_id is None:
        raise AppError("CHINAUMS-ADVANCE-PAY-SUBJECT-001", "原订单未找到支付主体，无法生成代缴鉴定费支付码", 400)
    payment_config = _default_payment_config_for_subject(db, subject_id)
    if payment_config is None:
        subject_name = (
            db.query(SystemInvoiceSubject.subject_name)
            .filter(SystemInvoiceSubject.id == subject_id, SystemInvoiceSubject.is_deleted.is_(False))
            .scalar()
        )
        raise AppError(
            "CHINAUMS-ADVANCE-PAY-CONFIG-001",
            f"支付主体【{subject_name or subject_id}】未配置启用的在线支付参数，请先到主体管理配置",
            400,
        )
    _assert_payment_config_receipt_account_configured(db, payment_config)
    return subject_id, payment_config


def _china_now() -> datetime:
    """Return one timezone-aware Shanghai timestamp for Chinaums payloads."""
    return datetime.now(ZoneInfo("Asia/Shanghai"))


def _chinaums_msg_src_prefix(client: ChinaumsPayClient) -> str:
    """Return the merchant source prefix used by Chinaums order identifiers."""
    prefix = (client._settings.chinaums_msg_src_id or "MSG").strip()[:4] or "MSG"
    return prefix


def _bill_no(client: ChinaumsPayClient) -> str:
    """Generate one bill number that starts with msgSrcId as required by merchant convention."""
    prefix = _chinaums_msg_src_prefix(client)
    timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S") + f"{int(datetime.now(UTC).microsecond / 1000):03d}"
    return f"{prefix}{timestamp}{secrets.randbelow(10_000_000):07d}"


def _qr_code_id(client: ChinaumsPayClient) -> str:
    """Generate one QR code id that follows Chinaums merchant convention."""
    prefix = _chinaums_msg_src_prefix(client)
    timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S") + f"{int(datetime.now(UTC).microsecond / 1000):03d}"
    return f"{prefix}{timestamp}{secrets.randbelow(100_000_000_000):011d}"


def _refund_no(db: Session, client: ChinaumsPayClient) -> str:
    """Generate one refund order id with the payment subject's Chinaums source prefix."""
    return _generate_biz_no(db, CPaymentRefund, "refund_no", _chinaums_msg_src_prefix(client))


def _bill_qrcode_url(client: ChinaumsPayClient, qr_code_id: str) -> str:
    """Build one fallback QR code URL from merchant environment and QR code id."""
    base_url = "https://qr-test2.chinaums.com" if client._settings.chinaums_env.lower().startswith("test") else "https://qr.chinaums.com"
    return f"{base_url}/bills/qrCode.do?id={qr_code_id}"


def _order_payment_amount_cent(client: ChinaumsPayClient, order: COrder) -> int:
    """Return the payable cent amount for C-order QR payment creation."""
    configured = client._settings.chinaums_order_payment_test_amount_cent
    if configured is not None and configured > 0:
        return configured
    if getattr(order, "deposit_enabled", False) and _money(order.paid_amount) <= 0 and getattr(order, "deposit_amount", None) is not None:
        return _to_cent(order.deposit_amount)
    return _to_cent(order.amount) - _to_cent(order.paid_amount)


def _order_payment_return_url(client: ChinaumsPayClient) -> str:
    """Return the frontend URL students should land on after QR payment."""
    return (client._settings.chinaums_return_url or PUBLIC_FRONTEND_PAYMENT_RETURN_URL).strip() or PUBLIC_FRONTEND_PAYMENT_RETURN_URL


def _is_future_datetime(value: datetime | None) -> bool:
    """Return whether one datetime is still in the future, regardless of tz awareness."""
    if value is None:
        return False
    now = datetime.now(value.tzinfo) if value.tzinfo else datetime.now()
    return value > now


def _assert_success_response(response: dict, *, error_code: str, default_message: str) -> None:
    """Raise an application error when Chinaums returns a business failure."""
    err_code = str(response.get("errCode") or response.get("respCode") or "").strip().upper()
    if err_code and err_code not in {"SUCCESS", "0000", "0", "S0000"}:
        raise AppError(
            error_code,
            response.get("errMsg") or response.get("respDesc") or default_message,
            400,
            details={"response": response},
        )


def _payment_status_from_bill_status(bill_status: str | None, payment_status: str | None) -> str:
    """Map Chinaums bill states to local payment order states."""
    normalized_bill = (bill_status or "").upper()
    normalized_payment = (payment_status or "").upper()
    if normalized_bill == "PAID" or normalized_payment == "TRADE_SUCCESS":
        return "PAID"
    if normalized_bill in {"TRADE_CLOSED", "CLOSED"}:
        return "CLOSED"
    if normalized_bill in {"WAIT_BUYER_PAY", "UNPAID", "WAIT_PAY"}:
        return "WAIT_PAY"
    if normalized_bill in {"REFUNDING"}:
        return "REFUNDING"
    if normalized_bill in {"REFUNDED", "TRADE_REFUND"} or normalized_payment == "REFUND_SUCCESS":
        return "REFUNDED"
    return "WAIT_PAY"


def _serialize_payment_status(
    db: Session,
    *,
    order: COrder,
    payment_order: CPaymentOrder,
    current_user: UnifiedUser,
    bill_status: str | None = None,
    bill_payment: dict | None = None,
) -> dict:
    """Serialize local payment status for frontend polling and sync responses."""
    customer = _order_customer(db, order)
    contract = db.query(CContract).filter(CContract.order_id == order.id, CContract.is_deleted.is_(False)).first()
    return {
        "paymentOrderId": payment_order.id,
        "paymentNo": payment_order.payment_no,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billQRCode": payment_order.bill_qrcode,
        "expireAt": payment_order.expire_at.isoformat() if payment_order.expire_at else None,
        "status": payment_order.status,
        "billStatus": bill_status,
        "billPayment": bill_payment or {},
        "order": serialize_c_order(
            order,
            contract=contract,
            owner_name=current_user.real_name,
            fee_items=order_fee_item_map(db, [order.id]).get(order.id),
            db=db,
        ),
        "customer": None if customer is None else {"id": customer.id, "customerName": customer.customer_name},
    }


def _serialize_advance_payment_status(
    advance: FinanceAppraisalFeeAdvancePayment,
    payment_order: CPaymentOrder,
    *,
    bill_status: str | None = None,
    bill_payment: dict | None = None,
) -> dict:
    """Serialize local payment status for an appraisal advance payment."""
    return {
        "paymentOrderId": payment_order.id,
        "paymentNo": payment_order.payment_no,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billQRCode": payment_order.bill_qrcode,
        "expireAt": payment_order.expire_at.isoformat() if payment_order.expire_at else None,
        "status": payment_order.status,
        "billStatus": bill_status,
        "billPayment": bill_payment or {},
        "advancePayment": {
            "id": advance.id,
            "advancePaymentId": advance.id,
            "advanceNo": advance.advance_no,
            "sourceOrderId": advance.source_order_id,
            "sourceOrderNo": advance.source_order_no,
            "studentId": advance.student_id,
            "studentName": advance.student_name_snapshot,
            "studentPhone": advance.phone_snapshot,
            "amount": _money(advance.amount),
            "paidAmount": _money(advance.paid_amount),
            "paymentStatus": advance.payment_status,
            "payoutStatus": advance.payout_status,
            "paidAt": advance.paid_at.isoformat() if advance.paid_at else None,
        },
    }


def _create_or_update_advance_fund_ledger(
    db: Session,
    advance: FinanceAppraisalFeeAdvancePayment,
    amount: float,
    transaction_no: str | None,
    paid_at: datetime,
    operator_id: int,
) -> FinanceFundLedger:
    """Create or update income ledger for an appraisal advance payment."""
    ledger = None
    if advance.fund_ledger_id:
        ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == advance.fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    if ledger is None:
        ledger = (
            db.query(FinanceFundLedger)
            .filter(
                FinanceFundLedger.source_table == "finance_appraisal_fee_advance_payments",
                FinanceFundLedger.source_id == advance.id,
                FinanceFundLedger.is_deleted.is_(False),
            )
            .first()
        )
    if ledger is None:
        ledger = FinanceFundLedger(
            ledger_no=_generate_biz_no(db, FinanceFundLedger, "ledger_no", "FL"),
            direction="INCOME",
            biz_type="APPRAISAL_ADVANCE",
            source_table="finance_appraisal_fee_advance_payments",
            source_id=advance.id,
            source_no=advance.advance_no,
            created_by=operator_id,
        )
    ledger.amount = amount
    ledger.occurred_at = paid_at
    ledger.counterparty_type = "STUDENT"
    ledger.counterparty_id = advance.student_id
    ledger.counterparty_name = advance.student_name_snapshot
    ledger.student_id = advance.student_id
    ledger.customer_id = advance.customer_id
    ledger.order_id = None
    ledger.pay_method = "CHINAUMS_BILLS_QR"
    ledger.pay_channel = "CHINAUMS"
    ledger.transaction_no = transaction_no
    ledger.match_status = "MATCHED"
    ledger.confirm_status = "CONFIRMED"
    ledger.settled_amount = amount
    ledger.unsettled_amount = 0
    ledger.owner_id = advance.owner_id
    ledger.updated_by = operator_id
    ledger.remark = f"代缴鉴定费入账，单号：{advance.advance_no}"
    db.add(ledger)
    db.flush()
    return ledger


def _create_or_update_order_fund_ledger(
    db: Session,
    order: COrder,
    amount: float,
    transaction_no: str | None,
    paid_at: datetime,
    operator_id: int,
    *,
    pay_method: str,
    biz_type: str = "C_ORDER_PAYMENT",
    source: str | None = None,
    payment_order: CPaymentOrder | None = None,
) -> FinanceFundLedger:
    """Create one income ledger row for one C-end order payment."""
    ledger = None
    if transaction_no:
        ledger = (
            db.query(FinanceFundLedger)
            .filter(
                FinanceFundLedger.source_table == "c_orders",
                FinanceFundLedger.source_id == order.id,
                FinanceFundLedger.transaction_no == transaction_no,
                FinanceFundLedger.is_deleted.is_(False),
            )
            .first()
        )
    if ledger is None:
        ledger = FinanceFundLedger(
            ledger_no=_generate_biz_no(db, FinanceFundLedger, "ledger_no", "FL"),
            direction="INCOME",
            biz_type=biz_type,
            source_table="c_orders",
            source_id=order.id,
            source_no=order.order_no,
            created_by=operator_id,
        )
    receipt_account = _payment_config_receipt_account(db, payment_order) or _receipt_account_for_subject(db, order.payment_business_subject_id)
    ledger.amount = amount
    ledger.occurred_at = paid_at
    ledger.counterparty_type = "CUSTOMER"
    ledger.counterparty_id = order.customer_id
    ledger.counterparty_name = order.customer_name
    ledger.student_id = order.student_id
    ledger.customer_id = order.customer_id
    ledger.order_id = order.id
    ledger.pay_method = pay_method
    ledger.pay_channel = "CHINAUMS" if pay_method == "CHINAUMS_BILLS_QR" else "SIMULATED"
    ledger.transaction_no = transaction_no
    ledger.account_name = receipt_account.account_name if receipt_account else (order.payment_business_subject_name or order.customer_name)
    ledger.account_no_masked = receipt_account.account_no_masked if receipt_account else None
    ledger.raw_payload = {
        "receiptAccountId": receipt_account.id if receipt_account else None,
        "receiptAccountName": receipt_account.account_name if receipt_account else None,
        "businessSubjectId": receipt_account.business_subject_id if receipt_account else order.payment_business_subject_id,
        "businessSubjectName": receipt_account.business_subject_name if receipt_account else order.payment_business_subject_name,
        "fallbackAccountName": order.payment_business_subject_name or order.customer_name,
    }
    ledger.match_status = "MATCHED"
    ledger.confirm_status = "CONFIRMED"
    ledger.settled_amount = amount
    ledger.unsettled_amount = 0
    ledger.owner_id = order.owner_id
    ledger.updated_by = operator_id
    payment_label = "模拟订单收款" if source == "SIMULATED" else "订单收款"
    payment_suffix = f"，交易号：{transaction_no}" if transaction_no else ""
    ledger.remark = f"{payment_label}，订单号：{order.order_no}{payment_suffix}"
    db.add(ledger)
    db.flush()
    return ledger


def _sync_order_payment_fund_ledger(
    db: Session,
    order: COrder,
    *,
    amount: float,
    transaction_no: str | None,
    paid_at: datetime,
    current_user: UnifiedUser | None,
    pay_method: str,
    biz_type: str = "C_ORDER_PAYMENT",
    source: str | None = None,
    payment_order: CPaymentOrder | None = None,
) -> FinanceFundLedger:
    """Create or update the payment fund ledger for one order payment."""
    operator_id = current_user.id if current_user else (order.updated_by or order.created_by or 1)
    ledger = _create_or_update_order_fund_ledger(
        db,
        order,
        amount=amount,
        transaction_no=transaction_no,
        paid_at=paid_at,
        operator_id=operator_id,
        pay_method=pay_method,
        biz_type=biz_type,
        source=source,
        payment_order=payment_order,
    )
    order.fund_ledger_id = ledger.id
    db.add(order)
    db.flush()
    return ledger


def finalize_paid_appraisal_fee_advance_payment(
    db: Session,
    *,
    advance: FinanceAppraisalFeeAdvancePayment,
    amount_cent: int,
    pay_method: str,
    transaction_no: str | None,
    current_user: UnifiedUser | None,
    remark: str | None = None,
    paid_at: datetime | None = None,
    payment_order: CPaymentOrder | None = None,
) -> dict:
    """Finalize a paid appraisal advance payment without touching product order flows."""
    paid_at = paid_at or datetime.now(UTC)
    amount = _from_cent(amount_cent)
    if amount <= 0:
        raise AppError("CHINAUMS-ADVANCE-PAY-AMOUNT-001", "支付金额必须大于0", 400)
    if _to_cent(advance.amount) != amount_cent:
        raise AppError("CHINAUMS-ADVANCE-PAY-AMOUNT-002", "当前仅支持代缴鉴定费全额支付", 400)
    operator_id = current_user.id if current_user else (advance.updated_by or advance.created_by or 1)
    payment_record = None
    if transaction_no:
        payment_record = (
            db.query(CPaymentRecord)
            .filter(
                CPaymentRecord.target_type == APPRAISAL_ADVANCE_TARGET_TYPE,
                CPaymentRecord.target_id == advance.id,
                CPaymentRecord.transaction_no == transaction_no,
                CPaymentRecord.is_deleted.is_(False),
            )
            .first()
        )
    if payment_record is None:
        payment_record = CPaymentRecord(
            payment_no=_generate_biz_no(db, CPaymentRecord, "payment_no", "CP"),
            order_id=None,
            target_type=APPRAISAL_ADVANCE_TARGET_TYPE,
            target_id=advance.id,
            target_no=advance.advance_no,
            customer_id=advance.customer_id,
            owner_id=advance.owner_id,
            amount=amount,
            pay_method=pay_method,
            transaction_no=transaction_no,
            paid_at=paid_at.isoformat(),
            status="PAID",
            created_by=operator_id,
            updated_by=operator_id,
            remark=remark,
        )
        db.add(payment_record)
        db.flush()
    ledger = _create_or_update_advance_fund_ledger(db, advance, amount, transaction_no, paid_at, operator_id)
    advance.paid_amount = amount
    advance.payment_status = "PAID"
    advance.payout_status = "PENDING_PAYOUT"
    advance.payment_record_id = payment_record.id
    advance.fund_ledger_id = ledger.id
    advance.paid_at = paid_at
    advance.updated_by = operator_id
    if payment_order is not None:
        payment_order.status = "PAID"
        payment_order.paid_at = paid_at
        payment_order.pay_seq_id = transaction_no
        payment_order.updated_by = operator_id
        advance.payment_order_id = payment_order.id
        db.add(payment_order)
    db.add(advance)
    db.commit()
    db.refresh(advance)
    return {
        "advancePayment": {
            "id": advance.id,
            "advancePaymentId": advance.id,
            "advanceNo": advance.advance_no,
            "sourceOrderId": advance.source_order_id,
            "sourceOrderNo": advance.source_order_no,
            "studentId": advance.student_id,
            "customerId": advance.customer_id,
            "studentName": advance.student_name_snapshot,
            "studentPhone": advance.phone_snapshot,
            "amount": _money(advance.amount),
            "paidAmount": _money(advance.paid_amount),
            "paymentStatus": advance.payment_status,
            "payoutStatus": advance.payout_status,
            "paidAt": advance.paid_at.isoformat() if advance.paid_at else None,
        },
        "paymentRecordId": payment_record.id,
        "fundLedgerId": ledger.id,
    }


def finalize_paid_order(
    db: Session,
    *,
    order: COrder,
    amount_cent: int,
    pay_method: str,
    transaction_no: str | None,
    current_user: UnifiedUser | None,
    remark: str | None = None,
    paid_at: datetime | None = None,
    payment_order: CPaymentOrder | None = None,
    source: str | None = None,
) -> dict:
    """Finalize one paid order and reuse the same downstream flow for all payment sources."""
    paid_at = paid_at or datetime.now(UTC)
    amount = _from_cent(amount_cent)
    if amount <= 0:
        raise AppError("CHINAUMS-PAY-AMOUNT-001", "支付金额必须大于0", 400)
    if amount > _money(order.amount):
        raise AppError("CHINAUMS-PAY-AMOUNT-002", "支付金额不能超过订单金额", 400)
    previous_paid_amount = _money(order.paid_amount)
    remaining_amount = _money(order.amount) - previous_paid_amount
    if amount > remaining_amount:
        raise AppError("CHINAUMS-PAY-AMOUNT-003", "支付金额不能超过订单剩余应付金额", 400)

    before_snapshot = order_status_snapshot(order)
    previous_payment_status = order.payment_status
    contract = db.query(CContract).filter(CContract.order_id == order.id, CContract.is_deleted.is_(False)).first()
    payment_record = None
    if transaction_no:
        payment_record = (
            db.query(CPaymentRecord)
            .filter(
                CPaymentRecord.order_id == order.id,
                CPaymentRecord.transaction_no == transaction_no,
                CPaymentRecord.is_deleted.is_(False),
            )
            .first()
        )
    if payment_record is None:
        payment_record = CPaymentRecord(
            payment_no=_generate_biz_no(db, CPaymentRecord, "payment_no", "CP"),
            order_id=order.id,
            target_type="C_ORDER",
            target_id=order.id,
            target_no=order.order_no,
            customer_id=order.customer_id,
            contract_id=contract.id if contract else None,
            owner_id=order.owner_id,
            amount=amount,
            pay_method=pay_method,
            transaction_no=transaction_no,
            paid_at=paid_at.isoformat(),
            status="PAID",
            created_by=current_user.id if current_user else (order.created_by or 1),
            updated_by=current_user.id if current_user else (order.updated_by or 1),
            remark=remark,
        )
        db.add(payment_record)
        db.flush()

    order.paid_amount = _money(order.paid_amount) + amount
    order.unpaid_amount = max(_money(order.amount) - _money(order.paid_amount), 0)
    order.paid_at = paid_at.isoformat()
    order.payment_status = "PAID" if order.unpaid_amount <= 0 else "PARTIAL"
    order.status = "PAID" if order.payment_status == "PAID" else "PARTIAL_PAID"
    sync_c_order_low_price_effect_status(db, order)
    order.updated_by = current_user.id if current_user else (order.updated_by or order.created_by or 1)
    if order.product_id and not order.certificate_id:
        product = db.query(CourseProduct).filter(CourseProduct.id == order.product_id).first()
        if product is not None:
            order.certificate_id = product.certificate_id
            order.certificate_name = db.query(Certificate.certificate_name).filter(Certificate.id == product.certificate_id).scalar()

    student = None
    if order.payment_status == "PAID":
        student = ensure_c_order_effective_side_effects(db, order, current_user, source=source or "PAYMENT_PAID")
        from app.services.order_question_entitlements import create_order_question_entitlement_snapshots

        create_order_question_entitlement_snapshots(db, order, current_user)
    if payment_order is not None:
        payment_order.status = "PAID"
        payment_order.paid_at = paid_at
        payment_order.pay_seq_id = transaction_no
        payment_order.updated_by = current_user.id if current_user else (payment_order.updated_by or 1)
        if payment_order.business_subject_id is not None:
            order.payment_business_subject_id = payment_order.business_subject_id
            order.payment_business_subject_name = payment_order.business_subject_name
            order.payment_business_subject_snapshot = payment_order.business_subject_snapshot
    if order.payment_status in {"PAID", "PARTIAL"}:
        from app.services.finance import sync_order_receivable_after_payment

        sync_order_receivable_after_payment(db, order, current_user)
    ledger_biz_type = "C_ORDER_PAYMENT_DEPOSIT" if getattr(order, "deposit_enabled", False) and previous_paid_amount <= 0 else "C_ORDER_PAYMENT_TAIL" if getattr(order, "deposit_enabled", False) and previous_paid_amount > 0 else "C_ORDER_PAYMENT"
    ledger = _sync_order_payment_fund_ledger(
        db,
        order,
        amount=amount,
        transaction_no=transaction_no,
        paid_at=paid_at,
        current_user=current_user,
        pay_method=pay_method,
        biz_type=ledger_biz_type,
        source=source,
        payment_order=payment_order,
    )
    if order.payment_status == "PAID":
        sync_order_fee_item_payments(db, order)
        from app.services.c_order_product_changes import create_order_deal_performance
        create_order_deal_performance(db, order, current_user)
        if previous_payment_status != "PAID":
            record_c_order_event(
                db,
                order,
                event_type="PAYMENT_SUCCESS",
                title="支付成功",
                content=f"订单支付成功，金额：¥{float(amount):.2f}",
                before=before_snapshot,
                operator=current_user,
                source=source or "PAYMENT_CALLBACK",
                source_table="c_payment_records",
                source_id=payment_record.id if payment_record else None,
                source_no=payment_record.payment_no if payment_record else None,
                occurred_at=paid_at,
            )

    db.add(order)
    db.commit()
    db.refresh(order)
    if order.payment_status == "PAID":
        from app.services.feishu_deal_success import TRIGGER_ONLINE_PAYMENT_PAID, notify_c_order_deal_success

        try:
            notify_c_order_deal_success(db, order, trigger_scene=TRIGGER_ONLINE_PAYMENT_PAID, operator=current_user)
            db.commit()
        except Exception:
            db.rollback()
    if student is not None:
        from app.services.hanlian_academy_sync import sync_paid_order_to_hanlian_academy

        sync_paid_order_to_hanlian_academy(db, order, student, current_user)
    customer = _order_customer(db, order)
    return {
        "order": serialize_c_order(
            order,
            contract=contract,
            owner_name=current_user.real_name if current_user else None,
            fee_items=order_fee_item_map(db, [order.id]).get(order.id),
            db=db,
        ),
        "studentId": student.id if student is not None else order.student_id,
        "paymentId": payment_record.id,
        "paymentRecord": serialize_c_payment_record(payment_record, order, customer, current_user.real_name if current_user else None),
    }


def create_chinaums_payment_qrcode(db: Session, payload: ChinaumsBillQrCodeCreateRequest, current_user: UnifiedUser) -> dict:
    """Create or reuse one Chinaums QR payment order for a C-end order."""
    if payload.order_id is None:
        raise AppError("CHINAUMS-PAY-PARAM-001", "订单ID不能为空", 400)
    order = _get_c_order_or_404(db, payload.order_id)
    _assert_payment_order_access(db, current_user, order)
    if order.payment_status == "FREE_SERVICE":
        raise AppError("CHINAUMS-PAY-003", "免费服务订单无需生成支付码", 409)
    if order.payment_status == "PAID":
        raise AppError("CHINAUMS-PAY-001", "订单已支付，无需重复生成支付码", 409)
    if order.payment_status == "CANCELLED" or order.status in {"CANCELLED", "CANCELED"}:
        raise AppError("CHINAUMS-PAY-008", "已取消订单不能重新生成支付码", 409)

    subject_id = _order_payment_subject_id(db, order, payload.business_subject_id)
    payment_config = _payment_config_for_required_subject(db, subject_id, missing_message="订单未找到支付主体，无法生成支付码")
    _assert_payment_config_receipt_account_configured(db, payment_config)
    payment_subject = _active_subject_for_payment_config(db, payment_config)
    payment_config_snapshot = _payment_config_snapshot(payment_config)
    client = _chinaums_client_from_snapshot(payment_config_snapshot)
    desired_amount_cent = payload.amount_cent or _order_payment_amount_cent(client, order)
    remaining_cent = _to_cent(order.amount) - _to_cent(order.paid_amount)
    if desired_amount_cent <= 0:
        raise AppError("CHINAUMS-PAY-AMOUNT-004", "支付金额必须大于0", 400)
    if desired_amount_cent > remaining_cent:
        raise AppError("CHINAUMS-PAY-AMOUNT-005", "支付金额不能超过订单剩余应付金额", 400)
    desired_return_url = _order_payment_return_url(client)
    active = _active_payment_order(db, order.id)
    payment_config_id = payment_config.id if payment_config else None
    if _can_reuse_order_payment_qrcode(
        active,
        amount_cent=desired_amount_cent,
        payment_config_id=payment_config_id,
        return_url=desired_return_url,
    ):
        return _serialize_order_payment_qrcode(active)

    _lock_biz_no_sequence(db, CPaymentOrder, "payment_no", "PO")
    active = _active_payment_order(db, order.id)
    if _can_reuse_order_payment_qrcode(
        active,
        amount_cent=desired_amount_cent,
        payment_config_id=payment_config_id,
        return_url=desired_return_url,
    ):
        return _serialize_order_payment_qrcode(active)

    china_now = _china_now()
    bill_date = china_now.strftime("%Y-%m-%d")
    payment_order = CPaymentOrder(
        payment_no=_generate_biz_no(db, CPaymentOrder, "payment_no", "PO"),
        order_id=order.id,
        target_type="C_ORDER",
        target_id=order.id,
        target_no=order.order_no,
        business_subject_id=payment_subject.id,
        business_subject_name=payment_subject.subject_name,
        business_subject_snapshot=_business_subject_snapshot(payment_subject),
        payment_config_id=payment_config_id,
        payment_config_snapshot=payment_config_snapshot,
        provider="CHINAUMS",
        channel="BILLS_QR",
        bill_no=_bill_no(client),
        bill_date=bill_date,
        qr_code_id=_qr_code_id(client),
        amount_cent=desired_amount_cent,
        status="INIT",
        expire_at=datetime.now(UTC) + timedelta(minutes=payload.expire_minutes),
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    order.payment_business_subject_id = payment_subject.id
    order.payment_business_subject_name = payment_subject.subject_name
    order.payment_business_subject_snapshot = _business_subject_snapshot(payment_subject)
    request_payload = {
        "requestTimestamp": china_now.strftime("%Y-%m-%d %H:%M:%S"),
        "mid": client._settings.chinaums_mid,
        "tid": client._settings.chinaums_tid,
        "instMid": client._settings.chinaums_inst_mid,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billDesc": order.order_no,
        "totalAmount": payment_order.amount_cent,
        "qrCodeId": payment_order.qr_code_id,
        "expireTime": (china_now + timedelta(minutes=payload.expire_minutes)).strftime("%Y-%m-%d %H:%M:%S"),
    }
    if client._settings.chinaums_notify_url:
        request_payload["notifyUrl"] = client._settings.chinaums_notify_url
    request_payload["returnUrl"] = desired_return_url
    response = client.post("/v1/netpay/bills/get-qrcode", request_payload)
    _assert_success_response(response, error_code="CHINAUMS-PAY-QRCODE-001", default_message="银联商务二维码生成失败")
    bill_qrcode = response.get("billQRCode") or response.get("billQrcode") or response.get("qrCodeUrl")
    if not bill_qrcode:
        bill_qrcode = _bill_qrcode_url(client, payment_order.qr_code_id)
    if not bill_qrcode:
        raise AppError(
            "CHINAUMS-PAY-QRCODE-002",
            "银联商务未返回二维码地址",
            502,
            details={"response": response},
        )
    payment_order.request_payload = request_payload
    payment_order.response_payload = response
    payment_order.bill_qrcode = bill_qrcode
    payment_order.status = "QR_CREATED"
    payment_order.updated_by = current_user.id
    db.add(order)
    db.add(payment_order)
    db.commit()
    db.refresh(payment_order)
    db.refresh(order)
    set_audit_target("c_payment_order", payment_order.id, payment_order.payment_no)
    set_audit_content(f"为订单【{order.order_no}】生成银联支付码")
    set_audit_diff({"orderNo": order.order_no, "paymentNo": payment_order.payment_no, "billNo": payment_order.bill_no, "amountCent": payment_order.amount_cent})
    return _serialize_order_payment_qrcode(payment_order)


def check_chinaums_payment_qrcode_support(db: Session, payload: ChinaumsBillQrCodeCreateRequest, current_user: UnifiedUser) -> dict:
    """Check whether one C-end order can create a Chinaums QR payment order."""
    if payload.order_id is None:
        raise AppError("CHINAUMS-PAY-PARAM-001", "订单ID不能为空", 400)
    order = _get_c_order_or_404(db, payload.order_id)
    _assert_payment_order_access(db, current_user, order)
    if order.payment_status == "FREE_SERVICE":
        raise AppError("CHINAUMS-PAY-003", "免费服务订单无需生成支付码", 409)
    if order.payment_status == "PAID":
        raise AppError("CHINAUMS-PAY-001", "订单已支付，无需重复生成支付码", 409)
    if order.payment_status == "CANCELLED" or order.status in {"CANCELLED", "CANCELED"}:
        raise AppError("CHINAUMS-PAY-008", "已取消订单不能重新生成支付码", 409)
    subject_id = _order_payment_subject_id(db, order, payload.business_subject_id)
    payment_config = _payment_config_for_required_subject(db, subject_id, missing_message="订单未找到支付主体，无法生成支付码")
    _assert_payment_config_receipt_account_configured(db, payment_config)
    payment_subject = _active_subject_for_payment_config(db, payment_config)
    return {
        "supported": True,
        "businessSubjectId": payment_subject.id,
        "businessSubjectName": payment_subject.subject_name,
        "paymentConfigId": payment_config.id,
    }


def refresh_chinaums_payment_qrcode(db: Session, payload: ChinaumsBillQrCodeCreateRequest, current_user: UnifiedUser) -> dict:
    """Force recreate one Chinaums QR payment order for a C-end order."""
    if payload.order_id is None:
        raise AppError("CHINAUMS-PAY-PARAM-001", "订单ID不能为空", 400)
    order = _get_c_order_or_404(db, payload.order_id)
    _assert_payment_order_access(db, current_user, order)
    if order.payment_status == "FREE_SERVICE":
        raise AppError("CHINAUMS-PAY-003", "免费服务订单无需生成支付码", 409)
    if order.payment_status == "PAID":
        raise AppError("CHINAUMS-PAY-001", "订单已支付，无需重复生成支付码", 409)
    if order.payment_status == "CANCELLED" or order.status in {"CANCELLED", "CANCELED"}:
        raise AppError("CHINAUMS-PAY-008", "已取消订单不能重新生成支付码", 409)

    subject_id = _order_payment_subject_id(db, order, payload.business_subject_id)
    payment_config = _payment_config_for_required_subject(db, subject_id, missing_message="订单未找到支付主体，无法生成支付码")
    _assert_payment_config_receipt_account_configured(db, payment_config)
    payment_subject = _active_subject_for_payment_config(db, payment_config)
    payment_config_snapshot = _payment_config_snapshot(payment_config)
    client = _chinaums_client_from_snapshot(payment_config_snapshot)
    desired_amount_cent = payload.amount_cent or _order_payment_amount_cent(client, order)
    remaining_cent = _to_cent(order.amount) - _to_cent(order.paid_amount)
    if desired_amount_cent <= 0:
        raise AppError("CHINAUMS-PAY-AMOUNT-004", "支付金额必须大于0", 400)
    if desired_amount_cent > remaining_cent:
        raise AppError("CHINAUMS-PAY-AMOUNT-005", "支付金额不能超过订单剩余应付金额", 400)
    desired_return_url = _order_payment_return_url(client)
    active = _active_payment_order(db, order.id)

    _lock_biz_no_sequence(db, CPaymentOrder, "payment_no", "PO")
    china_now = _china_now()
    bill_date = china_now.strftime("%Y-%m-%d")
    payment_order = CPaymentOrder(
        payment_no=_generate_biz_no(db, CPaymentOrder, "payment_no", "PO"),
        order_id=order.id,
        target_type="C_ORDER",
        target_id=order.id,
        target_no=order.order_no,
        business_subject_id=payment_subject.id,
        business_subject_name=payment_subject.subject_name,
        business_subject_snapshot=_business_subject_snapshot(payment_subject),
        payment_config_id=payment_config.id,
        payment_config_snapshot=payment_config_snapshot,
        provider="CHINAUMS",
        channel="BILLS_QR",
        bill_no=_bill_no(client),
        bill_date=bill_date,
        qr_code_id=_qr_code_id(client),
        amount_cent=desired_amount_cent,
        status="INIT",
        expire_at=datetime.now(UTC) + timedelta(minutes=payload.expire_minutes),
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    order.payment_business_subject_id = payment_subject.id
    order.payment_business_subject_name = payment_subject.subject_name
    order.payment_business_subject_snapshot = _business_subject_snapshot(payment_subject)
    request_payload = {
        "requestTimestamp": china_now.strftime("%Y-%m-%d %H:%M:%S"),
        "mid": client._settings.chinaums_mid,
        "tid": client._settings.chinaums_tid,
        "instMid": client._settings.chinaums_inst_mid,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billDesc": order.order_no,
        "totalAmount": payment_order.amount_cent,
        "qrCodeId": payment_order.qr_code_id,
        "expireTime": (china_now + timedelta(minutes=payload.expire_minutes)).strftime("%Y-%m-%d %H:%M:%S"),
    }
    if client._settings.chinaums_notify_url:
        request_payload["notifyUrl"] = client._settings.chinaums_notify_url
    request_payload["returnUrl"] = desired_return_url
    response = client.post("/v1/netpay/bills/get-qrcode", request_payload)
    _assert_success_response(response, error_code="CHINAUMS-PAY-QRCODE-001", default_message="银联商务二维码生成失败")
    bill_qrcode = response.get("billQRCode") or response.get("billQrcode") or response.get("qrCodeUrl")
    if not bill_qrcode:
        bill_qrcode = _bill_qrcode_url(client, payment_order.qr_code_id)
    if not bill_qrcode:
        raise AppError(
            "CHINAUMS-PAY-QRCODE-002",
            "银联商务未返回二维码地址",
            502,
            details={"response": response},
        )
    payment_order.request_payload = request_payload
    payment_order.response_payload = response
    payment_order.bill_qrcode = bill_qrcode
    payment_order.status = "QR_CREATED"
    payment_order.updated_by = current_user.id
    if active is not None:
        _close_order_payment_order(db, active, operator_id=current_user.id)
    db.add(order)
    db.add(payment_order)
    db.commit()
    db.refresh(payment_order)
    db.refresh(order)
    set_audit_target("c_payment_order", payment_order.id, payment_order.payment_no)
    set_audit_content(f"为订单【{order.order_no}】刷新银联支付码")
    set_audit_diff(
        {
            "orderNo": order.order_no,
            "paymentNo": payment_order.payment_no,
            "billNo": payment_order.bill_no,
            "amountCent": payment_order.amount_cent,
            "refreshedPaymentOrderId": active.id if active else None,
        }
    )
    return _serialize_order_payment_qrcode(payment_order)


def create_batch_chinaums_payment_qrcode(db: Session, payload: ChinaumsBatchBillQrCodeCreateRequest, current_user: UnifiedUser) -> dict:
    """Create one Chinaums QR payment order for multiple partial C-end orders."""
    order_ids = list(dict.fromkeys(int(order_id) for order_id in payload.order_ids))
    orders = db.query(COrder).filter(COrder.id.in_(order_ids), COrder.is_deleted.is_(False)).all()
    order_map = {order.id: order for order in orders}
    missing_ids = [order_id for order_id in order_ids if order_id not in order_map]
    if missing_ids:
        raise AppError("CHINAUMS-BATCH-PAY-ORDER-404", f"订单不存在：{missing_ids[:5]}", 404)
    batch_items = []
    subject_ids = set()
    for order_id in order_ids:
        order = order_map[order_id]
        _assert_payment_order_access(db, current_user, order)
        if order.payment_status == "FREE_SERVICE" or order.payment_status == "PAID" or order.status in {"CANCELLED", "CANCELED"}:
            raise AppError("CHINAUMS-BATCH-PAY-ORDER-STATUS-001", f"订单【{order.order_no}】不可生成批量支付单", 400)
        remaining_cent = _to_cent(order.amount) - _to_cent(order.paid_amount)
        if remaining_cent <= 0:
            raise AppError("CHINAUMS-BATCH-PAY-AMOUNT-001", f"订单【{order.order_no}】暂无待支付尾款", 400)
        subject_id = _order_payment_subject_id(db, order, payload.business_subject_id)
        if subject_id:
            subject_ids.add(subject_id)
        batch_items.append({"orderId": order.id, "orderNo": order.order_no, "amountCent": remaining_cent})
    if len(subject_ids) > 1:
        raise AppError("CHINAUMS-BATCH-PAY-SUBJECT-001", "请选择支付主体一致的订单生成同一支付单", 400)
    subject_id = next(iter(subject_ids), payload.business_subject_id)
    payment_config = _payment_config_for_required_subject(db, subject_id, missing_message="所选订单未找到支付主体，无法生成批量支付码")
    _assert_payment_config_receipt_account_configured(db, payment_config)
    payment_subject = _active_subject_for_payment_config(db, payment_config)
    payment_config_snapshot = _payment_config_snapshot(payment_config)
    client = _chinaums_client_from_snapshot(payment_config_snapshot)
    amount_cent = sum(item["amountCent"] for item in batch_items)
    china_now = _china_now()
    bill_date = china_now.strftime("%Y-%m-%d")
    payment_order = CPaymentOrder(
        payment_no=_generate_biz_no(db, CPaymentOrder, "payment_no", "PO"),
        order_id=None,
        target_type=C_ORDER_BATCH_TARGET_TYPE,
        target_id=None,
        target_no=f"批量订单{len(batch_items)}笔",
        business_subject_id=payment_subject.id,
        business_subject_name=payment_subject.subject_name,
        business_subject_snapshot=_business_subject_snapshot(payment_subject),
        payment_config_id=payment_config.id,
        payment_config_snapshot=payment_config_snapshot,
        provider="CHINAUMS",
        channel="BILLS_QR",
        bill_no=_bill_no(client),
        bill_date=bill_date,
        qr_code_id=_qr_code_id(client),
        amount_cent=amount_cent,
        status="INIT",
        expire_at=datetime.now(UTC) + timedelta(minutes=payload.expire_minutes),
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    request_payload = {
        "requestTimestamp": china_now.strftime("%Y-%m-%d %H:%M:%S"),
        "mid": client._settings.chinaums_mid,
        "tid": client._settings.chinaums_tid,
        "instMid": client._settings.chinaums_inst_mid,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billDesc": payment_order.payment_no,
        "totalAmount": amount_cent,
        "qrCodeId": payment_order.qr_code_id,
        "expireTime": (china_now + timedelta(minutes=payload.expire_minutes)).strftime("%Y-%m-%d %H:%M:%S"),
    }
    if client._settings.chinaums_notify_url:
        request_payload["notifyUrl"] = client._settings.chinaums_notify_url
    request_payload["returnUrl"] = _order_payment_return_url(client)
    response = client.post("/v1/netpay/bills/get-qrcode", request_payload)
    _assert_success_response(response, error_code="CHINAUMS-BATCH-PAY-QRCODE-001", default_message="银联商务二维码生成失败")
    bill_qrcode = response.get("billQRCode") or response.get("billQrcode") or response.get("qrCodeUrl") or _bill_qrcode_url(client, payment_order.qr_code_id)
    if not bill_qrcode:
        raise AppError("CHINAUMS-BATCH-PAY-QRCODE-002", "银联商务未返回二维码地址", 502, details={"response": response})
    payment_order.request_payload = {**request_payload, "batchOrders": batch_items}
    payment_order.response_payload = response
    payment_order.bill_qrcode = bill_qrcode
    payment_order.status = "QR_CREATED"
    for order in orders:
        order.payment_business_subject_id = payment_subject.id
        order.payment_business_subject_name = payment_subject.subject_name
        order.payment_business_subject_snapshot = _business_subject_snapshot(payment_subject)
        db.add(order)
    db.add(payment_order)
    db.commit()
    db.refresh(payment_order)
    set_audit_target("c_payment_order", payment_order.id, payment_order.payment_no)
    set_audit_content(f"批量生成银联支付码，订单 {len(batch_items)} 笔，金额 {amount_cent / 100:.2f} 元")
    set_audit_diff({"paymentNo": payment_order.payment_no, "billNo": payment_order.bill_no, "amountCent": amount_cent, "orderNos": [item["orderNo"] for item in batch_items]})
    return {
        "paymentOrderId": payment_order.id,
        "paymentNo": payment_order.payment_no,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billQRCode": payment_order.bill_qrcode,
        "expireAt": payment_order.expire_at.isoformat() if payment_order.expire_at else None,
        "status": payment_order.status,
        "amountCent": payment_order.amount_cent,
        "orders": [serialize_c_order(order_map[item["orderId"]], db=db) for item in batch_items],
    }


def create_appraisal_fee_advance_payment_qrcode(db: Session, advance_payment_id: int, payload: ChinaumsBillQrCodeCreateRequest, current_user: UnifiedUser) -> dict:
    """Create or reuse one Chinaums QR payment order for an appraisal advance payment."""
    from app.services.finance import assert_appraisal_fee_advance_access, get_appraisal_fee_advance_payment_or_404

    advance = get_appraisal_fee_advance_payment_or_404(db, advance_payment_id)
    assert_appraisal_fee_advance_access(db, current_user, advance)
    if advance.payment_status == "PAID":
        raise AppError("CHINAUMS-ADVANCE-PAY-001", "代缴鉴定费已支付，无需重复生成支付码", 409)
    if advance.source_order_id is None:
        raise AppError("CHINAUMS-ADVANCE-PAY-ORDER-404", "代缴鉴定费单据缺少原订单信息，无法生成支付码", 400)
    active = _active_target_payment_order(db, APPRAISAL_ADVANCE_TARGET_TYPE, advance.id)
    if active and active.expire_at and active.expire_at > datetime.now(UTC) and active.bill_qrcode:
        return {
            "paymentOrderId": active.id,
            "paymentNo": active.payment_no,
            "billNo": active.bill_no,
            "billDate": active.bill_date,
            "billQRCode": active.bill_qrcode,
            "expireAt": active.expire_at.isoformat() if active.expire_at else None,
            "status": active.status,
        }
    source_order = _get_c_order_or_404(db, advance.source_order_id)
    _, payment_config = _advance_payment_config_for_source_order(db, source_order)
    payment_config_snapshot = _payment_config_snapshot(payment_config)
    client = _chinaums_client_from_snapshot(payment_config_snapshot)
    china_now = _china_now()
    bill_date = china_now.strftime("%Y-%m-%d")
    payment_order = CPaymentOrder(
        payment_no=_generate_biz_no(db, CPaymentOrder, "payment_no", "PO"),
        order_id=None,
        target_type=APPRAISAL_ADVANCE_TARGET_TYPE,
        target_id=advance.id,
        target_no=advance.advance_no,
        business_subject_id=payment_config.business_subject_id,
        business_subject_name=(
            db.query(SystemInvoiceSubject.subject_name)
            .filter(SystemInvoiceSubject.id == payment_config.business_subject_id, SystemInvoiceSubject.is_deleted.is_(False))
            .scalar()
        ),
        business_subject_snapshot=_business_subject_snapshot(
            db.query(SystemInvoiceSubject)
            .filter(SystemInvoiceSubject.id == payment_config.business_subject_id, SystemInvoiceSubject.is_deleted.is_(False))
            .first()
        ),
        payment_config_id=payment_config.id,
        payment_config_snapshot=payment_config_snapshot,
        provider="CHINAUMS",
        channel="BILLS_QR",
        bill_no=_bill_no(client),
        bill_date=bill_date,
        qr_code_id=_qr_code_id(client),
        amount_cent=_to_cent(advance.amount) - _to_cent(advance.paid_amount),
        status="INIT",
        expire_at=datetime.now(UTC) + timedelta(minutes=payload.expire_minutes),
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    request_payload = {
        "requestTimestamp": china_now.strftime("%Y-%m-%d %H:%M:%S"),
        "mid": client._settings.chinaums_mid,
        "tid": client._settings.chinaums_tid,
        "instMid": client._settings.chinaums_inst_mid,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billDesc": advance.advance_no,
        "totalAmount": payment_order.amount_cent,
        "qrCodeId": payment_order.qr_code_id,
        "expireTime": (china_now + timedelta(minutes=payload.expire_minutes)).strftime("%Y-%m-%d %H:%M:%S"),
    }
    if client._settings.chinaums_notify_url:
        request_payload["notifyUrl"] = client._settings.chinaums_notify_url
    if client._settings.chinaums_return_url:
        request_payload["returnUrl"] = client._settings.chinaums_return_url
    response = client.post("/v1/netpay/bills/get-qrcode", request_payload)
    _assert_success_response(response, error_code="CHINAUMS-ADVANCE-PAY-QRCODE-001", default_message="银联商务二维码生成失败")
    payment_order.bill_qrcode = response.get("billQRCode") or response.get("billQrcode") or response.get("qrCodeUrl") or _bill_qrcode_url(client, payment_order.qr_code_id)
    payment_order.request_payload = request_payload
    payment_order.response_payload = response
    payment_order.status = "QR_CREATED"
    advance.payment_status = "PAYING"
    advance.updated_by = current_user.id
    db.add_all([payment_order, advance])
    db.flush()
    advance.payment_order_id = payment_order.id
    db.add(advance)
    db.commit()
    db.refresh(payment_order)
    set_audit_target("c_payment_order", payment_order.id, payment_order.payment_no)
    set_audit_content(f"为代缴鉴定费单据【{advance.advance_no}】生成银联支付码")
    set_audit_diff({"advanceNo": advance.advance_no, "paymentNo": payment_order.payment_no, "billNo": payment_order.bill_no, "amountCent": payment_order.amount_cent})
    return {
        "paymentOrderId": payment_order.id,
        "paymentNo": payment_order.payment_no,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "billQRCode": payment_order.bill_qrcode,
        "expireAt": payment_order.expire_at.isoformat() if payment_order.expire_at else None,
        "status": payment_order.status,
    }


def get_chinaums_payment_status(db: Session, payload: ChinaumsPaymentSyncRequest, current_user: UnifiedUser) -> dict:
    """Return local payment status without calling Chinaums."""
    if payload.order_id is None:
        raise AppError("CHINAUMS-PAY-PARAM-002", "订单ID不能为空", 400)
    order = _get_c_order_or_404(db, payload.order_id)
    _assert_payment_order_access(db, current_user, order)
    if order.payment_status == "CANCELLED" or order.status in {"CANCELLED", "CANCELED"}:
        raise AppError("CHINAUMS-PAY-009", "已取消订单不能同步支付状态", 409)
    payment_order = _active_payment_order(db, order.id) or _latest_payment_order(db, order.id)
    if payment_order is None:
        raise AppError("CHINAUMS-PAY-ORDER-404", "该订单尚未生成支付单", 404)
    return _serialize_payment_status(db, order=order, payment_order=payment_order, current_user=current_user)


def get_appraisal_fee_advance_payment_status(db: Session, advance_payment_id: int, current_user: UnifiedUser) -> dict:
    """Return local payment status for an appraisal advance payment."""
    from app.services.finance import assert_appraisal_fee_advance_access, get_appraisal_fee_advance_payment_or_404

    advance = get_appraisal_fee_advance_payment_or_404(db, advance_payment_id)
    assert_appraisal_fee_advance_access(db, current_user, advance)
    payment_order = _active_target_payment_order(db, APPRAISAL_ADVANCE_TARGET_TYPE, advance.id) or _latest_target_payment_order(db, APPRAISAL_ADVANCE_TARGET_TYPE, advance.id)
    if payment_order is None:
        raise AppError("CHINAUMS-ADVANCE-PAY-ORDER-404", "该代缴单据尚未生成支付单", 404)
    return _serialize_advance_payment_status(advance, payment_order)


def sync_chinaums_payment_status(db: Session, payload: ChinaumsPaymentSyncRequest, current_user: UnifiedUser) -> dict:
    """Synchronize one order payment status by calling Chinaums bill query."""
    if payload.order_id is None:
        raise AppError("CHINAUMS-PAY-PARAM-002", "订单ID不能为空", 400)
    order = _get_c_order_or_404(db, payload.order_id)
    _assert_payment_order_access(db, current_user, order)
    payment_order = _active_payment_order(db, order.id) or _latest_payment_order(db, order.id)
    if payment_order is None:
        raise AppError("CHINAUMS-PAY-ORDER-404", "该订单尚未生成支付单", 404)

    client = _chinaums_client_from_snapshot(_payment_config_snapshot_for_order(db, payment_order))
    china_now = _china_now()
    query_payload = {
        "requestTimestamp": china_now.strftime("%Y-%m-%d %H:%M:%S"),
        "mid": client._settings.chinaums_mid,
        "tid": client._settings.chinaums_tid,
        "instMid": client._settings.chinaums_inst_mid,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
    }
    response = client.post("/v1/netpay/bills/query", query_payload)
    _assert_success_response(response, error_code="CHINAUMS-PAY-QUERY-001", default_message="银联商务查单失败")
    bill_status = response.get("billStatus")
    bill_payment = _coerce_mapping(response.get("billPayment"))
    payment_status = _payment_status_from_bill_status(bill_status, bill_payment.get("status"))
    payment_order.response_payload = response
    payment_order.status = payment_status
    payment_order.seq_id = response.get("seqId") or payment_order.seq_id
    payment_order.notify_id = response.get("notifyId") or payment_order.notify_id
    payment_order.pay_seq_id = bill_payment.get("paySeqId") or payment_order.pay_seq_id
    payment_order.target_order_id = bill_payment.get("targetOrderId") or payment_order.target_order_id
    payment_order.target_sys = bill_payment.get("targetSys") or payment_order.target_sys
    if payment_status == "PAID" and order.payment_status != "PAID":
        finalize_paid_order(
            db,
            order=order,
            amount_cent=int(bill_payment.get("totalAmount") or payment_order.amount_cent),
            pay_method="CHINAUMS_BILLS_QR",
            transaction_no=bill_payment.get("paySeqId") or payment_order.bill_no,
            current_user=current_user,
            remark=payload.remark,
            paid_at=datetime.now(UTC),
            payment_order=payment_order,
        )
    else:
        db.add(payment_order)
        db.commit()
    set_audit_target("c_payment_order", payment_order.id, payment_order.payment_no)
    set_audit_content(f"同步订单【{order.order_no}】银联支付状态")
    set_audit_diff({"orderNo": order.order_no, "paymentNo": payment_order.payment_no, "billNo": payment_order.bill_no, "status": payment_order.status})
    return _serialize_payment_status(db, order=order, payment_order=payment_order, current_user=current_user, bill_status=bill_status, bill_payment=bill_payment)


def sync_appraisal_fee_advance_payment_status(db: Session, advance_payment_id: int, payload: ChinaumsPaymentSyncRequest, current_user: UnifiedUser) -> dict:
    """Synchronize one appraisal advance payment status by querying Chinaums."""
    from app.services.finance import assert_appraisal_fee_advance_access, get_appraisal_fee_advance_payment_or_404

    advance = get_appraisal_fee_advance_payment_or_404(db, advance_payment_id)
    assert_appraisal_fee_advance_access(db, current_user, advance)
    payment_order = _active_target_payment_order(db, APPRAISAL_ADVANCE_TARGET_TYPE, advance.id) or _latest_target_payment_order(db, APPRAISAL_ADVANCE_TARGET_TYPE, advance.id)
    if payment_order is None:
        raise AppError("CHINAUMS-ADVANCE-PAY-ORDER-404", "该代缴单据尚未生成支付单", 404)
    client = _chinaums_client_from_snapshot(_payment_config_snapshot_for_order(db, payment_order))
    china_now = _china_now()
    query_payload = {
        "requestTimestamp": china_now.strftime("%Y-%m-%d %H:%M:%S"),
        "mid": client._settings.chinaums_mid,
        "tid": client._settings.chinaums_tid,
        "instMid": client._settings.chinaums_inst_mid,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
    }
    response = client.post("/v1/netpay/bills/query", query_payload)
    _assert_success_response(response, error_code="CHINAUMS-ADVANCE-PAY-QUERY-001", default_message="银联商务查单失败")
    bill_status = response.get("billStatus")
    bill_payment = _coerce_mapping(response.get("billPayment"))
    payment_status = _payment_status_from_bill_status(bill_status, bill_payment.get("status"))
    payment_order.response_payload = response
    payment_order.status = payment_status
    payment_order.seq_id = response.get("seqId") or payment_order.seq_id
    payment_order.notify_id = response.get("notifyId") or payment_order.notify_id
    payment_order.pay_seq_id = bill_payment.get("paySeqId") or payment_order.pay_seq_id
    payment_order.target_order_id = bill_payment.get("targetOrderId") or payment_order.target_order_id
    payment_order.target_sys = bill_payment.get("targetSys") or payment_order.target_sys
    if payment_status == "PAID" and advance.payment_status != "PAID":
        finalize_paid_appraisal_fee_advance_payment(
            db,
            advance=advance,
            amount_cent=int(bill_payment.get("totalAmount") or payment_order.amount_cent),
            pay_method="CHINAUMS_BILLS_QR",
            transaction_no=bill_payment.get("paySeqId") or payment_order.bill_no,
            current_user=current_user,
            remark=payload.remark,
            paid_at=datetime.now(UTC),
            payment_order=payment_order,
        )
        db.refresh(advance)
    else:
        db.add(payment_order)
        db.commit()
    set_audit_target("c_payment_order", payment_order.id, payment_order.payment_no)
    set_audit_content(f"同步代缴鉴定费单据【{advance.advance_no}】银联支付状态")
    set_audit_diff({"advanceNo": advance.advance_no, "paymentNo": payment_order.payment_no, "billNo": payment_order.bill_no, "status": payment_order.status})
    return _serialize_advance_payment_status(advance, payment_order, bill_status=bill_status, bill_payment=bill_payment)


def simulate_appraisal_fee_advance_payment(db: Session, advance_payment_id: int, current_user: UnifiedUser) -> dict:
    """Simulate a successful appraisal advance payment in development workflows."""
    from app.services.finance import assert_appraisal_fee_advance_access, get_appraisal_fee_advance_payment_or_404

    advance = get_appraisal_fee_advance_payment_or_404(db, advance_payment_id)
    assert_appraisal_fee_advance_access(db, current_user, advance)
    if advance.payment_status == "PAID":
        raise AppError("CHINAUMS-ADVANCE-SIMULATE-001", "代缴鉴定费已支付，无需重复支付", 409)
    payment_order = _active_target_payment_order(db, APPRAISAL_ADVANCE_TARGET_TYPE, advance.id) or _latest_target_payment_order(db, APPRAISAL_ADVANCE_TARGET_TYPE, advance.id)
    if payment_order is None:
        source_order = _get_c_order_or_404(db, advance.source_order_id)
        _, payment_config = _advance_payment_config_for_source_order(db, source_order)
        payment_config_snapshot = _payment_config_snapshot(payment_config)
        client = _chinaums_client_from_snapshot(payment_config_snapshot)
        china_now = _china_now()
        payment_order = CPaymentOrder(
            payment_no=_generate_biz_no(db, CPaymentOrder, "payment_no", "PO"),
            order_id=None,
            target_type=APPRAISAL_ADVANCE_TARGET_TYPE,
            target_id=advance.id,
            target_no=advance.advance_no,
            business_subject_id=payment_config.business_subject_id,
            payment_config_id=payment_config.id,
            payment_config_snapshot=payment_config_snapshot,
            provider="CHINAUMS",
            channel="BILLS_QR",
            bill_no=_bill_no(client),
            bill_date=china_now.strftime("%Y-%m-%d"),
            qr_code_id=_qr_code_id(client),
            amount_cent=_to_cent(advance.amount),
            status="INIT",
            expire_at=datetime.now(UTC) + timedelta(minutes=30),
            created_by=current_user.id,
            updated_by=current_user.id,
            remark="开发环境模拟支付自动创建支付单",
        )
        db.add(payment_order)
        db.flush()
    result = finalize_paid_appraisal_fee_advance_payment(
        db,
        advance=advance,
        amount_cent=payment_order.amount_cent,
        pay_method="SIMULATED",
        transaction_no=f"SIM-{advance.advance_no}",
        current_user=current_user,
        remark="开发环境模拟支付",
        paid_at=datetime.now(UTC),
        payment_order=payment_order,
    )
    set_audit_target("finance_appraisal_fee_advance_payment", advance.id, advance.advance_no)
    set_audit_content(f"模拟支付代缴鉴定费单据【{advance.advance_no}】")
    set_audit_diff({"advanceNo": advance.advance_no, "amountCent": payment_order.amount_cent})
    return result


def handle_chinaums_payment_notify(db: Session, payload: ChinaumsPaymentNotifyPayload, raw_body: dict) -> dict:
    """Handle Chinaums payment notification with signature and idempotency checks."""
    if not payload.notify_id:
        raise AppError("CHINAUMS-NOTIFY-001", "通知缺少 notifyId", 400)
    exists_notification = db.query(CPaymentNotification).filter(CPaymentNotification.notify_id == payload.notify_id).first()
    if exists_notification is not None:
        return {"ok": True, "duplicate": True}

    normalized_raw = _parse_notify_raw_body(raw_body)
    payment_order = db.query(CPaymentOrder).filter(CPaymentOrder.bill_no == payload.bill_no).first()
    client = _chinaums_client_from_snapshot(_payment_config_snapshot_for_order(db, payment_order))
    if not client.verify_notify_sign(normalized_raw):
        notification = CPaymentNotification(
            payment_order_id=payment_order.id if payment_order else None,
            provider="CHINAUMS",
            notify_id=payload.notify_id,
            bill_no=payload.bill_no,
            sign_valid=False,
            process_status="FAILED",
            bill_status=payload.bill_status,
            raw_payload=normalized_raw or raw_body,
            error_message="签名校验失败",
            created_by=1,
            updated_by=1,
        )
        db.add(notification)
        db.commit()
        raise AppError("CHINAUMS-NOTIFY-SIGN-001", "通知验签失败", 400)

    if payment_order is None:
        notification = CPaymentNotification(
            payment_order_id=None,
            provider="CHINAUMS",
            notify_id=payload.notify_id,
            bill_no=payload.bill_no,
            sign_valid=True,
            process_status="FAILED",
            bill_status=payload.bill_status,
            raw_payload=normalized_raw or raw_body,
            error_message="支付单不存在",
            created_by=1,
            updated_by=1,
        )
        db.add(notification)
        db.commit()
        raise AppError("CHINAUMS-NOTIFY-ORDER-404", "支付单不存在", 404)

    if payment_order.target_type == APPRAISAL_ADVANCE_TARGET_TYPE:
        advance = db.query(FinanceAppraisalFeeAdvancePayment).filter(FinanceAppraisalFeeAdvancePayment.id == payment_order.target_id, FinanceAppraisalFeeAdvancePayment.is_deleted.is_(False)).first()
        if advance is None:
            raise AppError("CHINAUMS-NOTIFY-ADVANCE-404", "代缴鉴定费单据不存在", 404)
        if payment_order.status == "PAID" or advance.payment_status == "PAID":
            notification = CPaymentNotification(
                payment_order_id=payment_order.id,
                provider="CHINAUMS",
                notify_id=payload.notify_id,
                bill_no=payload.bill_no,
                sign_valid=True,
                process_status="SUCCESS",
                bill_status=payload.bill_status,
                raw_payload=normalized_raw or raw_body,
                created_by=1,
                updated_by=1,
            )
            db.add(notification)
            db.commit()
            return {"ok": True, "duplicate": True}
        bill_payment = _coerce_mapping(payload.bill_payment)
        amount_cent = int(bill_payment.get("totalAmount") or payload.total_amount or payment_order.amount_cent)
        if amount_cent != payment_order.amount_cent:
            db.add(
                CPaymentNotification(
                    payment_order_id=payment_order.id,
                    provider="CHINAUMS",
                    notify_id=payload.notify_id,
                    bill_no=payload.bill_no,
                    sign_valid=True,
                    process_status="FAILED",
                    bill_status=payload.bill_status,
                    raw_payload=normalized_raw or raw_body,
                    error_message="金额不一致",
                    created_by=1,
                    updated_by=1,
                )
            )
            db.commit()
            raise AppError("CHINAUMS-NOTIFY-AMOUNT-001", "支付金额与代缴金额不一致", 400)
        result = finalize_paid_appraisal_fee_advance_payment(
            db,
            advance=advance,
            amount_cent=amount_cent,
            pay_method="CHINAUMS_BILLS_QR",
            transaction_no=bill_payment.get("paySeqId") or payment_order.bill_no,
            current_user=None,
            remark="银联商务回调入账",
            paid_at=datetime.now(UTC),
            payment_order=payment_order,
        )
        payment_order.notify_id = payload.notify_id
        payment_order.seq_id = payload.seq_id or payment_order.seq_id
        payment_order.target_order_id = bill_payment.get("targetOrderId") or payment_order.target_order_id
        payment_order.target_sys = bill_payment.get("targetSys") or payment_order.target_sys
        payment_order.notify_payload = normalized_raw or raw_body
        db.add(
            CPaymentNotification(
                payment_order_id=payment_order.id,
                provider="CHINAUMS",
                notify_id=payload.notify_id,
                bill_no=payload.bill_no,
                sign_valid=True,
                process_status="SUCCESS",
                bill_status=payload.bill_status,
                raw_payload=normalized_raw or raw_body,
                created_by=1,
                updated_by=1,
            )
        )
        db.commit()
        return {"ok": True, "payment": result}

    if payment_order.target_type == PRODUCT_CHANGE_TARGET_TYPE:
        if payment_order.status == "PAID":
            notification = CPaymentNotification(
                payment_order_id=payment_order.id,
                provider="CHINAUMS",
                notify_id=payload.notify_id,
                bill_no=payload.bill_no,
                sign_valid=True,
                process_status="SUCCESS",
                bill_status=payload.bill_status,
                raw_payload=normalized_raw or raw_body,
                created_by=1,
                updated_by=1,
            )
            db.add(notification)
            db.commit()
            return {"ok": True, "duplicate": True}
        bill_payment = _coerce_mapping(payload.bill_payment)
        amount_cent = int(bill_payment.get("totalAmount") or payload.total_amount or payment_order.amount_cent)
        if amount_cent != payment_order.amount_cent:
            db.add(
                CPaymentNotification(
                    payment_order_id=payment_order.id,
                    provider="CHINAUMS",
                    notify_id=payload.notify_id,
                    bill_no=payload.bill_no,
                    sign_valid=True,
                    process_status="FAILED",
                    bill_status=payload.bill_status,
                    raw_payload=normalized_raw or raw_body,
                    error_message="金额不一致",
                    created_by=1,
                    updated_by=1,
                )
            )
            db.commit()
            raise AppError("CHINAUMS-NOTIFY-AMOUNT-001", "支付金额与产品变更补款金额不一致", 400)
        from app.services.c_order_product_changes import finalize_product_change_extra_payment_from_notify

        result = finalize_product_change_extra_payment_from_notify(
            db,
            payment_order=payment_order,
            bill_payment=bill_payment,
            remark="银联商务回调入账",
        )
        payment_order.notify_id = payload.notify_id
        payment_order.seq_id = payload.seq_id or payment_order.seq_id
        payment_order.target_order_id = bill_payment.get("targetOrderId") or payment_order.target_order_id
        payment_order.target_sys = bill_payment.get("targetSys") or payment_order.target_sys
        payment_order.notify_payload = normalized_raw or raw_body
        db.add(
            CPaymentNotification(
                payment_order_id=payment_order.id,
                provider="CHINAUMS",
                notify_id=payload.notify_id,
                bill_no=payload.bill_no,
                sign_valid=True,
                process_status="SUCCESS",
                bill_status=payload.bill_status,
                raw_payload=normalized_raw or raw_body,
                created_by=1,
                updated_by=1,
            )
        )
        db.commit()
        return {"ok": True, "payment": result}

    if payment_order.target_type == C_ORDER_BATCH_TARGET_TYPE:
        if payment_order.status == "PAID":
            notification = CPaymentNotification(
                payment_order_id=payment_order.id,
                provider="CHINAUMS",
                notify_id=payload.notify_id,
                bill_no=payload.bill_no,
                sign_valid=True,
                process_status="SUCCESS",
                bill_status=payload.bill_status,
                raw_payload=normalized_raw or raw_body,
                created_by=1,
                updated_by=1,
            )
            db.add(notification)
            db.commit()
            return {"ok": True, "duplicate": True}
        bill_payment = _coerce_mapping(payload.bill_payment)
        amount_cent = int(bill_payment.get("totalAmount") or payload.total_amount or payment_order.amount_cent)
        if amount_cent != payment_order.amount_cent:
            db.add(
                CPaymentNotification(
                    payment_order_id=payment_order.id,
                    provider="CHINAUMS",
                    notify_id=payload.notify_id,
                    bill_no=payload.bill_no,
                    sign_valid=True,
                    process_status="FAILED",
                    bill_status=payload.bill_status,
                    raw_payload=normalized_raw or raw_body,
                    error_message="金额不一致",
                    created_by=1,
                    updated_by=1,
                )
            )
            db.commit()
            raise AppError("CHINAUMS-NOTIFY-AMOUNT-001", "支付金额与批量订单尾款金额不一致", 400)
        batch_items = (_coerce_mapping(payment_order.request_payload).get("batchOrders") or [])
        results = []
        for item in batch_items:
            order = _get_c_order_or_404(db, int(item.get("orderId")))
            if order.payment_status == "PAID":
                continue
            results.append(
                finalize_paid_order(
                    db,
                    order=order,
                    amount_cent=int(item.get("amountCent") or 0),
                    pay_method="CHINAUMS_BILLS_QR",
                    transaction_no=f"{bill_payment.get('paySeqId') or payment_order.bill_no}-{order.id}",
                    current_user=None,
                    remark="银联商务批量支付回调入账",
                    paid_at=datetime.now(UTC),
                    payment_order=payment_order,
                )
            )
        payment_order.status = "PAID"
        payment_order.notify_id = payload.notify_id
        payment_order.seq_id = payload.seq_id or payment_order.seq_id
        payment_order.target_order_id = bill_payment.get("targetOrderId") or payment_order.target_order_id
        payment_order.target_sys = bill_payment.get("targetSys") or payment_order.target_sys
        payment_order.notify_payload = normalized_raw or raw_body
        payment_order.pay_seq_id = bill_payment.get("paySeqId") or payment_order.bill_no
        payment_order.paid_at = datetime.now(UTC)
        db.add(payment_order)
        db.add(
            CPaymentNotification(
                payment_order_id=payment_order.id,
                provider="CHINAUMS",
                notify_id=payload.notify_id,
                bill_no=payload.bill_no,
                sign_valid=True,
                process_status="SUCCESS",
                bill_status=payload.bill_status,
                raw_payload=normalized_raw or raw_body,
                created_by=1,
                updated_by=1,
            )
        )
        db.commit()
        return {"ok": True, "payments": results}

    order = _get_c_order_or_404(db, payment_order.order_id)
    if payment_order.status == "PAID" or order.payment_status == "PAID":
        notification = CPaymentNotification(
            payment_order_id=payment_order.id,
            provider="CHINAUMS",
            notify_id=payload.notify_id,
            bill_no=payload.bill_no,
            sign_valid=True,
            process_status="SUCCESS",
            bill_status=payload.bill_status,
            raw_payload=normalized_raw or raw_body,
            created_by=1,
            updated_by=1,
        )
        db.add(notification)
        db.commit()
        return {"ok": True, "duplicate": True}

    bill_payment = _coerce_mapping(payload.bill_payment)
    amount_cent = int(bill_payment.get("totalAmount") or payload.total_amount or payment_order.amount_cent)
    if amount_cent != payment_order.amount_cent:
        notification = CPaymentNotification(
            payment_order_id=payment_order.id,
            provider="CHINAUMS",
            notify_id=payload.notify_id,
            bill_no=payload.bill_no,
            sign_valid=True,
            process_status="FAILED",
            bill_status=payload.bill_status,
            raw_payload=normalized_raw or raw_body,
            error_message="金额不一致",
            created_by=1,
            updated_by=1,
        )
        db.add(notification)
        db.commit()
        raise AppError("CHINAUMS-NOTIFY-AMOUNT-001", "支付金额与订单金额不一致", 400)

    result = finalize_paid_order(
        db,
        order=order,
        amount_cent=amount_cent,
        pay_method="CHINAUMS_BILLS_QR",
        transaction_no=bill_payment.get("paySeqId") or payment_order.bill_no,
        current_user=None,
        remark="银联商务回调入账",
        paid_at=datetime.now(UTC),
        payment_order=payment_order,
    )
    payment_order.notify_id = payload.notify_id
    payment_order.seq_id = payload.seq_id or payment_order.seq_id
    payment_order.target_order_id = bill_payment.get("targetOrderId") or payment_order.target_order_id
    payment_order.target_sys = bill_payment.get("targetSys") or payment_order.target_sys
    payment_order.notify_payload = normalized_raw or raw_body
    db.add(
        CPaymentNotification(
            payment_order_id=payment_order.id,
            provider="CHINAUMS",
            notify_id=payload.notify_id,
            bill_no=payload.bill_no,
            sign_valid=True,
            process_status="SUCCESS",
            bill_status=payload.bill_status,
            raw_payload=normalized_raw or raw_body,
            created_by=1,
            updated_by=1,
        )
    )
    db.commit()
    return {"ok": True, "payment": result}


def refund_chinaums_payment(db: Session, payload: ChinaumsRefundRequest, current_user: UnifiedUser, *, enforce_access: bool = True) -> dict:
    """Create one Chinaums refund request from a C-end payment record."""
    if payload.payment_record_id is None:
        raise AppError("CHINAUMS-REFUND-PARAM-001", "收款记录ID不能为空", 400)
    payment_record = db.query(CPaymentRecord).filter(CPaymentRecord.id == payload.payment_record_id, CPaymentRecord.is_deleted.is_(False)).first()
    if payment_record is None:
        raise AppError("CHINAUMS-REFUND-PAYMENT-404", "收款记录不存在", 404)
    if payment_record.pay_method != "CHINAUMS_BILLS_QR":
        raise AppError("CHINAUMS-REFUND-METHOD-001", "只有银联商务支付记录才能发起银联退款", 400)
    payment_order = (
        db.query(CPaymentOrder)
        .filter(
            CPaymentOrder.order_id == payment_record.order_id,
            CPaymentOrder.pay_seq_id == payment_record.transaction_no,
        )
        .order_by(CPaymentOrder.id.desc())
        .first()
    )
    if payment_order is None:
        raise AppError("CHINAUMS-REFUND-ORDER-404", "支付单不存在", 404)
    order = _get_c_order_or_404(db, payment_order.order_id)
    if enforce_access:
        _assert_c_order_access(db, current_user, order)
    if payment_order.status not in {"PAID", "REFUNDING"}:
        raise AppError("CHINAUMS-REFUND-001", "只有已支付订单才能退款", 400)
    refunded_cent = (
        db.query(CPaymentRefund)
        .filter(
            CPaymentRefund.payment_order_id == payment_order.id,
            CPaymentRefund.refund_status.in_(["SUCCESS", "PROCESSING"]),
        )
        .with_entities(func.coalesce(func.sum(CPaymentRefund.refund_amount_cent), 0))
        .scalar()
    )
    if int(refunded_cent or 0) + payload.refund_amount_cent > payment_order.amount_cent:
        raise AppError("CHINAUMS-REFUND-AMOUNT-001", "退款金额不能超过支付金额", 400)
    payment_config_snapshot = _payment_config_snapshot_for_order(db, payment_order)
    client = _chinaums_client_from_snapshot(payment_config_snapshot)
    refund = CPaymentRefund(
        payment_order_id=payment_order.id,
        refund_no=_refund_no(db, client),
        refund_amount_cent=payload.refund_amount_cent,
        refund_status="INIT",
        refund_reason=_normalize_text(payload.refund_reason),
        bill_no=payment_order.bill_no,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    db.add(refund)
    db.flush()

    china_now = _china_now()
    request_payload = {
        "requestTimestamp": china_now.strftime("%Y-%m-%d %H:%M:%S"),
        "mid": client._settings.chinaums_mid,
        "tid": client._settings.chinaums_tid,
        "instMid": client._settings.chinaums_inst_mid,
        "billNo": payment_order.bill_no,
        "billDate": payment_order.bill_date,
        "refundAmount": refund.refund_amount_cent,
        "refundOrderId": refund.refund_no,
        "refundDesc": refund.refund_reason or refund.remark or f"订单{order.order_no}退款",
    }
    response = client.post("/v1/netpay/bills/refund", request_payload)
    refund.request_payload = request_payload
    refund.response_payload = response
    refund.refund_bill_no = response.get("refundOrderId") or response.get("refundTargetOrderId") or refund.refund_bill_no
    err_code = str(response.get("errCode") or response.get("respCode") or "").strip().upper()
    if err_code and err_code not in {"SUCCESS", "0000", "0", "S0000"}:
        refund.refund_status = "FAIL"
        payment_order.status = "PAID"
        order.refund_status = "REFUND_FAILED"
        payment_order.updated_by = current_user.id
        order.updated_by = current_user.id
        db.add_all([refund, payment_order, order])
        db.commit()
        set_audit_target("c_payment_refund", refund.id, refund.refund_no)
        set_audit_content(f"为订单【{order.order_no}】发起银联退款失败")
        set_audit_diff(
            {
                "orderNo": order.order_no,
                "paymentRecordNo": payment_record.payment_no,
                "paymentNo": payment_order.payment_no,
                "billNo": payment_order.bill_no,
                "refundNo": refund.refund_no,
                "refundAmountCent": refund.refund_amount_cent,
                "refundStatus": refund.refund_status,
                "errorCode": err_code,
                "errorMessage": response.get("errMsg") or response.get("respDesc"),
            }
        )
        return {
            "refundId": refund.id,
            "refundNo": refund.refund_no,
            "refundAmountCent": refund.refund_amount_cent,
            "refundStatus": refund.refund_status,
            "response": response,
        }
    refund_status = str(response.get("refundStatus") or response.get("billStatus") or "").upper()
    if refund_status in {"SUCCESS", "TRADE_REFUND", "REFUNDED"}:
        refund.refund_status = "SUCCESS"
        total_refunded_cent = int(refunded_cent or 0) + payload.refund_amount_cent
        is_full_refund = total_refunded_cent >= payment_order.amount_cent
        refunded_amount = _from_cent(total_refunded_cent)
        payment_order.status = "REFUNDED" if is_full_refund else "PAID"
        order.refunded_amount = refunded_amount
        order.status = "REFUNDED" if is_full_refund else "PARTIAL_REFUNDED"
        order.payment_status = "REFUNDED" if is_full_refund else "PAID"
        order.refund_status = "REFUNDED" if is_full_refund else "PARTIAL_REFUNDED"
        release_order_fund_ledger_allocations_after_refund(db, order, _from_cent(payload.refund_amount_cent), current_user.id)
        sync_order_fee_item_refunds(db, order)
        sync_customer_deal_status(db, order.customer_id, current_user.id)
    elif refund_status in {"FAIL", "FAILED"}:
        refund.refund_status = "FAIL"
        payment_order.status = "PAID"
        order.refund_status = "REFUND_FAILED"
    else:
        refund.refund_status = "PROCESSING"
        payment_order.status = "REFUNDING"
        order.refund_status = "REFUNDING"
    payment_order.updated_by = current_user.id
    order.updated_by = current_user.id
    db.add_all([refund, payment_order, order])
    db.commit()
    set_audit_target("c_payment_refund", refund.id, refund.refund_no)
    set_audit_content(f"为订单【{order.order_no}】发起银联退款")
    set_audit_diff(
        {
            "orderNo": order.order_no,
            "paymentRecordNo": payment_record.payment_no,
            "paymentNo": payment_order.payment_no,
            "billNo": payment_order.bill_no,
            "refundNo": refund.refund_no,
            "refundAmountCent": refund.refund_amount_cent,
            "refundStatus": refund.refund_status,
        }
    )
    return {
        "refundId": refund.id,
        "refundNo": refund.refund_no,
        "refundAmountCent": refund.refund_amount_cent,
        "refundStatus": refund.refund_status,
        "response": response,
    }
