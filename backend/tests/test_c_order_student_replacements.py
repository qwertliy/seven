from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.db.base import Base
from app.models.auth import UnifiedUser
from app.models.business import (
    COrder,
    COrderPerformanceAttribution,
    COrderStudentReplacementApplication,
    FinanceInvoiceApplication,
    FinanceInvoiceApplicationItem,
    FinanceInvoiceApprovalRequest,
    FinanceInvoiceApprovalRequestItem,
    Student,
)
from app.schemas.crm import COrderStudentReplacementApplicationCreateRequest
from app.services.c_order_student_replacements import (
    apply_c_order_student_replacement,
    create_c_order_student_replacement_application,
    get_c_order_student_replacement_application_detail,
    list_student_replacement_candidate_orders,
)


def _make_db():
    """Create one isolated SQLite database for C-order student replacement tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def _seed_user(db) -> UnifiedUser:
    """Seed one active operator."""
    user = UnifiedUser(
        id=1,
        username="admin",
        password_hash="hashed",
        real_name="管理员",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    db.add(user)
    db.commit()
    return user


def test_student_replacement_allows_order_without_channel(monkeypatch) -> None:
    """Verify C-order student replacement no longer requires a bound channel."""
    db = _make_db()
    try:
        operator = _seed_user(db)

        def fake_submit_replacement_approval(_db, item, _applicant):
            item.approval_instance_id = 1
            item.application_status = "APPROVING"
            _db.add(item)
            return None

        monkeypatch.setattr(
            "app.services.c_order_student_replacements._submit_replacement_approval",
            fake_submit_replacement_approval,
        )

        source_student = Student(
            student_no="STU202607090001",
            student_name="张三",
            phone="13800000000",
            id_card_no="510100199001010000",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(source_student)
        db.flush()
        source_order = COrder(
            order_no="CO202607090001",
            student_id=source_student.id,
            customer_name="张三",
            phone="13800000000",
            owner_id=operator.id,
            product_id=33,
            product_name="消防设施操作员精品班",
            amount=1280,
            paid_amount=1280,
            payment_status="PAID",
            status="PAID",
            channel_id=None,
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(source_order)
        db.commit()

        candidates = list_student_replacement_candidate_orders(db, source_order.id, operator)
        candidate = next(item for item in candidates["items"] if item["id"] == source_order.id)
        assert candidate["replaceable"] is True
        assert candidate["replacementBlockReason"] is None

        result = create_c_order_student_replacement_application(
            db,
            COrderStudentReplacementApplicationCreateRequest(
                sourceOrderId=source_order.id,
                targetStudentName="李四",
                targetPhone="13900000000",
                targetIdCardNo="510100199201010000",
                targetGender="0",
                replacementReason="无渠道订单换人",
            ),
            operator,
        )

        assert result["sourceOrderId"] == source_order.id
        assert result["applicationStatus"] == "APPROVING"
        assert result["beforeSnapshot"]["order"]["idCardNo"] == source_student.id_card_no
    finally:
        db.close()


def test_student_replacement_detail_fills_source_order_id_card_from_student() -> None:
    """Verify old replacement details can show source student id-card numbers."""
    db = _make_db()
    try:
        operator = _seed_user(db)
        source_student = Student(
            student_no="STU202607140001",
            student_name="张三",
            phone="13800000000",
            id_card_no="510100199001010000",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(source_student)
        db.flush()
        source_order = COrder(
            order_no="CO202607140001",
            student_id=source_student.id,
            customer_name="张三",
            phone="13800000000",
            owner_id=operator.id,
            product_id=33,
            product_name="消防设施操作员精品班",
            amount=1280,
            paid_amount=1280,
            payment_status="PAID",
            status="PAID",
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(source_order)
        db.flush()
        application = COrderStudentReplacementApplication(
            application_no="SR202607140001",
            source_order_id=source_order.id,
            source_order_no=source_order.order_no,
            source_student_id=source_student.id,
            source_student_name_snapshot="张三",
            source_phone_snapshot="13800000000",
            target_student_name="李四",
            target_phone="13900000000",
            target_id_card_no="510100199201010000",
            target_gender="0",
            application_status="APPROVING",
            before_snapshot={"order": {"orderNo": source_order.order_no}},
            after_snapshot={"targetStudent": {"studentName": "李四"}},
            replacement_reason="旧申请缺少原身份证号",
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(application)
        db.commit()

        detail = get_c_order_student_replacement_application_detail(db, application.id, operator)

        assert detail["sourceOrder"]["idCardNo"] == source_student.id_card_no
    finally:
        db.close()


def test_apply_student_replacement_inherits_order_fields_and_retargets_invoice_records(monkeypatch) -> None:
    """Verify replacement orders inherit source order fields and carry invoice associations."""
    db = _make_db()
    try:
        operator = _seed_user(db)
        monkeypatch.setattr("app.services.booking.trigger_auto_class_assignment_for_order", lambda *_args, **_kwargs: None)

        source_student = Student(
            student_no="STU202606300001",
            student_name="张三",
            phone="13800000000",
            id_card_no="510100199001010000",
            gender="1",
            student_status="ACTIVE",
            latest_order_id=1,
            order_count=1,
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(source_student)
        db.flush()
        source_order = COrder(
            order_no="CO202606300001",
            student_id=source_student.id,
            customer_name="张三",
            phone="13800000000",
            owner_id=operator.id,
            company_id=11,
            company_name_snapshot="成都锦辉公司",
            site_id=22,
            site_name_snapshot="高新成交站点",
            product_id=33,
            product_name="消防设施操作员精品班",
            amount=1280,
            paid_amount=1280,
            revenue_amount=1000,
            commission_base_amount=900,
            payment_status="PAID",
            status="PAID",
            deposit_enabled=True,
            deposit_amount=200,
            payment_business_subject_id=44,
            payment_business_subject_name="锦辉主体",
            payment_business_subject_snapshot={"name": "锦辉主体"},
            invoice_status="INVOICED",
            channel_id=55,
            source_owner_id=operator.id,
            student_material_snapshot={"studentName": "张三", "idCardNo": "510100199001010000", "sex": "1"},
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(source_order)
        db.flush()
        source_student.latest_order_id = source_order.id

        approval_request = FinanceInvoiceApprovalRequest(
            request_no="FIR202606300001",
            application_mode="SINGLE",
            source_type="C_ORDER",
            source_table="c_orders",
            source_id=source_order.id,
            source_no=source_order.order_no,
            order_id=source_order.id,
            student_id=source_student.id,
            customer_id=source_order.customer_id,
            invoice_title="张三",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            received_amount=1280,
            issued_amount=0,
            approving_amount=1280,
            available_amount=1280,
            requested_amount=1280,
            advance_invoice=False,
            advance_amount=0,
            approval_status="APPROVING",
            source_snapshot={"orderId": source_order.id, "orderNo": source_order.order_no, "studentName": "张三", "phone": "13800000000"},
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(approval_request)
        db.flush()
        approval_item = FinanceInvoiceApprovalRequestItem(
            request_id=approval_request.id,
            item_type="ORDER",
            source_table="c_orders",
            source_id=source_order.id,
            source_no=source_order.order_no,
            order_id=source_order.id,
            order_no=source_order.order_no,
            student_id=source_student.id,
            student_name_snapshot="张三",
            phone_snapshot="13800000000",
            product_id=source_order.product_id,
            product_name_snapshot=source_order.product_name,
            received_amount=1280,
            issued_amount=0,
            approving_amount=0,
            available_amount=1280,
            requested_amount=1280,
            source_snapshot={"orderId": source_order.id, "orderNo": source_order.order_no, "studentName": "张三", "phone": "13800000000"},
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        invoice_application = FinanceInvoiceApplication(
            application_no="FIA202606300001",
            request_id=approval_request.id,
            application_mode="SINGLE",
            source_type="C_ORDER",
            source_table="c_orders",
            source_id=source_order.id,
            source_no=source_order.order_no,
            order_id=source_order.id,
            student_id=source_student.id,
            invoice_title="张三",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=1280,
            issued_amount=1280,
            status="ISSUED",
            external_status="NOT_SUBMITTED",
            pdf_status="NOT_REQUESTED",
            red_flushed_amount=0,
            source_snapshot={"orderId": source_order.id, "orderNo": source_order.order_no, "studentName": "张三", "phone": "13800000000"},
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add_all([approval_item, invoice_application])
        db.flush()
        invoice_item = FinanceInvoiceApplicationItem(
            application_id=invoice_application.id,
            item_type="ORDER",
            source_table="c_orders",
            source_id=source_order.id,
            source_no=source_order.order_no,
            order_id=source_order.id,
            order_no=source_order.order_no,
            student_id=source_student.id,
            student_name_snapshot="张三",
            phone_snapshot="13800000000",
            product_id=source_order.product_id,
            product_name_snapshot=source_order.product_name,
            invoice_amount=1280,
            issued_amount=1280,
            red_flushed_amount=0,
            source_snapshot={"orderId": source_order.id, "orderNo": source_order.order_no, "studentName": "张三", "phone": "13800000000"},
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        performance = COrderPerformanceAttribution(
            attribution_no="PA202606300001",
            order_id=source_order.id,
            order_no=source_order.order_no,
            student_id=source_student.id,
            source_type="ORDER_DEAL",
            source_id=source_order.id,
            source_no=source_order.order_no,
            attribution_role="DEAL_OWNER",
            user_id=operator.id,
            product_id=source_order.product_id,
            product_name_snapshot=source_order.product_name,
            amount_base=1280,
            signed_amount=1280,
            status="ACTIVE",
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        application = COrderStudentReplacementApplication(
            application_no="SR202606300001",
            source_order_id=source_order.id,
            source_order_no=source_order.order_no,
            source_student_id=source_student.id,
            source_student_name_snapshot="张三",
            source_phone_snapshot="13800000000",
            target_student_name="李四",
            target_phone="13900000000",
            target_id_card_no="510100199201010000",
            target_gender="0",
            target_region="主城",
            target_is_employed=True,
            application_status="APPROVED",
            before_snapshot={"order": {"orderNo": source_order.order_no}},
            after_snapshot={"targetStudent": {"studentName": "李四"}},
            replacement_reason="学员换人",
            is_deleted=False,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add_all([invoice_item, performance, application])
        db.commit()

        apply_c_order_student_replacement(db, application, operator)
        db.commit()

        db.refresh(source_order)
        db.refresh(application)
        target_order = db.query(COrder).filter(COrder.id == application.target_order_id).one()
        target_student = db.query(Student).filter(Student.id == application.target_student_id).one()

        assert source_order.order_effect_status == "INVALID"
        assert application.application_status == "APPLIED"
        assert target_order.site_id == source_order.site_id
        assert target_order.site_name_snapshot == source_order.site_name_snapshot
        assert target_order.company_id == source_order.company_id
        assert target_order.company_name_snapshot == source_order.company_name_snapshot
        assert target_order.deposit_enabled is True
        assert float(target_order.deposit_amount) == 200
        assert target_order.payment_business_subject_id == source_order.payment_business_subject_id
        assert target_order.payment_business_subject_snapshot == source_order.payment_business_subject_snapshot
        assert target_order.channel_id == source_order.channel_id
        assert target_order.customer_name == "李四"
        assert target_order.student_id == target_student.id

        db.refresh(approval_request)
        db.refresh(approval_item)
        db.refresh(invoice_application)
        db.refresh(invoice_item)
        db.refresh(performance)
        assert approval_request.order_id == target_order.id
        assert approval_request.source_id == target_order.id
        assert approval_item.order_id == target_order.id
        assert approval_item.order_no == target_order.order_no
        assert approval_item.student_id == target_student.id
        assert approval_item.student_name_snapshot == "李四"
        assert invoice_application.order_id == target_order.id
        assert invoice_application.source_id == target_order.id
        assert invoice_item.order_id == target_order.id
        assert invoice_item.order_no == target_order.order_no
        assert invoice_item.student_id == target_student.id
        assert invoice_item.source_snapshot["orderId"] == target_order.id
        assert invoice_item.source_snapshot["studentName"] == "李四"
        assert performance.order_id == target_order.id
        assert performance.source_id == target_order.id
        assert performance.order_no == target_order.order_no
    finally:
        db.close()
