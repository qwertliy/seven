from __future__ import annotations

from datetime import UTC, datetime, timedelta
import sys
from types import ModuleType, SimpleNamespace

import app.models.approval  # noqa: F401
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import AppError
from app.db.base import Base
from app.models.auth import UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.business import (
    COrder,
    COrderRefundApplication,
    CPaymentOrder,
    CPaymentRecord,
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

from app.schemas.crm import COrderRefundApplicationCreateRequest
from app.services.c_order_refunds import _execute_auto_refund, confirm_finance_refund_application, count_pending_finance_refund_applications, create_c_order_refund_application, get_c_order_refundable, get_finance_refund_application_detail, list_finance_refund_applications, retry_finance_refund_application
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
        assert result["needsOriginalInvoiceFile"] is False
        assert result["originalInvoiceNo"] == "25081919842717921280"
    finally:
        db.close()


def test_create_refund_requires_original_invoice_file_for_legacy_offline_invoice() -> None:
    """Verify legacy orders with offline invoices require original invoice files."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_paid_order(db, order_amount=7800.0)
        order.order_no = "CO202606230009"
        order.invoice_status = "INVOICED"
        order.source_type = "legacy_student"
        order.legacy_student_id = 99001
        order.legacy_student_num = "LGC99001"
        invoice = FinanceInvoiceApplication(
            application_no="KP202606230004",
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
            invoice_no="25081919842717921281",
            external_platform="LEGACY_OFFLINE",
            external_serial_no="KP202606230004",
            external_status="SUCCEEDED",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([order, invoice])
        db.commit()
        payload = COrderRefundApplicationCreateRequest.model_validate(
            {
                "refundMethod": "FULL",
                "refundReason": "学员申请退款",
                "attachmentFiles": [],
                "convertToRefundStudent": True,
            }
        )

        with pytest.raises(AppError) as exc_info:
            create_c_order_refund_application(db, order.id, payload, user)

        assert exc_info.value.code == "C-ORDER-REFUND-ORIGINAL-FILE-001"
        assert exc_info.value.message == "当前订单已开票，请先上传原发票文件"
    finally:
        db.close()


def test_create_refund_does_not_require_original_invoice_file_for_fapiaoyun_invoice(monkeypatch) -> None:
    """Verify Fapiaoyun automatic invoices can submit refunds without re-uploading invoice files."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_paid_order(db, order_amount=7800.0)
        order.order_no = "CO202606230010"
        order.invoice_status = "INVOICED"
        order.source_type = "legacy_student"
        order.legacy_student_id = 99002
        order.legacy_student_num = "LGC99002"
        invoice = FinanceInvoiceApplication(
            application_no="KP202606230005",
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
            invoice_no="25081919842717921282",
            external_platform="FAPIAOYUN",
            external_serial_no="KP202606230005",
            external_status="SUCCEEDED",
            e_invoice_url="https://api-dev.piaozone.com/doc/free/fileInfo/preview/nf1519001549389615105",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([order, invoice])
        db.commit()
        payload = COrderRefundApplicationCreateRequest.model_validate(
            {
                "refundMethod": "FULL",
                "refundReason": "学员申请退款",
                "attachmentFiles": [],
                "convertToRefundStudent": True,
            }
        )

        def fake_submit_refund_approval(_db, item, _applicant):
            item.approval_status = "APPROVED"
            item.refund_status = "FINANCE_PENDING"
            return SimpleNamespace(id=1, status="APPROVED")

        monkeypatch.setattr("app.services.c_order_refunds._submit_refund_approval", fake_submit_refund_approval)

        result = create_c_order_refund_application(db, order.id, payload, user)

        assert result["applicationNo"].startswith("RA")
        assert result["attachmentFiles"] == []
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


def test_auto_refund_fail_marks_application_failed(monkeypatch) -> None:
    """Verify online refund gateway failure is stored as refund failed instead of refunding."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_paid_order(db, order_amount=300.0)
        payment_order.status = "PAID"
        payment_order.pay_seq_id = "PAYSEQ001"
        payment_record = CPaymentRecord(
            payment_no="CP202607020001",
            order_id=order.id,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            amount=300,
            pay_method="CHINAUMS_BILLS_QR",
            transaction_no="PAYSEQ001",
            paid_at=datetime.now(UTC).isoformat(),
            status="PAID",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        item = COrderRefundApplication(
            application_no="RA202607020001",
            order_id=order.id,
            order_no=order.order_no,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            refund_source_type="NEW_SYSTEM_PAYMENT",
            refund_method="FULL",
            refund_amount=300,
            refundable_amount=300,
            paid_amount=300,
            refund_reason="学员退费",
            convert_to_refund_student=True,
            approval_status="APPROVED",
            refund_status="REFUNDING",
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([payment_order, payment_record, item])
        db.commit()

        def fake_refund_chinaums_payment(_db, _payload, _operator, *, enforce_access=True):
            refund = CPaymentRefund(
                payment_order_id=payment_order.id,
                refund_no="103A202607020001",
                refund_amount_cent=30000,
                refund_status="FAIL",
                response_payload={"errCode": "INVALID_ORDER_ID", "errMsg": "无效退款订单号，退款订单号必须以3JY4开头"},
                created_by=user.id,
                updated_by=user.id,
            )
            _db.add(refund)
            _db.flush()
            return {"refundId": refund.id, "refundStatus": "FAIL", "response": refund.response_payload}

        monkeypatch.setattr("app.services.c_order_refunds.refund_chinaums_payment", fake_refund_chinaums_payment)

        _execute_auto_refund(db, item, user)
        db.commit()

        db.refresh(item)
        db.refresh(order)
        assert item.refund_status == "REFUND_FAILED"
        assert order.refund_status == "REFUND_FAILED"
        assert item.failure_reason == "INVALID_ORDER_ID：无效退款订单号，退款订单号必须以3JY4开头"
    finally:
        db.close()


def test_detail_syncs_failed_payment_refund_to_application() -> None:
    """Verify detail loading repairs historical refunding applications whose payment refund failed."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_paid_order(db, order_amount=300.0)
        payment_refund = CPaymentRefund(
            payment_order_id=payment_order.id,
            refund_no="103A202607020001",
            refund_amount_cent=30000,
            refund_status="FAIL",
            response_payload={"errCode": "INVALID_ORDER_ID", "errMsg": "无效退款订单号，退款订单号必须以3JY4开头"},
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(payment_refund)
        db.flush()
        item = COrderRefundApplication(
            application_no="RA202607020001",
            order_id=order.id,
            order_no=order.order_no,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            refund_source_type="NEW_SYSTEM_PAYMENT",
            refund_method="FULL",
            refund_amount=300,
            refundable_amount=300,
            paid_amount=300,
            refund_reason="学员退费",
            convert_to_refund_student=True,
            approval_status="APPROVED",
            refund_status="REFUNDING",
            payment_refund_id=payment_refund.id,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(item)
        db.commit()

        result = get_finance_refund_application_detail(db, item.id, user)

        db.refresh(item)
        db.refresh(order)
        assert result["refundStatus"] == "REFUND_FAILED"
        assert result["paymentRefundStatus"] == "FAIL"
        assert result["failureReason"] == "INVALID_ORDER_ID：无效退款订单号，退款订单号必须以3JY4开头"
        assert order.refund_status == "REFUND_FAILED"
    finally:
        db.close()


def test_detail_includes_same_payment_order_refund_failures_without_snapshot_history() -> None:
    """Verify historical repeated failures under the same payment order are shown even without snapshot IDs."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_paid_order(db, order_amount=300.0)
        first_refund = CPaymentRefund(
            payment_order_id=payment_order.id,
            refund_no="103A202607020001",
            refund_amount_cent=30000,
            refund_status="FAIL",
            response_payload={"errCode": "INVALID_ORDER_ID", "errMsg": "无效退款订单号"},
            created_by=user.id,
            updated_by=user.id,
        )
        second_refund = CPaymentRefund(
            payment_order_id=payment_order.id,
            refund_no="103A202607020002",
            refund_amount_cent=30000,
            refund_status="FAIL",
            response_payload={"errCode": "BANK_REJECTED", "errMsg": "银行拒绝退款"},
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([first_refund, second_refund])
        db.flush()
        item = COrderRefundApplication(
            application_no="RA202607020001",
            order_id=order.id,
            order_no=order.order_no,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            refund_source_type="NEW_SYSTEM_PAYMENT",
            refund_method="FULL",
            refund_amount=300,
            refundable_amount=300,
            paid_amount=300,
            refund_reason="学员退费",
            convert_to_refund_student=True,
            approval_status="APPROVED",
            refund_status="REFUND_FAILED",
            payment_refund_id=second_refund.id,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(item)
        db.commit()

        detail = get_finance_refund_application_detail(db, item.id, user)

        assert [log["refundNo"] for log in detail["paymentRefundLogs"]] == ["103A202607020001", "103A202607020002"]
        assert detail["paymentRefundLogs"][0]["failureReason"] == "INVALID_ORDER_ID：无效退款订单号"
        assert detail["paymentRefundLogs"][1]["failureReason"] == "BANK_REJECTED：银行拒绝退款"
    finally:
        db.close()


def test_badge_count_includes_failed_refund_applications() -> None:
    """Verify refund menu badge includes failed online refund applications."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_paid_order(db, order_amount=300.0)
        failed_payment_refund = CPaymentRefund(
            payment_order_id=payment_order.id,
            refund_no="103A202607020001",
            refund_amount_cent=30000,
            refund_status="FAIL",
            response_payload={"errCode": "INVALID_ORDER_ID", "errMsg": "无效退款订单号"},
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(failed_payment_refund)
        db.flush()
        base_payload = {
            "order_id": order.id,
            "order_no": order.order_no,
            "customer_id": order.customer_id,
            "owner_id": order.owner_id,
            "refund_source_type": "NEW_SYSTEM_PAYMENT",
            "refund_method": "FULL",
            "refund_amount": 100,
            "refundable_amount": 300,
            "paid_amount": 300,
            "refund_reason": "学员退费",
            "convert_to_refund_student": True,
            "approval_status": "APPROVED",
            "created_by": user.id,
            "updated_by": user.id,
        }
        db.add_all(
            [
                COrderRefundApplication(application_no="RA202607020001", refund_status="FINANCE_PENDING", **base_payload),
                COrderRefundApplication(application_no="RA202607020002", refund_status="REFUND_FAILED", **base_payload),
                COrderRefundApplication(application_no="RA202607020003", refund_status="REFUNDING", payment_refund_id=failed_payment_refund.id, **base_payload),
                COrderRefundApplication(application_no="RA202607020004", refund_status="REFUND_SUCCESS", **base_payload),
            ]
        )
        db.commit()

        assert count_pending_finance_refund_applications(db, user) == 3
    finally:
        db.close()


def test_manual_confirmed_refund_is_not_overwritten_by_failed_online_record() -> None:
    """Verify a manual refund confirmation stays successful when old online refund record failed."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_paid_order(db, order_amount=300.0)
        failed_payment_refund = CPaymentRefund(
            payment_order_id=payment_order.id,
            refund_no="103A202607020001",
            refund_amount_cent=30000,
            refund_status="FAIL",
            response_payload={"errCode": "INVALID_ORDER_ID", "errMsg": "无效退款订单号"},
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(failed_payment_refund)
        db.flush()
        item = COrderRefundApplication(
            application_no="RA202607020001",
            order_id=order.id,
            order_no=order.order_no,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            refund_source_type="NEW_SYSTEM_PAYMENT",
            refund_method="FULL",
            refund_amount=300,
            refundable_amount=300,
            paid_amount=300,
            refund_reason="学员退费",
            convert_to_refund_student=True,
            approval_status="APPROVED",
            refund_status="REFUND_FAILED",
            payment_refund_id=failed_payment_refund.id,
            failure_reason="INVALID_ORDER_ID：无效退款订单号",
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(item)
        db.commit()

        confirm_result = confirm_finance_refund_application(db, item.id, "线下已完成退费", user)
        detail = get_finance_refund_application_detail(db, item.id, user)
        rows, total = list_finance_refund_applications(
            db,
            user,
            keyword=None,
            approval_status=None,
            refund_status=None,
            page=1,
            page_size=10,
        )

        db.refresh(item)
        db.refresh(order)
        assert confirm_result["refundStatus"] == "REFUND_SUCCESS"
        assert confirm_result["financeProcessMode"] == "MANUAL_REFUND"
        assert detail["refundStatus"] == "REFUND_SUCCESS"
        assert detail["financeProcessMode"] == "MANUAL_REFUND"
        assert detail["financeProcessorName"] == "Admin"
        assert total == 1
        assert rows[0]["financeProcessMode"] == "MANUAL_REFUND"
        assert rows[0]["financeProcessorName"] == "Admin"
        assert item.refund_status == "REFUND_SUCCESS"
        assert order.refund_status in {"REFUNDED", "PARTIAL_REFUNDED"}
    finally:
        db.close()


def test_retry_failure_detail_returns_each_payment_refund_log(monkeypatch) -> None:
    """Verify repeated online refund failures are all returned in detail logs."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_paid_order(db, order_amount=300.0)
        payment_order.status = "PAID"
        payment_order.pay_seq_id = "PAYSEQ001"
        payment_record = CPaymentRecord(
            payment_no="CP202607020001",
            order_id=order.id,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            amount=300,
            pay_method="CHINAUMS_BILLS_QR",
            transaction_no="PAYSEQ001",
            paid_at=datetime.now(UTC).isoformat(),
            status="PAID",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        first_refund = CPaymentRefund(
            payment_order_id=payment_order.id,
            refund_no="103A202607020001",
            refund_amount_cent=30000,
            refund_status="FAIL",
            request_payload={"requestTimestamp": "2026-07-02 08:49:01"},
            response_payload={"responseTimestamp": "2026-07-02 08:49:14", "errCode": "INVALID_ORDER_ID", "errMsg": "无效退款订单号"},
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([payment_order, payment_record, first_refund])
        db.flush()
        item = COrderRefundApplication(
            application_no="RA202607020001",
            order_id=order.id,
            order_no=order.order_no,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            refund_source_type="NEW_SYSTEM_PAYMENT",
            refund_method="FULL",
            refund_amount=300,
            refundable_amount=300,
            paid_amount=300,
            refund_reason="学员退费",
            convert_to_refund_student=True,
            approval_status="APPROVED",
            refund_status="REFUND_FAILED",
            payment_refund_id=first_refund.id,
            source_snapshot={"paymentRefundIds": [first_refund.id]},
            failure_reason="INVALID_ORDER_ID：无效退款订单号",
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(item)
        db.commit()

        def fake_refund_chinaums_payment(_db, _payload, _operator, *, enforce_access=True):
            refund = CPaymentRefund(
                payment_order_id=payment_order.id,
                refund_no="103A202607020002",
                refund_amount_cent=30000,
                refund_status="FAIL",
                request_payload={"requestTimestamp": "2026-07-02 09:00:01"},
                response_payload={"responseTimestamp": "2026-07-02 09:00:03", "errCode": "BANK_REJECTED", "errMsg": "银行拒绝退款"},
                created_by=user.id,
                updated_by=user.id,
            )
            _db.add(refund)
            _db.flush()
            return {"refundId": refund.id, "refundStatus": "FAIL", "response": refund.response_payload}

        monkeypatch.setattr("app.services.c_order_refunds.refund_chinaums_payment", fake_refund_chinaums_payment)

        retry_result = retry_finance_refund_application(db, item.id, None, user)
        detail = get_finance_refund_application_detail(db, item.id, user)

        assert retry_result["refundStatus"] == "REFUND_FAILED"
        assert [log["refundNo"] for log in detail["paymentRefundLogs"]] == ["103A202607020001", "103A202607020002"]
        assert detail["paymentRefundLogs"][0]["failureReason"] == "INVALID_ORDER_ID：无效退款订单号"
        assert detail["paymentRefundLogs"][1]["failureReason"] == "BANK_REJECTED：银行拒绝退款"
    finally:
        db.close()


def test_product_change_invalid_order_can_still_be_refundable() -> None:
    """Verify product-change invalid orders still keep refund eligibility."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_paid_order(db, order_amount=300.0)
        order.order_effect_status = "INVALID"
        order.order_effect_reason = "PRODUCT_CHANGED"
        db.add(order)
        db.commit()

        refundable = get_c_order_refundable(db, order.id, user)

        assert refundable["refundableAmount"] == 300.0
        assert refundable["refundSourceType"] == "NEW_SYSTEM_PAYMENT"
    finally:
        db.close()
