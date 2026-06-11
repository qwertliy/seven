from datetime import datetime
from types import SimpleNamespace

import pytest

from app.api import routes_public
from app.core.exceptions import AppError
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


def test_public_exam_scores_token_falls_back_to_latest_orders_token(monkeypatch) -> None:
    """Verify exam score token can reuse latest-order token when dedicated token is absent."""
    monkeypatch.setattr(
        routes_public,
        "get_settings",
        lambda: SimpleNamespace(public_latest_orders_token="shared-token", public_exam_scores_token=None),
    )

    routes_public._assert_public_exam_scores_token("shared-token", None)
