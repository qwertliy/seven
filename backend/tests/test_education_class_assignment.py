from types import SimpleNamespace
from unittest.mock import MagicMock

from app.models.booking import EducationClass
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
