from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.db.base import Base
from app.models.auth import UnifiedUser
from app.models.business import COrder, Student
from app.services.students import _file_asset_payload, get_student_detail, list_students


def test_file_asset_payload_drops_blob_preview_urls() -> None:
    """Verify persisted student file assets never store browser object URLs."""
    payload = _file_asset_payload(
        {
            "name": "身份证正面.png",
            "key": "education/id-card/front.png",
            "url": "blob:http://localhost:5173/local-only",
            "previewUrl": "blob:http://localhost:5173/preview-only",
            "visibility": "PRIVATE",
        }
    )

    assert payload == {
        "name": "身份证正面.png",
        "key": "education/id-card/front.png",
        "visibility": "PRIVATE",
    }


def _db_session():
    """Create an isolated in-memory database session for student tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def test_teacher_related_order_can_view_student_detail() -> None:
    """Verify a class teacher can open details for students from related orders."""
    db = _db_session()
    try:
        owner = UnifiedUser(
            id=1,
            username="owner",
            password_hash="hashed",
            real_name="负责人",
            status="ACTIVE",
            token_version=0,
            is_deleted=False,
        )
        teacher = UnifiedUser(
            id=2,
            username="teacher",
            password_hash="hashed",
            real_name="朱莹盈",
            status="ACTIVE",
            token_version=0,
            is_deleted=False,
        )
        student = Student(
            id=1,
            student_no="STU202606150001",
            student_name="测试学员",
            phone="13800000001",
            id_card_no="110101199001010011",
            gender="1",
            student_status="ACTIVE",
            owner_id=owner.id,
            source_owner_id=owner.id,
            recruiter_id=owner.id,
            is_deleted=False,
            created_by=owner.id,
            updated_by=owner.id,
        )
        order = COrder(
            id=1,
            order_no="CO202606150001",
            student_id=student.id,
            owner_id=owner.id,
            customer_name=student.student_name,
            phone=student.phone,
            product_name="测试产品",
            amount=1000,
            paid_amount=1000,
            payment_status="PAID",
            status="PAID",
            order_effect_status="VALID",
            source_owner_id=owner.id,
            recruiter_id=owner.id,
            teacher_id=teacher.id,
            is_deleted=False,
            created_by=owner.id,
            updated_by=owner.id,
        )
        unbound_order = COrder(
            id=2,
            order_no="CO202606150002",
            student_id=None,
            owner_id=owner.id,
            customer_name=student.student_name,
            phone=student.phone,
            product_name="未支付测试产品",
            amount=2000,
            paid_amount=0,
            payment_status="UNPAID",
            status="PENDING_PAY",
            order_effect_status="VALID",
            source_owner_id=owner.id,
            recruiter_id=owner.id,
            is_deleted=False,
            created_by=owner.id,
            updated_by=owner.id,
        )
        student.latest_order_id = order.id
        db.add_all([owner, teacher, student, order, unbound_order])
        db.commit()

        items, total, _stats = list_students(db, teacher, page=1, page_size=10)
        teacher_items, teacher_total, _ = list_students(db, teacher, teacher_id=teacher.id, page=1, page_size=10)
        other_teacher_items, other_teacher_total, _ = list_students(db, teacher, teacher_id=999, page=1, page_size=10)
        detail = get_student_detail(db, teacher, student.id)

        assert total == 1
        assert [item["id"] for item in items] == [student.id]
        assert teacher_total == 1
        assert [item["id"] for item in teacher_items] == [student.id]
        assert other_teacher_total == 0
        assert other_teacher_items == []
        assert detail["id"] == student.id
        assert {item["orderNo"] for item in detail["orders"]} == {"CO202606150001", "CO202606150002"}
    finally:
        db.close()
