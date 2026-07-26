from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.certificate import Certificate
from app.models.product import CourseProduct, CourseProductSku, CourseSku, CourseSkuCertificate, EducationCourse
from app.schemas.product import CourseSkuCreateRequest, CourseSkuUpdateRequest
from app.services.code_generation import course_sku_code, ensure_unique_code, pending_code


SKU_CATEGORIES = {
    "CERT_SERVICE",
    "ONLINE_COURSE",
    "QUESTION_BANK",
    "OFFLINE_PRACTICE",
    "MOCK_EXAM",
    "ENTERPRISE_CUSTOM",
}
DELIVERY_TEMPLATES = {
    "IMMEDIATE_OPEN",
    "BEFORE_EXAM_OPEN",
    "OFFLINE_BOOKING",
    "MATERIAL_SERVICE",
    "MANUAL_SERVICE",
}
SALE_MODES = {"SINGLE_AND_BUNDLE", "BUNDLE_ONLY"}
SKU_STATUSES = {"DRAFT", "ACTIVE", "DISABLED"}
RESOURCE_TYPES = {
    "ONLINE_COURSE",
    "QUESTION_BANK",
    "CAMPUS",
    "CLASSROOM",
    "MATERIAL_TEMPLATE",
    "EXAM_TEMPLATE",
    "TEACHER_POOL",
}
SKU_CATEGORY_LABELS = {
    "CERT_SERVICE": "证书服务",
    "ONLINE_COURSE": "线上课程",
    "QUESTION_BANK": "题库",
    "OFFLINE_PRACTICE": "线下实操",
    "MOCK_EXAM": "模拟考试",
    "ENTERPRISE_CUSTOM": "企业定制",
}
DELIVERY_TEMPLATE_LABELS = {
    "IMMEDIATE_OPEN": "支付后立即开通",
    "BEFORE_EXAM_OPEN": "考前开通",
    "OFFLINE_BOOKING": "线下约课",
    "MATERIAL_SERVICE": "资料服务",
    "MANUAL_SERVICE": "人工服务",
}
SALE_MODE_LABELS = {"SINGLE_AND_BUNDLE": "单卖/组合卖", "BUNDLE_ONLY": "仅组合卖"}
SKU_STATUS_LABELS = {"DRAFT": "草稿", "ACTIVE": "启用", "DISABLED": "停用"}
QUESTION_SCOPE_TYPES = {"NORMAL", "SPRINT", "BOTH"}
QUESTION_SCOPE_TYPE_LABELS = {"NORMAL": "普通题", "SPRINT": "冲刺题", "BOTH": "普通题+冲刺题"}


def normalize_text(value: str | None) -> str | None:
    """Trim text and convert empty strings to None."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def money_to_str(value: Decimal | float | None) -> str | None:
    """Serialize a numeric money value for frontend display."""
    if value is None:
        return None
    return f"{Decimal(value):.2f}"


def _display_value(value: object | None, labels: dict[str, str] | None = None) -> str:
    """Convert one audit value into readable text."""
    if value is None or value == "":
        return "空"
    if isinstance(value, bool):
        return "是" if value else "否"
    text = str(value)
    return labels.get(text, text) if labels else text


def _sku_snapshot(item: CourseSku) -> dict[str, object | None]:
    """Return auditable SKU fields."""
    return {
        "sku_code": item.sku_code,
        "sku_name": item.sku_name,
        "category": item.category,
        "delivery_template": item.delivery_template,
        "activation_rule_type": item.activation_rule_type,
        "question_scope_type": item.question_scope_type,
        "sale_mode": item.sale_mode,
        "base_price": money_to_str(item.base_price),
        "status": item.status,
        "owner_id": item.owner_id,
        "remark": item.remark,
    }


def _sku_change_diff(before: dict[str, object | None], after: dict[str, object | None]) -> list[dict[str, str]]:
    """Build changed SKU fields for operation audit."""
    field_labels: list[tuple[str, str, dict[str, str] | None]] = [
        ("sku_code", "SKU编码", None),
        ("sku_name", "SKU名称", None),
        ("category", "品类", SKU_CATEGORY_LABELS),
        ("delivery_template", "交付模板", DELIVERY_TEMPLATE_LABELS),
        ("activation_rule_type", "触发方式", None),
        ("question_scope_type", "题目范围", QUESTION_SCOPE_TYPE_LABELS),
        ("sale_mode", "售卖方式", SALE_MODE_LABELS),
        ("base_price", "基础售价", None),
        ("status", "状态", SKU_STATUS_LABELS),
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


def _sku_cert_names(certificates: list[Certificate]) -> str:
    """Return a compact certificate name list for audit messages."""
    names = [item.certificate_name for item in certificates]
    return "、".join(names) if names else "无"


def _audit_sku(item: CourseSku, content: str, diff_data: list[dict[str, str]] | None = None) -> None:
    """Set operation audit for one SKU record."""
    set_audit_target("education_course_sku", item.id, item.sku_name)
    set_audit_content(content)
    if diff_data is not None:
        set_audit_diff(diff_data)


def ensure_certificates_exist(db: Session, certificate_ids: list[int]) -> list[Certificate]:
    """Fetch active certificates and ensure every requested id exists."""
    unique_ids = sorted(set(certificate_ids))
    rows = (
        db.query(Certificate)
        .filter(
            Certificate.id.in_(unique_ids),
            Certificate.is_deleted.is_(False),
            Certificate.status == "ACTIVE",
        )
        .all()
    )
    if len(rows) != len(unique_ids):
        raise AppError("PRODUCT-SKU-CERTIFICATE-001", "适用证书不存在或已停用", 400)
    return rows


def validate_sku_payload(db: Session, payload: CourseSkuCreateRequest | CourseSkuUpdateRequest) -> None:
    """Validate SKU enum fields and dynamic delivery rule config."""
    if payload.category not in SKU_CATEGORIES:
        raise AppError("PRODUCT-SKU-CATEGORY-001", "SKU品类不正确", 400)
    if payload.delivery_template not in DELIVERY_TEMPLATES:
        raise AppError("PRODUCT-SKU-DELIVERY-001", "交付模板不正确", 400)
    if payload.sale_mode not in SALE_MODES:
        raise AppError("PRODUCT-SKU-SALE-MODE-001", "售卖方式不正确", 400)
    if payload.status not in SKU_STATUSES:
        raise AppError("PRODUCT-SKU-STATUS-001", "SKU状态不正确", 400)
    if payload.question_scope_type is not None and payload.question_scope_type not in QUESTION_SCOPE_TYPES:
        raise AppError("PRODUCT-SKU-QUESTION-SCOPE-001", "题目范围类型不正确", 400)
    if payload.category == "QUESTION_BANK" and not payload.question_scope_type:
        raise AppError("PRODUCT-SKU-QUESTION-SCOPE-002", "题库SKU必须配置题目范围类型", 400)
    if payload.status == "ACTIVE" and not payload.delivery_template:
        raise AppError("PRODUCT-SKU-DELIVERY-002", "启用状态下必须配置交付模板", 400)
    _validate_rule_config(payload.delivery_template, payload.activation_rule_config or {})
    _validate_resource_refs(payload.resource_refs or [])
    _validate_online_course_resource_refs(db, payload.category, payload.resource_refs or [])


def _validate_rule_config(delivery_template: str, config: dict[str, Any]) -> None:
    """Validate the required JSON shape for one delivery template."""
    if delivery_template == "IMMEDIATE_OPEN":
        validity_days = config.get("validityDays")
        if validity_days is not None and int(validity_days) <= 0:
            raise AppError("PRODUCT-SKU-RULE-001", "有效期必须大于0", 400)
    elif delivery_template == "BEFORE_EXAM_OPEN":
        before_exam_days = config.get("beforeExamDays")
        if before_exam_days is None or int(before_exam_days) < 0:
            raise AppError("PRODUCT-SKU-RULE-002", "考前开通天数必须大于等于0", 400)
    elif delivery_template == "OFFLINE_BOOKING":
        limit_type = config.get("bookingLimitType")
        if limit_type not in {"LIMITED", "UNLIMITED", None}:
            raise AppError("PRODUCT-SKU-RULE-003", "约课限制类型不正确", 400)
        if limit_type == "LIMITED" and int(config.get("bookingLimitCount") or 0) <= 0:
            raise AppError("PRODUCT-SKU-RULE-004", "限制次数必须大于0", 400)
    elif delivery_template == "MATERIAL_SERVICE":
        material_items = config.get("materialItems") or []
        if not isinstance(material_items, list) or len(material_items) == 0:
            raise AppError("PRODUCT-SKU-RULE-005", "资料服务至少需要配置一项资料", 400)
    elif delivery_template == "MANUAL_SERVICE":
        sla_hours = config.get("slaHours")
        if sla_hours is not None and int(sla_hours) <= 0:
            raise AppError("PRODUCT-SKU-RULE-006", "人工服务SLA必须大于0", 400)


def _validate_resource_refs(resource_refs: list[dict[str, Any]]) -> None:
    """Validate lightweight resource references saved on SKU records."""
    for item in resource_refs:
        resource_type = item.get("resourceType")
        resource_id = item.get("resourceId")
        if resource_type and resource_type not in RESOURCE_TYPES:
            raise AppError("PRODUCT-SKU-RESOURCE-001", "资源类型不正确", 400)
        if resource_id is not None and not isinstance(resource_id, int):
            raise AppError("PRODUCT-SKU-RESOURCE-002", "资源ID必须为数字", 400)


def _validate_online_course_resource_refs(db: Session, category: str, resource_refs: list[dict[str, Any]]) -> None:
    """Validate that online-course SKU resource references point to existing courses."""
    if category != "ONLINE_COURSE":
        return
    course_ids = sorted(
        {
            int(item["resourceId"])
            for item in resource_refs
            if item.get("resourceType") == "ONLINE_COURSE" and isinstance(item.get("resourceId"), int)
        }
    )
    if not course_ids:
        raise AppError("PRODUCT-SKU-ONLINE-COURSE-RESOURCE-REQUIRED", "线上课程SKU至少需要绑定一个课程资源", 400)
    existing_ids = {
        row.id
        for row in db.query(EducationCourse.id)
        .filter(EducationCourse.id.in_(course_ids), EducationCourse.is_deleted.is_(False))
        .all()
    }
    if len(existing_ids) != len(course_ids):
        raise AppError("PRODUCT-SKU-ONLINE-COURSE-RESOURCE-NOT-FOUND", "绑定的课程资源不存在或已删除", 400)


def serialize_certificate(certificate: Certificate) -> dict:
    """Serialize a certificate option attached to a SKU."""
    return {
        "id": certificate.id,
        "certificateName": certificate.certificate_name,
        "certificateCode": certificate.certificate_code,
    }


def certificate_map_for_skus(db: Session, sku_ids: list[int]) -> dict[int, list[dict]]:
    """Return certificate options grouped by SKU id."""
    if not sku_ids:
        return {}
    rows = (
        db.query(CourseSkuCertificate.sku_id, Certificate)
        .join(Certificate, CourseSkuCertificate.certificate_id == Certificate.id)
        .filter(
            CourseSkuCertificate.sku_id.in_(sku_ids),
            Certificate.is_deleted.is_(False),
        )
        .order_by(CourseSkuCertificate.sort.asc(), Certificate.certificate_name.asc())
        .all()
    )
    grouped: dict[int, list[dict]] = defaultdict(list)
    for sku_id, certificate in rows:
        grouped[sku_id].append(serialize_certificate(certificate))
    return grouped


def serialize_sku(item: CourseSku, certificates: list[dict] | None = None) -> dict:
    """Serialize one SKU service item."""
    return {
        "id": item.id,
        "skuCode": item.sku_code,
        "skuName": item.sku_name,
        "category": item.category,
        "certificates": certificates or [],
        "deliveryTemplate": item.delivery_template,
        "activationRuleType": item.activation_rule_type,
        "questionScopeType": item.question_scope_type,
        "activationRuleConfig": item.activation_rule_config or {},
        "resourceRefs": item.resource_refs or [],
        "saleMode": item.sale_mode,
        "basePrice": money_to_str(item.base_price),
        "status": item.status,
        "ownerId": item.owner_id,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def list_skus(
    db: Session,
    keyword: str | None = None,
    category: str | None = None,
    certificate_id: int | None = None,
    delivery_template: str | None = None,
    sale_mode: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[CourseSku], int]:
    """List SKU service items with backend filtering and pagination."""
    query = db.query(CourseSku).filter(CourseSku.is_deleted.is_(False))
    if certificate_id is not None:
        query = query.join(CourseSkuCertificate, CourseSkuCertificate.sku_id == CourseSku.id).filter(
            CourseSkuCertificate.certificate_id == certificate_id,
        )
    if keyword:
        normalized = keyword.strip()
        query = query.filter(or_(CourseSku.sku_name.ilike(f"%{normalized}%"), CourseSku.sku_code.ilike(f"%{normalized}%")))
    if category:
        query = query.filter(CourseSku.category == category.strip())
    if delivery_template:
        query = query.filter(CourseSku.delivery_template == delivery_template.strip())
    if sale_mode:
        query = query.filter(CourseSku.sale_mode == sale_mode.strip())
    if status:
        query = query.filter(CourseSku.status == status.strip())
    total = db.query(func.count()).select_from(query.with_entities(CourseSku.id).distinct().subquery()).scalar() or 0
    rows = (
        query.order_by(CourseSku.created_at.desc(), CourseSku.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def get_sku_stats(db: Session) -> dict:
    """Return SKU summary statistics and category counts."""
    base_query = db.query(CourseSku).filter(CourseSku.is_deleted.is_(False))
    category_rows = (
        db.query(CourseSku.category, func.count(CourseSku.id))
        .filter(CourseSku.is_deleted.is_(False))
        .group_by(CourseSku.category)
        .all()
    )
    category_counts = {category: count for category, count in category_rows}
    return {
        "total": base_query.count(),
        "certService": category_counts.get("CERT_SERVICE", 0),
        "courseAndQuestionBank": category_counts.get("ONLINE_COURSE", 0) + category_counts.get("QUESTION_BANK", 0),
        "singleSale": base_query.filter(CourseSku.sale_mode == "SINGLE_AND_BUNDLE").count(),
        "categoryCounts": category_counts,
    }


def list_sku_options(
    db: Session,
    certificate_id: int,
    keyword: str | None = None,
    category: str | None = None,
    status: str = "ACTIVE",
) -> list[dict]:
    """Return active SKU options available for one certificate."""
    query = (
        db.query(CourseSku)
        .join(CourseSkuCertificate, CourseSkuCertificate.sku_id == CourseSku.id)
        .filter(
            CourseSku.is_deleted.is_(False),
            CourseSkuCertificate.certificate_id == certificate_id,
            CourseSku.status == status,
        )
    )
    if keyword:
        normalized = keyword.strip()
        query = query.filter(or_(CourseSku.sku_name.ilike(f"%{normalized}%"), CourseSku.sku_code.ilike(f"%{normalized}%")))
    if category:
        query = query.filter(CourseSku.category == category)
    rows = query.order_by(CourseSku.category.asc(), CourseSku.sku_name.asc()).limit(100).all()
    return [
        {
            "id": item.id,
            "skuCode": item.sku_code,
            "skuName": item.sku_name,
            "category": item.category,
            "deliveryTemplate": item.delivery_template,
            "questionScopeType": item.question_scope_type,
            "saleMode": item.sale_mode,
            "basePrice": money_to_str(item.base_price),
        }
        for item in rows
    ]


def get_sku_or_404(db: Session, sku_id: int) -> CourseSku:
    """Fetch a non-deleted SKU or raise a 404 error."""
    item = db.query(CourseSku).filter(CourseSku.id == sku_id, CourseSku.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("PRODUCT-SKU-NOT-FOUND", "SKU不存在", 404)
    return item


def create_sku(db: Session, payload: CourseSkuCreateRequest, operator_id: int | None = None) -> CourseSku:
    """Create a SKU and its certificate associations."""
    validate_sku_payload(db, payload)
    certificates = ensure_certificates_exist(db, payload.certificate_ids)
    item = CourseSku(
        sku_code=pending_code("SKU"),
        sku_name=payload.sku_name.strip(),
        category=payload.category,
        delivery_template=payload.delivery_template,
        activation_rule_type=normalize_text(payload.activation_rule_type),
        question_scope_type=payload.question_scope_type,
        activation_rule_config=payload.activation_rule_config or {},
        resource_refs=payload.resource_refs or [],
        sale_mode=payload.sale_mode,
        base_price=payload.base_price,
        status=payload.status,
        owner_id=payload.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        remark=normalize_text(payload.remark),
    )
    db.add(item)
    db.flush()
    item.sku_code = ensure_unique_code(db, CourseSku, "sku_code", course_sku_code(item.id), item.id)
    _replace_sku_certificates(db, item.id, payload.certificate_ids, operator_id)
    _audit_sku(
        item,
        f"新增SKU【{item.sku_name}】并关联证书【{_sku_cert_names(certificates)}】",
        _sku_change_diff({}, _sku_snapshot(item)),
    )
    db.commit()
    db.refresh(item)
    return item


def update_sku(db: Session, sku_id: int, payload: CourseSkuUpdateRequest, operator_id: int | None = None) -> CourseSku:
    """Update a SKU and replace its certificate associations with protection checks."""
    validate_sku_payload(db, payload)
    certificates = ensure_certificates_exist(db, payload.certificate_ids)
    item = get_sku_or_404(db, sku_id)
    before = _sku_snapshot(item)
    current_certificates = (
        db.query(Certificate)
        .join(CourseSkuCertificate, CourseSkuCertificate.certificate_id == Certificate.id)
        .filter(CourseSkuCertificate.sku_id == sku_id, Certificate.is_deleted.is_(False))
        .all()
    )
    _ensure_removed_certificates_not_in_use(db, sku_id, set(payload.certificate_ids))
    item.sku_name = payload.sku_name.strip()
    item.category = payload.category
    item.delivery_template = payload.delivery_template
    item.activation_rule_type = normalize_text(payload.activation_rule_type)
    item.question_scope_type = payload.question_scope_type
    item.activation_rule_config = payload.activation_rule_config or {}
    item.resource_refs = payload.resource_refs or []
    item.sale_mode = payload.sale_mode
    item.base_price = payload.base_price
    item.status = payload.status
    item.owner_id = payload.owner_id
    item.updated_by = operator_id
    item.remark = normalize_text(payload.remark)
    _replace_sku_certificates(db, item.id, payload.certificate_ids, operator_id)
    changes = _sku_change_diff(before, _sku_snapshot(item))
    current_cert_name = _sku_cert_names(current_certificates)
    next_cert_name = _sku_cert_names(certificates)
    if current_cert_name != next_cert_name:
        changes.append(
            {
                "field": "certificate_ids",
                "fieldName": "适用证书",
                "oldValue": current_cert_name,
                "newValue": next_cert_name,
            }
        )
    change_text = "；".join(
        f"{change['fieldName']}由【{change['oldValue']}】改为【{change['newValue']}】" for change in changes
    )
    _audit_sku(item, f"修改SKU【{item.sku_name}】{change_text}" if change_text else f"修改SKU【{item.sku_name}】，未变更字段", changes)
    db.commit()
    db.refresh(item)
    return item


def update_sku_status(db: Session, sku_id: int, status: str, operator_id: int | None = None) -> CourseSku:
    """Update a SKU status."""
    if status not in SKU_STATUSES:
        raise AppError("PRODUCT-SKU-STATUS-001", "SKU状态不正确", 400)
    item = get_sku_or_404(db, sku_id)
    before_status = item.status
    item.status = status
    item.updated_by = operator_id
    db.add(item)
    _audit_sku(
        item,
        f"将SKU【{item.sku_name}】状态由【{_display_value(before_status, SKU_STATUS_LABELS)}】改为【{_display_value(status, SKU_STATUS_LABELS)}】",
        [
            {
                "field": "status",
                "fieldName": "状态",
                "oldValue": _display_value(before_status, SKU_STATUS_LABELS),
                "newValue": _display_value(status, SKU_STATUS_LABELS),
            }
        ],
    )
    db.commit()
    db.refresh(item)
    return item


def _replace_sku_certificates(db: Session, sku_id: int, certificate_ids: list[int], operator_id: int | None) -> None:
    """Replace certificate associations for one SKU."""
    db.query(CourseSkuCertificate).filter(CourseSkuCertificate.sku_id == sku_id).delete(synchronize_session=False)
    for index, certificate_id in enumerate(sorted(set(certificate_ids))):
        db.add(
            CourseSkuCertificate(
                sku_id=sku_id,
                certificate_id=certificate_id,
                sort=index,
                status="ACTIVE",
                created_by=operator_id,
                updated_by=operator_id,
            )
        )


def _ensure_removed_certificates_not_in_use(db: Session, sku_id: int, next_certificate_ids: set[int]) -> None:
    """Prevent removing a certificate relation when products still use that SKU under the certificate."""
    current_ids = {
        row.certificate_id
        for row in db.query(CourseSkuCertificate.certificate_id).filter(CourseSkuCertificate.sku_id == sku_id).all()
    }
    removed_ids = current_ids - next_certificate_ids
    if not removed_ids:
        return
    used = (
        db.query(CourseProduct.id)
        .join(CourseProductSku, CourseProductSku.product_id == CourseProduct.id)
        .filter(
            CourseProductSku.sku_id == sku_id,
            CourseProduct.certificate_id.in_(removed_ids),
            CourseProduct.is_deleted.is_(False),
        )
        .first()
    )
    if used:
        raise AppError("PRODUCT-SKU-CERTIFICATE-IN-USE", "该证书下已有产品套餐使用此SKU，不能解绑", 400)
