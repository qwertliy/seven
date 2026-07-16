from types import SimpleNamespace

from app.models.business import COrder
from app.models.auth import UnifiedUser, UnifiedUserWechatProfile
from app.services import student_portal
from app.services.student_portal_learning import _serialize_student_order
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


def test_serialize_student_order_maps_student_statuses() -> None:
    """Verify learner-side order serialization maps payment and closed states."""
    paid_order = COrder(
        id=1,
        order_no="QDPEL000001",
        student_id=1,
        customer_name="学员A",
        product_name="消防设施操作员",
        amount=3980,
        paid_amount=3980,
        payment_status="PAID",
        status="PAID",
        order_effect_status="VALID",
        is_deleted=False,
    )
    unpaid_order = COrder(
        id=2,
        order_no="QDPEL000002",
        student_id=1,
        customer_name="学员A",
        product_name="题库年卡",
        amount=699,
        paid_amount=0,
        payment_status="UNPAID",
        status="PENDING_PAY",
        order_effect_status="VALID",
        is_deleted=False,
    )
    closed_order = COrder(
        id=3,
        order_no="QDPEL000003",
        student_id=1,
        customer_name="学员A",
        product_name="直播课",
        amount=199,
        paid_amount=0,
        payment_status="UNPAID",
        status="CANCELED",
        order_effect_status="INVALID",
        is_deleted=False,
    )

    assert _serialize_student_order(paid_order)["status"] == "PAID"
    assert _serialize_student_order(unpaid_order)["status"] == "UNPAID"
    assert _serialize_student_order(closed_order)["status"] == "CLOSED"
