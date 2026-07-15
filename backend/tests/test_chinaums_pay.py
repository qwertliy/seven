from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker
import pytest
from fastapi.testclient import TestClient

import app.models.approval  # noqa: F401
from app.api.deps import db_dependency, get_current_user
from app.core.exceptions import AppError
from app.core.config import get_settings
from app.db.base import Base
from app.core.app import create_app
from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance
from app.models.auth import SystemLog, UnifiedPermission, UnifiedRole, UnifiedRolePermission, UnifiedUser, UnifiedUserRole
from app.models.booking import StudentBookingEntitlement
from app.models.business import COrder, COrderFeeItem, COrderPerformanceAttribution, CPaymentNotification, CPaymentOrder, CPaymentRecord, CPaymentRefund, COrderProductChangeApplication, COrderRefundApplication, COrderStudentReplacementApplication, Customer, FeishuDealSuccessNotification, FinanceAppraisalFeeApplication, FinanceFundLedger, FinanceInvoiceAdjustmentRecord, FinanceInvoiceApplication, FinanceInvoiceApplicationItem, FinanceInvoiceApprovalRequest, FinanceInvoiceApprovalRequestItem, FinanceReceivable, HanlianAcademyStudentSyncRecord, Student, SystemBusinessSubject, SystemPaymentChannelConfig, SystemReceiptAccount
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.models.education_lifecycle import EducationExamArrangement
from app.models.product import CourseProduct, CourseProductFeeComponent, CourseProductSku, CourseSku
from app.schemas.chinaums_pay import ChinaumsBillQrCodeCreateRequest, ChinaumsPaymentNotifyPayload, ChinaumsPaymentSyncRequest, ChinaumsRefundRequest
from app.schemas.crm import CPaymentRecordCreateRequest
from app.schemas.admin_manage import FinanceInvoiceOnlineRedFlushRequest, FinanceInvoiceOrderApprovalSubmitRequest, FinanceInvoiceRedFlushRequest, FinanceMyInvoiceReissueRequest
from app.schemas.student_portal import StudentInvoiceApplyRequest
from app.services.chinaums_pay import (
    check_chinaums_payment_qrcode_support,
    create_appraisal_fee_advance_payment_qrcode,
    create_chinaums_payment_qrcode,
    finalize_paid_order,
    get_chinaums_payment_status,
    handle_chinaums_payment_notify,
    refund_chinaums_payment,
    refresh_chinaums_payment_qrcode,
    sync_chinaums_payment_status,
)
from app.services.crm_c import cancel_c_order, create_c_payment_record, ensure_c_order_effective_side_effects, list_c_order_ledger_records, list_c_payment_records, simulate_c_order_payment
from app.services.c_order_refunds import _create_refund_fund_ledger
from app.services.finance import create_finance_appraisal_fee_application_from_orders, handle_invoice_approval_finished, list_finance_invoice_order_candidates, online_red_flush_finance_invoice_application, preview_finance_appraisal_fee_application, red_flush_finance_invoice_application, reissue_my_finance_invoice_application, submit_finance_invoice_order_approval_request
from app.services.finance import create_payment_channel_config
from app.services.student_portal_learning import resubmit_student_invoice_application
from app.schemas.admin_manage import SystemPaymentChannelConfigSaveRequest


def _payment_config_snapshot(subject_id: int = 1, config_id: int = 1) -> dict:
    """Return one complete backend payment config snapshot for tests."""
    return {
        "id": config_id,
        "businessSubjectId": subject_id,
        "configCode": f"PAYCFG{subject_id}",
        "configName": f"支付配置{subject_id}",
        "channelType": "CHINAUMS_BILLS_QR",
        "merchantNo": "mid",
        "terminalNo": "tid",
        "msgSrcId": "103A",
        "notifyUrl": "https://example.test/api/public/payments/chinaums/notify",
        "returnUrl": "https://fns.hlxfjy.cn/",
        "settings": {
            "apiBase": "https://test-api-open.chinaums.com",
            "appId": "app",
            "appKey": "key",
            "commKey": "comm",
            "env": "test",
            "instMid": "QRPAYDEFAULT",
            "orderPaymentTestAmountCent": 1,
        },
    }


def _payment_channel_config_payload(subject_id: int, config_code: str, config_name: str, receipt_account_id: int) -> dict:
    """Return one valid payment config save payload."""
    return {
        "businessSubjectId": subject_id,
        "receiptAccountId": receipt_account_id,
        "configCode": config_code,
        "configName": config_name,
        "channelType": "CHINAUMS_BILLS_QR",
        "merchantNo": "mid",
        "terminalNo": "tid",
        "msgSrcId": "103A",
        "notifyUrl": "https://example.test/api/public/payments/chinaums/notify",
        "returnUrl": "https://fns.hlxfjy.cn/",
        "settings": _payment_config_snapshot(subject_id)["settings"],
        "status": "ACTIVE",
        "sortOrder": 0,
    }


class _FakeChinaumsClient:
    """Provide deterministic gateway behavior for payment service tests."""

    response: dict = {}
    verify_result: bool = True
    post_called: int = 0
    last_path: str | None = None
    last_payload: dict[str, object] | None = None

    def __init__(self, overrides: dict[str, object] | None = None, **_kwargs) -> None:
        from app.services.chinaums_pay_client import CHINAUMS_DEFAULTS

        values = dict(CHINAUMS_DEFAULTS)
        values.update({key: value for key, value in (overrides or {}).items() if value is not None and value != ""})
        self._settings = SimpleNamespace(**values)

    def post(self, path: str, payload: dict[str, object]) -> dict:
        """Return the configured response and record one remote call."""
        type(self).post_called += 1
        type(self).last_path = path
        type(self).last_payload = dict(payload)
        return dict(type(self).response)

    def verify_notify_sign(self, payload: dict[str, object]) -> bool:
        """Return the configured signature verification result."""
        return type(self).verify_result


def _make_db():
    """Create one isolated SQLite database for Chinaums payment tests."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    return db


def _make_shared_db():
    """Create one shared SQLite database and engine for route logging tests."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine)()


def _seed_user(db) -> UnifiedUser:
    """Seed one ALL-scope operator."""
    role = UnifiedRole(id=1, code="SUPER_ADMIN", name="超级管理员", data_scope="ALL")
    user = UnifiedUser(
        id=1,
        username="admin",
        password_hash="hashed",
        real_name="管理员",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    db.add_all([role, user, UnifiedUserRole(user_id=1, role_id=1)])
    db.commit()
    return user


def _seed_payment_order(db, *, order_amount: float = 1280.0) -> tuple[COrder, CPaymentOrder]:
    """Seed one unpaid C-end order and one QR payment order."""
    customer = Customer(
        customer_name="张三",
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
        order_no="CO202605190001",
        customer_id=customer.id,
        owner_id=1,
        customer_name=customer.customer_name,
        phone=customer.phone,
        product_id=1,
        product_name="消防设施操作员精品班",
        amount=order_amount,
        paid_amount=0,
        payment_status="UNPAID",
        status="PENDING_PAY",
        student_material_snapshot={"idCardNo": "110101199001011234", "sex": "1", "isEmployed": True},
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(order)
    db.flush()
    payment_order = CPaymentOrder(
        payment_no="PO202605190001",
        order_id=order.id,
        business_subject_id=1,
        business_subject_name="支付主体1",
        business_subject_snapshot={"id": 1, "subjectName": "支付主体1"},
        payment_config_id=1,
        payment_config_snapshot=_payment_config_snapshot(),
        provider="CHINAUMS",
        channel="BILLS_QR",
        bill_no="MSG202605190001",
        bill_date="2026-05-19",
        qr_code_id="qr001",
        bill_qrcode="https://example.test/pay",
        amount_cent=int(order_amount * 100),
        status="QR_CREATED",
        expire_at=datetime.now(UTC) + timedelta(minutes=30),
        created_by=1,
        updated_by=1,
    )
    db.add(payment_order)
    db.commit()
    return order, payment_order


def _seed_business_subject(db, subject_id: int, subject_name: str) -> SystemBusinessSubject:
    """Seed one active business subject for invoice subject tests."""
    subject = SystemBusinessSubject(
        id=subject_id,
        subject_code=f"SUBJ{subject_id}",
        subject_name=subject_name,
        short_name=subject_name,
        seller_tax_no=f"TAX{subject_id}",
        normal_invoice_type_code="02",
        special_invoice_type_code="01",
        default_tax_rate=0.06,
        goods_code="3070201020000000000",
        drawer="测试开票人",
        paper_invoice_flag="N",
        auto_send_pdf_to_student=False,
        is_default=False,
        sort_order=subject_id,
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(subject)
    db.commit()
    return subject


def _override_app_dependencies(app, db, user: UnifiedUser) -> None:
    """Use the in-memory test database and user for FastAPI route tests."""
    def override_db():
        yield db

    app.dependency_overrides[db_dependency] = override_db
    app.dependency_overrides[get_current_user] = lambda: user


def _grant_permissions(db, user: UnifiedUser, *codes: str) -> None:
    """Grant permission codes to one seeded user through a test role."""
    role = UnifiedRole(
        code=f"TEST_ROLE_{user.id}",
        name="测试角色",
        data_scope="ALL",
        status="ACTIVE",
        is_system=False,
        is_deleted=False,
    )
    db.add(role)
    db.flush()
    db.add(UnifiedUserRole(user_id=user.id, role_id=role.id))
    for index, code in enumerate(codes, start=1):
        permission = UnifiedPermission(
            code=code,
            name=code,
            type="BUTTON",
            status="ACTIVE",
            sort=index,
            is_deleted=False,
        )
        db.add(permission)
        db.flush()
        db.add(UnifiedRolePermission(role_id=role.id, permission_id=permission.id))
    db.commit()


def _seed_invoice_approval_definition(db, user_id: int = 1) -> None:
    """Seed one minimal invoice approval definition for invoice submission tests."""
    definition = ApprovalDefinition(
        code="FINANCE_INVOICE_APPROVAL",
        name="开票审批",
        biz_type="finance_invoice",
        category="finance",
        status="ACTIVE",
        is_deleted=False,
        created_by=user_id,
        updated_by=user_id,
    )
    db.add(definition)
    db.flush()
    dsl_json = {
        "nodes": [
            {"key": "start", "type": "start", "name": "开始"},
            {"key": "end", "type": "end", "name": "结束"},
        ],
        "edges": [{"source": "start", "target": "end"}],
        "variables": [],
        "settings": {},
    }
    version = ApprovalDefinitionVersion(
        definition_id=definition.id,
        version_no=1,
        status="PUBLISHED",
        dsl_json=dsl_json,
        variables_schema=[],
        is_deleted=False,
        created_by=user_id,
        updated_by=user_id,
    )
    db.add(version)
    db.flush()
    definition.current_version_id = version.id
    db.add(definition)
    db.commit()


def _seed_receipt_account(db, subject_id: int, subject_name: str, *, account_name: str = "重庆锦辉职业培训学校收款账户", account_no: str = "6222020202020202") -> SystemReceiptAccount:
    """Seed one active default receipt account for payment-ledger tests."""
    subject = db.get(SystemBusinessSubject, subject_id) or _seed_business_subject(db, subject_id, subject_name)
    account = SystemReceiptAccount(
        business_subject_id=subject.id,
        business_subject_name=subject.subject_name,
        business_subject_snapshot={"id": subject.id, "subjectName": subject.subject_name},
        account_name=account_name,
        bank_name="中国银行",
        account_no=account_no,
        account_no_masked=f"{account_no[:4]}****{account_no[-4:]}",
        account_type="BANK",
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(account)
    db.commit()
    return account


def _seed_payment_config(db, subject_id: int = 1) -> SystemPaymentChannelConfig:
    """Seed one active default online payment config for qrcode tests."""
    if db.get(SystemBusinessSubject, subject_id) is None:
        _seed_business_subject(db, subject_id, f"支付主体{subject_id}")
    receipt_account = (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.business_subject_id == subject_id,
            SystemReceiptAccount.status == "ACTIVE",
            SystemReceiptAccount.is_deleted.is_(False),
        )
        .order_by(SystemReceiptAccount.is_default.desc(), SystemReceiptAccount.id.asc())
        .first()
    )
    if receipt_account is None:
        receipt_account = _seed_receipt_account(db, subject_id, f"支付主体{subject_id}")
    config = SystemPaymentChannelConfig(
        business_subject_id=subject_id,
        receipt_account_id=receipt_account.id,
        receipt_account_snapshot={
            "id": receipt_account.id,
            "businessSubjectId": receipt_account.business_subject_id,
            "businessSubjectName": receipt_account.business_subject_name,
            "accountName": receipt_account.account_name,
            "bankName": receipt_account.bank_name,
            "accountNoMasked": receipt_account.account_no_masked,
            "accountType": receipt_account.account_type,
        },
        config_code=f"PAYCFG{subject_id}",
        config_name=f"支付配置{subject_id}",
        channel_type="CHINAUMS_BILLS_QR",
        merchant_no="mid",
        terminal_no="tid",
        msg_src_id="103A",
        notify_url="https://example.test/api/public/payments/chinaums/notify",
        return_url="https://fns.hlxfjy.cn/",
        settings={
            **_payment_config_snapshot(subject_id)["settings"],
        },
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        sort_order=0,
        created_by=1,
        updated_by=1,
    )
    db.add(config)
    db.commit()
    return config


def _seed_appraisal_advance_payment(db, *, source_order: COrder, advance_no: str = "AFAP202606220001") -> int:
    """Seed one unpaid appraisal advance payment for a source order."""
    from app.models.business import FinanceAppraisalFeeAdvancePayment

    advance = FinanceAppraisalFeeAdvancePayment(
        advance_no=advance_no,
        source_order_id=source_order.id,
        source_order_no=source_order.order_no,
        student_id=source_order.student_id,
        customer_id=source_order.customer_id,
        student_name_snapshot=source_order.customer_name,
        phone_snapshot=source_order.phone,
        certificate_id=source_order.certificate_id,
        certificate_name=source_order.certificate_name,
        amount=295,
        paid_amount=0,
        payment_status="UNPAID",
        payout_status="WAIT_PAYMENT",
        payout_count=0,
        payout_limit=1,
        owner_id=source_order.owner_id,
        source_snapshot={"sourceOrderId": source_order.id, "sourceOrderNo": source_order.order_no},
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(advance)
    db.commit()
    return advance.id


def _seed_appraisal_fee_approval_definition(db) -> None:
    """Seed an active appraisal fee approval definition for payout tests."""
    dsl_json = {
        "meta": {"definitionCode": "FINANCE_APPRAISAL_FEE_APPROVAL", "version": 1, "bizType": "finance_appraisal_fee"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始"},
            {
                "key": "approve_finance",
                "type": "approval",
                "name": "鉴定费支出审批",
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "USER", "userIds": [2]},
                "actions": {"allowReject": True},
            },
            {"key": "end_1", "type": "end", "name": "结束"},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_finance"},
            {"source": "approve_finance", "target": "end_1"},
        ],
        "variables": [
            {"field": "applicationNo", "label": "申请单号", "type": "string", "required": True},
            {"field": "businessSubjectId", "label": "支出主体ID", "type": "number", "required": False},
            {"field": "businessSubjectName", "label": "支出主体名称", "type": "string", "required": False},
            {"field": "amount", "label": "支出金额", "type": "number", "required": True},
            {"field": "totalAmount", "label": "鉴定费总额", "type": "number", "required": True},
            {"field": "itemCount", "label": "学员人数", "type": "number", "required": True},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True},
    }
    definition = ApprovalDefinition(
        code="FINANCE_APPRAISAL_FEE_APPROVAL",
        name="鉴定费支出审批",
        biz_type="finance_appraisal_fee",
        category="finance",
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(definition)
    db.flush()
    version = ApprovalDefinitionVersion(
        definition_id=definition.id,
        version_no=1,
        status="PUBLISHED",
        dsl_json=dsl_json,
        variables_schema=dsl_json["variables"],
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(version)
    db.flush()
    definition.current_version_id = version.id
    db.add(definition)
    db.commit()


def _seed_paid_appraisal_order(db, *, order_no: str, student_no: str, subject_id: int, subject_name: str, fee_amount: float, exam_site: str) -> COrder:
    """Seed one paid order that can apply for appraisal fee payout."""
    product = CourseProduct(
        product_name=f"{student_no}测试产品",
        product_code=f"CP{student_no[-6:]}",
        certificate_id=1,
        product_type="FIRE_OPERATOR",
        sales_channel="ONLINE",
        sale_price=1280,
        base_price=1280,
        original_price=1280,
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(product)
    db.flush()
    db.add(
        CourseProductFeeComponent(
            product_id=product.id,
            component_code=f"JDF{student_no[-6:]}",
            component_name="鉴定费",
            component_type="APPRAISAL_FEE",
            amount=295,
            payable_required=True,
            payable_type="APPRAISAL_FEE",
            status="ACTIVE",
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
    )
    db.flush()
    customer = Customer(
        customer_name=f"{student_no}客户",
        phone=f"138{subject_id:02d}{len(order_no):06d}"[:11],
        owner_id=1,
        status="DEAL",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    student = Student(
        student_no=student_no,
        student_name=f"{student_no}学员",
        phone=f"139{subject_id:02d}{len(order_no):06d}"[:11],
        owner_id=1,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add_all([customer, student])
    db.flush()
    order = COrder(
        order_no=order_no,
        customer_id=customer.id,
        student_id=student.id,
        owner_id=1,
        customer_name=student.student_name,
        phone=student.phone,
        product_id=product.id,
        product_name=product.product_name,
        amount=1280,
        paid_amount=1280,
        payment_status="PAID",
        status="PAID",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(order)
    db.flush()
    db.add_all(
        [
            CPaymentOrder(
                payment_no=f"PO{order_no}",
                order_id=order.id,
                business_subject_id=subject_id,
                business_subject_name=subject_name,
                business_subject_snapshot={"id": subject_id, "subjectName": subject_name},
                provider="CHINAUMS",
                channel="BILLS_QR",
                bill_no=f"BILL{order_no}",
                bill_date="2026-06-22",
                qr_code_id=f"QR{order_no}",
                bill_qrcode="https://example.test/pay",
                amount_cent=128000,
                status="PAID",
                paid_at=datetime.now(UTC),
                created_by=1,
                updated_by=1,
            ),
            COrderFeeItem(
                order_id=order.id,
                product_id=product.id,
                component_code="APPRAISAL_FEE",
                component_name="鉴定费",
                component_type="APPRAISAL_FEE",
                amount=fee_amount,
                paid_amount=fee_amount,
                payable_required=True,
                payable_type="APPRAISAL_FEE",
                payable_status="PENDING",
                payout_limit=1,
                payout_count=0,
                payout_status="NONE",
                owner_id=1,
                is_deleted=False,
                created_by=1,
                updated_by=1,
            ),
            EducationExamArrangement(
                order_id=order.id,
                student_id=student.id,
                round_no=1,
                payment_no=1,
                attempt_no=1,
                makeup_type="NORMAL",
                registration_status="SHORTLISTED",
                is_shortlisted=True,
                exam_site=exam_site,
                created_by=1,
                updated_by=1,
            ),
        ]
    )
    db.commit()
    return order


def test_paid_order_grants_booking_entitlement_from_offline_delivery_sku() -> None:
    """Verify paid orders grant booking rights from OFFLINE_BOOKING delivery SKUs."""
    db = _make_db()
    try:
        user = _seed_user(db)
        product = CourseProduct(
            product_name="可线下约课产品",
            product_code="CPBOOK5",
            certificate_id=1,
            product_type="CERT_SERVICE",
            sales_channel="ONLINE",
            sale_price=1280,
            base_price=1280,
            original_price=1280,
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        sku = CourseSku(
            sku_code="SKUCERTKXXYK5CBOOK",
            sku_name="可线下约课5次",
            category="CERT_SERVICE",
            delivery_template="OFFLINE_BOOKING",
            activation_rule_type="OFFLINE_BOOKING",
            activation_rule_config={"bookingLimitType": "LIMITED", "bookingLimitCount": 5},
            resource_refs=[],
            sale_mode="BUNDLE_ONLY",
            base_price=0,
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        customer = Customer(
            customer_name="约课权益客户",
            phone="13800001009",
            owner_id=user.id,
            status="DEAL",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([product, sku, customer])
        db.flush()
        db.add(
            CourseProductSku(
                product_id=product.id,
                sku_id=sku.id,
                quantity=1,
                status="ACTIVE",
                created_by=user.id,
                updated_by=user.id,
            )
        )
        order = COrder(
            order_no="ORDERBOOK5",
            customer_id=customer.id,
            owner_id=user.id,
            customer_name=customer.customer_name,
            phone=customer.phone,
            product_id=product.id,
            product_name=product.product_name,
            amount=1280,
            paid_amount=1280,
            payment_status="PAID",
            status="PAID",
            paid_at=datetime.now(UTC).isoformat(),
            order_effect_status="VALID",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(order)
        db.flush()

        student = ensure_c_order_effective_side_effects(db, order, user, source="PAYMENT_PAID")
        db.commit()

        entitlement = db.query(StudentBookingEntitlement).filter(StudentBookingEntitlement.order_id == order.id).one()
        assert student is not None
        assert entitlement.student_id == student.id
        assert entitlement.total_count == 5
        assert entitlement.status == "ACTIVE"
    finally:
        db.close()


def test_local_payment_status_does_not_call_gateway(monkeypatch) -> None:
    """Verify status polling only reads local data."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        _FakeChinaumsClient.post_called = 0
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = get_chinaums_payment_status(db, ChinaumsPaymentSyncRequest.model_validate({"orderId": order.id}), user)

        assert result["status"] == "QR_CREATED"
        assert result["billQRCode"] == "https://example.test/pay"
        assert _FakeChinaumsClient.post_called == 0
    finally:
        db.close()


def test_create_qrcode_uses_timestamp_expire_time_and_fallback_url(monkeypatch) -> None:
    """Verify qrcode creation sends Chinaums timestamp fields and returns a usable payment link."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_payment_config(db)
        order, payment_order = _seed_payment_order(db)
        payment_order.status = "CLOSED"
        payment_order.bill_qrcode = None
        db.commit()
        _FakeChinaumsClient.response = {"errCode": "SUCCESS"}
        _FakeChinaumsClient.post_called = 0
        _FakeChinaumsClient.last_payload = None
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = create_chinaums_payment_qrcode(db, ChinaumsBillQrCodeCreateRequest.model_validate({"orderId": order.id, "expireMinutes": 30}), user)

        assert _FakeChinaumsClient.post_called == 1
        assert _FakeChinaumsClient.last_path == "/v1/netpay/bills/get-qrcode"
        assert isinstance(_FakeChinaumsClient.last_payload["expireTime"], str)
        assert len(str(_FakeChinaumsClient.last_payload["expireTime"])) == 19
        assert _FakeChinaumsClient.last_payload["returnUrl"] == "https://fns.hlxfjy.cn/"
        assert _FakeChinaumsClient.last_payload["totalAmount"] == 1
        assert result["billQRCode"].startswith("https://qr-test2.chinaums.com/bills/qrCode.do?id=")
        assert result["billQRCode"].endswith(str(_FakeChinaumsClient.last_payload["qrCodeId"]))
    finally:
        db.close()


def test_create_qrcode_reuses_active_order_after_sequence_lock(monkeypatch) -> None:
    """Verify duplicate qrcode requests reuse the payment order created by the first request."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_payment_config(db)
        order, payment_order = _seed_payment_order(db)
        payment_order.request_payload = {"returnUrl": "https://fns.hlxfjy.cn/"}
        payment_order.amount_cent = 1
        payment_order.expire_at = datetime.now() + timedelta(minutes=30)
        db.commit()
        active_results = [None, payment_order]
        locks: list[tuple[str, str]] = []
        _FakeChinaumsClient.response = {"errCode": "SUCCESS", "billQRCode": "https://pay.example/new"}
        _FakeChinaumsClient.post_called = 0
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)
        monkeypatch.setattr("app.services.chinaums_pay._active_payment_order", lambda *_args, **_kwargs: active_results.pop(0))
        monkeypatch.setattr("app.services.chinaums_pay._lock_biz_no_sequence", lambda _db, _model, field_name, prefix: locks.append((field_name, prefix)))

        result = create_chinaums_payment_qrcode(db, ChinaumsBillQrCodeCreateRequest.model_validate({"orderId": order.id, "expireMinutes": 30}), user)

        assert result["paymentOrderId"] == payment_order.id
        assert result["paymentNo"] == payment_order.payment_no
        assert result["billQRCode"] == payment_order.bill_qrcode
        assert result["amountCent"] == 1
        assert locks == [("payment_no", "PO")]
        assert _FakeChinaumsClient.post_called == 0
    finally:
        db.close()


def test_create_qrcode_prefers_order_bound_business_subject(monkeypatch) -> None:
    """Verify an order-bound subject is reused when creating a Chinaums payment QR code."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_business_subject(db, 12, "重庆瀚联科技有限公司")
        _seed_business_subject(db, 13, "重庆锦辉职业培训学校")
        _seed_payment_config(db, 12)
        _seed_payment_config(db, 13)
        order, payment_order = _seed_payment_order(db)
        order.payment_business_subject_id = 12
        order.payment_business_subject_name = "重庆瀚联科技有限公司"
        order.payment_business_subject_snapshot = {"id": 12, "subjectName": "重庆瀚联科技有限公司"}
        payment_order.status = "CLOSED"
        payment_order.bill_qrcode = None
        db.add(order)
        db.commit()
        _FakeChinaumsClient.response = {"errCode": "SUCCESS", "billQRCode": "https://pay.example/new"}
        _FakeChinaumsClient.post_called = 0
        _FakeChinaumsClient.last_payload = None
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = create_chinaums_payment_qrcode(db, ChinaumsBillQrCodeCreateRequest.model_validate({"orderId": order.id, "expireMinutes": 30}), user)

        assert _FakeChinaumsClient.post_called == 1
        assert _FakeChinaumsClient.last_payload["totalAmount"] == 1
        assert result["paymentOrderId"] != payment_order.id
        assert result["billQRCode"] == "https://pay.example/new"
        assert db.query(CPaymentOrder).filter(CPaymentOrder.id == result["paymentOrderId"]).one().business_subject_id == 12
    finally:
        db.close()


def test_create_qrcode_prefers_requested_business_subject(monkeypatch) -> None:
    """Verify an explicitly requested payment subject overrides stale order subject data."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_business_subject(db, 12, "公共学校")
        _seed_business_subject(db, 13, "重庆锦辉职业培训学校")
        public_config = _seed_payment_config(db, 12)
        _seed_payment_config(db, 13)
        order, payment_order = _seed_payment_order(db, order_amount=1680)
        order.payment_business_subject_id = 13
        order.payment_business_subject_name = "重庆锦辉职业培训学校"
        order.payment_business_subject_snapshot = {"id": 13, "subjectName": "重庆锦辉职业培训学校"}
        payment_order.status = "CLOSED"
        payment_order.bill_qrcode = None
        db.add(order)
        db.commit()
        _FakeChinaumsClient.response = {"errCode": "SUCCESS", "billQRCode": "https://pay.example/public-school"}
        _FakeChinaumsClient.post_called = 0
        _FakeChinaumsClient.last_payload = None
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = create_chinaums_payment_qrcode(
            db,
            ChinaumsBillQrCodeCreateRequest.model_validate({"orderId": order.id, "businessSubjectId": 12, "amountCent": 68000, "expireMinutes": 30}),
            user,
        )

        created = db.query(CPaymentOrder).filter(CPaymentOrder.id == result["paymentOrderId"]).one()
        db.refresh(order)
        assert _FakeChinaumsClient.post_called == 1
        assert _FakeChinaumsClient.last_payload["totalAmount"] == 68000
        assert created.business_subject_id == 12
        assert created.business_subject_name == "公共学校"
        assert created.payment_config_id == public_config.id
        assert order.payment_business_subject_id == 12
        assert order.payment_business_subject_name == "公共学校"
    finally:
        db.close()


def test_create_qrcode_uses_receipt_account_subject_for_tail_payment(monkeypatch) -> None:
    """Verify a partial bank-transfer order uses its receipt-account subject for tail online payment."""
    db = _make_db()
    try:
        user = _seed_user(db)
        receipt_account = _seed_receipt_account(db, 12, "公共学校", account_name="公共学校：公对公")
        payment_config = _seed_payment_config(db, 12)
        order, payment_order = _seed_payment_order(db, order_amount=1680)
        order.paid_amount = Decimal("1000.00")
        order.payment_status = "PARTIAL"
        order.status = "PARTIAL_PAID"
        order.payment_business_subject_id = None
        order.payment_business_subject_name = None
        order.payment_business_subject_snapshot = None
        order.receipt_account_id = receipt_account.id
        order.receipt_account_snapshot = {
            "id": receipt_account.id,
            "accountName": receipt_account.account_name,
            "businessSubjectId": 12,
            "businessSubjectName": "公共学校",
        }
        payment_order.status = "CLOSED"
        payment_order.bill_qrcode = None
        db.add(order)
        db.commit()
        _FakeChinaumsClient.response = {"errCode": "SUCCESS", "billQRCode": "https://pay.example/public-school-tail"}
        _FakeChinaumsClient.post_called = 0
        _FakeChinaumsClient.last_payload = None
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = create_chinaums_payment_qrcode(
            db,
            ChinaumsBillQrCodeCreateRequest.model_validate({"orderId": order.id, "amountCent": 68000, "expireMinutes": 30}),
            user,
        )

        created = db.query(CPaymentOrder).filter(CPaymentOrder.id == result["paymentOrderId"]).one()
        db.refresh(order)
        assert _FakeChinaumsClient.post_called == 1
        assert _FakeChinaumsClient.last_payload["totalAmount"] == 68000
        assert created.business_subject_id == 12
        assert created.business_subject_name == "公共学校"
        assert created.payment_config_id == payment_config.id
        assert order.payment_business_subject_id == 12
        assert order.payment_business_subject_name == "公共学校"
    finally:
        db.close()


def test_create_qrcode_resolves_legacy_receipt_account_snapshot_id(monkeypatch) -> None:
    """Verify legacy orders resolve the payment subject through receipt account id in snapshot."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_business_subject(db, 13, "重庆锦辉职业培训学校")
        receipt_account = _seed_receipt_account(db, 12, "公共学校", account_name="公共学校：扫码支付")
        payment_config = _seed_payment_config(db, 12)
        _seed_payment_config(db, 13)
        order, payment_order = _seed_payment_order(db, order_amount=1680)
        order.paid_amount = Decimal("1000.00")
        order.payment_status = "PARTIAL"
        order.status = "PARTIAL_PAID"
        order.payment_business_subject_id = 13
        order.payment_business_subject_name = "重庆锦辉职业培训学校"
        order.payment_business_subject_snapshot = {"id": 13, "subjectName": "重庆锦辉职业培训学校"}
        order.receipt_account_id = None
        order.receipt_account_snapshot = {
            "id": receipt_account.id,
            "accountName": receipt_account.account_name,
            "accountNoMasked": receipt_account.account_no_masked,
            "accountType": "BANK",
        }
        payment_order.status = "CLOSED"
        payment_order.bill_qrcode = None
        db.add(order)
        db.commit()
        _FakeChinaumsClient.response = {"errCode": "SUCCESS", "billQRCode": "https://pay.example/public-school-legacy"}
        _FakeChinaumsClient.post_called = 0
        _FakeChinaumsClient.last_payload = None
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = create_chinaums_payment_qrcode(
            db,
            ChinaumsBillQrCodeCreateRequest.model_validate({"orderId": order.id, "amountCent": 68000, "expireMinutes": 30}),
            user,
        )

        created = db.query(CPaymentOrder).filter(CPaymentOrder.id == result["paymentOrderId"]).one()
        db.refresh(order)
        assert _FakeChinaumsClient.post_called == 1
        assert created.business_subject_id == 12
        assert created.business_subject_name == "公共学校"
        assert created.payment_config_id == payment_config.id
        assert order.payment_business_subject_id == 12
        assert order.payment_business_subject_name == "公共学校"
    finally:
        db.close()


def test_create_qrcode_reports_unsupported_receipt_subject() -> None:
    """Verify receipt-account subjects without payment config do not fall back to the default config."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_payment_config(db, 13)
        receipt_account = _seed_receipt_account(db, 12, "重庆瀚联科技有限公司", account_name="瀚联：扫码支付")
        order, payment_order = _seed_payment_order(db, order_amount=1680)
        order.paid_amount = Decimal("1000.00")
        order.payment_status = "PARTIAL"
        order.status = "PARTIAL_PAID"
        order.receipt_account_id = receipt_account.id
        order.receipt_account_snapshot = {
            "id": receipt_account.id,
            "accountName": receipt_account.account_name,
            "accountNoMasked": receipt_account.account_no_masked,
        }
        payment_order.status = "CLOSED"
        payment_order.bill_qrcode = None
        db.add(order)
        db.commit()

        with pytest.raises(AppError) as exc_info:
            create_chinaums_payment_qrcode(
                db,
                ChinaumsBillQrCodeCreateRequest.model_validate({"orderId": order.id, "amountCent": 68000, "expireMinutes": 30}),
                user,
            )

        assert exc_info.value.code == "CHINAUMS-PAY-CONFIG-001"
        assert "主体【重庆瀚联科技有限公司】不支持在线支付" in exc_info.value.message
        assert db.query(CPaymentOrder).filter(CPaymentOrder.order_id == order.id, CPaymentOrder.business_subject_id == 13, CPaymentOrder.status == "QR_CREATED").count() == 0
    finally:
        db.close()


def test_check_qrcode_support_reports_unsupported_subject_without_creating_order() -> None:
    """Verify payment support check fails early without creating a payment order."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_payment_config(db, 13)
        receipt_account = _seed_receipt_account(db, 12, "重庆瀚联科技有限公司", account_name="瀚联：扫码支付")
        order, payment_order = _seed_payment_order(db, order_amount=1680)
        order.paid_amount = Decimal("1000.00")
        order.payment_status = "PARTIAL"
        order.status = "PARTIAL_PAID"
        order.receipt_account_id = receipt_account.id
        order.receipt_account_snapshot = {
            "id": receipt_account.id,
            "accountName": receipt_account.account_name,
            "accountNoMasked": receipt_account.account_no_masked,
        }
        payment_order.status = "CLOSED"
        payment_order.bill_qrcode = None
        db.add(order)
        db.commit()

        with pytest.raises(AppError) as exc_info:
            check_chinaums_payment_qrcode_support(
                db,
                ChinaumsBillQrCodeCreateRequest.model_validate({"orderId": order.id, "amountCent": 68000, "expireMinutes": 30}),
                user,
            )

        assert exc_info.value.code == "CHINAUMS-PAY-CONFIG-001"
        assert "主体【重庆瀚联科技有限公司】不支持在线支付" in exc_info.value.message
        assert db.query(CPaymentOrder).filter(CPaymentOrder.order_id == order.id, CPaymentOrder.status == "QR_CREATED").count() == 0
    finally:
        db.close()


def test_create_qrcode_ignores_active_order_when_test_amount_changes(monkeypatch) -> None:
    """Verify online test amount creates a fresh QR order instead of reusing old full-amount QR."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_payment_config(db)
        order, old_payment_order = _seed_payment_order(db)
        old_payment_order.request_payload = {"returnUrl": "http://old.example/payment/result"}
        db.commit()
        _FakeChinaumsClient.response = {"errCode": "SUCCESS", "billQRCode": "https://pay.example/new"}
        _FakeChinaumsClient.post_called = 0
        _FakeChinaumsClient.last_payload = None
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = create_chinaums_payment_qrcode(db, ChinaumsBillQrCodeCreateRequest.model_validate({"orderId": order.id, "expireMinutes": 30}), user)

        assert _FakeChinaumsClient.post_called == 1
        assert _FakeChinaumsClient.last_payload["totalAmount"] == 1
        assert result["paymentOrderId"] != old_payment_order.id
        assert result["billQRCode"] == "https://pay.example/new"
    finally:
        db.close()


def test_create_appraisal_advance_qrcode_uses_source_order_payment_subject(monkeypatch) -> None:
    """Verify advance payment QR uses the source order's payment subject."""
    db = _make_db()
    try:
        user = _seed_user(db)
        payment_config = _seed_payment_config(db, subject_id=2)
        customer = Customer(customer_name="张三", phone="13800138000", owner_id=1, status="DEAL", is_deleted=False, created_by=1, updated_by=1)
        db.add(customer)
        db.flush()
        source_order = COrder(
            order_no="CO202606220001",
            customer_id=customer.id,
            owner_id=1,
            customer_name=customer.customer_name,
            phone=customer.phone,
            product_id=1,
            product_name="消防设施操作员精品班",
            amount=1280,
            paid_amount=1280,
            payment_status="PAID",
            status="PAID",
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
        db.add(source_order)
        db.flush()
        payment_order = CPaymentOrder(
            payment_no="PO202606220001",
            order_id=source_order.id,
            business_subject_id=2,
            business_subject_name="支付主体2",
            business_subject_snapshot={"id": 2, "subjectName": "支付主体2"},
            payment_config_id=1,
            payment_config_snapshot=_payment_config_snapshot(2, 1),
            provider="CHINAUMS",
            channel="BILLS_QR",
            bill_no="MSG202606220001",
            bill_date="2026-06-22",
            qr_code_id="qr001",
            bill_qrcode="https://example.test/pay",
            amount_cent=128000,
            status="PAID",
            expire_at=datetime.now(UTC) + timedelta(minutes=30),
            created_by=1,
            updated_by=1,
        )
        db.add(payment_order)
        db.commit()
        advance_payment_id = _seed_appraisal_advance_payment(db, source_order=source_order)
        _FakeChinaumsClient.response = {"errCode": "SUCCESS", "billQRCode": "https://pay.example/advance"}
        _FakeChinaumsClient.post_called = 0
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = create_appraisal_fee_advance_payment_qrcode(db, advance_payment_id, ChinaumsBillQrCodeCreateRequest.model_validate({"expireMinutes": 30}), user)

        assert _FakeChinaumsClient.post_called == 1
        assert result["billQRCode"] == "https://pay.example/advance"
        created = db.query(CPaymentOrder).filter(CPaymentOrder.target_id == advance_payment_id).one()
        assert created.business_subject_id == 2
        assert created.payment_config_id == payment_config.id
    finally:
        get_settings.cache_clear()
        db.close()


def test_create_appraisal_advance_qrcode_uses_source_order_receipt_account_subject(monkeypatch) -> None:
    """Verify advance payment QR can resolve subject from the source order receipt account."""
    db = _make_db()
    try:
        user = _seed_user(db)
        payment_config = _seed_payment_config(db, subject_id=4)
        receipt_account = SystemReceiptAccount(
            business_subject_id=4,
            business_subject_name="支付主体4",
            business_subject_snapshot={"id": 4, "subjectName": "支付主体4"},
            account_name="主体4收款账户",
            bank_name="测试银行",
            account_no="100000000004",
            account_no_masked="0004",
            account_type="BANK",
            status="ACTIVE",
            is_default=False,
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
        customer = Customer(customer_name="张三", phone="13800138000", owner_id=1, status="DEAL", is_deleted=False, created_by=1, updated_by=1)
        db.add_all([receipt_account, customer])
        db.flush()
        source_order = COrder(
            order_no="CO202606220003",
            customer_id=customer.id,
            owner_id=1,
            customer_name=customer.customer_name,
            phone=customer.phone,
            product_id=1,
            product_name="消防设施操作员精品班",
            amount=1280,
            paid_amount=1280,
            payment_status="PAID",
            status="PAID",
            deal_pay_method="BANK_TRANSFER",
            receipt_account_id=receipt_account.id,
            receipt_account_snapshot={
                "id": receipt_account.id,
                "accountName": receipt_account.account_name,
                "businessSubjectId": 4,
                "businessSubjectName": "支付主体4",
            },
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
        db.add(source_order)
        db.commit()
        advance_payment_id = _seed_appraisal_advance_payment(db, source_order=source_order, advance_no="AFAP202606220003")
        _FakeChinaumsClient.response = {"errCode": "SUCCESS", "billQRCode": "https://pay.example/advance-receipt"}
        _FakeChinaumsClient.post_called = 0
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = create_appraisal_fee_advance_payment_qrcode(db, advance_payment_id, ChinaumsBillQrCodeCreateRequest.model_validate({"expireMinutes": 30}), user)

        assert _FakeChinaumsClient.post_called == 1
        assert result["billQRCode"] == "https://pay.example/advance-receipt"
        created = db.query(CPaymentOrder).filter(CPaymentOrder.target_id == advance_payment_id).one()
        assert created.business_subject_id == 4
        assert created.payment_config_id == payment_config.id
    finally:
        get_settings.cache_clear()
        db.close()


def test_create_appraisal_advance_qrcode_errors_when_source_subject_missing_payment_config(monkeypatch) -> None:
    """Verify advance payment QR fails clearly when the source payment subject has no online config."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_business_subject(db, 3, "支付主体3")
        customer = Customer(customer_name="张三", phone="13800138000", owner_id=1, status="DEAL", is_deleted=False, created_by=1, updated_by=1)
        db.add(customer)
        db.flush()
        source_order = COrder(
            order_no="CO202606220002",
            customer_id=customer.id,
            owner_id=1,
            customer_name=customer.customer_name,
            phone=customer.phone,
            product_id=1,
            product_name="消防设施操作员精品班",
            amount=1280,
            paid_amount=1280,
            payment_status="PAID",
            status="PAID",
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
        db.add(source_order)
        db.flush()
        payment_order = CPaymentOrder(
            payment_no="PO202606220002",
            order_id=source_order.id,
            business_subject_id=3,
            business_subject_name="支付主体3",
            business_subject_snapshot={"id": 3, "subjectName": "支付主体3"},
            provider="CHINAUMS",
            channel="BILLS_QR",
            bill_no="MSG202606220002",
            bill_date="2026-06-22",
            qr_code_id="qr002",
            bill_qrcode="https://example.test/pay",
            amount_cent=128000,
            status="PAID",
            expire_at=datetime.now(UTC) + timedelta(minutes=30),
            created_by=1,
            updated_by=1,
        )
        db.add(payment_order)
        db.commit()
        advance_payment_id = _seed_appraisal_advance_payment(db, source_order=source_order, advance_no="AFAP202606220002")
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        with pytest.raises(AppError, match="未配置启用的在线支付参数|请先到主体管理配置"):
            create_appraisal_fee_advance_payment_qrcode(db, advance_payment_id, ChinaumsBillQrCodeCreateRequest.model_validate({"expireMinutes": 30}), user)
    finally:
        get_settings.cache_clear()
        db.close()


def test_appraisal_fee_application_groups_by_payment_subject_and_site() -> None:
    """Verify batch appraisal fee payout preview and creation are grouped by payment subject."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_business_subject(db, 21, "重庆瀚联主体")
        _seed_business_subject(db, 22, "重庆锦辉主体")
        _seed_appraisal_fee_approval_definition(db)
        order_a = _seed_paid_appraisal_order(
            db,
            order_no="CO202606220101",
            student_no="ST202606220101",
            subject_id=21,
            subject_name="重庆瀚联主体",
            fee_amount=290,
            exam_site="江北鉴定站",
        )
        order_b = _seed_paid_appraisal_order(
            db,
            order_no="CO202606220102",
            student_no="ST202606220102",
            subject_id=22,
            subject_name="重庆锦辉主体",
            fee_amount=310,
            exam_site="沙坪坝鉴定站",
        )

        preview = preview_finance_appraisal_fee_application(db, user, [order_a.id, order_b.id])

        assert preview["eligibleCount"] == 2
        assert preview["totalAmount"] == 590.0
        group_by_subject = {item["businessSubjectId"]: item for item in preview["businessSubjectGroups"]}
        assert set(group_by_subject) == {21, 22}
        assert group_by_subject[21]["businessSubjectName"] == "重庆瀚联主体"
        assert group_by_subject[21]["siteSummaries"] == [{"examSite": "江北鉴定站", "totalAmount": 295.0, "itemCount": 1}]
        assert group_by_subject[22]["siteSummaries"] == [{"examSite": "沙坪坝鉴定站", "totalAmount": 295.0, "itemCount": 1}]

        result = create_finance_appraisal_fee_application_from_orders(
            db,
            user,
            order_ids=[order_a.id, order_b.id],
            appraisal_org_name="重庆鉴定中心",
            apply_reason="批量申请鉴定费支出",
        )

        assert result["applicationCount"] == 2
        assert result["totalAmount"] == 590.0
        applications = db.query(FinanceAppraisalFeeApplication).order_by(FinanceAppraisalFeeApplication.business_subject_id.asc()).all()
        assert [item.business_subject_id for item in applications] == [21, 22]
        assert [float(item.total_amount) for item in applications] == [295.0, 295.0]
        instances = db.query(ApprovalInstance).order_by(ApprovalInstance.biz_id.asc()).all()
        assert len(instances) == 2
        assert {item.variables_json["businessSubjectId"] for item in instances} == {21, 22}
        assert {item.snapshot_json["businessSubjectName"] for item in instances} == {"重庆瀚联主体", "重庆锦辉主体"}
        assert all(item.snapshot_json["siteSummaries"] for item in instances)
        assert all("鉴定费支出申请" in item.title and "¥" in item.title for item in instances)
    finally:
        db.close()


def test_appraisal_fee_application_uses_config_amount_over_legacy_snapshot_amount() -> None:
    """Verify appraisal payout amount uses current product config instead of duplicated legacy fee item amount."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_business_subject(db, 23, "重庆锦辉职业培训学校")
        _seed_appraisal_fee_approval_definition(db)
        order = _seed_paid_appraisal_order(
            db,
            order_no="CO202606230101",
            student_no="ST202606230101",
            subject_id=23,
            subject_name="重庆锦辉职业培训学校",
            fee_amount=590,
            exam_site="巴南鉴定站",
        )

        preview = preview_finance_appraisal_fee_application(db, user, [order.id])

        assert preview["eligibleCount"] == 1
        assert preview["totalAmount"] == 295.0
        assert preview["eligibleItems"][0]["feeAmount"] == 295.0

        result = create_finance_appraisal_fee_application_from_orders(db, user, order_ids=[order.id])

        assert result["totalAmount"] == 295.0
        application = db.query(FinanceAppraisalFeeApplication).one()
        assert float(application.total_amount) == 295.0
        assert result["applications"][0]["items"][0]["feeAmount"] == 295.0
    finally:
        db.close()


def test_invoice_order_candidate_resolves_subject_from_ledger_receipt_account() -> None:
    """Verify order invoice subject comes from ledger receipt account settings."""
    db = _make_db()
    try:
        _seed_business_subject(db, 12, "重庆瀚联科技有限公司")
        _seed_business_subject(db, 13, "重庆锦辉职业培训学校")
        user = _seed_user(db)
        _seed_invoice_approval_definition(db, user.id)
        db.add_all(
            [
                SystemReceiptAccount(
                    business_subject_id=12,
                    business_subject_name="重庆瀚联科技有限公司",
                    business_subject_snapshot={"id": 12, "subjectName": "重庆瀚联科技有限公司"},
                    account_name="瀚联：扫码支付",
                    bank_name="测试银行",
                    account_no="100000000001",
                    account_no_masked="A1",
                    account_type="BANK",
                    status="ACTIVE",
                    is_deleted=False,
                    created_by=1,
                    updated_by=1,
                ),
                SystemReceiptAccount(
                    business_subject_id=13,
                    business_subject_name="重庆锦辉职业培训学校",
                    business_subject_snapshot={"id": 13, "subjectName": "重庆锦辉职业培训学校"},
                    account_name="锦辉：扫码支付",
                    bank_name="测试银行",
                    account_no="100000000002",
                    account_no_masked="A2",
                    account_type="BANK",
                    status="ACTIVE",
                    is_deleted=False,
                    created_by=1,
                    updated_by=1,
                ),
            ]
        )
        customer = Customer(customer_name="张三", phone="13800138000", owner_id=1, status="DEAL", is_deleted=False, created_by=1, updated_by=1)
        db.add(customer)
        db.flush()
        order = COrder(
            order_no="CO202606180001",
            customer_id=customer.id,
            owner_id=1,
            customer_name=customer.customer_name,
            phone=customer.phone,
            product_id=1,
            product_name="消防设施操作员精品班",
            amount=8800,
            paid_amount=8800,
            payment_status="PAID",
            status="PAID",
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
        db.add(order)
        db.flush()
        ledger_hanlian = FinanceFundLedger(
            ledger_no="FL001",
            direction="INCOME",
            amount=1000,
            occurred_at=datetime.now(UTC),
            biz_type="C_ORDER_PAYMENT",
            source_table="legacy_payment_ledger",
            source_no="R1",
            order_id=order.id,
            counterparty_name="A",
            pay_method="LEGACY",
            pay_channel="瀚联：扫码支付",
            account_name="瀚联：扫码支付",
            account_no_masked="A1",
            match_status="MATCHED",
            confirm_status="CONFIRMED",
            settled_amount=1000,
            unsettled_amount=0,
            owner_id=1,
            created_by=1,
            updated_by=1,
            remark="ledger-1",
        )
        ledger_jinhui = FinanceFundLedger(
            ledger_no="FL002",
            direction="INCOME",
            amount=7800,
            occurred_at=datetime.now(UTC),
            biz_type="C_ORDER_PAYMENT",
            source_table="legacy_payment_ledger",
            source_no="R2",
            order_id=order.id,
            counterparty_name="B",
            pay_method="LEGACY",
            pay_channel="锦辉：扫码支付",
            account_name="锦辉：扫码支付",
            account_no_masked="A2",
            match_status="MATCHED",
            confirm_status="CONFIRMED",
            settled_amount=7800,
            unsettled_amount=0,
            owner_id=1,
            created_by=1,
            updated_by=1,
            remark="ledger-2",
        )
        db.add_all([ledger_hanlian, ledger_jinhui])
        db.commit()

        candidates, total = list_finance_invoice_order_candidates(db, user, order_ids=[order.id])
        assert total == 1
        assert len(candidates) == 2
        subject_by_ledger = {item["ledgerNo"]: item["businessSubjectName"] for item in candidates}
        assert subject_by_ledger["FL001"] == "重庆瀚联科技有限公司"
        assert subject_by_ledger["FL002"] == "重庆锦辉职业培训学校"

        mixed_payload = {
            "applicationMode": "SINGLE",
            "titleType": "PERSONAL",
            "invoiceTitle": "张三",
            "invoiceType": "NORMAL",
            "personIdNo": "110101199001011234",
            "items": [
                {"orderId": order.id, "fundLedgerId": ledger_hanlian.id, "requestedAmount": 1000},
                {"orderId": order.id, "fundLedgerId": ledger_jinhui.id, "requestedAmount": 7800},
            ],
        }
        with pytest.raises(AppError, match="支付主体不一致|主体不一致"):
            submit_finance_invoice_order_approval_request(db, FinanceInvoiceOrderApprovalSubmitRequest.model_validate(mixed_payload), user)

        payload = {
            "applicationMode": "SINGLE",
            "titleType": "PERSONAL",
            "invoiceTitle": "张三",
            "invoiceType": "NORMAL",
            "personIdNo": "110101199001011234",
            "advanceReason": "测试提前开票",
            "items": [{"orderId": order.id, "fundLedgerId": ledger_jinhui.id, "requestedAmount": 7800}],
        }
        result = submit_finance_invoice_order_approval_request(db, FinanceInvoiceOrderApprovalSubmitRequest.model_validate(payload), user)
        assert result["invoiceSubjectName"] == "重庆锦辉职业培训学校"
    finally:
        db.close()


def test_submit_invoice_approval_request_keeps_selected_candidates_initialized() -> None:
    """Verify order invoice submission no longer crashes on selected candidates lookup."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        _seed_business_subject(db, 1, "支付主体1")
        _seed_invoice_approval_definition(db, user.id)
        payload = FinanceInvoiceOrderApprovalSubmitRequest.model_validate(
            {
                "applicationMode": "SINGLE",
                "titleType": "PERSONAL",
                "invoiceTitle": "张三",
                "invoiceType": "NORMAL",
                "personIdNo": "110101199001011234",
                "items": [{"orderId": order.id, "requestedAmount": 100}],
                "buyerMobile": "13800138000",
                "advanceReason": "测试提前开票",
            }
        )

        result = submit_finance_invoice_order_approval_request(db, payload, user)

        assert result["sourceNo"] == order.order_no
        assert result["invoiceSubjectName"] == "支付主体1"
    finally:
        db.close()


def test_student_invoice_resubmit_reuses_rejected_request_no() -> None:
    """Verify rejected student invoice resubmission keeps the original request number."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _grant_permissions(db, user, "crm:c-deal:invoice-apply")
        _seed_invoice_approval_definition(db, user.id)
        _seed_business_subject(db, 1, "支付主体1")
        student = Student(
            student_no="STU202607100001",
            student_name="张三",
            phone="13800138000",
            student_status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        customer = Customer(
            customer_name="张三",
            phone=student.phone,
            owner_id=user.id,
            status="DEAL",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([student, customer])
        db.flush()
        order = COrder(
            order_no="CO202607100001",
            customer_id=customer.id,
            student_id=student.id,
            owner_id=user.id,
            customer_name=customer.customer_name,
            phone=customer.phone,
            product_id=1,
            product_name="消防设施操作员精品班",
            amount=1000,
            paid_amount=1000,
            payment_status="PAID",
            status="PAID",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(order)
        db.flush()
        request = FinanceInvoiceApprovalRequest(
            request_no="KPSQ202607100001",
            application_mode="SINGLE",
            source_type="C_ORDER",
            source_table="c_orders",
            source_id=order.id,
            source_no=order.order_no,
            order_id=order.id,
            customer_id=customer.id,
            student_id=student.id,
            invoice_title="旧抬头",
            title_type="PERSONAL",
            person_id_no="110101199001011234",
            invoice_type="NORMAL",
            buyer_email="old@example.com",
            buyer_mobile=student.phone,
            invoice_subject_id=1,
            invoice_subject_name="支付主体1",
            received_amount=1000,
            issued_amount=0,
            approving_amount=0,
            available_amount=1000,
            requested_amount=100,
            approval_status="APPROVAL_REJECTED",
            applicant_id=user.id,
            owner_id=user.id,
            source_snapshot={"tax": {"invoiceTitle": "旧抬头"}},
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
            remark="旧备注",
        )
        db.add(request)
        db.flush()
        db.add(
            FinanceInvoiceApprovalRequestItem(
                request_id=request.id,
                item_type="ORDER",
                source_table="c_orders",
                source_id=order.id,
                source_no=order.order_no,
                order_id=order.id,
                order_no=order.order_no,
                student_id=student.id,
                student_name_snapshot=student.student_name,
                phone_snapshot=student.phone,
                customer_id=customer.id,
                customer_name_snapshot=customer.customer_name,
                product_id=order.product_id,
                product_name_snapshot=order.product_name,
                received_amount=1000,
                issued_amount=0,
                approving_amount=0,
                available_amount=1000,
                requested_amount=100,
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.commit()

        result = resubmit_student_invoice_application(
            db,
            student,
            order.id,
            request.id,
            StudentInvoiceApplyRequest.model_validate(
                {
                    "invoiceTitle": "新抬头",
                    "titleType": "PERSONAL",
                    "personIdNo": "110101199001019999",
                    "buyerEmail": "new@example.com",
                    "invoiceContent": "培训费",
                    "requestedAmount": 300,
                }
            ),
        )

        db.refresh(request)
        assert result["applicationNo"] == "KPSQ202607100001"
        assert result["id"] == request.id
        assert request.request_no == "KPSQ202607100001"
        assert request.invoice_title == "新抬头"
        assert float(request.requested_amount) == 300
        assert request.approval_status in {"APPROVING", "APPROVED"}
        assert request.approval_instance_id is not None
        assert db.query(FinanceInvoiceApprovalRequest).count() == 1
    finally:
        db.close()


def test_unpaid_order_advance_invoice_uses_order_payment_subject() -> None:
    """Verify unpaid advance invoices can use the payment subject saved on the order."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_payment_order(db)
        db.delete(payment_order)
        _seed_business_subject(db, 1, "支付主体1")
        _seed_invoice_approval_definition(db, user.id)
        order.payment_business_subject_id = 1
        order.payment_business_subject_name = "支付主体1"
        order.payment_business_subject_snapshot = {"id": 1, "subjectName": "支付主体1"}
        db.add(order)
        db.commit()

        candidates, total = list_finance_invoice_order_candidates(db, user, order_ids=[order.id])
        assert total == 1
        assert candidates[0]["businessSubjectId"] == 1
        assert candidates[0]["businessSubjectName"] == "支付主体1"

        payload = FinanceInvoiceOrderApprovalSubmitRequest.model_validate(
            {
                "applicationMode": "SINGLE",
                "titleType": "PERSONAL",
                "invoiceTitle": "张三",
                "invoiceType": "NORMAL",
                "personIdNo": "110101199001011234",
                "buyerMobile": "13800138000",
                "advanceInvoice": True,
                "advanceReason": "未支付订单提前开票",
                "items": [{"orderId": order.id, "requestedAmount": 100}],
            }
        )

        result = submit_finance_invoice_order_approval_request(db, payload, user)

        assert result["invoiceSubjectName"] == "支付主体1"
    finally:
        db.close()


def test_approved_unpaid_order_advance_invoice_creates_receivable(monkeypatch) -> None:
    """Verify approved unpaid advance invoices create an order receivable."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_payment_order(db)
        db.delete(payment_order)
        _seed_business_subject(db, 1, "支付主体1")
        _seed_invoice_approval_definition(db, user.id)
        order.payment_business_subject_id = 1
        order.payment_business_subject_name = "支付主体1"
        order.payment_business_subject_snapshot = {"id": 1, "subjectName": "支付主体1"}
        db.add(order)
        db.commit()
        monkeypatch.setattr("app.services.invoice_platform_service.execute_auto_issue", lambda *_args, **_kwargs: None)
        payload = FinanceInvoiceOrderApprovalSubmitRequest.model_validate(
            {
                "applicationMode": "SINGLE",
                "titleType": "PERSONAL",
                "invoiceTitle": "张三",
                "invoiceType": "NORMAL",
                "personIdNo": "110101199001011234",
                "buyerMobile": "13800138000",
                "advanceInvoice": True,
                "advanceReason": "未支付订单提前开票",
                "items": [{"orderId": order.id, "requestedAmount": 100}],
            }
        )
        result = submit_finance_invoice_order_approval_request(db, payload, user)
        instance = db.query(ApprovalInstance).filter(ApprovalInstance.id == result["approvalInstanceId"]).one()

        handle_invoice_approval_finished(db, instance, "APPROVED", user)

        receivable = db.query(FinanceReceivable).filter(FinanceReceivable.order_id == order.id, FinanceReceivable.is_deleted.is_(False)).one()
        assert receivable.receivable_type == "C_ORDER"
        assert float(receivable.total_amount) == 1280.0
        assert float(receivable.outstanding_amount) == 1280.0
        assert receivable.status == "PENDING"
        assert receivable.approval_instance_id == instance.id
        assert receivable.source_snapshot["receivableTrigger"] == "ADVANCE_INVOICE_APPROVED"
        assert receivable.source_snapshot["invoiceRequestNo"] == result["requestNo"]
    finally:
        db.close()


def test_cancel_unpaid_invoiced_order_auto_red_flushes_and_closes_receivable(monkeypatch) -> None:
    """Verify canceling an unpaid invoiced order starts red-flush and closes receivable."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_payment_order(db)
        order.invoice_status = "INVOICED"
        application = FinanceInvoiceApplication(
            application_no="KP202607090001",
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
            invoice_amount=100,
            issued_amount=100,
            red_flushed_amount=0,
            status="ISSUED",
            invoice_no="INV202607090001",
            owner_id=order.owner_id,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        receivable = FinanceReceivable(
            receivable_no="FR202607090001",
            receivable_type="C_ORDER",
            source_table="c_orders",
            source_id=order.id,
            source_no=order.order_no,
            payer_type="CUSTOMER",
            payer_id=order.customer_id,
            payer_name=order.customer_name,
            customer_id=order.customer_id,
            order_id=order.id,
            total_amount=order.amount,
            received_amount=0,
            outstanding_amount=order.amount,
            status="PENDING",
            owner_id=order.owner_id,
            source_snapshot={"orderNo": order.order_no},
            payment_method=order.deal_pay_method,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([order, application, receivable])
        db.flush()
        db.add(
            FinanceInvoiceApplicationItem(
                application_id=application.id,
                item_type="ORDER",
                source_table="c_orders",
                source_id=order.id,
                source_no=order.order_no,
                order_id=order.id,
                order_no=order.order_no,
                customer_id=order.customer_id,
                customer_name_snapshot=order.customer_name,
                invoice_amount=100,
                issued_amount=100,
                red_flushed_amount=0,
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.commit()
        red_flush_calls: list[tuple[int, int]] = []

        def fake_execute_auto_red_flush(_db, red_application, adjustment, operator_id=None):
            red_flush_calls.append((red_application.id, adjustment.id))

        monkeypatch.setattr("app.services.invoice_platform_service.execute_auto_red_flush", fake_execute_auto_red_flush)

        cancel_c_order(db, order.id, "未支付订单取消", user)

        db.refresh(order)
        db.refresh(application)
        db.refresh(receivable)
        adjustment = db.query(FinanceInvoiceAdjustmentRecord).filter(FinanceInvoiceAdjustmentRecord.application_id == application.id).one()
        assert order.status == "CANCELLED"
        assert order.payment_status == "CANCELLED"
        assert payment_order.status == "CANCELLED"
        assert application.status == "PENDING_RED_FLUSH"
        assert adjustment.trigger_type == "ORDER_CANCEL"
        assert adjustment.trigger_source_no == order.order_no
        assert float(adjustment.amount) == 100.0
        assert receivable.status == "CLOSED"
        assert float(receivable.outstanding_amount) == 0.0
        assert receivable.source_snapshot["closedByOrderCancel"] is True
        assert red_flush_calls == [(application.id, adjustment.id)]
    finally:
        db.close()


def test_manual_full_red_flush_releases_order_for_reinvoice() -> None:
    """Verify a fully red-flushed C-order returns to not invoiced and can be invoiced again."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        _seed_business_subject(db, 1, "支付主体1")
        order.paid_amount = order.amount
        order.unpaid_amount = 0
        order.payment_status = "PAID"
        order.status = "PAID"
        order.invoice_status = "INVOICED"
        application = FinanceInvoiceApplication(
            application_no="KP202607100001",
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
            invoice_amount=1280,
            issued_amount=1280,
            red_flushed_amount=0,
            status="ISSUED",
            invoice_no="INV202607100001",
            owner_id=order.owner_id,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([order, application])
        db.flush()
        db.add(
            FinanceInvoiceApplicationItem(
                application_id=application.id,
                item_type="ORDER",
                source_table="c_orders",
                source_id=order.id,
                source_no=order.order_no,
                order_id=order.id,
                order_no=order.order_no,
                customer_id=order.customer_id,
                customer_name_snapshot=order.customer_name,
                invoice_amount=1280,
                issued_amount=1280,
                red_flushed_amount=0,
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.commit()

        red_flush_finance_invoice_application(
            db,
            application.id,
            FinanceInvoiceRedFlushRequest.model_validate({
                "amount": 1280,
                "redFlushInvoiceNo": "RED202607100001",
                "redFlushFiles": [{"name": "red.pdf", "key": "finance/red.pdf"}],
                "reason": "手动全额冲红",
            }),
            user,
        )

        db.refresh(order)
        db.refresh(application)
        candidates, total = list_finance_invoice_order_candidates(db, user, order_ids=[order.id])
        assert application.status == "RED_FLUSHED"
        assert order.invoice_status == "NOT_INVOICED"
        assert total == 1
        assert candidates[0]["invoiceStatus"] == "NOT_INVOICED"
        assert candidates[0]["issuedAmount"] == 0.0
        assert candidates[0]["availableAmount"] == 1280.0
    finally:
        db.close()


def test_my_invoice_reissue_creates_red_flush_and_replacement_invoice(monkeypatch) -> None:
    """Verify my-invoice reissue starts red flush and creates a replacement invoice."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        subject = _seed_business_subject(db, 1, "支付主体1")
        order.paid_amount = order.amount
        order.unpaid_amount = 0
        order.payment_status = "PAID"
        order.status = "PAID"
        order.invoice_status = "INVOICED"
        request = FinanceInvoiceApprovalRequest(
            request_no="KPSQ202607140001",
            application_mode="SINGLE",
            source_type="C_ORDER",
            source_table="c_orders",
            source_id=order.id,
            source_no=order.order_no,
            invoice_title=order.customer_name,
            title_type="PERSONAL",
            invoice_type="NORMAL",
            requested_amount=1280,
            approval_status="CONVERTED",
            applicant_id=user.id,
            owner_id=user.id,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(request)
        db.flush()
        application = FinanceInvoiceApplication(
            application_no="KP202607140001",
            request_id=request.id,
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
            buyer_mobile=order.phone,
            invoice_subject_id=subject.id,
            invoice_subject_name=subject.subject_name,
            invoice_subject_snapshot={"subjectName": subject.subject_name, "sellerTaxNo": subject.seller_tax_no},
            seller_tax_no_snapshot=subject.seller_tax_no,
            invoice_amount=1280,
            issued_amount=1280,
            red_flushed_amount=0,
            status="ISSUED",
            invoice_no="INV202607140001",
            external_platform="FAPIAOYUN",
            external_serial_no="FPY202607140001",
            external_status="SUCCEEDED",
            owner_id=user.id,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(application)
        db.flush()
        db.add(
            FinanceInvoiceApplicationItem(
                application_id=application.id,
                item_type="ORDER",
                source_table="c_orders",
                source_id=order.id,
                source_no=order.order_no,
                order_id=order.id,
                order_no=order.order_no,
                customer_id=order.customer_id,
                customer_name_snapshot=order.customer_name,
                invoice_amount=1280,
                issued_amount=1280,
                red_flushed_amount=0,
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.commit()
        issue_calls: list[int] = []
        red_flush_calls: list[tuple[int, int]] = []
        monkeypatch.setattr("app.services.invoice_platform_service.execute_auto_issue", lambda _db, row, **_kwargs: issue_calls.append(row.id))
        monkeypatch.setattr("app.services.invoice_platform_service.execute_auto_red_flush", lambda _db, row, adjustment, **_kwargs: red_flush_calls.append((row.id, adjustment.id)))

        result = reissue_my_finance_invoice_application(
            db,
            application.id,
            FinanceMyInvoiceReissueRequest.model_validate(
                {
                    "invoiceTitle": "张三重开",
                    "titleType": "PERSONAL",
                    "invoiceType": "NORMAL",
                    "buyerMobile": "13900139000",
                    "reason": "发票抬头修正",
                }
            ),
            user,
        )

        db.refresh(application)
        adjustment = db.query(FinanceInvoiceAdjustmentRecord).filter(FinanceInvoiceAdjustmentRecord.application_id == application.id).one()
        replacement = db.query(FinanceInvoiceApplication).filter(FinanceInvoiceApplication.id == result["id"]).one()
        assert application.status == "PENDING_RED_FLUSH"
        assert adjustment.trigger_type == "REISSUE"
        assert adjustment.source_snapshot["reissue"] is True
        assert replacement.id in issue_calls
        assert red_flush_calls == [(application.id, adjustment.id)]
        assert replacement.invoice_title == "张三重开"
        assert replacement.buyer_mobile == "13900139000"
        assert replacement.invoice_amount == 1280
        assert replacement.status == "PENDING_ISSUE"
        assert replacement.source_snapshot["originalApplicationNo"] == application.application_no
    finally:
        db.close()


def test_manual_partial_red_flush_releases_remaining_order_amount_for_reinvoice() -> None:
    """Verify a partially red-flushed C-order is partially invoiced and exposes remaining amount."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        _seed_business_subject(db, 1, "支付主体1")
        order.paid_amount = order.amount
        order.unpaid_amount = 0
        order.payment_status = "PAID"
        order.status = "PAID"
        order.invoice_status = "INVOICED"
        application = FinanceInvoiceApplication(
            application_no="KP202607100002",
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
            invoice_amount=1280,
            issued_amount=1280,
            red_flushed_amount=0,
            status="ISSUED",
            invoice_no="INV202607100002",
            owner_id=order.owner_id,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([order, application])
        db.flush()
        db.add(
            FinanceInvoiceApplicationItem(
                application_id=application.id,
                item_type="ORDER",
                source_table="c_orders",
                source_id=order.id,
                source_no=order.order_no,
                order_id=order.id,
                order_no=order.order_no,
                customer_id=order.customer_id,
                customer_name_snapshot=order.customer_name,
                invoice_amount=1280,
                issued_amount=1280,
                red_flushed_amount=0,
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.commit()

        red_flush_finance_invoice_application(
            db,
            application.id,
            FinanceInvoiceRedFlushRequest.model_validate({
                "amount": 300,
                "redFlushInvoiceNo": "RED202607100002",
                "redFlushFiles": [{"name": "red.pdf", "key": "finance/red-partial.pdf"}],
                "reason": "手动部分冲红",
            }),
            user,
        )

        db.refresh(order)
        db.refresh(application)
        candidates, total = list_finance_invoice_order_candidates(db, user, order_ids=[order.id])
        assert application.status == "PARTIAL_RED_FLUSHED"
        assert order.invoice_status == "PARTIAL_INVOICED"
        assert total == 1
        assert candidates[0]["invoiceStatus"] == "PARTIAL_INVOICED"
        assert candidates[0]["issuedAmount"] == 980.0
        assert candidates[0]["availableAmount"] == 300.0
    finally:
        db.close()


def test_online_red_flush_submits_fapiaoyun_adjustment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify online red flush creates a pending Fapiaoyun adjustment and calls the executor."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        _seed_business_subject(db, 1, "支付主体1")
        order.paid_amount = order.amount
        order.unpaid_amount = 0
        order.payment_status = "PAID"
        order.status = "PAID"
        order.invoice_status = "INVOICED"
        application = FinanceInvoiceApplication(
            application_no="KP202607100003",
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
            invoice_amount=1280,
            issued_amount=1280,
            red_flushed_amount=0,
            status="ISSUED",
            invoice_no="INV202607100003",
            external_platform="FAPIAOYUN",
            external_serial_no="FPY202607100003",
            external_status="SUCCEEDED",
            owner_id=order.owner_id,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([order, application])
        db.flush()
        db.add(
            FinanceInvoiceApplicationItem(
                application_id=application.id,
                item_type="ORDER",
                source_table="c_orders",
                source_id=order.id,
                source_no=order.order_no,
                order_id=order.id,
                order_no=order.order_no,
                customer_id=order.customer_id,
                customer_name_snapshot=order.customer_name,
                invoice_amount=1280,
                issued_amount=1280,
                red_flushed_amount=0,
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.commit()
        red_flush_calls: list[tuple[int, int, int | None]] = []

        def fake_execute_auto_red_flush(_db, red_application, adjustment, operator_id=None):
            red_flush_calls.append((red_application.id, adjustment.id, operator_id))
            adjustment.external_status = "SUBMITTING"

        monkeypatch.setattr("app.services.invoice_platform_service.execute_auto_red_flush", fake_execute_auto_red_flush)

        online_red_flush_finance_invoice_application(
            db,
            application.id,
            FinanceInvoiceOnlineRedFlushRequest.model_validate({
                "amount": 1280,
                "reason": "财务手动发起线上红冲",
            }),
            user,
        )

        db.refresh(application)
        adjustment = db.query(FinanceInvoiceAdjustmentRecord).filter(FinanceInvoiceAdjustmentRecord.application_id == application.id).one()
        assert application.status == "PENDING_RED_FLUSH"
        assert application.red_flush_status == "PENDING_RED_FLUSH"
        assert application.red_flush_reason == "财务手动发起线上红冲"
        assert adjustment.trigger_type == "MANUAL_ONLINE"
        assert adjustment.status == "PENDING"
        assert adjustment.external_status == "SUBMITTING"
        assert float(adjustment.amount) == 1280.0
        assert adjustment.original_invoice_no == "INV202607100003"
        assert adjustment.source_snapshot["itemAmounts"][0]["amount"] == 1280.0
        assert red_flush_calls == [(application.id, adjustment.id, user.id)]
    finally:
        db.close()


def test_create_payment_channel_config_rejects_duplicate_code() -> None:
    """Verify payment channel config code duplication is rejected with a business error."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_business_subject(db, 11, "主体A")
        _seed_business_subject(db, 12, "主体B")
        account_a = _seed_receipt_account(db, 11, "主体A", account_name="主体A收款账户")
        account_b = _seed_receipt_account(db, 12, "主体B", account_name="主体B收款账户")
        create_payment_channel_config(
            db,
            SystemPaymentChannelConfigSaveRequest.model_validate(
                _payment_channel_config_payload(11, "PAYCHINAUMSDEFAULT", "配置A", account_a.id)
            ),
            user,
        )
        with pytest.raises(AppError, match="配置编码已存在"):
            create_payment_channel_config(
                db,
                SystemPaymentChannelConfigSaveRequest.model_validate(
                    _payment_channel_config_payload(12, "PAYCHINAUMSDEFAULT", "配置B", account_b.id)
                ),
                user,
            )
    finally:
        db.close()


def test_create_payment_channel_config_rejects_cross_subject_receipt_account() -> None:
    """Verify payment config receipt account must belong to the selected subject."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_business_subject(db, 11, "主体A")
        account_b = _seed_receipt_account(db, 12, "主体B", account_name="主体B收款账户")
        with pytest.raises(AppError, match="收款账户所属主体必须与支付配置主体一致"):
            create_payment_channel_config(
                db,
                SystemPaymentChannelConfigSaveRequest.model_validate(
                    _payment_channel_config_payload(11, "PAYCFGRECEIPT", "配置A", account_b.id)
                ),
                user,
            )
    finally:
        db.close()


def test_sync_paid_status_finalizes_order(monkeypatch) -> None:
    """Verify remote paid status creates one payment record and marks the order paid."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_receipt_account(db, 1, "支付主体A")
        order, payment_order = _seed_payment_order(db)
        _FakeChinaumsClient.response = {
            "billStatus": "PAID",
            "seqId": "seq001",
            "billPayment": {"status": "TRADE_SUCCESS", "paySeqId": "pay001", "totalAmount": payment_order.amount_cent},
        }
        _FakeChinaumsClient.post_called = 0
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = sync_chinaums_payment_status(db, ChinaumsPaymentSyncRequest.model_validate({"orderId": order.id}), user)

        db.refresh(order)
        db.refresh(payment_order)
        payment_record = db.query(CPaymentRecord).filter(CPaymentRecord.order_id == order.id).one()
        fund_ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.order_id == order.id, FinanceFundLedger.is_deleted.is_(False)).one()
        assert result["status"] == "PAID"
        assert order.payment_status == "PAID"
        assert payment_order.pay_seq_id == "pay001"
        assert payment_record.transaction_no == "pay001"
        assert fund_ledger.biz_type == "C_ORDER_PAYMENT"
        assert fund_ledger.direction == "INCOME"
        assert fund_ledger.transaction_no == "pay001"
        assert fund_ledger.account_name == "重庆锦辉职业培训学校收款账户"
        assert fund_ledger.raw_payload["receiptAccountName"] == "重庆锦辉职业培训学校收款账户"
        assert _FakeChinaumsClient.post_called == 1
    finally:
        db.close()


def test_payment_config_receipt_account_overrides_subject_default_for_ledger(monkeypatch) -> None:
    """Verify online payment ledger uses the receipt account stored on the payment config."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_receipt_account(db, 1, "支付主体A", account_name="主体默认收款账户", account_no="6222020202020202")
        config_account = _seed_receipt_account(db, 1, "支付主体A", account_name="银联配置收款账户", account_no="6222020202029999")
        order, payment_order = _seed_payment_order(db)
        snapshot = _payment_config_snapshot()
        snapshot["receiptAccountId"] = config_account.id
        snapshot["receiptAccountSnapshot"] = {
            "id": config_account.id,
            "businessSubjectId": config_account.business_subject_id,
            "businessSubjectName": config_account.business_subject_name,
            "accountName": config_account.account_name,
            "bankName": config_account.bank_name,
            "accountNoMasked": config_account.account_no_masked,
            "accountType": config_account.account_type,
        }
        payment_order.payment_config_snapshot = snapshot
        db.add(payment_order)
        db.commit()
        _FakeChinaumsClient.response = {
            "billStatus": "PAID",
            "seqId": "seq001",
            "billPayment": {"status": "TRADE_SUCCESS", "paySeqId": "pay001", "totalAmount": payment_order.amount_cent},
        }
        _FakeChinaumsClient.post_called = 0
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        sync_chinaums_payment_status(db, ChinaumsPaymentSyncRequest.model_validate({"orderId": order.id}), user)

        fund_ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.order_id == order.id, FinanceFundLedger.is_deleted.is_(False)).one()
        assert fund_ledger.account_name == "银联配置收款账户"
        assert fund_ledger.account_no_masked == config_account.account_no_masked
        assert fund_ledger.raw_payload["receiptAccountId"] == config_account.id
        assert fund_ledger.raw_payload["receiptAccountName"] == "银联配置收款账户"
    finally:
        db.close()


def test_simulated_payment_reuses_active_payment_order_and_ledger_shows_one_income() -> None:
    """Verify simulated payment does not leave a pending payment order in order ledger rows."""
    db = _make_db()
    try:
        user = _seed_user(db)
        _seed_receipt_account(db, 1, "支付主体A")
        order, payment_order = _seed_payment_order(db)
        order.product_id = 1
        performance = COrderPerformanceAttribution(
            attribution_no="PA202605190001",
            order_id=order.id,
            order_no=order.order_no,
            customer_id=order.customer_id,
            source_type="ORDER_DEAL",
            source_id=order.id,
            source_no=order.order_no,
            attribution_role="DEAL_OWNER",
            user_id=user.id,
            user_name_snapshot=user.real_name,
            amount_base=order.amount,
            signed_amount=order.amount,
            status="ACTIVE",
            effective_at=datetime.now(UTC),
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([order, performance])
        db.commit()

        simulate_c_order_payment(db, order.id, user)

        db.refresh(payment_order)
        payment_record = db.query(CPaymentRecord).filter(CPaymentRecord.order_id == order.id).one()
        fund_ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.order_id == order.id, FinanceFundLedger.is_deleted.is_(False)).one()
        ledger = list_c_order_ledger_records(db, user, order.id)
        assert payment_order.status == "PAID"
        assert payment_order.pay_seq_id == payment_order.bill_no
        assert payment_record.transaction_no == payment_order.bill_no
        assert fund_ledger.biz_type == "C_ORDER_PAYMENT"
        assert fund_ledger.direction == "INCOME"
        assert fund_ledger.pay_method == "SIMULATED"
        assert fund_ledger.account_name == "重庆锦辉职业培训学校收款账户"
        assert fund_ledger.raw_payload["receiptAccountName"] == "重庆锦辉职业培训学校收款账户"
        assert [item["recordType"] for item in ledger["items"]] == ["PAYMENT_RECORD"]
    finally:
        db.close()


def test_paid_order_syncs_to_hanlian_academy_after_payment(monkeypatch) -> None:
    """Verify paid orders are pushed to Hanlian Academy when synchronization is enabled."""
    monkeypatch.setenv("HANLIAN_ACADEMY_SYNC_ENABLED", "true")
    monkeypatch.setenv("HANLIAN_ACADEMY_BASE_URL", "http://localhost:8082")
    get_settings.cache_clear()
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        order.legacy_class_id = 101
        db.commit()
        calls: list[tuple[str, dict]] = []

        def fake_post_json(url: str, payload: dict) -> dict:
            calls.append((url, payload))
            return {"code": 200, "msg": "成功", "data": True, "success": True}

        monkeypatch.setattr("app.services.hanlian_academy_sync._post_json", fake_post_json)

        simulate_c_order_payment(db, order.id, user)

        record = db.query(HanlianAcademyStudentSyncRecord).filter(HanlianAcademyStudentSyncRecord.order_id == order.id).one()
        assert record.status == "SUCCESS"
        assert record.attempt_count == 1
        assert calls[0][0] == "http://localhost:8082/api/suffix/new-system/synchronous/acceptStudentPaidSync"
        assert calls[0][1]["name"] == "张三"
        assert calls[0][1]["phone_number"] == "13800138000"
        assert calls[0][1]["courses"] == [
            {
                "class_class_id": 101,
                "is_pass_exam": 0,
                "is_refund": 2,
                "teacher_name": None,
                "teacher_phone": None,
            }
        ]
    finally:
        db.close()
        get_settings.cache_clear()


def test_low_price_approval_syncs_to_hanlian_academy(monkeypatch) -> None:
    """Verify low-price approval creates the student and pushes the paid order to Hanlian Academy."""
    monkeypatch.setenv("HANLIAN_ACADEMY_SYNC_ENABLED", "true")
    monkeypatch.setenv("HANLIAN_ACADEMY_BASE_URL", "http://localhost:8082")
    get_settings.cache_clear()
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        order.legacy_class_id = 101
        order.payment_status = "PAID"
        order.status = "PAID"
        order.paid_amount = order.amount
        order.unpaid_amount = 0
        order.order_effect_status = "PENDING_APPROVAL"
        order.order_effect_reason = "LOW_PRICE_APPROVAL"
        db.commit()
        calls: list[tuple[str, dict]] = []

        def fake_post_json(url: str, payload: dict) -> dict:
            calls.append((url, payload))
            return {"code": 200, "msg": "成功", "data": True, "success": True}

        monkeypatch.setattr("app.services.hanlian_academy_sync._post_json", fake_post_json)

        from app.services.approval_engine import _sync_c_order_low_price_approval_state

        _sync_c_order_low_price_approval_state(
            db,
            order,
            approval_status="APPROVED",
            operator_id=user.id,
            approval_instance_id=1,
        )
        db.commit()

        db.refresh(order)
        record = db.query(HanlianAcademyStudentSyncRecord).filter(HanlianAcademyStudentSyncRecord.order_id == order.id).one()
        assert order.order_effect_status == "VALID"
        assert order.student_id is not None
        assert record.status == "SUCCESS"
        assert calls[0][0] == "http://localhost:8082/api/suffix/new-system/synchronous/acceptStudentPaidSync"
        assert calls[0][1]["name"] == "张三"
        assert calls[0][1]["courses"][0]["class_class_id"] == 101
    finally:
        db.close()
        get_settings.cache_clear()


def test_hanlian_academy_post_json_sends_new_system_sync_token(monkeypatch) -> None:
    """Verify Hanlian Academy pushes include the dedicated fixed sync-token header."""
    monkeypatch.setenv("HANLIAN_ACADEMY_PUSH_TOKEN", "fixed-push-token")
    get_settings.cache_clear()
    captured: dict[str, object] = {}

    class FakeResponse:
        """Provide a minimal urlopen response object for header verification."""

        def __enter__(self):
            return self

        def __exit__(self, _exc_type, _exc, _traceback):
            return False

        def read(self) -> bytes:
            return b'{"code":200,"msg":"success","data":true,"success":true}'

    def fake_urlopen(request, timeout):
        captured["timeout"] = timeout
        captured["token"] = request.get_header("X-new-system-sync-token")
        captured["content_type"] = request.get_header("Content-type")
        return FakeResponse()

    monkeypatch.setattr("app.services.hanlian_academy_sync.urlopen", fake_urlopen)

    from app.services.hanlian_academy_sync import _post_json

    result = _post_json("http://localhost:8082/api/suffix/new-system/synchronous/acceptStudentPaidSync", {"name": "张三"})

    assert result["success"] is True
    assert captured["token"] == "fixed-push-token"
    assert captured["content_type"] == "application/json"
    get_settings.cache_clear()


def test_simulate_c_order_payment_backfills_deal_pay_method() -> None:
    """Verify simulated order payment backfills the order deal pay method."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)

        simulate_c_order_payment(db, order.id, user)

        db.refresh(order)
        assert order.deal_pay_method == "ONLINE"
    finally:
        db.close()


def test_partial_payment_creates_fund_ledger_and_leaves_order_partial() -> None:
    """Verify partial order payment still writes one fund ledger row and keeps the order unpaid."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db, order_amount=8800.0)
        order.deposit_enabled = True
        order.deposit_amount = 500.0
        db.commit()

        result = finalize_paid_order(
            db,
            order=order,
            amount_cent=50000,
            pay_method="SIMULATED",
            transaction_no="SIM-DEPOSIT-500",
            current_user=user,
            paid_at=datetime.now(UTC),
        )

        db.refresh(order)
        ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.order_id == order.id, FinanceFundLedger.transaction_no == "SIM-DEPOSIT-500", FinanceFundLedger.is_deleted.is_(False)).one()
        assert result["order"]["paymentStatus"] == "PARTIAL"
        assert order.payment_status == "PARTIAL"
        assert order.status == "PARTIAL_PAID"
        assert float(order.paid_amount) == 500
        assert float(order.unpaid_amount) == 8300
        assert ledger.amount == 500
        assert ledger.transaction_no == "SIM-DEPOSIT-500"
        receivable = db.query(FinanceReceivable).filter(FinanceReceivable.order_id == order.id, FinanceReceivable.is_deleted.is_(False)).one()
        assert receivable.source_snapshot["receivableTrigger"] == "PARTIAL_PAYMENT_TAIL"
        assert float(receivable.received_amount) == 500
        assert float(receivable.outstanding_amount) == 8300
    finally:
        db.close()


def test_partial_payment_then_full_payment_keeps_deposit_ledger_and_adds_tail_ledger() -> None:
    """Verify deposit and tail payment create two distinct income ledgers."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db, order_amount=8800.0)
        order.deposit_enabled = True
        order.deposit_amount = 500.0
        db.commit()

        finalize_paid_order(
            db,
            order=order,
            amount_cent=50000,
            pay_method="SIMULATED",
            transaction_no="SIM-DEPOSIT-500",
            current_user=user,
            paid_at=datetime.now(UTC),
        )
        finalize_paid_order(
            db,
            order=order,
            amount_cent=830000,
            pay_method="SIMULATED",
            transaction_no="SIM-TAIL-8300",
            current_user=user,
            paid_at=datetime.now(UTC),
        )

        db.refresh(order)
        ledgers = (
            db.query(FinanceFundLedger)
            .filter(FinanceFundLedger.order_id == order.id, FinanceFundLedger.is_deleted.is_(False))
            .order_by(FinanceFundLedger.created_at.asc(), FinanceFundLedger.id.asc())
            .all()
        )
        assert [ledger.transaction_no for ledger in ledgers] == ["SIM-DEPOSIT-500", "SIM-TAIL-8300"]
        assert [float(ledger.amount) for ledger in ledgers] == [500.0, 8300.0]
        assert [ledger.biz_type for ledger in ledgers] == ["C_ORDER_PAYMENT_DEPOSIT", "C_ORDER_PAYMENT_TAIL"]
        assert order.payment_status == "PAID"
        assert order.status == "PAID"
        assert float(order.paid_amount) == 8800
        assert float(order.unpaid_amount) == 0
        ledger_records = list_c_order_ledger_records(db, user, order.id)
        assert [item["paymentPhaseLabel"] for item in ledger_records["items"] if item["recordType"] == "FUND_LEDGER"] == ["订单尾款", "订单定金"]
        assert [item["paymentPhase"] for item in ledger_records["items"] if item["recordType"] == "FUND_LEDGER"] == ["TAIL", "DEPOSIT"]
    finally:
        db.close()


def test_paid_order_sends_feishu_deal_success_card(monkeypatch) -> None:
    """Verify full online payment sends product price in the deal success card."""
    db = _make_db()
    calls: list[dict[str, object]] = []
    try:
        user = _seed_user(db)
        db.add(
            CourseProduct(
                id=1,
                product_code="PROD202605190001",
                product_name="消防设施操作员精品班",
                certificate_id=1,
                product_type="STANDARD_CLASS",
                sales_channel="TO_C",
                sale_price=1680,
                original_price=1980,
                status="ON_SHELF",
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.flush()
        order, _payment_order = _seed_payment_order(db)
        monkeypatch.setattr("app.services.feishu_deal_success.is_feishu_approval_enabled", lambda: True)
        monkeypatch.setattr(
            "app.services.feishu_deal_success._send_feishu_group_interactive_message",
            lambda **kwargs: calls.append(kwargs) or {"messageId": "msg001"},
        )

        finalize_paid_order(
            db,
            order=order,
            amount_cent=128000,
            pay_method="CHINAUMS_BILLS_QR",
            transaction_no="PAYSEQ001",
            current_user=user,
            paid_at=datetime.now(UTC),
        )

        log = db.query(FeishuDealSuccessNotification).filter(FeishuDealSuccessNotification.order_id == order.id).one()
        assert len(calls) == 1
        assert log.send_status == "SUCCESS"
        assert log.chat_id == "oc_d8811c3058f4b18f25b873a93f1866f1"
        assert log.trigger_scene == "ONLINE_PAYMENT_PAID"
        assert log.payload["data"]["template_variable"] == {
            "username": "管理员",
            "amount": "1680.00",
            "product": "消防设施操作员精品班",
        }
    finally:
        db.close()


def test_feishu_deal_success_card_is_idempotent(monkeypatch) -> None:
    """Verify one order deal success card is sent only once."""
    db = _make_db()
    calls: list[dict[str, object]] = []
    try:
        _user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        monkeypatch.setattr("app.services.feishu_deal_success.is_feishu_approval_enabled", lambda: True)
        monkeypatch.setattr(
            "app.services.feishu_deal_success._send_feishu_group_interactive_message",
            lambda **kwargs: calls.append(kwargs) or {"messageId": f"msg{len(calls)}"},
        )
        from app.services.feishu_deal_success import TRIGGER_ONLINE_PAYMENT_PAID, notify_c_order_deal_success

        first = notify_c_order_deal_success(db, order, trigger_scene=TRIGGER_ONLINE_PAYMENT_PAID)
        db.commit()
        second = notify_c_order_deal_success(db, order, trigger_scene=TRIGGER_ONLINE_PAYMENT_PAID)
        db.commit()

        assert first["sent"] is True
        assert second["sent"] is False
        assert len(calls) == 1
        assert db.query(FeishuDealSuccessNotification).filter(FeishuDealSuccessNotification.order_id == order.id).count() == 1
    finally:
        db.close()


def test_feishu_deal_success_card_skips_non_product_orders(monkeypatch) -> None:
    """Verify deal success cards are only sent for product purchase orders."""
    db = _make_db()
    calls: list[dict[str, object]] = []
    try:
        _user = _seed_user(db)
        no_product_order, _payment_order = _seed_payment_order(db)
        no_product_order.product_id = None
        no_product_order.product_name = "资料补购"
        db.add(no_product_order)
        db.commit()
        monkeypatch.setattr("app.services.feishu_deal_success.is_feishu_approval_enabled", lambda: True)
        monkeypatch.setattr(
            "app.services.feishu_deal_success._send_feishu_group_interactive_message",
            lambda **kwargs: calls.append(kwargs) or {"messageId": f"msg{len(calls)}"},
        )
        from app.services.feishu_deal_success import TRIGGER_ONLINE_PAYMENT_PAID, notify_c_order_deal_success

        no_product_result = notify_c_order_deal_success(db, no_product_order, trigger_scene=TRIGGER_ONLINE_PAYMENT_PAID)
        no_product_order.product_id = 1
        no_product_order.source_type = "SKU_SINGLE_PURCHASE"
        db.add(no_product_order)
        db.flush()
        sku_purchase_result = notify_c_order_deal_success(db, no_product_order, trigger_scene=TRIGGER_ONLINE_PAYMENT_PAID)
        db.commit()

        assert no_product_result == {"sent": False, "reason": "non_product_order"}
        assert sku_purchase_result == {"sent": False, "reason": "non_product_order"}
        assert calls == []
        assert db.query(FeishuDealSuccessNotification).count() == 0
    finally:
        db.close()


def test_bank_transfer_payment_sends_feishu_deal_success_card(monkeypatch) -> None:
    """Verify bank-transfer payment confirmation sends product price in the deal success card."""
    db = _make_db()
    calls: list[dict[str, object]] = []
    try:
        user = _seed_user(db)
        db.add(
            CourseProduct(
                id=1,
                product_code="PROD202606250001",
                product_name="消防设施操作员精品班",
                certificate_id=1,
                product_type="STANDARD_CLASS",
                sales_channel="TO_C",
                sale_price=1680,
                original_price=1980,
                status="ON_SHELF",
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.flush()
        order, _payment_order = _seed_payment_order(db)
        order.deal_pay_method = "BANK_TRANSFER"
        db.add(order)
        db.commit()
        monkeypatch.setattr("app.services.feishu_deal_success.is_feishu_approval_enabled", lambda: True)
        monkeypatch.setattr(
            "app.services.feishu_deal_success._send_feishu_group_interactive_message",
            lambda **kwargs: calls.append(kwargs) or {"messageId": "msg002"},
        )

        create_c_payment_record(
            db,
            CPaymentRecordCreateRequest.model_validate(
                {
                    "orderId": order.id,
                    "amount": 1280.0,
                    "payMethod": "BANK_TRANSFER",
                    "transactionNo": "BANK202606250001",
                }
            ),
            user,
        )

        log = db.query(FeishuDealSuccessNotification).filter(FeishuDealSuccessNotification.order_id == order.id).one()
        assert len(calls) == 1
        assert log.send_status == "SUCCESS"
        assert log.trigger_scene == "BANK_TRANSFER_PAID"
        assert log.payload["data"]["template_variable"]["amount"] == "1680.00"
    finally:
        db.close()


def test_list_c_payment_records_filters_paid_at_iso_z_window() -> None:
    """Verify C-end payment list filters string paid_at by ISO Z time window."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        included = CPaymentRecord(
            payment_no="CP202607060001",
            order_id=order.id,
            target_type="C_ORDER",
            target_id=order.id,
            target_no=order.order_no,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            amount=100,
            pay_method="BANK_TRANSFER",
            transaction_no="TXN202607060001",
            paid_at="2026-07-06T08:00:00",
            status="PAID",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        excluded = CPaymentRecord(
            payment_no="CP202607130001",
            order_id=order.id,
            target_type="C_ORDER",
            target_id=order.id,
            target_no=order.order_no,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            amount=200,
            pay_method="BANK_TRANSFER",
            transaction_no="TXN202607130001",
            paid_at="2026-07-13T00:00:00",
            status="PAID",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([included, excluded])
        db.commit()

        items, total, stats = list_c_payment_records(
            db,
            user,
            paid_from="2026-07-05T16:00:00.000Z",
            paid_to="2026-07-12T15:59:59.999Z",
        )

        assert total == 1
        assert [item["paymentNo"] for item in items] == ["CP202607060001"]
        assert stats["total"] == 1
        assert stats["totalAmount"] == 100.0
    finally:
        db.close()


def test_create_c_deal_payment_qrcode_keeps_selected_business_subject(monkeypatch) -> None:
    """Verify payment QR creation respects the selected payment subject."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        _grant_permissions(db, user, "crm:c-deal:pay")
        _seed_payment_config(db, subject_id=12)
        _seed_payment_config(db, subject_id=13)
        app = create_app()
        _override_app_dependencies(app, db, user)
        client = TestClient(app)
        _FakeChinaumsClient.response = {"success": True, "billQRCode": "https://example.test/pay"}
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        response = client.post(
            f"/api/admin/crm/c-deals/{order.id}/payment/qrcode",
            json={"businessSubjectId": 12, "expireMinutes": 30},
        )

        assert response.status_code == 200
        payment_order = db.query(CPaymentOrder).filter(CPaymentOrder.order_id == order.id).order_by(CPaymentOrder.id.desc()).first()
        assert payment_order is not None
        assert payment_order.business_subject_id == 12
        assert payment_order.payment_config_id is not None
    finally:
        db.close()
        get_settings.cache_clear()


def test_refresh_c_deal_payment_qrcode_closes_old_payment_and_creates_new_one(monkeypatch) -> None:
    """Verify refreshing a C-end deal payment QR code closes the old payment order and creates a new one."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, old_payment_order = _seed_payment_order(db)
        _grant_permissions(db, user, "crm:c-deal:pay", "crm:c-deal:pay-refresh")
        _seed_payment_config(db)
        old_payment_order.status = "QR_CREATED"
        old_payment_order.request_payload = {"returnUrl": "https://fns.hlxfjy.cn/"}
        old_payment_order.expire_at = datetime.now(UTC) + timedelta(minutes=5)
        db.commit()
        _FakeChinaumsClient.response = {"success": True, "billQRCode": "https://example.test/refreshed"}
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = refresh_chinaums_payment_qrcode(
            db,
            ChinaumsBillQrCodeCreateRequest.model_validate({"orderId": order.id, "expireMinutes": 30}),
            user,
        )

        db.refresh(old_payment_order)
        assert old_payment_order.status == "CLOSED"
        assert old_payment_order.closed_at is not None
        assert result["paymentOrderId"] != old_payment_order.id
        assert result["billQRCode"] == "https://example.test/refreshed"
        assert db.query(CPaymentOrder).filter(CPaymentOrder.order_id == order.id).count() == 2
        assert db.query(CPaymentOrder).filter(CPaymentOrder.order_id == order.id, CPaymentOrder.status == "QR_CREATED").count() == 1
    finally:
        db.close()


def test_refresh_c_deal_payment_qrcode_route_creates_new_payment_order(monkeypatch) -> None:
    """Verify the refresh route returns a new QR payment order for a C-end deal order."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        _grant_permissions(db, user, "crm:c-deal:pay-refresh")
        _seed_payment_config(db)
        app = create_app()
        _override_app_dependencies(app, db, user)
        client = TestClient(app)
        _FakeChinaumsClient.response = {"success": True, "billQRCode": "https://example.test/refreshed"}
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        response = client.post(
            f"/api/admin/crm/c-deals/{order.id}/payment/qrcode/refresh",
            json={"expireMinutes": 30},
        )

        assert response.status_code == 200
        payload = response.json()["data"]
        assert payload["billQRCode"] == "https://example.test/refreshed"
        assert payload["paymentOrderId"] is not None
    finally:
        db.close()


def test_hanlian_academy_sync_failure_does_not_rollback_paid_order(monkeypatch) -> None:
    """Verify Hanlian Academy sync failures are recorded without rolling back payment success."""
    monkeypatch.setenv("HANLIAN_ACADEMY_SYNC_ENABLED", "true")
    monkeypatch.setenv("HANLIAN_ACADEMY_BASE_URL", "http://localhost:8082")
    get_settings.cache_clear()
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)

        def fake_post_json(_url: str, _payload: dict) -> dict:
            raise RuntimeError("remote unavailable")

        monkeypatch.setattr("app.services.hanlian_academy_sync._post_json", fake_post_json)

        simulate_c_order_payment(db, order.id, user)

        db.refresh(order)
        record = db.query(HanlianAcademyStudentSyncRecord).filter(HanlianAcademyStudentSyncRecord.order_id == order.id).one()
        assert order.payment_status == "PAID"
        assert record.status == "FAILED"
        assert "class_class_id" in (record.last_error or "")
    finally:
        db.close()
        get_settings.cache_clear()


def test_student_replacement_syncs_to_hanlian_academy(monkeypatch) -> None:
    """Verify approved student replacements are pushed with Hanlian Academy exchange payload."""
    monkeypatch.setenv("HANLIAN_ACADEMY_SYNC_ENABLED", "true")
    monkeypatch.setenv("HANLIAN_ACADEMY_BASE_URL", "http://localhost:8082")
    get_settings.cache_clear()
    db = _make_db()
    try:
        user = _seed_user(db)
        source_student = Student(
            student_no="S20240101001",
            student_name="张三",
            phone="13800000000",
            id_card_no="510100199001010000",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        target_student = Student(
            student_no="S20240101002",
            student_name="李四",
            phone="13900000000",
            id_card_no="510100199201010000",
            gender="0",
            student_status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        source_order = COrder(
            order_no="CO20240101001",
            customer_name="张三",
            phone="13800000000",
            product_name="消防设施操作员",
            amount=1280,
            paid_amount=1280,
            payment_status="PAID",
            status="PAID",
            legacy_class_id=101,
            student_id=1,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        target_order = COrder(
            order_no="CO20240101002",
            customer_name="李四",
            phone="13900000000",
            product_name="消防设施操作员",
            amount=1280,
            paid_amount=1280,
            payment_status="PAID",
            status="PAID",
            student_id=2,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([source_student, target_student, source_order, target_order])
        db.commit()
        calls: list[tuple[str, dict]] = []

        def fake_post_json(url: str, payload: dict) -> dict:
            calls.append((url, payload))
            return {"code": 200, "msg": "成功", "data": True, "success": True}

        monkeypatch.setattr("app.services.hanlian_academy_sync._post_json", fake_post_json)

        from app.services.hanlian_academy_sync import sync_student_replacement_to_hanlian_academy

        sync_student_replacement_to_hanlian_academy(db, source_order, source_student, target_order, target_student, user)

        record = (
            db.query(HanlianAcademyStudentSyncRecord)
            .filter(
                HanlianAcademyStudentSyncRecord.order_id == target_order.id,
                HanlianAcademyStudentSyncRecord.sync_scene == "STUDENT_REPLACEMENT",
            )
            .one()
        )
        assert record.status == "SUCCESS"
        assert calls[0][0] == "http://localhost:8082/api/suffix/new-system/synchronous/exchangeStudentSpecialSync"
        assert calls[0][1] == {
            "productClassId": 101,
            "oldStudentInfo": {
                "name": "张三",
                "student_num": "S20240101001",
                "phone_number": "13800000000",
                "identity_num": "510100199001010000",
            },
            "newStudentInfo": {
                "name": "李四",
                "phone_number": "13900000000",
                "identity_num": "510100199201010000",
                "sex": 0,
            },
        }
    finally:
        db.close()
        get_settings.cache_clear()


def test_student_replacement_target_order_waits_extra_payment_when_source_has_balance(monkeypatch) -> None:
    """Verify approved student replacement marks the new order as product-change extra-payment pending."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db, order_amount=4380)
        source_student = Student(
            student_no="STU202606300001",
            student_name="张三",
            phone="13800138000",
            id_card_no="510100199001010000",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(source_student)
        db.flush()
        order.student_id = source_student.id
        order.paid_amount = 1000
        order.unpaid_amount = 3380
        order.payment_status = "PARTIAL"
        order.status = "EFFECTIVE_PENDING_PAYMENT"
        order.student_material_snapshot = {"studentName": "张三", "phone": "13800138000", "idCardNo": "510100199001010000", "sex": "1"}
        db.commit()
        item = COrderStudentReplacementApplication(
            application_no="SR202606300001",
            source_order_id=order.id,
            source_order_no=order.order_no,
            source_student_id=source_student.id,
            source_student_name_snapshot=source_student.student_name,
            source_phone_snapshot=source_student.phone,
            target_student_name="李四",
            target_phone="13900139000",
            target_id_card_no="510100199201010000",
            target_gender="2",
            application_status="APPROVED",
            before_snapshot={"order": {"orderNo": order.order_no}},
            after_snapshot={"targetStudent": {"studentName": "李四"}},
            replacement_reason="换人测试",
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(item)
        db.commit()
        monkeypatch.setattr("app.services.booking.trigger_auto_class_assignment_for_order", lambda *_args, **_kwargs: None)
        from app.services.c_order_student_replacements import apply_c_order_student_replacement

        apply_c_order_student_replacement(db, item, user)
        db.commit()

        target_order = db.query(COrder).filter(COrder.source_type == "STUDENT_REPLACEMENT", COrder.source_id == item.id).one()
        assert target_order.status == "PENDING_EXTRA_PAYMENT"
        assert target_order.payment_status == "PARTIAL"
        assert float(target_order.paid_amount) == 1000
        assert float(target_order.unpaid_amount) == 3380
    finally:
        db.close()


def _seed_product_change_dimension_data(db, user: UnifiedUser) -> dict[str, object]:
    """Seed certificates and products for product-change Hanlian Academy tests."""
    fire = WorkType(name="消防设施操作员", code="FIRE", legacy_id=1, status="ACTIVE", is_deleted=False, created_by=user.id, updated_by=user.id)
    welder = WorkType(name="焊工", code="WELDER", legacy_id=2, status="ACTIVE", is_deleted=False, created_by=user.id, updated_by=user.id)
    db.add_all([fire, welder])
    db.flush()
    junior = WorkLevel(name="初级", code="JUNIOR", work_type_id=fire.id, legacy_id=10, status="ACTIVE", is_deleted=False, created_by=user.id, updated_by=user.id)
    middle = WorkLevel(name="中级", code="MIDDLE", work_type_id=fire.id, legacy_id=11, status="ACTIVE", is_deleted=False, created_by=user.id, updated_by=user.id)
    db.add_all([junior, middle])
    db.flush()
    monitor = WorkDirection(name="监控方向", code="MONITOR", work_type_id=fire.id, work_level_id=junior.id, legacy_id=20, status="ACTIVE", is_deleted=False, created_by=user.id, updated_by=user.id)
    maintain = WorkDirection(name="维保方向", code="MAINTAIN", work_type_id=fire.id, work_level_id=junior.id, legacy_id=21, status="ACTIVE", is_deleted=False, created_by=user.id, updated_by=user.id)
    db.add_all([monitor, maintain])
    db.flush()
    source_certificate = Certificate(
        certificate_name="初级监控",
        certificate_code="CERT-SOURCE",
        work_type_id=fire.id,
        work_level_id=junior.id,
        work_direction_id=monitor.id,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    direction_certificate = Certificate(
        certificate_name="初级维保",
        certificate_code="CERT-DIRECTION",
        work_type_id=fire.id,
        work_level_id=junior.id,
        work_direction_id=maintain.id,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    level_certificate = Certificate(
        certificate_name="中级监控",
        certificate_code="CERT-LEVEL",
        work_type_id=fire.id,
        work_level_id=middle.id,
        work_direction_id=monitor.id,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    word_certificate = Certificate(
        certificate_name="焊工初级",
        certificate_code="CERT-WORD",
        work_type_id=welder.id,
        work_level_id=None,
        work_direction_id=None,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add_all([source_certificate, direction_certificate, level_certificate, word_certificate])
    db.flush()
    source_product = CourseProduct(
        product_code="SOURCE",
        product_name="初级监控班",
        certificate_id=source_certificate.id,
        product_type="STANDARD",
        legacy_class_id=101,
        sales_channel="C",
        sale_price=1280,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    direction_product = CourseProduct(
        product_code="DIRECTION",
        product_name="初级维保班",
        certificate_id=direction_certificate.id,
        product_type="STANDARD",
        legacy_class_id=202,
        sales_channel="C",
        sale_price=1280,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    level_product = CourseProduct(
        product_code="LEVEL",
        product_name="中级监控班",
        certificate_id=level_certificate.id,
        product_type="STANDARD",
        legacy_class_id=303,
        sales_channel="C",
        sale_price=1680,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    word_product = CourseProduct(
        product_code="WORD",
        product_name="焊工班",
        certificate_id=word_certificate.id,
        product_type="STANDARD",
        legacy_class_id=404,
        sales_channel="C",
        sale_price=1280,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add_all([source_product, direction_product, level_product, word_product])
    db.commit()
    return {
        "source_certificate": source_certificate,
        "direction_certificate": direction_certificate,
        "level_certificate": level_certificate,
        "word_certificate": word_certificate,
        "source_product": source_product,
        "direction_product": direction_product,
        "level_product": level_product,
        "word_product": word_product,
    }


def _seed_product_change_application(db, user: UnifiedUser, order: COrder, target_product: CourseProduct, target_certificate: Certificate, *, total_diff: float = 0) -> COrderProductChangeApplication:
    """Seed one ready-to-apply product-change application."""
    sequence = db.query(COrderProductChangeApplication).count() + 1
    item = COrderProductChangeApplication(
        application_no=f"PC20260611{sequence:04d}",
        order_id=order.id,
        order_no=order.order_no,
        student_id=order.student_id,
        customer_id=order.customer_id,
        source_product_id=order.product_id,
        source_product_name=order.product_name,
        source_certificate_id=order.certificate_id,
        source_certificate_name=order.certificate_name,
        target_product_id=target_product.id,
        target_product_name=target_product.product_name,
        target_certificate_id=target_certificate.id,
        target_certificate_name=target_certificate.certificate_name,
        source_total_amount=order.amount,
        target_total_amount=target_product.sale_price,
        deal_price=target_product.sale_price,
        total_diff_amount=total_diff,
        revenue_diff_amount=max(total_diff, 0),
        commission_diff_amount=max(total_diff, 0),
        refundable_diff_amount=0,
        extra_payment_before_discount=max(total_diff, 0),
        discount_amount=0,
        extra_payment_amount=max(total_diff, 0),
        refund_amount=max(-total_diff, 0),
        actual_refundable_amount=max(-total_diff, 0),
        blocked_refund_amount=0,
        performance_base_amount=max(total_diff, 0),
        internal_referrer_id=user.id,
        internal_referrer_name_snapshot=user.real_name,
        approval_status="APPROVED",
        change_status="READY_TO_APPLY",
        change_reason="测试产品变更",
        owner_id=order.owner_id,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(item)
    db.commit()
    return item


def _seed_subject_receipt_account_and_payment_config(db, *, subject_id: int = 13, subject_name: str = "重庆锦辉职业培训学校") -> tuple[SystemReceiptAccount, SystemPaymentChannelConfig]:
    """Seed one payment subject with matching receipt account and Chinaums config."""
    subject = _seed_business_subject(db, subject_id, subject_name)
    receipt_account = SystemReceiptAccount(
        business_subject_id=subject.id,
        business_subject_name=subject.subject_name,
        business_subject_snapshot={"id": subject.id, "subjectName": subject.subject_name},
        account_name="锦辉：扫码支付",
        bank_name="测试银行",
        account_no="6222020202029231",
        account_no_masked="6222****9231",
        account_type="BANK",
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add(receipt_account)
    db.flush()
    payment_config = SystemPaymentChannelConfig(
        business_subject_id=subject.id,
        receipt_account_id=receipt_account.id,
        receipt_account_snapshot={
            "id": receipt_account.id,
            "businessSubjectId": receipt_account.business_subject_id,
            "businessSubjectName": receipt_account.business_subject_name,
            "accountName": receipt_account.account_name,
            "bankName": receipt_account.bank_name,
            "accountNoMasked": receipt_account.account_no_masked,
            "accountType": receipt_account.account_type,
        },
        config_code=f"PCPAYCFG{subject.id}",
        config_name=f"{subject.subject_name}银联配置",
        channel_type="CHINAUMS_BILLS_QR",
        merchant_no="mid",
        terminal_no="tid",
        msg_src_id="103A",
        notify_url="https://example.test/api/public/payments/chinaums/notify",
        return_url="https://fns.hlxfjy.cn/",
        settings={
            **_payment_config_snapshot(subject.id)["settings"],
        },
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        sort_order=0,
        created_by=1,
        updated_by=1,
    )
    db.add(payment_config)
    db.commit()
    return receipt_account, payment_config


def test_product_change_qrcode_uses_source_order_receipt_account_subject(monkeypatch) -> None:
    """Verify product-change extra-payment QR code uses the source order receipt account subject."""
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, old_payment_order = _seed_payment_order(db)
        receipt_account, payment_config = _seed_subject_receipt_account_and_payment_config(db)
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.receipt_account_id = receipt_account.id
        order.receipt_account_snapshot = {"id": receipt_account.id, "accountName": receipt_account.account_name}
        order.payment_business_subject_id = None
        order.payment_business_subject_name = None
        order.paid_amount = order.amount
        order.payment_status = "PAID"
        order.status = "PAID"
        old_payment_order.status = "CLOSED"
        old_payment_order.bill_qrcode = None
        db.commit()
        item = _seed_product_change_application(db, user, order, data["level_product"], data["level_certificate"], total_diff=4380)
        item.change_status = "PENDING_EXTRA_PAYMENT"
        db.commit()
        _FakeChinaumsClient.response = {"errCode": "SUCCESS", "billQRCode": "https://pay.example/product-change"}
        _FakeChinaumsClient.post_called = 0
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)
        from app.services.c_order_product_changes import create_product_change_payment_qrcode

        result = create_product_change_payment_qrcode(db, item.id, 30, user)

        payment_order = db.query(CPaymentOrder).filter(CPaymentOrder.id == result["paymentOrderId"]).one()
        db.refresh(order)
        assert _FakeChinaumsClient.post_called == 1
        assert payment_order.business_subject_id == 13
        assert payment_order.business_subject_name == "重庆锦辉职业培训学校"
        assert payment_order.payment_config_id == payment_config.id
        assert payment_order.payment_config_snapshot["businessSubjectId"] == 13
        assert payment_order.order_id is None
        assert order.payment_business_subject_id is None
        assert order.status == "PAID"
        assert order.payment_status == "PAID"
    finally:
        db.close()


def test_product_change_extra_payment_keeps_source_order_paid() -> None:
    """Verify product-change extra-payment approval does not mutate the source order status."""
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, _payment_order = _seed_payment_order(db)
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.paid_amount = order.amount
        order.payment_status = "PAID"
        order.status = "PAID"
        db.commit()
        item = _seed_product_change_application(db, user, order, data["level_product"], data["level_certificate"], total_diff=400)
        from app.services.c_order_product_changes import _route_after_approval

        _route_after_approval(db, item, user)
        db.commit()
        db.refresh(order)
        db.refresh(item)

        assert item.change_status == "PENDING_EXTRA_PAYMENT"
        assert order.status == "PAID"
        assert order.payment_status == "PAID"
    finally:
        db.close()


def test_product_change_discount_keeps_target_fee_items_at_deal_price() -> None:
    """Verify product-change discounts waive payment only and do not reduce target service fee items."""
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, _payment_order = _seed_payment_order(db)
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.amount = Decimal("0.01")
        order.paid_amount = Decimal("0.01")
        order.receivable_amount = Decimal("0.01")
        order.payment_status = "PAID"
        order.status = "PAID"
        db.add(order)
        db.flush()
        db.add(
            COrderFeeItem(
                order_id=order.id,
                product_id=data["source_product"].id,
                source_component_id=None,
                component_code="LEGACYAPPRAISALFEE000029",
                component_name="鉴定费",
                component_type="APPRAISAL_FEE",
                amount=295,
                paid_amount=295,
                refunded_amount=0,
                revenue_included=False,
                commission_included=False,
                refundable=True,
                payable_required=True,
                payable_type="APPRAISAL_FEE",
                payable_status="PENDING",
                payout_limit=1,
                payout_count=0,
                payout_status="NONE",
                owner_id=user.id,
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        item = _seed_product_change_application(db, user, order, data["level_product"], data["level_certificate"], total_diff=3299.99)
        item.deal_price = Decimal("3300.00")
        item.target_total_amount = Decimal("3300.00")
        item.extra_payment_before_discount = Decimal("3299.99")
        item.discount_amount = Decimal("3299.99")
        item.extra_payment_amount = Decimal("0.00")
        item.performance_base_amount = Decimal("0.00")
        db.add(item)
        db.commit()

        from app.services.c_order_product_changes import _apply_product_change

        _apply_product_change(db, item, user)
        db.commit()
        db.refresh(item)
        db.refresh(order)
        target_order = db.query(COrder).filter(COrder.id == item.target_order_id).one()
        target_rows = db.query(COrderFeeItem).filter(COrderFeeItem.order_id == target_order.id, COrderFeeItem.is_deleted.is_(False)).all()
        rows_by_type = {row.component_type: row for row in target_rows}

        assert target_order.amount == Decimal("0.00")
        assert order.order_effect_status == "INVALID"
        assert len(target_rows) == 2
        assert rows_by_type["APPRAISAL_FEE"].amount == Decimal("295.00")
        assert rows_by_type["APPRAISAL_FEE"].paid_amount == Decimal("295.00")
        assert rows_by_type["COURSE_FEE"].amount == Decimal("3005.00")
        assert rows_by_type["COURSE_FEE"].paid_amount == Decimal("3005.00")
        assert rows_by_type["COURSE_FEE"].snapshot_json["targetFeeTotal"] == 3300.0
    finally:
        db.close()


def test_product_change_extra_payment_submits_approval_after_payment() -> None:
    """Verify product-change extra payment submits approval after payment and applies only after approval."""
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, _payment_order = _seed_payment_order(db)
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.paid_amount = order.amount
        order.payment_status = "PAID"
        order.status = "PAID"
        db.commit()
        item = _seed_product_change_application(db, user, order, data["level_product"], data["level_certificate"], total_diff=400)
        definition = ApprovalDefinition(
            code="CRM_C_ORDER_PRODUCT_CHANGE_APPROVAL",
            name="产品变更审批",
            biz_type="crm_c_order_product_change",
            category="crm",
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(definition)
        db.flush()
        version = ApprovalDefinitionVersion(
            definition_id=definition.id,
            version_no=1,
            status="PUBLISHED",
            dsl_json={
                "nodes": [
                    {"key": "start", "type": "start", "name": "开始"},
                    {
                        "key": "approver",
                        "type": "approval",
                        "name": "审批人",
                        "assigneeRule": {"type": "USER", "userIds": [user.id]},
                    },
                    {"key": "end", "type": "end", "name": "结束"},
                ],
                "edges": [
                    {"source": "start", "target": "approver"},
                    {"source": "approver", "target": "end"},
                ],
                "variables": [],
            },
            variables_schema=[],
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(version)
        db.flush()
        definition.current_version_id = version.id
        item.approval_status = "PENDING_APPROVAL"
        item.change_status = "PENDING_EXTRA_PAYMENT"
        db.commit()
        from app.services.c_order_product_changes import handle_product_change_approval_finished, simulate_product_change_extra_payment

        simulate_product_change_extra_payment(db, item.id, user)
        db.refresh(order)
        db.refresh(item)

        assert item.approval_status == "APPROVING"
        assert item.change_status == "APPROVING"
        assert item.approval_instance_id is not None
        assert item.extra_fund_ledger_id is not None
        assert order.product_id == data["source_product"].id
        assert order.product_name == data["source_product"].product_name
        assert order.status == "PAID"
        assert order.payment_status == "PAID"

        approval = db.query(ApprovalInstance).filter(ApprovalInstance.id == item.approval_instance_id).one()
        approval.snapshot_json = {
            key: value
            for key, value in approval.snapshot_json.items()
            if key not in {"extraPaymentPaid", "extraFundLedgerId", "extraPaymentOrderId"}
        }
        db.commit()
        from app.services.approval_engine import get_approval_instance_detail

        approval_detail = get_approval_instance_detail(db, item.approval_instance_id)
        approval_snapshot = approval_detail["instance"]["snapshotJson"]
        assert approval_snapshot["extraPaymentPaid"] is True
        assert approval_snapshot["extraFundLedgerId"] == item.extra_fund_ledger_id

        handle_product_change_approval_finished(db, ApprovalInstance(biz_id=item.id), "APPROVED", user)
        db.commit()
        db.refresh(order)
        db.refresh(item)
        target_order = db.query(COrder).filter(COrder.id == item.target_order_id).one()

        assert item.approval_status == "APPROVED"
        assert item.change_status == "APPLIED"
        assert item.target_order_no == target_order.order_no
        assert order.product_id == data["source_product"].id
        assert order.product_name == data["source_product"].product_name
        assert order.order_effect_status == "INVALID"
        assert order.order_effect_reason == "PRODUCT_CHANGED"
        assert order.status == "PAID"
        assert order.payment_status == "PAID"
        assert target_order.source_type == "PRODUCT_CHANGE"
        assert target_order.source_id == item.id
        assert target_order.product_id == data["level_product"].id
        assert target_order.product_name == data["level_product"].product_name
        assert target_order.amount == Decimal("400.00")
        assert target_order.owner_id == user.id
        target_fee_rows = db.query(COrderFeeItem).filter(COrderFeeItem.order_id == target_order.id, COrderFeeItem.is_deleted.is_(False)).all()
        assert len(target_fee_rows) == 1
        assert target_fee_rows[0].product_id == data["level_product"].id
        assert target_fee_rows[0].source_component_id is None
        assert target_fee_rows[0].component_type == "COURSE_FEE"
        assert target_fee_rows[0].amount == Decimal("1680.00")
        assert target_fee_rows[0].paid_amount == Decimal("1680.00")
        assert target_fee_rows[0].snapshot_json["source"] == "product_change_source_fee_migration"
        assert target_fee_rows[0].snapshot_json["targetFeeTotal"] == 1680.0
        assert target_fee_rows[0].snapshot_json["trainingFeeRecalculatedAmount"] == 1680.0
        source_fee_rows = db.query(COrderFeeItem).filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False)).all()
        assert source_fee_rows == []

        payment_record = db.query(CPaymentRecord).filter(CPaymentRecord.target_type == "C_ORDER_PRODUCT_CHANGE", CPaymentRecord.target_id == item.id).one()
        ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.source_table == "c_order_product_change_applications", FinanceFundLedger.source_id == item.id).one()
        assert payment_record.order_id == target_order.id
        assert ledger.order_id == target_order.id
    finally:
        db.close()


def test_product_change_summary_overrides_paid_order_status_for_display() -> None:
    """Verify list payload shows paid orders as pending when product-change extra payment is active."""
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, _payment_order = _seed_payment_order(db)
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.paid_amount = order.amount
        order.payment_status = "PAID"
        order.status = "PAID"
        db.commit()
        item = _seed_product_change_application(db, user, order, data["level_product"], data["level_certificate"], total_diff=400)
        item.change_status = "PENDING_EXTRA_PAYMENT"
        db.commit()
        from app.services.crm_c import _c_order_product_change_summary_map

        summary = _c_order_product_change_summary_map(db, [order.id])

        assert summary[order.id]["status"] == "PENDING_EXTRA_PAYMENT"
        assert summary[order.id]["paymentStatus"] == "PARTIAL"
        assert summary[order.id]["hasActiveProductChange"] is True
    finally:
        db.close()


def test_product_change_extra_payment_ledger_uses_source_order_receipt_account(monkeypatch) -> None:
    """Verify product-change extra-payment ledger keeps the source order receipt account."""
    monkeypatch.setattr(
        "app.services.c_order_product_changes.sync_applied_product_change_to_hanlian_academy",
        lambda *_args, **_kwargs: None,
    )
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, _old_payment_order = _seed_payment_order(db)
        receipt_account, _payment_config = _seed_subject_receipt_account_and_payment_config(db)
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.receipt_account_id = receipt_account.id
        order.receipt_account_snapshot = {"id": receipt_account.id, "accountName": receipt_account.account_name}
        order.payment_business_subject_id = None
        order.payment_business_subject_name = None
        db.commit()
        item = _seed_product_change_application(db, user, order, data["level_product"], data["level_certificate"], total_diff=4380)
        item.change_status = "PENDING_EXTRA_PAYMENT"
        db.commit()
        from app.services.c_order_product_changes import simulate_product_change_extra_payment

        simulate_product_change_extra_payment(db, item.id, user)

        ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.source_table == "c_order_product_change_applications", FinanceFundLedger.source_id == item.id).one()
        assert ledger.account_name == "锦辉：扫码支付"
        assert ledger.account_no_masked == "6222****9231"
        assert ledger.raw_payload["receiptAccountId"] == receipt_account.id
        assert ledger.raw_payload["businessSubjectId"] == 13
        assert ledger.raw_payload["businessSubjectName"] == "重庆锦辉职业培训学校"
    finally:
        db.close()


def test_product_change_invoice_subject_falls_back_to_source_order_receipt_account() -> None:
    """Verify existing product-change ledgers without receipt id can still resolve invoice subject."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _old_payment_order = _seed_payment_order(db)
        receipt_account, _payment_config = _seed_subject_receipt_account_and_payment_config(db)
        order.receipt_account_id = receipt_account.id
        order.receipt_account_snapshot = {"id": receipt_account.id, "accountName": receipt_account.account_name}
        order.payment_business_subject_id = None
        order.payment_business_subject_name = None
        db.commit()
        ledger = FinanceFundLedger(
            ledger_no="LS202606300001",
            direction="INCOME",
            amount=4380,
            occurred_at=datetime.now(UTC),
            biz_type="PRODUCT_CHANGE_EXTRA_PAYMENT",
            source_table="c_order_product_change_applications",
            source_no="PC202606300004",
            order_id=order.id,
            counterparty_type="CUSTOMER",
            counterparty_id=order.customer_id,
            counterparty_name=order.customer_name,
            customer_id=order.customer_id,
            pay_method="CHINAUMS_BILLS_QR",
            account_name=order.customer_name,
            account_no_masked=None,
            transaction_no="SIM-PC-PC202606300004",
            raw_payload={"receiptAccountId": None, "fallbackAccountName": order.customer_name},
            match_status="MATCHED",
            confirm_status="CONFIRMED",
            settled_amount=4380,
            unsettled_amount=0,
            owner_id=order.owner_id,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(ledger)
        db.commit()
        from app.services.finance import _invoice_subject_snapshot_from_ledger

        snapshot = _invoice_subject_snapshot_from_ledger(db, ledger)

        assert snapshot["invoiceSubjectId"] == 13
        assert snapshot["invoiceSubjectName"] == "重庆锦辉职业培训学校"
    finally:
        db.close()


def test_product_change_can_reuse_soft_deleted_fee_component_after_multiple_changes(monkeypatch) -> None:
    """Verify product changes can switch back to a product whose fee item was soft-deleted before."""
    db = _make_db()
    try:
        user = _seed_user(db)
        monkeypatch.setattr(
            "app.services.c_order_product_changes._prepare_hanlian_academy_product_change_snapshot",
            lambda *_args, **_kwargs: None,
        )
        customer = Customer(
            customer_name="产品变更客户",
            phone="13800138000",
            owner_id=user.id,
            status="DEAL",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        work_type = WorkType(
            name="产品变更工种",
            code="CHANGE_WORK",
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([customer, work_type])
        db.flush()
        source_certificate = Certificate(
            certificate_name="产品A证书",
            certificate_code="CHANGE_SOURCE_CERT",
            work_type_id=work_type.id,
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        target_certificate = Certificate(
            certificate_name="产品B证书",
            certificate_code="CHANGE_TARGET_CERT",
            work_type_id=work_type.id,
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([source_certificate, target_certificate])
        db.flush()
        source_product = CourseProduct(
            product_code="CHANGE_SOURCE",
            product_name="产品A",
            certificate_id=source_certificate.id,
            product_type="STANDARD",
            sales_channel="C",
            sale_price=1280,
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        target_product = CourseProduct(
            product_code="CHANGE_TARGET",
            product_name="产品B",
            certificate_id=target_certificate.id,
            product_type="STANDARD",
            sales_channel="C",
            sale_price=1580,
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([source_product, target_product])
        db.flush()
        source_component = CourseProductFeeComponent(
            product_id=source_product.id,
            component_code="CHANGE_SOURCE_APPRAISAL",
            component_name="鉴定费",
            component_type="APPRAISAL_FEE",
            amount=295,
            pricing_mode="MANUAL",
            revenue_included=False,
            commission_included=False,
            refundable=True,
            payable_required=True,
            payable_type="APPRAISAL_FEE",
            payout_limit=1,
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        target_component = CourseProductFeeComponent(
            product_id=target_product.id,
            component_code="CHANGE_TARGET_APPRAISAL",
            component_name="鉴定费",
            component_type="APPRAISAL_FEE",
            amount=395,
            pricing_mode="MANUAL",
            revenue_included=False,
            commission_included=False,
            refundable=True,
            payable_required=True,
            payable_type="APPRAISAL_FEE",
            payout_limit=1,
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add_all([source_component, target_component])
        db.flush()
        order = COrder(
            order_no="CO202606290004",
            customer_id=customer.id,
            owner_id=user.id,
            customer_name=customer.customer_name,
            phone=customer.phone,
            product_id=source_product.id,
            product_name=source_product.product_name,
            certificate_id=source_certificate.id,
            certificate_name=source_certificate.certificate_name,
            amount=1280,
            receivable_amount=1280,
            paid_amount=1280,
            payment_status="PAID",
            status="PAID",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(order)
        db.flush()
        db.add(
            COrderFeeItem(
                order_id=order.id,
                product_id=source_product.id,
                source_component_id=source_component.id,
                component_code=source_component.component_code,
                component_name=source_component.component_name,
                component_type=source_component.component_type,
                amount=295,
                paid_amount=295,
                refunded_amount=0,
                revenue_included=False,
                commission_included=False,
                refundable=True,
                payable_required=True,
                payable_type="APPRAISAL_FEE",
                payable_status="PENDING",
                payout_limit=1,
                payout_count=0,
                payout_status="NONE",
                owner_id=user.id,
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            )
        )
        db.commit()

        def fee_snapshot(component: CourseProductFeeComponent) -> list[dict[str, object]]:
            """Build a product-change target fee snapshot from one fee component."""
            return [
                {
                    "sourceComponentId": component.id,
                    "componentCode": component.component_code,
                    "componentName": component.component_name,
                    "componentType": component.component_type,
                    "amount": str(component.amount),
                    "revenueIncluded": component.revenue_included,
                    "commissionIncluded": component.commission_included,
                    "refundable": component.refundable,
                    "payableRequired": component.payable_required,
                    "payableType": component.payable_type,
                    "payeeType": None,
                    "payeeId": None,
                    "payeeName": None,
                    "payeeSnapshot": {},
                    "snapshotJson": {"sourceComponentId": component.id},
                }
            ]

        from app.services.c_order_product_changes import _apply_product_change

        first_change = COrderProductChangeApplication(
            application_no="PC202606300001",
            order_id=order.id,
            order_no=order.order_no,
            customer_id=customer.id,
            source_product_id=source_product.id,
            source_product_name=source_product.product_name,
            source_certificate_id=source_certificate.id,
            source_certificate_name=source_certificate.certificate_name,
            target_product_id=target_product.id,
            target_product_name=target_product.product_name,
            target_certificate_id=target_certificate.id,
            target_certificate_name=target_certificate.certificate_name,
            target_fee_items_snapshot=fee_snapshot(target_component),
            source_total_amount=1280,
            target_total_amount=1580,
            deal_price=1580,
            total_diff_amount=300,
            revenue_diff_amount=300,
            commission_diff_amount=300,
            refundable_diff_amount=0,
            extra_payment_before_discount=300,
            discount_amount=0,
            extra_payment_amount=300,
            refund_amount=0,
            actual_refundable_amount=0,
            blocked_refund_amount=0,
            performance_base_amount=300,
            approval_status="APPROVED",
            change_status="READY_TO_APPLY",
            change_reason="测试第一次产品变更",
            owner_id=user.id,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(first_change)
        db.flush()
        _apply_product_change(db, first_change, user)
        db.commit()
        db.refresh(first_change)
        first_target_order = db.query(COrder).filter(COrder.id == first_change.target_order_id).one()

        second_change = COrderProductChangeApplication(
            application_no="PC202606300002",
            order_id=first_target_order.id,
            order_no=first_target_order.order_no,
            customer_id=customer.id,
            source_product_id=first_target_order.product_id,
            source_product_name=first_target_order.product_name,
            source_certificate_id=first_target_order.certificate_id,
            source_certificate_name=first_target_order.certificate_name,
            target_product_id=source_product.id,
            target_product_name=source_product.product_name,
            target_certificate_id=source_certificate.id,
            target_certificate_name=source_certificate.certificate_name,
            target_fee_items_snapshot=fee_snapshot(source_component),
            source_total_amount=1580,
            target_total_amount=1280,
            deal_price=1280,
            total_diff_amount=-300,
            revenue_diff_amount=0,
            commission_diff_amount=0,
            refundable_diff_amount=300,
            extra_payment_before_discount=0,
            discount_amount=0,
            extra_payment_amount=0,
            refund_amount=300,
            actual_refundable_amount=300,
            blocked_refund_amount=0,
            performance_base_amount=0,
            approval_status="APPROVED",
            change_status="READY_TO_APPLY",
            change_reason="测试第二次产品变更",
            owner_id=user.id,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(second_change)
        db.flush()
        _apply_product_change(db, second_change, user)
        db.commit()
        db.refresh(second_change)
        second_target_order = db.query(COrder).filter(COrder.id == second_change.target_order_id).one()

        source_rows = db.query(COrderFeeItem).filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False)).all()
        first_target_rows = db.query(COrderFeeItem).filter(COrderFeeItem.order_id == first_target_order.id, COrderFeeItem.is_deleted.is_(False)).all()
        second_target_rows = db.query(COrderFeeItem).filter(COrderFeeItem.order_id == second_target_order.id, COrderFeeItem.is_deleted.is_(False)).all()
        assert order.product_id == source_product.id
        assert order.order_effect_status == "INVALID"
        assert first_target_order.product_id == target_product.id
        assert first_target_order.order_effect_status == "INVALID"
        assert second_target_order.product_id == source_product.id
        assert second_target_order.order_effect_status == "VALID"
        assert source_rows == []
        first_target_by_type = {row.component_type: row for row in first_target_rows}
        assert first_target_by_type == {}
        second_target_by_type = {row.component_type: row for row in second_target_rows}
        assert len(second_target_rows) == 2
        assert second_target_by_type["APPRAISAL_FEE"].source_component_id == source_component.id
        assert second_target_by_type["APPRAISAL_FEE"].amount == Decimal("295.00")
        assert second_target_by_type["APPRAISAL_FEE"].paid_amount == Decimal("295.00")
        assert second_target_by_type["COURSE_FEE"].amount == Decimal("985.00")
        assert second_target_by_type["COURSE_FEE"].paid_amount == Decimal("985.00")
        assert second_target_by_type["COURSE_FEE"].snapshot_json["targetFeeTotal"] == 1280.0
        assert second_target_by_type["COURSE_FEE"].snapshot_json["trainingFeeRecalculatedAmount"] == 985.0
    finally:
        db.close()


def test_product_change_special_sync_uses_certificate_dimension_operation(monkeypatch) -> None:
    """Verify product-change special sync routes operation type by certificate dimensions."""
    monkeypatch.setenv("HANLIAN_ACADEMY_SYNC_ENABLED", "true")
    monkeypatch.setenv("HANLIAN_ACADEMY_BASE_URL", "http://localhost:8082")
    get_settings.cache_clear()
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, _payment_order = _seed_payment_order(db)
        student = Student(student_no="S20240101001", student_name="张三", phone="13800138000", id_card_no="510100199001010000", gender="1", student_status="ACTIVE", is_deleted=False, created_by=user.id, updated_by=user.id)
        db.add(student)
        db.flush()
        order.student_id = student.id
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.legacy_class_id = 101
        db.add(order)
        db.commit()
        calls: list[tuple[str, dict]] = []

        def fake_post_json(url: str, payload: dict) -> dict:
            calls.append((url, payload))
            return {"code": 200, "msg": "成功", "data": True, "success": True}

        monkeypatch.setattr("app.services.hanlian_academy_sync._post_json", fake_post_json)
        item = _seed_product_change_application(db, user, order, data["direction_product"], data["direction_certificate"])
        from app.services.c_order_product_changes import _apply_product_change, sync_applied_product_change_to_hanlian_academy

        _apply_product_change(db, item, user)
        db.commit()
        sync_applied_product_change_to_hanlian_academy(db, item.id, user)

        db.refresh(order)
        db.refresh(item)
        target_order = db.query(COrder).filter(COrder.id == item.target_order_id).one()
        assert order.legacy_class_id == 101
        assert target_order.legacy_class_id == 202
        assert [call[0] for call in calls] == [
            "http://localhost:8082/api/suffix/new-system/synchronous/acceptSpecialSync",
        ]
        assert calls[0][1]["operate_type"] == "ChangeDirection"
        assert calls[0][1]["old_product_class_id"] == 101
        assert calls[0][1]["new_product_class_id"] == 202
        record = db.query(HanlianAcademyStudentSyncRecord).filter(HanlianAcademyStudentSyncRecord.sync_scene == f"PRODUCT_CHANGE_{item.id}").one()
        assert record.status == "SUCCESS"
    finally:
        db.close()
        get_settings.cache_clear()


@pytest.mark.parametrize(
    ("target_key", "target_cert_key", "total_diff", "expected_operate_type", "expected_new_class_id"),
    [
        ("word_product", "word_certificate", 0, "ChangeWordClass", 404),
        ("level_product", "level_certificate", 400, "ChangeLevel", 303),
        ("source_product", "source_certificate", 300, "UpGrade", 101),
        ("source_product", "source_certificate", -200, "DownGrade", 101),
    ],
)
def test_product_change_special_sync_operation_type_precedence(
    target_key: str,
    target_cert_key: str,
    total_diff: float,
    expected_operate_type: str,
    expected_new_class_id: int,
) -> None:
    """Verify work type, level, direction and price-diff operation routing."""
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, _payment_order = _seed_payment_order(db)
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.legacy_class_id = 101
        db.commit()
        from app.services.hanlian_academy_sync import resolve_product_change_sync_context

        item = _seed_product_change_application(
            db,
            user,
            order,
            data[target_key],
            data[target_cert_key],
            total_diff=total_diff,
        )

        context = resolve_product_change_sync_context(db, order, item)
        assert context["operateType"] == expected_operate_type
        assert context["oldProductClassId"] == 101
        assert context["newProductClassId"] == expected_new_class_id
    finally:
        db.close()


def test_product_change_special_sync_failure_records_without_rollback(monkeypatch) -> None:
    """Verify Hanlian Academy special sync failure is recorded after local product change applies."""
    monkeypatch.setenv("HANLIAN_ACADEMY_SYNC_ENABLED", "true")
    monkeypatch.setenv("HANLIAN_ACADEMY_BASE_URL", "http://localhost:8082")
    get_settings.cache_clear()
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, _payment_order = _seed_payment_order(db)
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.legacy_class_id = 101
        db.commit()

        def fake_post_json(_url: str, _payload: dict) -> dict:
            raise RuntimeError("special sync unavailable")

        monkeypatch.setattr("app.services.hanlian_academy_sync._post_json", fake_post_json)
        item = _seed_product_change_application(db, user, order, data["level_product"], data["level_certificate"], total_diff=400)
        from app.services.c_order_product_changes import _apply_product_change, sync_applied_product_change_to_hanlian_academy

        _apply_product_change(db, item, user)
        db.commit()
        sync_applied_product_change_to_hanlian_academy(db, item.id, user)

        db.refresh(item)
        db.refresh(order)
        target_order = db.query(COrder).filter(COrder.id == item.target_order_id).one()
        record = db.query(HanlianAcademyStudentSyncRecord).filter(HanlianAcademyStudentSyncRecord.sync_scene == f"PRODUCT_CHANGE_{item.id}").one()
        assert item.change_status == "APPLIED"
        assert order.legacy_class_id == 101
        assert target_order.legacy_class_id == 303
        assert record.status == "FAILED"
        assert "special sync unavailable" in (record.last_error or "")
    finally:
        db.close()
        get_settings.cache_clear()


def test_product_change_special_sync_missing_target_mapping_records_failure(monkeypatch) -> None:
    """Verify missing target Hanlian class mapping records a failed special sync."""
    monkeypatch.setenv("HANLIAN_ACADEMY_SYNC_ENABLED", "true")
    monkeypatch.setenv("HANLIAN_ACADEMY_BASE_URL", "http://localhost:8082")
    get_settings.cache_clear()
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, _payment_order = _seed_payment_order(db)
        target_product = data["direction_product"]
        target_product.legacy_class_id = None
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.legacy_class_id = 101
        db.commit()
        calls: list[tuple[str, dict]] = []

        def fake_post_json(url: str, payload: dict) -> dict:
            calls.append((url, payload))
            return {"code": 200, "msg": "成功", "data": True, "success": True}

        monkeypatch.setattr("app.services.hanlian_academy_sync._post_json", fake_post_json)
        item = _seed_product_change_application(db, user, order, target_product, data["direction_certificate"])
        from app.services.c_order_product_changes import _apply_product_change, sync_applied_product_change_to_hanlian_academy

        _apply_product_change(db, item, user)
        db.commit()
        sync_applied_product_change_to_hanlian_academy(db, item.id, user)

        db.refresh(order)
        db.refresh(item)
        target_order = db.query(COrder).filter(COrder.id == item.target_order_id).one()
        record = db.query(HanlianAcademyStudentSyncRecord).filter(HanlianAcademyStudentSyncRecord.sync_scene == f"PRODUCT_CHANGE_{item.id}").one()
        assert item.change_status == "APPLIED"
        assert order.legacy_class_id == 101
        assert target_order.legacy_class_id is None
        assert calls == []
        assert record.status == "FAILED"
        assert "new_product_class_id" in (record.last_error or "")
    finally:
        db.close()
        get_settings.cache_clear()


def test_product_change_special_sync_only_posts_special_business(monkeypatch) -> None:
    """Verify product-change sync only posts the special-business payload."""
    monkeypatch.setenv("HANLIAN_ACADEMY_SYNC_ENABLED", "true")
    monkeypatch.setenv("HANLIAN_ACADEMY_BASE_URL", "http://localhost:8082")
    get_settings.cache_clear()
    db = _make_db()
    try:
        user = _seed_user(db)
        data = _seed_product_change_dimension_data(db, user)
        order, _payment_order = _seed_payment_order(db)
        order.product_id = data["source_product"].id
        order.product_name = data["source_product"].product_name
        order.certificate_id = data["source_certificate"].id
        order.certificate_name = data["source_certificate"].certificate_name
        order.legacy_class_id = 101
        db.commit()
        calls: list[tuple[str, dict]] = []

        def fake_post_json(url: str, payload: dict) -> dict:
            calls.append((url, payload))
            return {"code": 200, "msg": "成功", "data": True, "success": True}

        monkeypatch.setattr("app.services.hanlian_academy_sync._post_json", fake_post_json)
        item = _seed_product_change_application(db, user, order, data["direction_product"], data["direction_certificate"])
        from app.services.c_order_product_changes import _apply_product_change, sync_applied_product_change_to_hanlian_academy

        _apply_product_change(db, item, user)
        db.commit()
        sync_applied_product_change_to_hanlian_academy(db, item.id, user)

        assert [call[0] for call in calls] == [
            "http://localhost:8082/api/suffix/new-system/synchronous/acceptSpecialSync",
        ]
        assert calls[0][1]["old_product_class_id"] == 101
        assert calls[0][1]["new_product_class_id"] == 202
        record = db.query(HanlianAcademyStudentSyncRecord).filter(HanlianAcademyStudentSyncRecord.sync_scene == f"PRODUCT_CHANGE_{item.id}").one()
        assert record.status == "SUCCESS"
    finally:
        db.close()
        get_settings.cache_clear()


def test_order_ledger_hides_legacy_income_fund_ledger_when_payment_record_exists() -> None:
    """Verify migrated legacy income is not double-counted in the order ledger timeline."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db, order_amount=295.0)
        payment_record = CPaymentRecord(
            payment_no="CPLEG00051387",
            order_id=order.id,
            target_type="C_ORDER",
            target_id=order.id,
            target_no=order.order_no,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            amount=295,
            pay_method="LEGACY_MANUAL",
            transaction_no="LEGACY-COST-51387",
            paid_at="2025-12-10",
            status="PAID",
            created_by=user.id,
            updated_by=user.id,
            remark="旧系统 costs 收款迁移，legacy_cost_id=51387",
        )
        income_ledger = FinanceFundLedger(
            ledger_no="FLLEGI00051387",
            direction="INCOME",
            amount=295,
            occurred_at=datetime(2025, 12, 10, tzinfo=UTC),
            biz_type="LEGACY_STUDENT_COST_INCOME",
            source_table="legacy_costs",
            source_id=51387,
            source_no="CPLEG00051387",
            counterparty_type="STUDENT",
            customer_id=order.customer_id,
            order_id=order.id,
            pay_method="LEGACY_MANUAL",
            transaction_no="LEGACY-COST-51387",
            match_status="CONFIRMED",
            confirm_status="CONFIRMED",
            settled_amount=295,
            unsettled_amount=0,
            owner_id=order.owner_id,
            created_by=user.id,
            updated_by=user.id,
            remark="旧系统费用收款流水，legacy_cost_id=51387",
        )
        payout_ledger = FinanceFundLedger(
            ledger_no="FLLEGP00051387",
            direction="EXPENSE",
            amount=295,
            occurred_at=datetime(2026, 1, 9, tzinfo=UTC),
            biz_type="LEGACY_COST_PAYOUT",
            source_table="legacy_costs",
            source_id=51387,
            source_no="LEGACYCOST00051387",
            counterparty_type="LEGACY_PAYEE",
            customer_id=order.customer_id,
            order_id=order.id,
            pay_method="LEGACY_MANUAL",
            transaction_no="LEGACY-COST-PAYOUT-51387",
            match_status="CONFIRMED",
            confirm_status="CONFIRMED",
            settled_amount=295,
            unsettled_amount=0,
            owner_id=order.owner_id,
            created_by=user.id,
            updated_by=user.id,
            remark="旧系统费用支出流水，legacy_cost_id=51387",
        )
        db.add_all([payment_record, income_ledger, payout_ledger])
        db.commit()

        ledger = list_c_order_ledger_records(db, user, order.id)
        assert [item["recordNo"] for item in ledger["items"]] == ["FLLEGP00051387", "CPLEG00051387"]
        assert sum(item["amount"] if item["direction"] == "INCOME" else -item["amount"] for item in ledger["items"]) == 0
    finally:
        db.close()


def test_sync_status_raises_on_gateway_business_error(monkeypatch) -> None:
    """Verify query business errors are surfaced instead of being stored as WAIT_PAY."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_payment_order(db)
        _FakeChinaumsClient.response = {"errCode": "ABNORMAL_REQUEST_TIME", "errMsg": "请求时间跟当前系统时间差异过大。"}
        _FakeChinaumsClient.post_called = 0
        _FakeChinaumsClient.last_payload = None
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        with pytest.raises(AppError) as exc_info:
            sync_chinaums_payment_status(db, ChinaumsPaymentSyncRequest.model_validate({"orderId": order.id}), user)

        db.refresh(payment_order)
        assert exc_info.value.code == "CHINAUMS-PAY-QUERY-001"
        assert payment_order.status == "QR_CREATED"
        assert len(str(_FakeChinaumsClient.last_payload["requestTimestamp"])) == 19
    finally:
        db.close()


def test_notify_is_idempotent(monkeypatch) -> None:
    """Verify a duplicate notifyId does not create duplicate payment records."""
    db = _make_db()
    try:
        order, payment_order = _seed_payment_order(db)
        _FakeChinaumsClient.verify_result = True
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)
        raw_payload = {
            "notifyId": "notify001",
            "billNo": payment_order.bill_no,
            "billStatus": "PAID",
            "billPayment": {"status": "TRADE_SUCCESS", "paySeqId": "pay001", "totalAmount": payment_order.amount_cent},
            "sign": "valid",
        }
        notify_payload = ChinaumsPaymentNotifyPayload.model_validate(raw_payload)

        first_result = handle_chinaums_payment_notify(db, notify_payload, raw_payload)
        second_result = handle_chinaums_payment_notify(db, notify_payload, raw_payload)

        db.refresh(order)
        assert first_result["ok"] is True
        assert second_result == {"ok": True, "duplicate": True}
        assert order.payment_status == "PAID"
        assert db.query(CPaymentNotification).count() == 1
        assert db.query(CPaymentRecord).count() == 1
    finally:
        db.close()


def test_public_notify_route_accepts_form_payload(monkeypatch) -> None:
    """Verify the public callback accepts Chinaums form-encoded payloads and returns plain SUCCESS."""
    app = create_app()
    db = _make_db()
    try:
        def override_db():
            yield db

        app.dependency_overrides[db_dependency] = override_db
        client = TestClient(app)
        order, payment_order = _seed_payment_order(db)
        _FakeChinaumsClient.verify_result = True
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        response = client.post(
            "/api/public/payments/chinaums/notify",
            data={
                "notifyId": "notify-form-001",
                "billNo": payment_order.bill_no,
                "billStatus": "PAID",
                "billPayment": '{"status":"TRADE_SUCCESS","paySeqId":"pay001","totalAmount":128000}',
                "sign": "valid",
            },
        )

        assert response.status_code == 200
        assert response.text == "SUCCESS"
    finally:
        db.close()


def test_public_notify_route_writes_system_log_on_error(monkeypatch) -> None:
    """Verify a failed Chinaums payment callback is persisted in the system log."""
    app = create_app()
    engine, db = _make_shared_db()
    try:
        def override_db():
            yield db

        app.dependency_overrides[db_dependency] = override_db
        monkeypatch.setattr("app.api.routes_public.SessionLocal", sessionmaker(bind=engine))
        client = TestClient(app)

        response = client.post(
            "/api/public/payments/chinaums/notify",
            data={
                "billNo": "MSG404",
                "billStatus": "PAID",
                "billPayment": '{"status":"TRADE_SUCCESS","paySeqId":"pay001","totalAmount":128000}',
                "sign": "valid",
            },
        )

        assert response.status_code == 400
        row = db.query(SystemLog).order_by(SystemLog.id.desc()).first()
        assert row is not None
        assert row.module == "finance"
        assert row.action == "payment:chinaums:notify"
        assert row.success is False
        assert row.status_code == 400
        assert row.result_code == "CHINAUMS-NOTIFY-001"
        assert row.content == "银联商务支付通知回调失败"
        assert "MSG404" in (row.request_params or "")
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_refund_calls_gateway_and_updates_status(monkeypatch) -> None:
    """Verify refund starts from payment record and persists gateway response."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, payment_order = _seed_payment_order(db)
        payment_order.status = "PAID"
        payment_order.pay_seq_id = "pay001"
        payment_config_snapshot = _payment_config_snapshot()
        payment_config_snapshot["msgSrcId"] = "3JY4"
        payment_order.payment_config_snapshot = payment_config_snapshot
        payment_record = CPaymentRecord(
            payment_no="CP202605190001",
            order_id=order.id,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            amount=order.amount,
            pay_method="CHINAUMS_BILLS_QR",
            transaction_no="pay001",
            paid_at=datetime.now(UTC).isoformat(),
            status="PAID",
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
        db.add_all([payment_order, payment_record])
        db.commit()
        _FakeChinaumsClient.response = {
            "billStatus": "TRADE_REFUND",
            "refundStatus": "SUCCESS",
            "refundOrderId": "refund001",
            "refundAmount": payment_order.amount_cent,
        }
        _FakeChinaumsClient.post_called = 0
        monkeypatch.setattr("app.services.chinaums_pay.ChinaumsPayClient", _FakeChinaumsClient)

        result = refund_chinaums_payment(
            db,
            ChinaumsRefundRequest.model_validate(
                {"paymentRecordId": payment_record.id, "refundAmountCent": payment_order.amount_cent, "refundReason": "学员退费"}
            ),
            user,
        )

        db.refresh(order)
        db.refresh(payment_order)
        refund = db.query(CPaymentRefund).one()
        assert result["refundStatus"] == "SUCCESS"
        assert refund.refund_status == "SUCCESS"
        assert refund.request_payload["refundOrderId"] == refund.refund_no
        assert refund.refund_no.startswith("3JY4")
        assert _FakeChinaumsClient.last_payload["refundOrderId"].startswith("3JY4")
        assert payment_order.status == "REFUNDED"
        assert order.status == "REFUNDED"
        assert order.payment_status == "REFUNDED"
        assert order.refund_status == "REFUNDED"
        assert _FakeChinaumsClient.post_called == 1
    finally:
        db.close()


def test_product_change_refund_creates_distinct_fund_ledger_type() -> None:
    """Verify product-change refunds do not reuse the normal order refund ledger type."""
    db = _make_db()
    try:
        user = _seed_user(db)
        order, _payment_order = _seed_payment_order(db)
        refund = COrderRefundApplication(
            application_no="RA202605280003",
            refund_biz_type="PRODUCT_CHANGE",
            order_id=order.id,
            order_no=order.order_no,
            customer_id=order.customer_id,
            owner_id=order.owner_id,
            refund_source_type="NEW_SYSTEM_PAYMENT",
            refund_method="PARTIAL",
            refund_amount=1690,
            refundable_amount=1690,
            paid_amount=order.amount,
            refund_reason="产品变更差价退款：PC202605280006",
            convert_to_refund_student=False,
            approval_status="APPROVED",
            refund_status="REFUND_SUCCESS",
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(refund)
        db.flush()

        ledger = _create_refund_fund_ledger(db, order, refund, user.id)

        assert ledger.biz_type == "PRODUCT_CHANGE_REFUND"
    finally:
        db.close()
