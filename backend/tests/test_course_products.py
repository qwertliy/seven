from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import AppError
from app.db.base import Base
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.models.product import CourseProductFeeComponent
from app.schemas.product import CourseProductCreateRequest, CourseProductFeeComponentsReplaceRequest
from app.services.course_products import create_product, replace_fee_components, update_product_status


def _db_session():
    """Create an isolated in-memory database session for course product tests."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine)
    return session_local()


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
