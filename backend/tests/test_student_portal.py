from types import SimpleNamespace

from app.models.auth import UnifiedUser, UnifiedUserWechatProfile
from app.services import student_portal


class FakeQuery:
    """Minimal query object for student portal serializer unit tests."""

    def __init__(self, value):
        self.value = value

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def first(self):
        return self.value


class FakeSession:
    """Minimal session that returns predefined query results by entity."""

    def __init__(self, mapping):
        self.mapping = mapping

    def query(self, *entities):
        return FakeQuery(self.mapping.get(entities))


def test_student_order_head_teacher_returns_wechat_qr_code() -> None:
    """Verify student portal exposes assigned head teacher WeChat QR code."""
    teacher = SimpleNamespace(id=8, real_name="王老师", username="teacher08", phone="13800000008")
    profile = SimpleNamespace(user_id=8, wechat="teacher_wechat", wechat_qr_code_url="https://cdn.example.com/qr.png")
    db = FakeSession(
        {
            (UnifiedUser,): teacher,
            (UnifiedUserWechatProfile,): profile,
        }
    )

    payload = student_portal._student_order_head_teacher(db, SimpleNamespace(teacher_id=8))

    assert payload == {
        "id": 8,
        "name": "王老师",
        "phone": "13800000008",
        "wechat": "teacher_wechat",
        "wechatQrCodeUrl": "https://cdn.example.com/qr.png",
    }
