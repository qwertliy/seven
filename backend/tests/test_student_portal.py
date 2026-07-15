from types import SimpleNamespace

from app.models.auth import UnifiedUser, UnifiedUserWechatProfile
from app.services import student_portal
from app.services.education_lifecycle import _normalize_submission_file_items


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


def test_material_file_items_drop_blob_preview_urls() -> None:
    """Verify student material file lists persist only real storage metadata."""
    payload = _normalize_submission_file_items(
        [
            {
                "name": "学历证明.png",
                "key": "student/material/certificate.png",
                "url": "blob:http://localhost:5173/local-only",
                "previewUrl": "blob:http://localhost:5173/preview-only",
                "visibility": "PRIVATE",
            },
            {"name": "无效文件.png", "previewUrl": "blob:http://localhost:5173/invalid"},
        ]
    )

    assert payload == [
        {
            "name": "学历证明.png",
            "key": "student/material/certificate.png",
            "visibility": "PRIVATE",
        }
    ]
