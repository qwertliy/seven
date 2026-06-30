from __future__ import annotations

from datetime import UTC, datetime, timedelta
import sys
from types import ModuleType, SimpleNamespace

import app.models.approval  # noqa: F401
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.auth import UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.business import (
    COrder,
    COrderRefundApplication,
    CPaymentOrder,
    CPaymentRefund,
    Customer,
    FinanceInvoiceApplication,
    FinanceInvoiceApplicationItem,
)


class _DummyLarkModel:
    """Minimal SDK model stub used only for import-time dependency isolation."""

    def __init__(self, *args, **kwargs) -> None:
        self.args = args
        self.kwargs = kwargs

    @classmethod
    def builder(cls):
        """Return a permissive builder stub."""
        return _DummyBuilder(cls)


class _DummyBuilder:
    """Permissive chainable builder for Feishu SDK import stubs."""

    def __init__(self, cls: type[_DummyLarkModel] = _DummyLarkModel) -> None:
        self.cls = cls

    def __getattr__(self, _name: str):
        """Return a chainable method for any SDK builder call."""
        return lambda *args, **kwargs: self

    def build(self):
        """Build a dummy SDK model."""
        return self.cls()


class _DummyClient(_DummyLarkModel):
    """Minimal Feishu client stub used only for imports."""

    @classmethod
    def builder(cls):
        """Return a permissive client builder."""
        return _DummyBuilder(cls)


def _install_lark_stub() -> None:
    """Install enough lark_oapi modules for refund service import tests."""
    root = ModuleType("lark_oapi")
    root.Client = _DummyClient
    sys.modules.setdefault("lark_oapi", root)
    core = ModuleType("lark_oapi.core")
    core.JSON = SimpleNamespace(marshal=lambda value: value, unmarshal=lambda value, _cls=None: value)
    sys.modules.setdefault("lark_oapi.core", core)
    enum = ModuleType("lark_oapi.core.enum")
    enum.LogLevel = SimpleNamespace(WARNING="WARNING")
    sys.modules.setdefault("lark_oapi.core.enum", enum)
    base_response = ModuleType("lark_oapi.core.model.base_response")
    base_response.BaseResponse = _DummyLarkModel
    sys.modules.setdefault("lark_oapi.core.model.base_response", base_response)
    token_manager = ModuleType("lark_oapi.core.token.manager")
    token_manager.TokenManager = _DummyLarkModel
    sys.modules.setdefault("lark_oapi.core.token.manager", token_manager)
    model_modules = {
        "action_config": "ActionConfig",
        "approval_create_external": "ApprovalCreateExternal",
        "approval_create_viewers": "ApprovalCreateViewers",
        "cc_node": "CcNode",
        "create_external_approval_request": "CreateExternalApprovalRequest",
        "create_external_instance_request": "CreateExternalInstanceRequest",
        "external_approval": "ExternalApproval",
        "external_instance": "ExternalInstance",
        "external_instance_form": "ExternalInstanceForm",
        "external_instance_link": "ExternalInstanceLink",
        "external_instance_task_node": "ExternalInstanceTaskNode",
        "get_external_approval_request": "GetExternalApprovalRequest",
        "i18n_resource": "I18nResource",
        "i18n_resource_text": "I18nResourceText",
        "create_message_request": "CreateMessageRequest",
        "create_message_request_body": "CreateMessageRequestBody",
    }
    for module_name, class_name in model_modules.items():
        prefix = "lark_oapi.api.im.v1.model" if module_name.startswith("create_message") else "lark_oapi.api.approval.v4.model"
        module = ModuleType(f"{prefix}.{module_name}")
        setattr(module, class_name, _DummyLarkModel)
        sys.modules.setdefault(f"{prefix}.{module_name}", module)


_install_lark_stub()

from app.services.c_order_refunds import get_c_order_refundable
from app.services.crm_c import serialize_c_order
from app.services.finance import _sync_order_invoice_status


def _make_db():
    """Create one isolated SQLite database for refund service tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine)
    return session_local()


def _seed_user(db) -> UnifiedUser:
    """Seed one ALL-scope operator."""
    role = UnifiedRole(id=1, code="SUPER_ADMIN", name="Super Admin", data_scope="ALL")
    user = UnifiedUser(
        id=1,
        username="admin",
        password_hash="hashed",
        real_name="Admin",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    db.add_all([role, user, UnifiedUserRole(user_id=1, role_id=1)])
    db.commit()
    return user


def _seed_paid_order(db, *, order_amount: float) -> tuple[COrder, CPaymentOrder]:
    """Seed one paid C-end order with a payment order."""
    customer = Customer(
        customer_name="Customer",
        phone="13800138000",
        owner_id=1,
        status="DEAL",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(customer)
    db.flush()
    order = COrder(
        order_no="CO202606080001",
        customer_id=customer.id,
        owner_id=1,
        customer_name=customer.customer_name,
        phone=customer.phone,
        product_name="Original Product",
        amount=order_amount,
        receivable_amount=order_amount,
        paid_amount=order_amount,
        refunded_amount=0,
        payment_status="PAID",
        status="PAID",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(order)
    db.flush()
    payment_order = CPaymentOrder(
        payment_no="PO202606080001",
        order_id=order.id,
        provider="CHINAUMS",
        channel="BILLS_QR",
        bill_no="MSG202606080001",
        bill_date="2026-06-08",
        qr_code_id="qr202606080001",
        amount_cent=int(order_amount * 100),
        status="REFUNDING",
        expire_at=datetime.now(UTC) + timedelta(minutes=30),
        created_by=1,
        updated_by=1,
    )
    db.add(payment_order)
    db.commit()
    return order, payment_order


def test_product_change_refund_does_not_reduce_later_order_refundable_amount() -> None:
    """Verify product-change difference refunds are not subtracted twice from later normal refunds."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_paid_order(db, order_amount=2605.0)
        order.amount = 1850
        order.receivable_amount = 1850
        order.paid_amount = 1850
        order.refunded_amount = 755
        payment_refund = CPaymentRefund(
            payment_order_id=payment_order.id,
            refund_no="PR202606080001",
            refund_amount_cent=75500,
            refund_status="SUCCESS",
            refund_reason="Product change diff refund",
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(payment_refund)
        db.flush()
        refund = COrderRefundApplication(
            application_no="RA202606080001",
            refund_biz_type="PRODUCT_CHANGE",
            order_id=order.id,
            order_no=order.order_no,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            refund_source_type="NEW_SYSTEM_PAYMENT",
            refund_method="PARTIAL",
            refund_amount=755,
            refundable_amount=755,
            paid_amount=2605,
            refund_reason="Product change diff refund: PC202606080001",
            convert_to_refund_student=False,
            approval_status="APPROVED",
            refund_status="REFUND_SUCCESS",
            payment_refund_id=payment_refund.id,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(refund)
        db.commit()

        result = get_c_order_refundable(db, order.id, user)

        assert result["paidAmount"] == 1850.0
        assert result["refundableAmount"] == 1850.0
        assert result["refundedAmount"] == 0.0
    finally:
        db.close()


def test_refundable_uses_existing_invoice_no_without_requiring_manual_input() -> None:
    """Verify a system-issued invoice number is reused instead of asking users to retype it."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_paid_order(db, order_amount=7800.0)
        order.order_no = "CO202606230008"
        order.invoice_status = "INVOICED"
        invoice = FinanceInvoiceApplication(
            application_no="KP202606230003",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            source_table="c_orders",
            source_id=order.id,
            source_no=order.order_no,
            order_id=order.id,
            customer_id=order.customer_id,
            invoice_title=order.customer_name,
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="ISSUED",
            invoice_no="25081919842717921280",
            external_platform="FAPIAOYUN",
            external_serial_no="KP202606230003",
            external_status="SUCCEEDED",
            e_invoice_url="https://api-dev.piaozone.com/doc/free/fileInfo/preview/nf1519001549389615104",
            pdf_status="PDF_READY",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([order, invoice])
        db.commit()

        result = get_c_order_refundable(db, order.id, user)

        assert result["needsOriginalInvoiceNo"] is False
        assert result["originalInvoiceNo"] == "25081919842717921280"
    finally:
        db.close()


def test_red_flushed_order_serializes_invoice_status_as_red_flushed() -> None:
    """Verify refunded orders with completed red-flush invoices display as red-flushed."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_paid_order(db, order_amount=7800.0)
        order.order_no = "CO202606230008"
        order.invoice_status = "INVOICE_APPROVING"
        order.payment_business_subject_id = 1
        order.payment_business_subject_name = "重庆瀚联教育科技有限公司"
        order.payment_business_subject_snapshot = {"subjectName": "重庆瀚联教育科技有限公司"}
        application = FinanceInvoiceApplication(
            application_no="KP202606230003",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            source_table="c_orders",
            source_id=order.id,
            source_no=order.order_no,
            order_id=order.id,
            customer_id=order.customer_id,
            invoice_title=order.customer_name,
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            red_flushed_amount=7800,
            status="RED_FLUSHED",
            invoice_no="25081919842717921280",
            external_platform="FAPIAOYUN",
            external_serial_no="KP202606230003",
            external_status="SUCCEEDED",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(application)
        db.flush()
        db.add(
            FinanceInvoiceApplicationItem(
                application_id=application.id,
                item_type="C_ORDER",
                source_table="c_orders",
                source_id=order.id,
                source_no=order.order_no,
                order_id=order.id,
                order_no=order.order_no,
                invoice_amount=7800,
                issued_amount=7800,
                red_flushed_amount=7800,
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.commit()

        _sync_order_invoice_status(db, order.id, user.id)
        db.flush()
        db.refresh(order)
        result = serialize_c_order(order, db=db)

        assert order.invoice_status == "RED_FLUSHED"
        assert result["invoiceStatus"] == "RED_FLUSHED"
        assert result["issuedInvoiceAmount"] == 0.0
    finally:
        db.close()


def test_serialize_c_order_derives_invoice_status_from_invoice_items() -> None:
    """Ensure invoice display status uses live invoice items when cached status is stale."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_paid_order(db, order_amount=300.0)
        order.order_no = "CO202606300004"
        order.invoice_status = "NOT_INVOICED"
        application = FinanceInvoiceApplication(
            application_no="FIA202606300004",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            source_table="c_orders",
            source_id=order.id,
            source_no=order.order_no,
            order_id=order.id,
            customer_id=order.customer_id,
            invoice_title=order.customer_name,
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=300,
            issued_amount=300,
            red_flushed_amount=0,
            status="ISSUED",
            external_status="SUCCEEDED",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(application)
        db.flush()
        db.add(
            FinanceInvoiceApplicationItem(
                application_id=application.id,
                item_type="C_ORDER",
                source_table="c_orders",
                source_id=order.id,
                source_no=order.order_no,
                order_id=order.id,
                order_no=order.order_no,
                invoice_amount=300,
                issued_amount=300,
                red_flushed_amount=0,
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.commit()

        db.refresh(order)
        result = serialize_c_order(order, db=db)

        assert order.invoice_status == "NOT_INVOICED"
        assert result["invoiceStatus"] == "INVOICED"
        assert result["issuedInvoiceAmount"] == 300.0
        assert result["availableInvoiceAmount"] == 0.0
    finally:
        db.close()
