from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.db.base import Base
from app.models.auth import UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.booking import EducationClass, EducationClassStudent, EducationSchedule, EducationScheduleStudent
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.models.business import COrder, Student
from app.services.booking import get_teaching_plan_detail, list_teaching_plan_eligible_students
from app.services.booking import list_teaching_plans


def _db_session():
    """Create an isolated in-memory database session for teaching plan tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def test_teaching_plan_detail_students_include_product_name_and_class() -> None:
    """Verify teaching plan detail exposes student product name and assigned class."""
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
        class_item = EducationClass(
            id=1,
            class_name="测试分班班级",
            class_no="EDUCLASS0001",
            head_teacher_id=1,
            head_teacher_name="教务老师",
            status="ACTIVE",
            is_deleted=False,
        )
        class_student = EducationClassStudent(
            id=1,
            class_id=class_item.id,
            student_id=student.id,
            order_id=order.id,
            product_name_snapshot=order.product_name,
            student_name_snapshot=student.student_name,
            phone_snapshot=student.phone,
            joined_at=datetime(2026, 7, 1, 9, 0, 0),
            status="ACTIVE",
            is_deleted=False,
        )
        db.add_all([student, order, schedule, schedule_student, class_item, class_student])
        db.commit()

        detail = get_teaching_plan_detail(db, schedule.id)

        assert detail["students"][0]["productName"] == "测试报名产品"
        assert detail["students"][0]["classId"] == class_item.id
        assert detail["students"][0]["className"] == "测试分班班级"
        assert detail["students"][0]["idCardNo"] == student.id_card_no
    finally:
        db.close()


def test_teaching_plan_list_uses_multiple_teacher_names_and_filters_them() -> None:
    """Verify teaching plan list displays and searches all schedule teacher names."""
    db = _db_session()
    try:
        schedule = EducationSchedule(
            id=1,
            course_name="多讲师课程",
            certificate_short_name="证书A",
            course_type="OFFLINE",
            teacher_id=1,
            teacher_name="旧主讲师",
            teacher_ids=[1, 2],
            teacher_names=["张老师", "李老师"],
            site_id=1,
            start_time=datetime(2026, 7, 10, 9, 0, 0),
            end_time=datetime(2026, 7, 10, 12, 0, 0),
            status="CONFIRMED",
            is_deleted=False,
        )
        db.add(schedule)
        db.commit()

        rows, total = list_teaching_plans(db, teacher_name="李老师", page=1, page_size=10)

        assert total == 1
        assert rows[0]["teacherName"] == "张老师、李老师"
        assert rows[0]["teacherNames"] == ["张老师", "李老师"]
    finally:
        db.close()


def test_teaching_plan_eligible_students_include_any_student_with_unpassed_order() -> None:
    """Verify teaching plan pulling is based on unpassed purchased orders, not certificate name text."""
    db = _db_session()
    try:
        role = UnifiedRole(id=1, code="SUPER_ADMIN", name="超级管理员", data_scope="ALL", status="ACTIVE", is_deleted=False)
        user = UnifiedUser(id=1, username="admin", password_hash="hashed", real_name="管理员", status="ACTIVE", is_deleted=False)
        db.add_all([role, user, UnifiedUserRole(user_id=user.id, role_id=role.id)])

        work_type = WorkType(id=1, name="消防设施操作员", code="XFSS", status="ACTIVE", is_deleted=False)
        level = WorkLevel(id=1, work_type_id=work_type.id, name="中级", code="MID", status="ACTIVE", is_deleted=False)
        monitor = WorkDirection(id=1, work_type_id=work_type.id, work_level_id=level.id, name="监控", short_name="监控", status="ACTIVE", is_deleted=False)
        maintenance = WorkDirection(id=2, work_type_id=work_type.id, work_level_id=level.id, name="维保", short_name="维保", status="ACTIVE", is_deleted=False)
        monitor_certificate = Certificate(
            id=1,
            certificate_name="中级监控",
            certificate_short_name="中级监控",
            certificate_code="CERT_MONITOR",
            work_type_id=work_type.id,
            work_level_id=level.id,
            work_direction_id=monitor.id,
            status="ACTIVE",
            is_deleted=False,
        )
        maintenance_certificate = Certificate(
            id=2,
            certificate_name="中级维保",
            certificate_short_name="中级维保",
            certificate_code="CERT_MAINTENANCE",
            work_type_id=work_type.id,
            work_level_id=level.id,
            work_direction_id=maintenance.id,
            status="ACTIVE",
            is_deleted=False,
        )
        student = Student(
            id=1,
            student_no="STU0001",
            student_name="张三",
            phone="13800000000",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
            owner_id=user.id,
        )
        passed_only_student = Student(
            id=2,
            student_no="STU0002",
            student_name="李四",
            phone="13900000000",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
            owner_id=user.id,
        )
        passed_monitor_order = COrder(
            id=1,
            order_no="CO_MONITOR",
            student_id=student.id,
            owner_id=user.id,
            customer_name=student.student_name,
            phone=student.phone,
            product_name="中级监控班",
            certificate_id=monitor_certificate.id,
            certificate_name=monitor_certificate.certificate_name,
            amount=1000,
            paid_amount=1000,
            payment_status="PAID",
            status="PAID",
            order_effect_status="VALID",
            exam_status="PASSED",
            is_deleted=False,
        )
        active_maintenance_order = COrder(
            id=2,
            order_no="CO_MAINTENANCE",
            student_id=student.id,
            owner_id=user.id,
            customer_name=student.student_name,
            phone=student.phone,
            product_name="中级维保班",
            certificate_id=maintenance_certificate.id,
            certificate_name=maintenance_certificate.certificate_name,
            amount=1000,
            paid_amount=1000,
            payment_status="PAID",
            status="PAID",
            order_effect_status="VALID",
            exam_status=None,
            is_deleted=False,
        )
        passed_only_order = COrder(
            id=3,
            order_no="CO_PASSED_ONLY",
            student_id=passed_only_student.id,
            owner_id=user.id,
            customer_name=passed_only_student.student_name,
            phone=passed_only_student.phone,
            product_name="中级维保班",
            certificate_id=maintenance_certificate.id,
            certificate_name=maintenance_certificate.certificate_name,
            amount=1000,
            paid_amount=1000,
            payment_status="PAID",
            status="PAID",
            order_effect_status="VALID",
            exam_status="PASSED",
            is_deleted=False,
        )
        schedule = EducationSchedule(
            id=1,
            course_name="不匹配任何证书名称的课程",
            certificate_short_name="不匹配工种",
            course_type="OFFLINE",
            site_id=1,
            start_time=datetime(2026, 7, 13, 9, 0, 0),
            end_time=datetime(2026, 7, 13, 12, 0, 0),
            status="CONFIRMED",
            is_deleted=False,
        )
        db.add_all(
            [
                work_type,
                level,
                monitor,
                maintenance,
                monitor_certificate,
                maintenance_certificate,
                student,
                passed_only_student,
                passed_monitor_order,
                active_maintenance_order,
                passed_only_order,
                schedule,
            ]
        )
        db.commit()

        rows, total = list_teaching_plan_eligible_students(db, schedule.id, user)

        assert total == 1
        assert rows[0]["id"] == student.id
    finally:
        db.close()


def test_teaching_plan_eligible_students_do_not_search_by_student_number() -> None:
    """Verify teaching-plan pull search excludes student number matching."""
    db = _db_session()
    try:
        role = UnifiedRole(id=1, code="SUPER_ADMIN", name="超级管理员", data_scope="ALL", status="ACTIVE", is_deleted=False)
        user = UnifiedUser(id=1, username="admin", password_hash="hashed", real_name="管理员", status="ACTIVE", is_deleted=False)
        student = Student(
            id=1,
            student_no="STU-ONLY-SEARCH",
            student_name="张三",
            phone="13800000000",
            id_card_no="110101199001010011",
            student_status="ACTIVE",
            owner_id=user.id,
            is_deleted=False,
        )
        order = COrder(
            id=1,
            order_no="CO0001",
            student_id=student.id,
            owner_id=user.id,
            customer_name=student.student_name,
            phone=student.phone,
            product_name="测试产品",
            amount=1000,
            paid_amount=1000,
            payment_status="PAID",
            status="PAID",
            order_effect_status="VALID",
            exam_status=None,
            is_deleted=False,
        )
        schedule = EducationSchedule(
            id=1,
            course_name="测试课程",
            certificate_short_name="测试证书",
            course_type="OFFLINE",
            site_id=1,
            start_time=datetime(2026, 7, 15, 9, 0, 0),
            end_time=datetime(2026, 7, 15, 12, 0, 0),
            status="CONFIRMED",
            is_deleted=False,
        )
        db.add_all([role, user, UnifiedUserRole(user_id=user.id, role_id=role.id), student, order, schedule])
        db.commit()

        rows, total = list_teaching_plan_eligible_students(db, schedule.id, user, keyword="STU-ONLY-SEARCH")

        assert total == 0
        assert rows == []
    finally:
        db.close()


def test_teaching_plan_eligible_students_include_assigned_class_and_head_teacher() -> None:
    """Verify teaching-plan pull candidates expose their assigned class and head teacher."""
    db = _db_session()
    try:
        role = UnifiedRole(id=1, code="SUPER_ADMIN", name="超级管理员", data_scope="ALL", status="ACTIVE", is_deleted=False)
        user = UnifiedUser(id=1, username="admin", password_hash="hashed", real_name="管理员", status="ACTIVE", is_deleted=False)
        head_teacher = UnifiedUser(id=2, username="teacher", password_hash="hashed", real_name="班主任A", status="ACTIVE", is_deleted=False)
        student = Student(id=1, student_no="STU0001", student_name="张三", phone="13800000000", student_status="ACTIVE", owner_id=user.id, is_deleted=False)
        class_item = EducationClass(
            id=1,
            class_name="消防一班",
            class_no="CLS0001",
            head_teacher_id=head_teacher.id,
            head_teacher_name=head_teacher.real_name,
            status="ACTIVE",
            is_deleted=False,
        )
        order = COrder(
            id=1,
            order_no="CO0001",
            student_id=student.id,
            owner_id=user.id,
            teacher_id=head_teacher.id,
            teaching_class_id=class_item.id,
            customer_name=student.student_name,
            phone=student.phone,
            product_name="测试产品",
            amount=1000,
            paid_amount=1000,
            payment_status="PAID",
            status="PAID",
            order_effect_status="VALID",
            exam_status=None,
            is_deleted=False,
        )
        schedule = EducationSchedule(
            id=1,
            course_name="测试课程",
            certificate_short_name="测试证书",
            course_type="OFFLINE",
            site_id=1,
            start_time=datetime(2026, 7, 15, 9, 0, 0),
            end_time=datetime(2026, 7, 15, 12, 0, 0),
            status="CONFIRMED",
            is_deleted=False,
        )
        db.add_all([role, user, head_teacher, UnifiedUserRole(user_id=user.id, role_id=role.id), student, class_item, order, schedule])
        db.commit()

        rows, total = list_teaching_plan_eligible_students(db, schedule.id, user)

        assert total == 1
        assert rows[0]["className"] == "消防一班"
        assert rows[0]["academicTeacherName"] == "班主任A"
    finally:
        db.close()


def test_teaching_plan_eligible_students_include_approved_free_service_and_service_first_orders() -> None:
    """Verify teaching plan pulling allows approved free service and service-first effective orders."""
    db = _db_session()
    try:
        role = UnifiedRole(id=1, code="SUPER_ADMIN", name="超级管理员", data_scope="ALL", status="ACTIVE", is_deleted=False)
        user = UnifiedUser(id=1, username="admin", password_hash="hashed", real_name="管理员", status="ACTIVE", is_deleted=False)
        db.add_all([role, user, UnifiedUserRole(user_id=user.id, role_id=role.id)])

        work_type = WorkType(id=1, name="消防设施操作员", code="XFSS", status="ACTIVE", is_deleted=False)
        level = WorkLevel(id=1, work_type_id=work_type.id, name="中级", code="MID", status="ACTIVE", is_deleted=False)
        direction = WorkDirection(id=1, work_type_id=work_type.id, work_level_id=level.id, name="监控", short_name="监控", status="ACTIVE", is_deleted=False)
        certificate = Certificate(
            id=1,
            certificate_name="中级监控",
            certificate_short_name="中级监控",
            certificate_code="CERT_MONITOR",
            work_type_id=work_type.id,
            work_level_id=level.id,
            work_direction_id=direction.id,
            status="ACTIVE",
            is_deleted=False,
        )
        free_service_student = Student(
            id=1,
            student_no="STU0001",
            student_name="免费服务学员",
            phone="13800000000",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
            owner_id=user.id,
        )
        service_first_student = Student(
            id=2,
            student_no="STU0002",
            student_name="先服务后收费学员",
            phone="13900000000",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
            owner_id=user.id,
        )
        free_service_order = COrder(
            id=1,
            order_no="CO_FREE",
            student_id=free_service_student.id,
            owner_id=user.id,
            customer_name=free_service_student.student_name,
            phone=free_service_student.phone,
            product_name="免费服务班",
            certificate_id=certificate.id,
            certificate_name=certificate.certificate_name,
            amount=0,
            paid_amount=0,
            payment_status="FREE_SERVICE",
            status="FREE_SERVICE",
            order_effect_status="VALID",
            free_service_approval_status="APPROVED",
            is_deleted=False,
        )
        service_first_order = COrder(
            id=2,
            order_no="CO_SERVICE_FIRST",
            student_id=service_first_student.id,
            owner_id=user.id,
            customer_name=service_first_student.student_name,
            phone=service_first_student.phone,
            product_name="先服务后收费班",
            certificate_id=certificate.id,
            certificate_name=certificate.certificate_name,
            amount=1000,
            paid_amount=0,
            payment_status="UNPAID",
            status="EFFECTIVE_PENDING_PAYMENT",
            service_first=True,
            service_first_approval_status="APPROVED",
            service_first_approved_at=datetime(2026, 7, 12, 9, 0, 0),
            order_effect_status="VALID",
            is_deleted=False,
        )
        schedule = EducationSchedule(
            id=1,
            course_name="允许拉取的课程",
            certificate_short_name="中级监控",
            course_type="OFFLINE",
            site_id=1,
            start_time=datetime(2026, 7, 13, 9, 0, 0),
            end_time=datetime(2026, 7, 13, 12, 0, 0),
            status="CONFIRMED",
            is_deleted=False,
        )
        db.add_all([work_type, level, direction, certificate, free_service_student, service_first_student, free_service_order, service_first_order, schedule])
        db.commit()

        rows, total = list_teaching_plan_eligible_students(db, schedule.id, user)

        assert total == 2
        assert {row["id"] for row in rows} == {free_service_student.id, service_first_student.id}
    finally:
        db.close()


def test_teaching_plan_eligible_students_exclude_unapproved_free_service_and_service_first_orders() -> None:
    """Verify teaching plan pulling excludes unapproved free service and service-first orders."""
    db = _db_session()
    try:
        role = UnifiedRole(id=1, code="SUPER_ADMIN", name="超级管理员", data_scope="ALL", status="ACTIVE", is_deleted=False)
        user = UnifiedUser(id=1, username="admin", password_hash="hashed", real_name="管理员", status="ACTIVE", is_deleted=False)
        db.add_all([role, user, UnifiedUserRole(user_id=user.id, role_id=role.id)])

        student_a = Student(
            id=1,
            student_no="STU0001",
            student_name="未批免费服务学员",
            phone="13800000000",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
            owner_id=user.id,
        )
        student_b = Student(
            id=2,
            student_no="STU0002",
            student_name="未批先服务后收费学员",
            phone="13900000000",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
            owner_id=user.id,
        )
        free_service_order = COrder(
            id=1,
            order_no="CO_FREE_PENDING",
            student_id=student_a.id,
            owner_id=user.id,
            customer_name=student_a.student_name,
            phone=student_a.phone,
            product_name="免费服务班",
            amount=0,
            paid_amount=0,
            payment_status="FREE_SERVICE",
            status="FREE_SERVICE",
            order_effect_status="VALID",
            free_service_approval_status="PENDING_APPROVAL",
            is_deleted=False,
        )
        service_first_order = COrder(
            id=2,
            order_no="CO_SERVICE_FIRST_PENDING",
            student_id=student_b.id,
            owner_id=user.id,
            customer_name=student_b.student_name,
            phone=student_b.phone,
            product_name="先服务后收费班",
            amount=1000,
            paid_amount=0,
            payment_status="UNPAID",
            status="EFFECTIVE_PENDING_PAYMENT",
            service_first=True,
            service_first_approval_status="PENDING_APPROVAL",
            order_effect_status="VALID",
            is_deleted=False,
        )
        schedule = EducationSchedule(
            id=1,
            course_name="未审批不可拉取课程",
            certificate_short_name="中级监控",
            course_type="OFFLINE",
            site_id=1,
            start_time=datetime(2026, 7, 13, 9, 0, 0),
            end_time=datetime(2026, 7, 13, 12, 0, 0),
            status="CONFIRMED",
            is_deleted=False,
        )
        db.add_all([student_a, student_b, free_service_order, service_first_order, schedule])
        db.commit()

        rows, total = list_teaching_plan_eligible_students(db, schedule.id, user)

        assert total == 0
        assert rows == []
    finally:
        db.close()
