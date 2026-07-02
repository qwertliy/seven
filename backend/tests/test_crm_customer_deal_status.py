from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import sys
from types import ModuleType, SimpleNamespace

import pytest

import app.models.approval  # noqa: F401
from app.db.base import Base
from app.core.exceptions import AppError
from app.models.auth import UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.business import COrder, Customer, Student
from app.models.certificate import Certificate, WorkType
from app.models.product import CourseProduct


class _DummyLarkModel:
    """Minimal Feishu SDK model stub used only for import-time dependency isolation."""

    def __init__(self, *args, **kwargs) -> None:
        self.args = args
        self.kwargs = kwargs

    @classmethod
    def builder(cls):
        """Return a permissive builder stub."""
        return _DummyBuilder(cls)


class _DummyBuilder:
    """Permissive chainable builder for Feishu SDK import stubs."""

    def __init__(self, cls: type[_DummyLarkModel] = _DummyLarkModel) -> None:
        self.cls = cls

    def __getattr__(self, _name: str):
        """Return a chainable method for any SDK builder call."""
        return lambda *args, **kwargs: self

    def build(self):
        """Build a dummy SDK model."""
        return self.cls()


class _DummyClient(_DummyLarkModel):
    """Minimal Feishu client stub used only for imports."""

    @classmethod
    def builder(cls):
        """Return a permissive client builder."""
        return _DummyBuilder(cls)


def _install_lark_stub() -> None:
    """Install enough lark_oapi modules for service import tests."""
    root = ModuleType("lark_oapi")
    root.Client = _DummyClient
    sys.modules.setdefault("lark_oapi", root)
    core = ModuleType("lark_oapi.core")
    core.JSON = SimpleNamespace(marshal=lambda value: value, unmarshal=lambda value, _cls=None: value)
    sys.modules.setdefault("lark_oapi.core", core)
    enum = ModuleType("lark_oapi.core.enum")
    enum.LogLevel = SimpleNamespace(WARNING="WARNING")
    sys.modules.setdefault("lark_oapi.core.enum", enum)
    base_response = ModuleType("lark_oapi.core.model.base_response")
    base_response.BaseResponse = _DummyLarkModel
    sys.modules.setdefault("lark_oapi.core.model.base_response", base_response)
    token_manager = ModuleType("lark_oapi.core.token.manager")
    token_manager.TokenManager = _DummyLarkModel
    sys.modules.setdefault("lark_oapi.core.token.manager", token_manager)
    model_modules = {
        "action_config": "ActionConfig",
        "approval_create_external": "ApprovalCreateExternal",
        "approval_create_viewers": "ApprovalCreateViewers",
        "cc_node": "CcNode",
        "create_external_approval_request": "CreateExternalApprovalRequest",
        "create_external_instance_request": "CreateExternalInstanceRequest",
        "external_approval": "ExternalApproval",
        "external_instance": "ExternalInstance",
        "external_instance_form": "ExternalInstanceForm",
        "external_instance_link": "ExternalInstanceLink",
        "external_instance_task_node": "ExternalInstanceTaskNode",
        "get_external_approval_request": "GetExternalApprovalRequest",
        "i18n_resource": "I18nResource",
        "i18n_resource_text": "I18nResourceText",
        "create_message_request": "CreateMessageRequest",
        "create_message_request_body": "CreateMessageRequestBody",
    }
    for module_name, class_name in model_modules.items():
        prefix = "lark_oapi.api.im.v1.model" if module_name.startswith("create_message") else "lark_oapi.api.approval.v4.model"
        module = ModuleType(f"{prefix}.{module_name}")
        setattr(module, class_name, _DummyLarkModel)
        sys.modules.setdefault(f"{prefix}.{module_name}", module)


_install_lark_stub()

from app.services.crm_c import _check_student_certificate_conflict, list_c_deal_product_options, sync_customer_deal_status


def _make_db():
    """Create one isolated SQLite database for customer status tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine)
    return session_local()


def _seed_user(db) -> UnifiedUser:
    """Seed one ALL-scope operator."""
    role = UnifiedRole(id=1, code="SUPER_ADMIN", name="Super Admin", data_scope="ALL")
    user = UnifiedUser(
        id=1,
        username="admin",
        password_hash="hashed",
        real_name="Admin",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    db.add_all([role, user, UnifiedUserRole(user_id=1, role_id=1)])
    db.commit()
    return user


def _seed_product(db, *, certificate_name: str, product_code: str, product_name: str) -> tuple[Certificate, CourseProduct]:
    """Seed one active certificate and one on-shelf product package."""
    work_type = WorkType(
        name=f"{certificate_name}工种",
        status="ACTIVE",
        is_deleted=False,
    )
    db.add(work_type)
    db.flush()
    certificate = Certificate(
        certificate_name=certificate_name,
        certificate_code=f"CERT{work_type.id:04d}",
        work_type_id=work_type.id,
        status="ACTIVE",
        is_deleted=False,
    )
    db.add(certificate)
    db.flush()
    product = CourseProduct(
        product_code=product_code,
        product_name=product_name,
        certificate_id=certificate.id,
        product_type="TRAINING",
        sales_channel="C_END",
        sale_price=1980,
        status="ON_SHELF",
        is_deleted=False,
    )
    db.add(product)
    db.flush()
    return certificate, product


def test_customer_deal_status_follows_valid_paid_orders() -> None:
    """Customer status should become DEAL only when a valid paid or completed order exists."""
    db = _make_db()
    try:
        user = _seed_user(db)
        customer = Customer(
            customer_name="待成交客户",
            phone="13800138099",
            owner_id=user.id,
            status="ACTIVE",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(customer)
        db.flush()
        order = COrder(
            order_no="CO202606250001",
            customer_id=customer.id,
            owner_id=user.id,
            customer_name=customer.customer_name,
            phone=customer.phone,
            product_id=1,
            product_name="消防设施操作员精品班",
            amount=1280,
            paid_amount=0,
            payment_status="UNPAID",
            status="PENDING_PAY",
            order_effect_status="VALID",
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(order)
        db.flush()

        sync_customer_deal_status(db, customer.id, user.id)
        db.flush()
        assert db.get(Customer, customer.id).status == "ACTIVE"

        order.payment_status = "PAID"
        order.status = "PAID"
        order.paid_amount = order.amount
        db.add(order)
        db.flush()
        sync_customer_deal_status(db, customer.id, user.id)
        db.flush()
        assert db.get(Customer, customer.id).status == "DEAL"

        order.payment_status = "REFUNDED"
        order.status = "REFUNDED"
        order.order_effect_status = "INVALID"
        db.add(order)
        db.flush()
        sync_customer_deal_status(db, customer.id, user.id)
        db.flush()
        assert db.get(Customer, customer.id).status == "ACTIVE"
    finally:
        db.close()


def test_deal_product_options_filter_phone_related_certificate_orders_without_student() -> None:
    """Product options should hide certificates already ordered by the same phone."""
    db = _make_db()
    try:
        certificate, blocked_product = _seed_product(
            db,
            certificate_name="消防设施操作员中级监控",
            product_code="CP001",
            product_name="中级监控基础班",
        )
        _, available_product = _seed_product(
            db,
            certificate_name="消防设施操作员中级维保",
            product_code="CP002",
            product_name="中级维保基础班",
        )
        db.add(
            COrder(
                order_no="CO202607010001",
                customer_name="常态22",
                phone="13167868702",
                product_id=blocked_product.id,
                product_name=blocked_product.product_name,
                certificate_id=certificate.id,
                certificate_name=certificate.certificate_name,
                amount=1980,
                paid_amount=0,
                payment_status="UNPAID",
                status="PENDING_PAY",
                order_effect_status="VALID",
                is_deleted=False,
            )
        )
        db.flush()

        options = list_c_deal_product_options(db, phone="13167868702", limit=20)
        option_ids = {item["id"] for item in options}

        assert blocked_product.id not in option_ids
        assert available_product.id in option_ids
    finally:
        db.close()


def test_deal_product_options_filter_phone_orders_when_existing_student_selected() -> None:
    """Product options should use phone exclusions for an existing student deal."""
    db = _make_db()
    try:
        certificate, blocked_product = _seed_product(
            db,
            certificate_name="消防设施操作员中级监控",
            product_code="CP004",
            product_name="中级监控基础班",
        )
        _, available_product = _seed_product(
            db,
            certificate_name="保育员",
            product_code="CP005",
            product_name="保育员基础班",
        )
        student = Student(
            student_no="STU202607010001",
            student_name="常态22",
            phone="13167868702",
            id_card_no="511622199611260011",
            gender="1",
            student_status="ACTIVE",
            is_deleted=False,
        )
        db.add(student)
        db.flush()
        db.add(
            COrder(
                order_no="CO202607010003",
                customer_name="常态22",
                phone="13167868702",
                product_id=blocked_product.id,
                product_name=blocked_product.product_name,
                certificate_id=certificate.id,
                certificate_name=certificate.certificate_name,
                amount=1980,
                paid_amount=0,
                payment_status="UNPAID",
                status="PENDING_PAY",
                order_effect_status="VALID",
                is_deleted=False,
            )
        )
        db.flush()

        options = list_c_deal_product_options(db, phone="13167868702", limit=20)
        option_ids = {item["id"] for item in options}

        assert blocked_product.id not in option_ids
        assert available_product.id in option_ids

        legacy_options = list_c_deal_product_options(db, student_id=student.id, limit=20)
        legacy_option_ids = {item["id"] for item in legacy_options}
        assert blocked_product.id not in legacy_option_ids
        assert available_product.id in legacy_option_ids
    finally:
        db.close()


def test_deal_confirmation_blocks_duplicate_phone_certificate_before_student_created() -> None:
    """Duplicate certificate checks should also cover valid unpaid orders by phone."""
    db = _make_db()
    try:
        certificate, product = _seed_product(
            db,
            certificate_name="消防设施操作员中级监控",
            product_code="CP003",
            product_name="中级监控强化班",
        )
        db.add(
            COrder(
                order_no="CO202607010002",
                customer_name="常态22",
                phone="13167868702",
                product_id=product.id,
                product_name=product.product_name,
                certificate_id=certificate.id,
                certificate_name=certificate.certificate_name,
                amount=3300,
                paid_amount=0,
                payment_status="UNPAID",
                status="PENDING_PAY",
                order_effect_status="VALID",
                is_deleted=False,
            )
        )
        db.flush()

        with pytest.raises(AppError) as exc:
            _check_student_certificate_conflict(db, "13167868702", certificate.id)

        assert exc.value.status_code == 409
        assert exc.value.details["orderNo"] == "CO202607010002"
    finally:
        db.close()
