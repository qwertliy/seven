from datetime import datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import routes_public
from app.db.base import Base
from app.core.exceptions import AppError
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.models.product import CourseProduct, CourseProductFeeComponent
from app.services import public_orders


def test_latest_order_window_starts_at_yesterday_four() -> None:
    """Verify latest-order window starts from yesterday 04:00."""
    now = datetime(2026, 6, 6, 9, 30, 0)

    assert public_orders._window_start_for_latest_orders(now) == datetime(2026, 6, 5, 4, 0, 0)


def test_latest_order_serializer_uses_current_dimension_teacher_and_score_fields() -> None:
    """Verify serializer uses current legacy dimensions, head teacher and exam scores."""
    order = SimpleNamespace(
        id=29933,
        owner_id=90,
        legacy_student_num="202602-0024271",
        customer_name="订单姓名",
        phone="15000000000",
        legacy_class_id=None,
        legacy_payload={
            "user_status": 2,
        },
        exam_status=None,
        refunded_amount=0,
        refund_status=None,
        is_deleted=False,
        order_effect_status="VALID",
        created_at=datetime(2026, 2, 5, 13, 51, 1),
    )
    student = SimpleNamespace(
        student_name="陈平",
        phone="15215129175",
        id_card_no="510215198211070415",
        gender="1",
    )
    product = SimpleNamespace(product_code="LEGACY_CLASS_29")
    certificate = SimpleNamespace(id=1)
    work_type = SimpleNamespace(legacy_id=29)
    work_level = SimpleNamespace(legacy_id=30)
    work_direction = SimpleNamespace(legacy_id=27)
    teacher = None
    education_class = SimpleNamespace(head_teacher_name="班主任快照")
    class_teacher = SimpleNamespace(real_name="晏巾洁", username="teacher01", phone="17783155243")
    scores = [
        SimpleNamespace(
            id=1,
            subject_type="LEARN",
            pass_status="FAILED",
            round_no=1,
            payment_no=1,
            attempt_no=1,
            exam_time=datetime(2026, 2, 6, 9, 0, 0),
        ),
        SimpleNamespace(
            id=2,
            subject_type="LEARN",
            pass_status="PASSED",
            round_no=1,
            payment_no=1,
            attempt_no=2,
            exam_time=datetime(2026, 2, 8, 9, 0, 0),
        ),
        SimpleNamespace(
            id=3,
            subject_type="THEORY",
            pass_status="FAILED",
            round_no=1,
            payment_no=1,
            attempt_no=1,
            exam_time=datetime(2026, 2, 6, 10, 0, 0),
        ),
    ]

    payload = public_orders._serialize_latest_order(
        (
            order,
            student,
            product,
            certificate,
            work_type,
            work_level,
            work_direction,
            teacher,
            education_class,
            class_teacher,
        ),
        scores,
    )

    assert payload == {
        "id": 29933,
        "name": "陈平",
        "user_id": 90,
        "student_num": "202602-0024271",
        "phone_number": "15215129175",
        "identity_num": "510215198211070415",
        "user_status": 2,
        "sex": 1,
        "word_class_id": 29,
        "card_level_class_id": 30,
        "word_direction_class_id": 27,
        "class_class_id": 29,
        "learn_pass": 1,
        "theory_pass": 2,
        "is_pass_exam": 2,
        "is_refund": 2,
        "created_at": "2026-02-05 13:51:01",
        "teacherName": "晏巾洁",
        "teacherPhone": "17783155243",
    }


def test_public_latest_orders_token_accepts_bearer(monkeypatch) -> None:
    """Verify latest-order token can be supplied through Authorization bearer header."""
    monkeypatch.setattr(
        routes_public,
        "get_settings",
        lambda: SimpleNamespace(public_latest_orders_token="secret-token"),
    )

    routes_public._assert_latest_orders_token(None, "Bearer secret-token")


def test_public_latest_orders_token_rejects_invalid_token(monkeypatch) -> None:
    """Verify invalid latest-order tokens are rejected."""
    monkeypatch.setattr(
        routes_public,
        "get_settings",
        lambda: SimpleNamespace(public_latest_orders_token="secret-token"),
    )

    with pytest.raises(AppError) as exc:
        routes_public._assert_latest_orders_token("bad-token", None)

    assert exc.value.status_code == 403


def test_student_exam_score_serializer_uses_latest_subject_scores() -> None:
    """Verify student exam score serializer returns latest theory and practice results."""
    order = SimpleNamespace(
        phone="13800000000",
        customer_name="学员姓名",
        legacy_payload={},
        legacy_class_id=None,
        exam_status=None,
        refunded_amount=0,
        refund_status=None,
        is_deleted=False,
        order_effect_status="VALID",
        created_at=datetime(2026, 6, 11, 10, 0, 0),
    )
    student = SimpleNamespace(
        phone="13800000000",
        student_name="学员姓名",
        id_card_no="510215198211070415",
    )
    product = SimpleNamespace(product_code="TC000014", legacy_class_id=33)
    row = (
        order,
        student,
        product,
        SimpleNamespace(id=1),
        SimpleNamespace(legacy_id=29),
        SimpleNamespace(legacy_id=30),
        SimpleNamespace(legacy_id=27),
    )
    scores = [
        SimpleNamespace(id=1, subject_type="THEORY", score=78, pass_status="FAILED", round_no=1, payment_no=1, attempt_no=1, exam_time=datetime(2026, 6, 10, 9, 0, 0)),
        SimpleNamespace(id=2, subject_type="THEORY", score=88, pass_status="PASSED", round_no=1, payment_no=1, attempt_no=2, exam_time=datetime(2026, 6, 11, 9, 0, 0)),
        SimpleNamespace(id=3, subject_type="LEARN", score=90, pass_status="PASSED", round_no=1, payment_no=1, attempt_no=1, exam_time=datetime(2026, 6, 10, 14, 0, 0)),
    ]

    payload = public_orders._serialize_student_exam_score(row, scores, user_id=123)

    assert payload["classClassId"] == 33
    assert payload["isPass"] == 1
    assert payload["mark"] == 1
    assert payload["userId"] == 123
    assert payload["examInfo"] == '{"lastTheoryTime":"2026-06-11 09:00:00","lastTheoryScore":88,"isTheoryPass":1,"lastOperateTime":"2026-06-10 14:00:00","lastOperateScore":90,"isOperatePass":1}'


def test_student_exam_score_serializer_falls_back_to_dimension_id_when_legacy_missing() -> None:
    """Verify student exam score serializer uses dimension id when legacy id is missing."""
    order = SimpleNamespace(
        phone="13800000000",
        customer_name="学员姓名",
        legacy_payload={},
        legacy_class_id=33,
        exam_status=None,
        refunded_amount=0,
        refund_status=None,
        is_deleted=False,
        order_effect_status="VALID",
        created_at=datetime(2026, 6, 11, 10, 0, 0),
    )
    student = SimpleNamespace(
        phone="13800000000",
        student_name="学员姓名",
        id_card_no="510215198211070415",
    )
    product = SimpleNamespace(product_code="TC000014", legacy_class_id=33)
    row = (
        order,
        student,
        product,
        SimpleNamespace(id=1),
        SimpleNamespace(id=29, legacy_id=None),
        SimpleNamespace(id=30, legacy_id=None),
        SimpleNamespace(id=27, legacy_id=None),
    )

    payload = public_orders._serialize_student_exam_score(row, [], user_id=123)

    assert payload["wordClassId"] == 29
    assert payload["cardLevelClassId"] == 30
    assert payload["wordDirectionClassId"] == 27




def test_public_exam_scores_token_falls_back_to_latest_orders_token(monkeypatch) -> None:
    """Verify exam score token can reuse latest-order token when dedicated token is absent."""
    monkeypatch.setattr(
        routes_public,
        "get_settings",
        lambda: SimpleNamespace(
            public_latest_orders_token="shared-token",
            public_exam_scores_token=None,
            hanlian_academy_sync_token=None,
        ),
    )

    routes_public._assert_public_exam_scores_token("shared-token", None)


def test_hanlian_academy_sync_token_prefers_dedicated_token(monkeypatch) -> None:
    """Verify Hanlian sync uses the dedicated fixed token when configured."""
    monkeypatch.setattr(
        routes_public,
        "get_settings",
        lambda: SimpleNamespace(
            public_latest_orders_token="shared-token",
            public_exam_scores_token="exam-token",
            hanlian_academy_sync_token="fixed-token",
        ),
    )

    routes_public._assert_hanlian_academy_sync_token("fixed-token", None)


def test_hanlian_academy_sync_token_accepts_bearer_header(monkeypatch) -> None:
    """Verify Hanlian sync token can be supplied through Authorization bearer header."""
    monkeypatch.setattr(
        routes_public,
        "get_settings",
        lambda: SimpleNamespace(
            public_latest_orders_token="shared-token",
            public_exam_scores_token="exam-token",
            hanlian_academy_sync_token="fixed-token",
        ),
    )

    routes_public._assert_hanlian_academy_sync_token(None, "Bearer fixed-token")


def test_hanlian_product_class_sync_uses_legacy_mapping_ids() -> None:
    """Verify Hanlian product sync exposes legacy class and dimension IDs."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        work_type = WorkType(
            id=1,
            legacy_id=29,
            name="消防设施操作员",
            code="FIRE",
            work_type_category="FIRE_CONTROL",
            status="ACTIVE",
            is_deleted=False,
        )
        work_level = WorkLevel(id=2, legacy_id=30, work_type_id=1, name="中级", status="ACTIVE", is_deleted=False)
        work_direction = WorkDirection(
            id=3,
            legacy_id=27,
            work_type_id=1,
            work_level_id=2,
            name="监控",
            status="ACTIVE",
            is_deleted=False,
        )
        certificate = Certificate(
            id=4,
            certificate_name="消防设施操作员中级监控",
            certificate_code="CERT-FIRE-001",
            work_type_id=1,
            work_level_id=2,
            work_direction_id=3,
            status="ACTIVE",
            is_deleted=False,
        )
        product = CourseProduct(
            id=5,
            product_code="TC000005",
            product_name="消防设施操作员中级监控-基础班",
            certificate_id=4,
            product_type="STANDARD_CLASS",
            class_rule_id=8,
            legacy_class_id=29,
            sales_channel="TO_C",
            sale_price=1950,
            original_price=2500,
            is_agreement_price=False,
            status="ON_SHELF",
            is_deleted=False,
        )
        appraisal_fee = CourseProductFeeComponent(
            id=6,
            product_id=5,
            component_code="FEE000001",
            component_name="鉴定费",
            component_type="APPRAISAL_FEE",
            amount=300,
            pricing_mode="MANUAL",
            revenue_included=True,
            commission_included=False,
            refundable=True,
            payable_required=True,
            payable_type="APPRAISAL_FEE",
            payout_limit=1,
            status="ACTIVE",
            is_deleted=False,
        )
        db.add_all([work_type, work_level, work_direction, certificate, product, appraisal_fee])
        db.commit()

        payload = public_orders.get_hanlian_product_class_sync_data(db)

        assert payload["word_class"][0]["id"] == 29
        assert payload["word_class"][0]["type"] == "FIRE_CONTROL"
        assert payload["card_level_class_data"][0]["id"] == 30
        assert payload["card_level_class_data"][0]["word_class_id"] == 29
        assert payload["word_direction_class_data"][0]["id"] == 27
        assert payload["word_direction_class_data"][0]["card_level_class_id"] == 30
        assert payload["class_class_data"] == [
            {
                "id": 29,
                "name": "消防设施操作员中级监控-基础班",
                "status": 1,
                "status_text": "上架",
                "word_class_id": 29,
                "card_level_class_id": 30,
                "word_direction_class_id": 27,
                "money": 1950,
                "class_rule_id": 8,
                "appraisalMoney": 300,
                "new_system_product_id": 5,
                "product_code": "TC000005",
            }
        ]
    finally:
        db.close()


def test_hanlian_product_class_sync_falls_back_to_system_id_when_legacy_missing() -> None:
    """Verify Hanlian product sync falls back to product ID when legacy class ID is missing."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        work_type = WorkType(id=1, legacy_id=29, name="消防设施操作员", code="FIRE", status="ACTIVE", is_deleted=False)
        work_level = WorkLevel(id=2, legacy_id=30, work_type_id=1, name="中级", status="ACTIVE", is_deleted=False)
        work_direction = WorkDirection(
            id=3,
            legacy_id=27,
            work_type_id=1,
            work_level_id=2,
            name="监控",
            status="ACTIVE",
            is_deleted=False,
        )
        certificate = Certificate(
            id=4,
            certificate_name="消防设施操作员中级监控",
            certificate_code="CERT-FIRE-001",
            work_type_id=1,
            work_level_id=2,
            work_direction_id=3,
            status="ACTIVE",
            is_deleted=False,
        )
        product = CourseProduct(
            id=5,
            product_code="TC000005",
            product_name="消防设施操作员中级监控-基础班",
            certificate_id=4,
            product_type="STANDARD_CLASS",
            class_rule_id=8,
            legacy_class_id=None,
            sales_channel="TO_C",
            sale_price=1950,
            original_price=2500,
            is_agreement_price=False,
            status="ON_SHELF",
            is_deleted=False,
        )
        db.add_all([work_type, work_level, work_direction, certificate, product])
        db.commit()

        payload = public_orders.get_hanlian_product_class_sync_data(db)

        assert payload["class_class_data"] == [
            {
                "id": 5,
                "name": "消防设施操作员中级监控-基础班",
                "status": 1,
                "status_text": "上架",
                "word_class_id": 29,
                "card_level_class_id": 30,
                "word_direction_class_id": 27,
                "money": 1950,
                "class_rule_id": 8,
                "appraisalMoney": 0,
                "new_system_product_id": 5,
                "product_code": "TC000005",
            }
        ]
    finally:
        db.close()
