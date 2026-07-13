from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import AppError
from app.db.base import Base
from app.models.auth import UnifiedCompany, UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.booking import EducationSite
from app.models.business import COrder, COrderFeeItem, COrderSkuItem, Customer
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.models.product import CourseProductFeeComponent, CourseSku, CourseSkuCertificate
from app.schemas.crm import COrderSkuPurchaseCreateRequest
from app.schemas.product import CourseProductCreateRequest, CourseProductFeeComponentsReplaceRequest
from app.services.course_products import create_product, replace_fee_components, update_product_status
from app.services.crm_c import create_c_order_sku_purchase, simulate_c_order_payment


def _db_session():
    """Create an isolated in-memory database session for course product tests."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine)
    return session_local()


def _seed_operator_and_site(db) -> UnifiedUser:
    """Seed one operator and default site for order service tests."""
    company = UnifiedCompany(id=1, code="COMP001", name="默认公司", status="ACTIVE", is_deleted=False)
    role = UnifiedRole(id=1, code="SUPER_ADMIN", name="超级管理员", data_scope="ALL")
    user = UnifiedUser(id=1, username="admin", password_hash="hashed", real_name="管理员", status="ACTIVE", token_version=0, is_deleted=False)
    site = EducationSite(
        id=1,
        company_id=1,
        company_name_snapshot="默认公司",
        site_code="SITE001",
        site_name="默认站点",
        status="ACTIVE",
        is_default=True,
        is_deleted=False,
    )
    db.add_all([company, role, user, UnifiedUserRole(user_id=1, role_id=1), site])
    db.commit()
    return user


def _seed_certificate(db) -> Certificate:
    """Seed one active certificate with its work dimensions."""
    work_type = WorkType(id=1, name="消防设施操作员", status="ACTIVE", is_deleted=False)
    work_level = WorkLevel(id=2, work_type_id=1, name="中级", status="ACTIVE", is_deleted=False)
    work_direction = WorkDirection(id=3, work_type_id=1, work_level_id=2, name="监控", status="ACTIVE", is_deleted=False)
    certificate = Certificate(
        id=4,
        certificate_name="消防设施操作员中级监控",
        certificate_code="CERT000001",
        work_type_id=1,
        work_level_id=2,
        work_direction_id=3,
        status="ACTIVE",
        is_deleted=False,
    )
    db.add_all([work_type, work_level, work_direction, certificate])
    db.commit()
    return certificate


def test_create_product_persists_fee_component_name_before_flush() -> None:
    """Verify fee component records are inserted with required names before flush."""
    db = _db_session()
    work_type = WorkType(id=1, name="消防设施操作员", status="ACTIVE", is_deleted=False)
    work_level = WorkLevel(id=2, work_type_id=1, name="中级", status="ACTIVE", is_deleted=False)
    work_direction = WorkDirection(id=3, work_type_id=1, work_level_id=2, name="监控", status="ACTIVE", is_deleted=False)
    certificate = Certificate(
        id=4,
        certificate_name="消防设施操作员中级监控",
        certificate_code="CERT000001",
        work_type_id=1,
        work_level_id=2,
        work_direction_id=3,
        status="ACTIVE",
        is_deleted=False,
    )
    db.add_all([work_type, work_level, work_direction, certificate])
    db.commit()

    payload = CourseProductCreateRequest(
        productName="消防设施操作员中级监控-基础班",
        certificateId=4,
        productType="STANDARD_CLASS",
        salesChannel="TO_C",
        salePrice=2300,
        basePrice=2000,
        originalPrice=2600,
        validityType="FIXED",
        validityDays=365,
        status="DRAFT",
        feeComponents=[
            {
                "componentName": "培训费",
                "componentType": "COURSE_FEE",
                "amount": 2000,
                "pricingMode": "MANUAL",
                "revenueIncluded": True,
                "commissionIncluded": True,
                "refundable": True,
                "payableRequired": False,
                "payableType": "NONE",
                "payoutLimit": 1,
                "status": "ACTIVE",
            },
            {
                "componentName": "鉴定费",
                "componentType": "APPRAISAL_FEE",
                "amount": 300,
                "pricingMode": "MANUAL",
                "revenueIncluded": True,
                "commissionIncluded": False,
                "refundable": True,
                "payableRequired": True,
                "payableType": "APPRAISAL_FEE",
                "payoutLimit": 1,
                "status": "ACTIVE",
            },
        ],
    )

    item = create_product(db, payload, operator_id=6)

    assert item.id is not None
    fee_names = [row.component_name for row in db.query(CourseProductFeeComponent).order_by(CourseProductFeeComponent.id.asc()).all()]
    assert fee_names == ["培训费", "鉴定费"]


def test_create_standalone_sku_purchase_order_and_activate_after_payment() -> None:
    """Verify standalone SKU purchase creates order snapshots and activates after payment."""
    db = _db_session()
    user = _seed_operator_and_site(db)
    certificate = _seed_certificate(db)
    sku = CourseSku(
        id=10,
        sku_code="SKUTEST001",
        sku_name="题库单项服务",
        category="QUESTION_BANK",
        delivery_template="IMMEDIATE_OPEN",
        activation_rule_type="PAY_SUCCESS",
        activation_rule_config={"validityDays": 365},
        resource_refs=[{"resourceType": "QUESTION_BANK", "resourceId": 1, "resourceName": "测试题库"}],
        sale_mode="SINGLE_AND_BUNDLE",
        base_price=Decimal("199.00"),
        status="ACTIVE",
        is_deleted=False,
    )
    binding = CourseSkuCertificate(sku_id=10, certificate_id=certificate.id, status="ACTIVE")
    db.add_all([sku, binding])
    db.commit()

    result = create_c_order_sku_purchase(
        db,
        COrderSkuPurchaseCreateRequest.model_validate(
            {
                "customerName": "张三",
                "phone": "13800000001",
                "certificateId": certificate.id,
                "skuId": sku.id,
                "amount": 199,
                "dealPayMethod": "ONLINE",
                "remark": "测试SKU单购",
            }
        ),
        user,
    )

    order_id = result["order"]["id"]
    order = db.query(COrder).filter(COrder.id == order_id).one()
    assert order.source_type == "SKU_SINGLE_PURCHASE"
    assert order.product_id is None
    assert order.amount == Decimal("199.00")
    assert db.query(Customer).filter(Customer.phone == "13800000001").count() == 1
    sku_item = db.query(COrderSkuItem).filter(COrderSkuItem.order_id == order_id).one()
    assert sku_item.sku_code_snapshot == "SKUTEST001"
    assert sku_item.entitlement_status == "PENDING"
    fee_item = db.query(COrderFeeItem).filter(COrderFeeItem.order_id == order_id).one()
    assert fee_item.component_type == "SKU_SERVICE"

    simulate_c_order_payment(db, order_id, user)
    db.refresh(order)
    db.refresh(sku_item)

    assert order.payment_status == "PAID"
    assert sku_item.paid_amount == Decimal("199.00")
    assert sku_item.entitlement_status == "ACTIVE"
    assert sku_item.activated_at is not None


def test_create_sku_purchase_from_source_order_inherits_certificate_and_customer() -> None:
    """Verify order-context SKU purchase inherits source order certificate and customer."""
    db = _db_session()
    user = _seed_operator_and_site(db)
    certificate = _seed_certificate(db)
    customer = Customer(customer_name="李四", phone="13800000002", owner_id=user.id, status="ACTIVE", is_deleted=False)
    source_order = COrder(
        order_no="CO000001",
        customer_id=1,
        student_id=None,
        owner_id=user.id,
        site_id=1,
        site_name_snapshot="默认站点",
        customer_name="李四",
        phone="13800000002",
        product_id=20,
        product_name="消防设施操作员中级监控-基础班",
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=Decimal("2300.00"),
        paid_amount=Decimal("2300.00"),
        payment_status="PAID",
        status="PAID",
        order_effect_status="VALID",
        deal_pay_method="ONLINE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    sku = CourseSku(
        id=11,
        sku_code="SKUTEST002",
        sku_name="补购资料服务",
        category="MATERIAL_SERVICE",
        delivery_template="MATERIAL_SERVICE",
        activation_rule_type="PAY_SUCCESS",
        activation_rule_config={"validityDays": 180},
        resource_refs=[],
        sale_mode="SINGLE_AND_BUNDLE",
        base_price=Decimal("99.00"),
        status="ACTIVE",
        is_deleted=False,
    )
    binding = CourseSkuCertificate(sku_id=11, certificate_id=certificate.id, status="ACTIVE")
    db.add_all([customer, source_order, sku, binding])
    db.commit()

    result = create_c_order_sku_purchase(
        db,
        COrderSkuPurchaseCreateRequest.model_validate(
            {
                "sourceType": "order",
                "sourceOrderId": source_order.id,
                "skuId": sku.id,
                "amount": 99,
                "dealPayMethod": "ONLINE",
                "remark": "订单详情补购SKU",
            }
        ),
        user,
    )

    order = db.query(COrder).filter(COrder.id == result["order"]["id"]).one()
    assert order.source_type == "SKU_SINGLE_PURCHASE"
    assert order.source_id == source_order.id
    assert order.customer_id == source_order.customer_id
    assert order.customer_name == source_order.customer_name
    assert order.certificate_id == source_order.certificate_id
    assert order.legacy_payload["skuPurchase"]["sourceOrderNo"] == source_order.order_no


def test_replace_fee_components_updates_existing_rows_without_losing_items() -> None:
    """Verify replacing existing fee components updates rows and keeps all submitted items."""
    db = _db_session()
    work_type = WorkType(id=1, name="消防设施操作员", status="ACTIVE", is_deleted=False)
    work_level = WorkLevel(id=2, work_type_id=1, name="中级", status="ACTIVE", is_deleted=False)
    work_direction = WorkDirection(id=3, work_type_id=1, work_level_id=2, name="监控", status="ACTIVE", is_deleted=False)
    certificate = Certificate(
        id=4,
        certificate_name="消防设施操作员中级监控",
        certificate_code="CERT000001",
        work_type_id=1,
        work_level_id=2,
        work_direction_id=3,
        status="ACTIVE",
        is_deleted=False,
    )
    db.add_all([work_type, work_level, work_direction, certificate])
    db.commit()

    product = create_product(
        db,
        CourseProductCreateRequest(
            productName="消防设施操作员中级监控-基础班",
            certificateId=4,
            productType="STANDARD_CLASS",
            salesChannel="TO_C",
            salePrice=2300,
            basePrice=2000,
            originalPrice=2600,
            validityType="FIXED",
            validityDays=365,
            status="DRAFT",
            feeComponents=[
                {
                    "componentName": "培训费",
                    "componentType": "COURSE_FEE",
                    "amount": 2000,
                    "pricingMode": "FIXED",
                    "revenueIncluded": True,
                    "commissionIncluded": True,
                    "refundable": True,
                    "payableRequired": False,
                    "payableType": "NONE",
                    "payoutLimit": 1,
                    "status": "ACTIVE",
                },
                {
                    "componentName": "鉴定费",
                    "componentType": "APPRAISAL_FEE",
                    "amount": 300,
                    "pricingMode": "FIXED",
                    "revenueIncluded": False,
                    "commissionIncluded": False,
                    "refundable": True,
                    "payableRequired": True,
                    "payableType": "APPRAISAL_FEE",
                    "payoutLimit": 1,
                    "status": "ACTIVE",
                },
            ],
        ),
        operator_id=6,
    )
    existing = db.query(CourseProductFeeComponent).order_by(CourseProductFeeComponent.sort.asc()).all()

    updated = replace_fee_components(
        db,
        product.id,
        CourseProductFeeComponentsReplaceRequest(
            feeComponents=[
                {
                    "componentCode": existing[0].component_code,
                    "componentName": "培训费",
                    "componentType": "COURSE_FEE",
                    "amount": 2200,
                    "pricingMode": "FIXED",
                    "revenueIncluded": True,
                    "commissionIncluded": True,
                    "refundable": True,
                    "payableRequired": False,
                    "payableType": "NONE",
                    "payoutLimit": 1,
                    "sort": 0,
                    "status": "ACTIVE",
                },
                {
                    "componentCode": existing[1].component_code,
                    "componentName": "鉴定费调整",
                    "componentType": "APPRAISAL_FEE",
                    "amount": 500,
                    "pricingMode": "FIXED",
                    "revenueIncluded": False,
                    "commissionIncluded": False,
                    "refundable": True,
                    "payableRequired": True,
                    "payableType": "APPRAISAL_FEE",
                    "payoutLimit": 2,
                    "sort": 1,
                    "status": "ACTIVE",
                },
            ],
        ),
        operator_id=8,
    )

    assert [item.component_name for item in updated] == ["培训费", "鉴定费调整"]
    assert [Decimal(str(item.amount)) for item in updated] == [Decimal("2200.00"), Decimal("500.00")]
    assert updated[1].payout_limit == 2
    assert Decimal(str(product.sale_price)) == Decimal("2700.00")
    rows = db.query(CourseProductFeeComponent).filter(CourseProductFeeComponent.is_deleted.is_(False)).all()
    assert len(rows) == 2


def test_create_product_rejects_base_price_above_training_fee() -> None:
    """Verify training base price cannot exceed the training fee amount."""
    db = _db_session()
    work_type = WorkType(id=1, name="消防设施操作员", status="ACTIVE", is_deleted=False)
    work_level = WorkLevel(id=2, work_type_id=1, name="中级", status="ACTIVE", is_deleted=False)
    work_direction = WorkDirection(id=3, work_type_id=1, work_level_id=2, name="监控", status="ACTIVE", is_deleted=False)
    certificate = Certificate(
        id=4,
        certificate_name="消防设施操作员中级监控",
        certificate_code="CERT000001",
        work_type_id=1,
        work_level_id=2,
        work_direction_id=3,
        status="ACTIVE",
        is_deleted=False,
    )
    db.add_all([work_type, work_level, work_direction, certificate])
    db.commit()

    payload = CourseProductCreateRequest(
        productName="消防设施操作员中级监控-基础班",
        certificateId=4,
        productType="STANDARD_CLASS",
        salesChannel="TO_C",
        salePrice=2300,
        basePrice=2100,
        originalPrice=2600,
        validityType="FIXED",
        validityDays=365,
        status="DRAFT",
        feeComponents=[
            {
                "componentName": "培训费",
                "componentType": "COURSE_FEE",
                "amount": 2000,
                "pricingMode": "FIXED",
                "revenueIncluded": True,
                "commissionIncluded": True,
                "refundable": True,
                "payableRequired": False,
                "payableType": "NONE",
                "payoutLimit": 1,
                "status": "ACTIVE",
            },
            {
                "componentName": "鉴定费",
                "componentType": "APPRAISAL_FEE",
                "amount": 300,
                "pricingMode": "FIXED",
                "revenueIncluded": False,
                "commissionIncluded": False,
                "refundable": True,
                "payableRequired": True,
                "payableType": "APPRAISAL_FEE",
                "payoutLimit": 1,
                "status": "ACTIVE",
            },
        ],
    )

    try:
        create_product(db, payload, operator_id=6)
    except AppError as error:
        assert error.code == "COURSE-PRODUCT-BASE-PRICE-002"
    else:
        raise AssertionError("expected base price above training fee to be rejected")


def test_on_shelf_allows_product_without_sku_items() -> None:
    """Verify products can be put on shelf even when SKU combination is empty."""
    db = _db_session()
    work_type = WorkType(id=1, name="消防设施操作员", status="ACTIVE", is_deleted=False)
    work_level = WorkLevel(id=2, work_type_id=1, name="中级", status="ACTIVE", is_deleted=False)
    work_direction = WorkDirection(id=3, work_type_id=1, work_level_id=2, name="监控", status="ACTIVE", is_deleted=False)
    certificate = Certificate(
        id=4,
        certificate_name="消防设施操作员中级监控",
        certificate_code="CERT000001",
        work_type_id=1,
        work_level_id=2,
        work_direction_id=3,
        status="ACTIVE",
        is_deleted=False,
    )
    db.add_all([work_type, work_level, work_direction, certificate])
    db.commit()

    product = create_product(
        db,
        CourseProductCreateRequest(
            productName="消防设施操作员中级监控-基础班",
            certificateId=4,
            productType="STANDARD_CLASS",
            salesChannel="TO_C",
            salePrice=2300,
            basePrice=2000,
            originalPrice=2600,
            validityType="FIXED",
            validityDays=365,
            saleScope=["ADMIN"],
            status="DRAFT",
            skuItems=[],
            feeComponents=[
                {
                    "componentName": "培训费",
                    "componentType": "COURSE_FEE",
                    "amount": 2000,
                    "pricingMode": "FIXED",
                    "revenueIncluded": True,
                    "commissionIncluded": True,
                    "refundable": True,
                    "payableRequired": False,
                    "payableType": "NONE",
                    "payoutLimit": 1,
                    "status": "ACTIVE",
                },
                {
                    "componentName": "鉴定费",
                    "componentType": "APPRAISAL_FEE",
                    "amount": 300,
                    "pricingMode": "FIXED",
                    "revenueIncluded": False,
                    "commissionIncluded": False,
                    "refundable": True,
                    "payableRequired": True,
                    "payableType": "APPRAISAL_FEE",
                    "payoutLimit": 1,
                    "status": "ACTIVE",
                },
            ],
        ),
        operator_id=6,
    )

    updated = update_product_status(db, product.id, "ON_SHELF", operator_id=6)

    assert updated.status == "ON_SHELF"
