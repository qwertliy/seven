from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.exceptions import AppError
from app.api import deps
from app.db.base import Base
from app.models.auth import DataPermissionRule, UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.booking import EducationClass, EducationClassAssignmentRecord
from app.models.business import COrder, Student
from app.services import booking


def _db_session():
    """Create an isolated in-memory database session for education class tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


@pytest.mark.parametrize(
    ("assignment_scope", "permission_code"),
    [
        ("PENDING", "education:class-assignment:pending:view"),
        ("PENDING_CONFIRM", "education:class-assignment:pending-confirm:view"),
        ("ASSIGNED", "education:class-assignment:assigned:view"),
    ],
)
def test_class_assignment_scope_maps_to_its_view_permission(assignment_scope: str, permission_code: str) -> None:
    """Verify each class-assignment view has an independent backend permission."""
    assert deps.class_assignment_view_permission(assignment_scope) == permission_code


def test_class_assignment_scope_rejects_unscoped_list_access() -> None:
    """Verify class-assignment records cannot be read without selecting an authorized view."""
    with pytest.raises(AppError) as exc_info:
        deps.class_assignment_view_permission(None)

    assert exc_info.value.status_code == 400


def test_class_assignment_stats_excludes_unauthorized_view_counters() -> None:
    """Verify statistics do not disclose records from unavailable class-assignment views."""
    base = MagicMock()
    base.filter.return_value = base
    base.count.return_value = 4
    db = MagicMock()
    db.query.return_value = base

    stats = booking.get_class_assignment_stats(db, accessible_scopes={"PENDING_CONFIRM"})

    assert stats == {
        "pendingCount": 0,
        "pendingConfirmCount": 4,
        "autoAssignedCount": 0,
        "manualAssignedCount": 0,
        "todayHeadTeacherAssignedCount": 0,
        "totalCount": 4,
    }


def test_class_assignment_records_apply_self_scope_to_related_user_fields() -> None:
    """Verify SELF scope matches assignment responsibility or creator fields only."""
    db = _db_session()
    try:
        role = UnifiedRole(id=1, code="EDU", name="教务", data_scope="SELF", status="ACTIVE", is_deleted=False)
        user = UnifiedUser(id=10, username="teacher", password_hash="hashed", real_name="本人", status="ACTIVE", token_version=0, is_deleted=False)
        db.add_all([role, user, UnifiedUserRole(user_id=10, role_id=1)])
        db.add_all(
            [
                EducationClassAssignmentRecord(order_id=1, order_no="SELF_HEAD", status="PENDING_CONFIRM", head_teacher_id=10, created_by=99, source="MANUAL_ASSIGN", is_deleted=False),
                EducationClassAssignmentRecord(order_id=2, order_no="SELF_CREATED", status="FAILED", head_teacher_id=None, created_by=10, source="ORDER_EFFECTIVE", is_deleted=False),
                EducationClassAssignmentRecord(order_id=3, order_no="OTHER", status="PENDING_CONFIRM", head_teacher_id=99, created_by=99, source="MANUAL_ASSIGN", is_deleted=False),
            ]
        )
        db.commit()

        pending_confirm_rows, _ = booking.list_class_assignment_records(db, assignment_scope="PENDING_CONFIRM", current_user=user)
        pending_rows, _ = booking.list_class_assignment_records(db, assignment_scope="PENDING", current_user=user)

        assert [row.order_no for row in pending_confirm_rows] == ["SELF_HEAD"]
        assert [row.order_no for row in pending_rows] == ["SELF_CREATED"]
    finally:
        db.close()


def test_auto_class_lookup_is_limited_to_selected_head_teacher() -> None:
    """Verify auto assignment only reuses classes owned by the selected head teacher."""
    student_count_query = MagicMock()
    student_count_subquery = MagicMock()
    student_count_query.filter.return_value = student_count_query
    student_count_query.group_by.return_value = student_count_query
    student_count_query.subquery.return_value = student_count_subquery

    class_query = MagicMock()
    target_class = SimpleNamespace(id=1)
    class_query.outerjoin.return_value = class_query
    class_query.filter.return_value = class_query
    class_query.order_by.return_value = class_query
    class_query.first.return_value = target_class

    db = MagicMock()
    db.query.side_effect = [student_count_query, class_query]

    order = SimpleNamespace(product_id=10, certificate_id=20)
    rule = SimpleNamespace(id=30, certificate_id=20, default_capacity=3)
    teacher = SimpleNamespace(teacher_id=40, teacher_name_snapshot="X")

    result, created = booking._find_or_create_auto_class(
        db,
        order,
        rule,
        teacher,
        operator_id=1,
    )

    assert result is target_class
    assert created is False
    filter_conditions = class_query.filter.call_args.args
    assert any(str(condition).startswith(str(EducationClass.head_teacher_id == 40)) for condition in filter_conditions)


def test_class_assignment_stats_counts_statuses() -> None:
    """Verify automatic class assignment stats map statuses into the new counters."""
    base = MagicMock()
    base.filter.side_effect = [base, base, base, base, base, base]
    base.count.side_effect = [3, 1, 5, 2, 0]

    db = MagicMock()
    db.query.return_value = base

    stats = booking.get_class_assignment_stats(db)

    assert stats == {
        "pendingCount": 3,
        "pendingConfirmCount": 1,
        "autoAssignedCount": 5,
        "manualAssignedCount": 2,
        "todayHeadTeacherAssignedCount": 0,
        "totalCount": 11,
    }


def test_class_assignment_stats_counts_today_head_teacher_assigned_students() -> None:
    """Verify class assignment stats count today's records assigned to head teachers."""
    db = _db_session()
    try:
        today = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
        yesterday = today - timedelta(days=1)
        db.add_all(
            [
                EducationClassAssignmentRecord(
                    order_id=1,
                    student_id=1,
                    order_no="QDPEL000001",
                    head_teacher_id=11,
                    head_teacher_name_snapshot="班主任A",
                    status="SUCCESS",
                    retry_count=0,
                    handled_at=today,
                    source="ORDER_EFFECTIVE",
                    is_deleted=False,
                ),
                EducationClassAssignmentRecord(
                    order_id=2,
                    student_id=2,
                    order_no="QDPEL000002",
                    head_teacher_id=12,
                    head_teacher_name_snapshot="班主任B",
                    status="IGNORED",
                    retry_count=0,
                    handled_at=today,
                    source="MANUAL_ASSIGN",
                    is_deleted=False,
                ),
                EducationClassAssignmentRecord(
                    order_id=3,
                    student_id=3,
                    order_no="QDPEL000003",
                    head_teacher_id=13,
                    head_teacher_name_snapshot="班主任C",
                    status="SUCCESS",
                    retry_count=0,
                    handled_at=yesterday,
                    source="ORDER_EFFECTIVE",
                    is_deleted=False,
                ),
                EducationClassAssignmentRecord(
                    order_id=4,
                    student_id=4,
                    order_no="QDPEL000004",
                    head_teacher_id=None,
                    status="SUCCESS",
                    retry_count=0,
                    handled_at=today,
                    source="ORDER_EFFECTIVE",
                    is_deleted=False,
                ),
            ]
        )
        db.commit()

        stats = booking.get_class_assignment_stats(db)

        assert stats["todayHeadTeacherAssignedCount"] == 2
    finally:
        db.close()


def test_list_assigned_class_assignments_filters_head_teacher_and_handled_time() -> None:
    """Verify assigned class assignment records can be filtered by head teacher and handled time."""
    db = _db_session()
    try:
        in_range = EducationClassAssignmentRecord(
            order_id=1,
            order_no="QDPEL000001",
            head_teacher_id=11,
            head_teacher_name_snapshot="班主任A",
            status="SUCCESS",
            retry_count=0,
            handled_at=datetime(2026, 7, 13, 10, 0, 0),
            source="ORDER_EFFECTIVE",
            is_deleted=False,
        )
        wrong_teacher = EducationClassAssignmentRecord(
            order_id=2,
            order_no="QDPEL000002",
            head_teacher_id=12,
            head_teacher_name_snapshot="班主任B",
            status="SUCCESS",
            retry_count=0,
            handled_at=datetime(2026, 7, 13, 11, 0, 0),
            source="ORDER_EFFECTIVE",
            is_deleted=False,
        )
        out_of_range = EducationClassAssignmentRecord(
            order_id=3,
            order_no="QDPEL000003",
            head_teacher_id=11,
            head_teacher_name_snapshot="班主任A",
            status="IGNORED",
            retry_count=0,
            handled_at=datetime(2026, 7, 1, 10, 0, 0),
            source="MANUAL_ASSIGN",
            is_deleted=False,
        )
        db.add_all([in_range, wrong_teacher, out_of_range])
        db.commit()

        rows, total = booking.list_class_assignment_records(
            db,
            assignment_scope="ASSIGNED",
            head_teacher_id=11,
            assigned_at_start="2026-07-13T00:00:00",
            assigned_at_end="2026-07-13T23:59:59",
            page=1,
            page_size=10,
        )

        assert total == 1
        assert [row.order_no for row in rows] == ["QDPEL000001"]
    finally:
        db.close()


def test_list_class_assignments_filters_product_name_fuzzy() -> None:
    """Verify class assignment records can be filtered by product name keyword."""
    db = _db_session()
    try:
        db.add_all(
            [
                EducationClassAssignmentRecord(
                    order_id=1,
                    order_no="QDPEL000011",
                    product_name_snapshot="中级消防设施操作员监控方向",
                    status="FAILED",
                    retry_count=0,
                    source="ORDER_EFFECTIVE",
                    is_deleted=False,
                ),
                EducationClassAssignmentRecord(
                    order_id=2,
                    order_no="QDPEL000012",
                    product_name_snapshot="中级消防设施操作员维保方向",
                    status="FAILED",
                    retry_count=0,
                    source="ORDER_EFFECTIVE",
                    is_deleted=False,
                ),
            ]
        )
        db.commit()

        rows, total = booking.list_class_assignment_records(
            db,
            product_name="监控",
            assignment_scope="PENDING",
            page=1,
            page_size=10,
        )

        assert total == 1
        assert [row.order_no for row in rows] == ["QDPEL000011"]
    finally:
        db.close()


def test_list_class_assignments_can_filter_pending_confirm_records() -> None:
    """Verify the new pending-confirm scope returns only waiting-confirmation records."""
    db = _db_session()
    try:
        db.add_all(
            [
                EducationClassAssignmentRecord(
                    order_id=1,
                    order_no="QDPEL000021",
                    product_name_snapshot="中级消防设施操作员监控方向",
                    status="PENDING_CONFIRM",
                    retry_count=0,
                    source="MANUAL_ASSIGN",
                    is_deleted=False,
                ),
                EducationClassAssignmentRecord(
                    order_id=2,
                    order_no="QDPEL000022",
                    product_name_snapshot="中级消防设施操作员维保方向",
                    status="IGNORED",
                    retry_count=0,
                    source="MANUAL_ASSIGN",
                    is_deleted=False,
                ),
            ]
        )
        db.commit()

        rows, total = booking.list_class_assignment_records(
            db,
            assignment_scope="PENDING_CONFIRM",
            page=1,
            page_size=10,
        )

        assert total == 1
        assert [row.order_no for row in rows] == ["QDPEL000021"]
    finally:
        db.close()


def test_list_class_assignments_filters_pending_confirm_by_created_time() -> None:
    """Verify pending-confirm records are filtered by created time instead of handled time."""
    db = _db_session()
    try:
        db.add_all(
            [
                EducationClassAssignmentRecord(
                    order_id=1,
                    order_no="QDPEL000041",
                    product_name_snapshot="中级消防设施操作员监控方向",
                    status="PENDING_CONFIRM",
                    retry_count=0,
                    created_at=datetime(2026, 7, 13, 10, 0, 0),
                    handled_at=datetime(2026, 7, 14, 10, 0, 0),
                    source="MANUAL_ASSIGN",
                    is_deleted=False,
                ),
                EducationClassAssignmentRecord(
                    order_id=2,
                    order_no="QDPEL000042",
                    product_name_snapshot="中级消防设施操作员维保方向",
                    status="PENDING_CONFIRM",
                    retry_count=0,
                    created_at=datetime(2026, 7, 1, 10, 0, 0),
                    handled_at=datetime(2026, 7, 14, 10, 0, 0),
                    source="MANUAL_ASSIGN",
                    is_deleted=False,
                ),
            ]
        )
        db.commit()

        rows, total = booking.list_class_assignment_records(
            db,
            assignment_scope="PENDING_CONFIRM",
            assigned_at_start="2026-07-13T00:00:00",
            assigned_at_end="2026-07-13T23:59:59",
            page=1,
            page_size=10,
        )

        assert total == 1
        assert [row.order_no for row in rows] == ["QDPEL000041"]
    finally:
        db.close()


def test_batch_confirm_class_assignments_moves_records_to_assigned_state() -> None:
    """Verify waiting-confirm records can be batch confirmed into the assigned state."""
    db = _db_session()
    try:
        students = [
            Student(id=1, student_no="STU000001", student_name="学员A", phone="13800000001", student_status="ACTIVE", is_deleted=False),
            Student(id=2, student_no="STU000002", student_name="学员B", phone="13800000002", student_status="ACTIVE", is_deleted=False),
        ]
        orders = [
            COrder(id=1, order_no="QDPEL000031", student_id=1, customer_name="学员A", product_name="监控产品", amount=0, payment_status="PAID", status="COMPLETED", order_effect_status="VALID", is_deleted=False),
            COrder(id=2, order_no="QDPEL000032", student_id=2, customer_name="学员B", product_name="维保产品", amount=0, payment_status="PAID", status="COMPLETED", order_effect_status="VALID", is_deleted=False),
        ]
        db.add_all(students + orders)
        db.flush()
        db.add_all(
            [
                EducationClassAssignmentRecord(
                    order_id=1,
                    order_no="QDPEL000031",
                    student_id=1,
                    student_name_snapshot="学员A",
                    phone_snapshot="13800000001",
                    product_name_snapshot="中级消防设施操作员监控方向",
                    status="PENDING_CONFIRM",
                    class_id=88,
                    class_name_snapshot="一班",
                    head_teacher_id=11,
                    head_teacher_name_snapshot="教务A",
                    retry_count=0,
                    source="MANUAL_ASSIGN",
                    is_deleted=False,
                ),
                EducationClassAssignmentRecord(
                    order_id=2,
                    order_no="QDPEL000032",
                    student_id=2,
                    student_name_snapshot="学员B",
                    phone_snapshot="13800000002",
                    product_name_snapshot="中级消防设施操作员维保方向",
                    status="PENDING_CONFIRM",
                    class_id=88,
                    class_name_snapshot="一班",
                    head_teacher_id=11,
                    head_teacher_name_snapshot="教务A",
                    retry_count=0,
                    source="MANUAL_ASSIGN",
                    is_deleted=False,
                ),
            ]
        )
        db.add(EducationClass(id=88, class_name="一班", class_no="CLS0001", head_teacher_id=11, head_teacher_name="教务A", generation_method="MANUAL", status="ACTIVE", student_count=0, capacity=50, auto_assign_enabled=False, is_deleted=False))
        db.commit()

        operator = SimpleNamespace(id=11, real_name="班主任A", username="teacher")
        result = booking.batch_confirm_class_assignment_records(
            db,
            SimpleNamespace(record_ids=[1, 2]),
            operator,
        )

        assert result["successCount"] == 2
        assert result["failedCount"] == 0
        confirmed_rows = db.query(EducationClassAssignmentRecord).filter(EducationClassAssignmentRecord.id.in_([1, 2])).order_by(EducationClassAssignmentRecord.id.asc()).all()
        assert [row.status for row in confirmed_rows] == ["IGNORED", "IGNORED"]
        assert all(row.handled_by == 11 for row in confirmed_rows)
        assert [order.teaching_class_id for order in db.query(COrder).order_by(COrder.id).all()] == [88, 88]
    finally:
        db.close()


def test_batch_confirm_class_assignments_rejects_other_teachers_records() -> None:
    """Verify batch confirm refuses records owned by another head teacher."""
    db = _db_session()
    try:
        student = Student(id=1, student_no="STU000001", student_name="学员A", phone="13800000001", student_status="ACTIVE", is_deleted=False)
        order = COrder(id=1, order_no="QDPEL000051", student_id=1, customer_name="学员A", product_name="监控产品", amount=0, payment_status="PAID", status="COMPLETED", order_effect_status="VALID", is_deleted=False)
        record = EducationClassAssignmentRecord(
            order_id=1,
            order_no="QDPEL000051",
            student_id=1,
            student_name_snapshot="学员A",
            phone_snapshot="13800000001",
            product_name_snapshot="中级消防设施操作员监控方向",
            status="PENDING_CONFIRM",
            class_id=88,
            class_name_snapshot="一班",
            head_teacher_id=11,
            head_teacher_name_snapshot="教务A",
            retry_count=0,
            source="MANUAL_ASSIGN",
            is_deleted=False,
        )
        clazz = EducationClass(id=88, class_name="一班", class_no="CLS0001", head_teacher_id=11, head_teacher_name="教务A", generation_method="MANUAL", status="ACTIVE", student_count=0, capacity=50, auto_assign_enabled=False, is_deleted=False)
        db.add_all([student, order, record, clazz])
        db.commit()

        operator = SimpleNamespace(id=99, real_name="班主任B", username="teacherB")
        with pytest.raises(AppError) as exc_info:
            booking.batch_confirm_class_assignment_records(
                db,
                SimpleNamespace(record_ids=[record.id]),
                operator,
            )

        assert exc_info.value.status_code == 403
        assert "只能确认分配给本人的待确认记录" in str(exc_info.value)
    finally:
        db.close()


def test_list_class_head_teacher_options_only_returns_education_role_users() -> None:
    """Verify class head teacher options are limited to active users with education roles."""
    db = _db_session()
    try:
        education_role = UnifiedRole(id=1, code="OPERATOR", name="教务", data_scope="ALL", status="ACTIVE", is_deleted=False)
        crm_role = UnifiedRole(id=2, code="CRM", name="销售", data_scope="ALL", status="ACTIVE", is_deleted=False)
        inactive_education_role = UnifiedRole(id=3, code="OLD_EDU", name="教务旧角色", data_scope="ALL", status="DISABLED", is_deleted=False)
        education_user = UnifiedUser(
            id=1,
            username="edu",
            password_hash="hashed",
            real_name="教务老师",
            phone="13000000001",
            status="ACTIVE",
            token_version=0,
            is_deleted=False,
        )
        crm_user = UnifiedUser(
            id=2,
            username="crm",
            password_hash="hashed",
            real_name="销售老师",
            phone="13000000002",
            status="ACTIVE",
            token_version=0,
            is_deleted=False,
        )
        inactive_role_user = UnifiedUser(
            id=3,
            username="oldedu",
            password_hash="hashed",
            real_name="旧教务老师",
            phone="13000000003",
            status="ACTIVE",
            token_version=0,
            is_deleted=False,
        )
        db.add_all(
            [
                education_role,
                crm_role,
                inactive_education_role,
                education_user,
                crm_user,
                inactive_role_user,
                UnifiedUserRole(user_id=education_user.id, role_id=education_role.id),
                UnifiedUserRole(user_id=crm_user.id, role_id=crm_role.id),
                UnifiedUserRole(user_id=inactive_role_user.id, role_id=inactive_education_role.id),
            ]
        )
        db.commit()

        rows, total = booking.list_class_head_teacher_options(db, page=1, page_size=10)

        assert total == 1
        assert [row.id for row in rows] == [education_user.id]
    finally:
        db.close()


def test_class_pull_candidate_rejects_assigned_order() -> None:
    """Verify class pull candidates exclude orders that already have a class."""
    order = SimpleNamespace(
        is_deleted=False,
        student_id=1,
        order_effect_status="VALID",
        payment_status="PAID",
        free_service_approval_status=None,
        service_first=False,
        service_first_approval_status=None,
        teaching_class_id=10,
        certificate_status=None,
    )

    assert booking._is_class_pull_candidate_order(order) is False


def test_class_pull_candidate_rejects_certificate_received_order() -> None:
    """Verify class pull candidates exclude orders whose certificate has been received."""
    order = SimpleNamespace(
        is_deleted=False,
        student_id=1,
        order_effect_status="VALID",
        payment_status="PAID",
        free_service_approval_status=None,
        service_first=False,
        service_first_approval_status=None,
        teaching_class_id=None,
        certificate_status="CERTIFICATE_RECEIVED",
    )

    assert booking._is_class_pull_candidate_order(order) is False


def test_class_pull_candidate_filter_excludes_active_class_students() -> None:
    """Verify class pull candidate SQL excludes students already assigned to any active class."""
    condition = str(booking._class_pull_candidate_filter().compile(compile_kwargs={"literal_binds": True}))

    assert str(COrder.teaching_class_id.is_(None)) in condition
    assert "certificate_status" in condition
    assert "NOT (EXISTS" in condition
    assert "education_class_students" in condition


def test_list_classes_applies_self_related_data_scope() -> None:
    """Verify class list only returns classes related to the current user under SELF scope."""
    db = _db_session()
    try:
        role = UnifiedRole(id=1, code="EDU_TEACHER", name="教务老师", data_scope="ALL", status="ACTIVE", is_deleted=False)
        current_user = UnifiedUser(
            id=1,
            username="teacher",
            password_hash="hashed",
            real_name="教务老师",
            status="ACTIVE",
            token_version=0,
            is_deleted=False,
        )
        other_user = UnifiedUser(
            id=2,
            username="other",
            password_hash="hashed",
            real_name="其他老师",
            status="ACTIVE",
            token_version=0,
            is_deleted=False,
        )
        self_head_teacher_class = EducationClass(
            id=1,
            class_name="本人班主任班级",
            class_no="QDPEL000001",
            head_teacher_id=current_user.id,
            head_teacher_name=current_user.real_name,
            status="ACTIVE",
            is_deleted=False,
            created_by=other_user.id,
        )
        self_created_class = EducationClass(
            id=2,
            class_name="本人创建班级",
            class_no="QDPEL000002",
            head_teacher_id=other_user.id,
            head_teacher_name=other_user.real_name,
            status="ACTIVE",
            is_deleted=False,
            created_by=current_user.id,
        )
        other_class = EducationClass(
            id=3,
            class_name="其他人班级",
            class_no="QDPEL000003",
            head_teacher_id=other_user.id,
            head_teacher_name=other_user.real_name,
            status="ACTIVE",
            is_deleted=False,
            created_by=other_user.id,
        )
        db.add_all(
            [
                role,
                current_user,
                other_user,
                UnifiedUserRole(user_id=current_user.id, role_id=role.id),
                DataPermissionRule(role_id=role.id, module=booking.EDUCATION_CLASS_SCOPE_MODULE, scope_type="SELF", status="ACTIVE"),
                self_head_teacher_class,
                self_created_class,
                other_class,
            ]
        )
        db.commit()

        rows, total = booking.list_classes(db, current_user=current_user, page=1, page_size=10)

        assert total == 2
        assert [row.id for row in rows] == [self_created_class.id, self_head_teacher_class.id]
        with pytest.raises(AppError) as exc_info:
            booking.get_class_detail(db, other_class.id, current_user)
        assert exc_info.value.status_code == 403
    finally:
        db.close()
