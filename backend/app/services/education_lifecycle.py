from datetime import UTC, datetime
import re
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import COrder, Student
from app.models.certificate import Certificate, WorkType
from app.models.education_lifecycle import (
    EducationExamArrangement,
    EducationExamRule,
    EducationExamRuleSubject,
    EducationExamScore,
    EducationExamRuleTimeNode,
    EducationSyncTask,
    StudentMaterialField,
    StudentMaterialSubmission,
    WorkMaterialTemplate,
    WorkMaterialTemplateField,
)
from app.schemas.education_lifecycle import (
    ExamArrangementUpdateRequest,
    ExamRuleSaveRequest,
    LifecycleAdvanceRequest,
    MaterialFieldRequest,
    MaterialSubmissionSaveRequest,
    WorkMaterialTemplateRequest,
)
from app.services.crm import _get_scope_user_ids, _get_user_profile_map


LIFECYCLE_SCOPE_MODULE = "education:lifecycle:fire-operator:menu"
FIRE_OPERATOR_NAMES = {"消防设施操作员", "消防设施操作员证", "消操"}
MATERIAL_FIELD_TYPES = {
    "TEXT",
    "TEXTAREA",
    "NUMBER",
    "DATE",
    "TIME",
    "SELECT",
    "RADIO",
    "CHECKBOX",
    "BOOLEAN",
    "PHONE",
    "ID_CARD",
    "EMAIL",
    "ADDRESS",
    "IMAGE",
    "FILE",
}
FIELD_VALUE_SOURCES = {"STUDENT", "ORDER", "MATERIAL"}
STATUS_OPTIONS = {"ACTIVE", "DISABLED"}
EXAM_SUBJECT_MODES = {"SINGLE", "MULTI"}
EXAM_MONTH_DAY_PATTERN = re.compile(r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
LIFECYCLE_NODES = {
    "MATERIAL_FILLING": "资料填写",
    "MATERIAL_REVIEW": "资料审核",
    "PRE_REGISTRATION": "预报名",
    "EXAM_TIME_CONFIRMING": "考试时间确认",
    "MAKEUP_STUDENT": "补考学员",
    "PASSED_STUDENT": "考试通过学员",
}
NODE_NEXT_ACTIONS = {
    "MATERIAL_FILLING": "完善并提交报名资料",
    "MATERIAL_REVIEW": "审核资料并同步报名结果",
    "PRE_REGISTRATION": "确认预报名信息并等待考试时间",
    "EXAM_TIME_CONFIRMING": "通知学员确认考试时间",
    "MAKEUP_STUDENT": "提交补考报名",
    "PASSED_STUDENT": "跟进证书领取",
}
MATERIAL_STATUSES = {
    "NOT_STARTED": "未开始",
    "FILLING": "填写中",
    "INCOMPLETE": "资料不完整",
    "PENDING_REVIEW": "待后台复核",
    "REJECTED": "资料有问题",
    "READY_TO_SUBMIT": "待核验报名",
    "SUBMITTED": "已提交报名待审核",
}
WARNING_STATUS_LABELS = {"NORMAL": "正常", "TIMEOUT": "超时预警", "ABNORMAL": "异常"}
NODE_STATUS_LABELS = {"IN_PROGRESS": "进行中", "PENDING": "待处理", "COMPLETED": "已完成", "TIMEOUT": "超时", "ABNORMAL": "异常"}
SYNC_TASK_LABELS = {
    "AUDIT_STATUS_SYNC": "同步审核信息",
    "EXAM_TIME_SYNC": "同步考试时间",
    "ADMISSION_TICKET_SYNC": "同步准考证信息",
    "SCORE_SYNC": "同步考试成绩",
    "LEGACY_EXAM_SYNC": "同步老系统考试时间和成绩",
}
EXAM_SCORE_STATUS_LABELS = {
    "WAIT_EXAM": "待考试",
    "SINGLE_PENDING_MAKEUP": "单科未通过(待补考)",
    "ALL_PENDING_MAKEUP": "全科未通过(待补考)",
    "SINGLE_FAILED": "单科未通过",
    "ALL_FAILED": "全科未通过",
    "PASSED": "已通过",
}
PASS_STATUS_LABELS = {"UNKNOWN": "待考试", "PASSED": "通过", "FAILED": "未通过", "ABSENT": "缺考"}


def _serialize_timestamp(value: object | None) -> str | None:
    """Serialize timestamps for JSON responses."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _normalize_text(value: str | None) -> str | None:
    """Trim one optional text value."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _parse_datetime(value: str | None) -> datetime | None:
    """Parse a frontend datetime string."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError("DATETIME-INVALID", "时间格式不正确", 400) from exc


def _has_submission_value(value_text: object | None, value_json: object | None, file_items: list[dict] | None) -> bool:
    """Return whether one submission actually contains a meaningful value."""
    if isinstance(value_text, str) and value_text.strip():
        return True
    if value_json not in (None, "", [], {}, False):
        return True
    return bool(file_items)


def _fire_work_type_ids(db: Session, work_type_id: int | None = None) -> list[int]:
    """Return work type ids for fire operator lifecycle queries."""
    if work_type_id:
        return [work_type_id]
    rows = db.query(WorkType.id).filter(WorkType.is_deleted.is_(False), WorkType.name.in_(FIRE_OPERATOR_NAMES)).all()
    return [row[0] for row in rows]


def _apply_order_scope(query, visible_user_ids: set[int] | None):
    """Apply related-user data scope to order-based education records."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(COrder.id.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    return query.filter(
        or_(
            COrder.owner_id.in_(sorted_ids),
            COrder.teacher_id.in_(sorted_ids),
            COrder.recruiter_id.in_(sorted_ids),
            COrder.source_owner_id.in_(sorted_ids),
            Student.owner_id.in_(sorted_ids),
            Student.recruiter_id.in_(sorted_ids),
            Student.source_owner_id.in_(sorted_ids),
            Student.created_by.in_(sorted_ids),
        )
    )


def serialize_material_field(item: StudentMaterialField) -> dict[str, Any]:
    """Serialize one material field definition."""
    return {
        "id": item.id,
        "fieldCode": item.field_code,
        "fieldName": item.field_name,
        "fieldType": item.field_type,
        "valueSource": item.value_source,
        "optionSource": item.option_source,
        "options": item.options_json or [],
        "validationRules": item.validation_rules or {},
        "placeholder": item.placeholder,
        "helpText": item.help_text,
        "exampleFileUrl": item.example_file_url,
        "isSensitive": item.is_sensitive,
        "isFile": item.is_file,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def list_material_fields(db: Session, keyword: str | None = None, field_type: str | None = None, status: str | None = None, page: int = 1, page_size: int = 20) -> tuple[list[dict], int]:
    """List student material fields with backend pagination."""
    query = db.query(StudentMaterialField).filter(StudentMaterialField.is_deleted.is_(False))
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(StudentMaterialField.field_code.ilike(like), StudentMaterialField.field_name.ilike(like)))
    if field_type:
        query = query.filter(StudentMaterialField.field_type == field_type.strip().upper())
    if status:
        query = query.filter(StudentMaterialField.status == status.strip().upper())
    total = query.count()
    rows = query.order_by(StudentMaterialField.created_at.desc(), StudentMaterialField.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return [serialize_material_field(item) for item in rows], total


def _validate_field_payload(db: Session, payload: MaterialFieldRequest, field_id: int | None = None) -> None:
    """Validate a material field save request."""
    if payload.field_type.strip().upper() not in MATERIAL_FIELD_TYPES:
        raise AppError("MATERIAL-FIELD-TYPE-INVALID", "资料字段类型不正确", 400)
    if payload.value_source.strip().upper() not in FIELD_VALUE_SOURCES:
        raise AppError("MATERIAL-FIELD-SOURCE-INVALID", "资料字段来源不正确", 400)
    if payload.status.strip().upper() not in STATUS_OPTIONS:
        raise AppError("MATERIAL-FIELD-STATUS-INVALID", "资料字段状态不正确", 400)
    query = db.query(StudentMaterialField.id).filter(StudentMaterialField.field_code == payload.field_code.strip(), StudentMaterialField.is_deleted.is_(False))
    if field_id is not None:
        query = query.filter(StudentMaterialField.id != field_id)
    if query.first() is not None:
        raise AppError("MATERIAL-FIELD-CODE-DUPLICATED", "资料字段编码已存在", 400)


def create_material_field(db: Session, current_user: UnifiedUser, payload: MaterialFieldRequest) -> dict:
    """Create one student material field definition."""
    _validate_field_payload(db, payload)
    item = StudentMaterialField(
        field_code=payload.field_code.strip(),
        field_name=payload.field_name.strip(),
        field_type=payload.field_type.strip().upper(),
        value_source=payload.value_source.strip().upper(),
        option_source=_normalize_text(payload.option_source),
        options_json=payload.options_json,
        validation_rules=payload.validation_rules,
        placeholder=_normalize_text(payload.placeholder),
        help_text=_normalize_text(payload.help_text),
        example_file_url=_normalize_text(payload.example_file_url),
        is_sensitive=payload.is_sensitive,
        is_file=payload.is_file or payload.field_type.strip().upper() == "FILE",
        status=payload.status.strip().upper(),
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=payload.remark,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("student_material_field", item.id, item.field_name)
    set_audit_content(f"新增学员资料字段【{item.field_name}】")
    return serialize_material_field(item)


def update_material_field(db: Session, current_user: UnifiedUser, field_id: int, payload: MaterialFieldRequest) -> dict:
    """Update one student material field definition."""
    item = db.query(StudentMaterialField).filter(StudentMaterialField.id == field_id, StudentMaterialField.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("MATERIAL-FIELD-NOT-FOUND", "资料字段不存在", 404)
    _validate_field_payload(db, payload, field_id)
    before = serialize_material_field(item)
    item.field_code = payload.field_code.strip()
    item.field_name = payload.field_name.strip()
    item.field_type = payload.field_type.strip().upper()
    item.value_source = payload.value_source.strip().upper()
    item.option_source = _normalize_text(payload.option_source)
    item.options_json = payload.options_json
    item.validation_rules = payload.validation_rules
    item.placeholder = _normalize_text(payload.placeholder)
    item.help_text = _normalize_text(payload.help_text)
    item.example_file_url = _normalize_text(payload.example_file_url)
    item.is_sensitive = payload.is_sensitive
    item.is_file = payload.is_file or item.field_type == "FILE"
    item.status = payload.status.strip().upper()
    item.updated_by = current_user.id
    item.remark = payload.remark
    db.commit()
    db.refresh(item)
    after = serialize_material_field(item)
    set_audit_target("student_material_field", item.id, item.field_name)
    set_audit_content(f"修改学员资料字段【{item.field_name}】")
    set_audit_diff({"before": before, "after": after})
    return after


def save_material_submissions(db: Session, current_user: UnifiedUser, order_id: int, payload: MaterialSubmissionSaveRequest) -> dict:
    """Save material submissions for one order and return derived material status."""
    order, student, certificate, _work_type = _order_context_or_404(db, order_id)
    template_rows = (
        db.query(WorkMaterialTemplateField, StudentMaterialField)
        .join(StudentMaterialField, WorkMaterialTemplateField.field_id == StudentMaterialField.id)
        .join(WorkMaterialTemplate, WorkMaterialTemplateField.template_id == WorkMaterialTemplate.id)
        .filter(
            WorkMaterialTemplate.work_type_id == (certificate.work_type_id if certificate else None),
            WorkMaterialTemplate.is_deleted.is_(False),
            WorkMaterialTemplate.status == "ACTIVE",
            StudentMaterialField.is_deleted.is_(False),
        )
        .order_by(WorkMaterialTemplateField.sort.asc(), WorkMaterialTemplateField.id.asc())
        .all()
    )
    field_map = {field.id: (relation, field) for relation, field in template_rows}
    submission_map = {item.field_id: item for item in _material_submissions(db, order.id)}
    submitted_field_ids: set[int] = set()
    now = datetime.now(UTC)
    for item in payload.items:
        relation_field = field_map.get(item.field_id)
        if relation_field is None:
            raise AppError("MATERIAL-SUBMISSION-FIELD-NOT-FOUND", "提交的资料字段不属于当前模板", 400)
        relation, field = relation_field
        if not relation.allow_student_fill and not relation.allow_admin_fill:
            raise AppError("MATERIAL-SUBMISSION-FIELD-NOT-ALLOW", "该资料字段不允许填写", 400)
        submission = submission_map.get(item.field_id)
        if submission is None:
            submission = StudentMaterialSubmission(
                order_id=order.id,
                student_id=student.id,
                field_id=field.id,
                field_code=field.field_code,
                field_name=relation.custom_label or field.field_name,
                submitted_by=current_user.id,
                submitted_at=now,
                created_by=current_user.id,
            )
            db.add(submission)
        submission.value_text = item.value_text.strip() if isinstance(item.value_text, str) else item.value_text
        submission.value_json = None if item.file_items else item.value_json
        submission.file_items = item.file_items
        submission.review_status = "PENDING"
        submission.updated_by = current_user.id
        submission.submitted_by = current_user.id
        submission.submitted_at = now
        submitted_field_ids.add(item.field_id)
    required_field_ids = {relation.field_id for relation, _ in template_rows if relation.is_required and relation.allow_student_fill}
    db.commit()
    filled_field_ids = {
        item.field_id
        for item in _material_submissions(db, order.id)
        if _has_submission_value(item.value_text, item.value_json, item.file_items)
    } | submitted_field_ids
    material_status = "READY_TO_SUBMIT" if (not required_field_ids or required_field_ids.issubset(filled_field_ids)) else "FILLING"
    current_node = "MATERIAL_FILLING"
    set_audit_target("student_material_submission", order.id, f"订单{order.id}资料提交")
    set_audit_content(f"保存学员【{student.student_name}】订单【{order.order_no}】资料")
    set_audit_diff({"orderId": order.id, "submittedFields": len(submitted_field_ids), "materialStatus": material_status, "currentNode": current_node})
    return {
        "lifecycleId": order.id,
        "orderId": order.id,
        "materialStatus": material_status,
        "currentNode": current_node,
        "items": [serialize_material_submission(item) for item in _material_submissions(db, order.id)],
    }


def _template_fields(db: Session, template_ids: list[int]) -> dict[int, list[dict]]:
    """Return template fields grouped by template id."""
    if not template_ids:
        return {}
    rows = (
        db.query(WorkMaterialTemplateField, StudentMaterialField)
        .join(StudentMaterialField, WorkMaterialTemplateField.field_id == StudentMaterialField.id)
        .filter(WorkMaterialTemplateField.template_id.in_(template_ids), StudentMaterialField.is_deleted.is_(False))
        .order_by(WorkMaterialTemplateField.sort.asc(), WorkMaterialTemplateField.id.asc())
        .all()
    )
    grouped: dict[int, list[dict]] = {}
    for relation, field in rows:
        grouped.setdefault(relation.template_id, []).append(
            {
                "id": relation.id,
                "fieldId": field.id,
                "fieldCode": field.field_code,
                "fieldName": relation.custom_label or field.field_name,
                "originalFieldName": field.field_name,
                "fieldType": field.field_type,
                "groupName": relation.group_name,
                "sort": relation.sort,
                "isRequired": relation.is_required,
                "allowStudentFill": relation.allow_student_fill,
                "allowAdminFill": relation.allow_admin_fill,
                "needReview": relation.need_review,
                "includeInOfficialSubmit": relation.include_in_official_submit,
            }
        )
    return grouped


def serialize_template(item: WorkMaterialTemplate, work_type_name: str | None, fields: list[dict] | None = None) -> dict[str, Any]:
    """Serialize one work material template."""
    return {
        "id": item.id,
        "workTypeId": item.work_type_id,
        "workTypeName": work_type_name,
        "templateName": item.template_name,
        "status": item.status,
        "description": item.description,
        "fields": fields or [],
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def _exam_rule_time_nodes(db: Session, rule_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    """Return exam rule time nodes grouped by rule id."""
    if not rule_ids:
        return {}
    rows = (
        db.query(EducationExamRuleTimeNode)
        .filter(EducationExamRuleTimeNode.rule_id.in_(rule_ids))
        .order_by(EducationExamRuleTimeNode.sort.asc(), EducationExamRuleTimeNode.id.asc())
        .all()
    )
    grouped: dict[int, list[dict[str, Any]]] = {}
    for item in rows:
        grouped.setdefault(item.rule_id, []).append(
            {
                "id": item.id,
                "nodeCode": item.node_code,
                "nodeName": item.node_name,
                "examMonthDay": item.exam_month_day,
                "sort": item.sort,
                "required": item.required,
                "remark": item.remark,
            }
        )
    return grouped


def _exam_rule_subjects(db: Session, rule_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    """Return exam rule subjects grouped by rule id."""
    if not rule_ids:
        return {}
    rows = (
        db.query(EducationExamRuleSubject)
        .filter(EducationExamRuleSubject.rule_id.in_(rule_ids))
        .order_by(EducationExamRuleSubject.sort.asc(), EducationExamRuleSubject.id.asc())
        .all()
    )
    grouped: dict[int, list[dict[str, Any]]] = {}
    for item in rows:
        grouped.setdefault(item.rule_id, []).append(
            {
                "id": item.id,
                "subjectCode": item.subject_code,
                "subjectName": item.subject_name,
                "passScore": item.pass_score,
                "sort": item.sort,
                "required": item.required,
                "remark": item.remark,
            }
        )
    return grouped


def serialize_exam_rule(
    item: EducationExamRule,
    work_type_name: str | None,
    time_nodes: list[dict[str, Any]] | None = None,
    subjects: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Serialize one exam rule for API responses."""
    return {
        "id": item.id,
        "workTypeId": item.work_type_id,
        "workTypeName": work_type_name,
        "ruleName": item.rule_name,
        "subjectMode": item.subject_mode,
        "freeMakeupCount": item.free_makeup_count,
        "freeMakeupValidDays": item.free_makeup_valid_days,
        "status": item.status,
        "remark": item.remark,
        "timeNodes": time_nodes or [],
        "subjects": subjects or [],
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def _normalize_subject_code(name_or_code: str, index: int) -> str:
    """Build a stable subject code for one rule subject."""
    normalized = _normalize_text(name_or_code)
    if normalized is None:
        return f"SUBJECT_{index + 1}"
    return normalized.upper().replace(" ", "_")


def _validate_exam_rule_payload(db: Session, payload: ExamRuleSaveRequest, rule_id: int | None = None) -> WorkType:
    """Validate an exam rule save request and return its work type."""
    work_type = db.query(WorkType).filter(WorkType.id == payload.work_type_id, WorkType.is_deleted.is_(False)).first()
    if work_type is None:
        raise AppError("WORK-TYPE-NOT-FOUND", "工种不存在", 404)
    if payload.subject_mode.strip().upper() not in EXAM_SUBJECT_MODES:
        raise AppError("EXAM-RULE-SUBJECT-MODE-INVALID", "考试科目模式不正确", 400)
    if payload.status.strip().upper() not in STATUS_OPTIONS:
        raise AppError("EXAM-RULE-STATUS-INVALID", "考试规则状态不正确", 400)
    if not payload.subjects:
        raise AppError("EXAM-RULE-SUBJECT-REQUIRED", "至少需要配置一个考试科目", 400)
    if payload.subject_mode.strip().upper() == "SINGLE" and len(payload.subjects) != 1:
        raise AppError("EXAM-RULE-SINGLE-SUBJECT-INVALID", "单科目考试只能配置一个科目", 400)
    subject_codes = [item.subject_code.strip().upper() for item in payload.subjects]
    if len(subject_codes) != len(set(subject_codes)):
        raise AppError("EXAM-RULE-SUBJECT-DUPLICATED", "考试科目编码不能重复", 400)
    exam_dates = [item.exam_month_day.strip() for item in payload.time_nodes]
    invalid_dates = [item for item in exam_dates if not EXAM_MONTH_DAY_PATTERN.fullmatch(item)]
    if invalid_dates:
        raise AppError("EXAM-RULE-EXAM-DATE-INVALID", "考试日期格式应为 MM-DD，例如 05-01", 400)
    if len(exam_dates) != len(set(exam_dates)):
        raise AppError("EXAM-RULE-EXAM-DATE-DUPLICATED", "年度考试日期不能重复", 400)
    node_codes = [
        (item.node_code or f"EXAM_{item.exam_month_day.strip().replace('-', '')}").strip().upper()
        for item in payload.time_nodes
    ]
    if len(node_codes) != len(set(node_codes)):
        raise AppError("EXAM-RULE-TIME-NODE-DUPLICATED", "考试时间节点编码不能重复", 400)
    duplicated = db.query(EducationExamRule.id).filter(EducationExamRule.work_type_id == payload.work_type_id, EducationExamRule.is_deleted.is_(False))
    if rule_id is not None:
        duplicated = duplicated.filter(EducationExamRule.id != rule_id)
    if duplicated.first() is not None:
        raise AppError("EXAM-RULE-WORK-TYPE-DUPLICATED", "该工种已配置考试规则", 400)
    return work_type


def list_exam_rules(
    db: Session,
    work_type_id: int | None = None,
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """List exam rules with backend filters and pagination."""
    query = (
        db.query(EducationExamRule, WorkType.name)
        .join(WorkType, EducationExamRule.work_type_id == WorkType.id)
        .filter(EducationExamRule.is_deleted.is_(False), WorkType.is_deleted.is_(False))
    )
    if work_type_id:
        query = query.filter(EducationExamRule.work_type_id == work_type_id)
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(EducationExamRule.rule_name.ilike(like), WorkType.name.ilike(like)))
    if status:
        query = query.filter(EducationExamRule.status == status.strip().upper())
    total = query.count()
    rows = query.order_by(EducationExamRule.created_at.desc(), EducationExamRule.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    rule_ids = [row[0].id for row in rows]
    time_node_map = _exam_rule_time_nodes(db, rule_ids)
    subject_map = _exam_rule_subjects(db, rule_ids)
    return [
        serialize_exam_rule(item, work_type_name, time_node_map.get(item.id, []), subject_map.get(item.id, []))
        for item, work_type_name in rows
    ], total


def get_exam_rule_detail(db: Session, rule_id: int) -> dict[str, Any]:
    """Return one exam rule detail."""
    row = (
        db.query(EducationExamRule, WorkType.name)
        .join(WorkType, EducationExamRule.work_type_id == WorkType.id)
        .filter(EducationExamRule.id == rule_id, EducationExamRule.is_deleted.is_(False), WorkType.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("EXAM-RULE-NOT-FOUND", "考试规则不存在", 404)
    item, work_type_name = row
    return serialize_exam_rule(
        item,
        work_type_name,
        _exam_rule_time_nodes(db, [item.id]).get(item.id, []),
        _exam_rule_subjects(db, [item.id]).get(item.id, []),
    )


def save_exam_rule(db: Session, current_user: UnifiedUser, payload: ExamRuleSaveRequest, rule_id: int | None = None) -> dict[str, Any]:
    """Create or update one work-type exam rule."""
    work_type = _validate_exam_rule_payload(db, payload, rule_id)
    normalized_status = payload.status.strip().upper()
    normalized_mode = payload.subject_mode.strip().upper()
    rule_name = _normalize_text(payload.rule_name) or f"{work_type.name}考试规则"
    if rule_id is None:
        item = EducationExamRule(
            work_type_id=payload.work_type_id,
            rule_name=rule_name,
            subject_mode=normalized_mode,
            free_makeup_count=payload.free_makeup_count,
            free_makeup_valid_days=payload.free_makeup_valid_days,
            status=normalized_status,
            created_by=current_user.id,
            updated_by=current_user.id,
            remark=payload.remark,
        )
        db.add(item)
        db.flush()
        action = "新增"
    else:
        item = db.query(EducationExamRule).filter(EducationExamRule.id == rule_id, EducationExamRule.is_deleted.is_(False)).first()
        if item is None:
            raise AppError("EXAM-RULE-NOT-FOUND", "考试规则不存在", 404)
        item.work_type_id = payload.work_type_id
        item.rule_name = rule_name
        item.subject_mode = normalized_mode
        item.free_makeup_count = payload.free_makeup_count
        item.free_makeup_valid_days = payload.free_makeup_valid_days
        item.status = normalized_status
        item.updated_by = current_user.id
        item.remark = payload.remark
        db.query(EducationExamRuleTimeNode).filter(EducationExamRuleTimeNode.rule_id == item.id).delete(synchronize_session=False)
        db.query(EducationExamRuleSubject).filter(EducationExamRuleSubject.rule_id == item.id).delete(synchronize_session=False)
        action = "修改"
    for index, node in enumerate(payload.time_nodes):
        exam_month_day = node.exam_month_day.strip()
        node_code = (node.node_code or f"EXAM_{exam_month_day.replace('-', '')}").strip().upper()
        node_name = (node.node_name or f"{exam_month_day}考试").strip()
        db.add(
            EducationExamRuleTimeNode(
                rule_id=item.id,
                node_code=node_code,
                node_name=node_name,
                exam_month_day=exam_month_day,
                sort=node.sort or index + 1,
                offset_days=None,
                required=node.required,
                created_by=current_user.id,
                updated_by=current_user.id,
                remark=node.remark,
            )
        )
    for index, subject in enumerate(payload.subjects):
        db.add(
            EducationExamRuleSubject(
                rule_id=item.id,
                subject_code=subject.subject_code.strip().upper() or _normalize_subject_code(subject.subject_name, index),
                subject_name=subject.subject_name.strip(),
                pass_score=subject.pass_score,
                sort=subject.sort or index + 1,
                required=subject.required,
                created_by=current_user.id,
                updated_by=current_user.id,
                remark=subject.remark,
            )
        )
    db.commit()
    db.refresh(item)
    data = get_exam_rule_detail(db, item.id)
    set_audit_target("education_exam_rule", item.id, item.rule_name)
    set_audit_content(f"{action}工种【{work_type.name}】考试规则，科目数 {len(payload.subjects)}")
    set_audit_diff(
        {
            "workTypeId": item.work_type_id,
            "subjectMode": item.subject_mode,
            "subjectCount": len(payload.subjects),
            "timeNodeCount": len(payload.time_nodes),
            "freeMakeupCount": item.free_makeup_count,
            "freeMakeupValidDays": item.free_makeup_valid_days,
        }
    )
    return data


def _material_submissions(db: Session, order_id: int) -> list[StudentMaterialSubmission]:
    """Load material submissions for one order."""
    return (
        db.query(StudentMaterialSubmission)
        .filter(StudentMaterialSubmission.order_id == order_id)
        .order_by(StudentMaterialSubmission.created_at.desc(), StudentMaterialSubmission.id.desc())
        .all()
    )


def serialize_material_submission(item: StudentMaterialSubmission) -> dict[str, Any]:
    """Serialize one material submission item."""
    return {
        "id": item.id,
        "lifecycleId": item.order_id,
        "orderId": item.order_id,
        "studentId": item.student_id,
        "fieldId": item.field_id,
        "fieldCode": item.field_code,
        "fieldName": item.field_name,
        "valueText": item.value_text,
        "valueJson": item.value_json,
        "fileItems": item.file_items or [],
        "reviewStatus": item.review_status,
        "issueReason": item.issue_reason,
        "submittedBy": item.submitted_by,
        "submittedAt": _serialize_timestamp(item.submitted_at),
        "reviewedBy": item.reviewed_by,
        "reviewedAt": _serialize_timestamp(item.reviewed_at),
        "remark": item.remark,
    }


def _order_context_or_404(db: Session, order_id: int) -> tuple[COrder, Student, Certificate | None, WorkType | None]:
    """Fetch one order context or raise a business error."""
    row = (
        db.query(COrder, Student, Certificate, WorkType)
        .join(Student, COrder.student_id == Student.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .filter(COrder.id == order_id, COrder.is_deleted.is_(False), Student.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("ORDER-NOT-FOUND", "报名订单不存在", 404)
    return row


def _material_status_for_order(db: Session, order: COrder, certificate: Certificate | None) -> str:
    """Derive material status from configured template and submitted values."""
    if certificate is None:
        return "NOT_STARTED"
    template = (
        db.query(WorkMaterialTemplate)
        .filter(WorkMaterialTemplate.work_type_id == certificate.work_type_id, WorkMaterialTemplate.is_deleted.is_(False), WorkMaterialTemplate.status == "ACTIVE")
        .first()
    )
    if template is None:
        return "READY_TO_SUBMIT"
    required_ids = {
        row[0]
        for row in db.query(WorkMaterialTemplateField.field_id)
        .filter(WorkMaterialTemplateField.template_id == template.id, WorkMaterialTemplateField.is_required.is_(True), WorkMaterialTemplateField.allow_student_fill.is_(True))
        .all()
    }
    submissions = _material_submissions(db, order.id)
    if not submissions:
        return "NOT_STARTED"
    if any(item.review_status == "REJECTED" for item in submissions):
        return "REJECTED"
    filled_ids = {
        item.field_id
        for item in submissions
        if _has_submission_value(item.value_text, item.value_json, item.file_items)
    }
    if required_ids and not required_ids.issubset(filled_ids):
        return "FILLING"
    return "READY_TO_SUBMIT"


def _node_status_for_node(node: str) -> str:
    """Return display status for one derived lifecycle node."""
    return "COMPLETED" if node == "PASSED_STUDENT" else "IN_PROGRESS"


def _attempt_groups(scores: list[EducationExamScore]) -> list[tuple[tuple[int, int], list[EducationExamScore]]]:
    """Group score rows by exam round and attempt."""
    grouped: dict[tuple[int, int], list[EducationExamScore]] = {}
    for item in scores:
        grouped.setdefault((item.round_no, item.attempt_no), []).append(item)
    return [(key, grouped[key]) for key in sorted(grouped)]


def _latest_attempt_scores(scores: list[EducationExamScore]) -> list[EducationExamScore]:
    """Return subject scores for the latest exam attempt."""
    groups = _attempt_groups(scores)
    return groups[-1][1] if groups else []


def _first_attempt_scores(scores: list[EducationExamScore]) -> list[EducationExamScore]:
    """Return subject scores for the first formal exam attempt."""
    groups = _attempt_groups(scores)
    return groups[0][1] if groups else []


def _failed_subject_count(scores: list[EducationExamScore]) -> int:
    """Count failed or absent subject rows."""
    return sum(1 for item in scores if item.pass_status in {"FAILED", "ABSENT"})


def _is_makeup_candidate(scores: list[EducationExamScore]) -> bool:
    """Return whether the latest completed attempt is waiting for single-subject makeup."""
    latest_scores = _latest_attempt_scores(scores)
    if not latest_scores:
        return False
    if any(item.pass_status == "UNKNOWN" for item in latest_scores):
        return False
    return latest_scores[0].attempt_no == 1 and _failed_subject_count(latest_scores) == 1


def _is_double_failed_free_retake(scores: list[EducationExamScore]) -> bool:
    """Return whether the first formal exam failed on all subjects and can re-register for free."""
    first_scores = _first_attempt_scores(scores)
    return bool(
        first_scores
        and not any(item.pass_status == "UNKNOWN" for item in first_scores)
        and _failed_subject_count(first_scores) == len(first_scores)
    )


def _needs_material_resubmission(scores: list[EducationExamScore]) -> bool:
    """Return whether the latest score result should flow back to re-registration."""
    latest_scores = _latest_attempt_scores(scores)
    if not latest_scores or any(item.pass_status == "UNKNOWN" for item in latest_scores):
        return False
    failed_count = _failed_subject_count(latest_scores)
    if failed_count <= 0:
        return False
    if latest_scores[0].attempt_no == 1 and failed_count == 1:
        return False
    return True


def _derive_lifecycle_node(
    order: COrder,
    material_status: str,
    scores: list[EducationExamScore],
    arrangements: list[EducationExamArrangement],
    free_makeup_count: int | None,
) -> str:
    """Derive lifecycle node from order, material, exam time and score facts."""
    exam_status = _score_exam_status(scores, free_makeup_count)
    if exam_status == "PASSED" or order.exam_status == "PASSED":
        return "PASSED_STUDENT"
    if _is_makeup_candidate(scores):
        return "MAKEUP_STUDENT"
    if scores and _needs_material_resubmission(scores):
        return "MATERIAL_FILLING"
    if material_status not in {"READY_TO_SUBMIT", "SUBMITTED"}:
        return "MATERIAL_FILLING"
    if material_status == "SUBMITTED" or order.enrollment_status in {"REVIEWING", "SUBMITTED", "REJECTED", "FAILED"}:
        return "MATERIAL_REVIEW"
    if order.enrollment_status != "APPROVED":
        return "MATERIAL_FILLING"
    if not arrangements:
        return "PRE_REGISTRATION"
    return "EXAM_TIME_CONFIRMING"


def get_material_submissions(db: Session, current_user: UnifiedUser, order_id: int) -> dict[str, Any]:
    """Return the material template and submissions for one order."""
    order, student, certificate, _work_type = _order_context_or_404(db, order_id)
    template = (
        db.query(WorkMaterialTemplate, WorkType.name)
        .join(WorkType, WorkMaterialTemplate.work_type_id == WorkType.id)
        .filter(
            WorkMaterialTemplate.work_type_id == (certificate.work_type_id if certificate else None),
            WorkMaterialTemplate.is_deleted.is_(False),
            WorkMaterialTemplate.status == "ACTIVE",
            WorkType.is_deleted.is_(False),
        )
        .first()
    )
    field_map = _template_fields(db, [template[0].id] if template else [])
    template_data = serialize_template(template[0], template[1], field_map.get(template[0].id, [])) if template else None
    material_status = "SUBMITTED" if order.enrollment_status in {"REVIEWING", "APPROVED"} else _material_status_for_order(db, order, certificate)
    current_node = "MATERIAL_REVIEW" if material_status == "SUBMITTED" else "MATERIAL_FILLING"
    return {
        "lifecycleId": order.id,
        "orderId": order.id,
        "studentId": student.id,
        "materialStatus": material_status,
        "currentNode": current_node,
        "template": template_data,
        "items": [serialize_material_submission(item) for item in _material_submissions(db, order.id)],
    }


def list_work_material_templates(db: Session, work_type_id: int | None = None, keyword: str | None = None, status: str | None = None, page: int = 1, page_size: int = 20) -> tuple[list[dict], int]:
    """List work material templates with backend pagination."""
    query = db.query(WorkMaterialTemplate, WorkType.name).join(WorkType, WorkMaterialTemplate.work_type_id == WorkType.id).filter(WorkMaterialTemplate.is_deleted.is_(False), WorkType.is_deleted.is_(False))
    if work_type_id:
        query = query.filter(WorkMaterialTemplate.work_type_id == work_type_id)
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(WorkMaterialTemplate.template_name.ilike(like), WorkType.name.ilike(like)))
    if status:
        query = query.filter(WorkMaterialTemplate.status == status.strip().upper())
    total = query.count()
    rows = query.order_by(WorkMaterialTemplate.created_at.desc(), WorkMaterialTemplate.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    field_map = _template_fields(db, [row[0].id for row in rows])
    return [serialize_template(item, work_type_name, field_map.get(item.id, [])) for item, work_type_name in rows], total


def save_work_material_template(db: Session, current_user: UnifiedUser, payload: WorkMaterialTemplateRequest, template_id: int | None = None) -> dict:
    """Create or update one work material template."""
    work_type = db.query(WorkType).filter(WorkType.id == payload.work_type_id, WorkType.is_deleted.is_(False)).first()
    if work_type is None:
        raise AppError("WORK-TYPE-NOT-FOUND", "工种不存在", 404)
    duplicated = db.query(WorkMaterialTemplate.id).filter(WorkMaterialTemplate.work_type_id == payload.work_type_id, WorkMaterialTemplate.is_deleted.is_(False))
    if template_id is not None:
        duplicated = duplicated.filter(WorkMaterialTemplate.id != template_id)
    if duplicated.first() is not None:
        raise AppError("WORK-MATERIAL-TEMPLATE-DUPLICATED", "该工种已配置资料模板", 400)
    field_ids = [field.field_id for field in payload.fields]
    if len(field_ids) != len(set(field_ids)):
        raise AppError("WORK-MATERIAL-TEMPLATE-FIELD-DUPLICATED", "模板字段不能重复", 400)
    existing_count = db.query(func.count(StudentMaterialField.id)).filter(StudentMaterialField.id.in_(field_ids or [-1]), StudentMaterialField.is_deleted.is_(False)).scalar() or 0
    if existing_count != len(field_ids):
        raise AppError("MATERIAL-FIELD-NOT-FOUND", "模板中存在无效资料字段", 400)
    if template_id is None:
        item = WorkMaterialTemplate(work_type_id=payload.work_type_id, template_name=payload.template_name.strip(), status=payload.status.strip().upper(), description=payload.description, created_by=current_user.id, updated_by=current_user.id, remark=payload.remark)
        db.add(item)
        db.flush()
        action = "新增"
    else:
        item = db.query(WorkMaterialTemplate).filter(WorkMaterialTemplate.id == template_id, WorkMaterialTemplate.is_deleted.is_(False)).first()
        if item is None:
            raise AppError("WORK-MATERIAL-TEMPLATE-NOT-FOUND", "工种资料模板不存在", 404)
        item.work_type_id = payload.work_type_id
        item.template_name = payload.template_name.strip()
        item.status = payload.status.strip().upper()
        item.description = payload.description
        item.updated_by = current_user.id
        item.remark = payload.remark
        db.query(WorkMaterialTemplateField).filter(WorkMaterialTemplateField.template_id == item.id).delete(synchronize_session=False)
        action = "修改"
    for field in payload.fields:
        db.add(WorkMaterialTemplateField(template_id=item.id, field_id=field.field_id, group_name=_normalize_text(field.group_name), sort=field.sort, is_required=field.is_required, allow_student_fill=field.allow_student_fill, allow_admin_fill=field.allow_admin_fill, need_review=field.need_review, include_in_official_submit=field.include_in_official_submit, custom_label=_normalize_text(field.custom_label), custom_placeholder=_normalize_text(field.custom_placeholder), custom_help_text=_normalize_text(field.custom_help_text), validation_override=field.validation_override, created_by=current_user.id, updated_by=current_user.id, remark=field.remark))
    db.commit()
    db.refresh(item)
    fields = _template_fields(db, [item.id]).get(item.id, [])
    set_audit_target("work_material_template", item.id, item.template_name)
    set_audit_content(f"{action}工种【{work_type.name}】资料模板【{item.template_name}】，字段数 {len(fields)}")
    set_audit_diff({"fieldCount": len(fields), "workTypeId": item.work_type_id})
    return serialize_template(item, work_type.name, fields)


def lifecycle_base_query(db: Session, current_user: UnifiedUser, work_type_id: int | None = None):
    """Build the order-based lifecycle query scoped to the current user."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, LIFECYCLE_SCOPE_MODULE)
    query = (
        db.query(COrder, Student, Certificate, WorkType)
        .join(Student, COrder.student_id == Student.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .filter(COrder.is_deleted.is_(False), Student.is_deleted.is_(False))
    )
    work_type_ids = _fire_work_type_ids(db, work_type_id)
    if work_type_ids:
        query = query.filter(Certificate.work_type_id.in_(work_type_ids))
    return _apply_order_scope(query, visible_user_ids)


def _arrangements_for_orders(db: Session, order_ids: list[int]) -> dict[int, list[EducationExamArrangement]]:
    """Return exam arrangement rows grouped by order id."""
    if not order_ids:
        return {}
    rows = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id.in_(order_ids)).all()
    grouped: dict[int, list[EducationExamArrangement]] = {}
    for row in rows:
        if row.order_id is not None:
            grouped.setdefault(row.order_id, []).append(row)
    return grouped


def _free_makeup_map(db: Session) -> dict[int, int]:
    """Return free makeup count keyed by work type id."""
    return {
        row.work_type_id: row.free_makeup_count
        for row in db.query(EducationExamRule.work_type_id, EducationExamRule.free_makeup_count)
        .filter(EducationExamRule.is_deleted.is_(False), EducationExamRule.status == "ACTIVE")
        .all()
    }


def _derived_lifecycle_rows(db: Session, rows: list[tuple]) -> list[dict[str, Any]]:
    """Decorate order rows with derived lifecycle facts."""
    order_ids = [row[0].id for row in rows]
    score_map = _score_subjects_for_orders(db, order_ids)
    arrangement_map = _arrangements_for_orders(db, order_ids)
    makeup_map = _free_makeup_map(db)
    result: list[dict[str, Any]] = []
    for order, student, certificate, work_type in rows:
        material_status = "SUBMITTED" if order.enrollment_status in {"REVIEWING", "APPROVED"} else _material_status_for_order(db, order, certificate)
        scores = score_map.get(order.id, [])
        arrangements = arrangement_map.get(order.id, [])
        node = _derive_lifecycle_node(order, material_status, scores, arrangements, makeup_map.get(certificate.work_type_id if certificate else -1))
        latest_sync_at = max((item.synced_at for item in scores if item.synced_at), default=None)
        latest_exam_round = max([item.round_no for item in scores] or [1])
        result.append(
            {
                "id": order.id,
                "studentId": student.id,
                "studentName": student.student_name,
                "phone": student.phone,
                "idCardNo": student.id_card_no,
                "orderId": order.id,
                "orderNo": order.order_no,
                "productName": order.product_name,
                "certificateName": order.certificate_name or (certificate.certificate_name if certificate else None),
                "workTypeId": certificate.work_type_id if certificate else None,
                "workTypeName": work_type.name if work_type else None,
                "currentNode": node,
                "currentNodeName": LIFECYCLE_NODES.get(node, node),
                "nodeStatus": _node_status_for_node(node),
                "nodeStatusName": NODE_STATUS_LABELS.get(_node_status_for_node(node), _node_status_for_node(node)),
                "warningStatus": "NORMAL",
                "warningStatusName": WARNING_STATUS_LABELS["NORMAL"],
                "materialStatus": material_status,
                "materialStatusName": MATERIAL_STATUSES.get(material_status, material_status),
                "preRegistrationNo": None,
                "roundNo": latest_exam_round,
                "stayDays": 0,
                "nextAction": NODE_NEXT_ACTIONS.get(node),
                "isMakeup": _is_makeup_candidate(scores),
                "isFreeMakeup": _is_makeup_candidate(scores),
                "isDoubleFailedFreeRetake": _is_double_failed_free_retake(scores),
                "teacherId": order.teacher_id,
                "ownerId": order.owner_id or student.owner_id,
                "lastSyncedAt": _serialize_timestamp(latest_sync_at),
                "createdAt": _serialize_timestamp(order.created_at),
                "updatedAt": _serialize_timestamp(order.updated_at),
            }
        )
    return result


def lifecycle_overview(db: Session, current_user: UnifiedUser, work_type_id: int | None = None) -> dict[str, Any]:
    """Return lifecycle overview stats from order, material, exam time and score facts."""
    rows = lifecycle_base_query(db, current_user, work_type_id).all()
    derived_rows = _derived_lifecycle_rows(db, rows)
    node_counts = {node: 0 for node in LIFECYCLE_NODES}
    warning_count = 0
    material_incomplete = 0
    for item in derived_rows:
        node_counts[item["currentNode"]] = node_counts.get(item["currentNode"], 0) + 1
        if item["warningStatus"] != "NORMAL":
            warning_count += 1
        if item["materialStatus"] in {"NOT_STARTED", "FILLING", "INCOMPLETE", "REJECTED"}:
            material_incomplete += 1
    return {
        "total": len(derived_rows),
        "nodeCounts": [{"node": node, "nodeName": LIFECYCLE_NODES[node], "count": node_counts[node]} for node in LIFECYCLE_NODES],
        "cards": {
            "materialPending": node_counts["MATERIAL_FILLING"],
            "materialIncomplete": material_incomplete,
            "registrationPending": node_counts["MATERIAL_REVIEW"],
            "shortlistPending": node_counts["PRE_REGISTRATION"],
            "unselectedExamTime": node_counts["EXAM_TIME_CONFIRMING"],
            "scorePending": node_counts["EXAM_TIME_CONFIRMING"],
            "makeupPending": node_counts["MAKEUP_STUDENT"],
            "warningCount": warning_count,
            "archivedPassed": node_counts["PASSED_STUDENT"],
        },
    }


def list_lifecycles(db: Session, current_user: UnifiedUser, keyword: str | None = None, current_node: str | None = None, node_status: str | None = None, warning_status: str | None = None, material_status: str | None = None, teacher_id: int | None = None, work_type_id: int | None = None, page: int = 1, page_size: int = 20) -> tuple[list[dict], int, dict]:
    """List lifecycle rows derived from order facts with backend filters and pagination."""
    query = lifecycle_base_query(db, current_user, work_type_id)
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(Student.student_name.ilike(like), Student.phone.ilike(like), Student.id_card_no.ilike(like), COrder.order_no.ilike(like)))
    if teacher_id:
        query = query.filter(COrder.teacher_id == teacher_id)
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).all()
    decorated = _derived_lifecycle_rows(db, rows)
    if current_node:
        decorated = [item for item in decorated if item["currentNode"] == current_node]
    if node_status:
        decorated = [item for item in decorated if item["nodeStatus"] == node_status]
    if warning_status:
        decorated = [item for item in decorated if item["warningStatus"] == warning_status]
    if material_status:
        decorated = [item for item in decorated if item["materialStatus"] == material_status]
    total = len(decorated)
    paged = decorated[(page - 1) * page_size : page * page_size]
    user_ids = {user_id for item in paged for user_id in (item.get("teacherId"), item.get("ownerId")) if user_id is not None}
    user_map = _get_user_profile_map(db, user_ids)
    for item in paged:
        item["teacherName"] = user_map.get(item.get("teacherId") or -1, {}).get("name")
        item["ownerName"] = user_map.get(item.get("ownerId") or -1, {}).get("name")
    return paged, total, lifecycle_overview(db, current_user, work_type_id)


def get_student_material_context(db: Session, current_user: UnifiedUser, student_id: int, order_id: int | None = None) -> dict[str, Any]:
    """Return student material context by student id and latest order."""
    order = _student_order_for_materials(db, student_id, order_id=order_id)
    data = get_material_submissions(db, current_user, order.id)
    data["studentId"] = student_id
    data["orderId"] = order.id
    return data


def save_student_material_context(
    db: Session,
    current_user: UnifiedUser,
    student_id: int,
    payload: MaterialSubmissionSaveRequest,
    order_id: int | None = None,
) -> dict[str, Any]:
    """Save student materials by student id and latest order."""
    order = _student_order_for_materials(db, student_id, order_id=order_id)
    data = save_material_submissions(db, current_user, order.id, payload)
    data["studentId"] = student_id
    data["orderId"] = order.id
    return data


def _student_order_for_materials(db: Session, student_id: int, order_id: int | None = None) -> COrder:
    """Return the order used by student-list material actions."""
    query = db.query(COrder).filter(COrder.student_id == student_id, COrder.is_deleted.is_(False))
    if order_id:
        query = query.filter(COrder.id == order_id)
    item = query.order_by(COrder.created_at.desc(), COrder.id.desc()).first()
    if item is None:
        raise AppError("STUDENT-ORDER-NOT-FOUND", "该学员暂无可填写资料的报名订单", 404)
    return item


def advance_lifecycle(db: Session, current_user: UnifiedUser, order_id: int, payload: LifecycleAdvanceRequest) -> dict:
    """Create an auditable manual lifecycle transition hint for one order."""
    to_node = payload.to_node.strip().upper()
    if to_node not in LIFECYCLE_NODES:
        raise AppError("LIFECYCLE-NODE-INVALID", "生命周期节点不正确", 400)
    order, student, _certificate, _work_type = _order_context_or_404(db, order_id)
    set_audit_target("education_lifecycle_order", order.id, order.order_no)
    set_audit_content(f"登记学员【{student.student_name}】订单【{order.order_no}】生命周期操作【{LIFECYCLE_NODES[to_node]}】")
    set_audit_diff({"orderId": order.id, "toNode": to_node, "reason": payload.reason})
    return {"id": order.id, "currentNode": to_node, "currentNodeName": LIFECYCLE_NODES[to_node]}


def create_sync_task(db: Session, current_user: UnifiedUser, order_id: int, task_type: str) -> dict:
    """Create an order-based sync task placeholder."""
    normalized_type = task_type.strip().upper()
    if normalized_type not in SYNC_TASK_LABELS:
        raise AppError("SYNC-TASK-TYPE-INVALID", "同步任务类型不正确", 400)
    order, student, _certificate, _work_type = _order_context_or_404(db, order_id)
    task = EducationSyncTask(order_id=order.id, student_id=student.id, task_type=normalized_type, task_status="PENDING", request_payload={"orderId": order.id}, created_by=current_user.id, updated_by=current_user.id, remark="已创建同步任务，等待鉴定站同步服务接入执行")
    db.add(task)
    db.commit()
    db.refresh(task)
    set_audit_target("education_sync_task", task.id, SYNC_TASK_LABELS[normalized_type])
    set_audit_content(f"创建【{SYNC_TASK_LABELS[normalized_type]}】任务，订单ID {order.id}")
    return {"id": task.id, "taskType": task.task_type, "taskTypeName": SYNC_TASK_LABELS[task.task_type], "taskStatus": task.task_status, "remark": task.remark, "createdAt": _serialize_timestamp(task.created_at)}


def create_legacy_exam_sync_task(db: Session, current_user: UnifiedUser) -> dict:
    """Create one global legacy exam sync task for sync-service execution."""
    task = EducationSyncTask(
        order_id=None,
        student_id=None,
        task_type="LEGACY_EXAM_SYNC",
        task_status="PENDING",
        request_payload={"source": "jh-oa.exams"},
        created_by=current_user.id,
        updated_by=current_user.id,
        remark="已创建老系统考试时间和成绩同步任务，请由 sync-service 执行 sync-legacy-exams 完成落库",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    set_audit_target("education_sync_task", task.id, SYNC_TASK_LABELS[task.task_type])
    set_audit_content("创建老系统考试时间和成绩同步任务")
    return {
        "id": task.id,
        "taskType": task.task_type,
        "taskTypeName": SYNC_TASK_LABELS[task.task_type],
        "taskStatus": task.task_status,
        "remark": task.remark,
        "createdAt": _serialize_timestamp(task.created_at),
    }


def update_exam_arrangement(db: Session, current_user: UnifiedUser, order_id: int, payload: ExamArrangementUpdateRequest) -> dict:
    """Create or update one subject exam arrangement."""
    order, student, certificate, _work_type = _order_context_or_404(db, order_id)
    subject_query = (
        db.query(EducationExamRuleSubject)
        .join(EducationExamRule, EducationExamRuleSubject.rule_id == EducationExamRule.id)
        .filter(
            EducationExamRule.work_type_id == (certificate.work_type_id if certificate else None),
            EducationExamRule.status == "ACTIVE",
            EducationExamRule.is_deleted.is_(False),
        )
    )
    if payload.rule_subject_id:
        subject_query = subject_query.filter(EducationExamRuleSubject.id == payload.rule_subject_id)
    elif payload.subject_type:
        subject_query = subject_query.filter(EducationExamRuleSubject.subject_code == payload.subject_type.strip().upper())
    else:
        raise AppError("EXAM-RULE-SUBJECT-REQUIRED", "请选择考试科目", 400)
    subject = subject_query.first()
    if subject is None:
        raise AppError("EXAM-RULE-SUBJECT-NOT-FOUND", "该工种未配置对应考试科目", 400)
    item = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == order.id, EducationExamArrangement.rule_subject_id == subject.id).first()
    if item is None:
        item = EducationExamArrangement(order_id=order.id, student_id=student.id, rule_subject_id=subject.id, subject_type=subject.subject_code, subject_name=subject.subject_name, created_by=current_user.id)
        db.add(item)
    item.rule_subject_id = subject.id
    item.subject_type = subject.subject_code
    item.subject_name = subject.subject_name
    item.preselected_exam_time = _parse_datetime(payload.preselected_exam_time)
    item.admission_exam_time = _parse_datetime(payload.admission_exam_time)
    item.exam_site = _normalize_text(payload.exam_site)
    item.exam_address = _normalize_text(payload.exam_address)
    item.payment_method = _normalize_text(payload.payment_method)
    item.admission_ticket_no = _normalize_text(payload.admission_ticket_no)
    item.time_mismatch = bool(item.preselected_exam_time and item.admission_exam_time and item.preselected_exam_time != item.admission_exam_time)
    item.updated_by = current_user.id
    item.remark = payload.remark
    db.commit()
    db.refresh(item)
    set_audit_target("education_exam_arrangement", item.id, item.subject_name)
    set_audit_content(f"维护订单【{order.order_no}】考试时间【{item.subject_name}】")
    return {"id": item.id, "lifecycleId": item.order_id, "orderId": item.order_id, "ruleSubjectId": item.rule_subject_id, "subjectId": item.rule_subject_id, "subjectType": item.subject_type, "subjectName": item.subject_name, "preselectedExamTime": _serialize_timestamp(item.preselected_exam_time), "admissionExamTime": _serialize_timestamp(item.admission_exam_time), "examSite": item.exam_site, "examAddress": item.exam_address, "paymentMethod": item.payment_method, "timeMismatch": item.time_mismatch, "admissionTicketNo": item.admission_ticket_no, "remark": item.remark}


def _score_subjects_for_orders(db: Session, order_ids: list[int]) -> dict[int, list[EducationExamScore]]:
    """Return exam score rows grouped by order id."""
    if not order_ids:
        return {}
    rows = (
        db.query(EducationExamScore)
        .filter(EducationExamScore.order_id.in_(order_ids))
        .order_by(
            EducationExamScore.round_no.asc(),
            EducationExamScore.attempt_no.asc(),
            EducationExamScore.subject_type.asc(),
            EducationExamScore.id.asc(),
        )
        .all()
    )
    grouped: dict[int, list[EducationExamScore]] = {}
    for row in rows:
        if row.order_id is not None:
            grouped.setdefault(row.order_id, []).append(row)
    return grouped


def _score_exam_status(scores: list[EducationExamScore], free_makeup_count: int | None = None) -> str:
    """Derive final exam status from subject scores."""
    _ = free_makeup_count
    if not scores:
        return "WAIT_EXAM"
    latest_scores = _latest_attempt_scores(scores)
    if latest_scores and all(item.pass_status == "PASSED" for item in latest_scores):
        return "PASSED"
    if any(item.pass_status == "UNKNOWN" for item in latest_scores):
        return "WAIT_EXAM"
    failed_count = sum(1 for item in latest_scores if item.pass_status in {"FAILED", "ABSENT"})
    if failed_count <= 0:
        return "WAIT_EXAM"
    latest_attempt = latest_scores[0].attempt_no
    latest_makeup_type = latest_scores[0].makeup_type
    if failed_count == len(latest_scores):
        return "ALL_PENDING_MAKEUP" if latest_attempt == 1 and latest_makeup_type != "FREE_RETAKE" else "ALL_FAILED"
    return "SINGLE_PENDING_MAKEUP" if latest_attempt == 1 else "SINGLE_FAILED"


def _score_summary(scores: list[EducationExamScore]) -> dict[str, Any]:
    """Build compact score summary for list rows."""
    latest_by_subject: dict[str, EducationExamScore] = {}
    for score in scores:
        current = latest_by_subject.get(score.subject_type)
        if current is None or (score.round_no, score.attempt_no, score.id) >= (current.round_no, current.attempt_no, current.id):
            latest_by_subject[score.subject_type] = score
    subjects = [
        {
            "subjectType": item.subject_type,
            "subjectName": item.subject_name,
            "score": float(item.score) if item.score is not None else None,
            "passStatus": item.pass_status,
            "passStatusName": PASS_STATUS_LABELS.get(item.pass_status, item.pass_status),
            "examTime": _serialize_timestamp(item.exam_time),
            "examTimePeriod": item.exam_time_period,
            "attemptNo": item.attempt_no,
        }
        for item in sorted(latest_by_subject.values(), key=lambda value: (value.subject_type, value.id))
    ]
    return {
        "subjectCount": len(subjects),
        "passedSubjectCount": sum(1 for item in subjects if item["passStatus"] == "PASSED"),
        "latestAttemptNo": max((item.attempt_no for item in scores), default=0),
        "latestExamTime": _serialize_timestamp(max((item.exam_time for item in scores if item.exam_time), default=None)),
        "subjects": subjects,
    }


def list_exam_scores(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    work_type_id: int | None = None,
    certificate_id: int | None = None,
    round_no: int | None = None,
    exam_status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict[str, Any]], int, dict[str, int]]:
    """List exam score management rows with backend filters and pagination."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, LIFECYCLE_SCOPE_MODULE)
    query = (
        db.query(COrder, Student, Certificate, WorkType)
        .join(Student, COrder.student_id == Student.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .filter(COrder.is_deleted.is_(False), Student.is_deleted.is_(False))
    )
    work_type_ids = _fire_work_type_ids(db, work_type_id)
    if work_type_ids:
        query = query.filter(Certificate.work_type_id.in_(work_type_ids))
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(Student.student_name.ilike(like), Student.phone.ilike(like), Student.id_card_no.ilike(like), COrder.order_no.ilike(like)))
    if certificate_id:
        query = query.filter(COrder.certificate_id == certificate_id)
    query = _apply_order_scope(query, visible_user_ids)

    rows_for_stats = query.order_by(COrder.created_at.desc(), COrder.id.desc()).all()
    score_map = _score_subjects_for_orders(db, [row[0].id for row in rows_for_stats])
    rule_rows = (
        db.query(EducationExamRule.work_type_id, EducationExamRule.free_makeup_count)
        .filter(EducationExamRule.is_deleted.is_(False), EducationExamRule.status == "ACTIVE")
        .all()
    )
    free_makeup_map = {row.work_type_id: row.free_makeup_count for row in rule_rows}
    decorated_rows: list[tuple[tuple, str]] = []
    status_counts = {status: 0 for status in EXAM_SCORE_STATUS_LABELS}
    for row in rows_for_stats:
        order, _student, certificate, _work_type = row
        scores = score_map.get(order.id, [])
        effective_round_no = max([item.round_no for item in scores] or [1])
        if round_no and effective_round_no != round_no:
            continue
        status = _score_exam_status(scores, free_makeup_map.get(certificate.work_type_id if certificate else None))
        status_counts[status] = status_counts.get(status, 0) + 1
        if exam_status and status != exam_status:
            continue
        decorated_rows.append((row, status))

    total = len(decorated_rows)
    paged_rows = decorated_rows[(page - 1) * page_size : page * page_size]
    user_ids = {user_id for row, _ in paged_rows for user_id in (row[0].teacher_id, row[0].owner_id) if user_id is not None}
    user_map = _get_user_profile_map(db, user_ids)
    items: list[dict[str, Any]] = []
    for row, status in paged_rows:
        order, student, certificate, work_type = row
        scores = score_map.get(order.id, [])
        summary = _score_summary(scores)
        items.append(
            {
                "id": order.id,
                "studentId": student.id,
                "studentName": student.student_name,
                "phone": student.phone,
                "idCardNo": student.id_card_no,
                "orderId": order.id,
                "orderNo": order.order_no,
                "certificateId": order.certificate_id,
                "certificateName": order.certificate_name or (certificate.certificate_name if certificate else None),
                "workTypeId": certificate.work_type_id if certificate else None,
                "workTypeName": work_type.name if work_type else None,
                "roundNo": max([item.round_no for item in scores] or [1]),
                "paymentNo": max([item.payment_no for item in scores] or [1]),
                "examStatus": status,
                "examStatusName": EXAM_SCORE_STATUS_LABELS.get(status, status),
                "teacherId": order.teacher_id,
                "teacherName": user_map.get(order.teacher_id or -1, {}).get("name"),
                "lastSyncedAt": _serialize_timestamp(max((item.synced_at for item in scores if item.synced_at), default=None)),
                "createdAt": _serialize_timestamp(order.created_at),
                "summary": summary,
            }
        )
    return items, total, status_counts


def get_exam_score_detail(db: Session, current_user: UnifiedUser, order_id: int) -> dict[str, Any]:
    """Return one student's exam score detail."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, LIFECYCLE_SCOPE_MODULE)
    query = (
        db.query(COrder, Student, Certificate, WorkType)
        .join(Student, COrder.student_id == Student.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .filter(COrder.id == order_id, COrder.is_deleted.is_(False), Student.is_deleted.is_(False))
    )
    row = _apply_order_scope(query, visible_user_ids).first()
    if row is None:
        raise AppError("EXAM-SCORE-NOT-FOUND", "考试成绩记录不存在或无权查看", 404)
    order, student, certificate, work_type = row
    scores = _score_subjects_for_orders(db, [order.id]).get(order.id, [])
    rule = (
        db.query(EducationExamRule)
        .filter(EducationExamRule.work_type_id == (certificate.work_type_id if certificate else None), EducationExamRule.status == "ACTIVE", EducationExamRule.is_deleted.is_(False))
        .first()
    )
    status = _score_exam_status(scores, rule.free_makeup_count if rule else None)
    attempts: dict[tuple[int, int], dict[str, Any]] = {}
    for score in scores:
        key = (score.round_no, score.attempt_no)
        attempts.setdefault(
            key,
            {
                "roundNo": score.round_no,
                "attemptNo": score.attempt_no,
                "paymentNo": score.payment_no,
                "makeupType": score.makeup_type,
                "subjects": [],
            },
        )
        attempts[key]["subjects"].append(
            {
                "id": score.id,
                "ruleSubjectId": score.rule_subject_id,
                "subjectType": score.subject_type,
                "subjectName": score.subject_name,
                "score": float(score.score) if score.score is not None else None,
                "passStatus": score.pass_status,
                "passStatusName": PASS_STATUS_LABELS.get(score.pass_status, score.pass_status),
                "examTime": _serialize_timestamp(score.exam_time),
                "examTimePeriod": score.exam_time_period,
                "makeupType": score.makeup_type,
                "legacyExamId": score.legacy_exam_id,
                "legacyStudentId": score.legacy_student_id,
                "syncedAt": _serialize_timestamp(score.synced_at),
                "rawSnapshot": score.raw_snapshot,
            }
        )
    records = list(attempts.values())
    for record in records:
        record["subjects"] = sorted(record["subjects"], key=lambda item: (item["subjectType"], item["id"]))
    records.sort(key=lambda item: (item["roundNo"], item["attemptNo"]))
    return {
        "id": order.id,
        "student": {"id": student.id, "name": student.student_name, "phone": student.phone, "idCardNo": student.id_card_no},
        "order": {"id": order.id, "orderNo": order.order_no, "productName": order.product_name},
        "certificate": {
            "id": order.certificate_id,
            "certificateName": order.certificate_name or (certificate.certificate_name if certificate else None),
            "workTypeId": certificate.work_type_id if certificate else None,
            "workTypeName": work_type.name if work_type else None,
        },
        "roundNo": max([item.round_no for item in scores] or [1]),
        "paymentNo": max([item.payment_no for item in scores] or [1]),
        "examStatus": status,
        "examStatusName": EXAM_SCORE_STATUS_LABELS.get(status, status),
        "records": records,
        "summary": _score_summary(scores),
        "lastSyncedAt": _serialize_timestamp(max((item.synced_at for item in scores if item.synced_at), default=None)),
    }
