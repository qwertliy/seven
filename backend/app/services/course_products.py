from collections import defaultdict
from decimal import Decimal

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target, skip_audit_log
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.models.business import COrder, COrderFeeItem
from app.models.new_question_bank import NewChapter, NewQuestionBank, NewQuestionBankChapter, NewQuestionBankSubject, NewSubject
from app.models.product import CourseProduct, CourseProductFeeComponent, CourseProductSku, CourseProductSkuScope, CourseSku, CourseSkuCertificate
from app.schemas.product import (
    CourseProductCreateRequest,
    CourseProductFeeComponentRequest,
    CourseProductFeeComponentsReplaceRequest,
    CourseProductSortUpdateRequest,
    CourseProductSkuReplaceRequest,
    CourseProductSkuScopesReplaceRequest,
    CourseProductUpdateRequest,
    ProductSkuItemRequest,
)
from app.services.code_generation import (
    course_order_fee_item_code,
    course_product_code,
    course_product_fee_component_code,
    ensure_unique_code,
    pending_code,
)
from app.services.product_skus import money_to_str, normalize_text


PRODUCT_TYPES = {"STANDARD_CLASS", "SINGLE_SERVICE", "ENTERPRISE_CLASS", "BUNDLE"}
SALES_CHANNELS = {"TO_C", "TO_B", "P_ENTERPRISE"}
PRODUCT_STATUSES = {"DRAFT", "ON_SHELF", "OFF_SHELF"}
QUESTION_SCOPE_TYPES = {"ALL", "SELECTED"}
SKU_ITEM_TYPES = {"STANDARD", "GIFT"}
FEE_COMPONENT_TYPES = {"COURSE_FEE", "APPRAISAL_FEE", "MATERIAL_FEE", "SERVICE_FEE", "OTHER"}
FEE_PRICING_MODES = {"FIXED", "MANUAL", "INCLUDED"}
FEE_PAYABLE_TYPES = {"NONE", "APPRAISAL_FEE", "SUPPLIER_EXPENSE"}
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
    """Validate product enum fields and derived price rules."""
    if payload.product_type not in PRODUCT_TYPES:
        raise AppError("COURSE-PRODUCT-TYPE-001", "产品类型不正确", 400)
    if payload.sales_channel not in SALES_CHANNELS:
        raise AppError("COURSE-PRODUCT-SALES-001", "销售渠道不正确", 400)
    if payload.status not in PRODUCT_STATUSES:
        raise AppError("COURSE-PRODUCT-STATUS-001", "产品状态不正确", 400)
    if payload.original_price is not None and payload.sale_price is not None and payload.original_price < payload.sale_price:
        raise AppError("COURSE-PRODUCT-PRICE-002", "划线价不能小于销售价", 400)
    if payload.base_price is not None and payload.sale_price is not None and payload.base_price > payload.sale_price:
        raise AppError("COURSE-PRODUCT-BASE-PRICE-001", "底价不能大于销售价", 400)
    if payload.sale_scope is not None and len(payload.sale_scope) == 0:
        raise AppError("COURSE-PRODUCT-SALE-SCOPE-001", "至少选择一个可售范围", 400)


def validate_fee_component_payload(payload: CourseProductFeeComponentRequest) -> None:
    """Validate product fee component enum fields and pricing rules."""
    if payload.component_type not in FEE_COMPONENT_TYPES:
        raise AppError("COURSE-PRODUCT-FEE-TYPE-001", "费用项类型不正确", 400)
    if payload.pricing_mode not in FEE_PRICING_MODES:
        raise AppError("COURSE-PRODUCT-FEE-PRICING-001", "费用定价方式不正确", 400)
    if payload.payable_type not in FEE_PAYABLE_TYPES:
        raise AppError("COURSE-PRODUCT-FEE-PAYABLE-001", "费用应付类型不正确", 400)
    if payload.status not in {"ACTIVE", "DISABLED"}:
        raise AppError("COURSE-PRODUCT-FEE-STATUS-001", "费用项状态不正确", 400)
    if payload.amount is not None and payload.amount < 0:
        raise AppError("COURSE-PRODUCT-FEE-AMOUNT-001", "费用金额不能小于0", 400)
    if payload.payable_required and payload.payable_type == "NONE":
        raise AppError("COURSE-PRODUCT-FEE-PAYABLE-002", "需要生成应付时必须指定应付类型", 400)


def validate_required_training_fee(fee_components: list[CourseProductFeeComponentRequest]) -> None:
    """Ensure the product has one active training fee with a positive amount."""
    active_training_fees = [
        item
        for item in fee_components
        if item.component_type == "COURSE_FEE" and item.status == "ACTIVE"
    ]
    if not active_training_fees:
        raise AppError("COURSE-PRODUCT-FEE-COURSE-REQUIRED", "培训费为基础费用，必须填写", 400)
    if len(active_training_fees) > 1:
        raise AppError("COURSE-PRODUCT-FEE-COURSE-DUPLICATE", "培训费只能配置一项", 400)
    training_fee = active_training_fees[0]
    if training_fee.amount is None or Decimal(str(training_fee.amount)) <= 0:
        raise AppError("COURSE-PRODUCT-FEE-COURSE-AMOUNT", "培训费金额必须大于0", 400)


def _training_fee_amount_from_requests(fee_components: list[CourseProductFeeComponentRequest]) -> Decimal:
    """Return active training fee amount from submitted fee component requests."""
    for item in fee_components:
        if item.component_type == "COURSE_FEE" and item.status == "ACTIVE":
            return Decimal(str(item.amount or 0))
    return Decimal("0")


def _training_fee_amount_from_product(db: Session, product_id: int) -> Decimal:
    """Return active training fee amount for one persisted product."""
    row = (
        db.query(CourseProductFeeComponent.amount)
        .filter(
            CourseProductFeeComponent.product_id == product_id,
            CourseProductFeeComponent.component_type == "COURSE_FEE",
            CourseProductFeeComponent.status == "ACTIVE",
            CourseProductFeeComponent.is_deleted.is_(False),
        )
        .first()
    )
    return Decimal(str(row.amount or 0)) if row else Decimal("0")


def validate_training_base_price(base_price: object | None, training_fee_amount: Decimal) -> None:
    """Ensure training base price does not exceed the training fee amount."""
    if base_price is not None and training_fee_amount > 0 and Decimal(str(base_price)) > training_fee_amount:
        raise AppError("COURSE-PRODUCT-BASE-PRICE-002", "培训费底价不能大于培训费", 400)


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
        "legacy_class_id": item.legacy_class_id,
        "sales_channel": item.sales_channel,
        "sale_price": str(item.sale_price) if item.sale_price is not None else None,
        "base_price": str(item.base_price) if item.base_price is not None else None,
        "original_price": str(item.original_price) if item.original_price is not None else None,
        "is_agreement_price": item.is_agreement_price,
        "validity_type": item.validity_type,
        "validity_days": item.validity_days,
        "sale_scope": item.sale_scope or [],
        "delivery_summary": item.delivery_summary,
        "status": item.status,
        "sort_order": item.sort_order,
        "owner_id": item.owner_id,
        "remark": item.remark,
    }


def _fee_component_snapshot(item: CourseProductFeeComponent) -> dict[str, object | None]:
    """Return auditable product fee component fields."""
    return {
        "component_code": item.component_code,
        "component_name": item.component_name,
        "component_type": item.component_type,
        "amount": money_to_str(item.amount),
        "pricing_mode": item.pricing_mode,
        "revenue_included": item.revenue_included,
        "commission_included": item.commission_included,
        "refundable": item.refundable,
        "payable_required": item.payable_required,
        "payable_type": item.payable_type,
        "payee_type": item.payee_type,
        "payee_id": item.payee_id,
        "payee_name": item.payee_name,
        "payee_snapshot": item.payee_snapshot or {},
        "sort": item.sort,
        "status": item.status,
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
        ("legacy_class_id", "旧系统class_class_id", None),
        ("sales_channel", "销售渠道", SALES_CHANNEL_LABELS),
        ("sale_price", "销售价", None),
        ("base_price", "底价", None),
        ("original_price", "划线价", None),
        ("is_agreement_price", "是否协议价", None),
        ("validity_type", "有效期类型", None),
        ("validity_days", "有效期天数", None),
        ("sale_scope", "可售范围", None),
        ("delivery_summary", "交付说明", None),
        ("status", "状态", PRODUCT_STATUS_LABELS),
        ("sort_order", "排序", None),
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


def _fee_component_summary(fee_components: list[CourseProductFeeComponentRequest]) -> str:
    """Return a compact fee component summary for audit content."""
    if not fee_components:
        return "无费用构成"
    return "、".join(item.component_name for item in fee_components)


def _decimal_text(value: object | None) -> str:
    """Normalize numeric values for no-op comparison."""
    if value is None or value == "":
        return ""
    return str(Decimal(str(value)).normalize())


def _normalize_sku_request(item: ProductSkuItemRequest) -> dict[str, object | None]:
    """Normalize a product SKU request for no-op comparison."""
    return {
        "sku_id": item.sku_id,
        "sort": item.sort,
        "quantity": item.quantity,
        "limit_count": item.limit_count,
        "sku_item_type": item.sku_item_type,
        "rule_override": item.rule_override or {},
        "display_name": normalize_text(item.display_name),
        "display_description": normalize_text(item.display_description),
        "is_required": item.is_required,
    }


def _normalize_sku_row(item: CourseProductSku) -> dict[str, object | None]:
    """Normalize a product SKU relation for no-op comparison."""
    return {
        "sku_id": item.sku_id,
        "sort": item.sort,
        "quantity": item.quantity,
        "limit_count": item.limit_count,
        "sku_item_type": item.sku_item_type,
        "rule_override": item.rule_override or {},
        "display_name": normalize_text(item.display_name),
        "display_description": normalize_text(item.display_description),
        "is_required": item.is_required,
    }


def _normalize_fee_request(item: CourseProductFeeComponentRequest) -> dict[str, object | None]:
    """Normalize a product fee component request for no-op comparison."""
    return {
        "component_code": normalize_text(item.component_code),
        "component_name": item.component_name.strip(),
        "component_type": item.component_type,
        "amount": _decimal_text(item.amount),
        "pricing_mode": item.pricing_mode,
        "revenue_included": item.revenue_included,
        "commission_included": item.commission_included,
        "refundable": item.refundable,
        "payable_required": item.payable_required,
        "payable_type": item.payable_type,
        "payout_limit": item.payout_limit if item.component_type == "APPRAISAL_FEE" else 1,
        "payee_type": normalize_text(item.payee_type),
        "payee_id": item.payee_id,
        "payee_name": normalize_text(item.payee_name),
        "payee_snapshot": item.payee_snapshot or {},
        "sort": item.sort,
        "status": item.status,
        "remark": normalize_text(item.remark),
    }


def _normalize_fee_row(item: CourseProductFeeComponent) -> dict[str, object | None]:
    """Normalize a product fee component row for no-op comparison."""
    return {
        "component_code": normalize_text(item.component_code),
        "component_name": item.component_name.strip(),
        "component_type": item.component_type,
        "amount": _decimal_text(item.amount),
        "pricing_mode": item.pricing_mode,
        "revenue_included": item.revenue_included,
        "commission_included": item.commission_included,
        "refundable": item.refundable,
        "payable_required": item.payable_required,
        "payable_type": item.payable_type,
        "payout_limit": item.payout_limit if item.component_type == "APPRAISAL_FEE" else 1,
        "payee_type": normalize_text(item.payee_type),
        "payee_id": item.payee_id,
        "payee_name": normalize_text(item.payee_name),
        "payee_snapshot": item.payee_snapshot or {},
        "sort": item.sort,
        "status": item.status,
        "remark": normalize_text(item.remark),
    }


def _audit_product(item: CourseProduct, content: str, diff_data: list[dict[str, str]] | None = None) -> None:
    """Set operation audit for one product record."""
    set_audit_target("education_course_product", item.id, item.product_name)
    set_audit_content(content)
    if diff_data is not None:
        set_audit_diff(diff_data)


def _audit_fee_component(item: CourseProductFeeComponent, content: str, diff_data: list[dict[str, str]] | None = None) -> None:
    """Set operation audit for one product fee component."""
    set_audit_target("education_course_product_fee_component", item.id, item.component_name)
    set_audit_content(content)
    if diff_data is not None:
        set_audit_diff(diff_data)


def _set_product_code(db: Session, item: CourseProduct) -> None:
    """Assign a system-generated readable code to a course product."""
    candidate = course_product_code(None, item.product_type, item.sales_channel, item.id)
    item.product_code = ensure_unique_code(db, CourseProduct, "product_code", candidate, item.id)


def _set_fee_component_code(db: Session, item: CourseProductFeeComponent) -> None:
    """Assign a system-generated readable code to one fee component."""
    candidate = course_product_fee_component_code(item.id)
    item.component_code = ensure_unique_code(db, CourseProductFeeComponent, "component_code", candidate, item.id)


def _apply_fee_component_payload(
    row: CourseProductFeeComponent,
    item: CourseProductFeeComponentRequest,
    operator_id: int | None,
) -> None:
    """Apply submitted fee component fields to a persisted row."""
    row.component_name = item.component_name.strip()
    row.component_type = item.component_type
    row.amount = item.amount
    row.pricing_mode = item.pricing_mode
    row.revenue_included = item.revenue_included
    row.commission_included = item.commission_included
    row.refundable = item.refundable
    row.payable_required = item.payable_required
    row.payable_type = item.payable_type
    row.payout_limit = item.payout_limit if item.component_type == "APPRAISAL_FEE" else 1
    row.payee_type = normalize_text(item.payee_type)
    row.payee_id = item.payee_id
    row.payee_name = normalize_text(item.payee_name)
    row.payee_snapshot = item.payee_snapshot or {}
    row.sort = item.sort
    row.status = item.status
    row.is_deleted = False
    row.updated_by = operator_id
    row.remark = normalize_text(item.remark)


def sync_product_sale_price_from_fee_components(
    product: CourseProduct,
    fee_components: list[CourseProductFeeComponent],
) -> Decimal:
    """Update product sale price from active fee component amount total."""
    total_amount = sum(
        (Decimal(str(item.amount or 0)) for item in fee_components if item.status == "ACTIVE" and not item.is_deleted),
        Decimal("0"),
    )
    product.sale_price = total_amount
    return total_amount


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
        "questionScopeType": sku.question_scope_type,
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


def product_order_count_map(db: Session, product_ids: list[int]) -> dict[int, int]:
    """Return non-deleted order counts grouped by product id."""
    if not product_ids:
        return {}
    rows = (
        db.query(COrder.product_id, func.count(COrder.id))
        .filter(
            COrder.product_id.in_(product_ids),
            COrder.is_deleted.is_(False),
        )
        .group_by(COrder.product_id)
        .all()
    )
    return {int(product_id): int(order_count) for product_id, order_count in rows if product_id is not None}


def serialize_product(
    item: CourseProduct,
    certificate_name: str | None = None,
    sku_items: list[dict] | None = None,
    fee_components: list[dict] | None = None,
    order_count: int = 0,
) -> dict:
    """Serialize one course product."""
    return {
        "id": item.id,
        "productCode": item.product_code,
        "productName": item.product_name,
        "certificateId": item.certificate_id,
        "certificateName": certificate_name,
        "productType": item.product_type,
        "classTag": item.class_tag,
        "legacyClassId": item.legacy_class_id,
        "salesChannel": item.sales_channel,
        "salePrice": money_to_str(item.sale_price),
        "basePrice": money_to_str(item.base_price),
        "originalPrice": money_to_str(item.original_price),
        "isAgreementPrice": item.is_agreement_price,
        "validityType": item.validity_type,
        "validityDays": item.validity_days,
        "saleScope": item.sale_scope or [],
        "deliverySummary": item.delivery_summary,
        "status": item.status,
        "sortOrder": item.sort_order,
        "orderCount": order_count,
        "ownerId": item.owner_id,
        "remark": item.remark,
        "skuItems": sku_items or [],
        "feeComponents": fee_components or [],
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def serialize_product_sku_scope(scope: CourseProductSkuScope, bank: NewQuestionBank | None = None) -> dict:
    """Serialize one product question-bank scope."""
    return {
        "id": scope.id,
        "productSkuId": scope.product_sku_id,
        "questionBankId": scope.question_bank_id,
        "questionBankName": bank.bank_name if bank else None,
        "subjectScopeType": scope.subject_scope_type,
        "subjectIds": scope.subject_ids or [],
        "chapterScopeType": scope.chapter_scope_type,
        "chapterIds": scope.chapter_ids or [],
        "status": scope.status,
        "remark": scope.remark,
    }


def list_product_sku_scopes(db: Session, product_id: int) -> list[dict]:
    """List question-bank scopes configured for one product."""
    rows = (
        db.query(CourseProductSkuScope, NewQuestionBank)
        .join(NewQuestionBank, CourseProductSkuScope.question_bank_id == NewQuestionBank.id)
        .join(CourseProductSku, CourseProductSkuScope.product_sku_id == CourseProductSku.id)
        .filter(CourseProductSku.product_id == product_id, CourseProductSkuScope.status == "ACTIVE")
        .order_by(CourseProductSku.id.asc())
        .all()
    )
    return [serialize_product_sku_scope(scope, bank) for scope, bank in rows]


def question_bank_options(db: Session, certificate_id: int) -> list[dict]:
    """Return active question banks and their current subject/chapter options."""
    banks = db.query(NewQuestionBank).filter(
        NewQuestionBank.certificate_id == certificate_id,
        NewQuestionBank.status == "ACTIVE",
        NewQuestionBank.is_deleted.is_(False),
    ).order_by(NewQuestionBank.is_default.desc(), NewQuestionBank.id.desc()).all()
    result: list[dict] = []
    for bank in banks:
        subject_rows = (
            db.query(NewSubject)
            .join(NewQuestionBankSubject, NewQuestionBankSubject.subject_id == NewSubject.id)
            .filter(NewQuestionBankSubject.bank_id == bank.id, NewSubject.is_deleted.is_(False), NewSubject.status == "ACTIVE")
            .order_by(NewSubject.sort.asc(), NewSubject.id.asc())
            .all()
        )
        chapter_rows = (
            db.query(NewChapter)
            .join(NewQuestionBankChapter, NewQuestionBankChapter.chapter_id == NewChapter.id)
            .filter(NewQuestionBankChapter.bank_id == bank.id, NewChapter.is_deleted.is_(False), NewChapter.status == "ACTIVE")
            .order_by(NewChapter.sort.asc(), NewChapter.id.asc())
            .all()
        )
        result.append({
            "id": bank.id,
            "bankName": bank.bank_name,
            "bankCode": bank.bank_code,
            "isDefault": bank.is_default,
            "subjects": [{"id": item.id, "name": item.subject_name} for item in subject_rows],
            "chapters": [{"id": item.id, "subjectId": item.subject_id, "name": item.chapter_name} for item in chapter_rows],
        })
    return result


def replace_product_sku_scopes(db: Session, product_id: int, payload: CourseProductSkuScopesReplaceRequest, operator_id: int | None = None) -> list[dict]:
    """Replace dynamic question-bank scopes for a product."""
    product = get_product_or_404(db, product_id)
    sku_rows = {row.id: row for row in db.query(CourseProductSku).filter(CourseProductSku.product_id == product_id).all()}
    seen: set[int] = set()
    new_rows: list[CourseProductSkuScope] = []
    for item in payload.scopes:
        if item.product_sku_id in seen:
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-DUPLICATE", "同一服务项只能配置一条题库权益范围", 400)
        seen.add(item.product_sku_id)
        product_sku = sku_rows.get(item.product_sku_id)
        if product_sku is None:
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-SKU-001", "产品服务项不存在", 400)
        sku = db.query(CourseSku).filter(CourseSku.id == product_sku.sku_id, CourseSku.is_deleted.is_(False)).first()
        if sku is None or sku.category != "QUESTION_BANK":
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-SKU-002", "只有题库权限SKU可以配置题库范围", 400)
        if sku.question_scope_type not in {"NORMAL", "SPRINT", "BOTH"}:
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-SKU-003", f"SKU「{sku.sku_name}」未配置题目范围类型", 400)
        if item.subject_scope_type not in QUESTION_SCOPE_TYPES or item.chapter_scope_type not in QUESTION_SCOPE_TYPES:
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-TYPE", "科目和章节范围类型不正确", 400)
        bank = db.query(NewQuestionBank).filter(
            NewQuestionBank.id == item.question_bank_id,
            NewQuestionBank.certificate_id == product.certificate_id,
            NewQuestionBank.is_deleted.is_(False),
            NewQuestionBank.status == "ACTIVE",
        ).first()
        if bank is None:
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-BANK", "题库不存在、已停用或不属于产品证书", 400)
        subject_ids = sorted(set(item.subject_ids)) if item.subject_scope_type == "SELECTED" else []
        chapter_ids = sorted(set(item.chapter_ids)) if item.chapter_scope_type == "SELECTED" else []
        if item.subject_scope_type == "SELECTED" and not subject_ids:
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-SUBJECT", "指定科目时至少选择一个科目", 400)
        if item.chapter_scope_type == "SELECTED" and not chapter_ids:
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-CHAPTER", "指定章节时至少选择一个章节", 400)
        bank_subject_ids = {
            row[0]
            for row in db.query(NewQuestionBankSubject.subject_id)
            .join(NewSubject, NewQuestionBankSubject.subject_id == NewSubject.id)
            .filter(NewQuestionBankSubject.bank_id == bank.id, NewSubject.is_deleted.is_(False), NewSubject.status == "ACTIVE")
            .all()
        }
        if not set(subject_ids).issubset(bank_subject_ids):
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-SUBJECT", "指定科目不属于当前题库", 400)
        bank_chapter_rows = db.query(NewChapter.id, NewChapter.subject_id).join(
            NewQuestionBankChapter, NewQuestionBankChapter.chapter_id == NewChapter.id
        ).filter(NewQuestionBankChapter.bank_id == bank.id, NewChapter.is_deleted.is_(False), NewChapter.status == "ACTIVE").all()
        bank_chapters = {row[0]: row[1] for row in bank_chapter_rows}
        if not set(chapter_ids).issubset(bank_chapters):
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-CHAPTER", "指定章节不属于当前题库", 400)
        if item.subject_scope_type == "SELECTED" and any(bank_chapters[chapter_id] not in set(subject_ids) for chapter_id in chapter_ids):
            raise AppError("COURSE-PRODUCT-QUESTION-SCOPE-MISMATCH", "指定章节必须属于已选择的科目", 400)
        new_rows.append(CourseProductSkuScope(
            product_sku_id=item.product_sku_id,
            question_bank_id=bank.id,
            subject_scope_type=item.subject_scope_type,
            subject_ids=subject_ids,
            chapter_scope_type=item.chapter_scope_type,
            chapter_ids=chapter_ids,
            status=item.status,
            created_by=operator_id,
            updated_by=operator_id,
            remark=normalize_text(item.remark),
        ))
    db.query(CourseProductSkuScope).filter(CourseProductSkuScope.product_sku_id.in_(list(sku_rows))).delete(synchronize_session=False) if sku_rows else None
    db.add_all(new_rows)
    product.updated_by = operator_id
    db.add(product)
    _audit_product(product, f"修改产品【{product.product_name}】题库权益范围", [{"field": "question_bank_scopes", "fieldName": "题库权益范围", "oldValue": "已配置", "newValue": f"{len(new_rows)}项"}])
    db.commit()
    return list_product_sku_scopes(db, product_id)


def list_products(
    db: Session,
    keyword: str | None = None,
    certificate_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    product_type: str | None = None,
    sales_channel: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
    sort_by: str | None = None,
    sort_order: str | None = None,
) -> tuple[list[CourseProduct], int]:
    """List course products with backend filters and pagination."""
    query = db.query(CourseProduct).filter(CourseProduct.is_deleted.is_(False))
    needs_certificate_filter = any(
        value is not None
        for value in (work_type_id, work_level_id, work_direction_id)
    )
    if needs_certificate_filter:
        query = query.join(Certificate, CourseProduct.certificate_id == Certificate.id).filter(
            Certificate.is_deleted.is_(False),
        )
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
    if work_type_id is not None:
        query = query.filter(Certificate.work_type_id == work_type_id)
    if work_level_id is not None:
        query = query.filter(Certificate.work_level_id == work_level_id)
    if work_direction_id is not None:
        query = query.filter(Certificate.work_direction_id == work_direction_id)
    if product_type:
        query = query.filter(CourseProduct.product_type == product_type)
    if sales_channel:
        query = query.filter(CourseProduct.sales_channel == sales_channel)
    if status:
        query = query.filter(CourseProduct.status == status)
    total = query.count()
    normalized_sort_order = (sort_order or "").lower()
    is_ascending = normalized_sort_order in {"asc", "ascend", "ascending"}
    if sort_by == "orderCount":
        order_count_subquery = (
            db.query(
                COrder.product_id.label("product_id"),
                func.count(COrder.id).label("order_count"),
            )
            .filter(COrder.product_id.isnot(None), COrder.is_deleted.is_(False))
            .group_by(COrder.product_id)
            .subquery()
        )
        order_count_column = func.coalesce(order_count_subquery.c.order_count, 0)
        query = query.outerjoin(order_count_subquery, order_count_subquery.c.product_id == CourseProduct.id)
        primary_order = order_count_column.asc() if is_ascending else order_count_column.desc()
        order_by = [primary_order, CourseProduct.sort_order.desc(), CourseProduct.created_at.desc(), CourseProduct.id.desc()]
    elif sort_by == "sortOrder":
        primary_order = CourseProduct.sort_order.asc() if is_ascending else CourseProduct.sort_order.desc()
        order_by = [primary_order, CourseProduct.created_at.desc(), CourseProduct.id.desc()]
    else:
        order_by = [CourseProduct.created_at.desc(), CourseProduct.id.desc()]
    rows = (
        query.order_by(*order_by)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def get_product_stats(db: Session) -> dict:
    """Return course product list summary statistics."""
    base_query = db.query(CourseProduct).filter(CourseProduct.is_deleted.is_(False))
    available_sku_count = db.query(CourseSku).filter(CourseSku.is_deleted.is_(False), CourseSku.status == "ACTIVE").count()
    fee_component_count = db.query(CourseProductFeeComponent).filter(CourseProductFeeComponent.is_deleted.is_(False)).count()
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
        "feeComponent": fee_component_count,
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
            CourseProduct.sort_order.desc(),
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


def _get_fee_component_or_404(db: Session, component_id: int) -> CourseProductFeeComponent:
    """Fetch one non-deleted product fee component or raise a 404 error."""
    item = (
        db.query(CourseProductFeeComponent)
        .filter(CourseProductFeeComponent.id == component_id, CourseProductFeeComponent.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("COURSE-PRODUCT-FEE-NOT-FOUND", "费用构成不存在", 404)
    return item


def serialize_fee_component(item: CourseProductFeeComponent) -> dict:
    """Serialize one product fee component."""
    return {
        "id": item.id,
        "productId": item.product_id,
        "componentCode": item.component_code,
        "componentName": item.component_name,
        "componentType": item.component_type,
        "amount": money_to_str(item.amount),
        "pricingMode": item.pricing_mode,
        "revenueIncluded": item.revenue_included,
        "commissionIncluded": item.commission_included,
        "refundable": item.refundable,
        "payableRequired": item.payable_required,
        "payableType": item.payable_type,
        "payoutLimit": item.payout_limit,
        "payeeType": item.payee_type,
        "payeeId": item.payee_id,
        "payeeName": item.payee_name,
        "payeeSnapshot": item.payee_snapshot or {},
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def serialize_order_fee_item(item: COrderFeeItem) -> dict:
    """Serialize one order fee snapshot item."""
    return {
        "id": item.id,
        "orderId": item.order_id,
        "productId": item.product_id,
        "sourceComponentId": item.source_component_id,
        "componentCode": item.component_code,
        "componentName": item.component_name,
        "componentType": item.component_type,
        "amount": money_to_str(item.amount),
        "paidAmount": money_to_str(item.paid_amount),
        "refundedAmount": money_to_str(item.refunded_amount),
        "revenueIncluded": item.revenue_included,
        "commissionIncluded": item.commission_included,
        "refundable": item.refundable,
        "payableRequired": item.payable_required,
        "payableType": item.payable_type,
        "payableStatus": item.payable_status,
        "payableBizType": item.payable_biz_type,
        "payableBizId": item.payable_biz_id,
        "payoutLimit": item.payout_limit,
        "payoutCount": item.payout_count,
        "payoutStatus": item.payout_status,
        "lastAppraisalApplicationId": item.last_appraisal_application_id,
        "lastPaidAt": item.last_paid_at.isoformat() if item.last_paid_at else None,
        "payeeType": item.payee_type,
        "payeeId": item.payee_id,
        "payeeName": item.payee_name,
        "payeeSnapshot": item.payee_snapshot or {},
        "snapshotJson": item.snapshot_json or {},
        "ownerId": item.owner_id,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def fee_component_map(db: Session, product_ids: list[int]) -> dict[int, list[dict]]:
    """Return product fee components grouped by product id."""
    if not product_ids:
        return {}
    rows = (
        db.query(CourseProductFeeComponent)
        .filter(CourseProductFeeComponent.product_id.in_(product_ids), CourseProductFeeComponent.is_deleted.is_(False))
        .order_by(CourseProductFeeComponent.sort.asc(), CourseProductFeeComponent.id.asc())
        .all()
    )
    grouped: dict[int, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row.product_id].append(serialize_fee_component(row))
    return grouped


def order_fee_item_map(db: Session, order_ids: list[int]) -> dict[int, list[dict]]:
    """Return order fee snapshot items grouped by order id."""
    if not order_ids:
        return {}
    rows = (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id.in_(order_ids), COrderFeeItem.is_deleted.is_(False))
        .order_by(COrderFeeItem.id.asc())
        .all()
    )
    grouped: dict[int, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row.order_id].append(serialize_order_fee_item(row))
    return grouped


def list_fee_components(db: Session, product_id: int) -> list[CourseProductFeeComponent]:
    """List fee components under one product."""
    get_product_or_404(db, product_id)
    return (
        db.query(CourseProductFeeComponent)
        .filter(
            CourseProductFeeComponent.product_id == product_id,
            CourseProductFeeComponent.is_deleted.is_(False),
        )
        .order_by(CourseProductFeeComponent.sort.asc(), CourseProductFeeComponent.id.asc())
        .all()
    )


def _replace_fee_components_without_commit(
    db: Session,
    product: CourseProduct,
    fee_components: list[CourseProductFeeComponentRequest],
    operator_id: int | None = None,
) -> list[CourseProductFeeComponent]:
    """Replace fee components for one product without committing the transaction."""
    seen_codes: set[str] = set()
    for item in fee_components:
        validate_fee_component_payload(item)
        code = item.component_code.strip() if item.component_code else ""
        if code and code in seen_codes:
            raise AppError("COURSE-PRODUCT-FEE-DUPLICATE", "同一产品下费用编码不允许重复", 400)
        if code:
            seen_codes.add(code)
    validate_required_training_fee(fee_components)
    existing_rows = db.query(CourseProductFeeComponent).filter(CourseProductFeeComponent.product_id == product.id).all()
    existing_by_code = {row.component_code: row for row in existing_rows}
    for row in existing_rows:
        row.is_deleted = True
        row.updated_by = operator_id
        db.add(row)
    created: list[CourseProductFeeComponent] = []
    for item in fee_components:
        input_code = item.component_code.strip() if item.component_code else ""
        row = existing_by_code.get(input_code) if input_code else None
        if row is None:
            row = CourseProductFeeComponent(
                product_id=product.id,
                component_code=pending_code(),
                created_by=operator_id,
            )
            _apply_fee_component_payload(row, item, operator_id)
            db.add(row)
            db.flush()
            if input_code:
                row.component_code = ensure_unique_code(db, CourseProductFeeComponent, "component_code", input_code, row.id)
            else:
                _set_fee_component_code(db, row)
        else:
            _apply_fee_component_payload(row, item, operator_id)
        db.add(row)
        created.append(row)
    sync_product_sale_price_from_fee_components(product, created)
    product.updated_by = operator_id
    db.add(product)
    return created


def replace_fee_components(
    db: Session,
    product_id: int,
    payload: CourseProductFeeComponentsReplaceRequest,
    operator_id: int | None = None,
) -> list[CourseProductFeeComponent]:
    """Replace fee components under one product and sync product sale price."""
    product = get_product_or_404(db, product_id)
    validate_training_base_price(product.base_price, _training_fee_amount_from_requests(payload.fee_components))
    existing_components = (
        db.query(CourseProductFeeComponent)
        .filter(
            CourseProductFeeComponent.product_id == product_id,
            CourseProductFeeComponent.is_deleted.is_(False),
        )
        .order_by(CourseProductFeeComponent.sort.asc(), CourseProductFeeComponent.id.asc())
        .all()
    )
    before_summary = "、".join(item.component_name for item in existing_components) or "无费用构成"
    after_summary = _fee_component_summary(payload.fee_components)
    if [_normalize_fee_row(item) for item in existing_components] == [
        _normalize_fee_request(item) for item in payload.fee_components
    ]:
        skip_audit_log()
        return existing_components
    created = _replace_fee_components_without_commit(db, product, payload.fee_components, operator_id)
    _audit_product(
        product,
        f"修改产品【{product.product_name}】费用构成，由【{before_summary}】调整为【{after_summary}】",
        [
            {
                "field": "fee_components",
                "fieldName": "费用构成",
                "oldValue": before_summary,
                "newValue": after_summary,
            }
        ],
    )
    db.commit()
    db.refresh(product)
    for item in created:
        db.refresh(item)
    return created


def create_product(db: Session, payload: CourseProductCreateRequest, operator_id: int | None = None) -> CourseProduct:
    """Create a course product and optional SKU combination."""
    validate_product_payload(payload)
    validate_required_training_fee(payload.fee_components)
    validate_training_base_price(payload.base_price, _training_fee_amount_from_requests(payload.fee_components))
    certificate = ensure_certificate_exists(db, payload.certificate_id)
    item = CourseProduct(
        product_code=pending_code(),
        product_name=payload.product_name.strip(),
        certificate_id=payload.certificate_id,
        product_type=payload.product_type,
        class_tag=normalize_text(payload.class_tag),
        sales_channel=payload.sales_channel,
        sale_price=payload.sale_price,
        base_price=payload.base_price,
        original_price=payload.original_price,
        is_agreement_price=payload.is_agreement_price,
        validity_type=normalize_text(payload.validity_type),
        validity_days=payload.validity_days,
        sale_scope=payload.sale_scope or [],
        delivery_summary=normalize_text(payload.delivery_summary),
        status=payload.status,
        sort_order=payload.sort_order or 0,
        owner_id=payload.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark=normalize_text(payload.remark),
    )
    db.add(item)
    db.flush()
    item.legacy_class_id = item.id
    _set_product_code(db, item)
    _replace_product_skus(db, item.id, item.certificate_id, payload.sku_items, operator_id)
    fee_components = _replace_fee_components_without_commit(db, item, payload.fee_components, operator_id)
    sync_product_sale_price_from_fee_components(item, fee_components)
    _audit_product(
        item,
        f"新增产品【{item.product_name}】并配置SKU组合【{_product_sku_summary(payload.sku_items)}】",
        _product_change_diff({}, _product_snapshot(item)),
    )
    db.commit()
    db.refresh(item)
    return item


def ensure_product_fee_snapshot(
    db: Session,
    order: COrder,
    operator_id: int | None = None,
    selected_component_ids: set[int] | None = None,
    training_fee_amount: float | None = None,
) -> list[COrderFeeItem]:
    """Create or refresh order fee snapshot rows from product fee components."""
    existing = (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False))
        .all()
    )
    if existing:
        revenue_amount = sum((Decimal(str(row.amount)) for row in existing if row.revenue_included), Decimal("0"))
        commission_amount = sum((Decimal(str(row.amount)) for row in existing if row.commission_included), Decimal("0"))
        order.revenue_amount = float(revenue_amount)
        order.commission_base_amount = float(commission_amount)
        db.add(order)
        return existing
    components = list_fee_components(db, order.product_id) if order.product_id else []
    components = [component for component in components if component.status == "ACTIVE"]
    if selected_component_ids is not None:
        components = [
            component
            for component in components
            if component.component_type == "COURSE_FEE" or component.id in selected_component_ids
        ]
    created: list[COrderFeeItem] = []
    if not components:
        component = COrderFeeItem(
            order_id=order.id,
            product_id=order.product_id,
            source_component_id=None,
            component_code="DEFAULTCOURSEFEE",
            component_name="培训费",
            component_type="COURSE_FEE",
            amount=order.amount,
            paid_amount=0,
            refunded_amount=0,
            revenue_included=True,
            commission_included=True,
            refundable=True,
            payable_required=False,
            payable_type="NONE",
            payable_status="NONE",
            payout_limit=1,
            payout_count=0,
            payout_status="NONE",
            owner_id=order.owner_id,
            created_by=operator_id or order.created_by,
            updated_by=operator_id or order.updated_by,
            snapshot_json={
                "source": "fallback",
                "orderAmount": money_to_str(order.amount),
            },
        )
        db.add(component)
        db.flush()
        if component.component_code == "DEFAULTCOURSEFEE":
            component.component_code = ensure_unique_code(db, COrderFeeItem, "component_code", course_order_fee_item_code(component.id), component.id)
        created.append(component)
    else:
        for component_row in components:
            amount = component_row.amount if component_row.amount is not None else order.amount
            if component_row.component_type == "COURSE_FEE" and training_fee_amount is not None:
                amount = training_fee_amount
            fee_item = COrderFeeItem(
                order_id=order.id,
                product_id=order.product_id,
                source_component_id=component_row.id,
                component_code=component_row.component_code,
                component_name=component_row.component_name,
                component_type=component_row.component_type,
                amount=amount,
                paid_amount=0,
                refunded_amount=0,
                revenue_included=component_row.revenue_included,
                commission_included=component_row.commission_included,
                refundable=component_row.refundable,
                payable_required=component_row.payable_required,
                payable_type=component_row.payable_type,
                payable_status="PENDING" if component_row.payable_required else "NONE",
                payout_limit=component_row.payout_limit if component_row.component_type == "APPRAISAL_FEE" else 1,
                payout_count=0,
                payout_status="NONE",
                payee_type=component_row.payee_type,
                payee_id=component_row.payee_id,
                payee_name=component_row.payee_name,
                payee_snapshot=component_row.payee_snapshot or {},
                owner_id=order.owner_id,
                created_by=operator_id or order.created_by,
                updated_by=operator_id or order.updated_by,
                snapshot_json={
                    "sourceComponentId": component_row.id,
                    "componentCode": component_row.component_code,
                    "componentName": component_row.component_name,
                    "componentType": component_row.component_type,
                    "pricingMode": component_row.pricing_mode,
                    "revenueIncluded": component_row.revenue_included,
                    "commissionIncluded": component_row.commission_included,
                    "refundable": component_row.refundable,
                    "payableRequired": component_row.payable_required,
                    "payableType": component_row.payable_type,
                    "payoutLimit": component_row.payout_limit if component_row.component_type == "APPRAISAL_FEE" else 1,
                },
            )
            db.add(fee_item)
            db.flush()
            created.append(fee_item)
    revenue_amount = sum((Decimal(str(row.amount)) for row in created if row.revenue_included), Decimal("0"))
    commission_amount = sum((Decimal(str(row.amount)) for row in created if row.commission_included), Decimal("0"))
    order.revenue_amount = float(revenue_amount)
    order.commission_base_amount = float(commission_amount)
    db.add(order)
    return created


def sync_order_fee_item_payments(db: Session, order: COrder) -> None:
    """Synchronize order fee item paid amounts after order payment."""
    if order.payment_status != "PAID":
        return
    rows = (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False))
        .all()
    )
    for row in rows:
        row.paid_amount = row.amount
        row.updated_by = order.updated_by
        db.add(row)


def sync_order_fee_item_refunds(db: Session, order: COrder) -> None:
    """Synchronize order fee item refunded amounts from the order refund state."""
    rows = (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False))
        .all()
    )
    if not rows:
        return
    refunded_amount = Decimal(str(order.refunded_amount or 0))
    total_amount = sum((Decimal(str(row.amount)) for row in rows), Decimal("0"))
    if total_amount <= 0:
        return
    remaining_refund = refunded_amount
    for index, row in enumerate(rows):
        row_amount = Decimal(str(row.amount))
        if index == len(rows) - 1:
            allocated = remaining_refund
        else:
            allocated = min(remaining_refund, row_amount)
        allocated = max(Decimal("0"), allocated)
        row.refunded_amount = float(allocated)
        remaining_refund -= allocated
        row.updated_by = order.updated_by
        db.add(row)


def _normalize_fee_component_amounts(component: CourseProductFeeComponent) -> None:
    """Fill nullable numeric defaults for a fee component record."""
    if component.amount is None:
        component.amount = 0


def update_product(db: Session, product_id: int, payload: CourseProductUpdateRequest, operator_id: int | None = None) -> CourseProduct:
    """Update course product base information."""
    validate_product_payload(payload)
    certificate = ensure_certificate_exists(db, payload.certificate_id)
    item = get_product_or_404(db, product_id)
    validate_training_base_price(payload.base_price, _training_fee_amount_from_product(db, product_id))
    before = _product_snapshot(item)
    if item.certificate_id != payload.certificate_id:
        db.query(CourseProductSkuScope).filter(
            CourseProductSkuScope.product_sku_id.in_(
                db.query(CourseProductSku.id).filter(CourseProductSku.product_id == item.id)
            )
        ).delete(synchronize_session=False)
        db.query(CourseProductSku).filter(CourseProductSku.product_id == item.id).delete(synchronize_session=False)
    item.product_name = payload.product_name.strip()
    item.certificate_id = payload.certificate_id
    item.product_type = payload.product_type
    item.class_tag = normalize_text(payload.class_tag)
    item.sales_channel = payload.sales_channel
    item.base_price = payload.base_price
    item.original_price = payload.original_price
    item.is_agreement_price = payload.is_agreement_price
    item.validity_type = normalize_text(payload.validity_type)
    item.validity_days = payload.validity_days
    item.sale_scope = payload.sale_scope or []
    item.delivery_summary = normalize_text(payload.delivery_summary)
    item.status = payload.status
    if payload.sort_order is not None:
        item.sort_order = payload.sort_order
    item.owner_id = payload.owner_id
    item.updated_by = operator_id
    item.remark = normalize_text(payload.remark)
    _set_product_code(db, item)
    changes = _product_change_diff(before, _product_snapshot(item))
    if not changes:
        db.rollback()
        skip_audit_log()
        db.refresh(item)
    else:
        _audit_product(
            item,
            f"修改产品【{item.product_name}】"
            + "；".join([f"{change['fieldName']}由【{change['oldValue']}】改为【{change['newValue']}】" for change in changes]),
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
    existing_sku_rows = (
        db.query(CourseProductSku)
        .filter(CourseProductSku.product_id == product_id)
        .order_by(CourseProductSku.sort.asc(), CourseProductSku.id.asc())
        .all()
    )
    before_summary = _product_sku_summary(
        [
            ProductSkuItemRequest(
                skuId=row.sku_id,
                sort=row.sort,
                quantity=row.quantity,
                limitCount=row.limit_count,
                skuItemType=row.sku_item_type,
                ruleOverride=row.rule_override,
                displayName=row.display_name,
                displayDescription=row.display_description,
                isRequired=row.is_required,
            )
            for row in existing_sku_rows
        ]
    )
    if [_normalize_sku_row(row) for row in existing_sku_rows] == [
        _normalize_sku_request(row) for row in payload.sku_items
    ]:
        skip_audit_log()
        return item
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
    certificate = ensure_certificate_exists(db, source.certificate_id)
    copied = CourseProduct(
        product_code=pending_code(),
        product_name=f"{source.product_name} 副本",
        certificate_id=source.certificate_id,
        product_type=source.product_type,
        class_tag=source.class_tag,
        sales_channel=source.sales_channel,
        sale_price=source.sale_price,
        base_price=source.base_price,
        original_price=source.original_price,
        is_agreement_price=source.is_agreement_price,
        validity_type=source.validity_type,
        validity_days=source.validity_days,
        sale_scope=source.sale_scope or [],
        delivery_summary=source.delivery_summary,
        status="DRAFT",
        sort_order=source.sort_order,
        owner_id=source.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark=source.remark,
    )
    db.add(copied)
    db.flush()
    copied.legacy_class_id = copied.id
    _set_product_code(db, copied)
    rows = db.query(CourseProductSku).filter(CourseProductSku.product_id == source.id).all()
    for row in rows:
        copied_sku = CourseProductSku(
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
        db.add(copied_sku)
        db.flush()
        source_scope = db.query(CourseProductSkuScope).filter(CourseProductSkuScope.product_sku_id == row.id).first()
        if source_scope is not None:
            db.add(CourseProductSkuScope(
                product_sku_id=copied_sku.id,
                question_bank_id=source_scope.question_bank_id,
                subject_scope_type=source_scope.subject_scope_type,
                subject_ids=source_scope.subject_ids or [],
                chapter_scope_type=source_scope.chapter_scope_type,
                chapter_ids=source_scope.chapter_ids or [],
                status=source_scope.status,
                created_by=operator_id,
                updated_by=operator_id,
                remark=source_scope.remark,
            ))
    fee_rows = db.query(CourseProductFeeComponent).filter(CourseProductFeeComponent.product_id == source.id).all()
    for row in fee_rows:
        copied_fee = CourseProductFeeComponent(
            product_id=copied.id,
            component_code=pending_code(),
            component_name=row.component_name,
            component_type=row.component_type,
            amount=row.amount,
            pricing_mode=row.pricing_mode,
            revenue_included=row.revenue_included,
            commission_included=row.commission_included,
            refundable=row.refundable,
            payable_required=row.payable_required,
            payable_type=row.payable_type,
            payee_type=row.payee_type,
            payee_id=row.payee_id,
            payee_name=row.payee_name,
            payee_snapshot=row.payee_snapshot or {},
            sort=row.sort,
            status=row.status,
            created_by=operator_id,
            updated_by=operator_id,
            remark=row.remark,
        )
        db.add(copied_fee)
        db.flush()
        _set_fee_component_code(db, copied_fee)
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
    if before_status == status:
        skip_audit_log()
        return item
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


def update_product_sort_order(
    db: Session,
    product_id: int,
    payload: CourseProductSortUpdateRequest,
    operator_id: int | None = None,
) -> CourseProduct:
    """Update one product display sort order."""
    item = get_product_or_404(db, product_id)
    before_sort_order = item.sort_order
    if before_sort_order == payload.sort_order:
        skip_audit_log()
        return item
    item.sort_order = payload.sort_order
    item.updated_by = operator_id
    db.add(item)
    _audit_product(
        item,
        f"将产品【{item.product_name}】排序由【{before_sort_order}】改为【{payload.sort_order}】",
        [
            {
                "field": "sort_order",
                "fieldName": "排序",
                "oldValue": str(before_sort_order),
                "newValue": str(payload.sort_order),
            }
        ],
    )
    db.commit()
    db.refresh(item)
    return item


def get_fee_component_or_404(db: Session, component_id: int) -> CourseProductFeeComponent:
    """Fetch one non-deleted product fee component or raise a 404 error."""
    return _get_fee_component_or_404(db, component_id)


def validate_on_shelf(db: Session, item: CourseProduct) -> None:
    """Validate required fields before a product goes on shelf."""
    if not item.product_name or not item.product_code or not item.certificate_id:
        raise AppError("COURSE-PRODUCT-ON-SHELF-001", "产品名称、编码、主证书必须完整", 400)
    if item.sale_price is None or Decimal(str(item.sale_price)) <= 0:
        raise AppError("COURSE-PRODUCT-ON-SHELF-002", "产品费用构成合计必须大于0", 400)
    if not item.sale_scope:
        raise AppError("COURSE-PRODUCT-ON-SHELF-003", "至少选择一个可售范围", 400)
    rows = (
        db.query(CourseProductSku, CourseSku)
        .join(CourseSku, CourseProductSku.sku_id == CourseSku.id)
        .filter(CourseProductSku.product_id == item.id)
        .all()
    )
    for relation, sku in rows:
        if sku.status != "ACTIVE":
            raise AppError("COURSE-PRODUCT-ON-SHELF-005", f"SKU「{sku.sku_name}」未启用，不能上架", 400)
        if not _sku_belongs_to_certificate(db, sku.id, item.certificate_id):
            raise AppError("COURSE-PRODUCT-ON-SHELF-006", f"SKU「{sku.sku_name}」不属于当前产品证书，不能上架", 400)
        if sku.category == "QUESTION_BANK":
            scope = db.query(CourseProductSkuScope).filter(
                CourseProductSkuScope.product_sku_id == relation.id,
                CourseProductSkuScope.status == "ACTIVE",
            ).first()
            if scope is None:
                raise AppError("COURSE-PRODUCT-ON-SHELF-007", f"题库SKU「{sku.sku_name}」尚未配置题库权益范围，不能上架", 400)
            bank = db.query(NewQuestionBank).filter(
                NewQuestionBank.id == scope.question_bank_id,
                NewQuestionBank.certificate_id == item.certificate_id,
                NewQuestionBank.status == "ACTIVE",
                NewQuestionBank.is_deleted.is_(False),
            ).first()
            if bank is None:
                raise AppError("COURSE-PRODUCT-ON-SHELF-010", f"题库SKU「{sku.sku_name}」配置的题库不存在或已停用，不能上架", 400)
            if not db.query(NewQuestionBankSubject.id).filter(NewQuestionBankSubject.bank_id == bank.id).first():
                raise AppError("COURSE-PRODUCT-ON-SHELF-011", f"题库「{bank.bank_name}」尚未配置有效科目，不能上架", 400)
            if scope.subject_scope_type == "SELECTED" and not scope.subject_ids:
                raise AppError("COURSE-PRODUCT-ON-SHELF-008", f"题库SKU「{sku.sku_name}」未配置科目范围，不能上架", 400)
            if scope.chapter_scope_type == "SELECTED" and not scope.chapter_ids:
                raise AppError("COURSE-PRODUCT-ON-SHELF-009", f"题库SKU「{sku.sku_name}」未配置章节范围，不能上架", 400)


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
    db.query(CourseProductSkuScope).filter(
        CourseProductSkuScope.product_sku_id.in_(
            db.query(CourseProductSku.id).filter(CourseProductSku.product_id == product_id)
        )
    ).delete(synchronize_session=False)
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
