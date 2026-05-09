from collections import defaultdict
from decimal import Decimal

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.models.product import CourseProduct, CourseProductSku, CourseSku, CourseSkuCertificate
from app.schemas.product import (
    CourseProductCreateRequest,
    CourseProductSkuReplaceRequest,
    CourseProductUpdateRequest,
    ProductSkuItemRequest,
)
from app.services.product_skus import money_to_str, normalize_text


PRODUCT_TYPES = {"STANDARD_CLASS", "SINGLE_SERVICE", "ENTERPRISE_CLASS", "BUNDLE"}
SALES_CHANNELS = {"TO_C", "TO_B", "P_ENTERPRISE"}
PRODUCT_STATUSES = {"DRAFT", "ON_SHELF", "OFF_SHELF"}
SKU_ITEM_TYPES = {"STANDARD", "GIFT"}
PRODUCT_TYPE_LABELS = {
    "STANDARD_CLASS": "标准班",
    "SINGLE_SERVICE": "单项服务",
    "ENTERPRISE_CLASS": "企业班",
    "BUNDLE": "套餐",
}
SALES_CHANNEL_LABELS = {"TO_C": "C端", "TO_B": "B端", "P_ENTERPRISE": "企业端"}
PRODUCT_STATUS_LABELS = {"DRAFT": "草稿", "ON_SHELF": "已上架", "OFF_SHELF": "已下架"}
SKU_ITEM_TYPE_LABELS = {"STANDARD": "标准项", "GIFT": "赠送项"}


def validate_product_payload(payload: CourseProductCreateRequest | CourseProductUpdateRequest) -> None:
    """Validate product enum fields and sale price rules."""
    if payload.product_type not in PRODUCT_TYPES:
        raise AppError("COURSE-PRODUCT-TYPE-001", "产品类型不正确", 400)
    if payload.sales_channel not in SALES_CHANNELS:
        raise AppError("COURSE-PRODUCT-SALES-001", "销售渠道不正确", 400)
    if payload.status not in PRODUCT_STATUSES:
        raise AppError("COURSE-PRODUCT-STATUS-001", "产品状态不正确", 400)
    if not payload.is_agreement_price and payload.sale_price is None:
        raise AppError("COURSE-PRODUCT-PRICE-001", "非协议价产品必须填写销售价", 400)
    if payload.original_price is not None and payload.sale_price is not None and payload.original_price < payload.sale_price:
        raise AppError("COURSE-PRODUCT-PRICE-002", "划线价不能小于销售价", 400)
    if payload.sale_scope is not None and len(payload.sale_scope) == 0:
        raise AppError("COURSE-PRODUCT-SALE-SCOPE-001", "至少选择一个可售范围", 400)


def _display_value(value: object | None, labels: dict[str, str] | None = None) -> str:
    """Convert one audit value into readable text."""
    if value is None or value == "":
        return "空"
    if isinstance(value, bool):
        return "是" if value else "否"
    text = str(value)
    return labels.get(text, text) if labels else text


def _product_snapshot(item: CourseProduct) -> dict[str, object | None]:
    """Return auditable product fields."""
    return {
        "product_code": item.product_code,
        "product_name": item.product_name,
        "certificate_id": item.certificate_id,
        "product_type": item.product_type,
        "class_tag": item.class_tag,
        "sales_channel": item.sales_channel,
        "sale_price": str(item.sale_price) if item.sale_price is not None else None,
        "original_price": str(item.original_price) if item.original_price is not None else None,
        "is_agreement_price": item.is_agreement_price,
        "validity_type": item.validity_type,
        "validity_days": item.validity_days,
        "sale_scope": item.sale_scope or [],
        "delivery_summary": item.delivery_summary,
        "status": item.status,
        "owner_id": item.owner_id,
        "remark": item.remark,
    }


def _product_change_diff(before: dict[str, object | None], after: dict[str, object | None]) -> list[dict[str, str]]:
    """Build changed product fields for operation audit."""
    field_labels: list[tuple[str, str, dict[str, str] | None]] = [
        ("product_code", "产品编码", None),
        ("product_name", "产品名称", None),
        ("certificate_id", "主证书", None),
        ("product_type", "产品类型", PRODUCT_TYPE_LABELS),
        ("class_tag", "班型标签", None),
        ("sales_channel", "销售渠道", SALES_CHANNEL_LABELS),
        ("sale_price", "销售价", None),
        ("original_price", "划线价", None),
        ("is_agreement_price", "是否协议价", None),
        ("validity_type", "有效期类型", None),
        ("validity_days", "有效期天数", None),
        ("sale_scope", "可售范围", None),
        ("delivery_summary", "交付说明", None),
        ("status", "状态", PRODUCT_STATUS_LABELS),
        ("owner_id", "负责人", None),
        ("remark", "备注", None),
    ]
    changes: list[dict[str, str]] = []
    for field_name, label, labels in field_labels:
        old_value = before.get(field_name)
        new_value = after.get(field_name)
        if old_value != new_value:
            changes.append(
                {
                    "field": field_name,
                    "fieldName": label,
                    "oldValue": _display_value(old_value, labels),
                    "newValue": _display_value(new_value, labels),
                }
            )
    return changes


def _product_sku_summary(sku_items: list[ProductSkuItemRequest]) -> str:
    """Return a compact SKU summary for audit content."""
    if not sku_items:
        return "无SKU组合"
    return "、".join(f"SKU#{item.sku_id}" for item in sku_items)


def _audit_product(item: CourseProduct, content: str, diff_data: list[dict[str, str]] | None = None) -> None:
    """Set operation audit for one product record."""
    set_audit_target("education_course_product", item.id, item.product_name)
    set_audit_content(content)
    if diff_data is not None:
        set_audit_diff(diff_data)


def ensure_certificate_exists(db: Session, certificate_id: int) -> Certificate:
    """Fetch one active certificate or raise an error."""
    certificate = (
        db.query(Certificate)
        .filter(
            Certificate.id == certificate_id,
            Certificate.is_deleted.is_(False),
            Certificate.status == "ACTIVE",
        )
        .first()
    )
    if certificate is None:
        raise AppError("COURSE-PRODUCT-CERTIFICATE-001", "主证书不存在或已停用", 400)
    return certificate


def serialize_product_sku(row: CourseProductSku, sku: CourseSku) -> dict:
    """Serialize a product SKU relation with SKU detail."""
    return {
        "id": row.id,
        "skuId": row.sku_id,
        "skuCode": sku.sku_code,
        "skuName": sku.sku_name,
        "category": sku.category,
        "deliveryTemplate": sku.delivery_template,
        "sort": row.sort,
        "quantity": row.quantity,
        "limitCount": row.limit_count,
        "skuItemType": row.sku_item_type,
        "ruleOverride": row.rule_override or {},
        "displayName": row.display_name,
        "displayDescription": row.display_description,
        "isRequired": row.is_required,
        "status": row.status,
    }


def product_sku_map(db: Session, product_ids: list[int]) -> dict[int, list[dict]]:
    """Return product SKU relations grouped by product id."""
    if not product_ids:
        return {}
    rows = (
        db.query(CourseProductSku, CourseSku)
        .join(CourseSku, CourseProductSku.sku_id == CourseSku.id)
        .filter(CourseProductSku.product_id.in_(product_ids), CourseSku.is_deleted.is_(False))
        .order_by(CourseProductSku.sort.asc(), CourseProductSku.id.asc())
        .all()
    )
    grouped: dict[int, list[dict]] = defaultdict(list)
    for relation, sku in rows:
        grouped[relation.product_id].append(serialize_product_sku(relation, sku))
    return grouped


def certificate_name_map(db: Session, certificate_ids: set[int]) -> dict[int, str]:
    """Return certificate names keyed by id."""
    if not certificate_ids:
        return {}
    rows = db.query(Certificate.id, Certificate.certificate_name).filter(Certificate.id.in_(certificate_ids)).all()
    return {row_id: name for row_id, name in rows}


def serialize_product(item: CourseProduct, certificate_name: str | None = None, sku_items: list[dict] | None = None) -> dict:
    """Serialize one course product."""
    return {
        "id": item.id,
        "productCode": item.product_code,
        "productName": item.product_name,
        "certificateId": item.certificate_id,
        "certificateName": certificate_name,
        "productType": item.product_type,
        "classTag": item.class_tag,
        "salesChannel": item.sales_channel,
        "salePrice": money_to_str(item.sale_price),
        "originalPrice": money_to_str(item.original_price),
        "isAgreementPrice": item.is_agreement_price,
        "validityType": item.validity_type,
        "validityDays": item.validity_days,
        "saleScope": item.sale_scope or [],
        "deliverySummary": item.delivery_summary,
        "status": item.status,
        "ownerId": item.owner_id,
        "remark": item.remark,
        "skuItems": sku_items or [],
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def list_products(
    db: Session,
    keyword: str | None = None,
    certificate_id: int | None = None,
    product_type: str | None = None,
    sales_channel: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[CourseProduct], int]:
    """List course products with backend filters and pagination."""
    query = db.query(CourseProduct).filter(CourseProduct.is_deleted.is_(False))
    if keyword:
        normalized = keyword.strip()
        sku_product_ids = (
            db.query(CourseProductSku.product_id)
            .join(CourseSku, CourseProductSku.sku_id == CourseSku.id)
            .filter(CourseSku.sku_name.ilike(f"%{normalized}%"))
            .subquery()
        )
        query = query.filter(
            or_(
                CourseProduct.product_name.ilike(f"%{normalized}%"),
                CourseProduct.product_code.ilike(f"%{normalized}%"),
                CourseProduct.id.in_(sku_product_ids),
            )
        )
    if certificate_id is not None:
        query = query.filter(CourseProduct.certificate_id == certificate_id)
    if product_type:
        query = query.filter(CourseProduct.product_type == product_type)
    if sales_channel:
        query = query.filter(CourseProduct.sales_channel == sales_channel)
    if status:
        query = query.filter(CourseProduct.status == status)
    total = query.count()
    rows = (
        query.order_by(CourseProduct.created_at.desc(), CourseProduct.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def get_product_stats(db: Session) -> dict:
    """Return course product list summary statistics."""
    base_query = db.query(CourseProduct).filter(CourseProduct.is_deleted.is_(False))
    available_sku_count = db.query(CourseSku).filter(CourseSku.is_deleted.is_(False), CourseSku.status == "ACTIVE").count()
    product_ids_with_sku = {
        row.product_id
        for row in db.query(CourseProductSku.product_id)
        .join(CourseSku, CourseProductSku.sku_id == CourseSku.id)
        .filter(CourseSku.status == "ACTIVE")
        .distinct()
        .all()
    }
    product_ids = {row.id for row in base_query.all()}
    return {
        "total": len(product_ids),
        "onShelf": base_query.filter(CourseProduct.status == "ON_SHELF").count(),
        "availableSku": available_sku_count,
        "incompleteDeliveryRule": len(product_ids - product_ids_with_sku),
    }


def build_product_cascade_tree(db: Session) -> list[dict]:
    """Build work dimension, certificate and product cascade options."""
    rows = (
        db.query(CourseProduct, Certificate, WorkType, WorkLevel, WorkDirection)
        .join(Certificate, CourseProduct.certificate_id == Certificate.id)
        .join(WorkType, Certificate.work_type_id == WorkType.id)
        .outerjoin(WorkLevel, Certificate.work_level_id == WorkLevel.id)
        .outerjoin(WorkDirection, Certificate.work_direction_id == WorkDirection.id)
        .filter(
            CourseProduct.is_deleted.is_(False),
            CourseProduct.status == "ON_SHELF",
            Certificate.is_deleted.is_(False),
            Certificate.status == "ACTIVE",
            WorkType.is_deleted.is_(False),
            WorkType.status == "ACTIVE",
            ((WorkLevel.id.is_(None)) | ((WorkLevel.is_deleted.is_(False)) & (WorkLevel.status == "ACTIVE"))),
            (
                (WorkDirection.id.is_(None))
                | ((WorkDirection.is_deleted.is_(False)) & (WorkDirection.status == "ACTIVE"))
            ),
        )
        .order_by(
            WorkType.sort.asc(),
            WorkType.id.asc(),
            WorkLevel.sort.asc().nullsfirst(),
            WorkLevel.id.asc().nullsfirst(),
            WorkDirection.sort.asc().nullsfirst(),
            WorkDirection.id.asc().nullsfirst(),
            Certificate.certificate_name.asc(),
            CourseProduct.product_name.asc(),
        )
        .all()
    )
    type_nodes: dict[int, dict] = {}
    level_nodes: dict[tuple[int, int], dict] = {}
    direction_nodes: dict[tuple[int, str, int], dict] = {}

    for product, certificate, work_type, work_level, work_direction in rows:
        type_node = type_nodes.setdefault(
            work_type.id,
            {"label": work_type.name, "value": f"type:{work_type.id}", "children": []},
        )
        parent_node = type_node
        level_key = "none"
        direction_parent_key = f"type:{work_type.id}"

        if work_level is not None:
            level_key = str(work_level.id)
            level_node = level_nodes.setdefault(
                (work_type.id, work_level.id),
                {"label": work_level.name, "value": f"level:{work_level.id}", "children": []},
            )
            if level_node not in type_node["children"]:
                type_node["children"].append(level_node)
            parent_node = level_node
            direction_parent_key = f"level:{work_level.id}"

        direction_key = "none"
        if work_direction is not None:
            direction_key = str(work_direction.id)
            direction_node = direction_nodes.setdefault(
                (work_type.id, direction_parent_key, work_direction.id),
                {"label": work_direction.name, "value": f"direction:{work_direction.id}", "children": []},
            )
            if direction_node not in parent_node["children"]:
                parent_node["children"].append(direction_node)
            parent_node = direction_node

        parent_node["children"].append(
            {
                "label": product.product_name,
                "value": f"product:{product.id}",
            }
        )

    return list(type_nodes.values())


def get_product_or_404(db: Session, product_id: int) -> CourseProduct:
    """Fetch a non-deleted course product or raise a 404 error."""
    item = db.query(CourseProduct).filter(CourseProduct.id == product_id, CourseProduct.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("COURSE-PRODUCT-NOT-FOUND", "产品不存在", 404)
    return item


def create_product(db: Session, payload: CourseProductCreateRequest, operator_id: int | None = None) -> CourseProduct:
    """Create a course product and optional SKU combination."""
    validate_product_payload(payload)
    ensure_certificate_exists(db, payload.certificate_id)
    _ensure_product_code_unique(db, payload.product_code)
    item = CourseProduct(
        product_code=payload.product_code.strip(),
        product_name=payload.product_name.strip(),
        certificate_id=payload.certificate_id,
        product_type=payload.product_type,
        class_tag=normalize_text(payload.class_tag),
        sales_channel=payload.sales_channel,
        sale_price=payload.sale_price,
        original_price=payload.original_price,
        is_agreement_price=payload.is_agreement_price,
        validity_type=normalize_text(payload.validity_type),
        validity_days=payload.validity_days,
        sale_scope=payload.sale_scope or [],
        delivery_summary=normalize_text(payload.delivery_summary),
        status=payload.status,
        owner_id=payload.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark=normalize_text(payload.remark),
    )
    db.add(item)
    db.flush()
    _replace_product_skus(db, item.id, item.certificate_id, payload.sku_items, operator_id)
    _audit_product(
        item,
        f"新增产品【{item.product_name}】并配置SKU组合【{_product_sku_summary(payload.sku_items)}】",
        _product_change_diff({}, _product_snapshot(item)),
    )
    db.commit()
    db.refresh(item)
    return item


def update_product(db: Session, product_id: int, payload: CourseProductUpdateRequest, operator_id: int | None = None) -> CourseProduct:
    """Update course product base information."""
    validate_product_payload(payload)
    ensure_certificate_exists(db, payload.certificate_id)
    item = get_product_or_404(db, product_id)
    before = _product_snapshot(item)
    _ensure_product_code_unique(db, payload.product_code, current_id=product_id)
    if item.certificate_id != payload.certificate_id:
        db.query(CourseProductSku).filter(CourseProductSku.product_id == item.id).delete(synchronize_session=False)
    item.product_code = payload.product_code.strip()
    item.product_name = payload.product_name.strip()
    item.certificate_id = payload.certificate_id
    item.product_type = payload.product_type
    item.class_tag = normalize_text(payload.class_tag)
    item.sales_channel = payload.sales_channel
    item.sale_price = payload.sale_price
    item.original_price = payload.original_price
    item.is_agreement_price = payload.is_agreement_price
    item.validity_type = normalize_text(payload.validity_type)
    item.validity_days = payload.validity_days
    item.sale_scope = payload.sale_scope or []
    item.delivery_summary = normalize_text(payload.delivery_summary)
    item.status = payload.status
    item.owner_id = payload.owner_id
    item.updated_by = operator_id
    item.remark = normalize_text(payload.remark)
    changes = _product_change_diff(before, _product_snapshot(item))
    _audit_product(
        item,
        f"修改产品【{item.product_name}】"
        + ("；".join([f"{change['fieldName']}由【{change['oldValue']}】改为【{change['newValue']}】" for change in changes]) if changes else "，未变更字段"),
        changes,
    )
    db.commit()
    db.refresh(item)
    return item


def replace_product_skus(
    db: Session,
    product_id: int,
    payload: CourseProductSkuReplaceRequest,
    operator_id: int | None = None,
) -> CourseProduct:
    """Replace a product SKU combination after validating certificate scope."""
    item = get_product_or_404(db, product_id)
    before_summary = _product_sku_summary(
        [
            ProductSkuItemRequest(
                sku_id=row.sku_id,
                sort=row.sort,
                quantity=row.quantity,
                limit_count=row.limit_count,
                sku_item_type=row.sku_item_type,
                rule_override=row.rule_override,
                display_name=row.display_name,
                display_description=row.display_description,
                is_required=row.is_required,
            )
            for row in db.query(CourseProductSku).filter(CourseProductSku.product_id == product_id).all()
        ]
    )
    _replace_product_skus(db, item.id, item.certificate_id, payload.sku_items, operator_id)
    item.updated_by = operator_id
    db.add(item)
    _audit_product(
        item,
        f"修改产品【{item.product_name}】SKU组合，由【{before_summary}】调整为【{_product_sku_summary(payload.sku_items)}】",
        [
            {
                "field": "sku_items",
                "fieldName": "SKU组合",
                "oldValue": before_summary,
                "newValue": _product_sku_summary(payload.sku_items),
            }
        ],
    )
    db.commit()
    db.refresh(item)
    return item


def copy_product(db: Session, product_id: int, operator_id: int | None = None) -> CourseProduct:
    """Copy a course product into a new draft product."""
    source = get_product_or_404(db, product_id)
    base_code = f"{source.product_code}-COPY"
    product_code = base_code
    index = 1
    while db.query(CourseProduct.id).filter(CourseProduct.product_code == product_code, CourseProduct.is_deleted.is_(False)).first():
        index += 1
        product_code = f"{base_code}-{index}"
    copied = CourseProduct(
        product_code=product_code,
        product_name=f"{source.product_name} 副本",
        certificate_id=source.certificate_id,
        product_type=source.product_type,
        class_tag=source.class_tag,
        sales_channel=source.sales_channel,
        sale_price=source.sale_price,
        original_price=source.original_price,
        is_agreement_price=source.is_agreement_price,
        validity_type=source.validity_type,
        validity_days=source.validity_days,
        sale_scope=source.sale_scope or [],
        delivery_summary=source.delivery_summary,
        status="DRAFT",
        owner_id=source.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark=source.remark,
    )
    db.add(copied)
    db.flush()
    rows = db.query(CourseProductSku).filter(CourseProductSku.product_id == source.id).all()
    for row in rows:
        db.add(
            CourseProductSku(
                product_id=copied.id,
                sku_id=row.sku_id,
                sort=row.sort,
                quantity=row.quantity,
                limit_count=row.limit_count,
                sku_item_type=row.sku_item_type,
                rule_override=row.rule_override or {},
                display_name=row.display_name,
                display_description=row.display_description,
                is_required=row.is_required,
                status=row.status,
                created_by=operator_id,
                updated_by=operator_id,
            )
        )
    db.commit()
    _audit_product(
        copied,
        f"复制产品【{source.product_name}】为【{copied.product_name}】",
        _product_change_diff({}, _product_snapshot(copied)),
    )
    db.refresh(copied)
    return copied


def update_product_status(db: Session, product_id: int, status: str, operator_id: int | None = None) -> CourseProduct:
    """Update product shelf status with on-shelf validation."""
    if status not in PRODUCT_STATUSES:
        raise AppError("COURSE-PRODUCT-STATUS-001", "产品状态不正确", 400)
    item = get_product_or_404(db, product_id)
    if status == "ON_SHELF":
        validate_on_shelf(db, item)
    before_status = item.status
    item.status = status
    item.updated_by = operator_id
    db.add(item)
    _audit_product(
        item,
        f"将产品【{item.product_name}】状态由【{_display_value(before_status, PRODUCT_STATUS_LABELS)}】改为【{_display_value(status, PRODUCT_STATUS_LABELS)}】",
        [
            {
                "field": "status",
                "fieldName": "状态",
                "oldValue": _display_value(before_status, PRODUCT_STATUS_LABELS),
                "newValue": _display_value(status, PRODUCT_STATUS_LABELS),
            }
        ],
    )
    db.commit()
    db.refresh(item)
    return item


def validate_on_shelf(db: Session, item: CourseProduct) -> None:
    """Validate required fields before a product goes on shelf."""
    if not item.product_name or not item.product_code or not item.certificate_id:
        raise AppError("COURSE-PRODUCT-ON-SHELF-001", "产品名称、编码、主证书必须完整", 400)
    if not item.is_agreement_price and item.sale_price is None:
        raise AppError("COURSE-PRODUCT-ON-SHELF-002", "非协议价产品必须填写销售价", 400)
    if not item.sale_scope:
        raise AppError("COURSE-PRODUCT-ON-SHELF-003", "至少选择一个可售范围", 400)
    rows = (
        db.query(CourseProductSku, CourseSku)
        .join(CourseSku, CourseProductSku.sku_id == CourseSku.id)
        .filter(CourseProductSku.product_id == item.id)
        .all()
    )
    if not rows:
        raise AppError("COURSE-PRODUCT-ON-SHELF-004", "上架产品必须至少包含一个启用SKU", 400)
    for _, sku in rows:
        if sku.status != "ACTIVE":
            raise AppError("COURSE-PRODUCT-ON-SHELF-005", f"SKU「{sku.sku_name}」未启用，不能上架", 400)
        if not _sku_belongs_to_certificate(db, sku.id, item.certificate_id):
            raise AppError("COURSE-PRODUCT-ON-SHELF-006", f"SKU「{sku.sku_name}」不属于当前产品证书，不能上架", 400)


def delivery_preview(db: Session, product_id: int) -> dict:
    """Build a delivery preview from the current product SKU combination."""
    item = get_product_or_404(db, product_id)
    sku_map = product_sku_map(db, [product_id])
    steps = [
        {
            "step": 1,
            "title": "支付成功后固化订单快照",
            "description": "记录产品价格、SKU组合、交付规则，后续产品调整不影响已购权益。",
            "triggerRule": "PAY_SUCCESS",
        }
    ]
    for index, sku in enumerate(sku_map.get(product_id, []), start=2):
        steps.append(
            {
                "step": index,
                "title": sku.get("displayName") or sku["skuName"],
                "description": sku.get("displayDescription") or _delivery_description(sku["deliveryTemplate"]),
                "category": sku["category"],
                "deliveryTemplate": sku["deliveryTemplate"],
                "triggerRule": _delivery_trigger(sku["deliveryTemplate"]),
                "studentStatus": _student_status(sku["deliveryTemplate"]),
            }
        )
    return {"productId": item.id, "productName": item.product_name, "steps": steps}


def _replace_product_skus(
    db: Session,
    product_id: int,
    certificate_id: int,
    sku_items: list[ProductSkuItemRequest],
    operator_id: int | None,
) -> None:
    """Replace SKU relations for one product with strict certificate validation."""
    seen: set[int] = set()
    for item in sku_items:
        if item.sku_id in seen:
            raise AppError("COURSE-PRODUCT-SKU-DUPLICATE", "同一产品下SKU不允许重复", 400)
        seen.add(item.sku_id)
        if item.sku_item_type not in SKU_ITEM_TYPES:
            raise AppError("COURSE-PRODUCT-SKU-TYPE-001", "SKU组合项类型不正确", 400)
        sku = db.query(CourseSku).filter(CourseSku.id == item.sku_id, CourseSku.is_deleted.is_(False)).first()
        if sku is None:
            raise AppError("COURSE-PRODUCT-SKU-NOT-FOUND", "SKU不存在", 400)
        if sku.status != "ACTIVE":
            raise AppError("COURSE-PRODUCT-SKU-DISABLED", f"SKU「{sku.sku_name}」未启用，不能加入套餐", 400)
        if not _sku_belongs_to_certificate(db, sku.id, certificate_id):
            raise AppError("COURSE-PRODUCT-SKU-CERTIFICATE", f"SKU「{sku.sku_name}」不属于当前产品证书，不能加入套餐", 400)
    db.query(CourseProductSku).filter(CourseProductSku.product_id == product_id).delete(synchronize_session=False)
    for item in sku_items:
        db.add(
            CourseProductSku(
                product_id=product_id,
                sku_id=item.sku_id,
                sort=item.sort,
                quantity=item.quantity,
                limit_count=item.limit_count,
                sku_item_type=item.sku_item_type,
                rule_override=item.rule_override or {},
                display_name=normalize_text(item.display_name),
                display_description=normalize_text(item.display_description),
                is_required=item.is_required,
                status="ACTIVE",
                created_by=operator_id,
                updated_by=operator_id,
            )
        )


def _sku_belongs_to_certificate(db: Session, sku_id: int, certificate_id: int) -> bool:
    """Return whether one SKU is available under the target certificate."""
    return (
        db.query(CourseSkuCertificate.id)
        .filter(
            CourseSkuCertificate.sku_id == sku_id,
            CourseSkuCertificate.certificate_id == certificate_id,
            CourseSkuCertificate.status == "ACTIVE",
        )
        .first()
        is not None
    )


def _ensure_product_code_unique(db: Session, product_code: str, current_id: int | None = None) -> None:
    """Ensure product code is unique among active records."""
    query = db.query(CourseProduct.id).filter(
        CourseProduct.product_code == product_code.strip(),
        CourseProduct.is_deleted.is_(False),
    )
    if current_id is not None:
        query = query.filter(CourseProduct.id != current_id)
    if query.first():
        raise AppError("COURSE-PRODUCT-CODE-001", "产品编码已存在", 400)


def _delivery_trigger(delivery_template: str) -> str:
    """Return a concise trigger text for preview."""
    return {
        "IMMEDIATE_OPEN": "支付成功立即开通",
        "BEFORE_EXAM_OPEN": "按考试日期倒推开通",
        "OFFLINE_BOOKING": "支付成功生成约课权益",
        "MATERIAL_SERVICE": "支付成功生成资料任务",
        "MANUAL_SERVICE": "支付成功生成人工服务任务",
    }.get(delivery_template, "按配置规则触发")


def _delivery_description(delivery_template: str) -> str:
    """Return a student-facing delivery description for preview."""
    return {
        "IMMEDIATE_OPEN": "学员端立即可见对应课程或题库权益。",
        "BEFORE_EXAM_OPEN": "根据学员考试日期自动开通。",
        "OFFLINE_BOOKING": "学员可在排课开放后预约。",
        "MATERIAL_SERVICE": "生成资料收集或审核任务。",
        "MANUAL_SERVICE": "生成后台人工处理服务。",
    }.get(delivery_template, "按SKU交付规则处理。")


def _student_status(delivery_template: str) -> str:
    """Return a preview status shown to students."""
    return {
        "IMMEDIATE_OPEN": "OPENED",
        "BEFORE_EXAM_OPEN": "PENDING_OPEN",
        "OFFLINE_BOOKING": "BOOKABLE",
        "MATERIAL_SERVICE": "PROCESSING",
        "MANUAL_SERVICE": "PROCESSING",
    }.get(delivery_template, "PENDING")
