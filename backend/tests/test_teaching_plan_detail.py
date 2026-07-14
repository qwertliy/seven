from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.db.base import Base
from app.models.booking import EducationSchedule, EducationScheduleStudent
from app.models.business import COrder, Student
from app.services.booking import get_teaching_plan_detail


def _db_session():
    """Create an isolated in-memory database session for teaching plan tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def test_teaching_plan_detail_students_include_product_name() -> None:
    """Verify teaching plan detail exposes student product name for filtering."""
    db = _db_session()
    try:
        student = Student(
            id=1,
            student_no="STU0001",
            student_name="张三",
            phone="13800000000",
            id_card_no="110101199001010011",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
        )
        order = COrder(
            id=1,
            order_no="CO0001",
            student_id=student.id,
            owner_id=1,
            customer_name=student.student_name,
            phone=student.phone,
            product_name="测试报名产品",
            amount=1000,
            paid_amount=1000,
            payment_status="PAID",
            status="PAID",
            order_effect_status="VALID",
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
        schedule = EducationSchedule(
            id=1,
            course_name="教学计划A",
            certificate_short_name="证书A",
            course_type="OFFLINE",
            site_id=1,
            start_time=datetime(2026, 7, 10, 9, 0, 0),
            end_time=datetime(2026, 7, 10, 12, 0, 0),
            status="CONFIRMED",
            is_deleted=False,
        )
        schedule_student = EducationScheduleStudent(
            id=1,
            schedule_id=schedule.id,
            student_id=student.id,
            student_name=student.student_name,
            phone=student.phone,
            student_no=student.student_no,
            attendance_status="ATTENDED",
            is_deleted=False,
        )
        db.add_all([student, order, schedule, schedule_student])
        db.commit()

        detail = get_teaching_plan_detail(db, schedule.id)

        assert detail["students"][0]["productName"] == "测试报名产品"
    finally:
        db.close()
