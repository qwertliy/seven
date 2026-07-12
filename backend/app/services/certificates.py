from sqlalchemy import case
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType, WorkTypeCourseName
from app.schemas.certificates import (
    CertificateCreateRequest,
    CertificateUpdateRequest,
    StatusUpdateRequest,
    WorkTypeCourseNameCreateRequest,
    WorkTypeCourseNameUpdateRequest,
    WorkDirectionCreateRequest,
    WorkDirectionUpdateRequest,
    WorkLevelCreateRequest,
    WorkLevelUpdateRequest,
    WorkTypeCreateRequest,
    WorkTypeUpdateRequest,
)
from app.services.code_generation import (
    certificate_code,
    ensure_unique_code,
    pending_code,
    work_direction_code,
    work_level_code,
    work_type_code,
)


VALID_STATUSES = {"ACTIVE", "DISABLED"}
STATUS_LABELS = {"ACTIVE": "启用", "DISABLED": "禁用"}


def _display_value(value: object | None, labels: dict[str, str] | None = None) -> str:
    """Convert one audit value into readable text."""
    if value is None or value == "":
        return "空"
    if isinstance(value, bool):
        return "是" if value else "否"
    text = str(value)
    return labels.get(text, text) if labels else text


def _audit_entity(target_type: str, item_id: int, name: str, content: str, diff_data: list[dict[str, str]] | None = None) -> None:
    """Set operation audit for a certificate hierarchy entity."""
    set_audit_target(target_type, item_id, name)
    set_audit_content(content)
    if diff_data is not None:
        set_audit_diff(diff_data)


def _audit_diff(before: dict[str, object | None], after: dict[str, object | None], field_labels: list[tuple[str, str, dict[str, str] | None]]) -> list[dict[str, str]]:
    """Build changed fields for audit details."""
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


def _disabled_last_ordering(model: type):
    return case((model.status == "DISABLED", 1), else_=0).asc()


def _normalize_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _normalize_status(value: str) -> str:
    normalized = value.strip().upper()
    if normalized not in VALID_STATUSES:
        raise AppError("CERT-STATUS-INVALID-001", "状态仅支持 ACTIVE 或 DISABLED", 400)
    return normalized


def _default_certificate_short_name(certificate_name: str) -> str:
    """Return a stable default short name from one certificate name."""
    normalized = certificate_name.strip()
    for token in ["消防设施操作员", "注册消防工程师", "消防工程师", "安全工程师", "应急救援员"]:
        if token in normalized:
            return token
    return normalized[:12]


def _normalize_certificate_short_name(certificate_name: str, value: str | None) -> str:
    """Normalize certificate short name or derive it from certificate name."""
    normalized = _normalize_text(value)
    return normalized or _default_certificate_short_name(certificate_name)


def _status_from_legacy(raw_status: int | None) -> str:
    return "ACTIVE" if raw_status == 1 else "DISABLED"


def _set_work_type_code(db: Session, work_type: WorkType) -> None:
    """Assign a system-generated readable code to a work type."""
    candidate = work_type_code(work_type.name, work_type.id)
    work_type.code = ensure_unique_code(db, WorkType, "code", candidate, work_type.id)


def _set_work_level_code(db: Session, work_level: WorkLevel, work_type: WorkType) -> None:
    """Assign a system-generated readable code to a work level."""
    candidate = work_level_code(work_type.name, work_level.name, work_level.id)
    work_level.code = ensure_unique_code(db, WorkLevel, "code", candidate, work_level.id)


def _set_work_direction_code(
    db: Session,
    work_direction: WorkDirection,
    work_type: WorkType,
    work_level: WorkLevel | None,
) -> None:
    """Assign a system-generated readable code to a work direction."""
    candidate = work_direction_code(
        work_type.name,
        work_level.name if work_level else None,
        work_direction.name,
        work_direction.id,
    )
    work_direction.code = ensure_unique_code(db, WorkDirection, "code", candidate, work_direction.id)


def _set_certificate_code(
    db: Session,
    certificate: Certificate,
    work_type: WorkType,
    work_level: WorkLevel | None,
    work_direction: WorkDirection | None,
) -> None:
    """Assign a system-generated readable code to a certificate."""
    candidate = certificate_code(
        work_type.name,
        work_level.name if work_level else None,
        work_direction.name if work_direction else None,
        certificate.id,
    )
    certificate.certificate_code = ensure_unique_code(
        db,
        Certificate,
        "certificate_code",
        candidate,
        certificate.id,
    )


def _ensure_unique_field(
    db: Session,
    model: type,
    field_name: str,
    value: str,
    message: str,
    current_id: int | None = None,
) -> None:
    query = db.query(model).filter(
        getattr(model, field_name) == value,
        model.is_deleted.is_(False),
    )
    if current_id is not None:
        query = query.filter(model.id != current_id)
    if query.first() is not None:
        raise AppError("CERT-CONFLICT-001", message, 409)


def _get_work_type_or_404(db: Session, work_type_id: int) -> WorkType:
    work_type = (
        db.query(WorkType)
        .filter(WorkType.id == work_type_id, WorkType.is_deleted.is_(False))
        .first()
    )
    if work_type is None:
        raise AppError("WORK-TYPE-NOT_FOUND-001", "工种不存在", 404)
    return work_type


def _get_work_type_course_name_or_404(db: Session, course_name_id: int) -> WorkTypeCourseName:
    item = (
        db.query(WorkTypeCourseName)
        .filter(WorkTypeCourseName.id == course_name_id, WorkTypeCourseName.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("WORK-TYPE-COURSE-NAME-NOT_FOUND-001", "课程名称不存在", 404)
    return item


def _get_work_level_or_404(db: Session, work_level_id: int) -> WorkLevel:
    work_level = (
        db.query(WorkLevel)
        .filter(WorkLevel.id == work_level_id, WorkLevel.is_deleted.is_(False))
        .first()
    )
    if work_level is None:
        raise AppError("WORK-LEVEL-NOT_FOUND-001", "等级不存在", 404)
    return work_level


def _get_work_direction_or_404(db: Session, work_direction_id: int) -> WorkDirection:
    work_direction = (
        db.query(WorkDirection)
        .filter(WorkDirection.id == work_direction_id, WorkDirection.is_deleted.is_(False))
        .first()
    )
    if work_direction is None:
        raise AppError("WORK-DIRECTION-NOT_FOUND-001", "方向不存在", 404)
    return work_direction


def _get_certificate_or_404(db: Session, certificate_id: int) -> Certificate:
    certificate = (
        db.query(Certificate)
        .filter(Certificate.id == certificate_id, Certificate.is_deleted.is_(False))
        .first()
    )
    if certificate is None:
        raise AppError("CERTIFICATE-NOT_FOUND-001", "证书不存在", 404)
    return certificate


def _validate_work_level_scope(
    db: Session,
    work_type_id: int,
    work_level_id: int | None,
) -> WorkLevel | None:
    if work_level_id is None:
        return None
    work_level = _get_work_level_or_404(db, work_level_id)
    if work_level.work_type_id != work_type_id:
        raise AppError("WORK-LEVEL-SCOPE-001", "当前等级不属于所选工种", 400)
    return work_level


def _validate_work_direction_scope(
    db: Session,
    work_type_id: int,
    work_level_id: int | None,
    work_direction_id: int | None,
) -> WorkDirection | None:
    if work_direction_id is None:
        return None
    work_direction = _get_work_direction_or_404(db, work_direction_id)
    if work_direction.work_type_id != work_type_id:
        raise AppError("WORK-DIRECTION-SCOPE-001", "当前方向不属于所选工种", 400)
    if work_direction.work_level_id is not None and work_level_id != work_direction.work_level_id:
        raise AppError("WORK-DIRECTION-SCOPE-002", "当前方向与所选等级不匹配", 400)
    return work_direction


def _ensure_work_direction_name_unique(
    db: Session,
    work_type_id: int,
    work_level_id: int | None,
    name: str,
    current_id: int | None = None,
) -> None:
    query = db.query(WorkDirection).filter(
        WorkDirection.work_type_id == work_type_id,
        WorkDirection.name == name,
        WorkDirection.is_deleted.is_(False),
    )
    if work_level_id is None:
        query = query.filter(WorkDirection.work_level_id.is_(None))
    else:
        query = query.filter(WorkDirection.work_level_id == work_level_id)
    if current_id is not None:
        query = query.filter(WorkDirection.id != current_id)
    if query.first() is not None:
        raise AppError("WORK-DIRECTION-CONFLICT-001", "同一工种和等级下方向名称已存在", 409)


def _ensure_certificate_business_unique(
    db: Session,
    certificate_name: str,
    work_type_id: int,
    work_level_id: int | None,
    work_direction_id: int | None,
    current_id: int | None = None,
) -> None:
    query = db.query(Certificate).filter(
        Certificate.certificate_name == certificate_name,
        Certificate.work_type_id == work_type_id,
        Certificate.is_deleted.is_(False),
    )
    if work_level_id is None:
        query = query.filter(Certificate.work_level_id.is_(None))
    else:
        query = query.filter(Certificate.work_level_id == work_level_id)
    if work_direction_id is None:
        query = query.filter(Certificate.work_direction_id.is_(None))
    else:
        query = query.filter(Certificate.work_direction_id == work_direction_id)
    if current_id is not None:
        query = query.filter(Certificate.id != current_id)
    if query.first() is not None:
        raise AppError("CERTIFICATE-CONFLICT-001", "相同工种、等级、方向下已存在同名证书", 409)


def _validate_renewal_fields(renewal_required: bool, renewal_period: int | None) -> int | None:
    if not renewal_required:
        return None
    if renewal_period is None:
        raise AppError("CERTIFICATE-RENEWAL-001", "开启续证后必须填写续证周期", 400)
    return renewal_period


def _build_scope_label(
    certificate_name: str,
    work_type_name: str | None,
    work_level_name: str | None,
    work_direction_name: str | None,
) -> str:
    parts = [certificate_name]
    if work_type_name:
        parts.append(work_type_name)
    if work_level_name:
        parts.append(work_level_name)
    if work_direction_name:
        parts.append(work_direction_name)
    return " / ".join(parts)


def _joined_scope_label(work_type_name: str | None, work_level_name: str | None, work_direction_name: str | None) -> str:
    """Return a compact label for related work scope names."""
    parts = [part for part in [work_type_name, work_level_name, work_direction_name] if part]
    return " / ".join(parts) if parts else "全部"


def _work_type_snapshot(item: WorkType) -> dict[str, object | None]:
    """Return auditable work-type fields."""
    return {
        "code": item.code,
        "name": item.name,
        "work_type_category": item.work_type_category,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
    }


def _work_type_course_name_snapshot(item: WorkTypeCourseName) -> dict[str, object | None]:
    """Return auditable course-name configuration fields."""
    return {
        "work_type_id": item.work_type_id,
        "course_name": item.course_name,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
    }


def _work_level_snapshot(item: WorkLevel) -> dict[str, object | None]:
    """Return auditable work-level fields."""
    return {
        "work_type_id": item.work_type_id,
        "code": item.code,
        "name": item.name,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
    }


def _work_direction_snapshot(item: WorkDirection) -> dict[str, object | None]:
    """Return auditable work-direction fields."""
    return {
        "work_type_id": item.work_type_id,
        "work_level_id": item.work_level_id,
        "code": item.code,
        "name": item.name,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
    }


def _certificate_snapshot(item: Certificate) -> dict[str, object | None]:
    """Return auditable certificate fields."""
    return {
        "certificate_name": item.certificate_name,
        "certificate_short_name": item.certificate_short_name,
        "certificate_code": item.certificate_code,
        "certificate_category": item.certificate_category,
        "work_type_id": item.work_type_id,
        "work_level_id": item.work_level_id,
        "work_direction_id": item.work_direction_id,
        "issuer": item.issuer,
        "validity_period": item.validity_period,
        "renewal_required": item.renewal_required,
        "renewal_period": item.renewal_period,
        "status": item.status,
        "description": item.description,
        "remark": item.remark,
    }


def serialize_work_type(work_type: WorkType) -> dict:
    return {
        "id": work_type.id,
        "legacyId": work_type.legacy_id,
        "code": work_type.code,
        "name": work_type.name,
        "workTypeCategory": work_type.work_type_category,
        "sort": work_type.sort,
        "status": work_type.status,
        "remark": work_type.remark,
        "updatedAt": work_type.updated_at.isoformat() if work_type.updated_at else None,
    }


def serialize_work_type_course_name(item: WorkTypeCourseName, work_type_name: str | None = None) -> dict:
    """Serialize one course-name configuration for frontend forms."""
    return {
        "id": item.id,
        "workTypeId": item.work_type_id,
        "workTypeName": work_type_name,
        "courseName": item.course_name,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def serialize_work_level(work_level: WorkLevel, work_type_name: str | None = None) -> dict:
    return {
        "id": work_level.id,
        "legacyId": work_level.legacy_id,
        "workTypeId": work_level.work_type_id,
        "workTypeName": work_type_name,
        "code": work_level.code,
        "name": work_level.name,
        "sort": work_level.sort,
        "status": work_level.status,
        "remark": work_level.remark,
        "updatedAt": work_level.updated_at.isoformat() if work_level.updated_at else None,
    }


def serialize_work_direction(
    work_direction: WorkDirection,
    work_type_name: str | None = None,
    work_level_name: str | None = None,
) -> dict:
    return {
        "id": work_direction.id,
        "legacyId": work_direction.legacy_id,
        "workTypeId": work_direction.work_type_id,
        "workTypeName": work_type_name,
        "workLevelId": work_direction.work_level_id,
        "workLevelName": work_level_name,
        "code": work_direction.code,
        "name": work_direction.name,
        "sort": work_direction.sort,
        "status": work_direction.status,
        "remark": work_direction.remark,
        "updatedAt": work_direction.updated_at.isoformat() if work_direction.updated_at else None,
    }


def serialize_certificate(
    certificate: Certificate,
    work_type_name: str | None = None,
    work_level_name: str | None = None,
    work_direction_name: str | None = None,
) -> dict:
    return {
        "id": certificate.id,
        "certificateName": certificate.certificate_name,
        "certificateShortName": certificate.certificate_short_name,
        "certificateCode": certificate.certificate_code,
        "certificateCategory": certificate.certificate_category,
        "workTypeId": certificate.work_type_id,
        "workTypeName": work_type_name,
        "workLevelId": certificate.work_level_id,
        "workLevelName": work_level_name,
        "workDirectionId": certificate.work_direction_id,
        "workDirectionName": work_direction_name,
        "issuer": certificate.issuer,
        "validityPeriod": certificate.validity_period,
        "renewalRequired": certificate.renewal_required,
        "renewalPeriod": certificate.renewal_period,
        "status": certificate.status,
        "description": certificate.description,
        "remark": certificate.remark,
        "updatedAt": certificate.updated_at.isoformat() if certificate.updated_at else None,
    }


def serialize_certificate_option(row: tuple[Certificate, str | None, str | None, str | None]) -> dict:
    certificate, work_type_name, work_level_name, work_direction_name = row
    return {
        "id": certificate.id,
        "certificateName": certificate.certificate_name,
        "certificateShortName": certificate.certificate_short_name,
        "certificateCode": certificate.certificate_code,
        "workTypeId": certificate.work_type_id,
        "workLevelId": certificate.work_level_id,
        "workDirectionId": certificate.work_direction_id,
        "label": _build_scope_label(
            certificate.certificate_name,
            work_type_name,
            work_level_name,
            work_direction_name,
        ),
    }


def build_work_dimension_tree(db: Session) -> list[dict]:
    """Build a work-type centered dimension tree for certificate forms and filters."""
    work_types = (
        db.query(WorkType)
        .filter(WorkType.is_deleted.is_(False), WorkType.status == "ACTIVE")
        .order_by(WorkType.sort.asc(), WorkType.id.asc())
        .all()
    )
    work_levels = (
        db.query(WorkLevel)
        .filter(WorkLevel.is_deleted.is_(False), WorkLevel.status == "ACTIVE")
        .order_by(
            WorkLevel.work_type_id.asc(),
            WorkLevel.sort.asc(),
            WorkLevel.id.asc(),
        )
        .all()
    )
    work_directions = (
        db.query(WorkDirection)
        .filter(WorkDirection.is_deleted.is_(False), WorkDirection.status == "ACTIVE")
        .order_by(
            WorkDirection.work_type_id.asc(),
            WorkDirection.work_level_id.asc().nullsfirst(),
            WorkDirection.sort.asc(),
            WorkDirection.id.asc(),
        )
        .all()
    )

    levels_by_type: dict[int, list[WorkLevel]] = {}
    for work_level in work_levels:
        levels_by_type.setdefault(work_level.work_type_id, []).append(work_level)

    directions_by_type: dict[int, list[WorkDirection]] = {}
    work_level_name_map = {item.id: item.name for item in work_levels}
    active_work_type_ids = {item.id for item in work_types}
    active_work_level_ids = {item.id for item in work_levels}
    for work_direction in work_directions:
        if work_direction.work_type_id not in active_work_type_ids:
            continue
        if work_direction.work_level_id is not None and work_direction.work_level_id not in active_work_level_ids:
            continue
        directions_by_type.setdefault(work_direction.work_type_id, []).append(work_direction)

    return [
        {
            **serialize_work_type(work_type),
            "levels": [
                serialize_work_level(work_level, work_type.name)
                for work_level in levels_by_type.get(work_type.id, [])
            ],
            "directions": [
                serialize_work_direction(
                    work_direction,
                    work_type.name,
                    work_level_name_map.get(work_direction.work_level_id),
                )
                for work_direction in directions_by_type.get(work_type.id, [])
            ],
        }
        for work_type in work_types
    ]


def list_certificate_options(db: Session) -> list[dict]:
    """Return active certificate options for downstream business forms."""
    rows = (
        db.query(
            Certificate,
            WorkType.name,
            WorkLevel.name,
            WorkDirection.name,
        )
        .join(WorkType, Certificate.work_type_id == WorkType.id)
        .outerjoin(WorkLevel, Certificate.work_level_id == WorkLevel.id)
        .outerjoin(WorkDirection, Certificate.work_direction_id == WorkDirection.id)
        .filter(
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
        .order_by(Certificate.certificate_name.asc(), Certificate.id.asc())
        .all()
    )
    return [serialize_certificate_option(row) for row in rows]


def create_work_type(db: Session, payload: WorkTypeCreateRequest) -> WorkType:
    """Create a new work type."""
    name = payload.name.strip()
    _ensure_unique_field(db, WorkType, "name", name, "工种名称已存在")

    work_type = WorkType(
        code=pending_code(),
        name=name,
        work_type_category=_normalize_text(payload.work_type_category),
        sort=payload.sort,
        status=_normalize_status(payload.status),
        remark=_normalize_text(payload.remark),
        created_by=1,
        updated_by=1,
    )
    db.add(work_type)
    db.flush()
    _set_work_type_code(db, work_type)
    db.commit()
    db.refresh(work_type)
    changes = _audit_diff(
        {},
        _work_type_snapshot(work_type),
        [
            ("code", "编码", None),
            ("name", "名称", None),
            ("work_type_category", "工种分类", None),
            ("sort", "排序", None),
            ("status", "状态", STATUS_LABELS),
            ("remark", "备注", None),
        ],
    )
    _audit_entity("education_work_type", work_type.id, work_type.name, f"新增工种【{work_type.name}】", changes)
    return work_type


def update_work_type(db: Session, work_type_id: int, payload: WorkTypeUpdateRequest) -> WorkType:
    """Update an existing work type."""
    work_type = _get_work_type_or_404(db, work_type_id)
    before = _work_type_snapshot(work_type)
    name = payload.name.strip()
    _ensure_unique_field(db, WorkType, "name", name, "工种名称已存在", current_id=work_type_id)

    work_type.name = name
    work_type.work_type_category = _normalize_text(payload.work_type_category)
    work_type.sort = payload.sort
    work_type.status = _normalize_status(payload.status)
    work_type.remark = _normalize_text(payload.remark)
    work_type.updated_by = 1
    _set_work_type_code(db, work_type)
    db.add(work_type)
    changes = _audit_diff(before, _work_type_snapshot(work_type), [
        ("code", "编码", None),
        ("name", "名称", None),
        ("work_type_category", "工种分类", None),
        ("sort", "排序", None),
        ("status", "状态", STATUS_LABELS),
        ("remark", "备注", None),
    ])
    _audit_entity(
        "education_work_type",
        work_type.id,
        work_type.name,
        f"修改工种【{work_type.name}】" + ("；".join([f"{item['fieldName']}由【{item['oldValue']}】改为【{item['newValue']}】" for item in changes]) if changes else "，未变更字段"),
        changes,
    )
    db.commit()
    db.refresh(work_type)
    return work_type


def update_work_type_status(db: Session, work_type_id: int, payload: StatusUpdateRequest) -> WorkType:
    """Update the status of a work type."""
    work_type = _get_work_type_or_404(db, work_type_id)
    before_status = work_type.status
    work_type.status = _normalize_status(payload.status)
    work_type.updated_by = 1
    db.add(work_type)
    changes = [
        {"field": "status", "fieldName": "状态", "oldValue": _display_value(before_status, STATUS_LABELS), "newValue": _display_value(work_type.status, STATUS_LABELS)},
    ]
    _audit_entity(
        "education_work_type",
        work_type.id,
        work_type.name,
        f"将工种【{work_type.name}】状态由【{_display_value(before_status, STATUS_LABELS)}】改为【{_display_value(work_type.status, STATUS_LABELS)}】",
        changes,
    )
    db.commit()
    db.refresh(work_type)
    return work_type


def list_work_type_course_names(
    db: Session,
    work_type_id: int | None = None,
    keyword: str | None = None,
    status: str | None = None,
) -> list[tuple[WorkTypeCourseName, str | None]]:
    """List configured schedule course names with optional filters."""
    query = (
        db.query(WorkTypeCourseName, WorkType.name)
        .join(WorkType, WorkType.id == WorkTypeCourseName.work_type_id)
        .filter(WorkTypeCourseName.is_deleted.is_(False), WorkType.is_deleted.is_(False))
    )
    if work_type_id is not None:
        query = query.filter(WorkTypeCourseName.work_type_id == work_type_id)
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(WorkTypeCourseName.course_name.ilike(like))
    normalized_status = _normalize_text(status)
    if normalized_status:
        query = query.filter(WorkTypeCourseName.status == _normalize_status(normalized_status))
    return (
        query.order_by(
            WorkType.sort.asc(),
            WorkType.id.asc(),
            _disabled_last_ordering(WorkTypeCourseName),
            WorkTypeCourseName.sort.asc(),
            WorkTypeCourseName.id.asc(),
        )
        .all()
    )


def _ensure_work_type_course_name_unique(
    db: Session,
    work_type_id: int,
    course_name: str,
    current_id: int | None = None,
) -> None:
    """Ensure a course name is unique under one work type."""
    query = db.query(WorkTypeCourseName).filter(
        WorkTypeCourseName.work_type_id == work_type_id,
        WorkTypeCourseName.course_name == course_name,
        WorkTypeCourseName.is_deleted.is_(False),
    )
    if current_id is not None:
        query = query.filter(WorkTypeCourseName.id != current_id)
    if query.first() is not None:
        raise AppError("WORK-TYPE-COURSE-NAME-CONFLICT-001", "同一工种下课程名称已存在", 409)


def create_work_type_course_name(db: Session, payload: WorkTypeCourseNameCreateRequest) -> WorkTypeCourseName:
    """Create one schedule course-name configuration."""
    work_type = _get_work_type_or_404(db, payload.work_type_id)
    course_name = payload.course_name.strip()
    _ensure_work_type_course_name_unique(db, payload.work_type_id, course_name)
    item = WorkTypeCourseName(
        work_type_id=payload.work_type_id,
        course_name=course_name,
        sort=payload.sort,
        status=_normalize_status(payload.status),
        remark=_normalize_text(payload.remark),
        created_by=1,
        updated_by=1,
    )
    db.add(item)
    db.flush()
    changes = _audit_diff(
        {},
        _work_type_course_name_snapshot(item),
        [
            ("work_type_id", "所属工种", None),
            ("course_name", "课程名称", None),
            ("sort", "排序", None),
            ("status", "状态", STATUS_LABELS),
            ("remark", "备注", None),
        ],
    )
    _audit_entity(
        "settings_work_type_course_name",
        item.id,
        item.course_name,
        f"新增课程名称【{item.course_name}】（工种【{work_type.name}】）",
        changes,
    )
    db.commit()
    db.refresh(item)
    return item


def update_work_type_course_name(
    db: Session,
    course_name_id: int,
    payload: WorkTypeCourseNameUpdateRequest,
) -> WorkTypeCourseName:
    """Update one schedule course-name configuration."""
    item = _get_work_type_course_name_or_404(db, course_name_id)
    before = _work_type_course_name_snapshot(item)
    work_type = _get_work_type_or_404(db, payload.work_type_id)
    course_name = payload.course_name.strip()
    _ensure_work_type_course_name_unique(db, payload.work_type_id, course_name, current_id=course_name_id)
    item.work_type_id = payload.work_type_id
    item.course_name = course_name
    item.sort = payload.sort
    item.status = _normalize_status(payload.status)
    item.remark = _normalize_text(payload.remark)
    item.updated_by = 1
    db.add(item)
    changes = _audit_diff(
        before,
        _work_type_course_name_snapshot(item),
        [
            ("work_type_id", "所属工种", None),
            ("course_name", "课程名称", None),
            ("sort", "排序", None),
            ("status", "状态", STATUS_LABELS),
            ("remark", "备注", None),
        ],
    )
    _audit_entity(
        "settings_work_type_course_name",
        item.id,
        item.course_name,
        f"修改课程名称【{item.course_name}】（工种【{work_type.name}】）",
        changes,
    )
    db.commit()
    db.refresh(item)
    return item


def update_work_type_course_name_status(
    db: Session,
    course_name_id: int,
    payload: StatusUpdateRequest,
) -> WorkTypeCourseName:
    """Update the status of one schedule course-name configuration."""
    item = _get_work_type_course_name_or_404(db, course_name_id)
    work_type = _get_work_type_or_404(db, item.work_type_id)
    before_status = item.status
    item.status = _normalize_status(payload.status)
    item.updated_by = 1
    db.add(item)
    changes = [
        {
            "field": "status",
            "fieldName": "状态",
            "oldValue": _display_value(before_status, STATUS_LABELS),
            "newValue": _display_value(item.status, STATUS_LABELS),
        },
    ]
    _audit_entity(
        "settings_work_type_course_name",
        item.id,
        item.course_name,
        f"将课程名称【{item.course_name}】状态由【{_display_value(before_status, STATUS_LABELS)}】改为【{_display_value(item.status, STATUS_LABELS)}】（工种【{work_type.name}】）",
        changes,
    )
    db.commit()
    db.refresh(item)
    return item


def delete_work_type_course_name(db: Session, course_name_id: int) -> WorkTypeCourseName:
    """Soft delete one schedule course-name configuration."""
    item = _get_work_type_course_name_or_404(db, course_name_id)
    work_type = _get_work_type_or_404(db, item.work_type_id)
    item.is_deleted = True
    item.updated_by = 1
    db.add(item)
    _audit_entity(
        "settings_work_type_course_name",
        item.id,
        item.course_name,
        f"删除课程名称【{item.course_name}】（工种【{work_type.name}】）",
        [{"field": "is_deleted", "fieldName": "删除状态", "oldValue": "否", "newValue": "是"}],
    )
    db.commit()
    db.refresh(item)
    return item


def create_work_level(db: Session, payload: WorkLevelCreateRequest) -> WorkLevel:
    """Create a new work level."""
    work_type = _get_work_type_or_404(db, payload.work_type_id)
    name = payload.name.strip()

    if (
        db.query(WorkLevel)
        .filter(
            WorkLevel.work_type_id == payload.work_type_id,
            WorkLevel.name == name,
            WorkLevel.is_deleted.is_(False),
        )
        .first()
        is not None
    ):
        raise AppError("WORK-LEVEL-CONFLICT-001", "同一工种下等级名称已存在", 409)

    work_level = WorkLevel(
        work_type_id=payload.work_type_id,
        code=pending_code(),
        name=name,
        sort=payload.sort,
        status=_normalize_status(payload.status),
        remark=_normalize_text(payload.remark),
        created_by=1,
        updated_by=1,
    )
    db.add(work_level)
    db.flush()
    _set_work_level_code(db, work_level, work_type)
    changes = _audit_diff(
        {},
        _work_level_snapshot(work_level),
        [
            ("work_type_id", "所属工种", None),
            ("code", "编码", None),
            ("name", "名称", None),
            ("sort", "排序", None),
            ("status", "状态", STATUS_LABELS),
            ("remark", "备注", None),
        ],
    )
    _audit_entity(
        "education_work_level",
        work_level.id,
        work_level.name,
        f"新增等级【{work_level.name}】（工种【{work_type.name}】）",
        changes,
    )
    db.commit()
    db.refresh(work_level)
    return work_level


def update_work_level(db: Session, work_level_id: int, payload: WorkLevelUpdateRequest) -> WorkLevel:
    """Update an existing work level."""
    work_level = _get_work_level_or_404(db, work_level_id)
    before = _work_level_snapshot(work_level)
    work_type = _get_work_type_or_404(db, payload.work_type_id)

    if work_level.work_type_id != payload.work_type_id:
        has_direction = (
            db.query(WorkDirection)
            .filter(
                WorkDirection.work_level_id == work_level_id,
                WorkDirection.is_deleted.is_(False),
            )
            .first()
            is not None
        )
        has_certificate = (
            db.query(Certificate)
            .filter(
                Certificate.work_level_id == work_level_id,
                Certificate.is_deleted.is_(False),
            )
            .first()
            is not None
        )
        if has_direction or has_certificate:
            raise AppError("WORK-LEVEL-SCOPE-002", "该等级已被方向或证书使用，不能调整所属工种", 400)

    name = payload.name.strip()

    if (
        db.query(WorkLevel)
        .filter(
            WorkLevel.work_type_id == payload.work_type_id,
            WorkLevel.name == name,
            WorkLevel.is_deleted.is_(False),
            WorkLevel.id != work_level_id,
        )
        .first()
        is not None
    ):
        raise AppError("WORK-LEVEL-CONFLICT-001", "同一工种下等级名称已存在", 409)

    work_level.work_type_id = payload.work_type_id
    work_level.name = name
    work_level.sort = payload.sort
    work_level.status = _normalize_status(payload.status)
    work_level.remark = _normalize_text(payload.remark)
    work_level.updated_by = 1
    _set_work_level_code(db, work_level, work_type)
    db.add(work_level)
    db.commit()
    db.refresh(work_level)
    changes = _audit_diff(
        before,
        _work_level_snapshot(work_level),
        [
            ("work_type_id", "所属工种", None),
            ("code", "编码", None),
            ("name", "名称", None),
            ("sort", "排序", None),
            ("status", "状态", STATUS_LABELS),
            ("remark", "备注", None),
        ],
    )
    _audit_entity(
        "education_work_level",
        work_level.id,
        work_level.name,
        f"修改等级【{work_level.name}】（工种【{work_type.name}】）",
        changes,
    )
    return work_level


def update_work_level_status(db: Session, work_level_id: int, payload: StatusUpdateRequest) -> WorkLevel:
    """Update the status of a work level."""
    work_level = _get_work_level_or_404(db, work_level_id)
    before_status = work_level.status
    work_level.status = _normalize_status(payload.status)
    work_level.updated_by = 1
    db.add(work_level)
    db.commit()
    db.refresh(work_level)
    changes = [
        {"field": "status", "fieldName": "状态", "oldValue": _display_value(before_status, STATUS_LABELS), "newValue": _display_value(work_level.status, STATUS_LABELS)},
    ]
    _audit_entity(
        "education_work_level",
        work_level.id,
        work_level.name,
        f"将等级【{work_level.name}】状态由【{_display_value(before_status, STATUS_LABELS)}】改为【{_display_value(work_level.status, STATUS_LABELS)}】",
        changes,
    )
    return work_level


def create_work_direction(db: Session, payload: WorkDirectionCreateRequest) -> WorkDirection:
    """Create a new work direction."""
    work_type = _get_work_type_or_404(db, payload.work_type_id)
    work_level = _validate_work_level_scope(db, payload.work_type_id, payload.work_level_id)

    name = payload.name.strip()
    _ensure_work_direction_name_unique(db, payload.work_type_id, payload.work_level_id, name)

    work_direction = WorkDirection(
        work_type_id=payload.work_type_id,
        work_level_id=payload.work_level_id,
        code=pending_code(),
        name=name,
        sort=payload.sort,
        status=_normalize_status(payload.status),
        remark=_normalize_text(payload.remark),
        created_by=1,
        updated_by=1,
    )
    db.add(work_direction)
    db.flush()
    _set_work_direction_code(db, work_direction, work_type, work_level)
    db.commit()
    db.refresh(work_direction)
    changes = _audit_diff(
        {},
        _work_direction_snapshot(work_direction),
        [
            ("work_type_id", "所属工种", None),
            ("work_level_id", "所属等级", None),
            ("code", "编码", None),
            ("name", "名称", None),
            ("sort", "排序", None),
            ("status", "状态", STATUS_LABELS),
            ("remark", "备注", None),
        ],
    )
    _audit_entity(
        "education_work_direction",
        work_direction.id,
        work_direction.name,
        f"新增方向【{work_direction.name}】（{_joined_scope_label(work_type.name, work_level.name if work_level else None, None)}）",
        changes,
    )
    return work_direction


def update_work_direction(
    db: Session,
    work_direction_id: int,
    payload: WorkDirectionUpdateRequest,
) -> WorkDirection:
    """Update an existing work direction."""
    work_direction = _get_work_direction_or_404(db, work_direction_id)
    before = _work_direction_snapshot(work_direction)
    work_type = _get_work_type_or_404(db, payload.work_type_id)
    work_level = _validate_work_level_scope(db, payload.work_type_id, payload.work_level_id)

    if (
        work_direction.work_type_id != payload.work_type_id
        or work_direction.work_level_id != payload.work_level_id
    ):
        has_certificate = (
            db.query(Certificate)
            .filter(
                Certificate.work_direction_id == work_direction_id,
                Certificate.is_deleted.is_(False),
            )
            .first()
            is not None
        )
        if has_certificate:
            raise AppError("WORK-DIRECTION-SCOPE-003", "该方向已被证书使用，不能调整所属工种或等级", 400)

    name = payload.name.strip()
    _ensure_work_direction_name_unique(
        db,
        payload.work_type_id,
        payload.work_level_id,
        name,
        current_id=work_direction_id,
    )

    work_direction.work_type_id = payload.work_type_id
    work_direction.work_level_id = payload.work_level_id
    work_direction.name = name
    work_direction.sort = payload.sort
    work_direction.status = _normalize_status(payload.status)
    work_direction.remark = _normalize_text(payload.remark)
    work_direction.updated_by = 1
    _set_work_direction_code(db, work_direction, work_type, work_level)
    db.add(work_direction)
    db.commit()
    db.refresh(work_direction)
    changes = _audit_diff(
        before,
        _work_direction_snapshot(work_direction),
        [
            ("work_type_id", "所属工种", None),
            ("work_level_id", "所属等级", None),
            ("code", "编码", None),
            ("name", "名称", None),
            ("sort", "排序", None),
            ("status", "状态", STATUS_LABELS),
            ("remark", "备注", None),
        ],
    )
    _audit_entity(
        "education_work_direction",
        work_direction.id,
        work_direction.name,
        f"修改方向【{work_direction.name}】（{_joined_scope_label(work_type.name, work_level.name if work_level else None, None)}）",
        changes,
    )
    return work_direction


def update_work_direction_status(
    db: Session,
    work_direction_id: int,
    payload: StatusUpdateRequest,
) -> WorkDirection:
    """Update the status of a work direction."""
    work_direction = _get_work_direction_or_404(db, work_direction_id)
    before_status = work_direction.status
    work_direction.status = _normalize_status(payload.status)
    work_direction.updated_by = 1
    db.add(work_direction)
    db.commit()
    db.refresh(work_direction)
    work_type = _get_work_type_or_404(db, work_direction.work_type_id)
    work_level = _get_work_level_or_404(db, work_direction.work_level_id) if work_direction.work_level_id else None
    changes = [
        {"field": "status", "fieldName": "状态", "oldValue": _display_value(before_status, STATUS_LABELS), "newValue": _display_value(work_direction.status, STATUS_LABELS)},
    ]
    _audit_entity(
        "education_work_direction",
        work_direction.id,
        work_direction.name,
        f"将方向【{work_direction.name}】状态由【{_display_value(before_status, STATUS_LABELS)}】改为【{_display_value(work_direction.status, STATUS_LABELS)}】（{_joined_scope_label(work_type.name, work_level.name if work_level else None, None)}）",
        changes,
    )
    return work_direction


def create_certificate(db: Session, payload: CertificateCreateRequest) -> Certificate:
    """Create a new certificate."""
    certificate_name = payload.certificate_name.strip()
    certificate_short_name = _normalize_certificate_short_name(certificate_name, payload.certificate_short_name)
    work_type = _get_work_type_or_404(db, payload.work_type_id)
    work_level = _validate_work_level_scope(db, payload.work_type_id, payload.work_level_id)
    work_direction = _validate_work_direction_scope(
        db,
        payload.work_type_id,
        payload.work_level_id,
        payload.work_direction_id,
    )
    _ensure_certificate_business_unique(
        db,
        certificate_name,
        payload.work_type_id,
        payload.work_level_id,
        payload.work_direction_id,
    )

    certificate = Certificate(
        certificate_name=certificate_name,
        certificate_short_name=certificate_short_name,
        certificate_code=pending_code(),
        certificate_category=_normalize_text(payload.certificate_category),
        work_type_id=payload.work_type_id,
        work_level_id=payload.work_level_id,
        work_direction_id=payload.work_direction_id,
        issuer=_normalize_text(payload.issuer),
        validity_period=payload.validity_period,
        renewal_required=payload.renewal_required,
        renewal_period=_validate_renewal_fields(
            payload.renewal_required,
            payload.renewal_period,
        ),
        status=_normalize_status(payload.status),
        description=_normalize_text(payload.description),
        remark=_normalize_text(payload.remark),
        created_by=1,
        updated_by=1,
    )
    db.add(certificate)
    db.flush()
    _set_certificate_code(db, certificate, work_type, work_level, work_direction)
    db.commit()
    db.refresh(certificate)
    changes = _audit_diff(
        {},
        _certificate_snapshot(certificate),
        [
            ("certificate_name", "证书名称", None),
            ("certificate_short_name", "证书简称", None),
            ("certificate_code", "证书编码", None),
            ("certificate_category", "证书类别", None),
            ("work_type_id", "所属工种", None),
            ("work_level_id", "所属等级", None),
            ("work_direction_id", "所属方向", None),
            ("issuer", "颁发机构", None),
            ("validity_period", "有效期", None),
            ("renewal_required", "是否续证", None),
            ("renewal_period", "续证周期", None),
            ("status", "状态", STATUS_LABELS),
            ("description", "说明", None),
            ("remark", "备注", None),
        ],
    )
    _audit_entity(
        "education_certificate",
        certificate.id,
        certificate.certificate_name,
        f"新增证书【{certificate.certificate_name}】（{_joined_scope_label(work_type.name, work_level.name if work_level else None, work_direction.name if work_direction else None)}）",
        changes,
    )
    return certificate


def update_certificate(
    db: Session,
    certificate_id: int,
    payload: CertificateUpdateRequest,
) -> Certificate:
    """Update an existing certificate."""
    certificate = _get_certificate_or_404(db, certificate_id)
    before = _certificate_snapshot(certificate)
    certificate_name = payload.certificate_name.strip()
    certificate_short_name = _normalize_certificate_short_name(certificate_name, payload.certificate_short_name)
    work_type = _get_work_type_or_404(db, payload.work_type_id)
    work_level = _validate_work_level_scope(db, payload.work_type_id, payload.work_level_id)
    work_direction = _validate_work_direction_scope(
        db,
        payload.work_type_id,
        payload.work_level_id,
        payload.work_direction_id,
    )
    _ensure_certificate_business_unique(
        db,
        certificate_name,
        payload.work_type_id,
        payload.work_level_id,
        payload.work_direction_id,
        current_id=certificate_id,
    )

    certificate.certificate_name = certificate_name
    certificate.certificate_short_name = certificate_short_name
    certificate.certificate_category = _normalize_text(payload.certificate_category)
    certificate.work_type_id = payload.work_type_id
    certificate.work_level_id = payload.work_level_id
    certificate.work_direction_id = payload.work_direction_id
    certificate.issuer = _normalize_text(payload.issuer)
    certificate.validity_period = payload.validity_period
    certificate.renewal_required = payload.renewal_required
    certificate.renewal_period = _validate_renewal_fields(
        payload.renewal_required,
        payload.renewal_period,
    )
    certificate.status = _normalize_status(payload.status)
    certificate.description = _normalize_text(payload.description)
    certificate.remark = _normalize_text(payload.remark)
    certificate.updated_by = 1
    _set_certificate_code(db, certificate, work_type, work_level, work_direction)
    db.add(certificate)
    db.commit()
    db.refresh(certificate)
    changes = _audit_diff(
        before,
        _certificate_snapshot(certificate),
        [
            ("certificate_name", "证书名称", None),
            ("certificate_short_name", "证书简称", None),
            ("certificate_code", "证书编码", None),
            ("certificate_category", "证书类别", None),
            ("work_type_id", "所属工种", None),
            ("work_level_id", "所属等级", None),
            ("work_direction_id", "所属方向", None),
            ("issuer", "颁发机构", None),
            ("validity_period", "有效期", None),
            ("renewal_required", "是否续证", None),
            ("renewal_period", "续证周期", None),
            ("status", "状态", STATUS_LABELS),
            ("description", "说明", None),
            ("remark", "备注", None),
        ],
    )
    _audit_entity(
        "education_certificate",
        certificate.id,
        certificate.certificate_name,
        f"修改证书【{certificate.certificate_name}】（{_joined_scope_label(work_type.name, work_level.name if work_level else None, work_direction.name if work_direction else None)}）",
        changes,
    )
    return certificate


def update_certificate_status(
    db: Session,
    certificate_id: int,
    payload: StatusUpdateRequest,
) -> Certificate:
    """Update the status of a certificate."""
    certificate = _get_certificate_or_404(db, certificate_id)
    before_status = certificate.status
    certificate.status = _normalize_status(payload.status)
    certificate.updated_by = 1
    db.add(certificate)
    db.commit()
    db.refresh(certificate)
    work_type = _get_work_type_or_404(db, certificate.work_type_id)
    work_level = _get_work_level_or_404(db, certificate.work_level_id) if certificate.work_level_id else None
    work_direction = _get_work_direction_or_404(db, certificate.work_direction_id) if certificate.work_direction_id else None
    changes = [
        {"field": "status", "fieldName": "状态", "oldValue": _display_value(before_status, STATUS_LABELS), "newValue": _display_value(certificate.status, STATUS_LABELS)},
    ]
    _audit_entity(
        "education_certificate",
        certificate.id,
        certificate.certificate_name,
        f"将证书【{certificate.certificate_name}】状态由【{_display_value(before_status, STATUS_LABELS)}】改为【{_display_value(certificate.status, STATUS_LABELS)}】（{_joined_scope_label(work_type.name, work_level.name if work_level else None, work_direction.name if work_direction else None)}）",
        changes,
    )
    return certificate


def list_work_types(
    db: Session,
    keyword: str | None = None,
    status: str | None = None,
) -> list[WorkType]:
    """List work types with optional keyword and status filters."""
    query = db.query(WorkType).filter(WorkType.is_deleted.is_(False))
    if keyword:
        query = query.filter(WorkType.name.ilike(f"%{keyword.strip()}%"))
    if status:
        query = query.filter(WorkType.status == status.strip().upper())
    return query.order_by(
        _disabled_last_ordering(WorkType),
        WorkType.sort.asc(),
        WorkType.id.asc(),
    ).all()


def list_work_levels(
    db: Session,
    work_type_id: int | None = None,
    keyword: str | None = None,
    status: str | None = None,
) -> list[tuple[WorkLevel, str | None]]:
    """List work levels with joined work-type names."""
    query = (
        db.query(WorkLevel, WorkType.name)
        .join(WorkType, WorkLevel.work_type_id == WorkType.id)
        .filter(WorkLevel.is_deleted.is_(False), WorkType.is_deleted.is_(False))
    )
    if work_type_id is not None:
        query = query.filter(WorkLevel.work_type_id == work_type_id)
    if keyword:
        query = query.filter(WorkLevel.name.ilike(f"%{keyword.strip()}%"))
    if status:
        query = query.filter(WorkLevel.status == status.strip().upper())
    return query.order_by(
        _disabled_last_ordering(WorkLevel),
        WorkType.sort.asc(),
        WorkLevel.sort.asc(),
        WorkLevel.id.asc(),
    ).all()


def list_work_directions(
    db: Session,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    keyword: str | None = None,
    status: str | None = None,
) -> list[tuple[WorkDirection, str | None, str | None]]:
    """List work directions with joined work-type and work-level names."""
    query = (
        db.query(WorkDirection, WorkType.name, WorkLevel.name)
        .join(WorkType, WorkDirection.work_type_id == WorkType.id)
        .outerjoin(WorkLevel, WorkDirection.work_level_id == WorkLevel.id)
        .filter(WorkDirection.is_deleted.is_(False), WorkType.is_deleted.is_(False))
    )
    if work_type_id is not None:
        query = query.filter(WorkDirection.work_type_id == work_type_id)
    if work_level_id is not None:
        query = query.filter(WorkDirection.work_level_id == work_level_id)
    if keyword:
        normalized = keyword.strip()
        query = query.filter(WorkDirection.name.ilike(f"%{normalized}%"))
    if status:
        query = query.filter(WorkDirection.status == status.strip().upper())
    return query.order_by(
        _disabled_last_ordering(WorkDirection),
        WorkType.sort.asc(),
        WorkLevel.sort.asc().nullsfirst(),
        WorkDirection.sort.asc(),
        WorkDirection.id.asc(),
    ).all()


def list_certificates(
    db: Session,
    keyword: str | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[tuple[Certificate, str | None, str | None, str | None]], int]:
    """List certificates with filter conditions and pagination."""
    query = (
        db.query(Certificate, WorkType.name, WorkLevel.name, WorkDirection.name)
        .join(WorkType, Certificate.work_type_id == WorkType.id)
        .outerjoin(WorkLevel, Certificate.work_level_id == WorkLevel.id)
        .outerjoin(WorkDirection, Certificate.work_direction_id == WorkDirection.id)
        .filter(Certificate.is_deleted.is_(False), WorkType.is_deleted.is_(False))
    )
    if keyword:
        normalized = keyword.strip()
        query = query.filter(
            (Certificate.certificate_name.ilike(f"%{normalized}%"))
            | (Certificate.certificate_code.ilike(f"%{normalized}%"))
        )
    if work_type_id is not None:
        query = query.filter(Certificate.work_type_id == work_type_id)
    if work_level_id is not None:
        query = query.filter(Certificate.work_level_id == work_level_id)
    if work_direction_id is not None:
        query = query.filter(Certificate.work_direction_id == work_direction_id)
    if status:
        query = query.filter(Certificate.status == status.strip().upper())

    total = query.count()
    rows = (
        query.order_by(
            _disabled_last_ordering(Certificate),
            Certificate.updated_at.desc(),
            Certificate.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def get_certificate_detail(
    db: Session,
    certificate_id: int,
) -> tuple[Certificate, str | None, str | None, str | None]:
    """Fetch a single certificate detail row with joined scope names."""
    row = (
        db.query(Certificate, WorkType.name, WorkLevel.name, WorkDirection.name)
        .join(WorkType, Certificate.work_type_id == WorkType.id)
        .outerjoin(WorkLevel, Certificate.work_level_id == WorkLevel.id)
        .outerjoin(WorkDirection, Certificate.work_direction_id == WorkDirection.id)
        .filter(Certificate.id == certificate_id, Certificate.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("CERTIFICATE-NOT_FOUND-001", "证书不存在", 404)
    return row
