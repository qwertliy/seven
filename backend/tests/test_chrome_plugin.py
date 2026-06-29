from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.auth import (
    OperationPermissionRule,
    UnifiedPermission,
    UnifiedRole,
    UnifiedRolePermission,
    UnifiedUser,
    UnifiedUserRole,
)
from app.models.business import COrder, Student
from app.models.education_lifecycle import EducationExamArrangement
from app.services.chrome_plugin import PLUGIN_PERMISSION_CODE, list_pending_students


def _make_session():
    """Create an isolated in-memory database session for Chrome plugin tests."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_plugin_student_list_uses_plugin_operation_data_scope() -> None:
    """Verify Chrome plugin student list follows the plugin permission data scope."""
    db = _make_session()
    try:
        current_user = UnifiedUser(
            id=1,
            username="operator",
            password_hash="x",
            real_name="教务老师",
            status="ACTIVE",
            token_version=0,
            is_deleted=False,
        )
        other_user = UnifiedUser(
            id=2,
            username="other",
            password_hash="x",
            real_name="其他老师",
            status="ACTIVE",
            token_version=0,
            is_deleted=False,
        )
        role = UnifiedRole(id=1, code="OPERATOR", name="教务", data_scope="ALL", status="ACTIVE", is_deleted=False)
        permission = UnifiedPermission(
            id=1,
            code=PLUGIN_PERMISSION_CODE,
            name="Chrome插件",
            type="BUTTON",
            status="ACTIVE",
            is_deleted=False,
        )
        db.add_all(
            [
                current_user,
                other_user,
                role,
                permission,
                UnifiedUserRole(user_id=1, role_id=1),
                UnifiedRolePermission(role_id=1, permission_id=1),
                OperationPermissionRule(
                    role_id=1,
                    permission_id=1,
                    scope_type="SELF",
                    related_user_fields=["order.owner_id"],
                    default_user_field="order.owner_id",
                    status="ACTIVE",
                ),
                Student(
                    id=1,
                    student_no="XS000001",
                    student_name="可见学员",
                    phone="13800000001",
                    id_card_no="110101199001010011",
                    is_deleted=False,
                ),
                Student(
                    id=2,
                    student_no="XS000002",
                    student_name="不可见学员",
                    phone="13800000002",
                    id_card_no="110101199001010022",
                    is_deleted=False,
                ),
                COrder(
                    id=1,
                    order_no="ORD001",
                    student_id=1,
                    owner_id=1,
                    customer_name="可见学员",
                    product_id=1,
                    product_name="消防设施操作员",
                    amount=100,
                    status="PAID",
                    payment_status="PAID",
                    order_effect_status="VALID",
                    exam_status="PASSED",
                    is_deleted=False,
                ),
                COrder(
                    id=2,
                    order_no="ORD002",
                    student_id=2,
                    owner_id=2,
                    customer_name="不可见学员",
                    product_id=1,
                    product_name="消防设施操作员",
                    amount=100,
                    status="PAID",
                    payment_status="PAID",
                    order_effect_status="VALID",
                    exam_status="WAIT_EXAM",
                    is_deleted=False,
                ),
                EducationExamArrangement(
                    id=1,
                    order_id=1,
                    student_id=1,
                    round_no=2,
                    payment_no=2,
                    attempt_no=1,
                    registration_status="SUBMITTED",
                ),
            ]
        )
        db.commit()

        items, total = list_pending_students(db, current_user, page=1, page_size=10)

        assert total == 1
        assert [item["studentName"] for item in items] == ["可见学员"]
        assert items[0]["examStatus"] == "PASSED"
        assert items[0]["examStatusName"] == "已通过"
        assert items[0]["examBatchText"] == "第2批次 / 第1次考试"

        filtered_items, filtered_total = list_pending_students(db, current_user, exam_status="WAIT_EXAM", page=1, page_size=10)

        assert filtered_total == 0
        assert filtered_items == []
    finally:
        db.close()
