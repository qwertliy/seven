from datetime import UTC, date, datetime, timedelta
import re
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, func, or_, text, tuple_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedPermission, UnifiedRolePermission, UnifiedUser, UnifiedUserRole
from app.models.business import COrder, COrderFeeItem, FinanceAppraisalFeeAdvancePayment, FinanceAppraisalFeeApplication, FinanceAppraisalFeeApplicationItem, Student
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.models.product import CourseProduct
from app.models.education_lifecycle import (
    EducationExamArrangement,
    EducationExamRule,
    EducationExamRuleSite,
    EducationExamRuleSubject,
    EducationExamScore,
    EducationExamRuleTimeNode,
    EducationSyncTask,
    StudentMaterialField,
    StudentMaterialFlowRecord,
    StudentMaterialSubmission,
    WorkMaterialTemplate,
    WorkMaterialTemplateField,
)
from app.schemas.education_lifecycle import (
    CertificateReceiveRequest,
    ExamArrangementUpdateRequest,
    ExamRuleSiteRequest,
    ExamRuleSubjectRequest,
    ExamRuleSaveRequest,
    ExamScoreSaveRequest,
    LifecycleScoreImportRequest,
    LifecycleScoreImportRowRequest,
    LifecycleAdvanceRequest,
    MaterialFieldRequest,
    MaterialReviewRequest,
    MaterialSubmissionSaveRequest,
    PreRegistrationRequest,
    WorkMaterialTemplateRequest,
)
from app.services.data_scope import resolve_operation_data_scope
from app.services.crm import _get_scope_user_ids, _get_user_profile_map
from app.services.station_sync import get_station_sync_service
from app.services.station_sync.runner import run_station_sync_coroutine, run_station_sync_coroutines
from app.services.student_todos import create_student_todo_from_business


LIFECYCLE_SCOPE_MODULE = "education:lifecycle:fire-operator:view"
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
FIRE_OPERATOR_NAMES = {"消防设施操作员", "消防设施操作员证", "消操"}
FIRE_OPERATOR_FLOW_TYPE = "FIRE_OPERATOR"
SIMPLE_EXAM_FLOW_TYPE = "SIMPLE_EXAM"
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
    "MATERIAL_REGISTRATION": "资料填写",
    "PRE_REGISTRATION": "预报名",
    "EXAM_TIME_CONFIRMING": "考试时间确认",
    "MAKEUP_STUDENT": "补考学员",
    "PASSED_STUDENT": "考试通过学员",
}
SIMPLE_LIFECYCLE_NODES = {
    "SIMPLE_MATERIAL_REGISTRATION": "资料填写报名",
    "SIMPLE_EXAM_TIME_CONFIRMING": "考试时间确认",
    "SIMPLE_EXAM_FAILED": "考试未通过",
    "SIMPLE_EXAM_PASSED": "考试通过",
}
ALL_LIFECYCLE_NODES = {**LIFECYCLE_NODES, **SIMPLE_LIFECYCLE_NODES}
STUDENT_MATERIAL_TODO_BIZ_TYPE = "student/material"
NODE_NEXT_ACTIONS = {
    "MATERIAL_REGISTRATION": "完善资料并提交审核",
    "PRE_REGISTRATION": "确认预报名信息并等待考试时间",
    "EXAM_TIME_CONFIRMING": "通知学员确认考试时间",
    "MAKEUP_STUDENT": "提交补考报名",
    "PASSED_STUDENT": "跟进证书领取",
    "SIMPLE_MATERIAL_REGISTRATION": "完善资料并提交报名",
    "SIMPLE_EXAM_TIME_CONFIRMING": "维护考试时间并等待成绩",
    "SIMPLE_EXAM_FAILED": "重新报名考试",
    "SIMPLE_EXAM_PASSED": "考试已通过",
}
MATERIAL_STATUSES = {
    "NOT_STARTED": "未填写资料",
    "FILLING": "未填写资料",
    "INCOMPLETE": "未填写资料",
    "PENDING_REVIEW": "未填写资料",
    "REJECTED": "资料驳回",
    "READY_TO_SUBMIT": "待提交报名",
    "SUBMITTED": "已提交审核",
}
MATERIAL_REVIEW_STATUSES = {"PENDING", "APPROVED", "REJECTED"}
MATERIAL_REVIEW_STATUS_LABELS = {
    "PENDING_REVIEW": "待审核",
    "WAIT_SUPPLEMENT": "待补充",
    "APPROVED": "已通过",
    "REJECTED": "已退回",
}
MATERIAL_FLOW_ACTION_LABELS = {"SUBMITTED": "已提交", "APPROVED": "已通过", "REJECTED": "已驳回"}
MATERIAL_FLOW_STATUS_LABELS = {"PENDING": "待审核", "APPROVED": "已通过", "REJECTED": "已驳回"}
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
    "WAIT_EXAM": "待考试/待出成绩",
    "PARTIAL_FAILED": "部分科目未通过",
    "FAILED": "全科未通过",
    "PASSED": "已通过",
}
EXAM_TIME_CONFIRMING_SUBSTATUS_LABELS = {
    "TO_SELECT": "待选择考试时间",
    "TO_CONFIRM": "已选择考试时间",
}
EXAM_NEXT_ACTION_LABELS = {
    "NONE": "无需处理",
    "WAIT_RESULT": "等待考试/成绩",
    "MAKEUP": "安排单科补考",
    "FREE_RETAKE": "安排双科免费重考",
    "REAPPLY": "重新缴费报名",
}
CERTIFICATE_STATUS_LABELS = {"NONE": "未领证", "WAIT_CERTIFICATE": "未领证", "CERTIFICATE_RECEIVED": "已领证"}
CERTIFICATE_RECEIVER_TYPE_LABELS = {"SELF": "本人", "DELEGATE": "委托"}
PASS_STATUS_LABELS = {"UNKNOWN": "待考试", "PASSED": "通过", "FAILED": "未通过", "ABSENT": "缺考"}
MAKEUP_TYPE_LABELS = {"NORMAL": "正考", "MAKEUP": "补考", "FREE_RETAKE": "免费重考", "RETAKE": "重考"}
EXAM_MAKEUP_TYPES = {"NORMAL", "MAKEUP", "FREE_RETAKE", "RETAKE"}
FULL_SUBJECT_EXAM_TYPES = {"NORMAL", "FREE_RETAKE"}
APPRAISAL_FEE_NOT_REQUIRED_TYPES = {"MAKEUP", "FREE_RETAKE"}
EXAM_PASS_STATUSES = {"UNKNOWN", "PASSED", "FAILED", "ABSENT"}
ARRANGEMENT_REGISTRATION_STATUSES = {"PENDING", "SUBMITTED", "REJECTED", "APPROVED"}
DIRECT_STATION_SYNC_TYPES = {"AUDIT_STATUS_SYNC", "EXAM_TIME_SYNC", "ADMISSION_TICKET_SYNC", "SCORE_SYNC"}
STATION_PRACTICAL_SUBJECT_CODES = {"LEARN", "PRACTICE", "SKILL"}
STATION_THEORY_SUBJECT_CODES = {"THEORY"}
LIFECYCLE_SORT_FIELDS = {"stayDays", "lastSyncedAt", "preselectedExamTime", "admissionExamTime"}
LIFECYCLE_SORT_ORDERS = {"ascend", "descend"}
FIRE_OPERATOR_ACTION_SCOPE_FLAGS = {
    "canAdvanceLifecycle": "education:lifecycle:fire-operator:advance",
    "canUpdateMaterial": "education:lifecycle:fire-operator:material:update",
    "canRegisterPreRegistration": "education:lifecycle:fire-operator:pre-registration",
    "canUpdateExamTime": "education:lifecycle:fire-operator:exam-time:update",
    "canSyncStation": "education:lifecycle:fire-operator:score-sync",
    "canApplyAppraisalFee": "education:lifecycle:fire-operator:appraisal-fee:apply",
    "canCreateAppraisalFeeAdvancePayment": "education:lifecycle:fire-operator:appraisal-fee:advance-payment",
    "canReceiveCertificate": "education:lifecycle:fire-operator:certificate:receive",
}


def _active_lifecycle_order_conditions() -> tuple[Any, ...]:
    """Return ORM filters for orders that should remain in lifecycle workflows."""
    return (
        COrder.is_deleted.is_(False),
        or_(COrder.order_effect_status.is_(None), COrder.order_effect_status == "VALID"),
        or_(
            COrder.payment_status == "PAID",
            (COrder.payment_status == "FREE_SERVICE") & (COrder.free_service_approval_status == "APPROVED"),
            (COrder.service_first.is_(True)) & (COrder.service_first_approval_status == "APPROVED"),
        ),
    )


def _active_lifecycle_order_sql_conditions(alias: str = "o") -> list[str]:
    """Return SQL filters for orders that should remain in lifecycle workflows."""
    return [
        f"{alias}.is_deleted = false",
        f"COALESCE({alias}.order_effect_status, 'VALID') = 'VALID'",
        "("
        f"{alias}.payment_status = 'PAID' "
        f"OR ({alias}.payment_status = 'FREE_SERVICE' AND {alias}.free_service_approval_status = 'APPROVED') "
        f"OR ({alias}.service_first = true AND {alias}.service_first_approval_status = 'APPROVED')"
        ")",
    ]


def _standard_class_order_conditions() -> tuple[Any, ...]:
    """Return ORM filters for standard-class orders used by education workflows."""
    return (
        CourseProduct.is_deleted.is_(False),
        CourseProduct.product_type == "STANDARD_CLASS",
    )


def _order_student_snapshot(order: COrder) -> dict[str, Any]:
    """Return the student snapshot stored on one order."""
    return order.student_material_snapshot if isinstance(order.student_material_snapshot, dict) else {}


def _normalized_makeup_type(round_no: int | None, attempt_no: int | None, makeup_type: str | None) -> str:
    """Return the business-safe exam type for one attempt."""
    normalized = (makeup_type or "NORMAL").strip().upper()
    if normalized in {"REAPPLY", "RETAKE"}:
        normalized = "NORMAL"
    if normalized not in EXAM_MAKEUP_TYPES:
        normalized = "NORMAL"
    if (attempt_no or 1) == 1:
        return "NORMAL"
    return normalized


def _appraisal_fee_not_required_reason(makeup_type: str | None) -> str | None:
    """Return appraisal fee no-payout reason for exam types that do not require payout."""
    normalized = (makeup_type or "NORMAL").strip().upper()
    if normalized not in APPRAISAL_FEE_NOT_REQUIRED_TYPES:
        return None
    return "当前考试无需支出鉴定费"


def _serialize_timestamp(value: object | None) -> str | None:
    """Serialize timestamps for JSON responses."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _serialize_date(value: object | None) -> str | None:
    """Serialize one date for JSON responses."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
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


def _to_local_date(value: object | None) -> date | None:
    """Convert a datetime-like value to Shanghai-local date."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(SHANGHAI_TZ).date() if value.tzinfo else value.date()
    if isinstance(value, str):
        parsed = _parse_datetime(value)
        if parsed is None:
            return None
        return parsed.astimezone(SHANGHAI_TZ).date() if parsed.tzinfo else parsed.date()
    return None


def _stay_days_from_base(base_date: date | None) -> int:
    """Return elapsed days from one base date to today."""
    if base_date is None:
        return 0
    today = datetime.now(SHANGHAI_TZ).date()
    return max((today - base_date).days, 0)


def _latest_datetime(values: list[datetime | None]) -> datetime | None:
    """Return the latest non-empty datetime."""
    candidates = [item for item in values if item is not None]
    return max(candidates) if candidates else None


def _has_submission_value(value_text: object | None, value_json: object | None, file_items: list[dict] | None) -> bool:
    """Return whether one submission actually contains a meaningful value."""
    if isinstance(value_text, str) and value_text.strip():
        return True
    if value_json not in (None, "", [], {}, False):
        return True
    return bool(file_items)


def _normalize_submission_file_items(file_items: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """Return persistable file item payloads without browser-only temporary URLs."""
    if not file_items:
        return None
    normalized_items: list[dict[str, Any]] = []
    for file_item in file_items:
        if not isinstance(file_item, dict) or not file_item.get("key"):
            continue
        normalized_item = {key: value for key, value in file_item.items() if value is not None}
        if isinstance(normalized_item.get("url"), str) and normalized_item["url"].startswith("blob:"):
            normalized_item.pop("url", None)
        if isinstance(normalized_item.get("previewUrl"), str) and normalized_item["previewUrl"].startswith("blob:"):
            normalized_item.pop("previewUrl", None)
        normalized_items.append(normalized_item)
    return normalized_items or None


def _submission_value_unchanged(
    submission: StudentMaterialSubmission,
    value_text: object | None,
    value_json: object | None,
    file_items: list[dict[str, Any]] | None,
) -> bool:
    """Return whether a submitted value matches the existing persisted value."""
    existing_text = submission.value_text.strip() if isinstance(submission.value_text, str) else submission.value_text
    next_text = value_text.strip() if isinstance(value_text, str) else value_text
    existing_files = submission.file_items or None
    next_files = file_items or None
    return existing_text == next_text and submission.value_json == value_json and existing_files == next_files


def _file_asset_has_key(file_asset: Any, key: str) -> bool:
    """Return whether one serialized file asset matches a storage key."""
    return isinstance(file_asset, dict) and file_asset.get("key") == key


def _file_items_contain_key(file_items: Any, key: str) -> bool:
    """Return whether serialized file items contain a storage key."""
    if not isinstance(file_items, list):
        return False
    return any(isinstance(item, dict) and item.get("key") == key for item in file_items)


def _fire_work_type_ids(db: Session, work_type_id: int | None = None) -> list[int]:
    """Return work type ids for fire operator lifecycle queries."""
    if work_type_id:
        return [work_type_id]
    rows = db.query(WorkType.id).filter(WorkType.is_deleted.is_(False), WorkType.name.in_(FIRE_OPERATOR_NAMES)).all()
    return [row[0] for row in rows]


def _is_fire_work_type(work_type: WorkType | None) -> bool:
    """Return whether one work type should use the fire-operator lifecycle."""
    return bool(work_type and work_type.name in FIRE_OPERATOR_NAMES)


def _flow_type_for_work_type(work_type: WorkType | None) -> str:
    """Return lifecycle flow type for one work type."""
    return FIRE_OPERATOR_FLOW_TYPE if _is_fire_work_type(work_type) else SIMPLE_EXAM_FLOW_TYPE


def _is_simple_work_type_id(db: Session, work_type_id: int | None) -> bool:
    """Return whether the requested work type should use simplified lifecycle nodes."""
    if work_type_id is None:
        return False
    work_type = db.query(WorkType).filter(WorkType.id == work_type_id, WorkType.is_deleted.is_(False)).first()
    return _flow_type_for_work_type(work_type) == SIMPLE_EXAM_FLOW_TYPE


def _work_type_ids_for_lifecycle(db: Session, work_type_id: int | None = None) -> list[int]:
    """Return lifecycle work type ids, optionally restricted to one work type."""
    if work_type_id:
        return [work_type_id]
    rows = db.query(WorkType.id).filter(WorkType.is_deleted.is_(False), WorkType.status == "ACTIVE").all()
    return [row[0] for row in rows]


def _certificate_ids_for_work_types(db: Session, work_type_ids: list[int]) -> list[int]:
    """Return certificate ids belonging to the given work types."""
    if not work_type_ids:
        return []
    rows = (
        db.query(Certificate.id)
        .filter(Certificate.is_deleted.is_(False), Certificate.work_type_id.in_(work_type_ids))
        .all()
    )
    return [row[0] for row in rows]


def _order_scope_user_columns(related_user_fields: list[str] | None = None, default_user_field: str | None = None) -> list[Any]:
    """Return order/student user columns used for related-data filtering."""
    field_columns = {
        "order.owner_id": COrder.owner_id,
        "order.teacher_id": COrder.teacher_id,
        "order.recruiter_id": COrder.recruiter_id,
        "order.source_owner_id": COrder.source_owner_id,
        "student.owner_id": Student.owner_id,
        "student.recruiter_id": Student.recruiter_id,
        "student.source_owner_id": Student.source_owner_id,
        "student.created_by": Student.created_by,
    }
    selected_fields = list(dict.fromkeys([*(related_user_fields or []), *([default_user_field] if default_user_field else [])]))
    if not selected_fields:
        selected_fields = list(field_columns.keys())
    return [field_columns[field] for field in selected_fields if field in field_columns]


def _apply_order_scope(
    query,
    visible_user_ids: set[int] | None,
    related_user_fields: list[str] | None = None,
    default_user_field: str | None = None,
):
    """Apply related-user data scope to order-based education records."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(COrder.id.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    columns = _order_scope_user_columns(related_user_fields, default_user_field)
    if not columns:
        return query.filter(COrder.id.in_([-1]))
    return query.filter(or_(*(column.in_(sorted_ids) for column in columns)))


def _scope_visible_user_ids(db: Session, current_user: UnifiedUser, scope: dict[str, Any]) -> set[int] | None:
    """Convert one resolved data scope payload into visible related-user ids."""
    scope_type = scope.get("type")
    if scope_type == "ALL":
        return None
    if scope_type == "NONE":
        return set()
    if scope_type == "SELF":
        return {current_user.id}

    dept_ids = scope.get("deptIds") or []
    if not dept_ids:
        return set()
    return {
        row[0]
        for row in db.query(UnifiedUser.id)
        .filter(
            UnifiedUser.department_id.in_(dept_ids),
            UnifiedUser.is_deleted.is_(False),
            UnifiedUser.status == "ACTIVE",
        )
        .all()
    }


def _assert_order_operation_scope(
    db: Session,
    current_user: UnifiedUser,
    order_id: int,
    operation_scope: dict[str, Any] | None,
    error_code: str,
    message: str,
) -> None:
    """Ensure one order is inside the current operation data scope."""
    if operation_scope is None:
        return
    visible_user_ids = _scope_visible_user_ids(db, current_user, operation_scope)
    query = (
        db.query(COrder.id)
        .join(Student, COrder.student_id == Student.id)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .filter(
            COrder.id == order_id,
            *_active_lifecycle_order_conditions(),
            Student.is_deleted.is_(False),
            *_standard_class_order_conditions(),
        )
    )
    if _apply_order_scope(
        query,
        visible_user_ids,
        operation_scope.get("relatedUserFields"),
        operation_scope.get("defaultUserField"),
    ).first() is None:
        raise AppError(error_code, message, 403)


def assert_lifecycle_orders_operation_scope(
    db: Session,
    current_user: UnifiedUser,
    order_ids: list[int],
    operation_scope: dict[str, Any] | None,
    error_code: str,
    message: str,
) -> None:
    """Ensure all given lifecycle orders are inside one operation data scope."""
    if operation_scope is None:
        return
    normalized_order_ids = [order_id for order_id in dict.fromkeys(order_ids) if order_id]
    scoped_order_ids = _operation_scoped_order_ids(db, current_user, normalized_order_ids, operation_scope)
    blocked_ids = [order_id for order_id in normalized_order_ids if order_id not in scoped_order_ids]
    if blocked_ids:
        raise AppError(error_code, message, 403, details={"orderIds": blocked_ids})


def _operation_scoped_order_ids(
    db: Session,
    current_user: UnifiedUser,
    order_ids: list[int],
    operation_scope: dict[str, Any],
) -> set[int]:
    """Return order ids visible under one operation data scope."""
    if not order_ids:
        return set()
    visible_user_ids = _scope_visible_user_ids(db, current_user, operation_scope)
    query = (
        db.query(COrder.id)
        .join(Student, COrder.student_id == Student.id)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .filter(
            COrder.id.in_(order_ids),
            *_active_lifecycle_order_conditions(),
            Student.is_deleted.is_(False),
            *_standard_class_order_conditions(),
        )
    )
    return {
        row[0]
        for row in _apply_order_scope(
            query,
            visible_user_ids,
            operation_scope.get("relatedUserFields"),
            operation_scope.get("defaultUserField"),
        ).all()
    }


def _user_has_permission(db: Session, current_user: UnifiedUser, permission_code: str) -> bool:
    """Return whether the current user owns one permission code through any role."""
    return (
        db.query(UnifiedPermission.id)
        .join(UnifiedRolePermission, UnifiedRolePermission.permission_id == UnifiedPermission.id)
        .join(UnifiedUserRole, UnifiedUserRole.role_id == UnifiedRolePermission.role_id)
        .filter(
            UnifiedUserRole.user_id == current_user.id,
            UnifiedPermission.code == permission_code,
            UnifiedPermission.is_deleted.is_(False),
        )
        .first()
        is not None
    )


def _operation_scoped_order_ids_for_permission(
    db: Session,
    current_user: UnifiedUser,
    order_ids: list[int],
    permission_code: str,
    fallback_module: str,
) -> set[int]:
    """Return order ids allowed by one action permission and its operation data scope."""
    if not _user_has_permission(db, current_user, permission_code):
        return set()
    operation_scope = resolve_operation_data_scope(db, current_user, permission_code, fallback_module)
    return _operation_scoped_order_ids(db, current_user, order_ids, operation_scope)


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


def save_material_submissions(
    db: Session,
    current_user: UnifiedUser,
    order_id: int,
    payload: MaterialSubmissionSaveRequest,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Save material submissions for one order and return derived material status."""
    _assert_order_operation_scope(
        db,
        current_user,
        order_id,
        operation_scope,
        "LIFECYCLE-MATERIAL-UPDATE-FORBIDDEN",
        "当前数据不在资料填写权限范围内",
    )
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
        file_items = _normalize_submission_file_items(item.file_items)
        value_text = item.value_text.strip() if isinstance(item.value_text, str) else item.value_text
        value_json = None if file_items else item.value_json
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
            before_status = None
        else:
            before_status = submission.review_status
            if _submission_value_unchanged(submission, value_text, value_json, file_items):
                continue
        submission.value_text = value_text
        submission.value_json = value_json
        submission.file_items = file_items
        submission.review_status = "PENDING"
        submission.updated_by = current_user.id
        submission.submitted_by = current_user.id
        submission.submitted_at = now
        _add_material_flow_record(
            db,
            order_id=order.id,
            student_id=student.id,
            field_id=field.id,
            field_code=field.field_code,
            field_name=relation.custom_label or field.field_name,
            action_type="SUBMITTED",
            from_status=before_status,
            to_status="PENDING",
            operator_type="STUDENT" if type(current_user).__name__ == "StudentActor" else "ADMIN",
            operator_id=current_user.id,
            operator_name=getattr(current_user, "real_name", None) or getattr(current_user, "username", None),
            payload={"hasValue": _has_submission_value(submission.value_text, submission.value_json, submission.file_items)},
        )
        submitted_field_ids.add(item.field_id)
    required_field_ids = {relation.field_id for relation, _ in template_rows if relation.is_required and relation.allow_student_fill}
    db.commit()
    filled_field_ids = {
        item.field_id
        for item in _material_submissions(db, order.id)
        if _has_submission_value(item.value_text, item.value_json, item.file_items)
    } | submitted_field_ids
    material_status = "READY_TO_SUBMIT" if (not required_field_ids or required_field_ids.issubset(filled_field_ids)) else "FILLING"
    current_node = "MATERIAL_REGISTRATION"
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
                "options": field.options_json or [],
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
        .filter(EducationExamRuleSubject.rule_id.in_(rule_ids), EducationExamRuleSubject.is_deleted.is_(False))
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


def _exam_rule_sites(db: Session, rule_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    """Return exam rule sites grouped by rule id."""
    if not rule_ids:
        return {}
    rows = (
        db.query(EducationExamRuleSite)
        .filter(EducationExamRuleSite.rule_id.in_(rule_ids), EducationExamRuleSite.is_deleted.is_(False))
        .order_by(EducationExamRuleSite.sort.asc(), EducationExamRuleSite.id.asc())
        .all()
    )
    grouped: dict[int, list[dict[str, Any]]] = {}
    for item in rows:
        grouped.setdefault(item.rule_id, []).append(
            {
                "id": item.id,
                "siteName": item.site_name,
                "sort": item.sort,
                "remark": item.remark,
            }
        )
    return grouped


def serialize_exam_rule(
    item: EducationExamRule,
    work_type_name: str | None,
    time_nodes: list[dict[str, Any]] | None = None,
    subjects: list[dict[str, Any]] | None = None,
    sites: list[dict[str, Any]] | None = None,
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
        "sites": sites or [],
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def _normalize_subject_code(name_or_code: str, index: int) -> str:
    """Build a stable subject code for one rule subject."""
    normalized = _normalize_text(name_or_code)
    if normalized is None:
        return f"SUBJECT_{index + 1}"
    return normalized.upper().replace(" ", "_")


def _sync_exam_rule_subjects(
    db: Session,
    rule_id: int,
    subjects: list[ExamRuleSubjectRequest],
    operator_id: int,
) -> None:
    """Update rule subjects without deleting rows already referenced by exam scores."""
    existing_rows = (
        db.query(EducationExamRuleSubject)
        .filter(EducationExamRuleSubject.rule_id == rule_id)
        .order_by(EducationExamRuleSubject.id.asc())
        .all()
    )
    existing_by_code = {item.subject_code: item for item in existing_rows}
    keep_ids: set[int] = set()
    for index, subject in enumerate(subjects):
        subject_name = _normalize_text(subject.subject_name) or ("考试科目" if len(subjects) == 1 else None)
        if subject_name is None:
            raise AppError("EXAM-RULE-SUBJECT-NAME-REQUIRED", "考试科目名称不能为空", 400)
        subject_code = (_normalize_text(subject.subject_code) or _normalize_subject_code(subject_name, index)).upper()
        row = existing_by_code.get(subject_code)
        if row is None:
            row = EducationExamRuleSubject(rule_id=rule_id, subject_code=subject_code, created_by=operator_id)
            db.add(row)
        row.is_deleted = False
        row.subject_name = subject_name
        row.pass_score = subject.pass_score
        row.sort = subject.sort or index + 1
        row.required = subject.required
        row.updated_by = operator_id
        row.remark = subject.remark
        db.add(row)
        db.flush()
        keep_ids.add(row.id)
    stale_rows = [item for item in existing_rows if item.id not in keep_ids]
    if not stale_rows:
        return
    referenced_ids = {
        row_id
        for (row_id,) in db.query(EducationExamScore.rule_subject_id)
        .filter(EducationExamScore.rule_subject_id.in_([item.id for item in stale_rows]))
        .distinct()
        .all()
        if row_id
    }
    deletable_ids = [item.id for item in stale_rows if item.id not in referenced_ids]
    if deletable_ids:
        db.query(EducationExamRuleSubject).filter(EducationExamRuleSubject.id.in_(deletable_ids)).delete(synchronize_session=False)
    for row in stale_rows:
        if row.id in referenced_ids:
            row.is_deleted = True
            row.updated_by = operator_id
            db.add(row)


def _sync_exam_rule_sites(
    db: Session,
    rule_id: int,
    sites: list[ExamRuleSiteRequest],
    operator_id: int,
) -> None:
    """Update rule sites while retaining soft-deleted history rows."""
    existing_rows = (
        db.query(EducationExamRuleSite)
        .filter(EducationExamRuleSite.rule_id == rule_id)
        .order_by(EducationExamRuleSite.id.asc())
        .all()
    )
    existing_by_name = {item.site_name: item for item in existing_rows}
    keep_ids: set[int] = set()
    for index, site in enumerate(sites):
        site_name = _normalize_text(site.site_name)
        if site_name is None:
            raise AppError("EXAM-RULE-SITE-NAME-REQUIRED", "考试站点名称不能为空", 400)
        row = existing_by_name.get(site_name)
        if row is None:
            row = EducationExamRuleSite(rule_id=rule_id, site_name=site_name, created_by=operator_id)
            db.add(row)
        row.site_name = site_name
        row.sort = site.sort or index + 1
        row.is_deleted = False
        row.updated_by = operator_id
        row.remark = site.remark
        db.add(row)
        db.flush()
        keep_ids.add(row.id)
    for row in existing_rows:
        if row.id not in keep_ids:
            row.is_deleted = True
            row.updated_by = operator_id
            db.add(row)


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
    subject_codes = [(_normalize_text(item.subject_code) or _normalize_subject_code(_normalize_text(item.subject_name) or "考试科目", index)).upper() for index, item in enumerate(payload.subjects)]
    if len(subject_codes) != len(set(subject_codes)):
        raise AppError("EXAM-RULE-SUBJECT-DUPLICATED", "考试科目编码不能重复", 400)
    if any((_normalize_text(item.subject_name) is None and len(payload.subjects) > 1) for item in payload.subjects):
        raise AppError("EXAM-RULE-SUBJECT-NAME-REQUIRED", "考试科目名称不能为空", 400)
    site_names = [_normalize_text(item.site_name) for item in payload.sites]
    if any(item is None for item in site_names):
        raise AppError("EXAM-RULE-SITE-NAME-REQUIRED", "考试站点名称不能为空", 400)
    normalized_site_names = [item for item in site_names if item is not None]
    if len(normalized_site_names) != len(set(normalized_site_names)):
        raise AppError("EXAM-RULE-SITE-DUPLICATED", "考试站点名称不能重复", 400)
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
    site_map = _exam_rule_sites(db, rule_ids)
    return [
        serialize_exam_rule(item, work_type_name, time_node_map.get(item.id, []), subject_map.get(item.id, []), site_map.get(item.id, []))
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
        _exam_rule_sites(db, [item.id]).get(item.id, []),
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
    _sync_exam_rule_subjects(db, item.id, payload.subjects, current_user.id)
    _sync_exam_rule_sites(db, item.id, payload.sites, current_user.id)
    db.commit()
    db.refresh(item)
    data = get_exam_rule_detail(db, item.id)
    set_audit_target("education_exam_rule", item.id, item.rule_name)
    set_audit_content(f"{action}工种【{work_type.name}】考试规则，科目数 {len(payload.subjects)}，站点数 {len(payload.sites)}")
    set_audit_diff(
        {
            "workTypeId": item.work_type_id,
            "subjectMode": item.subject_mode,
            "subjectCount": len(payload.subjects),
            "siteCount": len(payload.sites),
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


def serialize_material_flow_record(item: StudentMaterialFlowRecord) -> dict[str, Any]:
    """Serialize one material flow record for timeline rendering."""
    return {
        "id": item.id,
        "orderId": item.order_id,
        "studentId": item.student_id,
        "fieldId": item.field_id,
        "fieldCode": item.field_code,
        "fieldName": item.field_name,
        "actionType": item.action_type,
        "actionText": MATERIAL_FLOW_ACTION_LABELS.get(item.action_type, item.action_type),
        "fromStatus": item.from_status,
        "toStatus": item.to_status,
        "statusText": MATERIAL_FLOW_STATUS_LABELS.get(item.to_status, item.to_status),
        "issueReason": item.issue_reason,
        "operatorType": item.operator_type,
        "operatorId": item.operator_id,
        "operatorName": item.operator_name,
        "payload": item.payload or {},
        "createdAt": _serialize_timestamp(item.created_at),
        "remark": item.remark,
    }


def _add_material_flow_record(
    db: Session,
    *,
    order_id: int,
    student_id: int,
    field_id: int | None,
    field_code: str | None,
    field_name: str | None,
    action_type: str,
    from_status: str | None,
    to_status: str,
    operator_type: str,
    operator_id: int | None,
    operator_name: str | None = None,
    issue_reason: str | None = None,
    payload: dict[str, Any] | None = None,
    remark: str | None = None,
) -> StudentMaterialFlowRecord:
    """Append one immutable material handling record."""
    record = StudentMaterialFlowRecord(
        order_id=order_id,
        student_id=student_id,
        field_id=field_id,
        field_code=field_code,
        field_name=field_name,
        action_type=action_type,
        from_status=from_status,
        to_status=to_status,
        issue_reason=issue_reason[:500] if issue_reason else None,
        operator_type=operator_type,
        operator_id=operator_id,
        operator_name=operator_name,
        payload=payload,
        created_by=operator_id,
        updated_by=operator_id,
        remark=remark,
    )
    db.add(record)
    return record


def add_material_flow_record(
    db: Session,
    *,
    order_id: int,
    student_id: int,
    field_code: str,
    field_name: str,
    action_type: str,
    from_status: str | None,
    to_status: str,
    operator_type: str,
    operator_id: int | None,
    operator_name: str | None = None,
    issue_reason: str | None = None,
    payload: dict[str, Any] | None = None,
    remark: str | None = None,
) -> StudentMaterialFlowRecord:
    """Append one flow record for profile-backed material sections."""
    return _add_material_flow_record(
        db,
        order_id=order_id,
        student_id=student_id,
        field_id=None,
        field_code=field_code,
        field_name=field_name,
        action_type=action_type,
        from_status=from_status,
        to_status=to_status,
        operator_type=operator_type,
        operator_id=operator_id,
        operator_name=operator_name,
        issue_reason=issue_reason,
        payload=payload,
        remark=remark,
    )


def list_material_flow_records(db: Session, order_id: int) -> list[dict[str, Any]]:
    """Return material flow records for one order in reverse timeline order."""
    rows = (
        db.query(StudentMaterialFlowRecord)
        .filter(StudentMaterialFlowRecord.order_id == order_id)
        .order_by(StudentMaterialFlowRecord.created_at.desc(), StudentMaterialFlowRecord.id.desc())
        .all()
    )
    return [serialize_material_flow_record(row) for row in rows]


def _order_context_or_404(db: Session, order_id: int) -> tuple[COrder, Student, Certificate | None, WorkType | None]:
    """Fetch one order context or raise a business error."""
    row = (
        db.query(COrder, Student, Certificate, WorkType)
        .join(Student, COrder.student_id == Student.id)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .filter(
            COrder.id == order_id,
            *_active_lifecycle_order_conditions(),
            Student.is_deleted.is_(False),
            *_standard_class_order_conditions(),
        )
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
    return "COMPLETED" if node in {"PASSED_STUDENT", "SIMPLE_EXAM_PASSED"} else "IN_PROGRESS"


def _attempt_groups(scores: list[EducationExamScore]) -> list[tuple[tuple[int, int, int], list[EducationExamScore]]]:
    """Group score rows by exam round and attempt."""
    grouped: dict[tuple[int, int, int], list[EducationExamScore]] = {}
    for item in scores:
        grouped.setdefault((item.round_no, item.payment_no, item.attempt_no), []).append(item)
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
    return latest_scores[0].makeup_type in {"NORMAL", "FREE_RETAKE"} and _failed_subject_count(latest_scores) == 1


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
    if latest_scores[0].makeup_type in {"NORMAL", "FREE_RETAKE"} and failed_count == 1:
        return False
    return True


def _exam_next_action(scores: list[EducationExamScore], exam_status: str | None = None) -> str:
    """Return the next operational action for the latest exam result."""
    status = exam_status or _score_exam_status(scores)
    if status == "PASSED":
        return "NONE"
    if status == "WAIT_EXAM":
        return "WAIT_RESULT"
    latest_scores = _latest_attempt_scores(scores)
    if not latest_scores:
        return "WAIT_RESULT"
    if any(item.pass_status == "UNKNOWN" for item in latest_scores):
        return "WAIT_RESULT"
    failed_count = _failed_subject_count(latest_scores)
    if failed_count <= 0:
        return "WAIT_RESULT"
    if status == "FAILED":
        if latest_scores[0].makeup_type == "NORMAL" and failed_count == len(latest_scores) and len(latest_scores) > 1:
            return "FREE_RETAKE"
        return "REAPPLY"
    if failed_count == 1 and latest_scores[0].makeup_type in {"NORMAL", "FREE_RETAKE"}:
        return "MAKEUP"
    if latest_scores[0].makeup_type == "NORMAL" and failed_count == len(latest_scores):
        return "FREE_RETAKE"
    return "REAPPLY"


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
    latest_arrangement = _latest_arrangement_row(arrangements)
    if latest_arrangement is not None:
        latest_has_registration = bool(latest_arrangement.pre_registration_no)
        latest_has_exam_time = _has_exam_time_for_arrangement_attempt(arrangements, scores)
        latest_has_score = _has_scores_for_arrangement_attempt(arrangements, scores)
        latest_shortlisted = bool(latest_arrangement.is_shortlisted) or latest_has_exam_time or bool(latest_arrangement.admission_ticket_no)
        latest_has_any_time_fact = latest_has_exam_time or bool(latest_arrangement.admission_ticket_no) or bool(latest_arrangement.admission_exam_time)
        if latest_has_score and exam_status != "PASSED":
            return "MAKEUP_STUDENT"
        if latest_shortlisted and latest_has_any_time_fact:
            return "EXAM_TIME_CONFIRMING"
        if latest_shortlisted or latest_has_registration or latest_has_any_time_fact:
            return "PRE_REGISTRATION"
        if latest_arrangement.registration_status in {"SUBMITTED", "REJECTED"}:
            return "MATERIAL_REGISTRATION"
    if scores:
        return "MAKEUP_STUDENT"
    if order.enrollment_status == "APPROVED":
        return "MATERIAL_REGISTRATION"
    return "MATERIAL_REGISTRATION"


def _derive_simple_lifecycle_node(
    order: COrder,
    scores: list[EducationExamScore],
    arrangements: list[EducationExamArrangement],
    free_makeup_count: int | None,
) -> str:
    """Derive simplified lifecycle node from exam facts for non-fire work types."""
    exam_status = _score_exam_status(scores, free_makeup_count)
    if exam_status == "PASSED" or order.exam_status == "PASSED":
        return "SIMPLE_EXAM_PASSED"
    latest_arrangement = _latest_arrangement_row(arrangements)
    if latest_arrangement is not None:
        if _has_scores_for_arrangement_attempt(arrangements, scores):
            return "SIMPLE_EXAM_FAILED"
        return "SIMPLE_EXAM_TIME_CONFIRMING"
    if order.exam_status in {"PARTIAL_FAILED", "FAILED"}:
        return "SIMPLE_EXAM_FAILED"
    if scores:
        return "SIMPLE_EXAM_FAILED"
    return "SIMPLE_MATERIAL_REGISTRATION"


def _latest_arrangement_material_status(arrangement: EducationExamArrangement | None) -> str | None:
    """Return material-stage status derived from the latest exam arrangement."""
    if arrangement is None:
        return None
    if arrangement.registration_status == "SUBMITTED" and not arrangement.pre_registration_no:
        return "SUBMITTED"
    if arrangement.registration_status == "REJECTED" and not arrangement.pre_registration_no:
        return "REJECTED"
    return None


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
    current_node = "MATERIAL_REGISTRATION"
    return {
        "lifecycleId": order.id,
        "orderId": order.id,
        "studentId": student.id,
        "materialStatus": material_status,
        "currentNode": current_node,
        "template": template_data,
        "items": [serialize_material_submission(item) for item in _material_submissions(db, order.id)],
        "flowRecords": list_material_flow_records(db, order.id),
    }


def assert_student_material_file_access(db: Session, current_user: UnifiedUser, order_id: int, key: str) -> None:
    """Validate whether the current user can preview one student material file."""
    order, student, _certificate, _work_type = _order_context_or_404(db, order_id)
    read_permission_candidates = (
        ("education:lifecycle:fire-operator:detail", "education:lifecycle:fire-operator:view"),
        ("education:lifecycle:fire-operator:material:update", "education:lifecycle:fire-operator:view"),
        ("education:lifecycle:detail", "education:lifecycle:view"),
        ("education:lifecycle:material:update", "education:lifecycle:view"),
        ("education:student:detail", "education:student:menu"),
        ("education:student:material:update", "education:student:menu"),
        ("crm:c-deal:material:update", "education:student:menu"),
    )
    scoped_order_ids: set[int] = set()
    for permission_code, fallback_module in read_permission_candidates:
        scoped_order_ids.update(
            _operation_scoped_order_ids_for_permission(
                db,
                current_user,
                [order.id],
                permission_code,
                fallback_module,
            )
        )
    if order.id not in scoped_order_ids:
        raise AppError("STORAGE-FILE-FORBIDDEN-001", "无权访问该资料文件", 403)
    if (
        _file_asset_has_key(student.id_card_front_file, key)
        or _file_asset_has_key(student.id_card_back_file, key)
        or _file_asset_has_key(student.education_certificate_file, key)
    ):
        return
    for item in _material_submissions(db, order.id):
        if _file_items_contain_key(item.file_items, key):
            return
    raise AppError("STORAGE-FILE-FORBIDDEN-001", "文件不属于当前学员资料", 403)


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
        .outerjoin(Student, COrder.student_id == Student.id)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .filter(
            *_active_lifecycle_order_conditions(),
            or_(COrder.student_order_type.is_(None), COrder.student_order_type != "APPRAISAL_FEE_PAYMENT"),
            *_standard_class_order_conditions(),
        )
    )
    work_type_ids = _work_type_ids_for_lifecycle(db, work_type_id)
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


def _sync_tasks_for_orders(db: Session, order_ids: list[int]) -> dict[int, list[EducationSyncTask]]:
    """Return sync task rows grouped by order id."""
    if not order_ids:
        return {}
    rows = (
        db.query(EducationSyncTask)
        .filter(EducationSyncTask.order_id.in_(order_ids))
        .order_by(
            EducationSyncTask.order_id.asc(),
            EducationSyncTask.created_at.desc().nullslast(),
            EducationSyncTask.id.desc(),
        )
        .all()
    )
    grouped: dict[int, list[EducationSyncTask]] = {}
    for row in rows:
        if row.order_id is not None:
            grouped.setdefault(row.order_id, []).append(row)
    return grouped


def _sync_task_time(item: EducationSyncTask) -> datetime | None:
    """Return the effective sync task timestamp."""
    return item.finished_at or item.started_at or item.created_at


def _latest_sync_message(sync_tasks: list[EducationSyncTask]) -> str | None:
    """Return the latest sync task message for lifecycle list display."""
    if not sync_tasks:
        return None
    latest_task = max(
        sync_tasks,
        key=lambda item: (
            _sync_task_time(item) or datetime.min.replace(tzinfo=UTC),
            item.id or 0,
        ),
    )
    summary = latest_task.response_summary or {}
    candidates: list[Any] = [
        latest_task.remark,
        latest_task.error_message,
        summary.get("message") if isinstance(summary, dict) else None,
        summary.get("errorMessage") if isinstance(summary, dict) else None,
    ]
    if isinstance(summary, dict):
        details = summary.get("details")
        if isinstance(details, dict):
            candidates.extend([details.get("message"), details.get("errorMessage")])
    for candidate in candidates:
        value = _normalize_text(candidate)
        if value:
            return value[:500]
    return SYNC_TASK_LABELS.get(latest_task.task_type, latest_task.task_type)


def _latest_arrangement_attempt(arrangements: list[EducationExamArrangement]) -> list[EducationExamArrangement]:
    """Return arrangement rows for the latest exam attempt."""
    if not arrangements:
        return []
    latest_key = max((item.round_no or 1, item.payment_no or 1, item.attempt_no or 1) for item in arrangements)
    return [
        item
        for item in arrangements
        if (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1) == latest_key
    ]


def _latest_arrangement_row(arrangements: list[EducationExamArrangement]) -> EducationExamArrangement | None:
    """Return one representative row for the latest exam arrangement attempt."""
    latest_attempt = _latest_arrangement_attempt(arrangements)
    if not latest_attempt:
        return None
    return max(
        latest_attempt,
        key=lambda value: (
            value.updated_at or value.created_at or datetime.min,
            value.id,
        ),
    )


def _latest_score_attempt(scores: list[EducationExamScore]) -> list[EducationExamScore]:
    """Return score rows for the latest exam attempt."""
    return _latest_attempt_scores(scores)


def _scores_for_attempt(scores: list[EducationExamScore], round_no: int, payment_no: int, attempt_no: int) -> list[EducationExamScore]:
    """Return scores belonging to one exam arrangement attempt."""
    return [
        score
        for score in scores
        if (score.round_no or 1, score.payment_no or 1, score.attempt_no or 1) == (round_no, payment_no, attempt_no)
    ]


def _is_effective_score(score: EducationExamScore) -> bool:
    """Return whether one score row represents an actual result instead of a waiting exam placeholder."""
    return score.pass_status != "UNKNOWN" or score.score is not None


def _has_scores_for_arrangement_attempt(arrangements: list[EducationExamArrangement], scores: list[EducationExamScore]) -> bool:
    """Return whether actual score results exist for the latest arrangement attempt."""
    latest_arrangement = _latest_arrangement_row(arrangements)
    if latest_arrangement is None:
        return False
    key = (
        latest_arrangement.round_no or 1,
        latest_arrangement.payment_no or 1,
        latest_arrangement.attempt_no or 1,
    )
    return any(
        _is_effective_score(score)
        and (score.arrangement_id == latest_arrangement.id or (score.round_no, score.payment_no, score.attempt_no) == key)
        for score in scores
    )


def _has_exam_time_for_arrangement_attempt(arrangements: list[EducationExamArrangement], scores: list[EducationExamScore]) -> bool:
    """Return whether the latest arrangement attempt already has exam time facts."""
    latest_arrangement = _latest_arrangement_row(arrangements)
    if latest_arrangement is None:
        return False
    if latest_arrangement.preselected_exam_time or latest_arrangement.admission_exam_time:
        return True
    key = (
        latest_arrangement.round_no or 1,
        latest_arrangement.payment_no or 1,
        latest_arrangement.attempt_no or 1,
    )
    return any(
        score.exam_time is not None
        and (score.arrangement_id == latest_arrangement.id or (score.round_no, score.payment_no, score.attempt_no) == key)
        for score in scores
    )


def _material_status_map_for_rows(db: Session, rows: list[tuple]) -> dict[int, str]:
    """Return derived material statuses for many order rows without per-order queries."""
    if not rows:
        return {}
    order_by_id = {row[0].id: row[0] for row in rows}
    certificate_by_order_id = {row[0].id: row[2] for row in rows}
    work_type_ids = {
        certificate.work_type_id
        for certificate in certificate_by_order_id.values()
        if certificate is not None and certificate.work_type_id is not None
    }
    order_ids = list(order_by_id)
    arrangement_material_statuses: dict[int, str] = {}
    arrangement_rows = (
        db.query(EducationExamArrangement)
        .filter(EducationExamArrangement.order_id.in_(order_ids or [-1]))
        .order_by(
            EducationExamArrangement.order_id.asc(),
            EducationExamArrangement.round_no.desc(),
            EducationExamArrangement.payment_no.desc(),
            EducationExamArrangement.attempt_no.desc(),
            EducationExamArrangement.updated_at.desc().nullslast(),
            EducationExamArrangement.id.desc(),
        )
        .all()
    )
    latest_arrangement_by_order: dict[int, EducationExamArrangement] = {}
    for arrangement in arrangement_rows:
        if arrangement.order_id is not None and arrangement.order_id not in latest_arrangement_by_order:
            latest_arrangement_by_order[arrangement.order_id] = arrangement
    for order_id, arrangement in latest_arrangement_by_order.items():
        status = _latest_arrangement_material_status(arrangement)
        if status:
            arrangement_material_statuses[order_id] = status
    submitted_statuses = {
        order.id: "SUBMITTED"
        for order in order_by_id.values()
        if order.id not in arrangement_material_statuses and order.enrollment_status in {"REVIEWING", "SUBMITTED"}
    }
    rejected_statuses = {
        order.id: "REJECTED"
        for order in order_by_id.values()
        if order.id not in arrangement_material_statuses and order.enrollment_status in {"REJECTED", "FAILED"}
    }
    templates = (
        db.query(WorkMaterialTemplate.id, WorkMaterialTemplate.work_type_id)
        .filter(
            WorkMaterialTemplate.work_type_id.in_(work_type_ids or {-1}),
            WorkMaterialTemplate.is_deleted.is_(False),
            WorkMaterialTemplate.status == "ACTIVE",
        )
        .all()
    )
    template_id_by_work_type = {row.work_type_id: row.id for row in templates}
    required_field_ids_by_template: dict[int, set[int]] = {}
    if templates:
        template_ids = [row.id for row in templates]
        required_rows = (
            db.query(WorkMaterialTemplateField.template_id, WorkMaterialTemplateField.field_id)
            .filter(
                WorkMaterialTemplateField.template_id.in_(template_ids),
                WorkMaterialTemplateField.is_required.is_(True),
                WorkMaterialTemplateField.allow_student_fill.is_(True),
            )
            .all()
        )
        for template_id, field_id in required_rows:
            required_field_ids_by_template.setdefault(template_id, set()).add(field_id)

    submissions_by_order: dict[int, list[StudentMaterialSubmission]] = {}
    if order_ids:
        submissions = (
            db.query(StudentMaterialSubmission)
            .filter(StudentMaterialSubmission.order_id.in_(order_ids))
            .all()
        )
        for submission in submissions:
            submissions_by_order.setdefault(submission.order_id, []).append(submission)

    result: dict[int, str] = {}
    for order_id, order in order_by_id.items():
        if order_id in arrangement_material_statuses:
            result[order_id] = arrangement_material_statuses[order_id]
            continue
        if order_id in submitted_statuses:
            result[order_id] = submitted_statuses[order_id]
            continue
        if order_id in rejected_statuses:
            result[order_id] = rejected_statuses[order_id]
            continue
        certificate = certificate_by_order_id.get(order_id)
        if certificate is None or certificate.work_type_id is None:
            result[order_id] = "NOT_STARTED"
            continue
        template_id = template_id_by_work_type.get(certificate.work_type_id)
        if template_id is None:
            result[order_id] = "READY_TO_SUBMIT"
            continue
        submissions = submissions_by_order.get(order_id, [])
        if not submissions:
            result[order_id] = "NOT_STARTED"
            continue
        if any(item.review_status == "REJECTED" for item in submissions):
            result[order_id] = "REJECTED"
            continue
        required_ids = required_field_ids_by_template.get(template_id, set())
        filled_ids = {
            item.field_id
            for item in submissions
            if _has_submission_value(item.value_text, item.value_json, item.file_items)
        }
        result[order_id] = "READY_TO_SUBMIT" if (not required_ids or required_ids.issubset(filled_ids)) else "FILLING"
    return result


def _free_makeup_map(db: Session) -> dict[int, int]:
    """Return free makeup count keyed by work type id."""
    return {
        row.work_type_id: row.free_makeup_count
        for row in db.query(EducationExamRule.work_type_id, EducationExamRule.free_makeup_count)
        .filter(EducationExamRule.is_deleted.is_(False), EducationExamRule.status == "ACTIVE")
        .all()
    }


def _extract_material_issue_reason_from_sync_task(task: EducationSyncTask) -> str | None:
    """Extract material rejection reason from one station sync task."""
    if task.task_type != "AUDIT_STATUS_SYNC":
        return None
    summary = task.response_summary or {}
    candidates: list[Any] = [
        task.error_message,
        summary.get("message"),
        summary.get("errorMessage"),
    ]
    station_payload = summary.get("stationPayload")
    if isinstance(station_payload, dict):
        candidates.extend([station_payload.get("auditRemark"), station_payload.get("message")])
    details = summary.get("details")
    if isinstance(details, dict):
        payload = details.get("payload")
        if isinstance(payload, dict):
            candidates.extend([payload.get("auditRemark"), payload.get("message")])
    for candidate in candidates:
        value = _normalize_text(candidate)
        if value:
            return value
    return None


def _material_issue_reason(
    submissions: list[StudentMaterialSubmission],
    arrangements: list[EducationExamArrangement],
    sync_tasks: list[EducationSyncTask],
) -> str | None:
    """Return the best available material rejection reason."""
    for item in submissions:
        if item.review_status == "REJECTED":
            value = _normalize_text(item.issue_reason)
            if value:
                return value
    for item in sorted(
        arrangements,
        key=lambda row: (
            row.round_no or 1,
            row.payment_no or 1,
            row.attempt_no or 1,
            row.updated_at.timestamp() if row.updated_at else 0,
            row.id or 0,
        ),
        reverse=True,
    ):
        if item.registration_status == "REJECTED":
            value = _normalize_text(item.remark)
            if value:
                return value
    for task in sync_tasks:
        value = _extract_material_issue_reason_from_sync_task(task)
        if value:
            return value
    return None


def _derived_lifecycle_rows(
    db: Session,
    rows: list[tuple],
    material_status_map: dict[int, str] | None = None,
    score_map: dict[int, list[EducationExamScore]] | None = None,
    arrangement_map: dict[int, list[EducationExamArrangement]] | None = None,
    makeup_map: dict[int, int] | None = None,
) -> list[dict[str, Any]]:
    """Decorate order rows with derived lifecycle facts."""
    order_ids = [row[0].id for row in rows]
    material_status_map = material_status_map if material_status_map is not None else _material_status_map_for_rows(db, rows)
    score_map = score_map if score_map is not None else _score_subjects_for_orders(db, order_ids)
    arrangement_map = arrangement_map if arrangement_map is not None else _arrangements_for_orders(db, order_ids)
    sync_task_map = _sync_tasks_for_orders(db, order_ids)
    makeup_map = makeup_map if makeup_map is not None else _free_makeup_map(db)
    latest_arrangement_by_order = {order_id: _latest_arrangement_row(items) for order_id, items in arrangement_map.items()}
    appraisal_fee_map = _appraisal_fee_status_map_for_orders(db, order_ids, latest_arrangement_by_order)
    submissions_map: dict[int, list[StudentMaterialSubmission]] = {}
    if order_ids:
        submissions = (
            db.query(StudentMaterialSubmission)
            .filter(StudentMaterialSubmission.order_id.in_(order_ids))
            .order_by(StudentMaterialSubmission.order_id.asc(), StudentMaterialSubmission.created_at.desc(), StudentMaterialSubmission.id.desc())
            .all()
        )
        for submission in submissions:
            submissions_map.setdefault(submission.order_id, []).append(submission)
    result: list[dict[str, Any]] = []
    for order, student, certificate, work_type in rows:
        flow_type = _flow_type_for_work_type(work_type)
        student_snapshot = _order_student_snapshot(order)
        student_id = student.id if student is not None else order.student_id
        student_name = student.student_name if student is not None else _normalize_text(student_snapshot.get("studentName")) or order.customer_name
        student_phone = student.phone if student is not None else _normalize_text(student_snapshot.get("phone")) or order.phone
        student_id_card_no = student.id_card_no if student is not None else _normalize_text(student_snapshot.get("idCardNo"))
        material_status = material_status_map.get(order.id, "NOT_STARTED")
        scores = score_map.get(order.id, [])
        arrangements = arrangement_map.get(order.id, [])
        sync_tasks = sync_task_map.get(order.id, [])
        free_makeup_count = makeup_map.get(certificate.work_type_id if certificate else -1)
        node = (
            _derive_lifecycle_node(order, material_status, scores, arrangements, free_makeup_count)
            if flow_type == FIRE_OPERATOR_FLOW_TYPE
            else _derive_simple_lifecycle_node(order, scores, arrangements, free_makeup_count)
        )
        latest_arrangement_row = _latest_arrangement_row(arrangements)
        pre_registration_no = latest_arrangement_row.pre_registration_no if latest_arrangement_row else None
        latest_exam_time_value = _latest_datetime([item.exam_time for item in scores])
        stay_base_date: date | None = None
        if node in {"MATERIAL_REGISTRATION", "SIMPLE_MATERIAL_REGISTRATION"}:
            stay_base_date = _to_local_date(order.paid_at) or _to_local_date(order.created_at)
        elif node == "PRE_REGISTRATION":
            stay_base_date = _to_local_date(latest_arrangement_row.updated_at if latest_arrangement_row else None) or _to_local_date(order.updated_at)
        elif node in {"EXAM_TIME_CONFIRMING", "SIMPLE_EXAM_TIME_CONFIRMING"}:
            stay_base_date = _to_local_date(latest_arrangement_row.shortlisted_at if latest_arrangement_row else None)
            stay_base_date = stay_base_date or _to_local_date(latest_arrangement_row.updated_at if latest_arrangement_row else None)
        elif node in {"MAKEUP_STUDENT", "SIMPLE_EXAM_FAILED"}:
            stay_base_date = (_to_local_date(latest_exam_time_value) + timedelta(days=1)) if latest_exam_time_value else None
            stay_base_date = stay_base_date or _to_local_date(order.updated_at)
        elif node in {"PASSED_STUDENT", "SIMPLE_EXAM_PASSED"}:
            stay_base_date = _to_local_date(latest_exam_time_value) or _to_local_date(order.updated_at)
        latest_sync_at = max(
            [item.synced_at for item in scores if item.synced_at] + [_sync_task_time(item) for item in sync_tasks if _sync_task_time(item)] or [None],
            default=None,
        )
        latest_exam_round = max([item.round_no for item in scores] + [item.round_no for item in arrangements] or [1])
        exam_status = order.exam_status or _score_exam_status(scores, makeup_map.get(certificate.work_type_id if certificate else -1))
        exam_next_action = order.exam_next_action or _exam_next_action(scores, exam_status)
        summary = _score_summary(scores)
        latest_arrangement = _latest_arrangement_summary(arrangements)
        score_attempt_exam_time = _latest_score_attempt_exam_time(arrangements, scores)
        latest_exam_time = summary.get("latestExamTime") or _serialize_timestamp(latest_arrangement["admissionExamTime"] or latest_arrangement["preselectedExamTime"] or score_attempt_exam_time)
        exam_time_stage = _exam_time_stage_for_order(order, arrangements, scores)
        appraisal_fee_status = appraisal_fee_map.get(order.id, {"canApply": False, "reason": "订单未包含可支出的鉴定费"})
        result.append(
            {
                "id": order.id,
                "studentId": student_id,
                "studentName": student_name,
                "phone": student_phone,
                "idCardNo": student_id_card_no,
                "orderId": order.id,
                "orderNo": order.order_no,
                "productName": order.product_name,
                "certificateName": order.certificate_name or (certificate.certificate_name if certificate else None),
                "workTypeId": certificate.work_type_id if certificate else None,
                "workTypeName": work_type.name if work_type else None,
                "flowType": flow_type,
                "currentNode": node,
                "currentNodeName": ALL_LIFECYCLE_NODES.get(node, node),
                "nodeStatus": _node_status_for_node(node),
                "nodeStatusName": NODE_STATUS_LABELS.get(_node_status_for_node(node), _node_status_for_node(node)),
                "warningStatus": "NORMAL",
                "warningStatusName": WARNING_STATUS_LABELS["NORMAL"],
                "materialStatus": material_status,
                "materialStatusName": MATERIAL_STATUSES.get(material_status, material_status),
                "materialIssueReason": _material_issue_reason(submissions_map.get(order.id, []), arrangements, sync_tasks),
                "examStatus": exam_status,
                "examStatusName": EXAM_SCORE_STATUS_LABELS.get(exam_status, exam_status),
                "examNextAction": exam_next_action,
                "examNextActionName": EXAM_NEXT_ACTION_LABELS.get(exam_next_action, exam_next_action),
                "certificateStatus": _certificate_status_group(order.certificate_status),
                "certificateStatusName": CERTIFICATE_STATUS_LABELS.get(_certificate_status_group(order.certificate_status), "未领证"),
                "certificateReceiverType": order.certificate_receiver_type,
                "certificateReceiverTypeName": CERTIFICATE_RECEIVER_TYPE_LABELS.get(order.certificate_receiver_type, order.certificate_receiver_type),
                "certificateReceivedAt": order.certificate_received_at,
                "certificateReceiveFile": order.certificate_receive_file or [],
                "certificateNumber": order.certificate_number,
                "preRegistrationNo": pre_registration_no,
                "examTimeStage": exam_time_stage,
                "examTimeStageName": EXAM_TIME_CONFIRMING_SUBSTATUS_LABELS.get(exam_time_stage, exam_time_stage),
                "admissionExamTime": _serialize_timestamp(latest_arrangement["admissionExamTime"]),
                "preselectedExamTime": _serialize_timestamp(latest_arrangement["preselectedExamTime"]),
                "admissionTicketNo": latest_arrangement["admissionTicketNo"],
                "examSite": latest_arrangement["examSite"],
                "examAddress": latest_arrangement["examAddress"],
                "paymentMethod": latest_arrangement["paymentMethod"],
                "makeupType": latest_arrangement["makeupType"],
                "makeupTypeName": latest_arrangement["makeupTypeName"],
                "appraisalFeeCanApply": appraisal_fee_status["canApply"],
                "appraisalFeeApplyReason": appraisal_fee_status["reason"],
                "appraisalFeeStatus": appraisal_fee_status["status"],
                "appraisalFeeStatusName": appraisal_fee_status["statusName"],
                "appraisalFeeAmount": appraisal_fee_status.get("amount"),
                "appraisalFeePayoutLimit": appraisal_fee_status.get("payoutLimit"),
                "appraisalFeePayoutCount": appraisal_fee_status.get("payoutCount"),
                "appraisalFeeExamArrangementId": appraisal_fee_status.get("examArrangementId"),
                "examArrangementRemark": latest_arrangement["remark"],
                "timeMismatch": latest_arrangement["timeMismatch"],
                "roundNo": latest_exam_round,
                "stayDays": _stay_days_from_base(stay_base_date),
                "latestExamTime": latest_exam_time,
                "scoreSummary": summary,
                "nextAction": NODE_NEXT_ACTIONS.get(node),
                "isMakeup": _is_makeup_candidate(scores),
                "isFreeMakeup": _is_makeup_candidate(scores),
                "isDoubleFailedFreeRetake": _is_double_failed_free_retake(scores),
                "teacherId": order.teacher_id,
                "ownerId": order.owner_id or student.owner_id,
                "lastSyncedAt": _serialize_timestamp(latest_sync_at),
                "latestSyncMessage": _latest_sync_message(sync_tasks),
                "createdAt": _serialize_timestamp(order.created_at),
                "updatedAt": _serialize_timestamp(order.updated_at),
            }
        )
    return result


def _exam_time_confirming_stage_counts(derived_rows: list[dict[str, Any]]) -> dict[str, int]:
    """Return exam-time-confirming substage counts from derived rows."""
    counts = {key: 0 for key in EXAM_TIME_CONFIRMING_SUBSTATUS_LABELS}
    for item in derived_rows:
        if item["currentNode"] != "EXAM_TIME_CONFIRMING":
            continue
        stage = item.get("examTimeStage") or "TO_SELECT"
        if stage in counts:
            counts[stage] += 1
    return counts


APPRAISAL_FEE_STATUS_LABELS = {
    "NO_FEE": "自行缴费",
    "FREE_RETAKE_NOT_REQUIRED": "无需支出",
    "UNPAID_ORDER": "订单未支付",
    "PENDING_PAYOUT": "未支出",
    "APPROVING": "审批中",
    "PENDING_PAYMENT": "待付款",
    "PAID": "已支出",
}


def _appraisal_fee_status_map_for_orders(
    db: Session,
    order_ids: list[int],
    latest_arrangement_by_order: dict[int, EducationExamArrangement | None],
) -> dict[int, dict[str, Any]]:
    """Return appraisal fee payout availability keyed by order id and current exam arrangement."""
    if not order_ids:
        return {}
    rows = (
        db.query(COrderFeeItem)
        .filter(
            COrderFeeItem.order_id.in_(order_ids),
            COrderFeeItem.is_deleted.is_(False),
            COrderFeeItem.component_type == "APPRAISAL_FEE",
            COrderFeeItem.payable_required.is_(True),
        )
        .order_by(COrderFeeItem.order_id.asc(), COrderFeeItem.id.asc())
        .all()
    )
    pending_rows = (
        db.query(FinanceAppraisalFeeApplicationItem, FinanceAppraisalFeeApplication)
        .join(FinanceAppraisalFeeApplication, FinanceAppraisalFeeApplication.id == FinanceAppraisalFeeApplicationItem.application_id)
        .filter(
            FinanceAppraisalFeeApplicationItem.order_id.in_(order_ids),
            FinanceAppraisalFeeApplicationItem.is_deleted.is_(False),
            FinanceAppraisalFeeApplication.is_deleted.is_(False),
            FinanceAppraisalFeeApplication.approval_status.in_(["PENDING_APPROVAL", "APPROVING", "APPROVED"]),
            FinanceAppraisalFeeApplication.payment_status != "PAID",
        )
        .all()
    )
    pending_by_key = {
        (item.order_id, item.exam_arrangement_id): application
        for item, application in pending_rows
    }
    paid_rows = (
        db.query(FinanceAppraisalFeeApplicationItem, FinanceAppraisalFeeApplication)
        .join(FinanceAppraisalFeeApplication, FinanceAppraisalFeeApplication.id == FinanceAppraisalFeeApplicationItem.application_id)
        .filter(
            FinanceAppraisalFeeApplicationItem.order_id.in_(order_ids),
            FinanceAppraisalFeeApplicationItem.is_deleted.is_(False),
            FinanceAppraisalFeeApplication.is_deleted.is_(False),
            FinanceAppraisalFeeApplication.payment_status == "PAID",
        )
        .all()
    )
    paid_by_key = {
        (item.order_id, item.exam_arrangement_id)
        for item, _application in paid_rows
        if item.exam_arrangement_id is not None
    }
    result: dict[int, dict[str, Any]] = {}
    for item in rows:
        if item.order_id in result:
            continue
        arrangement = latest_arrangement_by_order.get(item.order_id)
        payout_count = int(item.payout_count or 0)
        payout_limit = int(item.payout_limit or 1)
        status = "PENDING_PAYOUT"
        reason = None
        not_required_reason = _appraisal_fee_not_required_reason(arrangement.makeup_type if arrangement else None)
        if not_required_reason:
            status = "FREE_RETAKE_NOT_REQUIRED"
            reason = not_required_reason
        elif arrangement and (item.order_id, arrangement.id) in pending_by_key:
            application = pending_by_key[(item.order_id, arrangement.id)]
            status = "PENDING_PAYMENT" if application.approval_status == "APPROVED" else "APPROVING"
            reason = "已有待付款申请" if status == "PENDING_PAYMENT" else "已有审批中申请"
        elif arrangement and (item.order_id, arrangement.id) in paid_by_key:
            status = "PAID"
            reason = "当前考试鉴定费已支出"
        elif item.payout_status in {"PENDING_APPROVAL", "APPROVING"} or item.payable_status == "APPROVING":
            status = "APPROVING"
            reason = "已有审批中申请"
        elif item.payout_status == "APPROVED_PENDING_PAY" or item.payable_status == "PENDING_PAYMENT":
            status = "PENDING_PAYMENT"
            reason = "已有待付款申请"
        elif payout_count >= payout_limit:
            status = "NO_FEE"
            reason = "当前考试需自行缴费"
        result[item.order_id] = {
            "canApply": status == "PENDING_PAYOUT",
            "reason": reason,
            "status": status,
            "statusName": APPRAISAL_FEE_STATUS_LABELS.get(status, status),
            "amount": float(item.amount or 0),
            "payoutLimit": payout_limit,
            "payoutCount": payout_count,
            "examArrangementId": arrangement.id if arrangement else None,
        }
    advance_rows = (
        db.query(FinanceAppraisalFeeAdvancePayment)
        .filter(
            FinanceAppraisalFeeAdvancePayment.source_order_id.in_(order_ids),
            FinanceAppraisalFeeAdvancePayment.is_deleted.is_(False),
        )
        .order_by(FinanceAppraisalFeeAdvancePayment.source_order_id.asc(), FinanceAppraisalFeeAdvancePayment.id.desc())
        .all()
    )
    for item in advance_rows:
        arrangement = latest_arrangement_by_order.get(item.source_order_id)
        if arrangement and item.exam_arrangement_id and arrangement.id != item.exam_arrangement_id:
            continue
        payout_count = int(item.payout_count or 0)
        payout_limit = int(item.payout_limit or 1)
        status = "PENDING_PAYOUT" if item.payment_status == "PAID" else "NO_FEE"
        reason = None if item.payment_status == "PAID" else "代缴鉴定费未支付"
        not_required_reason = _appraisal_fee_not_required_reason(arrangement.makeup_type if arrangement else None)
        if not_required_reason:
            status = "FREE_RETAKE_NOT_REQUIRED"
            reason = not_required_reason
        elif arrangement and (item.source_order_id, arrangement.id) in pending_by_key:
            application = pending_by_key[(item.source_order_id, arrangement.id)]
            status = "PENDING_PAYMENT" if application.approval_status == "APPROVED" else "APPROVING"
            reason = "已有待付款申请" if status == "PENDING_PAYMENT" else "已有审批中申请"
        elif arrangement and (item.source_order_id, arrangement.id) in paid_by_key:
            status = "PAID"
            reason = "当前考试鉴定费已支出"
        elif item.payout_status == "APPROVING":
            status = "APPROVING"
            reason = "已有审批中申请"
        elif item.payout_status == "PENDING_PAYMENT":
            status = "PENDING_PAYMENT"
            reason = "已有待付款申请"
        elif item.payout_status == "PAID" or payout_count >= payout_limit:
            status = "PAID"
            reason = "当前考试鉴定费已支出"
        result[item.source_order_id] = {
            "canApply": status == "PENDING_PAYOUT",
            "reason": reason,
            "status": status,
            "statusName": APPRAISAL_FEE_STATUS_LABELS.get(status, status),
            "amount": float(item.amount or 0),
            "payoutLimit": payout_limit,
            "payoutCount": payout_count,
            "examArrangementId": arrangement.id if arrangement else item.exam_arrangement_id,
        }
    for order_id in order_ids:
        result.setdefault(
            order_id,
            {
                "canApply": False,
                "reason": "当前考试需自行缴费",
                "status": "NO_FEE",
                "statusName": APPRAISAL_FEE_STATUS_LABELS["NO_FEE"],
                "amount": None,
                "payoutLimit": None,
                "payoutCount": None,
                "examArrangementId": latest_arrangement_by_order.get(order_id).id if latest_arrangement_by_order.get(order_id) else None,
            },
        )
    return result


def _certificate_status_group(status: str | None) -> str:
    """Return passed-student certificate receive group."""
    return "CERTIFICATE_RECEIVED" if status == "CERTIFICATE_RECEIVED" else "WAIT_CERTIFICATE"


def _latest_arrangement_summary(arrangements: list[EducationExamArrangement]) -> dict[str, Any]:
    """Return the latest arrangement summary for display and stage derivation."""
    latest = _latest_arrangement_row(arrangements)
    if latest is None:
        return {
            "preselectedExamTime": None,
            "admissionExamTime": None,
            "admissionTicketNo": None,
            "examSite": None,
            "examAddress": None,
            "paymentMethod": None,
            "makeupType": None,
            "makeupTypeName": None,
            "remark": None,
            "timeMismatch": False,
        }
    makeup_type = _normalized_makeup_type(latest.round_no, latest.attempt_no, latest.makeup_type)
    return {
        "preselectedExamTime": latest.preselected_exam_time,
        "admissionExamTime": latest.admission_exam_time,
        "admissionTicketNo": latest.admission_ticket_no,
        "examSite": latest.exam_site,
        "examAddress": latest.exam_address,
        "paymentMethod": latest.payment_method,
        "makeupType": makeup_type,
        "makeupTypeName": MAKEUP_TYPE_LABELS.get(makeup_type, makeup_type),
        "remark": latest.remark,
        "timeMismatch": bool(latest.time_mismatch),
    }


def _latest_score_attempt_exam_time(arrangements: list[EducationExamArrangement], scores: list[EducationExamScore]) -> datetime | None:
    """Return latest exam time from score placeholders for the latest arrangement attempt."""
    latest_arrangement = _latest_arrangement_row(arrangements)
    if latest_arrangement is None:
        return None
    key = (
        latest_arrangement.round_no or 1,
        latest_arrangement.payment_no or 1,
        latest_arrangement.attempt_no or 1,
    )
    return max(
        (
            score.exam_time
            for score in scores
            if score.exam_time
            and (score.arrangement_id == latest_arrangement.id or (score.round_no, score.payment_no, score.attempt_no) == key)
        ),
        default=None,
    )


def _exam_time_stage_for_order(order: COrder, arrangements: list[EducationExamArrangement], scores: list[EducationExamScore]) -> str | None:
    """Derive the exam-time confirmation sub stage for one order."""
    latest = _latest_arrangement_row(arrangements)
    if latest is None or not latest.is_shortlisted:
        return None
    if not _has_exam_time_for_arrangement_attempt(arrangements, scores):
        return "TO_SELECT"
    if not _has_scores_for_arrangement_attempt(arrangements, scores):
        return "TO_CONFIRM"
    return "TO_CONFIRM"


def _lifecycle_appraisal_fee_sql_condition(appraisal_fee_status: str | None) -> str:
    """Return SQL condition for appraisal fee payout status inside exam-time node."""
    if not appraisal_fee_status:
        return "1 = 1"
    normalized_status = appraisal_fee_status.strip().upper()
    if normalized_status == "PENDING_PAYOUT":
        return (
            "NOT EXISTS ("
            "SELECT 1 FROM ("
            "SELECT DISTINCT ON (a.order_id) a.order_id, a.id, a.makeup_type "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC"
            ") latest WHERE latest.makeup_type IN ('MAKEUP', 'FREE_RETAKE')"
            ") "
            "AND NOT EXISTS ("
            "SELECT 1 FROM ("
            "SELECT DISTINCT ON (a.order_id) a.order_id, a.id "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC"
            ") latest_paid "
            "JOIN finance_appraisal_fee_application_items afi ON afi.order_id = o.id AND afi.exam_arrangement_id = latest_paid.id AND afi.is_deleted = false "
            "JOIN finance_appraisal_fee_applications afa ON afa.id = afi.application_id AND afa.is_deleted = false "
            "WHERE afa.payment_status = 'PAID'"
            ") "
            "AND ("
            "EXISTS ("
            "SELECT 1 FROM c_order_fee_items ofi "
            "WHERE ofi.order_id = o.id AND ofi.is_deleted = false "
            "AND ofi.component_type = 'APPRAISAL_FEE' AND ofi.payable_required = true "
            "AND COALESCE(ofi.payout_count, 0) < COALESCE(ofi.payout_limit, 1) "
            "AND COALESCE(ofi.payout_status, 'NONE') NOT IN ('PENDING_APPROVAL', 'APPROVING', 'APPROVED_PENDING_PAY') "
            "AND COALESCE(ofi.payable_status, 'NONE') NOT IN ('APPROVING', 'PENDING_PAYMENT')"
            ") "
            "OR EXISTS ("
            "SELECT 1 FROM ("
            "SELECT DISTINCT ON (a.order_id) a.order_id, a.id "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC"
            ") latest_advance "
            "JOIN finance_appraisal_fee_advance_payments aap "
            "ON aap.source_order_id = o.id AND aap.is_deleted = false "
            "AND aap.payment_status = 'PAID' "
            "AND COALESCE(aap.payout_count, 0) < COALESCE(aap.payout_limit, 1) "
            "AND COALESCE(aap.payout_status, 'NONE') NOT IN ('APPROVING', 'PENDING_PAYMENT', 'PAID') "
            "AND (aap.exam_arrangement_id IS NULL OR aap.exam_arrangement_id = latest_advance.id)"
            ")"
            ")"
        )
    return "1 = 1"


def _lifecycle_exam_time_stage_sql_condition(exam_time_stage: str | None, appraisal_fee_status: str | None = None) -> str:
    """Return SQL condition for exam-time-confirming subtages."""
    latest_arrangement_sql = """
        SELECT DISTINCT ON (a.order_id)
            a.order_id,
            a.id,
            a.round_no,
            a.payment_no,
            a.attempt_no,
            a.is_shortlisted,
            (a.preselected_exam_time IS NOT NULL OR a.admission_exam_time IS NOT NULL OR a.admission_ticket_no IS NOT NULL) AS has_exam_time
        FROM education_exam_arrangements a
        WHERE a.order_id = o.id
        ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC
    """
    latest_score_exists_sql = """
        SELECT 1 FROM education_exam_scores es
        WHERE es.order_id = o.id
          AND (es.arrangement_id = latest.id OR (
            es.arrangement_id IS NULL
            AND es.round_no = latest.round_no
            AND es.payment_no = latest.payment_no
            AND es.attempt_no = latest.attempt_no
          ))
          AND (es.pass_status <> 'UNKNOWN' OR es.score IS NOT NULL)
    """
    latest_score_time_exists_sql = """
        SELECT 1 FROM education_exam_scores es_time
        WHERE es_time.order_id = o.id
          AND es_time.exam_time IS NOT NULL
          AND (es_time.arrangement_id = latest.id OR (
            es_time.arrangement_id IS NULL
            AND es_time.round_no = latest.round_no
            AND es_time.payment_no = latest.payment_no
            AND es_time.attempt_no = latest.attempt_no
          ))
    """
    appraisal_condition = _lifecycle_appraisal_fee_sql_condition(appraisal_fee_status)
    if not exam_time_stage:
        return (
            "EXISTS ("
            f"SELECT 1 FROM ({latest_arrangement_sql}) latest "
            "WHERE latest.is_shortlisted = true "
            f"AND NOT EXISTS ({latest_score_exists_sql})"
            f") AND ({appraisal_condition})"
        )
    normalized_stage = exam_time_stage.strip().upper()
    if normalized_stage == "TO_SELECT":
        return (
            "EXISTS ("
            f"SELECT 1 FROM ({latest_arrangement_sql}) latest "
            "WHERE latest.is_shortlisted = true "
            "AND latest.has_exam_time = false "
            f"AND NOT EXISTS ({latest_score_time_exists_sql}) "
            f"AND NOT EXISTS ({latest_score_exists_sql})"
            f") AND ({appraisal_condition})"
        )
    if normalized_stage == "TO_CONFIRM":
        return (
            "EXISTS ("
            f"SELECT 1 FROM ({latest_arrangement_sql}) latest "
            "WHERE (latest.is_shortlisted = true OR latest.has_exam_time = true) "
            f"AND (latest.has_exam_time = true OR EXISTS ({latest_score_time_exists_sql})) "
            f"AND NOT EXISTS ({latest_score_exists_sql})"
            f") AND ({appraisal_condition})"
        )
    return "1 = 1"


def _lifecycle_stage_sql_condition(current_node: str | None, exam_time_stage: str | None = None, appraisal_fee_status: str | None = None) -> str:
    """Return SQL condition for one lifecycle stage based on fact tables."""
    if current_node == "SIMPLE_MATERIAL_REGISTRATION":
        return (
            "COALESCE(o.exam_status, 'WAIT_EXAM') = 'WAIT_EXAM' "
            "AND NOT EXISTS (SELECT 1 FROM education_exam_arrangements a WHERE a.order_id = o.id) "
            "AND NOT EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = o.id)"
        )
    if current_node == "SIMPLE_EXAM_TIME_CONFIRMING":
        return (
            "EXISTS ("
            "SELECT 1 FROM ("
            "SELECT DISTINCT ON (a.order_id) a.order_id, a.id, a.round_no, a.payment_no, a.attempt_no "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC"
            ") latest WHERE NOT EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = o.id "
            "AND (es.arrangement_id = latest.id OR (es.arrangement_id IS NULL AND es.round_no = latest.round_no AND es.payment_no = latest.payment_no AND es.attempt_no = latest.attempt_no)) "
            "AND (es.pass_status <> 'UNKNOWN' OR es.score IS NOT NULL))"
            ") AND COALESCE(o.exam_status, 'WAIT_EXAM') = 'WAIT_EXAM'"
        )
    if current_node == "SIMPLE_EXAM_FAILED":
        return (
            "("
            "o.exam_status IN ('PARTIAL_FAILED', 'FAILED') "
            "OR (COALESCE(o.exam_status, 'WAIT_EXAM') <> 'PASSED' AND EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = o.id AND (es.pass_status IN ('FAILED', 'ABSENT') OR es.score IS NOT NULL)))"
            ") AND NOT EXISTS ("
            "SELECT 1 FROM ("
            "SELECT DISTINCT ON (a.order_id) a.order_id, a.id, a.round_no, a.payment_no, a.attempt_no "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC"
            ") latest WHERE NOT EXISTS (SELECT 1 FROM education_exam_scores es_result WHERE es_result.order_id = o.id "
            "AND (es_result.arrangement_id = latest.id OR (es_result.arrangement_id IS NULL AND es_result.round_no = latest.round_no AND es_result.payment_no = latest.payment_no AND es_result.attempt_no = latest.attempt_no)) "
            "AND (es_result.pass_status <> 'UNKNOWN' OR es_result.score IS NOT NULL))"
            ")"
        )
    if current_node == "SIMPLE_EXAM_PASSED":
        return "o.exam_status = 'PASSED'"
    if current_node == "MATERIAL_REGISTRATION":
        return (
            "("
            "EXISTS ("
            "SELECT 1 FROM ("
            "SELECT DISTINCT ON (a.order_id) a.order_id, a.registration_status, a.pre_registration_no "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC"
            ") latest_material WHERE latest_material.pre_registration_no IS NULL AND latest_material.registration_status IN ('SUBMITTED', 'REJECTED')"
            ") OR (COALESCE(o.exam_status, 'WAIT_EXAM') = 'WAIT_EXAM' "
            "AND NOT EXISTS (SELECT 1 FROM education_exam_arrangements a WHERE a.order_id = o.id) "
            "AND NOT EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = o.id))"
            ")"
        )
    if current_node in {"MATERIAL_FILLING", "MATERIAL_REVIEW"}:
        return (
            "COALESCE(o.exam_status, 'WAIT_EXAM') = 'WAIT_EXAM' "
            "AND NOT EXISTS (SELECT 1 FROM education_exam_arrangements a WHERE a.order_id = o.id) "
            "AND NOT EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = o.id)"
        )
    if current_node == "PRE_REGISTRATION":
        return (
            "EXISTS ("
            "SELECT 1 FROM ("
            "SELECT DISTINCT ON (a.order_id) a.order_id, a.id, a.round_no, a.payment_no, a.attempt_no, "
            "(a.pre_registration_no IS NOT NULL) AS has_registration, a.is_shortlisted AS is_shortlisted, "
            "(a.preselected_exam_time IS NOT NULL OR a.admission_exam_time IS NOT NULL OR a.admission_ticket_no IS NOT NULL) AS has_any_time_fact "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC"
            ") latest WHERE (latest.has_registration = true OR latest.has_any_time_fact = true) AND latest.is_shortlisted = false "
            "AND NOT EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = o.id AND (es.pass_status <> 'UNKNOWN' OR es.score IS NOT NULL) AND (es.arrangement_id = latest.id OR (es.arrangement_id IS NULL AND es.round_no = latest.round_no AND es.payment_no = latest.payment_no AND es.attempt_no = latest.attempt_no)))"
            ")"
        )
    if current_node == "EXAM_TIME_CONFIRMING":
        return _lifecycle_exam_time_stage_sql_condition(exam_time_stage, appraisal_fee_status)
    if current_node == "MAKEUP_STUDENT":
        return (
            "o.exam_status IN ('PARTIAL_FAILED', 'FAILED') "
            "AND EXISTS (SELECT 1 FROM education_exam_scores es WHERE es.order_id = o.id) "
            "AND NOT EXISTS ("
            "SELECT 1 FROM ("
            "SELECT DISTINCT ON (a.order_id) a.order_id, a.id, a.round_no, a.payment_no, a.attempt_no, a.is_shortlisted "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC"
            ") latest_waiting WHERE latest_waiting.is_shortlisted = true "
            "AND NOT EXISTS (SELECT 1 FROM education_exam_scores es_result WHERE es_result.order_id = o.id "
            "AND (es_result.arrangement_id = latest_waiting.id OR (es_result.arrangement_id IS NULL AND es_result.round_no = latest_waiting.round_no AND es_result.payment_no = latest_waiting.payment_no AND es_result.attempt_no = latest_waiting.attempt_no)) "
            "AND (es_result.pass_status <> 'UNKNOWN' OR es_result.score IS NOT NULL))"
            ") "
            "AND NOT EXISTS ("
            "SELECT 1 FROM ("
            "SELECT DISTINCT ON (a.order_id) a.order_id, a.registration_status, a.pre_registration_no "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC"
            ") latest_material WHERE latest_material.pre_registration_no IS NULL AND latest_material.registration_status IN ('SUBMITTED', 'REJECTED')"
            ")"
        )
    if current_node == "PASSED_STUDENT":
        return "o.exam_status = 'PASSED'"
    return "1 = 1"


def _lifecycle_material_sql_condition(material_status: str | None) -> str:
    """Return SQL condition for one material status filter."""
    if not material_status:
        return "1 = 1"
    normalized_status = material_status.strip().upper()
    if normalized_status == "SUBMITTED":
        return (
            "EXISTS (SELECT 1 FROM (SELECT DISTINCT ON (a.order_id) a.order_id, a.registration_status, a.pre_registration_no "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC) latest_material "
            "WHERE latest_material.pre_registration_no IS NULL AND latest_material.registration_status = 'SUBMITTED') "
            "OR (NOT EXISTS (SELECT 1 FROM education_exam_arrangements a WHERE a.order_id = o.id) AND o.enrollment_status IN ('REVIEWING', 'SUBMITTED'))"
        )
    if normalized_status == "REJECTED":
        return (
            "EXISTS (SELECT 1 FROM (SELECT DISTINCT ON (a.order_id) a.order_id, a.registration_status, a.pre_registration_no "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC) latest_material "
            "WHERE latest_material.pre_registration_no IS NULL AND latest_material.registration_status = 'REJECTED') "
            "OR (NOT EXISTS (SELECT 1 FROM education_exam_arrangements a WHERE a.order_id = o.id) AND o.enrollment_status IN ('REJECTED', 'FAILED')) "
            "OR EXISTS (SELECT 1 FROM student_material_submissions sms WHERE sms.order_id = o.id AND sms.review_status = 'REJECTED')"
        )
    if normalized_status == "NOT_STARTED":
        return (
            "NOT EXISTS (SELECT 1 FROM (SELECT DISTINCT ON (a.order_id) a.order_id, a.registration_status, a.pre_registration_no "
            "FROM education_exam_arrangements a WHERE a.order_id = o.id "
            "ORDER BY a.order_id, a.round_no DESC, a.payment_no DESC, a.attempt_no DESC, a.updated_at DESC NULLS LAST, a.id DESC) latest_material "
            "WHERE latest_material.pre_registration_no IS NULL AND latest_material.registration_status IN ('SUBMITTED', 'REJECTED')) "
            "AND ("
            "NOT EXISTS (SELECT 1 FROM student_material_submissions sms WHERE sms.order_id = o.id) "
            "OR ((o.enrollment_status IS NULL OR o.enrollment_status NOT IN ('REVIEWING', 'SUBMITTED')) "
            "AND EXISTS (SELECT 1 FROM student_material_submissions sms WHERE sms.order_id = o.id) "
            "AND NOT EXISTS (SELECT 1 FROM student_material_submissions sms WHERE sms.order_id = o.id AND sms.review_status = 'REJECTED'))"
            ")"
        )
    if normalized_status in {"FILLING", "INCOMPLETE", "PENDING_REVIEW", "READY_TO_SUBMIT"}:
        return "(o.enrollment_status IS NULL OR o.enrollment_status NOT IN ('REVIEWING', 'SUBMITTED')) AND EXISTS (SELECT 1 FROM student_material_submissions sms WHERE sms.order_id = o.id) AND NOT EXISTS (SELECT 1 FROM student_material_submissions sms WHERE sms.order_id = o.id AND sms.review_status = 'REJECTED')"
    return "1 = 1"


def _scoped_lifecycle_order_ids(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None,
    current_node: str | None,
    node_status: str | None,
    warning_status: str | None,
    material_status: str | None,
    exam_time_stage: str | None,
    appraisal_fee_status: str | None,
    exam_next_action: str | None,
    certificate_status: str | None,
    teacher_id: int | None,
    work_type_id: int | None,
    page: int,
    page_size: int,
    sort_field: str | None = None,
    sort_order: str | None = None,
    fire_only: bool = False,
) -> tuple[list[int], int]:
    """Return accurately counted and paged lifecycle order ids."""
    normalized_sort_field, normalized_sort_order = _normalize_lifecycle_sort(sort_field, sort_order)
    _, visible_user_ids = _get_scope_user_ids(db, current_user, LIFECYCLE_SCOPE_MODULE)
    work_type_ids = _fire_work_type_ids(db, work_type_id) if fire_only else _work_type_ids_for_lifecycle(db, work_type_id)
    certificate_ids = _certificate_ids_for_work_types(db, work_type_ids)
    if not certificate_ids:
        return [], 0
    params: dict[str, Any] = {
        "keyword": f"%{keyword.strip()}%" if keyword else None,
        "teacher_id": teacher_id,
        "visible_user_ids": list(visible_user_ids or []),
        "certificate_ids": certificate_ids,
    }
    conditions = [
        *_active_lifecycle_order_sql_conditions("o"),
        "(o.student_order_type IS NULL OR o.student_order_type <> 'APPRAISAL_FEE_PAYMENT')",
        "o.certificate_id = ANY(:certificate_ids)",
        _lifecycle_stage_sql_condition(current_node, exam_time_stage, appraisal_fee_status),
        _lifecycle_material_sql_condition(material_status),
    ]
    if keyword:
        conditions.append(
            "(o.order_no ILIKE :keyword OR EXISTS ("
            "SELECT 1 FROM students s WHERE s.id = o.student_id AND s.is_deleted = false "
            "AND (s.student_name ILIKE :keyword OR s.phone ILIKE :keyword OR s.id_card_no ILIKE :keyword)"
            "))"
        )
    if teacher_id:
        conditions.append("o.teacher_id = :teacher_id")
    if exam_next_action:
        params["exam_next_action"] = exam_next_action.strip().upper()
        conditions.append("o.exam_next_action = :exam_next_action")
    if current_node == "PASSED_STUDENT" and certificate_status:
        normalized_certificate_status = certificate_status.strip().upper()
        if normalized_certificate_status == "CERTIFICATE_RECEIVED":
            conditions.append("o.certificate_status = 'CERTIFICATE_RECEIVED'")
        elif normalized_certificate_status == "WAIT_CERTIFICATE":
            conditions.append("(o.certificate_status IS NULL OR o.certificate_status <> 'CERTIFICATE_RECEIVED')")
    if visible_user_ids is not None:
        if not visible_user_ids:
            conditions.append("false")
        else:
            conditions.append(
                "(o.owner_id = ANY(:visible_user_ids) OR o.teacher_id = ANY(:visible_user_ids) OR o.recruiter_id = ANY(:visible_user_ids) "
                "OR o.source_owner_id = ANY(:visible_user_ids) OR EXISTS ("
                "SELECT 1 FROM students scope_s WHERE scope_s.id = o.student_id AND scope_s.is_deleted = false "
                "AND (scope_s.owner_id = ANY(:visible_user_ids) OR scope_s.recruiter_id = ANY(:visible_user_ids) "
                "OR scope_s.source_owner_id = ANY(:visible_user_ids) OR scope_s.created_by = ANY(:visible_user_ids))"
                "))"
            )
    if node_status and node_status != "IN_PROGRESS":
        conditions.append("false")
    if warning_status and warning_status != "NORMAL":
        conditions.append("false")
    where_sql = " AND ".join(f"({condition})" for condition in conditions)
    base_sql = f"""
        WITH filtered AS (
            SELECT o.id, o.created_at, o.updated_at, o.paid_at, o.exam_status
            FROM c_orders o
            WHERE {where_sql}
        )
    """
    count_sql = text(base_sql + " SELECT COUNT(*) FROM filtered")
    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size
    if normalized_sort_field:
        order_clause = _lifecycle_sql_order_clause(normalized_sort_field, normalized_sort_order or "descend")
        page_sql = text(
            base_sql
            + f"""
            , latest_arrangement AS (
                SELECT DISTINCT ON (a.order_id)
                    a.order_id,
                    a.preselected_exam_time,
                    a.admission_exam_time,
                    a.updated_at,
                    a.shortlisted_at
                FROM education_exam_arrangements a
                JOIN filtered f ON f.id = a.order_id
                ORDER BY
                    a.order_id,
                    a.round_no DESC,
                    a.payment_no DESC,
                    a.attempt_no DESC,
                    a.updated_at DESC NULLS LAST,
                    a.id DESC
            ),
            score_stats AS (
                SELECT
                    es.order_id,
                    MAX(es.exam_time) AS latest_exam_time,
                    MAX(es.synced_at) AS latest_score_synced_at
                FROM education_exam_scores es
                JOIN filtered f ON f.id = es.order_id
                GROUP BY es.order_id
            ),
            sync_task_stats AS (
                SELECT
                    est.order_id,
                    MAX(COALESCE(est.finished_at, est.started_at, est.created_at)) AS latest_task_synced_at
                FROM education_sync_tasks est
                JOIN filtered f ON f.id = est.order_id
                GROUP BY est.order_id
            ),
            sortable AS (
                SELECT
                    f.id,
                    f.created_at,
                    la.preselected_exam_time,
                    la.admission_exam_time,
                    CASE
                        WHEN ss.latest_score_synced_at IS NULL THEN sts.latest_task_synced_at
                        WHEN sts.latest_task_synced_at IS NULL THEN ss.latest_score_synced_at
                        ELSE GREATEST(ss.latest_score_synced_at, sts.latest_task_synced_at)
                    END AS latest_synced_at,
                    GREATEST(
                        CURRENT_DATE - COALESCE(
                            CASE
                                WHEN :sort_current_node = 'MATERIAL_REGISTRATION' THEN
                                    COALESCE(
                                        CASE
                                            WHEN f.paid_at ~ '^\\d{{4}}-\\d{{2}}-\\d{{2}}' THEN substring(f.paid_at, 1, 10)::date
                                            ELSE NULL
                                        END,
                                        f.created_at::date
                                    )
                                WHEN :sort_current_node = 'PRE_REGISTRATION' THEN COALESCE(la.updated_at::date, f.updated_at::date)
                                WHEN :sort_current_node = 'EXAM_TIME_CONFIRMING' THEN COALESCE(la.shortlisted_at::date, la.updated_at::date)
                                WHEN :sort_current_node = 'MAKEUP_STUDENT' THEN COALESCE(ss.latest_exam_time::date + 1, f.updated_at::date)
                                WHEN :sort_current_node = 'PASSED_STUDENT' THEN COALESCE(ss.latest_exam_time::date, f.updated_at::date)
                                ELSE f.created_at::date
                            END,
                            CURRENT_DATE
                        ),
                        0
                    ) AS stay_days
                FROM filtered f
                LEFT JOIN latest_arrangement la ON la.order_id = f.id
                LEFT JOIN score_stats ss ON ss.order_id = f.id
                LEFT JOIN sync_task_stats sts ON sts.order_id = f.id
            )
            SELECT id
            FROM sortable
            ORDER BY {order_clause}
            LIMIT :limit OFFSET :offset
            """
        )
        params["sort_current_node"] = (current_node or "").strip().upper()
    else:
        page_sql = text(base_sql + " SELECT id FROM filtered ORDER BY created_at DESC, id DESC LIMIT :limit OFFSET :offset")
    total = db.execute(count_sql, params).scalar_one()
    order_ids = [row[0] for row in db.execute(page_sql, params).all()]
    return order_ids, total


def _scoped_lifecycle_node_counts(db: Session, current_user: UnifiedUser, work_type_id: int | None) -> dict[str, int]:
    """Return lifecycle node counts computed by database facts."""
    counts: dict[str, int] = {}
    nodes = SIMPLE_LIFECYCLE_NODES if _is_simple_work_type_id(db, work_type_id) else LIFECYCLE_NODES
    for node in nodes:
        _order_ids, total = _scoped_lifecycle_order_ids(
            db,
            current_user,
            keyword=None,
            current_node=node,
            node_status=None,
            warning_status=None,
            material_status=None,
            exam_time_stage=None,
            appraisal_fee_status=None,
            exam_next_action=None,
            certificate_status=None,
            teacher_id=None,
            work_type_id=work_type_id,
            page=1,
            page_size=1,
            fire_only=False,
        )
        counts[node] = total
    return counts


def _scoped_material_status_counts(db: Session, current_user: UnifiedUser, work_type_id: int | None) -> dict[str, int]:
    """Return material sub-status counts scoped to the material lifecycle node."""
    result = {"NOT_STARTED": 0, "READY_TO_SUBMIT": 0, "REJECTED": 0, "SUBMITTED": 0}
    for status in result:
        _order_ids, total = _scoped_lifecycle_order_ids(
            db,
            current_user,
            keyword=None,
            current_node="MATERIAL_REGISTRATION",
            node_status=None,
            warning_status=None,
            material_status=status,
            exam_time_stage=None,
            appraisal_fee_status=None,
            exam_next_action=None,
            certificate_status=None,
            teacher_id=None,
            work_type_id=work_type_id,
            page=1,
            page_size=1,
            fire_only=False,
        )
        result[status] = total
    return result


def _scoped_makeup_action_counts(db: Session, current_user: UnifiedUser, work_type_id: int | None) -> dict[str, int]:
    """Return makeup-stage counts grouped by the order next action snapshot."""
    result = {"MAKEUP": 0, "REAPPLY": 0, "FREE_RETAKE": 0}
    for action in result:
        _order_ids, total = _scoped_lifecycle_order_ids(
            db,
            current_user,
            keyword=None,
            current_node="MAKEUP_STUDENT",
            node_status=None,
            warning_status=None,
            material_status=None,
            exam_time_stage=None,
            appraisal_fee_status=None,
            exam_next_action=action,
            certificate_status=None,
            teacher_id=None,
            work_type_id=work_type_id,
            page=1,
            page_size=1,
            fire_only=False,
        )
        result[action] = total
    return result


def _scoped_passed_certificate_counts(db: Session, current_user: UnifiedUser, work_type_id: int | None) -> dict[str, int]:
    """Return passed-student counts grouped by certificate receive status."""
    result = {"WAIT_CERTIFICATE": 0, "CERTIFICATE_RECEIVED": 0}
    for status in result:
        _order_ids, total = _scoped_lifecycle_order_ids(
            db,
            current_user,
            keyword=None,
            current_node="PASSED_STUDENT",
            node_status=None,
            warning_status=None,
            material_status=None,
            exam_time_stage=None,
            appraisal_fee_status=None,
            exam_next_action=None,
            certificate_status=status,
            teacher_id=None,
            work_type_id=work_type_id,
            page=1,
            page_size=1,
            fire_only=False,
        )
        result[status] = total
    return result


def _empty_lifecycle_overview_counts() -> dict[str, int]:
    """Return zero-filled overview counters for lifecycle dashboard cards."""
    return {
        "material_node": 0,
        "pre_registration_node": 0,
        "exam_time_node": 0,
        "makeup_node": 0,
        "passed_node": 0,
        "material_unfilled": 0,
        "material_ready": 0,
        "material_rejected": 0,
        "material_submitted": 0,
        "exam_time_to_select": 0,
        "exam_time_to_confirm": 0,
        "appraisal_fee_pending": 0,
        "makeup_single": 0,
        "makeup_reapply": 0,
        "makeup_free_retake": 0,
        "passed_unreceived": 0,
        "passed_received": 0,
    }


def _work_type_or_none(db: Session, work_type_id: int | None) -> WorkType | None:
    """Return one active work type by id when provided."""
    if work_type_id is None:
        return None
    return db.query(WorkType).filter(WorkType.id == work_type_id, WorkType.is_deleted.is_(False)).first()


def _lifecycle_node_definitions(flow_type: str) -> list[dict[str, Any]]:
    """Return lifecycle node definitions for one flow type."""
    nodes = LIFECYCLE_NODES if flow_type == FIRE_OPERATOR_FLOW_TYPE else SIMPLE_LIFECYCLE_NODES
    return [{"node": node, "nodeName": name, "nextAction": NODE_NEXT_ACTIONS.get(node)} for node, name in nodes.items()]


def list_lifecycle_work_types(db: Session) -> list[dict[str, Any]]:
    """List active work types with enabled exam rules for the lifecycle page."""
    rows = (
        db.query(WorkType)
        .filter(
            WorkType.is_deleted.is_(False),
            WorkType.status == "ACTIVE",
            db.query(EducationExamRule.id)
            .filter(
                EducationExamRule.work_type_id == WorkType.id,
                EducationExamRule.is_deleted.is_(False),
                EducationExamRule.status == "ACTIVE",
            )
            .exists(),
        )
        .order_by(WorkType.sort.asc(), WorkType.id.asc())
        .all()
    )
    return [
        {
            "id": item.id,
            "code": item.code,
            "name": item.name,
            "sort": item.sort,
            "flowType": _flow_type_for_work_type(item),
            "nodes": _lifecycle_node_definitions(_flow_type_for_work_type(item)),
        }
        for item in rows
    ]


def _simple_lifecycle_overview(db: Session, current_user: UnifiedUser, work_type_id: int | None) -> dict[str, Any]:
    """Return simplified lifecycle overview stats for non-fire work types."""
    counts = _scoped_lifecycle_node_counts(db, current_user, work_type_id)
    node_counts = {node: counts.get(node, 0) for node in SIMPLE_LIFECYCLE_NODES}
    return {
        "total": sum(node_counts.values()),
        "flowType": SIMPLE_EXAM_FLOW_TYPE,
        "nodeCounts": [{"node": node, "nodeName": SIMPLE_LIFECYCLE_NODES[node], "count": node_counts[node]} for node in SIMPLE_LIFECYCLE_NODES],
        "cards": {
            "materialUnfilled": node_counts["SIMPLE_MATERIAL_REGISTRATION"],
            "materialReadyToSubmit": 0,
            "materialRejected": 0,
            "materialSubmitted": 0,
            "shortlistPending": 0,
            "unselectedExamTime": node_counts["SIMPLE_EXAM_TIME_CONFIRMING"],
            "examTimeSelected": 0,
            "appraisalFeePending": 0,
            "makeupPending": node_counts["SIMPLE_EXAM_FAILED"],
            "makeupSingle": 0,
            "makeupReapply": node_counts["SIMPLE_EXAM_FAILED"],
            "makeupFreeRetake": 0,
            "passedUnreceived": 0,
            "passedReceived": node_counts["SIMPLE_EXAM_PASSED"],
            "warningCount": 0,
            "archivedPassed": node_counts["SIMPLE_EXAM_PASSED"],
        },
    }


def _scoped_lifecycle_overview_counts(db: Session, current_user: UnifiedUser, work_type_id: int | None) -> dict[str, int]:
    """Return all lifecycle overview counters with one database aggregation query."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, LIFECYCLE_SCOPE_MODULE)
    work_type_ids = _fire_work_type_ids(db, work_type_id)
    certificate_ids = _certificate_ids_for_work_types(db, work_type_ids)
    if not certificate_ids:
        return _empty_lifecycle_overview_counts()
    params: dict[str, Any] = {"certificate_ids": certificate_ids}
    scope_conditions = [
        *_active_lifecycle_order_sql_conditions("o"),
        "s.is_deleted = false",
        "(o.student_order_type IS NULL OR o.student_order_type <> 'APPRAISAL_FEE_PAYMENT')",
        "o.certificate_id = ANY(:certificate_ids)",
    ]
    if visible_user_ids is not None:
        if not visible_user_ids:
            scope_conditions.append("false")
        else:
            params["visible_user_ids"] = sorted(visible_user_ids)
            scope_conditions.append(
                "(o.owner_id = ANY(:visible_user_ids) OR o.teacher_id = ANY(:visible_user_ids) "
                "OR o.recruiter_id = ANY(:visible_user_ids) OR o.source_owner_id = ANY(:visible_user_ids) "
                "OR s.owner_id = ANY(:visible_user_ids) OR s.recruiter_id = ANY(:visible_user_ids) "
                "OR s.source_owner_id = ANY(:visible_user_ids) OR s.created_by = ANY(:visible_user_ids))"
            )
    where_sql = " AND ".join(f"({condition})" for condition in scope_conditions)
    sql = text(
        f"""
        WITH base_orders AS (
            SELECT
                o.id,
                o.enrollment_status,
                o.exam_status,
                o.exam_next_action,
                o.certificate_status
            FROM c_orders o
            JOIN students s ON s.id = o.student_id
            WHERE {where_sql}
        ),
        latest_arrangement AS (
            SELECT DISTINCT ON (a.order_id)
                a.order_id,
                a.id,
                a.round_no,
                a.payment_no,
                a.attempt_no,
                a.registration_status,
                a.pre_registration_no,
                a.makeup_type,
                a.is_shortlisted,
                (a.preselected_exam_time IS NOT NULL OR a.admission_exam_time IS NOT NULL) AS has_arrangement_exam_time
            FROM education_exam_arrangements a
            JOIN base_orders bo ON bo.id = a.order_id
            ORDER BY
                a.order_id,
                a.round_no DESC,
                a.payment_no DESC,
                a.attempt_no DESC,
                a.updated_at DESC NULLS LAST,
                a.id DESC
        ),
        latest_score_by_arrangement AS (
            SELECT
                la.order_id,
                COALESCE(BOOL_OR(es.pass_status <> 'UNKNOWN' OR es.score IS NOT NULL), false) AS has_result,
                COALESCE(BOOL_OR(es.exam_time IS NOT NULL), false) AS has_exam_time
            FROM latest_arrangement la
            LEFT JOIN education_exam_scores es ON es.arrangement_id = la.id
            GROUP BY la.order_id
        ),
        latest_score_by_attempt AS (
            SELECT
                la.order_id,
                COALESCE(BOOL_OR(es.pass_status <> 'UNKNOWN' OR es.score IS NOT NULL), false) AS has_result,
                COALESCE(BOOL_OR(es.exam_time IS NOT NULL), false) AS has_exam_time
            FROM latest_arrangement la
            LEFT JOIN education_exam_scores es
                ON es.order_id = la.order_id
                AND es.arrangement_id IS NULL
                AND es.round_no = la.round_no
                AND es.payment_no = la.payment_no
                AND es.attempt_no = la.attempt_no
            GROUP BY la.order_id
        ),
        order_score_flags AS (
            SELECT es.order_id, true AS has_any_score
            FROM education_exam_scores es
            JOIN base_orders bo ON bo.id = es.order_id
            GROUP BY es.order_id
        ),
        material_flags AS (
            SELECT
                bo.id AS order_id,
                COALESCE(COUNT(sms.id) > 0, false) AS has_submission,
                COALESCE(BOOL_OR(sms.review_status = 'REJECTED'), false) AS has_rejected_submission
            FROM base_orders bo
            LEFT JOIN student_material_submissions sms ON sms.order_id = bo.id
            GROUP BY bo.id
        ),
        facts AS (
            SELECT
                bo.*,
                la.id AS latest_arrangement_id,
                la.registration_status,
                la.pre_registration_no,
                la.makeup_type,
                COALESCE(la.is_shortlisted, false) AS is_shortlisted,
                COALESCE(la.has_arrangement_exam_time, false) AS has_arrangement_exam_time,
                COALESCE(osf.has_any_score, false) AS has_any_score,
                COALESCE(lba.has_result, false) OR COALESCE(lat.has_result, false) AS latest_has_result,
                COALESCE(lba.has_exam_time, false) OR COALESCE(lat.has_exam_time, false) AS latest_has_exam_time,
                COALESCE(mf.has_submission, false) AS has_submission,
                COALESCE(mf.has_rejected_submission, false) AS has_rejected_submission,
                (
                    la.pre_registration_no IS NULL
                    AND la.registration_status IN ('SUBMITTED', 'REJECTED')
                ) AS is_latest_material_review,
                (
                    (
                        la.pre_registration_no IS NULL
                        AND la.registration_status IN ('SUBMITTED', 'REJECTED')
                    )
                    OR (
                        COALESCE(bo.exam_status, 'WAIT_EXAM') = 'WAIT_EXAM'
                        AND la.id IS NULL
                        AND COALESCE(osf.has_any_score, false) = false
                    )
                ) AS is_material_node,
                (
                    la.pre_registration_no IS NOT NULL
                    AND COALESCE(la.is_shortlisted, false) = false
                    AND (COALESCE(lba.has_result, false) OR COALESCE(lat.has_result, false)) = false
                ) AS is_pre_registration_node,
                (
                    COALESCE(la.is_shortlisted, false) = true
                    AND (COALESCE(lba.has_result, false) OR COALESCE(lat.has_result, false)) = false
                ) AS is_exam_time_node,
                (
                    bo.exam_status IN ('PARTIAL_FAILED', 'FAILED')
                    AND COALESCE(osf.has_any_score, false) = true
                    AND NOT (
                        COALESCE(la.is_shortlisted, false) = true
                        AND (COALESCE(lba.has_result, false) OR COALESCE(lat.has_result, false)) = false
                    )
                    AND NOT (
                        la.pre_registration_no IS NULL
                        AND la.registration_status IN ('SUBMITTED', 'REJECTED')
                    )
                ) AS is_makeup_node,
                (bo.exam_status = 'PASSED') AS is_passed_node
            FROM base_orders bo
            LEFT JOIN latest_arrangement la ON la.order_id = bo.id
            LEFT JOIN latest_score_by_arrangement lba ON lba.order_id = bo.id
            LEFT JOIN latest_score_by_attempt lat ON lat.order_id = bo.id
            LEFT JOIN order_score_flags osf ON osf.order_id = bo.id
            LEFT JOIN material_flags mf ON mf.order_id = bo.id
        )
        SELECT
            COUNT(*) FILTER (WHERE is_material_node) AS material_node,
            COUNT(*) FILTER (WHERE is_pre_registration_node) AS pre_registration_node,
            COUNT(*) FILTER (WHERE is_exam_time_node) AS exam_time_node,
            COUNT(*) FILTER (WHERE is_makeup_node) AS makeup_node,
            COUNT(*) FILTER (WHERE is_passed_node) AS passed_node,
            COUNT(*) FILTER (
                WHERE is_material_node
                  AND NOT is_latest_material_review
                  AND (
                    has_submission = false
                    OR (
                        (enrollment_status IS NULL OR enrollment_status NOT IN ('REVIEWING', 'SUBMITTED'))
                        AND has_submission = true
                        AND has_rejected_submission = false
                    )
                  )
            ) AS material_unfilled,
            COUNT(*) FILTER (
                WHERE is_material_node
                  AND (enrollment_status IS NULL OR enrollment_status NOT IN ('REVIEWING', 'SUBMITTED'))
                  AND has_submission = true
                  AND has_rejected_submission = false
            ) AS material_ready,
            COUNT(*) FILTER (
                WHERE is_material_node
                  AND (
                    (
                        pre_registration_no IS NULL
                        AND registration_status = 'REJECTED'
                    )
                    OR (
                        latest_arrangement_id IS NULL
                        AND enrollment_status IN ('REJECTED', 'FAILED')
                    )
                    OR has_rejected_submission = true
                  )
            ) AS material_rejected,
            COUNT(*) FILTER (
                WHERE is_material_node
                  AND (
                    (
                        pre_registration_no IS NULL
                        AND registration_status = 'SUBMITTED'
                    )
                    OR (
                        latest_arrangement_id IS NULL
                        AND enrollment_status IN ('REVIEWING', 'SUBMITTED')
                    )
                  )
            ) AS material_submitted,
            COUNT(*) FILTER (
                WHERE is_exam_time_node
                  AND has_arrangement_exam_time = false
                  AND latest_has_exam_time = false
            ) AS exam_time_to_select,
            COUNT(*) FILTER (
                WHERE is_exam_time_node
                  AND (has_arrangement_exam_time = true OR latest_has_exam_time = true)
            ) AS exam_time_to_confirm,
            COUNT(*) FILTER (
                WHERE is_exam_time_node
                  AND COALESCE(makeup_type, 'NORMAL') NOT IN ('MAKEUP', 'FREE_RETAKE')
                  AND NOT EXISTS (
                    SELECT 1
                    FROM finance_appraisal_fee_application_items afi
                    JOIN finance_appraisal_fee_applications afa
                      ON afa.id = afi.application_id
                     AND afa.is_deleted = false
                    WHERE afi.order_id = facts.id
                      AND afi.exam_arrangement_id = facts.latest_arrangement_id
                      AND afi.is_deleted = false
                      AND afa.payment_status = 'PAID'
                  )
                  AND (
                    EXISTS (
                      SELECT 1 FROM c_order_fee_items ofi
                      WHERE ofi.order_id = facts.id
                        AND ofi.is_deleted = false
                        AND ofi.component_type = 'APPRAISAL_FEE'
                        AND ofi.payable_required = true
                        AND COALESCE(ofi.payout_count, 0) < COALESCE(ofi.payout_limit, 1)
                        AND COALESCE(ofi.payout_status, 'NONE') NOT IN ('PENDING_APPROVAL', 'APPROVING', 'APPROVED_PENDING_PAY')
                        AND COALESCE(ofi.payable_status, 'NONE') NOT IN ('APPROVING', 'PENDING_PAYMENT')
                    )
                    OR EXISTS (
                      SELECT 1 FROM finance_appraisal_fee_advance_payments aap
                      WHERE aap.source_order_id = facts.id
                        AND aap.is_deleted = false
                        AND aap.payment_status = 'PAID'
                        AND COALESCE(aap.payout_count, 0) < COALESCE(aap.payout_limit, 1)
                        AND COALESCE(aap.payout_status, 'NONE') NOT IN ('APPROVING', 'PENDING_PAYMENT', 'PAID')
                        AND (aap.exam_arrangement_id IS NULL OR aap.exam_arrangement_id = facts.latest_arrangement_id)
                    )
                  )
            ) AS appraisal_fee_pending,
            COUNT(*) FILTER (WHERE is_makeup_node AND exam_next_action = 'MAKEUP') AS makeup_single,
            COUNT(*) FILTER (WHERE is_makeup_node AND exam_next_action = 'REAPPLY') AS makeup_reapply,
            COUNT(*) FILTER (WHERE is_makeup_node AND exam_next_action = 'FREE_RETAKE') AS makeup_free_retake,
            COUNT(*) FILTER (
                WHERE is_passed_node
                  AND (certificate_status IS NULL OR certificate_status <> 'CERTIFICATE_RECEIVED')
            ) AS passed_unreceived,
            COUNT(*) FILTER (
                WHERE is_passed_node
                  AND certificate_status = 'CERTIFICATE_RECEIVED'
            ) AS passed_received
        FROM facts
        """
    )
    row = db.execute(sql, params).mappings().one()
    counts = _empty_lifecycle_overview_counts()
    counts.update({key: int(row[key] or 0) for key in counts})
    return counts


def lifecycle_overview(db: Session, current_user: UnifiedUser, work_type_id: int | None = None) -> dict[str, Any]:
    """Return lifecycle overview stats from order, material, exam time and score facts."""
    work_type = _work_type_or_none(db, work_type_id)
    if work_type_id is not None and _flow_type_for_work_type(work_type) == SIMPLE_EXAM_FLOW_TYPE:
        return _simple_lifecycle_overview(db, current_user, work_type_id)
    overview_counts = _scoped_lifecycle_overview_counts(db, current_user, work_type_id)
    node_counts = {
        "MATERIAL_REGISTRATION": overview_counts["material_node"],
        "PRE_REGISTRATION": overview_counts["pre_registration_node"],
        "EXAM_TIME_CONFIRMING": overview_counts["exam_time_node"],
        "MAKEUP_STUDENT": overview_counts["makeup_node"],
        "PASSED_STUDENT": overview_counts["passed_node"],
    }
    total = sum(node_counts.values())
    return {
        "total": total,
        "flowType": FIRE_OPERATOR_FLOW_TYPE,
        "nodeCounts": [{"node": node, "nodeName": LIFECYCLE_NODES[node], "count": node_counts[node]} for node in LIFECYCLE_NODES],
        "cards": {
            "materialUnfilled": overview_counts["material_unfilled"],
            "materialReadyToSubmit": overview_counts["material_ready"],
            "materialRejected": overview_counts["material_rejected"],
            "materialSubmitted": overview_counts["material_submitted"],
            "shortlistPending": node_counts["PRE_REGISTRATION"],
            "unselectedExamTime": overview_counts["exam_time_to_select"],
            "examTimeSelected": overview_counts["exam_time_to_confirm"],
            "appraisalFeePending": overview_counts["appraisal_fee_pending"],
            "makeupPending": node_counts["MAKEUP_STUDENT"],
            "makeupSingle": overview_counts["makeup_single"],
            "makeupReapply": overview_counts["makeup_reapply"],
            "makeupFreeRetake": overview_counts["makeup_free_retake"],
            "passedUnreceived": overview_counts["passed_unreceived"],
            "passedReceived": overview_counts["passed_received"],
            "warningCount": 0,
            "archivedPassed": node_counts["PASSED_STUDENT"],
        },
    }


def _normalize_lifecycle_sort(sort_field: str | None, sort_order: str | None) -> tuple[str | None, str | None]:
    """Return one allowed lifecycle sort pair."""
    normalized_field = (sort_field or "").strip()
    normalized_order = (sort_order or "").strip()
    if normalized_field not in LIFECYCLE_SORT_FIELDS or normalized_order not in LIFECYCLE_SORT_ORDERS:
        return None, None
    return normalized_field, normalized_order


def _lifecycle_sql_order_clause(sort_field: str, sort_order: str) -> str:
    """Return a safe SQL ORDER BY clause for lifecycle list sorting."""
    direction = "ASC" if sort_order == "ascend" else "DESC"
    if sort_field == "lastSyncedAt":
        return f"latest_synced_at {direction} NULLS LAST, id {direction}"
    if sort_field == "preselectedExamTime":
        return f"preselected_exam_time {direction} NULLS LAST, id {direction}"
    if sort_field == "admissionExamTime":
        return f"admission_exam_time {direction} NULLS LAST, id {direction}"
    return f"stay_days {direction}, id {direction}"


def _lifecycle_rows_for_order_ids(
    db: Session,
    current_user: UnifiedUser,
    order_ids: list[int],
    work_type_id: int | None,
) -> list[dict[str, Any]]:
    """Return lifecycle rows for order ids preserving incoming order."""
    if not order_ids:
        return []
    order_position = {order_id: index for index, order_id in enumerate(order_ids)}
    rows = lifecycle_base_query(db, current_user, work_type_id).filter(COrder.id.in_(order_ids)).all()
    rows.sort(key=lambda row: order_position.get(row[0].id, 0))
    return _derived_lifecycle_rows(db, rows)


def list_lifecycles(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    current_node: str | None = None,
    node_status: str | None = None,
    warning_status: str | None = None,
    material_status: str | None = None,
    exam_time_stage: str | None = None,
    appraisal_fee_status: str | None = None,
    exam_next_action: str | None = None,
    certificate_status: str | None = None,
    teacher_id: int | None = None,
    work_type_id: int | None = None,
    sort_field: str | None = None,
    sort_order: str | None = None,
    page: int = 1,
    page_size: int = 20,
    fire_only: bool = False,
) -> tuple[list[dict], int]:
    """List lifecycle rows derived from order facts with backend filters and pagination."""
    order_ids, total = _scoped_lifecycle_order_ids(
        db,
        current_user,
        keyword,
        current_node,
        node_status,
        warning_status,
        material_status,
        exam_time_stage,
        appraisal_fee_status,
        exam_next_action,
        certificate_status,
        teacher_id,
        work_type_id,
        page,
        page_size,
        sort_field=sort_field,
        sort_order=sort_order,
        fire_only=fire_only,
    )
    if not order_ids:
        return [], total
    paged = _lifecycle_rows_for_order_ids(db, current_user, order_ids, work_type_id)
    user_ids = {user_id for item in paged for user_id in (item.get("teacherId"), item.get("ownerId")) if user_id is not None}
    user_map = _get_user_profile_map(db, user_ids)
    action_order_ids = {
        flag_name: _operation_scoped_order_ids_for_permission(
            db,
            current_user,
            order_ids,
            permission_code,
            LIFECYCLE_SCOPE_MODULE,
        )
        for flag_name, permission_code in FIRE_OPERATOR_ACTION_SCOPE_FLAGS.items()
    }
    for item in paged:
        item["teacherName"] = user_map.get(item.get("teacherId") or -1, {}).get("name")
        item["ownerName"] = user_map.get(item.get("ownerId") or -1, {}).get("name")
        for flag_name, scoped_order_ids in action_order_ids.items():
            item[flag_name] = item["orderId"] in scoped_order_ids
    return paged, total


def _material_review_status(
    template_fields: list[dict[str, Any]],
    submissions: list[StudentMaterialSubmission],
) -> str:
    """Return the review page status for one order's material package."""
    required_ids = {field["fieldId"] for field in template_fields if field.get("isRequired") and field.get("allowStudentFill", True)}
    filled_ids = {
        item.field_id
        for item in submissions
        if _has_submission_value(item.value_text, item.value_json, item.file_items)
    }
    if required_ids and not required_ids.issubset(filled_ids):
        return "WAIT_SUPPLEMENT"
    if not submissions:
        return "WAIT_SUPPLEMENT"
    if any(item.review_status == "REJECTED" for item in submissions):
        return "REJECTED"
    reviewable_ids = {field["fieldId"] for field in template_fields if field.get("needReview")}
    reviewable_submissions = [item for item in submissions if not reviewable_ids or item.field_id in reviewable_ids]
    if reviewable_submissions and all(item.review_status == "APPROVED" for item in reviewable_submissions):
        return "APPROVED"
    return "PENDING_REVIEW"


def _material_review_issue(submissions: list[StudentMaterialSubmission]) -> str | None:
    """Return a compact issue summary for one material package."""
    reasons = [item.issue_reason for item in submissions if item.issue_reason]
    if reasons:
        return "；".join(dict.fromkeys(reasons))
    missing = [item.field_name for item in submissions if item.review_status == "REJECTED"]
    if missing:
        return "、".join(missing)
    return None


def _material_review_stay_hours(submissions: list[StudentMaterialSubmission], order: COrder) -> int:
    """Return hours since the latest material activity for review sorting and display."""
    latest = _latest_datetime([item.submitted_at or item.updated_at or item.created_at for item in submissions])
    latest = latest or order.updated_at or order.created_at
    if latest is None:
        return 0
    now = datetime.now(UTC)
    if latest.tzinfo is None:
        latest = latest.replace(tzinfo=UTC)
    return max(int((now - latest).total_seconds() // 3600), 0)


def _material_review_item_summary(item: StudentMaterialSubmission) -> dict[str, Any]:
    """Serialize one material field summary for the review list."""
    has_value = _has_submission_value(item.value_text, item.value_json, item.file_items)
    file_count = len(item.file_items or [])
    return {
        "id": item.id,
        "fieldId": item.field_id,
        "fieldCode": item.field_code,
        "fieldName": item.field_name,
        "reviewStatus": item.review_status,
        "issueReason": item.issue_reason,
        "hasValue": has_value,
        "fileCount": file_count,
        "submittedAt": _serialize_timestamp(item.submitted_at),
    }


def _material_review_base_query(db: Session, current_user: UnifiedUser, work_type_id: int | None = None):
    """Return scoped order rows that can appear in material review."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student-material-review:menu")
    query = (
        db.query(COrder, Student, Certificate, WorkType, WorkMaterialTemplate)
        .join(Student, COrder.student_id == Student.id)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .join(
            WorkMaterialTemplate,
            (WorkMaterialTemplate.work_type_id == Certificate.work_type_id)
            & (WorkMaterialTemplate.is_deleted.is_(False))
            & (WorkMaterialTemplate.status == "ACTIVE"),
        )
        .filter(
            *_active_lifecycle_order_conditions(),
            Student.is_deleted.is_(False),
            *_standard_class_order_conditions(),
            (COrder.student_order_type.is_(None)) | (COrder.student_order_type != "APPRAISAL_FEE_PAYMENT"),
        )
    )
    if work_type_id:
        query = query.filter(Certificate.work_type_id == work_type_id)
    return _apply_order_scope(query, visible_user_ids)


def _load_material_review_rows(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    work_type_id: int | None = None,
    offset: int | None = None,
    limit: int | None = None,
) -> list[tuple[COrder, Student, Certificate | None, WorkType | None, WorkMaterialTemplate]]:
    """Load candidate material review order rows with SQL-side filters."""
    query = _material_review_keyword_query(_material_review_base_query(db, current_user, work_type_id), keyword)
    query = query.order_by(COrder.created_at.desc(), COrder.id.desc())
    if offset is not None:
        query = query.offset(offset)
    if limit is not None:
        query = query.limit(limit)
    return query.all()


def _count_material_review_candidates(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    work_type_id: int | None = None,
) -> int:
    """Count SQL-filtered material review candidates before computed status filters."""
    query = _material_review_keyword_query(_material_review_base_query(db, current_user, work_type_id), keyword)
    return int(query.with_entities(func.count(COrder.id)).scalar() or 0)


def _material_review_keyword_query(query, keyword: str | None):
    """Apply keyword filters shared by material review queries."""
    if not keyword:
        return query
    like = f"%{keyword.strip()}%"
    return query.filter(
        or_(
            Student.student_name.ilike(like),
            Student.phone.ilike(like),
            Student.id_card_no.ilike(like),
            Student.student_no.ilike(like),
            COrder.order_no.ilike(like),
            COrder.product_name.ilike(like),
            COrder.certificate_name.ilike(like),
        )
    )


def _material_review_aggregate_stats(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    work_type_id: int | None = None,
) -> dict[str, Any]:
    """Return exact material review stats with SQL aggregation instead of full-row loading."""
    base_query = _material_review_keyword_query(_material_review_base_query(db, current_user, work_type_id), keyword)
    base = (
        base_query.with_entities(
            COrder.id.label("order_id"),
            COrder.created_at.label("order_created_at"),
            COrder.updated_at.label("order_updated_at"),
            WorkMaterialTemplate.id.label("template_id"),
        )
        .subquery()
    )
    template_stats = (
        db.query(
            WorkMaterialTemplateField.template_id.label("template_id"),
            func.count(
                case(
                    (
                        and_(
                            WorkMaterialTemplateField.is_required.is_(True),
                            WorkMaterialTemplateField.allow_student_fill.is_(True),
                            StudentMaterialField.is_deleted.is_(False),
                        ),
                        WorkMaterialTemplateField.field_id,
                    )
                )
            ).label("required_count"),
            func.count(
                case(
                    (
                        and_(
                            WorkMaterialTemplateField.need_review.is_(True),
                            StudentMaterialField.is_deleted.is_(False),
                        ),
                        WorkMaterialTemplateField.field_id,
                    )
                )
            ).label("reviewable_count"),
        )
        .join(StudentMaterialField, WorkMaterialTemplateField.field_id == StudentMaterialField.id)
        .group_by(WorkMaterialTemplateField.template_id)
        .subquery()
    )
    has_value = or_(
        and_(StudentMaterialSubmission.value_text.isnot(None), StudentMaterialSubmission.value_text != ""),
        StudentMaterialSubmission.value_json.isnot(None),
        StudentMaterialSubmission.file_items.isnot(None),
    )
    submission_stats = (
        db.query(
            base.c.order_id.label("order_id"),
            func.count(StudentMaterialSubmission.id).label("submission_count"),
            func.count(case((StudentMaterialSubmission.review_status == "REJECTED", StudentMaterialSubmission.id))).label("rejected_count"),
            func.count(case((StudentMaterialSubmission.review_status == "APPROVED", StudentMaterialSubmission.id))).label("approved_count"),
            func.count(
                func.distinct(
                    case(
                        (
                            and_(
                                WorkMaterialTemplateField.is_required.is_(True),
                                WorkMaterialTemplateField.allow_student_fill.is_(True),
                                has_value,
                            ),
                            StudentMaterialSubmission.field_id,
                        )
                    )
                )
            ).label("required_filled_count"),
            func.count(case((WorkMaterialTemplateField.need_review.is_(True), StudentMaterialSubmission.id))).label("reviewable_submission_count"),
            func.count(
                case(
                    (
                        and_(WorkMaterialTemplateField.need_review.is_(True), StudentMaterialSubmission.review_status == "APPROVED"),
                        StudentMaterialSubmission.id,
                    )
                )
            ).label("approved_reviewable_count"),
            func.max(func.coalesce(StudentMaterialSubmission.submitted_at, StudentMaterialSubmission.updated_at, StudentMaterialSubmission.created_at)).label("latest_activity_at"),
        )
        .select_from(base)
        .outerjoin(StudentMaterialSubmission, StudentMaterialSubmission.order_id == base.c.order_id)
        .outerjoin(
            WorkMaterialTemplateField,
            and_(
                WorkMaterialTemplateField.template_id == base.c.template_id,
                WorkMaterialTemplateField.field_id == StudentMaterialSubmission.field_id,
            ),
        )
        .group_by(base.c.order_id)
        .subquery()
    )
    required_count = func.coalesce(template_stats.c.required_count, 0)
    reviewable_count = func.coalesce(template_stats.c.reviewable_count, 0)
    submission_count = func.coalesce(submission_stats.c.submission_count, 0)
    required_filled_count = func.coalesce(submission_stats.c.required_filled_count, 0)
    rejected_count = func.coalesce(submission_stats.c.rejected_count, 0)
    approved_count = func.coalesce(submission_stats.c.approved_count, 0)
    reviewable_submission_count = func.coalesce(submission_stats.c.reviewable_submission_count, 0)
    approved_reviewable_count = func.coalesce(submission_stats.c.approved_reviewable_count, 0)
    status_expr = case(
        (and_(required_count > 0, required_filled_count < required_count), "WAIT_SUPPLEMENT"),
        (submission_count == 0, "WAIT_SUPPLEMENT"),
        (rejected_count > 0, "REJECTED"),
        (
            or_(
                and_(reviewable_count > 0, reviewable_submission_count > 0, approved_reviewable_count == reviewable_submission_count),
                and_(reviewable_count == 0, submission_count > 0, approved_count == submission_count),
            ),
            "APPROVED",
        ),
        else_="PENDING_REVIEW",
    )
    latest_activity = func.coalesce(submission_stats.c.latest_activity_at, base.c.order_updated_at, base.c.order_created_at)
    timeout_before = datetime.now(UTC) - timedelta(hours=24)
    source = base.outerjoin(template_stats, template_stats.c.template_id == base.c.template_id).outerjoin(submission_stats, submission_stats.c.order_id == base.c.order_id)
    rows = db.query(status_expr.label("status"), func.count().label("count")).select_from(source).group_by(status_expr).all()
    timeout_count = (
        db.query(func.count())
        .select_from(source)
        .filter(status_expr.in_(["PENDING_REVIEW", "WAIT_SUPPLEMENT", "REJECTED"]), latest_activity <= timeout_before)
        .scalar()
        or 0
    )
    counts = {key: 0 for key in MATERIAL_REVIEW_STATUS_LABELS}
    for status, count in rows:
        counts[status] = int(count or 0)
    total = sum(counts.values())
    return {
        "total": total,
        "pendingReview": counts.get("PENDING_REVIEW", 0),
        "waitSupplement": counts.get("WAIT_SUPPLEMENT", 0),
        "approved": counts.get("APPROVED", 0),
        "rejected": counts.get("REJECTED", 0),
        "timeout": int(timeout_count),
    }


def _serialize_material_review_rows(
    db: Session,
    rows: list[tuple[COrder, Student, Certificate | None, WorkType | None, WorkMaterialTemplate]],
) -> list[dict[str, Any]]:
    """Serialize loaded material review rows without querying unrelated orders."""
    order_ids = [row[0].id for row in rows]
    template_ids = list({row[4].id for row in rows})
    template_field_map = _template_fields(db, template_ids)
    submissions_map: dict[int, list[StudentMaterialSubmission]] = {}
    if order_ids:
        submissions = (
            db.query(StudentMaterialSubmission)
            .filter(StudentMaterialSubmission.order_id.in_(order_ids))
            .order_by(StudentMaterialSubmission.order_id.asc(), StudentMaterialSubmission.created_at.desc(), StudentMaterialSubmission.id.desc())
            .all()
        )
        for submission in submissions:
            submissions_map.setdefault(submission.order_id, []).append(submission)
    user_ids = {row[0].teacher_id for row in rows if row[0].teacher_id}
    user_map = _get_user_profile_map(db, user_ids)
    items: list[dict[str, Any]] = []
    for order, student, certificate, work_type, template in rows:
        template_fields = template_field_map.get(template.id, [])
        submissions = submissions_map.get(order.id, [])
        status = _material_review_status(template_fields, submissions)
        stay_hours = _material_review_stay_hours(submissions, order)
        is_timeout = status in {"PENDING_REVIEW", "WAIT_SUPPLEMENT", "REJECTED"} and stay_hours >= 24
        items.append(
            {
                "id": order.id,
                "orderId": order.id,
                "orderNo": order.order_no,
                "studentId": student.id,
                "studentName": student.student_name,
                "phone": student.phone,
                "idCardNo": student.id_card_no,
                "productName": order.product_name,
                "certificateName": order.certificate_name or (certificate.certificate_name if certificate else None),
                "workTypeId": certificate.work_type_id if certificate else None,
                "workTypeName": work_type.name if work_type else None,
                "batchName": None,
                "reviewStatus": status,
                "reviewStatusName": MATERIAL_REVIEW_STATUS_LABELS.get(status, status),
                "issueReason": _material_review_issue(submissions),
                "stayHours": stay_hours,
                "warningStatus": "TIMEOUT" if is_timeout else "NORMAL",
                "teacherId": order.teacher_id,
                "teacherName": user_map.get(order.teacher_id or -1, {}).get("name"),
                "materialItems": [_material_review_item_summary(item) for item in submissions],
                "submittedAt": _serialize_timestamp(_latest_datetime([item.submitted_at for item in submissions])),
                "updatedAt": _serialize_timestamp(order.updated_at),
            }
        )
    return items


def _material_review_stats(items: list[dict[str, Any]], total: int | None = None) -> dict[str, Any]:
    """Build review status stats from already serialized rows."""
    counts = {key: 0 for key in MATERIAL_REVIEW_STATUS_LABELS}
    timeout_count = 0
    for item in items:
        counts[item["reviewStatus"]] = counts.get(item["reviewStatus"], 0) + 1
        if item["warningStatus"] == "TIMEOUT":
            timeout_count += 1
    return {
        "total": len(items) if total is None else total,
        "pendingReview": counts.get("PENDING_REVIEW", 0),
        "waitSupplement": counts.get("WAIT_SUPPLEMENT", 0),
        "approved": counts.get("APPROVED", 0),
        "rejected": counts.get("REJECTED", 0),
        "timeout": timeout_count,
    }


def list_material_reviews(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    work_type_id: int | None = None,
    review_status: str | None = None,
    warning_status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int, dict[str, Any]]:
    """List student material review packages grouped by order."""
    page = max(page, 1)
    page_size = max(min(page_size, 100), 1)
    offset = (page - 1) * page_size
    needs_computed_filter = bool(review_status or warning_status)
    stats = _material_review_aggregate_stats(db, current_user, keyword=keyword, work_type_id=work_type_id)
    if not needs_computed_filter:
        rows = _load_material_review_rows(db, current_user, keyword=keyword, work_type_id=work_type_id, offset=offset, limit=page_size)
        items = _serialize_material_review_rows(db, rows)
        return items, stats["total"], stats

    scan_limit = max(offset + page_size, 200)
    rows = _load_material_review_rows(db, current_user, keyword=keyword, work_type_id=work_type_id, offset=0, limit=min(scan_limit, 2000))
    items = _serialize_material_review_rows(db, rows)
    if review_status:
        items = [item for item in items if item["reviewStatus"] == review_status.strip().upper()]
    if warning_status == "TIMEOUT":
        items = [item for item in items if item["warningStatus"] == "TIMEOUT"]
    elif warning_status == "NORMAL":
        items = [item for item in items if item["warningStatus"] != "TIMEOUT"]
    if review_status:
        key_map = {"PENDING_REVIEW": "pendingReview", "WAIT_SUPPLEMENT": "waitSupplement", "APPROVED": "approved", "REJECTED": "rejected"}
        total = int(stats.get(key_map.get(review_status.strip().upper(), ""), len(items)))
    elif warning_status == "TIMEOUT":
        total = int(stats.get("timeout", len(items)))
    else:
        total = len(items)
    page_items = items[(page - 1) * page_size : page * page_size]
    return page_items, total, stats


def get_material_review_detail(db: Session, current_user: UnifiedUser, order_id: int) -> dict[str, Any]:
    """Return one material review package detail."""
    if not _material_review_base_query(db, current_user).filter(COrder.id == order_id).first():
        raise AppError("MATERIAL-REVIEW-NOT-FOUND", "资料审核记录不存在或无权查看", 404)
    return get_material_submissions(db, current_user, order_id)


def review_material_submissions(
    db: Session,
    current_user: UnifiedUser,
    order_id: int,
    payload: MaterialReviewRequest,
    operation_scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Review material submissions for one order."""
    _assert_order_operation_scope(
        db,
        current_user,
        order_id,
        operation_scope,
        "MATERIAL-REVIEW-FORBIDDEN",
        "当前数据不在资料审核权限范围内",
    )
    order, student, _certificate, _work_type = _order_context_or_404(db, order_id)
    submissions = {item.field_id: item for item in _material_submissions(db, order.id)}
    if not submissions:
        raise AppError("MATERIAL-REVIEW-SUBMISSION-EMPTY", "该订单暂无可审核资料", 400)
    now = datetime.now(UTC)
    changed: list[dict[str, Any]] = []
    rejected_fields: list[dict[str, Any]] = []
    for review_item in payload.items:
        status = review_item.review_status.strip().upper()
        if status not in MATERIAL_REVIEW_STATUSES:
            raise AppError("MATERIAL-REVIEW-STATUS-INVALID", "资料审核状态不正确", 400)
        if status == "REJECTED" and not _normalize_text(review_item.issue_reason):
            raise AppError("MATERIAL-REVIEW-REASON-REQUIRED", "退回资料时必须填写问题说明", 400)
        submission = submissions.get(review_item.field_id)
        if submission is None:
            raise AppError("MATERIAL-REVIEW-FIELD-NOT-FOUND", "审核字段不存在", 404)
        before = {"fieldId": submission.field_id, "reviewStatus": submission.review_status, "issueReason": submission.issue_reason}
        submission.review_status = status
        submission.issue_reason = _normalize_text(review_item.issue_reason) if status == "REJECTED" else None
        submission.reviewed_by = current_user.id
        submission.reviewed_at = now
        submission.updated_by = current_user.id
        submission.remark = payload.remark
        changed.append({"before": before, "after": {"fieldId": submission.field_id, "reviewStatus": status, "issueReason": submission.issue_reason}})
        _add_material_flow_record(
            db,
            order_id=order.id,
            student_id=student.id,
            field_id=submission.field_id,
            field_code=submission.field_code,
            field_name=submission.field_name,
            action_type=status,
            from_status=before["reviewStatus"],
            to_status=status,
            operator_type="ADMIN",
            operator_id=current_user.id,
            operator_name=current_user.real_name or current_user.username,
            issue_reason=submission.issue_reason,
            payload={"fieldId": submission.field_id, "fieldName": submission.field_name},
            remark=payload.remark,
        )
        if status == "REJECTED":
            rejected_fields.append(
                {
                    "fieldId": submission.field_id,
                    "fieldName": submission.field_name,
                    "issueReason": submission.issue_reason,
                }
            )
    if rejected_fields:
        issue_summary = "；".join(
            f"{item['fieldName']}：{item['issueReason'] or '请补充或修正'}"
            for item in rejected_fields[:5]
        )
        if len(rejected_fields) > 5:
            issue_summary = f"{issue_summary}；等 {len(rejected_fields)} 项资料"
        create_student_todo_from_business(
            db,
            student_id=student.id,
            order_id=order.id,
            task_type="MATERIAL_REJECTED",
            title="报名资料需补充",
            content=f"你的报名资料审核未通过，请按问题说明补充后重新提交。{issue_summary}",
            source_module="education_lifecycle",
            source_biz_type=STUDENT_MATERIAL_TODO_BIZ_TYPE,
            source_biz_id=order.id,
            action_type="OPEN_MATERIAL_FORM",
            action_url="/pages/MaterialCollection/index",
            priority="HIGH",
            payload={"orderId": order.id, "orderNo": order.order_no, "rejectedFields": rejected_fields},
            remark=payload.remark,
        )
    db.commit()
    set_audit_target("student_material_submission", order.id, f"订单{order.order_no}资料审核")
    set_audit_content(f"审核学员【{student.student_name}】订单【{order.order_no}】报名资料")
    set_audit_diff({"orderId": order.id, "changed": changed, "remark": payload.remark})
    return get_material_review_detail(db, current_user, order.id)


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
    query = (
        db.query(COrder)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .filter(
            COrder.student_id == student_id,
            *_active_lifecycle_order_conditions(),
            *_standard_class_order_conditions(),
        )
    )
    if order_id:
        query = query.filter(COrder.id == order_id)
    item = query.order_by(COrder.created_at.desc(), COrder.id.desc()).first()
    if item is None:
        raise AppError("STUDENT-ORDER-NOT-FOUND", "该学员暂无可填写资料的报名订单", 404)
    return item


def _normalize_match_text(value: object | None) -> str:
    """Normalize one import text cell for matching."""
    if value is None:
        return ""
    return re.sub(r"\s+", "", str(value)).strip().lower()


def _clean_import_row(row: dict[str, Any]) -> dict[str, Any]:
    """Return one import row without placeholder columns or blank values."""
    cleaned: dict[str, Any] = {}
    for key, value in row.items():
        normalized_key = str(key).strip()
        if not normalized_key or (normalized_key.startswith("__EMPTY") and normalized_key != "__rowNo"):
            continue
        if isinstance(value, str):
            normalized_value: Any = value.strip()
        else:
            normalized_value = value
        if normalized_value is None or normalized_value == "":
            continue
        cleaned[normalized_key] = normalized_value
    return cleaned


def _latest_pre_registration_arrangements(
    db: Session,
    order_ids: list[int],
) -> dict[int, EducationExamArrangement]:
    """Return the latest pre-registration exam arrangement for each order."""
    if not order_ids:
        return {}
    rows = (
        db.query(EducationExamArrangement)
        .filter(
            EducationExamArrangement.order_id.in_(order_ids),
            EducationExamArrangement.pre_registration_no.is_not(None),
        )
        .order_by(
            EducationExamArrangement.order_id.asc(),
            EducationExamArrangement.round_no.desc(),
            EducationExamArrangement.payment_no.desc(),
            EducationExamArrangement.attempt_no.desc(),
            EducationExamArrangement.updated_at.desc().nullslast(),
            EducationExamArrangement.id.desc(),
        )
        .all()
    )
    latest: dict[int, EducationExamArrangement] = {}
    for row in rows:
        if row.order_id is not None and row.order_id not in latest:
            latest[row.order_id] = row
    return latest


def _exam_time_import_candidate_rows(
    db: Session,
    current_user: UnifiedUser,
    id_card_nos: set[str],
    operation_scope: dict[str, Any] | None = None,
) -> list[tuple[COrder, str | None, str | None, str | None]]:
    """Return scoped lifecycle orders matching the imported identity-card numbers."""
    if not id_card_nos:
        return []
    if operation_scope is None:
        _, visible_user_ids = _get_scope_user_ids(db, current_user, LIFECYCLE_SCOPE_MODULE)
    else:
        visible_user_ids = _scope_visible_user_ids(db, current_user, operation_scope)
    query = (
        db.query(COrder, Student.id_card_no, WorkDirection.name, WorkLevel.name)
        .join(Student, COrder.student_id == Student.id)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .join(Certificate, COrder.certificate_id == Certificate.id)
        .join(WorkDirection, Certificate.work_direction_id == WorkDirection.id)
        .join(WorkLevel, Certificate.work_level_id == WorkLevel.id)
        .filter(
            *_active_lifecycle_order_conditions(),
            Student.is_deleted.is_(False),
            *_standard_class_order_conditions(),
            or_(COrder.student_order_type.is_(None), COrder.student_order_type != "APPRAISAL_FEE_PAYMENT"),
            func.lower(func.regexp_replace(Student.id_card_no, r"\s+", "", "g")).in_(sorted(id_card_nos)),
        )
    )
    work_type_ids = _fire_work_type_ids(db)
    if work_type_ids:
        query = query.filter(Certificate.work_type_id.in_(work_type_ids))
    return _apply_order_scope(
        query,
        visible_user_ids,
        operation_scope.get("relatedUserFields") if operation_scope else None,
        operation_scope.get("defaultUserField") if operation_scope else None,
    ).all()


def import_exam_time_shortlist(
    db: Session,
    current_user: UnifiedUser,
    items: list[dict[str, Any]],
    operation_scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Import shortlisted students and mark their latest exam arrangement as shortlisted."""
    cleaned_items = [_clean_import_row(item) for item in items]
    cleaned_items = [item for item in cleaned_items if item]
    if not cleaned_items:
        return {"matchedCount": 0, "unmatchedCount": 0, "matchedOrderIds": [], "unmatchedRows": [], "resultRows": []}
    imported_id_card_nos = {
        _normalize_match_text(item.get("idCardNo") or item.get("身份证号") or item.get("身份证"))
        for item in cleaned_items
    }
    rows = _exam_time_import_candidate_rows(
        db,
        current_user,
        {item for item in imported_id_card_nos if item},
        operation_scope=operation_scope,
    )
    identity_index: dict[tuple[str, str, str], COrder] = {}
    for order, student_id_card_no, direction_name, level_name in rows:
        id_card = _normalize_match_text(student_id_card_no)
        direction = _normalize_match_text(direction_name)
        level = _normalize_match_text(level_name)
        if direction and level:
            identity_index.setdefault((id_card, direction, level), order)

    matched_order_ids: list[int] = []
    unmatched_rows: list[dict[str, Any]] = []
    result_rows: list[dict[str, Any]] = []
    matched_pairs: list[tuple[int, dict[str, Any], COrder]] = []

    for default_row_no, import_row in enumerate(cleaned_items, start=2):
        row_no = import_row.get("__rowNo") or default_row_no
        raw_row = {key: value for key, value in import_row.items() if key != "__rowNo"}
        id_card = _normalize_match_text(raw_row.get("idCardNo") or raw_row.get("身份证号") or raw_row.get("身份证"))
        direction = _normalize_match_text(raw_row.get("workDirection") or raw_row.get("职业方向"))
        level = _normalize_match_text(raw_row.get("workLevel") or raw_row.get("鉴定级别"))
        display_row = {
            "rowNo": row_no,
            "idCardNo": raw_row.get("idCardNo") or raw_row.get("身份证号") or raw_row.get("身份证"),
            "workDirection": raw_row.get("workDirection") or raw_row.get("职业方向"),
            "workLevel": raw_row.get("workLevel") or raw_row.get("鉴定级别"),
        }
        missing_fields = [
            field_name
            for field_name, value in (("身份证号", id_card), ("职业方向", direction), ("鉴定级别", level))
            if not value
        ]
        if missing_fields:
            reason = f"缺少必填字段：{'、'.join(missing_fields)}"
            unmatched_rows.append({**raw_row, "未匹配原因": reason})
            result_rows.append({**display_row, "status": "FAILED", "reason": reason})
            continue
        matched = identity_index.get((id_card, direction, level))
        if matched is None:
            reason = "未找到身份证号、职业方向、鉴定级别对应的报名订单"
            unmatched_rows.append({**raw_row, "未匹配原因": reason})
            result_rows.append({**display_row, "status": "FAILED", "reason": reason})
            continue
        matched_pairs.append((row_no, raw_row, matched))

    arrangement_map = _latest_pre_registration_arrangements(db, [order.id for _row_no, _raw_row, order in matched_pairs])
    for row_no, raw_row, matched in matched_pairs:
        display_row = {
            "rowNo": row_no,
            "idCardNo": raw_row.get("idCardNo") or raw_row.get("身份证号") or raw_row.get("身份证"),
            "workDirection": raw_row.get("workDirection") or raw_row.get("职业方向"),
            "workLevel": raw_row.get("workLevel") or raw_row.get("鉴定级别"),
        }
        arrangement = arrangement_map.get(matched.id)
        if arrangement is None:
            reason = "系统内未找到当前预报名考试记录"
            unmatched_rows.append({**raw_row, "未匹配原因": reason})
            result_rows.append({**display_row, "status": "FAILED", "reason": reason})
            continue
        arrangement.is_shortlisted = True
        arrangement.shortlisted_at = datetime.now(UTC)
        arrangement.updated_by = current_user.id
        matched.enrollment_status = "APPROVED" if matched.enrollment_status != "APPROVED" else matched.enrollment_status
        matched.updated_by = current_user.id
        matched.updated_at = datetime.now(UTC)
        matched_order_ids.append(matched.id)
        result_rows.append({**display_row, "status": "SUCCESS", "reason": "导入成功", "orderId": matched.id})

    db.commit()
    set_audit_target("education_exam_shortlist_import", 0, "鉴定站入围名单导入")
    set_audit_content(f"导入鉴定站入围名单，匹配 {len(matched_order_ids)} 人")
    set_audit_diff({"matchedOrderIds": matched_order_ids, "unmatchedCount": len(unmatched_rows)})
    return {
        "matchedCount": len(matched_order_ids),
        "unmatchedCount": len(unmatched_rows),
        "matchedOrderIds": matched_order_ids,
        "unmatchedRows": unmatched_rows,
        "resultRows": sorted(result_rows, key=lambda item: item["rowNo"]),
    }


def advance_lifecycle(
    db: Session,
    current_user: UnifiedUser,
    order_id: int,
    payload: LifecycleAdvanceRequest,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Create an auditable manual lifecycle transition hint for one order."""
    _assert_order_operation_scope(
        db,
        current_user,
        order_id,
        operation_scope,
        "LIFECYCLE-ADVANCE-FORBIDDEN",
        "当前数据不在生命周期推进权限范围内",
    )
    to_node = payload.to_node.strip().upper()
    if to_node not in ALL_LIFECYCLE_NODES:
        raise AppError("LIFECYCLE-NODE-INVALID", "生命周期节点不正确", 400)
    order, student, certificate, work_type = _order_context_or_404(db, order_id)
    if to_node in {"MATERIAL_REGISTRATION", "SIMPLE_MATERIAL_REGISTRATION"}:
        arrangements = _arrangements_for_orders(db, [order.id]).get(order.id, [])
        scores = _score_subjects_for_orders(db, [order.id]).get(order.id, [])
        round_no, payment_no, attempt_no = _next_arrangement_numbers_for_action(arrangements, scores, order.exam_next_action)
        makeup_type = "RETAKE" if _flow_type_for_work_type(work_type) == SIMPLE_EXAM_FLOW_TYPE and scores else _normalized_makeup_type(round_no, attempt_no, order.exam_next_action)
        if makeup_type == "RETAKE":
            existing_keys = {
                (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1)
                for item in arrangements
            } | {
                (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1)
                for item in scores
            }
            round_no, payment_no, attempt_no = _normalize_score_batch_numbers(existing_keys, round_no, payment_no, attempt_no, makeup_type, force_new_paid_batch=True)
        arrangement = EducationExamArrangement(
            order_id=order.id,
            student_id=student.id,
            round_no=round_no,
            payment_no=payment_no,
            attempt_no=attempt_no,
            makeup_type=makeup_type,
            registration_status="SUBMITTED",
            created_by=current_user.id,
            updated_by=current_user.id,
            remark=payload.reason,
        )
        db.add(arrangement)
        order.enrollment_status = "REVIEWING"
        order.exam_status = "WAIT_EXAM"
        order.exam_next_action = "WAIT_RESULT"
        order.updated_by = current_user.id
        order.updated_at = datetime.now(UTC)
        db.commit()
        db.refresh(arrangement)
        set_audit_target("education_exam_arrangement", arrangement.id, student.student_name)
        action_name = "重新报名考试" if makeup_type == "RETAKE" else "安排考试报名"
        work_type_name = work_type.name if work_type else "未知工种"
        set_audit_content(f"{action_name}：学员【{student.student_name}】工种【{work_type_name}】第{round_no}轮第{attempt_no}次考试，并标记报名已提交审核")
        set_audit_diff({"orderId": order.id, "workTypeId": certificate.work_type_id if certificate else None, "roundNo": round_no, "paymentNo": payment_no, "attemptNo": attempt_no, "makeupType": makeup_type, "registrationStatus": "SUBMITTED"})
        return {"id": order.id, "currentNode": to_node, "currentNodeName": ALL_LIFECYCLE_NODES[to_node], "arrangementId": arrangement.id}
    set_audit_target("education_lifecycle_order", order.id, order.order_no)
    set_audit_content(f"登记学员【{student.student_name}】订单【{order.order_no}】生命周期操作【{ALL_LIFECYCLE_NODES[to_node]}】")
    set_audit_diff({"orderId": order.id, "toNode": to_node, "reason": payload.reason})
    return {"id": order.id, "currentNode": to_node, "currentNodeName": ALL_LIFECYCLE_NODES[to_node]}


def _next_arrangement_numbers(arrangements: list[EducationExamArrangement], scores: list[EducationExamScore]) -> tuple[int, int, int]:
    """Return default batch/payment/attempt numbers for a new exam arrangement."""
    keys = [
        (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1, bool(item.pre_registration_no))
        for item in arrangements
    ]
    score_keys = [
        (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1, True)
        for item in scores
    ]
    if not keys and not score_keys:
        return 1, 1, 1
    latest_round, latest_payment, latest_attempt, _has_fact = max(keys + score_keys)
    latest_arrangement = _latest_arrangement_row(arrangements)
    if latest_arrangement is not None and not _has_scores_for_arrangement_attempt(arrangements, scores):
        return latest_arrangement.round_no or 1, latest_arrangement.payment_no or 1, latest_arrangement.attempt_no or 1
    return latest_round, latest_payment, latest_attempt + 1


def _next_arrangement_numbers_for_action(
    arrangements: list[EducationExamArrangement],
    scores: list[EducationExamScore],
    exam_next_action: str | None,
) -> tuple[int, int, int]:
    """Return next arrangement numbers, treating reapply as a new paid exam batch."""
    round_no, payment_no, attempt_no = _next_arrangement_numbers(arrangements, scores)
    latest_arrangement = _latest_arrangement_row(arrangements)
    if latest_arrangement is not None and not _has_scores_for_arrangement_attempt(arrangements, scores):
        return round_no, payment_no, attempt_no
    if (exam_next_action or "").strip().upper() != "REAPPLY":
        return round_no, payment_no, attempt_no
    keys = [
        (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1)
        for item in arrangements
    ] + [
        (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1)
        for item in scores
    ]
    latest_round = max((key[0] for key in keys), default=0)
    return latest_round + 1, latest_round + 1, 1


def _normalize_score_batch_numbers(
    existing_keys: set[tuple[int, int, int]],
    round_no: int,
    payment_no: int,
    attempt_no: int,
    makeup_type: str,
    force_new_paid_batch: bool = False,
) -> tuple[int, int, int]:
    """Normalize score batch numbers so reapply retakes become a new paid exam batch."""
    if not force_new_paid_batch and makeup_type != "RETAKE":
        return round_no, payment_no, attempt_no
    previous_rounds = [key[0] for key in existing_keys if key != (round_no, payment_no, attempt_no)]
    max_previous_round = max(previous_rounds, default=0)
    if round_no > max_previous_round and payment_no > max_previous_round and attempt_no == 1:
        return round_no, payment_no, attempt_no
    next_round_no = max_previous_round + 1
    return next_round_no, next_round_no, 1


def register_pre_registration(
    db: Session,
    current_user: UnifiedUser,
    order_id: int,
    payload: PreRegistrationRequest,
    operation_scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Register a pre-registration number and create the current exam attempt arrangement."""
    _assert_order_operation_scope(
        db,
        current_user,
        order_id,
        operation_scope,
        "LIFECYCLE-PRE-REGISTRATION-FORBIDDEN",
        "当前数据不在登记预报名编号权限范围内",
    )
    order, student, _certificate, _work_type = _order_context_or_404(db, order_id)
    arrangements = _arrangements_for_orders(db, [order.id]).get(order.id, [])
    scores = _score_subjects_for_orders(db, [order.id]).get(order.id, [])
    default_round_no, default_payment_no, default_attempt_no = _next_arrangement_numbers_for_action(arrangements, scores, order.exam_next_action)
    round_no = payload.round_no or default_round_no
    payment_no = payload.payment_no or payload.round_no or default_payment_no
    attempt_no = payload.attempt_no or default_attempt_no
    existing = (
        db.query(EducationExamArrangement)
        .filter(
            EducationExamArrangement.order_id == order.id,
            EducationExamArrangement.round_no == round_no,
            EducationExamArrangement.payment_no == payment_no,
            EducationExamArrangement.attempt_no == attempt_no,
        )
        .order_by(EducationExamArrangement.updated_at.desc().nullslast(), EducationExamArrangement.id.desc())
        .first()
    )
    if existing is None:
        existing = EducationExamArrangement(
            order_id=order.id,
            student_id=student.id,
            round_no=round_no,
            payment_no=payment_no,
            attempt_no=attempt_no,
            makeup_type=_normalized_makeup_type(round_no, attempt_no, order.exam_next_action),
            created_by=current_user.id,
        )
        db.add(existing)
    existing.student_id = student.id
    existing.pre_registration_no = payload.pre_registration_no.strip()
    existing.registration_status = "APPROVED"
    existing.is_shortlisted = False
    existing.shortlisted_at = None
    existing.updated_by = current_user.id
    existing.remark = payload.remark
    order.enrollment_status = "APPROVED"
    order.updated_by = current_user.id
    order.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(existing)
    set_audit_target("education_exam_arrangement", existing.id, student.student_name)
    set_audit_content(f"登记学员【{student.student_name}】第{round_no}批次预报名编号【{existing.pre_registration_no}】")
    set_audit_diff({"orderId": order.id, "roundNo": round_no, "paymentNo": payment_no, "attemptNo": attempt_no, "preRegistrationNo": existing.pre_registration_no})
    return {
        "id": existing.id,
        "orderId": order.id,
        "studentId": student.id,
        "roundNo": existing.round_no,
        "paymentNo": existing.payment_no,
        "attemptNo": existing.attempt_no,
        "preRegistrationNo": existing.pre_registration_no,
        "isShortlisted": existing.is_shortlisted,
        "shortlistedAt": _serialize_timestamp(existing.shortlisted_at),
    }


def save_certificate_receive_info(
    db: Session,
    current_user: UnifiedUser,
    order_id: int,
    payload: CertificateReceiveRequest,
    operation_scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Save certificate receive information for one passed student order."""
    _assert_order_operation_scope(
        db,
        current_user,
        order_id,
        operation_scope,
        "LIFECYCLE-CERTIFICATE-RECEIVE-FORBIDDEN",
        "当前数据不在领证登记权限范围内",
    )
    order, student, _certificate, _work_type = _order_context_or_404(db, order_id)
    receiver_type = payload.receiver_type.strip().upper()
    if receiver_type not in CERTIFICATE_RECEIVER_TYPE_LABELS:
        raise AppError("CERTIFICATE-RECEIVER-TYPE-INVALID", "领取人类型不正确", 400)
    if receiver_type == "DELEGATE" and not payload.receive_file:
        raise AppError("CERTIFICATE-RECEIVE-FILE-REQUIRED", "委托领取需要上传委托文件", 400)
    if order.exam_status != "PASSED":
        raise AppError("CERTIFICATE-RECEIVE-EXAM-NOT-PASSED", "只有考试通过学员可以登记领证", 400)
    before = {
        "certificateStatus": order.certificate_status,
        "certificateReceiverType": order.certificate_receiver_type,
        "certificateReceivedAt": order.certificate_received_at,
        "certificateNumber": order.certificate_number,
        "certificateReceiveFile": order.certificate_receive_file,
    }
    order.certificate_status = "CERTIFICATE_RECEIVED"
    order.certificate_receiver_type = receiver_type
    order.certificate_received_at = payload.received_at.strip()
    order.certificate_number = _normalize_text(payload.certificate_number)
    order.certificate_receive_file = payload.receive_file or []
    order.updated_by = current_user.id
    order.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(order)
    after = {
        "certificateStatus": order.certificate_status,
        "certificateReceiverType": order.certificate_receiver_type,
        "certificateReceivedAt": order.certificate_received_at,
        "certificateNumber": order.certificate_number,
        "certificateReceiveFile": order.certificate_receive_file,
    }
    set_audit_target("education_certificate_receive", order.id, student.student_name)
    set_audit_content(f"登记学员【{student.student_name}】订单【{order.order_no}】领证信息")
    set_audit_diff({"before": before, "after": after})
    return {
        "id": order.id,
        "orderId": order.id,
        "studentId": student.id,
        "certificateStatus": _certificate_status_group(order.certificate_status),
        "certificateStatusName": CERTIFICATE_STATUS_LABELS[_certificate_status_group(order.certificate_status)],
        "certificateReceiverType": order.certificate_receiver_type,
        "certificateReceiverTypeName": CERTIFICATE_RECEIVER_TYPE_LABELS.get(order.certificate_receiver_type, order.certificate_receiver_type),
        "certificateReceivedAt": order.certificate_received_at,
        "certificateNumber": order.certificate_number,
        "certificateReceiveFile": order.certificate_receive_file or [],
    }


def create_sync_task(
    db: Session,
    current_user: UnifiedUser,
    order_id: int,
    task_type: str,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Create and immediately run an order-based station sync task."""
    _assert_order_operation_scope(
        db,
        current_user,
        order_id,
        operation_scope,
        "LIFECYCLE-SYNC-FORBIDDEN",
        "当前数据不在鉴定站同步权限范围内",
    )
    normalized_type = task_type.strip().upper()
    if normalized_type not in SYNC_TASK_LABELS:
        raise AppError("SYNC-TASK-TYPE-INVALID", "同步任务类型不正确", 400)
    if normalized_type not in DIRECT_STATION_SYNC_TYPES:
        raise AppError("SYNC-TASK-TYPE-INVALID", "当前同步类型不支持直接执行", 400)
    order, student, _certificate, _work_type = _order_context_or_404(db, order_id)
    task = EducationSyncTask(
        order_id=order.id,
        student_id=student.id,
        task_type=normalized_type,
        task_status="PENDING",
        request_payload={"orderId": order.id, "studentId": student.id, "taskType": normalized_type},
        created_by=current_user.id,
        updated_by=current_user.id,
        remark="已创建同步任务，准备调用鉴定站同步 worker",
    )
    db.add(task)
    db.flush()
    try:
        result = _run_station_sync_task(db, current_user, task, order, student, normalized_type)
    except AppError as exc:
        _mark_sync_task_failed(task, current_user.id, exc.code, exc.message, exc.details)
        db.commit()
        set_audit_target("education_sync_task", task.id, SYNC_TASK_LABELS[normalized_type])
        set_audit_content(f"同步学员【{student.student_name}】鉴定站信息失败：{exc.message}")
        set_audit_diff({"taskId": task.id, "orderId": order.id, "taskType": normalized_type, "errorCode": exc.code})
        raise
    except Exception as exc:
        _mark_sync_task_failed(task, current_user.id, "STATION-SYNC-UNKNOWN", str(exc), None)
        db.commit()
        set_audit_target("education_sync_task", task.id, SYNC_TASK_LABELS[normalized_type])
        set_audit_content(f"同步学员【{student.student_name}】鉴定站信息失败：{exc}")
        set_audit_diff({"taskId": task.id, "orderId": order.id, "taskType": normalized_type})
        raise AppError("STATION-SYNC-UNKNOWN", f"鉴定站同步失败：{exc}", 502) from exc
    task.task_status = "SUCCESS"
    task.finished_at = datetime.now(UTC)
    task.response_summary = result
    task.remark = result.get("message") or "鉴定站同步完成"
    task.updated_by = current_user.id
    db.commit()
    db.refresh(task)
    set_audit_target("education_sync_task", task.id, SYNC_TASK_LABELS[normalized_type])
    set_audit_content(f"同步学员【{student.student_name}】鉴定站信息：{SYNC_TASK_LABELS[normalized_type]}")
    set_audit_diff({"taskId": task.id, "orderId": order.id, "taskType": normalized_type, "result": result})
    return _serialize_sync_task_result(task)


def _serialize_sync_task_result(task: EducationSyncTask) -> dict[str, Any]:
    """Serialize one education sync task result."""
    return {
        "id": task.id,
        "orderId": task.order_id,
        "studentId": task.student_id,
        "taskType": task.task_type,
        "taskTypeName": SYNC_TASK_LABELS.get(task.task_type, task.task_type),
        "taskStatus": task.task_status,
        "errorType": task.error_type,
        "errorMessage": task.error_message,
        "requestPayload": task.request_payload or {},
        "remark": task.remark,
        "responseSummary": task.response_summary or {},
        "createdAt": _serialize_timestamp(task.created_at),
        "startedAt": _serialize_timestamp(task.started_at),
        "finishedAt": _serialize_timestamp(task.finished_at),
    }


def list_sync_tasks(db: Session, current_user: UnifiedUser, order_id: int, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    """List station sync task history for one lifecycle order."""
    order, _student, _certificate, _work_type = _order_context_or_404(db, order_id)
    _, visible_user_ids = _get_scope_user_ids(db, current_user, LIFECYCLE_SCOPE_MODULE)
    scoped = _apply_order_scope(
        db.query(COrder, Student)
        .join(Student, COrder.student_id == Student.id)
        .filter(COrder.id == order.id, COrder.is_deleted.is_(False), Student.is_deleted.is_(False)),
        visible_user_ids,
    ).first()
    if scoped is None:
        raise AppError("ORDER-NOT-FOUND", "报名订单不存在或无权查看", 404)
    query = db.query(EducationSyncTask).filter(EducationSyncTask.order_id == order.id)
    total = query.count()
    items = (
        query.order_by(EducationSyncTask.created_at.desc().nullslast(), EducationSyncTask.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [_serialize_sync_task_result(item) for item in items],
        "page": page,
        "pageSize": page_size,
        "total": total,
    }


def _mark_sync_task_failed(
    task: EducationSyncTask,
    operator_id: int,
    error_type: str,
    error_message: str,
    details: dict[str, Any] | None,
) -> None:
    """Mark one station sync task as failed."""
    now = datetime.now(UTC)
    task.task_status = "FAILED"
    task.error_type = error_type
    task.error_message = error_message[:1000]
    task.response_summary = {"success": False, "errorType": error_type, "message": error_message, "details": details or {}}
    task.finished_at = now
    task.updated_by = operator_id
    task.remark = error_message[:500]


def _run_station_sync_task(
    db: Session,
    current_user: UnifiedUser,
    task: EducationSyncTask,
    order: COrder,
    student: Student,
    task_type: str,
) -> dict[str, Any]:
    """Call in-process station sync service and apply its response to local lifecycle records."""
    if not student.id_card_no:
        raise AppError("STATION-SYNC-ID-CARD-MISSING", "学员身份证号为空，无法同步鉴定站信息", 400)
    password = _station_password_for_student()
    task.started_at = datetime.now(UTC)
    task.task_status = "RUNNING"
    task.request_payload = {
        **(task.request_payload or {}),
        "idCardNoMasked": _mask_id_card(student.id_card_no),
        "worker": "python-in-process",
    }
    db.flush()

    service = get_station_sync_service()
    if task_type == "SCORE_SYNC":
        payload = _run_station_sync_async(service.get_exam_score(id_card=student.id_card_no, password=password))
        return _apply_station_score_payload(db, current_user, order, student, task, payload)
    payload = _run_station_sync_async(
        service.get_exam_time(
            id_card=student.id_card_no,
            password=password,
            is_single_pass=False,
        )
    )
    return _apply_station_time_payload(db, current_user, order, student, task, task_type, payload)


def _run_station_sync_async(coro) -> dict[str, Any]:
    """Run one async station sync coroutine from sync service code."""
    return run_station_sync_coroutine(coro)


def run_station_sync_tasks_concurrently(
    db: Session,
    current_user: UnifiedUser,
    targets: list[dict[str, Any]],
    task_type: str,
    *,
    concurrency: int = 1,
) -> list[dict[str, Any]]:
    """Run station sync payload fetches concurrently and apply results sequentially."""
    normalized_type = task_type.strip().upper()
    if normalized_type not in DIRECT_STATION_SYNC_TYPES:
        raise AppError("SYNC-TASK-TYPE-INVALID", "当前同步类型不支持直接执行", 400)
    service = get_station_sync_service()
    password = _station_password_for_student()
    prepared: list[tuple[EducationSyncTask, COrder, Student]] = []
    coros = []
    for target in targets:
        order_id = int(target["orderId"])
        order, student, _certificate, _work_type = _order_context_or_404(db, order_id)
        task = EducationSyncTask(
            order_id=order.id,
            student_id=student.id,
            task_type=normalized_type,
            task_status="RUNNING",
            started_at=datetime.now(UTC),
            request_payload={
                "orderId": order.id,
                "studentId": student.id,
                "taskType": normalized_type,
                "idCardNoMasked": _mask_id_card(student.id_card_no),
                "worker": "python-in-process-concurrent",
                "concurrency": max(1, int(concurrency or 1)),
            },
            created_by=current_user.id,
            updated_by=current_user.id,
            remark="已创建同步任务，正在并发调用鉴定站同步 worker",
        )
        db.add(task)
        db.flush()
        prepared.append((task, order, student))
        if not student.id_card_no:
            coros.append(_raise_station_sync_error("STATION-SYNC-ID-CARD-MISSING", "学员身份证号为空，无法同步鉴定站信息", 400))
        elif normalized_type == "SCORE_SYNC":
            coros.append(service.get_exam_score(id_card=student.id_card_no, password=password))
        else:
            coros.append(service.get_exam_time(id_card=student.id_card_no, password=password, is_single_pass=False))
    db.commit()

    payload_results = run_station_sync_coroutines(coros, concurrency=max(1, int(concurrency or 1)))
    results: list[dict[str, Any]] = []
    for (task, order, student), payload_result in zip(prepared, payload_results, strict=False):
        try:
            task = db.merge(task)
            order = db.merge(order)
            student = db.merge(student)
            if isinstance(payload_result, BaseException):
                if isinstance(payload_result, AppError):
                    raise payload_result
                raise AppError("STATION-SYNC-UNKNOWN", f"鉴定站同步失败：{payload_result}", 502) from payload_result
            if normalized_type == "SCORE_SYNC":
                result = _apply_station_score_payload(db, current_user, order, student, task, payload_result)
            else:
                result = _apply_station_time_payload(db, current_user, order, student, task, normalized_type, payload_result)
            task.task_status = "SUCCESS"
            task.finished_at = datetime.now(UTC)
            task.response_summary = result
            task.remark = result.get("message") or "鉴定站同步完成"
            task.updated_by = current_user.id
            db.commit()
            results.append({"orderId": order.id, "status": "SUCCESS", "taskId": task.id, "message": task.remark})
        except AppError as exc:
            _mark_sync_task_failed(task, current_user.id, exc.code, exc.message, exc.details)
            db.commit()
            results.append({"orderId": order.id, "status": "FAILED", "taskId": task.id, "message": exc.message, "errorCode": exc.code})
        except Exception as exc:
            _mark_sync_task_failed(task, current_user.id, "STATION-SYNC-UNKNOWN", str(exc), None)
            db.commit()
            results.append({"orderId": order.id, "status": "FAILED", "taskId": task.id, "message": str(exc), "errorCode": "STATION-SYNC-UNKNOWN"})
    return results


async def _raise_station_sync_error(code: str, message: str, status_code: int) -> dict[str, Any]:
    """Raise an AppError from a coroutine slot used by concurrent sync."""
    raise AppError(code, message, status_code)


def _station_password_for_student() -> str:
    """Return station password used for current direct sync."""
    return get_settings().station_sync_default_password


def _mask_id_card(value: str | None) -> str | None:
    """Mask one ID card number for logs."""
    if not value:
        return None
    text_value = value.strip()
    if len(text_value) <= 8:
        return "***"
    return f"{text_value[:4]}**********{text_value[-4:]}"


def _ensure_latest_arrangement(
    db: Session,
    current_user: UnifiedUser,
    order: COrder,
    student: Student,
) -> EducationExamArrangement:
    """Return latest arrangement or create one for station sync."""
    arrangements = _arrangements_for_orders(db, [order.id]).get(order.id, [])
    item = _latest_arrangement_row(arrangements)
    if item is not None:
        return item
    scores = _score_subjects_for_orders(db, [order.id]).get(order.id, [])
    round_no, payment_no, attempt_no = _next_arrangement_numbers_for_action(arrangements, scores, order.exam_next_action)
    item = EducationExamArrangement(
        order_id=order.id,
        student_id=student.id,
        round_no=round_no,
        payment_no=payment_no,
        attempt_no=attempt_no,
        makeup_type=_normalized_makeup_type(round_no, attempt_no, order.exam_next_action),
        registration_status="SUBMITTED",
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(item)
    db.flush()
    return item


def _apply_station_time_payload(
    db: Session,
    current_user: UnifiedUser,
    order: COrder,
    student: Student,
    task: EducationSyncTask,
    task_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Apply station exam time/admission payload to local arrangement."""
    if not payload.get("success"):
        message = str(payload.get("message") or payload.get("errorMessage") or "鉴定站查询失败")
        raise AppError("STATION-SYNC-QUERY-FAILED", message, 502, {"payload": _safe_station_payload(payload)})
    arrangement = _ensure_latest_arrangement(db, current_user, order, student)
    before = _arrangement_snapshot(arrangement)
    rejected_message = str(payload.get("auditRemark") or "").strip() if payload.get("registrationStatus") == "REJECTED" else ""
    if payload.get("registrationStatus") == "REJECTED":
        arrangement.registration_status = "REJECTED"
        arrangement.remark = rejected_message or payload.get("message") or "资料审核未通过"
        order.updated_by = current_user.id
        order.updated_at = datetime.now(UTC)
        _update_material_review_status(db, order.id, "REJECTED", rejected_message or arrangement.remark, current_user.id)
        create_student_todo_from_business(
            db,
            student_id=student.id,
            order_id=order.id,
            task_type="MATERIAL_REJECTED",
            title="报名资料需补充",
            content=f"你的报名资料审核未通过，请按问题说明补充后重新提交。{rejected_message or arrangement.remark}",
            source_module="station_sync",
            source_biz_type=STUDENT_MATERIAL_TODO_BIZ_TYPE,
            source_biz_id=order.id,
            action_type="OPEN_MATERIAL_FORM",
            action_url="/pages/MaterialCollection/index",
            priority="HIGH",
            payload={"orderId": order.id, "orderNo": order.order_no, "issueReason": rejected_message or arrangement.remark},
            remark=rejected_message or arrangement.remark,
        )
        task.response_summary = {
            "success": True,
            "message": payload.get("message") or "资料审核未通过",
            "before": before,
            "after": _arrangement_snapshot(arrangement),
            "stationPayload": _safe_station_payload(payload),
        }
        return {
            "success": True,
            "message": task.response_summary["message"],
            "orderId": order.id,
            "studentId": student.id,
            "arrangementId": arrangement.id,
            "before": before,
            "after": _arrangement_snapshot(arrangement),
        }
    has_admission_fact = bool(payload.get("admissionTicketNo") or payload.get("admissionExamTime") or payload.get("preselectedExamTime") or payload.get("theoryTime") or payload.get("learnTime"))
    if payload.get("examUserIndex"):
        arrangement.pre_registration_no = str(payload.get("examUserIndex")).strip()
        arrangement.registration_status = "APPROVED"
        order.enrollment_status = "APPROVED"
    elif has_admission_fact:
        arrangement.registration_status = "APPROVED"
        if order.enrollment_status not in {"APPROVED"}:
            order.enrollment_status = "APPROVED"
    arrangement.makeup_type = _normalized_makeup_type(arrangement.round_no, arrangement.attempt_no, arrangement.makeup_type)
    if task_type == "AUDIT_STATUS_SYNC" and not payload.get("examUserIndex"):
        if not has_admission_fact:
            arrangement.registration_status = "SUBMITTED"
    if payload.get("admissionTicketNo"):
        arrangement.admission_ticket_no = arrangement.admission_ticket_no or str(payload.get("admissionTicketNo")).strip() or None
    theory_time = _station_time_to_datetime(payload.get("theoryTime") or payload.get("examTime"))
    learn_time = _station_time_to_datetime(payload.get("learnTime") or payload.get("examTime"))
    best_time = theory_time or learn_time
    if task_type == "EXAM_TIME_SYNC" and best_time is not None:
        arrangement.preselected_exam_time = best_time
        arrangement.is_shortlisted = True
        arrangement.shortlisted_at = arrangement.shortlisted_at or datetime.now(UTC)
    if (task_type == "ADMISSION_TICKET_SYNC" or has_admission_fact) and best_time is not None:
        arrangement.admission_exam_time = best_time
        arrangement.is_shortlisted = True
        arrangement.shortlisted_at = arrangement.shortlisted_at or datetime.now(UTC)
        if arrangement.preselected_exam_time and arrangement.preselected_exam_time != arrangement.admission_exam_time:
            arrangement.time_mismatch = True
    if (task_type in {"EXAM_TIME_SYNC", "ADMISSION_TICKET_SYNC"} or has_admission_fact) and best_time is not None:
        arrangement.preselected_exam_time = arrangement.preselected_exam_time or best_time
        arrangement.is_shortlisted = True
        arrangement.shortlisted_at = arrangement.shortlisted_at or datetime.now(UTC)
    if (task_type == "ADMISSION_TICKET_SYNC" or has_admission_fact) and best_time is None and payload.get("admissionTicketNo"):
        arrangement.is_shortlisted = True
        arrangement.shortlisted_at = arrangement.shortlisted_at or datetime.now(UTC)
    if task_type in {"AUDIT_STATUS_SYNC", "EXAM_TIME_SYNC", "ADMISSION_TICKET_SYNC"} and (best_time is not None or payload.get("admissionTicketNo") or has_admission_fact):
        arrangement.is_shortlisted = True
        arrangement.shortlisted_at = arrangement.shortlisted_at or datetime.now(UTC)
    if (task_type in {"EXAM_TIME_SYNC", "ADMISSION_TICKET_SYNC"} or has_admission_fact) and best_time is None and not payload.get("examUserIndex") and not payload.get("admissionTicketNo"):
        raise AppError("STATION-SYNC-NO-EXAM-TIME", str(payload.get("message") or "鉴定站暂未返回考试时间"), 409, {"payload": _safe_station_payload(payload)})
    synced_subjects = _sync_exam_time_subjects_from_station_payload(db, current_user, order, student, arrangement, payload) if has_admission_fact or best_time is not None else []
    arrangement.updated_by = current_user.id
    arrangement.remark = _sync_remark(task_type, payload)
    order.updated_by = current_user.id
    order.updated_at = datetime.now(UTC)
    after = _arrangement_snapshot(arrangement)
    task.response_summary = {
        "success": True,
        "message": payload.get("message") or "鉴定站考试信息同步成功",
        "before": before,
        "after": after,
        "subjects": synced_subjects,
        "stationPayload": _safe_station_payload(payload),
    }
    return {
        "success": True,
        "message": task.response_summary["message"],
        "orderId": order.id,
        "studentId": student.id,
        "arrangementId": arrangement.id,
        "before": before,
        "after": after,
        "subjects": synced_subjects,
    }


def _sync_exam_time_subjects_from_station_payload(
    db: Session,
    current_user: UnifiedUser,
    order: COrder,
    student: Student,
    arrangement: EducationExamArrangement,
    payload: dict[str, Any],
) -> list[str]:
    """Create or update subject exam-time placeholders from station sync payload."""
    certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first() if order.certificate_id else None
    subject_specs = [
        ("THEORY", "理论", payload.get("theoryTime")),
        ("LEARN", "实操", payload.get("learnTime")),
    ]
    changed_subjects: list[str] = []
    for station_subject_code, fallback_name, time_value in subject_specs:
        exam_time = _station_time_to_datetime(time_value)
        if exam_time is None:
            continue
        subject = _station_subject_by_code(db, certificate, station_subject_code)
        subject_code = subject.subject_code if subject else station_subject_code
        subject_aliases = _station_subject_aliases(subject_code)
        subject_name = subject.subject_name if subject else fallback_name
        item, _duplicates = _find_station_score_row(db, order.id, arrangement, subject_aliases)
        if item is None:
            item = EducationExamScore(
                order_id=order.id,
                student_id=student.id,
                arrangement_id=arrangement.id,
                subject_type=subject_code,
                subject_name=subject_name,
                pass_status="UNKNOWN",
                created_by=current_user.id,
            )
            db.add(item)
        item.order_id = order.id
        item.student_id = student.id
        item.arrangement_id = arrangement.id
        item.round_no = arrangement.round_no
        item.payment_no = arrangement.payment_no
        item.attempt_no = arrangement.attempt_no
        item.makeup_type = arrangement.makeup_type
        item.rule_subject_id = subject.id if subject else None
        item.subject_type = subject_code
        item.subject_name = subject_name
        item.exam_time = exam_time
        item.exam_time_period = _station_time_period(time_value)
        item.pass_status = item.pass_status or "UNKNOWN"
        item.synced_at = datetime.now(UTC)
        item.raw_snapshot = _safe_station_payload(payload)
        item.updated_by = current_user.id
        changed_subjects.append(subject_name)
    return changed_subjects


def _ensure_arrangement_exam_time_subjects(
    db: Session,
    current_user: UnifiedUser,
    order: COrder,
    student: Student,
    certificate: Certificate | None,
    arrangement: EducationExamArrangement,
) -> list[str]:
    """Ensure fixed exam subject placeholders exist for one manually maintained arrangement."""
    exam_time = arrangement.admission_exam_time
    if exam_time is None:
        return []
    subjects = _active_exam_rule_subjects_for_certificate(db, certificate)
    if not subjects:
        return []
    existing_rows = (
        db.query(EducationExamScore)
        .filter(
            EducationExamScore.order_id == order.id,
            EducationExamScore.round_no == arrangement.round_no,
            EducationExamScore.payment_no == arrangement.payment_no,
            EducationExamScore.attempt_no == arrangement.attempt_no,
            EducationExamScore.legacy_exam_id.is_(None),
        )
        .all()
    )
    existing_by_code = {row.subject_type: row for row in existing_rows}
    changed_subjects: list[str] = []
    for subject in subjects:
        item = existing_by_code.get(subject.subject_code)
        if item is None:
            item = EducationExamScore(
                order_id=order.id,
                student_id=student.id,
                arrangement_id=arrangement.id,
                round_no=arrangement.round_no,
                payment_no=arrangement.payment_no,
                attempt_no=arrangement.attempt_no,
                makeup_type=arrangement.makeup_type,
                rule_subject_id=subject.id,
                subject_type=subject.subject_code,
                subject_name=subject.subject_name,
                pass_status="UNKNOWN",
                created_by=current_user.id,
                raw_snapshot={"source": "manual_exam_arrangement"},
            )
            db.add(item)
        item.order_id = order.id
        item.student_id = student.id
        item.arrangement_id = arrangement.id
        item.round_no = arrangement.round_no
        item.payment_no = arrangement.payment_no
        item.attempt_no = arrangement.attempt_no
        item.makeup_type = arrangement.makeup_type
        item.rule_subject_id = subject.id
        item.subject_type = subject.subject_code
        item.subject_name = subject.subject_name
        item.exam_time = exam_time
        item.pass_status = item.pass_status or "UNKNOWN"
        item.updated_by = current_user.id
        item.synced_at = datetime.now(UTC)
        item.raw_snapshot = {"source": "manual_exam_arrangement", "operatorId": current_user.id}
        changed_subjects.append(subject.subject_name)
    return changed_subjects


def _update_material_review_status(db: Session, order_id: int, review_status: str, issue_reason: str | None, operator_id: int) -> None:
    """Update the latest material submission review status for one order."""
    latest_submission = (
        db.query(StudentMaterialSubmission)
        .filter(StudentMaterialSubmission.order_id == order_id)
        .order_by(StudentMaterialSubmission.created_at.desc(), StudentMaterialSubmission.id.desc())
        .first()
    )
    if latest_submission is None:
        return
    before_status = latest_submission.review_status
    latest_submission.review_status = review_status
    latest_submission.issue_reason = issue_reason[:500] if issue_reason else None
    latest_submission.reviewed_by = operator_id
    latest_submission.reviewed_at = datetime.now(UTC)
    latest_submission.updated_by = operator_id
    _add_material_flow_record(
        db,
        order_id=latest_submission.order_id,
        student_id=latest_submission.student_id,
        field_id=latest_submission.field_id,
        field_code=latest_submission.field_code,
        field_name=latest_submission.field_name,
        action_type=review_status,
        from_status=before_status,
        to_status=review_status,
        operator_type="SYSTEM",
        operator_id=operator_id,
        issue_reason=latest_submission.issue_reason,
        payload={"source": "station_sync"},
        remark=issue_reason,
    )


def _apply_station_score_payload(
    db: Session,
    current_user: UnifiedUser,
    order: COrder,
    student: Student,
    task: EducationSyncTask,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Apply station score payload to local score rows."""
    if not payload.get("success"):
        message = str(payload.get("message") or payload.get("errorMessage") or "鉴定站成绩查询失败")
        raise AppError("STATION-SYNC-SCORE-FAILED", message, 502, {"payload": _safe_station_payload(payload)})
    arrangement = _ensure_latest_arrangement(db, current_user, order, student)
    subjects = [
        ("THEORY", "理论", payload.get("theoryGrade"), payload.get("theoryPass"), payload.get("theoryTime"), payload.get("theoryAbsent")),
        ("LEARN", "实操", payload.get("learnGrade"), payload.get("learnPass"), payload.get("learnTime"), payload.get("learnAbsent")),
    ]
    certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first() if order.certificate_id else None
    changed_subjects: list[str] = []
    for station_subject_code, fallback_subject_name, score_value, pass_value, time_value, absent_value in subjects:
        score = _numeric_score(score_value)
        is_absent = _station_absent_flag(absent_value)
        if score is None and not is_absent:
            continue
        subject = _station_subject_by_code(db, certificate, station_subject_code)
        subject_code = subject.subject_code if subject else station_subject_code
        subject_aliases = _station_subject_aliases(subject_code)
        item, duplicates = _find_station_score_row(db, order.id, arrangement, subject_aliases)
        if item is None:
            item = EducationExamScore(
                order_id=order.id,
                student_id=student.id,
                arrangement_id=arrangement.id,
                created_by=current_user.id,
            )
            db.add(item)
        item.order_id = order.id
        item.student_id = student.id
        item.arrangement_id = arrangement.id
        item.round_no = arrangement.round_no
        item.payment_no = arrangement.payment_no
        item.attempt_no = arrangement.attempt_no
        item.makeup_type = arrangement.makeup_type
        item.rule_subject_id = subject.id if subject else None
        item.subject_type = subject_code
        item.subject_name = subject.subject_name if subject else fallback_subject_name
        item.score = score
        if is_absent:
            item.pass_status = "ABSENT"
        elif subject is not None:
            item.pass_status = _derive_subject_pass_status(score, subject.pass_score)
        elif str(pass_value) == "1":
            item.pass_status = "PASSED"
        elif str(pass_value) == "0":
            item.pass_status = "FAILED"
        else:
            item.pass_status = _derive_subject_pass_status(score, subject.pass_score if subject else 60)
        item.exam_time = _station_time_to_datetime(time_value)
        item.exam_time_period = _station_time_period(time_value)
        item.synced_at = datetime.now(UTC)
        item.raw_snapshot = _safe_station_payload(payload)
        item.updated_by = current_user.id
        _remove_duplicate_station_score_rows(db, keep=item, duplicates=duplicates)
        changed_subjects.append(item.subject_name)
    if not changed_subjects:
        raise AppError("STATION-SYNC-SCORE-EMPTY", "鉴定站暂未返回可落库的成绩", 409, {"payload": _safe_station_payload(payload)})
    _refresh_order_exam_status(db, order)
    task.response_summary = {
        "success": True,
        "message": payload.get("message") or "鉴定站成绩同步成功",
        "subjects": changed_subjects,
        "stationPayload": _safe_station_payload(payload),
    }
    return {
        "success": True,
        "message": task.response_summary["message"],
        "orderId": order.id,
        "studentId": student.id,
        "arrangementId": arrangement.id,
        "subjects": changed_subjects,
        "examStatus": order.exam_status,
        "examNextAction": order.exam_next_action,
    }


def _arrangement_snapshot(item: EducationExamArrangement) -> dict[str, Any]:
    """Build an arrangement snapshot for audit diff."""
    return {
        "registrationStatus": item.registration_status,
        "preRegistrationNo": item.pre_registration_no,
        "preselectedExamTime": _serialize_timestamp(item.preselected_exam_time),
        "admissionExamTime": _serialize_timestamp(item.admission_exam_time),
        "admissionTicketNo": item.admission_ticket_no,
        "isShortlisted": item.is_shortlisted,
        "timeMismatch": item.time_mismatch,
        "remark": item.remark,
    }


def _sync_remark(task_type: str, payload: dict[str, Any]) -> str:
    """Return a compact remark for station sync."""
    message = str(payload.get("message") or SYNC_TASK_LABELS.get(task_type, "鉴定站同步"))
    return f"鉴定站同步：{message}"[:500]


def _safe_station_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Return station payload without local secrets."""
    safe = dict(payload)
    safe.pop("password", None)
    return safe


def _station_time_to_datetime(value: Any) -> datetime | None:
    """Convert station time payload into a datetime."""
    if not value:
        return None
    if isinstance(value, dict):
        day_value = str(value.get("time") or "").strip()
        if not day_value:
            return None
        period = str(value.get("timeQuan") or "").strip()
        hour = 9 if period != "下午" else 14
        try:
            parsed_date = date.fromisoformat(day_value)
        except ValueError:
            return None
        return datetime(parsed_date.year, parsed_date.month, parsed_date.day, hour, 0, tzinfo=SHANGHAI_TZ)
    if isinstance(value, str):
        return _parse_datetime(value)
    return None


def _station_time_period(value: Any) -> str | None:
    """Return station time period text."""
    if isinstance(value, dict):
        return _normalize_text(str(value.get("timeQuan") or ""))
    return None


def _station_subject_aliases(subject_code: str) -> set[str]:
    """Return compatible local subject codes for one station subject code."""
    normalized = subject_code.strip().upper()
    if normalized in STATION_PRACTICAL_SUBJECT_CODES:
        return set(STATION_PRACTICAL_SUBJECT_CODES)
    if normalized in STATION_THEORY_SUBJECT_CODES:
        return set(STATION_THEORY_SUBJECT_CODES)
    return {normalized}


def _station_subject_by_code(db: Session, certificate: Certificate | None, subject_code: str) -> EducationExamRuleSubject | None:
    """Resolve a station subject code to the active local exam rule subject."""
    direct = _exam_subject_by_payload(db, certificate, None, subject_code)
    if direct is not None:
        return direct
    aliases = _station_subject_aliases(subject_code)
    for alias in aliases:
        subject = _exam_subject_by_payload(db, certificate, None, alias)
        if subject is not None:
            return subject
    rule_subjects = _active_exam_rule_subjects_for_certificate(db, certificate)
    if aliases & STATION_PRACTICAL_SUBJECT_CODES:
        return next((item for item in rule_subjects if any(keyword in item.subject_name for keyword in ("实操", "技能"))), None)
    if aliases & STATION_THEORY_SUBJECT_CODES:
        return next((item for item in rule_subjects if "理论" in item.subject_name), None)
    return None


def _find_station_score_row(
    db: Session,
    order_id: int,
    arrangement: EducationExamArrangement,
    subject_aliases: set[str],
) -> tuple[EducationExamScore | None, list[EducationExamScore]]:
    """Find the best existing score row for one station subject result."""
    aliases = {item.strip().upper() for item in subject_aliases if item.strip()}
    candidates = (
        db.query(EducationExamScore)
        .filter(
            EducationExamScore.order_id == order_id,
            EducationExamScore.subject_type.in_(aliases),
            or_(
                EducationExamScore.arrangement_id == arrangement.id,
                (
                    (EducationExamScore.round_no == arrangement.round_no)
                    & (EducationExamScore.payment_no == arrangement.payment_no)
                    & (EducationExamScore.attempt_no == arrangement.attempt_no)
                ),
            ),
        )
        .order_by(EducationExamScore.id.asc())
        .all()
    )
    if not candidates:
        return None, []

    def rank(item: EducationExamScore) -> tuple[int, int, int, int]:
        same_arrangement = 0 if item.arrangement_id == arrangement.id else 1
        legacy_placeholder = 0 if item.legacy_exam_id is not None else 1
        empty_placeholder = 0 if item.score is None and item.pass_status == "UNKNOWN" else 1
        return same_arrangement, legacy_placeholder, empty_placeholder, item.id

    item = sorted(candidates, key=rank)[0]
    return item, [candidate for candidate in candidates if candidate.id != item.id]


def _remove_duplicate_station_score_rows(db: Session, *, keep: EducationExamScore, duplicates: list[EducationExamScore]) -> None:
    """Remove duplicate station-created rows after merging into the kept score row."""
    delete_ids = [
        item.id
        for item in duplicates
        if item.legacy_exam_id is None
        and item.score == keep.score
        and item.pass_status == keep.pass_status
        and item.id is not None
    ]
    if delete_ids:
        db.query(EducationExamScore).filter(EducationExamScore.id.in_(delete_ids)).delete(synchronize_session=False)


def _station_absent_flag(value: Any) -> bool:
    """Return whether a station score field explicitly marks absence."""
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"2", "true", "yes", "y", "是", "缺考", "absent"}


def _numeric_score(value: Any) -> float | None:
    """Convert station score into numeric value."""
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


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


def update_exam_arrangement(
    db: Session,
    current_user: UnifiedUser,
    order_id: int,
    payload: ExamArrangementUpdateRequest,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Create or update the latest exam attempt arrangement time."""
    _assert_order_operation_scope(
        db,
        current_user,
        order_id,
        operation_scope,
        "LIFECYCLE-EXAM-TIME-UPDATE-FORBIDDEN",
        "当前数据不在维护考试时间权限范围内",
    )
    order, student, certificate, _work_type = _order_context_or_404(db, order_id)
    arrangements = _arrangements_for_orders(db, [order.id]).get(order.id, [])
    scores = _score_subjects_for_orders(db, [order.id]).get(order.id, [])
    item = _latest_arrangement_row(arrangements)
    if item is None:
        round_no, payment_no, attempt_no = _next_arrangement_numbers_for_action(arrangements, scores, order.exam_next_action)
        item = EducationExamArrangement(
            order_id=order.id,
            student_id=student.id,
            round_no=round_no,
            payment_no=payment_no,
            attempt_no=attempt_no,
            makeup_type=_normalized_makeup_type(round_no, attempt_no, order.exam_next_action),
            created_by=current_user.id,
        )
        db.add(item)
    item.student_id = student.id
    item.preselected_exam_time = _parse_datetime(payload.preselected_exam_time)
    item.admission_exam_time = _parse_datetime(payload.admission_exam_time)
    item.exam_site = _normalize_text(payload.exam_site)
    item.exam_address = _normalize_text(payload.exam_address)
    item.payment_method = _normalize_text(payload.payment_method)
    item.admission_ticket_no = _normalize_text(payload.admission_ticket_no)
    item.time_mismatch = bool(item.preselected_exam_time and item.admission_exam_time and item.preselected_exam_time != item.admission_exam_time)
    if item.preselected_exam_time or item.admission_exam_time:
        item.is_shortlisted = True
        item.shortlisted_at = item.shortlisted_at or datetime.now(UTC)
    item.updated_by = current_user.id
    item.remark = payload.remark
    changed_subjects = _ensure_arrangement_exam_time_subjects(db, current_user, order, student, certificate, item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_exam_arrangement", item.id, student.student_name)
    set_audit_content(f"维护订单【{order.order_no}】第{item.round_no}批次考试时间")
    return {"id": item.id, "lifecycleId": item.order_id, "orderId": item.order_id, "roundNo": item.round_no, "paymentNo": item.payment_no, "attemptNo": item.attempt_no, "preRegistrationNo": item.pre_registration_no, "preselectedExamTime": _serialize_timestamp(item.preselected_exam_time), "admissionExamTime": _serialize_timestamp(item.admission_exam_time), "examSite": item.exam_site, "examAddress": item.exam_address, "paymentMethod": item.payment_method, "timeMismatch": item.time_mismatch, "admissionTicketNo": item.admission_ticket_no, "subjects": changed_subjects, "remark": item.remark}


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
    if failed_count == len(latest_scores):
        return "FAILED"
    return "PARTIAL_FAILED"


def _derive_subject_pass_status(score: float | None, pass_score: int | None) -> str:
    """Derive one subject result from its score and configured pass score."""
    if score is None or pass_score is None:
        return "UNKNOWN"
    return "PASSED" if float(score) >= float(pass_score) else "FAILED"


def _active_exam_rule_subjects_for_certificate(db: Session, certificate: Certificate | None) -> list[EducationExamRuleSubject]:
    """Return active exam rule subjects for one order certificate."""
    if certificate is None or certificate.work_type_id is None:
        return []
    rule = (
        db.query(EducationExamRule)
        .filter(
            EducationExamRule.work_type_id == certificate.work_type_id,
            EducationExamRule.status == "ACTIVE",
            EducationExamRule.is_deleted.is_(False),
        )
        .first()
    )
    if rule is None:
        return []
    return (
        db.query(EducationExamRuleSubject)
        .filter(EducationExamRuleSubject.rule_id == rule.id, EducationExamRuleSubject.is_deleted.is_(False))
        .order_by(EducationExamRuleSubject.sort.asc(), EducationExamRuleSubject.id.asc())
        .all()
    )


def _active_exam_rule_subjects_for_work_type(db: Session, work_type_id: int) -> list[EducationExamRuleSubject]:
    """Return active exam rule subjects for one work type."""
    rule = (
        db.query(EducationExamRule)
        .filter(
            EducationExamRule.work_type_id == work_type_id,
            EducationExamRule.status == "ACTIVE",
            EducationExamRule.is_deleted.is_(False),
        )
        .order_by(EducationExamRule.updated_at.desc().nullslast(), EducationExamRule.id.desc())
        .first()
    )
    if rule is None:
        return []
    return (
        db.query(EducationExamRuleSubject)
        .filter(EducationExamRuleSubject.rule_id == rule.id, EducationExamRuleSubject.is_deleted.is_(False))
        .order_by(EducationExamRuleSubject.sort.asc(), EducationExamRuleSubject.id.asc())
        .all()
    )


def _subject_payload_value(payload: Any, field_name: str, default: Any = None) -> Any:
    """Read one subject payload field from a Pydantic model or dict."""
    if isinstance(payload, dict):
        return payload.get(field_name, default)
    return getattr(payload, field_name, default)


def _previous_failed_rule_subjects(
    db: Session,
    order_id: int,
    round_no: int,
    payment_no: int,
    attempt_no: int,
    rule_subject_by_code: dict[str, EducationExamRuleSubject],
) -> list[EducationExamRuleSubject]:
    """Return failed rule subjects from the latest previous attempt."""
    rows = (
        db.query(EducationExamScore)
        .filter(
            EducationExamScore.order_id == order_id,
            EducationExamScore.rule_subject_id.isnot(None),
            EducationExamScore.pass_status.in_(["FAILED", "ABSENT"]),
        )
        .order_by(
            EducationExamScore.round_no.desc(),
            EducationExamScore.payment_no.desc(),
            EducationExamScore.attempt_no.desc(),
            EducationExamScore.id.desc(),
        )
        .all()
    )
    previous_rows = [
        item
        for item in rows
        if (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1) < (round_no, payment_no, attempt_no)
    ]
    if not previous_rows:
        return []
    latest_key = max((item.round_no or 1, item.payment_no or 1, item.attempt_no or 1) for item in previous_rows)
    subjects: list[EducationExamRuleSubject] = []
    seen_codes: set[str] = set()
    for item in previous_rows:
        if (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1) != latest_key:
            continue
        subject = rule_subject_by_code.get(item.subject_type)
        if subject is not None and subject.subject_code not in seen_codes:
            subjects.append(subject)
            seen_codes.add(subject.subject_code)
    return sorted(subjects, key=lambda item: (item.sort, item.id))


def _refresh_order_exam_status(db: Session, order: COrder, scores: list[EducationExamScore] | None = None) -> str:
    """Refresh one order exam status snapshot from its score rows."""
    if scores is None:
        scores = _score_subjects_for_orders(db, [order.id]).get(order.id, [])
    status = _score_exam_status(scores)
    next_action = _exam_next_action(scores, status)
    order.exam_status = status
    order.exam_next_action = next_action
    order.updated_at = datetime.now(UTC)
    return status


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


def _exam_score_base_sql(where_sql: str) -> str:
    """Return shared SQL CTEs for exam score list count, stats and pagination."""
    return f"""
        WITH scored AS (
            SELECT
                o.id,
                o.created_at,
                COALESCE(o.exam_status, 'WAIT_EXAM') AS exam_status
            FROM c_orders o
            JOIN students s ON o.student_id = s.id
            JOIN course_products cp ON o.product_id = cp.id
            LEFT JOIN certificates c ON o.certificate_id = c.id
            WHERE {where_sql}
              AND cp.is_deleted = false
              AND cp.product_type = 'STANDARD_CLASS'
        )
    """


def _scoped_exam_score_order_ids(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None,
    teacher_id: int | None,
    work_type_id: int | None,
    work_level_id: int | None,
    work_direction_id: int | None,
    certificate_id: int | None,
    round_no: int | None,
    exam_status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[int], int, dict[str, int]]:
    """Return accurately counted and paged exam score order ids."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, LIFECYCLE_SCOPE_MODULE)
    params: dict[str, Any] = {
        "limit": page_size,
        "offset": (page - 1) * page_size,
        "keyword": f"%{keyword.strip()}%" if keyword else None,
        "teacher_id": teacher_id,
        "work_type_id": work_type_id,
        "work_level_id": work_level_id,
        "work_direction_id": work_direction_id,
        "certificate_id": certificate_id,
        "round_no": round_no,
        "exam_status": exam_status,
        "visible_user_ids": list(visible_user_ids or []),
    }
    conditions = [
        *_active_lifecycle_order_sql_conditions("o"),
        "s.is_deleted = false",
        "c.is_deleted = false",
    ]
    if keyword:
        conditions.append("(s.student_name ILIKE :keyword OR s.phone ILIKE :keyword OR s.id_card_no ILIKE :keyword OR o.order_no ILIKE :keyword)")
    if teacher_id:
        conditions.append("o.teacher_id = :teacher_id")
    if work_type_id:
        conditions.append("c.work_type_id = :work_type_id")
    if work_level_id:
        conditions.append("c.work_level_id = :work_level_id")
    if work_direction_id:
        conditions.append("c.work_direction_id = :work_direction_id")
    if certificate_id:
        conditions.append("o.certificate_id = :certificate_id")
    if round_no:
        conditions.append(
            "COALESCE((SELECT MAX(es.round_no) FROM education_exam_scores es WHERE es.order_id = o.id), 1) = :round_no"
        )
    if visible_user_ids is not None:
        if not visible_user_ids:
            conditions.append("false")
        else:
            conditions.append(
                "(o.owner_id = ANY(:visible_user_ids) OR o.teacher_id = ANY(:visible_user_ids) OR o.recruiter_id = ANY(:visible_user_ids) "
                "OR o.source_owner_id = ANY(:visible_user_ids) OR s.owner_id = ANY(:visible_user_ids) OR s.recruiter_id = ANY(:visible_user_ids) "
                "OR s.source_owner_id = ANY(:visible_user_ids) OR s.created_by = ANY(:visible_user_ids))"
            )
    where_sql = " AND ".join(f"({condition})" for condition in conditions)
    base_sql = _exam_score_base_sql(where_sql)
    status_filter = " WHERE exam_status = :exam_status" if exam_status else ""
    result = db.execute(
        text(
            base_sql
            + f"""
            , status_counts AS (
                SELECT exam_status, COUNT(*) AS cnt
                FROM scored
                GROUP BY exam_status
            ),
            paged AS (
                SELECT array_agg(id ORDER BY id DESC) AS order_ids
                FROM (
                    SELECT id
                    FROM scored
                    {status_filter}
                    ORDER BY id DESC
                    LIMIT :limit OFFSET :offset
                ) page_rows
            )
            SELECT
                COALESCE((SELECT order_ids FROM paged), ARRAY[]::integer[]) AS order_ids,
                COALESCE((SELECT jsonb_object_agg(exam_status, cnt) FROM status_counts), '{{}}'::jsonb) AS status_counts
            """
        ),
        params,
    ).one()
    status_counts = {status: 0 for status in EXAM_SCORE_STATUS_LABELS}
    raw_counts = result.status_counts or {}
    for status, count in raw_counts.items():
        status_counts[status] = int(count)
    total = status_counts.get(exam_status, 0) if exam_status else sum(status_counts.values())
    order_ids = list(result.order_ids or [])
    return order_ids, int(total), status_counts


def list_exam_scores(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    teacher_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    certificate_id: int | None = None,
    round_no: int | None = None,
    exam_status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict[str, Any]], int, dict[str, int]]:
    """List exam score management rows with backend filters and pagination."""
    order_ids, total, status_counts = _scoped_exam_score_order_ids(
        db,
        current_user,
        keyword,
        teacher_id,
        work_type_id,
        work_level_id,
        work_direction_id,
        certificate_id,
        round_no,
        exam_status,
        page,
        page_size,
    )
    if not order_ids:
        return [], total, status_counts
    order_position = {order_id: index for index, order_id in enumerate(order_ids)}
    rows = (
        db.query(COrder, Student, Certificate, WorkType)
        .join(Student, COrder.student_id == Student.id)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .filter(COrder.id.in_(order_ids), *_standard_class_order_conditions())
        .all()
    )
    rows.sort(key=lambda row: order_position.get(row[0].id, 0))
    score_map = _score_subjects_for_orders(db, order_ids)
    rule_rows = (
        db.query(EducationExamRule.work_type_id, EducationExamRule.free_makeup_count)
        .filter(EducationExamRule.is_deleted.is_(False), EducationExamRule.status == "ACTIVE")
        .all()
    )
    free_makeup_map = {row.work_type_id: row.free_makeup_count for row in rule_rows}
    user_ids = {user_id for row in rows for user_id in (row[0].teacher_id, row[0].owner_id) if user_id is not None}
    user_map = _get_user_profile_map(db, user_ids)
    items: list[dict[str, Any]] = []
    for row in rows:
        order, student, certificate, work_type = row
        scores = score_map.get(order.id, [])
        status = order.exam_status or _score_exam_status(scores, free_makeup_map.get(certificate.work_type_id if certificate else None))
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
                "examNextAction": order.exam_next_action,
                "examNextActionName": EXAM_NEXT_ACTION_LABELS.get(order.exam_next_action, order.exam_next_action) if order.exam_next_action else None,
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
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .filter(
            COrder.id == order_id,
            COrder.is_deleted.is_(False),
            Student.is_deleted.is_(False),
            *_standard_class_order_conditions(),
        )
    )
    row = _apply_order_scope(query, visible_user_ids).first()
    if row is None:
        raise AppError("EXAM-SCORE-NOT-FOUND", "考试成绩记录不存在或无权查看", 404)
    order, student, certificate, work_type = row
    scores = _score_subjects_for_orders(db, [order.id]).get(order.id, [])
    arrangements = (
        db.query(EducationExamArrangement)
        .filter(
            EducationExamArrangement.order_id == order.id,
            EducationExamArrangement.student_id == student.id,
        )
        .order_by(
            EducationExamArrangement.round_no.asc(),
            EducationExamArrangement.payment_no.asc(),
            EducationExamArrangement.attempt_no.asc(),
            EducationExamArrangement.updated_at.asc().nullslast(),
            EducationExamArrangement.id.asc(),
        )
        .all()
    )
    rule = (
        db.query(EducationExamRule)
        .filter(EducationExamRule.work_type_id == (certificate.work_type_id if certificate else None), EducationExamRule.status == "ACTIVE", EducationExamRule.is_deleted.is_(False))
        .first()
    )
    rule_subject_map = {
        item.id: item
        for item in (
            db.query(EducationExamRuleSubject)
            .filter(EducationExamRuleSubject.rule_id == rule.id, EducationExamRuleSubject.is_deleted.is_(False))
            .all()
            if rule
            else []
        )
    }
    status = order.exam_status or _score_exam_status(scores, rule.free_makeup_count if rule else None)
    attempts: dict[tuple[int, int, int], dict[str, Any]] = {}
    arrangement_by_key: dict[tuple[int, int, int], EducationExamArrangement] = {}
    for arrangement in arrangements:
        key = (arrangement.round_no or 1, arrangement.payment_no or 1, arrangement.attempt_no or 1)
        arrangement_by_key[key] = arrangement
    for key, arrangement in arrangement_by_key.items():
        makeup_type = _normalized_makeup_type(arrangement.round_no, arrangement.attempt_no, arrangement.makeup_type)
        if makeup_type != arrangement.makeup_type:
            arrangement.makeup_type = makeup_type
        attempts.setdefault(
            key,
            {
                "arrangementId": arrangement.id,
                "roundNo": arrangement.round_no,
                "attemptNo": arrangement.attempt_no,
                "paymentNo": arrangement.payment_no,
                "makeupType": makeup_type,
                "makeupTypeName": MAKEUP_TYPE_LABELS.get(makeup_type, makeup_type),
                "isMakeup": makeup_type in {"MAKEUP", "FREE_RETAKE"},
                "isFreeRetake": makeup_type == "FREE_RETAKE",
                "preRegistrationNo": arrangement.pre_registration_no,
                "isShortlisted": arrangement.is_shortlisted,
                "shortlistedAt": _serialize_timestamp(arrangement.shortlisted_at),
                "preselectedExamTime": _serialize_timestamp(arrangement.preselected_exam_time),
                "admissionExamTime": _serialize_timestamp(arrangement.admission_exam_time),
                "examSite": arrangement.exam_site,
                "examAddress": arrangement.exam_address,
                "admissionTicketNo": arrangement.admission_ticket_no,
                "nextAction": "WAIT_RESULT",
                "nextActionName": EXAM_NEXT_ACTION_LABELS["WAIT_RESULT"],
                "subjects": [],
            },
        )
    for score in scores:
        key = (score.round_no, score.payment_no, score.attempt_no)
        arrangement = arrangement_by_key.get(key)
        makeup_type = _normalized_makeup_type(score.round_no, score.attempt_no, arrangement.makeup_type if arrangement else score.makeup_type)
        if score.makeup_type != makeup_type:
            score.makeup_type = makeup_type
        attempts.setdefault(
            key,
            {
                "arrangementId": score.arrangement_id,
                "roundNo": score.round_no,
                "attemptNo": score.attempt_no,
                "paymentNo": score.payment_no,
                "makeupType": makeup_type,
                "makeupTypeName": MAKEUP_TYPE_LABELS.get(makeup_type, makeup_type),
                "isMakeup": makeup_type in {"MAKEUP", "FREE_RETAKE"},
                "isFreeRetake": makeup_type == "FREE_RETAKE",
                "preRegistrationNo": arrangement.pre_registration_no if arrangement else None,
                "isShortlisted": arrangement.is_shortlisted if arrangement else False,
                "shortlistedAt": _serialize_timestamp(arrangement.shortlisted_at if arrangement else None),
                "preselectedExamTime": _serialize_timestamp(arrangement.preselected_exam_time if arrangement else None),
                "admissionExamTime": _serialize_timestamp(arrangement.admission_exam_time if arrangement else None),
                "examSite": arrangement.exam_site if arrangement else None,
                "examAddress": arrangement.exam_address if arrangement else None,
                "admissionTicketNo": arrangement.admission_ticket_no if arrangement else None,
                "nextAction": "WAIT_RESULT",
                "nextActionName": EXAM_NEXT_ACTION_LABELS["WAIT_RESULT"],
                "subjects": [],
            },
        )
        subject = rule_subject_map.get(score.rule_subject_id or -1)
        attempts[key]["subjects"].append(
            {
                "id": score.id,
                "ruleSubjectId": score.rule_subject_id,
                "subjectType": score.subject_type,
                "subjectName": score.subject_name,
                "passScore": subject.pass_score if subject else None,
                "score": float(score.score) if score.score is not None else None,
                "passStatus": score.pass_status,
                "passStatusName": PASS_STATUS_LABELS.get(score.pass_status, score.pass_status),
                "examTime": _serialize_timestamp(score.exam_time),
                "examTimePeriod": score.exam_time_period,
                "makeupType": makeup_type,
                "legacyExamId": score.legacy_exam_id,
                "legacyStudentId": score.legacy_student_id,
                "syncedAt": _serialize_timestamp(score.synced_at),
                "rawSnapshot": score.raw_snapshot,
            }
        )
    records = list(attempts.values())
    for record in records:
        record["subjects"] = sorted(record["subjects"], key=lambda item: (item["subjectType"], item["id"]))
        record_next_action = _exam_next_action(
            [
                score
                for score in scores
                if score.round_no == record["roundNo"]
                and score.payment_no == record["paymentNo"]
                and score.attempt_no == record["attemptNo"]
            ],
            "PASSED" if record["subjects"] and all(subject["passStatus"] == "PASSED" for subject in record["subjects"]) else None,
        )
        record["nextAction"] = record_next_action
        record["nextActionName"] = EXAM_NEXT_ACTION_LABELS.get(record_next_action, record_next_action)
    records.sort(key=lambda item: (item["roundNo"], item["attemptNo"]))
    batch_map: dict[tuple[int, int], dict[str, Any]] = {}
    for record in records:
        batch_key = (record["roundNo"], record["paymentNo"])
        batch_map.setdefault(
            batch_key,
            {
                "roundNo": record["roundNo"],
                "paymentNo": record["paymentNo"],
                "records": [],
            },
        )
        batch_map[batch_key]["records"].append(record)
    batches = sorted(batch_map.values(), key=lambda item: (item["roundNo"], item["paymentNo"]))
    for batch in batches:
        batch["records"] = sorted(batch["records"], key=lambda item: item["attemptNo"])
        batch["preRegistrationNo"] = next(
            (
                record.get("preRegistrationNo")
                for record in batch["records"]
                if record.get("preRegistrationNo")
            ),
            None,
        )
    next_action = order.exam_next_action or _exam_next_action(scores, status)
    can_update = order.id in _operation_scoped_order_ids_for_permission(
        db,
        current_user,
        [order.id],
        "education:exam-score:update",
        "education:exam-score:menu",
    )
    return {
        "id": order.id,
        "canUpdate": can_update,
        "student": {"id": student.id, "name": student.student_name, "phone": student.phone, "idCardNo": student.id_card_no},
        "order": {
            "id": order.id,
            "orderNo": order.order_no,
            "productName": order.product_name,
            "ownerId": order.owner_id,
            "sourceOwnerId": order.source_owner_id,
            "recruiterId": order.recruiter_id,
            "teacherId": order.teacher_id,
            "createdBy": order.created_by,
        },
        "certificate": {
            "id": order.certificate_id,
            "certificateName": order.certificate_name or (certificate.certificate_name if certificate else None),
            "workTypeId": certificate.work_type_id if certificate else None,
            "workTypeName": work_type.name if work_type else None,
        },
        "roundNo": max([item.round_no for item in scores] + [item.round_no for item in arrangements] or [1]),
        "paymentNo": max([item.payment_no for item in scores] + [item.payment_no for item in arrangements] or [1]),
        "examStatus": status,
        "examStatusName": EXAM_SCORE_STATUS_LABELS.get(status, status),
        "nextAction": next_action,
        "nextActionName": EXAM_NEXT_ACTION_LABELS.get(next_action, next_action),
        "batches": batches,
        "records": records,
        "summary": _score_summary(scores),
        "lastSyncedAt": _serialize_timestamp(max((item.synced_at for item in scores if item.synced_at), default=None)),
    }


def _exam_subject_by_payload(
    db: Session,
    certificate: Certificate | None,
    rule_subject_id: int | None,
    subject_type: str | None,
) -> EducationExamRuleSubject | None:
    """Resolve one exam rule subject for manual score editing."""
    if certificate is None or certificate.work_type_id is None:
        return None
    query = (
        db.query(EducationExamRuleSubject)
        .join(EducationExamRule, EducationExamRuleSubject.rule_id == EducationExamRule.id)
        .filter(
            EducationExamRule.work_type_id == certificate.work_type_id,
            EducationExamRule.status == "ACTIVE",
            EducationExamRule.is_deleted.is_(False),
            EducationExamRuleSubject.is_deleted.is_(False),
        )
    )
    if rule_subject_id:
        return query.filter(EducationExamRuleSubject.id == rule_subject_id).first()
    if subject_type:
        return query.filter(EducationExamRuleSubject.subject_code == subject_type.strip().upper()).first()
    return None


def _normalize_id_card_no(value: str | None) -> str:
    """Normalize one identity card number for import matching."""
    return (value or "").strip().upper()


def _latest_import_arrangement(db: Session, order: COrder, student: Student, operator_id: int) -> EducationExamArrangement:
    """Return the latest arrangement for score import, creating the first attempt when missing."""
    item = (
        db.query(EducationExamArrangement)
        .filter(EducationExamArrangement.order_id == order.id)
        .order_by(
            EducationExamArrangement.round_no.desc(),
            EducationExamArrangement.payment_no.desc(),
            EducationExamArrangement.attempt_no.desc(),
            EducationExamArrangement.id.desc(),
        )
        .first()
    )
    if item is not None:
        return item
    item = EducationExamArrangement(
        order_id=order.id,
        student_id=student.id,
        round_no=1,
        payment_no=1,
        attempt_no=1,
        makeup_type="NORMAL",
        registration_status="SUBMITTED",
        is_shortlisted=True,
        shortlisted_at=datetime.now(UTC),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    return item


def _visible_orders_by_id_card_for_import(
    db: Session,
    current_user: UnifiedUser,
    work_type_id: int,
    id_card_numbers: set[str],
) -> dict[str, list[tuple[COrder, Student, Certificate]]]:
    """Return visible import candidate orders grouped by normalized identity card number."""
    if not id_card_numbers:
        return {}
    _, visible_user_ids = _get_scope_user_ids(db, current_user, LIFECYCLE_SCOPE_MODULE)
    query = (
        db.query(COrder, Student, Certificate)
        .join(Student, COrder.student_id == Student.id)
        .join(Certificate, COrder.certificate_id == Certificate.id)
        .filter(
            COrder.is_deleted.is_(False),
            Student.is_deleted.is_(False),
            Certificate.is_deleted.is_(False),
            Certificate.work_type_id == work_type_id,
            func.upper(func.trim(Student.id_card_no)).in_(sorted(id_card_numbers)),
            or_(COrder.order_effect_status.is_(None), COrder.order_effect_status == "VALID"),
        )
    )
    rows = _apply_order_scope(query, visible_user_ids).order_by(COrder.created_at.desc(), COrder.id.desc()).all()
    grouped: dict[str, list[tuple[COrder, Student, Certificate]]] = {}
    for order, student, certificate in rows:
        grouped.setdefault(_normalize_id_card_no(student.id_card_no), []).append((order, student, certificate))
    return grouped


def _import_subject_rows(
    row: LifecycleScoreImportRowRequest,
    rule_subject_by_code: dict[str, EducationExamRuleSubject],
) -> tuple[list[tuple[EducationExamRuleSubject, float]], list[str]]:
    """Validate and normalize subject scores for one import row."""
    subjects: list[tuple[EducationExamRuleSubject, float]] = []
    errors: list[str] = []
    seen_codes: set[str] = set()
    for item in row.subjects:
        subject_code = (item.subject_code or "").strip().upper()
        subject = rule_subject_by_code.get(subject_code)
        if subject is None:
            errors.append(f"科目【{item.subject_name or subject_code}】不属于当前工种考试规则")
            continue
        if subject_code in seen_codes:
            errors.append(f"科目【{subject.subject_name}】重复")
            continue
        seen_codes.add(subject_code)
        if item.score is None:
            continue
        subjects.append((subject, float(item.score)))
    if not subjects and not errors:
        errors.append("至少填写一个科目成绩")
    return subjects, errors


def get_lifecycle_score_import_template(db: Session, work_type_id: int) -> dict[str, Any]:
    """Return dynamic score import template columns for one non-fire lifecycle work type."""
    work_type = _work_type_or_none(db, work_type_id)
    if work_type is None:
        raise AppError("LIFECYCLE-SCORE-IMPORT-WORK-TYPE-NOT-FOUND", "工种不存在或已停用", 404)
    if _flow_type_for_work_type(work_type) == FIRE_OPERATOR_FLOW_TYPE:
        raise AppError("LIFECYCLE-SCORE-IMPORT-FIRE-NOT-SUPPORTED", "消防设施操作员成绩请使用同步成绩流程", 400)
    rule_subjects = _active_exam_rule_subjects_for_work_type(db, work_type.id)
    subjects = [
        {
            "subjectCode": item.subject_code,
            "subjectName": item.subject_name,
            "passScore": item.pass_score,
            "sort": item.sort,
        }
        for item in rule_subjects
    ]
    score_columns = ["成绩"] if len(subjects) == 1 else [item["subjectName"] for item in subjects]
    return {
        "workTypeId": work_type.id,
        "workTypeName": work_type.name,
        "subjectMode": "SINGLE" if len(subjects) <= 1 else "MULTI",
        "subjects": subjects,
        "columns": ["姓名", "身份证号", "考试时间", *score_columns],
    }


def import_lifecycle_exam_scores(
    db: Session,
    current_user: UnifiedUser,
    payload: LifecycleScoreImportRequest,
) -> dict[str, Any]:
    """Import exam scores for non-fire lifecycle work types."""
    work_type = _work_type_or_none(db, payload.work_type_id)
    if work_type is None:
        raise AppError("LIFECYCLE-SCORE-IMPORT-WORK-TYPE-NOT-FOUND", "工种不存在或已停用", 404)
    if _flow_type_for_work_type(work_type) == FIRE_OPERATOR_FLOW_TYPE:
        raise AppError("LIFECYCLE-SCORE-IMPORT-FIRE-NOT-SUPPORTED", "消防设施操作员成绩请使用同步成绩流程", 400)
    if not payload.rows:
        raise AppError("LIFECYCLE-SCORE-IMPORT-EMPTY", "请上传需要导入的成绩数据", 400)

    rule_subjects = _active_exam_rule_subjects_for_work_type(db, work_type.id)
    if not rule_subjects:
        raise AppError("LIFECYCLE-SCORE-IMPORT-RULE-SUBJECT-REQUIRED", "请先配置该工种启用中的考试规则科目", 400)
    rule_subject_by_code = {item.subject_code.strip().upper(): item for item in rule_subjects}
    id_card_numbers = {_normalize_id_card_no(row.id_card_no) for row in payload.rows if _normalize_id_card_no(row.id_card_no)}
    visible_orders = _visible_orders_by_id_card_for_import(db, current_user, work_type.id, id_card_numbers)
    result_rows: list[dict[str, Any]] = []
    success_order_ids: list[int] = []
    failed_summaries: list[dict[str, Any]] = []
    now = datetime.now(UTC)

    for row in payload.rows:
        row_no = row.row_no
        id_card_no = _normalize_id_card_no(row.id_card_no)
        base_result = {
            "rowNo": row_no,
            "studentName": _normalize_text(row.student_name),
            "idCardNo": id_card_no,
            "examTime": row.exam_time,
        }
        errors: list[str] = []
        if not id_card_no:
            errors.append("身份证号不能为空")
        try:
            exam_time = _parse_datetime(row.exam_time)
        except AppError:
            exam_time = None
            errors.append("考试时间格式不正确")
        if exam_time is None:
            errors.append("考试时间不能为空")
        subject_rows, subject_errors = _import_subject_rows(row, rule_subject_by_code)
        errors.extend(subject_errors)
        candidates = visible_orders.get(id_card_no, [])
        if id_card_no and not candidates:
            errors.append("未匹配到当前工种下有权限的有效订单")
        elif len(candidates) > 1:
            errors.append("匹配到多个有效订单，请先人工确认订单")
        if errors:
            reason = "；".join(errors)
            result_rows.append({**base_result, "status": "FAILED", "reason": reason, "subjects": []})
            failed_summaries.append({"rowNo": row_no, "idCardNo": id_card_no, "reason": reason})
            continue

        order, student, certificate = candidates[0]
        arrangement = _latest_import_arrangement(db, order, student, current_user.id)
        arrangement.student_id = student.id
        arrangement.is_shortlisted = True
        arrangement.shortlisted_at = arrangement.shortlisted_at or now
        arrangement.admission_exam_time = arrangement.admission_exam_time or exam_time
        arrangement.updated_by = current_user.id
        imported_subjects: list[dict[str, Any]] = []
        for subject, score_value in subject_rows:
            score = (
                db.query(EducationExamScore)
                .filter(
                    EducationExamScore.order_id == order.id,
                    EducationExamScore.round_no == arrangement.round_no,
                    EducationExamScore.payment_no == arrangement.payment_no,
                    EducationExamScore.attempt_no == arrangement.attempt_no,
                    EducationExamScore.subject_type == subject.subject_code,
                    EducationExamScore.legacy_exam_id.is_(None),
                )
                .first()
            )
            if score is None:
                score = EducationExamScore(
                    order_id=order.id,
                    student_id=student.id,
                    arrangement_id=arrangement.id,
                    created_by=current_user.id,
                )
                db.add(score)
            score.order_id = order.id
            score.student_id = student.id
            score.arrangement_id = arrangement.id
            score.round_no = arrangement.round_no
            score.payment_no = arrangement.payment_no
            score.attempt_no = arrangement.attempt_no
            score.makeup_type = _normalized_makeup_type(arrangement.round_no, arrangement.attempt_no, arrangement.makeup_type)
            score.rule_subject_id = subject.id
            score.subject_type = subject.subject_code
            score.subject_name = subject.subject_name
            score.score = score_value
            score.pass_status = _derive_subject_pass_status(score_value, subject.pass_score)
            score.exam_time = exam_time
            score.synced_at = now
            score.updated_by = current_user.id
            score.raw_snapshot = {
                "source": "lifecycle_score_import",
                "operatorId": current_user.id,
                "importRowNo": row_no,
                "workTypeId": work_type.id,
            }
            imported_subjects.append(
                {
                    "subjectCode": subject.subject_code,
                    "subjectName": subject.subject_name,
                    "score": score_value,
                    "passStatus": score.pass_status,
                    "passStatusName": PASS_STATUS_LABELS.get(score.pass_status, score.pass_status),
                }
            )
        db.flush()
        _refresh_order_exam_status(db, order)
        success_order_ids.append(order.id)
        result_rows.append(
            {
                **base_result,
                "studentName": student.student_name,
                "orderId": order.id,
                "orderNo": order.order_no,
                "status": "SUCCESS",
                "reason": "导入成功",
                "subjects": imported_subjects,
            }
        )

    db.commit()
    success_count = sum(1 for item in result_rows if item["status"] == "SUCCESS")
    failed_count = len(result_rows) - success_count
    set_audit_target("education_exam_scores", work_type.id, work_type.name)
    set_audit_content(f"导入【{work_type.name}】考试成绩，成功 {success_count} 条，失败 {failed_count} 条")
    set_audit_diff(
        {
            "workTypeId": work_type.id,
            "total": len(result_rows),
            "successCount": success_count,
            "failedCount": failed_count,
            "successOrderIds": sorted(set(success_order_ids)),
            "failedRows": failed_summaries[:20],
        }
    )
    return {
        "total": len(result_rows),
        "successCount": success_count,
        "failedCount": failed_count,
        "successOrderIds": sorted(set(success_order_ids)),
        "items": result_rows,
    }


def save_exam_scores(
    db: Session,
    current_user: UnifiedUser,
    order_id: int,
    payload: ExamScoreSaveRequest,
    operation_scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create, update or remove exam score records for one order."""
    scope = operation_scope or resolve_operation_data_scope(
        db,
        current_user,
        "education:exam-score:update",
        LIFECYCLE_SCOPE_MODULE,
    )
    visible_user_ids = _scope_visible_user_ids(db, current_user, scope)
    query = (
        db.query(COrder, Student, Certificate, WorkType)
        .join(Student, COrder.student_id == Student.id)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .filter(COrder.id == order_id, COrder.is_deleted.is_(False), Student.is_deleted.is_(False))
    )
    row = _apply_order_scope(
        query,
        visible_user_ids,
        scope.get("relatedUserFields"),
        scope.get("defaultUserField"),
    ).first()
    if row is None:
        raise AppError("EXAM-SCORE-NOT-FOUND", "考试成绩记录不存在或无权编辑", 404)
    order, student, certificate, _work_type = row
    incoming_ids: set[int] = set()
    changed_subjects: list[str] = []
    protected_fixed_keys: set[tuple[int, int, int, str]] = set()
    auto_filled_subjects: list[str] = []
    auto_status_subjects: list[str] = []
    deleted_attempt_keys = {
        (
            item.round_no,
            item.payment_no or item.round_no,
            item.attempt_no,
        )
        for item in payload.deleted_attempts
    }
    rule_subjects = _active_exam_rule_subjects_for_certificate(db, certificate)
    rule_subject_by_id = {item.id: item for item in rule_subjects}
    rule_subject_by_code = {item.subject_code: item for item in rule_subjects}
    existing_attempt_keys = {
        (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1)
        for item in _arrangements_for_orders(db, [order.id]).get(order.id, [])
    } | {
        (item.round_no or 1, item.payment_no or 1, item.attempt_no or 1)
        for item in _score_subjects_for_orders(db, [order.id]).get(order.id, [])
    }
    for batch in payload.batches:
        batch_payment_no = batch.payment_no or batch.round_no
        raw_makeup_type = (batch.makeup_type or "NORMAL").strip().upper()
        makeup_type = _normalized_makeup_type(batch.round_no, batch.attempt_no, batch.makeup_type)
        if makeup_type not in EXAM_MAKEUP_TYPES:
            raise AppError("EXAM-SCORE-MAKEUP-TYPE-INVALID", "考试类型不正确", 400)
        round_no, payment_no, attempt_no = _normalize_score_batch_numbers(
            existing_attempt_keys,
            batch.round_no,
            batch_payment_no,
            batch.attempt_no,
            makeup_type,
            raw_makeup_type in {"REAPPLY", "RETAKE"},
        )
        makeup_type = _normalized_makeup_type(round_no, attempt_no, makeup_type)
        existing_attempt_keys.add((round_no, payment_no, attempt_no))
        subject_payloads = list(batch.subjects)
        is_fixed_subject_attempt = makeup_type in FULL_SUBJECT_EXAM_TYPES or makeup_type == "MAKEUP"
        if is_fixed_subject_attempt:
            if not rule_subjects:
                raise AppError("EXAM-SCORE-RULE-SUBJECT-REQUIRED", "请先配置该工种启用中的考试规则科目", 400)
            fixed_subjects = (
                rule_subjects
                if makeup_type in FULL_SUBJECT_EXAM_TYPES
                else _previous_failed_rule_subjects(
                    db,
                    order.id,
                    round_no,
                    payment_no,
                    attempt_no,
                    rule_subject_by_code,
                )
            )
            if makeup_type == "MAKEUP" and not fixed_subjects:
                raise AppError("EXAM-SCORE-MAKEUP-SUBJECT-REQUIRED", "未找到上一次未通过科目，不能自动生成补考科目", 400)
            existing_payloads: dict[str, Any] = {}
            for subject_payload in subject_payloads:
                subject = rule_subject_by_id.get(_subject_payload_value(subject_payload, "rule_subject_id") or -1)
                subject_type = subject.subject_code if subject else (_subject_payload_value(subject_payload, "subject_type", "") or "").strip().upper()
                if subject_type:
                    existing_payloads[subject_type] = subject_payload
            subject_payloads = []
            for subject in fixed_subjects:
                payload_item = existing_payloads.get(subject.subject_code)
                if payload_item is None:
                    payload_item = {
                        "id": None,
                        "rule_subject_id": subject.id,
                        "subject_type": subject.subject_code,
                        "subject_name": subject.subject_name,
                        "score": None,
                        "pass_status": "UNKNOWN",
                        "exam_time": None,
                        "exam_time_period": None,
                        "remark": None,
                    }
                    auto_filled_subjects.append(f"第{round_no}批次第{attempt_no}次{subject.subject_name}")
                subject_payloads.append(payload_item)
                protected_fixed_keys.add((round_no, payment_no, attempt_no, subject.subject_code))
        for subject_payload in subject_payloads:
            pass_status = (_subject_payload_value(subject_payload, "pass_status", "UNKNOWN") or "UNKNOWN").strip().upper()
            if pass_status not in EXAM_PASS_STATUSES:
                raise AppError("EXAM-SCORE-PASS-STATUS-INVALID", "考试结果不正确", 400)
            rule_subject_id = _subject_payload_value(subject_payload, "rule_subject_id")
            payload_subject_type = _subject_payload_value(subject_payload, "subject_type")
            payload_subject_name = _subject_payload_value(subject_payload, "subject_name")
            subject = _exam_subject_by_payload(db, certificate, rule_subject_id, payload_subject_type)
            subject_type = subject.subject_code if subject else (payload_subject_type or "").strip().upper()
            subject_name = subject.subject_name if subject else _normalize_text(payload_subject_name)
            if not subject_type or not subject_name:
                raise AppError("EXAM-SCORE-SUBJECT-REQUIRED", "请选择考试科目", 400)
            score = _subject_payload_value(subject_payload, "score")
            exam_time = _parse_datetime(_subject_payload_value(subject_payload, "exam_time"))
            if is_fixed_subject_attempt:
                subject = rule_subject_by_code.get(subject_type)
                if subject is None:
                    raise AppError("EXAM-SCORE-RULE-SUBJECT-INVALID", "考试科目必须来自当前工种考试规则", 400)
                subject_type = subject.subject_code
                subject_name = subject.subject_name
                derived_status = _derive_subject_pass_status(score, subject.pass_score)
                if pass_status != derived_status:
                    auto_status_subjects.append(f"第{round_no}批次第{attempt_no}次{subject_name}")
                pass_status = derived_status
            item = None
            subject_payload_id = _subject_payload_value(subject_payload, "id")
            if subject_payload_id:
                item = (
                    db.query(EducationExamScore)
                    .filter(
                        EducationExamScore.id == subject_payload_id,
                        EducationExamScore.order_id == order.id,
                    )
                    .first()
                )
                if item is None:
                    raise AppError("EXAM-SCORE-ROW-NOT-FOUND", "考试科目记录不存在或无权编辑", 404)
            if item is None:
                item = (
                    db.query(EducationExamScore)
                    .filter(
                        EducationExamScore.order_id == order.id,
                        EducationExamScore.round_no == round_no,
                        EducationExamScore.attempt_no == attempt_no,
                        EducationExamScore.subject_type == subject_type,
                        EducationExamScore.legacy_exam_id.is_(None),
                    )
                    .first()
                )
            if item is None:
                arrangement = (
                    db.query(EducationExamArrangement)
                    .filter(
                        EducationExamArrangement.order_id == order.id,
                        EducationExamArrangement.round_no == round_no,
                        EducationExamArrangement.payment_no == payment_no,
                        EducationExamArrangement.attempt_no == attempt_no,
                    )
                    .order_by(EducationExamArrangement.updated_at.desc().nullslast(), EducationExamArrangement.id.desc())
                    .first()
                )
                if arrangement is None:
                    arrangement = EducationExamArrangement(
                        order_id=order.id,
                        student_id=student.id,
                        round_no=round_no,
                        payment_no=payment_no,
                        attempt_no=attempt_no,
                        makeup_type=makeup_type,
                        created_by=current_user.id,
                    )
                    db.add(arrangement)
                    db.flush()
                item = EducationExamScore(
                    order_id=order.id,
                    student_id=student.id,
                    arrangement_id=arrangement.id,
                    created_by=current_user.id,
                    raw_snapshot={"source": "manual"},
                )
                db.add(item)
            else:
                arrangement = (
                    db.query(EducationExamArrangement)
                    .filter(
                        EducationExamArrangement.order_id == order.id,
                        EducationExamArrangement.round_no == round_no,
                        EducationExamArrangement.payment_no == payment_no,
                        EducationExamArrangement.attempt_no == attempt_no,
                    )
                    .order_by(EducationExamArrangement.updated_at.desc().nullslast(), EducationExamArrangement.id.desc())
                    .first()
                )
            item.order_id = order.id
            item.student_id = student.id
            if arrangement is not None:
                arrangement.makeup_type = makeup_type
                arrangement.student_id = student.id
                arrangement.updated_by = current_user.id
                item.arrangement_id = arrangement.id
            item.round_no = round_no
            item.payment_no = payment_no
            item.attempt_no = attempt_no
            item.makeup_type = makeup_type
            item.rule_subject_id = subject.id if subject else rule_subject_id
            item.subject_type = subject_type
            item.subject_name = subject_name
            item.score = score
            item.pass_status = pass_status
            item.exam_time = exam_time
            item.exam_time_period = _normalize_text(_subject_payload_value(subject_payload, "exam_time_period"))
            if arrangement is not None and exam_time is not None:
                arrangement.is_shortlisted = True
                arrangement.shortlisted_at = arrangement.shortlisted_at or datetime.now(UTC)
            item.remark = _subject_payload_value(subject_payload, "remark")
            item.updated_by = current_user.id
            item.synced_at = datetime.now(UTC)
            item.raw_snapshot = {"source": "manual", "operatorId": current_user.id}
            db.flush()
            incoming_ids.add(item.id)
            changed_subjects.append(f"第{round_no}批次第{attempt_no}次{subject_name}")

    existing_score_ids = {
        row_id
        for (row_id,) in db.query(EducationExamScore.id)
        .filter(
            EducationExamScore.order_id == order.id,
        )
        .all()
    }
    protected_score_ids = {
        row_id
        for row_id, round_no, payment_no, attempt_no, subject_type, makeup_type in db.query(
            EducationExamScore.id,
            EducationExamScore.round_no,
            EducationExamScore.payment_no,
            EducationExamScore.attempt_no,
            EducationExamScore.subject_type,
            EducationExamScore.makeup_type,
        )
        .filter(EducationExamScore.order_id == order.id)
        .all()
        if (
            (round_no, payment_no, attempt_no) not in deleted_attempt_keys
            and
            makeup_type in EXAM_MAKEUP_TYPES
            and (subject_type in rule_subject_by_code or (round_no, payment_no, attempt_no, subject_type) in protected_fixed_keys)
        )
    }
    delete_ids = sorted(existing_score_ids - incoming_ids - protected_score_ids)
    if delete_ids:
        db.query(EducationExamScore).filter(EducationExamScore.id.in_(delete_ids)).delete(synchronize_session=False)
    if deleted_attempt_keys:
        db.query(EducationExamArrangement).filter(
            EducationExamArrangement.order_id == order.id,
            tuple_(
                EducationExamArrangement.round_no,
                EducationExamArrangement.payment_no,
                EducationExamArrangement.attempt_no,
            ).in_(deleted_attempt_keys),
            ~EducationExamArrangement.id.in_(
                db.query(EducationExamScore.arrangement_id)
                .filter(
                    EducationExamScore.order_id == order.id,
                    EducationExamScore.arrangement_id.isnot(None),
                )
            ),
        ).delete(synchronize_session=False)
    db.flush()
    _refresh_order_exam_status(db, order)
    db.commit()
    set_audit_target("education_exam_scores", order.id, student.student_name)
    set_audit_content(f"维护学员【{student.student_name}】考试信息")
    set_audit_diff(
        {
            "updatedSubjects": changed_subjects,
            "autoFilledSubjects": auto_filled_subjects,
            "autoStatusSubjects": auto_status_subjects,
            "protectedFixedSubjectIds": sorted(protected_score_ids),
            "deletedAttempts": [
                {"roundNo": round_no, "paymentNo": payment_no, "attemptNo": attempt_no}
                for round_no, payment_no, attempt_no in sorted(deleted_attempt_keys)
            ],
            "deletedScoreIds": delete_ids,
        }
    )
    return get_exam_score_detail(db, current_user, order.id)
