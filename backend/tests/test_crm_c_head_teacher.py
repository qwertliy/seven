from types import SimpleNamespace

from app.models.auth import UnifiedUser, UnifiedUserWechatProfile
from app.models.booking import EducationClass
from app.services import booking, crm_c, supplier_finance
from app.services.crm_c import _c_order_head_teacher, ensure_c_order_effective_side_effects


class FakeQuery:
    """Minimal query object for head-teacher serializer unit tests."""

    def __init__(self, value):
        self.value = value

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self.value


class FakeSession:
    """Minimal session that returns predefined query results by entity."""

    def __init__(self, mapping):
        self.mapping = mapping
        self.added = []
        self.flush_count = 0

    def query(self, *entities):
        return FakeQuery(self.mapping.get(entities))

    def add(self, item):
        self.added.append(item)

    def flush(self):
        self.flush_count += 1


def test_c_order_head_teacher_returns_wechat_qr_code_from_assigned_class() -> None:
    """Verify paid order serialization can expose class head-teacher WeChat QR code."""
    education_class = SimpleNamespace(id=12, head_teacher_id=8, head_teacher_name="王老师")
    teacher = SimpleNamespace(id=8, real_name="王老师", username="teacher08", phone="13800000008")
    profile = SimpleNamespace(user_id=8, wechat="teacher_wechat", wechat_qr_code_url="https://cdn.example.com/qr.png")
    db = FakeSession(
        {
            (EducationClass,): education_class,
            (UnifiedUser,): teacher,
            (UnifiedUserWechatProfile,): profile,
        }
    )

    payload = _c_order_head_teacher(db, SimpleNamespace(teacher_id=None, teaching_class_id=12))

    assert payload == {
        "id": 8,
        "name": "王老师",
        "phone": "13800000008",
        "wechat": "teacher_wechat",
        "wechatQrCodeUrl": "https://cdn.example.com/qr.png",
    }


def test_effective_side_effects_run_for_approved_free_service_order(monkeypatch) -> None:
    """Verify non-payment effective orders also bind student and trigger class assignment."""
    calls = []
    db = FakeSession({})
    order = SimpleNamespace(
        id=164480,
        is_deleted=False,
        order_effect_status="VALID",
        payment_status="FREE_SERVICE",
        free_service_approval_status="APPROVED",
        service_first=False,
        service_first_approval_status=None,
        student_id=None,
        updated_by=None,
        created_by=3,
    )
    operator = SimpleNamespace(id=9)
    student = SimpleNamespace(id=21)

    def fake_create_student(fake_db, fake_order, fake_operator):
        calls.append(("student", fake_db, fake_order, fake_operator))
        return student

    def fake_supplier(fake_db, fake_order, fake_operator):
        calls.append(("supplier", fake_db, fake_order, fake_operator))
        return None

    def fake_assignment(fake_db, fake_order, fake_operator, *, source):
        calls.append(("assignment", source, fake_db, fake_order, fake_operator))
        return None

    monkeypatch.setattr(crm_c, "_create_or_update_student_from_paid_order", fake_create_student)
    monkeypatch.setattr(supplier_finance, "create_supplier_expense_for_order", fake_supplier)
    monkeypatch.setattr(booking, "trigger_auto_class_assignment_for_order", fake_assignment)

    result = ensure_c_order_effective_side_effects(db, order, operator, source="ORDER_CREATED")

    assert result is student
    assert order.student_id == 21
    assert order.updated_by == 9
    assert db.flush_count == 2
    assert [call[0] for call in calls] == ["student", "supplier", "assignment"]
    assert calls[-1][1] == "ORDER_CREATED"


def test_effective_side_effects_skip_pending_free_service_order(monkeypatch) -> None:
    """Verify orders that are not effective yet do not create students or assign classes."""
    db = FakeSession({})
    order = SimpleNamespace(
        is_deleted=False,
        order_effect_status="VALID",
        payment_status="FREE_SERVICE",
        free_service_approval_status="PENDING_APPROVAL",
        service_first=False,
        service_first_approval_status=None,
    )

    def fail_create_student(*args, **kwargs):
        raise AssertionError("student side effect should not run")

    monkeypatch.setattr(crm_c, "_create_or_update_student_from_paid_order", fail_create_student)

    assert ensure_c_order_effective_side_effects(db, order, None, source="ORDER_CREATED") is None
    assert db.flush_count == 0
