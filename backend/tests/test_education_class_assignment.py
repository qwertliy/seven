from types import SimpleNamespace
from unittest.mock import MagicMock

from app.models.booking import EducationClass
from app.models.business import COrder
from app.services import booking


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
    base.filter.side_effect = [base, base, base, base]
    base.count.side_effect = [3, 5, 2]

    db = MagicMock()
    db.query.return_value = base

    stats = booking.get_class_assignment_stats(db)

    assert stats == {
        "pendingCount": 3,
        "autoAssignedCount": 5,
        "manualAssignedCount": 2,
        "totalCount": 10,
    }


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
