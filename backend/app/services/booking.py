import json
from datetime import date, datetime, time, timedelta
from typing import Any
from urllib.parse import quote

from sqlalchemy import String, and_, cast, exists, func, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.core.config import get_settings
from app.models.auth import (
    SystemConfig,
    SystemLog,
    UnifiedCompany,
    UnifiedDepartment,
    UnifiedPermission,
    UnifiedRole,
    UnifiedRolePermission,
    UnifiedUser,
    UnifiedUserRole,
    UnifiedUserWechatProfile,
)
from app.models.booking import (
    EducationAutoScheduleExcludeDate,
    EducationAutoScheduleRule,
    EducationAutoScheduleRuleSite,
    EducationAutoScheduleRuleTeacher,
    EducationBookingRecord,
    EducationClass,
    EducationClassAssignmentRecord,
    EducationClassRule,
    EducationClassRuleProduct,
    EducationClassRuleTeacher,
    EducationClassStudent,
    EducationSchedule,
    EducationScheduleStudent,
    EducationSite,
    StudentBookingEntitlement,
    StudentBookingEntitlementLog,
    EducationTeacher,
    EducationTeacherSite,
)
from app.models.business import COrder, Student
from app.models.certificate import Certificate
from app.models.education_lifecycle import EducationExamScore
from app.models.product import CourseProduct
from app.models.product import CourseProductSku, CourseSku
from app.services.operation_logs import serialize_operation_log
from app.services.crm import _get_scope_user_ids, _get_user_profile_map
from app.services.students import (
    STUDENT_SCOPE_MODULE,
    _apply_student_scope,
    _latest_order_map,
    _student_order_counts,
    serialize_student_list_item,
    student_order_preview_map,
)
from app.schemas.booking import (
    EducationAutoScheduleGenerateRequest,
    EducationAutoScheduleRuleCreateRequest,
    EducationAutoScheduleRuleUpdateRequest,
    EducationBookingBatchConfirmRequest,
    EducationBookingCreateRequest,
    EducationBookingHandleRequest,
    EducationClassCreateRequest,
    EducationClassAssignmentBatchAssignRequest,
    EducationClassAssignmentBatchConfirmRequest,
    EducationClassAssignmentBatchRetryRequest,
    EducationClassAssignmentBackfillRequest,
    EducationClassAssignmentIgnoreRequest,
    EducationClassPullStudentsRequest,
    EducationClassStudentImportConfirmRequest,
    EducationClassStudentImportRowRequest,
    EducationClassTransferStudentRequest,
    EducationClassRuleCreateRequest,
    EducationClassRuleUpdateRequest,
    EducationClassUpdateRequest,
    EducationScheduleConfirmRequest,
    EducationScheduleCreateRequest,
    EducationScheduleResetPendingRequest,
    EducationScheduleUpdateRequest,
    EducationSiteCreateRequest,
    EducationSiteUpdateRequest,
    EducationTeacherCreateRequest,
    EducationTeacherUpdateRequest,
    EducationTeachingPlanAttendanceRequest,
    EducationTeachingPlanImportStudentsRequest,
    EducationTeachingPlanPaperSheetRequest,
    EducationTeachingPlanPullStudentsRequest,
    EducationPublicScheduleSignRequest,
)

PRACTICAL_EXAM_SUBJECT_TYPES = {"LEARN", "PRACTICE", "SKILL"}

DEFAULT_MORNING_SIGN_START_TIME = time(7, 30)
DEFAULT_MORNING_SIGN_END_TIME = time(12, 0)
DEFAULT_AFTERNOON_SIGN_START_TIME = time(12, 1)
DEFAULT_AFTERNOON_SIGN_END_TIME = time(19, 0)
TEACHING_PLAN_VIEW_PERMISSIONS = {"education:teaching-plan:view", "education:teaching-service-plan:view"}

AUTO_SCHEDULE_RULE_PERMISSIONS = [
    ("education:teaching:group", "教学管理", "MENU", None, None, "product:menu", 16),
    ("education:teaching-plan:menu", "教学计划", "MENU", "/education/teaching-plans", "EducationTeachingPlanList", "education:teaching:group", 3),
    ("education:checkin:menu", "签到记录", "MENU", "/education/checkins", "EducationCheckinList", "education:teaching:group", 4),
    ("education:booking-record:menu", "预约记录", "MENU", "/education/bookings", "EducationBookingRecordList", "education:teaching:group", 5),
    ("education:teaching-plan:pull-students", "拉取上课学员", "BUTTON", None, None, "education:teaching-plan:menu", 1),
    ("education:teaching-plan:import-students", "导入上课学员", "BUTTON", None, None, "education:teaching-plan:menu", 2),
    ("education:teaching-plan:attendance", "登记出勤", "BUTTON", None, None, "education:teaching-plan:menu", 3),
    ("education:teaching-plan:upload-sheet", "上传纸质签到表", "BUTTON", None, None, "education:teaching-plan:menu", 4),
    ("education:teaching-plan:print", "打印签到表", "BUTTON", None, None, "education:teaching-plan:menu", 5),
    ("education:booking-record:create", "学员预约", "BUTTON", None, None, "education:booking-record:menu", 1),
    ("education:booking-record:confirm", "确认预约", "BUTTON", None, None, "education:booking-record:menu", 2),
    ("education:booking-record:cancel", "取消预约", "BUTTON", None, None, "education:booking-record:menu", 3),
    ("education:booking-record:reschedule-notice", "发送改约通知", "BUTTON", None, None, "education:booking-record:menu", 4),
    ("education:teaching-service:group", "教学服务", "MENU", None, None, "education:menu", 16),
    ("education:teaching-service-plan:menu", "教学计划", "MENU", "/education/teaching-service/teaching-plans", "EducationTeachingPlanList", "education:teaching-service:group", 1),
    ("education:teaching-service-checkin:menu", "签到记录", "MENU", "/education/teaching-service/checkins", "EducationCheckinList", "education:teaching-service:group", 2),
    ("education:teaching-service-plan:pull-students", "拉取上课学员", "BUTTON", None, None, "education:teaching-service-plan:menu", 1),
    ("education:teaching-service-plan:import-students", "导入上课学员", "BUTTON", None, None, "education:teaching-service-plan:menu", 2),
    ("education:teaching-service-plan:attendance", "登记出勤", "BUTTON", None, None, "education:teaching-service-plan:menu", 3),
    ("education:teaching-service-plan:upload-sheet", "上传纸质签到表", "BUTTON", None, None, "education:teaching-service-plan:menu", 4),
    ("education:teaching-service-plan:print", "打印签到表", "BUTTON", None, None, "education:teaching-service-plan:menu", 5),
    ("education:auto-schedule:menu", "自动排课管理", "MENU", "/education/auto-schedules", "EducationAutoScheduleList", "education:teaching:group", 2),
    ("education:auto-schedule:create", "新增自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 1),
    ("education:auto-schedule:update", "编辑自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 2),
    ("education:auto-schedule:delete", "删除自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 3),
    ("education:auto-schedule:generate", "生成自动排课计划", "BUTTON", None, None, "education:auto-schedule:menu", 4),
    ("education:auto-schedule:confirm", "确认排班", "BUTTON", None, None, "education:auto-schedule:menu", 5),
    ("education:auto-schedule:reset", "重置待确认排课", "BUTTON", None, None, "education:auto-schedule:menu", 6),
    ("education:class:group", "班级管理", "MENU", None, None, "education:menu", 17),
    ("education:class:menu", "班级列表", "MENU", "/education/classes", "EducationClassList", "education:class:group", 1),
    ("education:class:create", "新增班级", "BUTTON", None, None, "education:class:menu", 1),
    ("education:class:update", "编辑班级", "BUTTON", None, None, "education:class:menu", 2),
    ("education:class:student:add", "拉取班级学员", "BUTTON", None, None, "education:class:menu", 3),
    ("education:class:student:remove", "移除班级学员", "BUTTON", None, None, "education:class:menu", 4),
    ("education:class:student:transfer", "转出班级学员", "BUTTON", None, None, "education:class:menu", 5),
    ("education:class:student:import", "导入班级学员", "BUTTON", None, None, "education:class:menu", 6),
    ("education:class:student:export", "导出班级学员", "BUTTON", None, None, "education:class:menu", 7),
    ("education:class-rule:menu", "分班规则", "MENU", "/education/class-rules", "EducationClassRuleList", "education:class:group", 2),
    ("education:class-rule:create", "新增分班规则", "BUTTON", None, None, "education:class-rule:menu", 1),
    ("education:class-rule:update", "编辑分班规则", "BUTTON", None, None, "education:class-rule:menu", 2),
    ("education:class-rule:delete", "删除分班规则", "BUTTON", None, None, "education:class-rule:menu", 3),
    ("education:class-assignment:menu", "分班管理", "MENU", "/education/class-assignments", "EducationClassAssignmentList", "education:class:group", 3),
    ("education:class-assignment:retry", "重试自动分班", "BUTTON", None, None, "education:class-assignment:menu", 1),
    ("education:class-assignment:batch-assign", "班主任分配", "BUTTON", None, None, "education:class-assignment:menu", 2),
    ("education:class-assignment:batch-confirm", "确认接收分班", "BUTTON", None, None, "education:class-assignment:menu", 3),
    ("education:class-assignment:backfill", "补偿未分班订单", "BUTTON", None, None, "education:class-assignment:menu", 4),
]

CLASS_GENERATION_METHODS = {"MANUAL", "RULE", "SYSTEM"}
CLASS_STATUSES = {"ACTIVE", "DISABLED"}
CLASS_RULE_STATUSES = {"ACTIVE", "DISABLED"}
CLASS_ASSIGNMENT_STATUSES = {"SUCCESS", "FAILED", "IGNORED", "PENDING_CONFIRM"}
CLASS_STUDENT_IMPORT_HEADERS = ["学员名称", "身份证号", "证书名称"]
EDUCATION_CLASS_SCOPE_MODULE = "education:class:view"
OFFLINE_BOOKING_CATEGORY = "OFFLINE_BOOKING"
BOOKING_FREE_CANCEL_CONFIG_KEY = "education.booking.free_cancel_before_hours"
BOOKING_ACTIVE_ENTITLEMENT_STATUSES = {"ACTIVE"}


def is_offline_booking_sku(sku: CourseSku) -> bool:
    """Return whether one SKU grants offline booking entitlement."""
    return (
        sku.category == OFFLINE_BOOKING_CATEGORY
        or sku.delivery_template == OFFLINE_BOOKING_CATEGORY
        or sku.activation_rule_type == OFFLINE_BOOKING_CATEGORY
    )


def offline_booking_sku_filter() -> Any:
    """Return SQL conditions matching offline booking entitlement SKUs."""
    return or_(
        CourseSku.category == OFFLINE_BOOKING_CATEGORY,
        CourseSku.delivery_template == OFFLINE_BOOKING_CATEGORY,
        CourseSku.activation_rule_type == OFFLINE_BOOKING_CATEGORY,
    )

def _normalize_text(value: str | None) -> str | None:
    """Return trimmed text or None."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _json_text_ilike(column: Any, keyword: str) -> Any:
    """Return a cross-database fuzzy match condition for JSON text values."""
    escaped_keyword = json.dumps(keyword, ensure_ascii=True)[1:-1]
    conditions = [cast(column, String).ilike(f"%{keyword}%")]
    if escaped_keyword and escaped_keyword != keyword:
        conditions.append(cast(column, String).ilike(f"%{escaped_keyword}%"))
    return or_(*conditions)


def _serialize_time(value: datetime | None) -> str | None:
    """Serialize a datetime value for API responses."""
    return value.isoformat() if value else None


def _serialize_clock_time(value: time | None) -> str | None:
    """Serialize a clock time value as HH:mm:ss."""
    return value.isoformat() if value else None


def _certificate_short_name_from_course(course_name: str | None) -> str | None:
    """Infer certificate short name from an existing course name."""
    normalized = _normalize_text(course_name)
    if normalized is None:
        return None
    name_without_date = normalized.rsplit("-", 1)[0] if normalized.rsplit("-", 1)[-1].isdigit() else normalized
    return _normalize_text(name_without_date.split("-", 1)[0])


def _schedule_course_name(certificate_short_name: str, site_name: str, start_time: datetime) -> str:
    """Return schedule course name as certificate short name-site-yyyyMMdd."""
    short_name = _normalize_text(certificate_short_name)
    if short_name is None:
        raise AppError("EDU-SCHEDULE-CERTIFICATE-SHORT-NAME-001", "请选择证书简称", 400)
    normalized_site_name = _normalize_text(site_name)
    if normalized_site_name is None:
        raise AppError("EDU-SCHEDULE-SITE-REQUIRED-001", "请选择站点", 400)
    return f"{short_name}-{normalized_site_name}-{start_time.strftime('%Y%m%d')}"


def _auto_complete_past_confirmed_schedules(db: Session) -> int:
    """Mark confirmed schedules as completed after their end time has passed."""
    now = datetime.now()
    rows = (
        db.query(EducationSchedule)
        .filter(
            EducationSchedule.is_deleted.is_(False),
            EducationSchedule.status == "CONFIRMED",
            EducationSchedule.end_time < now,
        )
        .all()
    )
    for item in rows:
        item.status = "COMPLETED"
        db.add(item)
    if rows:
        db.commit()
    return len(rows)


def _public_frontend_base_url() -> str:
    """Return configured public frontend base URL for QR sign links."""
    return get_settings().public_frontend_base_url.rstrip("/")


def _public_schedule_sign_url(schedule_id: int) -> str:
    """Return the public student sign-in page URL for one schedule."""
    return f"{_public_frontend_base_url()}/public/education/schedules/{schedule_id}/sign"


def _normalize_schedule_sign_windows(payload: EducationScheduleCreateRequest | EducationScheduleUpdateRequest) -> dict[str, time]:
    """Return validated morning and afternoon sign-in windows from request payload."""
    windows = {
        "morning_sign_start_time": payload.morning_sign_start_time,
        "morning_sign_end_time": payload.morning_sign_end_time,
        "afternoon_sign_start_time": payload.afternoon_sign_start_time,
        "afternoon_sign_end_time": payload.afternoon_sign_end_time,
    }
    if windows["morning_sign_end_time"] <= windows["morning_sign_start_time"]:
        raise AppError("EDU-SCHEDULE-MORNING-SIGN-WINDOW-001", "上午签到结束时间必须晚于开始时间", 400)
    if windows["afternoon_sign_end_time"] <= windows["afternoon_sign_start_time"]:
        raise AppError("EDU-SCHEDULE-AFTERNOON-SIGN-WINDOW-001", "下午签到结束时间必须晚于开始时间", 400)
    return windows


def serialize_site(item: EducationSite) -> dict[str, Any]:
    """Serialize one education site row."""
    return {
        "id": item.id,
        "companyId": item.company_id,
        "companyName": item.company_name_snapshot,
        "siteCode": item.site_code,
        "siteName": item.site_name,
        "siteType": item.site_type,
        "contactPerson": item.contact_person,
        "contactPhone": item.contact_phone,
        "address": item.address,
        "capacity": item.capacity,
        "sort": item.sort,
        "status": item.status,
        "isDefault": item.is_default,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def serialize_schedule(item: EducationSchedule) -> dict[str, Any]:
    """Serialize one education schedule row."""
    teacher_ids = item.teacher_ids or ([item.teacher_id] if item.teacher_id is not None else [])
    teacher_names = item.teacher_names or ([item.teacher_name] if item.teacher_name else [])
    display_teacher_name = "、".join(teacher_names) if teacher_names else item.teacher_name
    return {
        "id": item.id,
        "courseName": item.course_name,
        "certificateShortName": item.certificate_short_name or _certificate_short_name_from_course(item.course_name),
        "courseType": item.course_type,
        "teacherId": item.teacher_id,
        "teacherName": display_teacher_name,
        "teacherIds": teacher_ids,
        "teacherNames": teacher_names,
        "siteId": item.site_id,
        "siteName": item.site_name,
        "startTime": _serialize_time(item.start_time),
        "endTime": _serialize_time(item.end_time),
        "morningSignStartTime": _serialize_clock_time(item.morning_sign_start_time),
        "morningSignEndTime": _serialize_clock_time(item.morning_sign_end_time),
        "afternoonSignStartTime": _serialize_clock_time(item.afternoon_sign_start_time),
        "afternoonSignEndTime": _serialize_clock_time(item.afternoon_sign_end_time),
        "capacity": item.capacity,
        "bookedCount": item.booked_count,
        "status": item.status,
        "paperSignSheetFiles": item.paper_sign_sheet_files or [],
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def _schedule_student_stats(rows: list[EducationScheduleStudent]) -> dict[str, int | float]:
    """Return schedule student attendance counters."""
    pulled_count = len(rows)
    attended_count = len([item for item in rows if item.attendance_status == "ATTENDED"])
    attendance_rate = round(attended_count * 100 / pulled_count, 1) if pulled_count else 0
    return {"pulledCount": pulled_count, "attendedCount": attended_count, "attendanceRate": attendance_rate}


def _student_qr_code_url(schedule_id: int) -> str:
    """Return a stable QR image URL for one schedule sign-in page."""
    sign_url = quote(_public_schedule_sign_url(schedule_id), safe="")
    return f"https://api.qrserver.com/v1/create-qr-code/?size=180x180&data={sign_url}"


def serialize_teaching_plan(item: EducationSchedule, rows: list[EducationScheduleStudent] | None = None) -> dict[str, Any]:
    """Serialize one teaching plan list row."""
    student_rows = rows or []
    result = serialize_schedule(item)
    result.update(
        {
            **_schedule_student_stats(student_rows),
            "signQRCodeUrl": _student_qr_code_url(item.id),
            "signUrl": _public_schedule_sign_url(item.id),
        }
    )
    return result


def serialize_public_schedule_signing(item: EducationSchedule) -> dict[str, Any]:
    """Serialize public schedule sign-in course information."""
    teacher_names = item.teacher_names or ([item.teacher_name] if item.teacher_name else [])
    return {
        "id": item.id,
        "courseName": item.course_name,
        "certificateShortName": item.certificate_short_name or _certificate_short_name_from_course(item.course_name),
        "courseType": item.course_type,
        "teacherName": "、".join(teacher_names) if teacher_names else item.teacher_name,
        "teacherNames": teacher_names,
        "siteName": item.site_name,
        "startTime": _serialize_time(item.start_time),
        "endTime": _serialize_time(item.end_time),
        "morningSignStartTime": _serialize_clock_time(item.morning_sign_start_time),
        "morningSignEndTime": _serialize_clock_time(item.morning_sign_end_time),
        "afternoonSignStartTime": _serialize_clock_time(item.afternoon_sign_start_time),
        "afternoonSignEndTime": _serialize_clock_time(item.afternoon_sign_end_time),
        "status": item.status,
    }


def serialize_schedule_student(
    item: EducationScheduleStudent,
    order_teacher_map: dict[int, dict[str, Any] | None] | None = None,
    order_map: dict[int, COrder] | None = None,
    class_map: dict[int, EducationClass] | None = None,
    student_id_card_map: dict[int, str | None] | None = None,
) -> dict[str, Any]:
    """Serialize one schedule student row."""
    teacher = (order_teacher_map or {}).get(item.student_id)
    order = (order_map or {}).get(item.student_id)
    class_item = (class_map or {}).get(item.student_id)
    return {
        "id": item.id,
        "scheduleId": item.schedule_id,
        "studentId": item.student_id,
        "studentName": item.student_name,
        "phone": item.phone,
        "idCardNo": (student_id_card_map or {}).get(item.student_id),
        "studentNo": item.student_no,
        "productName": order.product_name if order else None,
        "classId": class_item.id if class_item else None,
        "className": class_item.class_name if class_item else None,
        "academicTeacherId": teacher.get("id") if teacher else None,
        "academicTeacherName": teacher.get("name") if teacher else None,
        "attendanceStatus": item.attendance_status,
        "morningSignTime": _serialize_time(item.morning_sign_time),
        "afternoonSignTime": _serialize_time(item.afternoon_sign_time),
        "signSource": item.sign_source,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def _schedule_student_order_teacher_map(db: Session, student_ids: list[int]) -> dict[int, dict[str, Any] | None]:
    """Return latest order academic teacher summaries keyed by student id."""
    order_map = _latest_student_order_map(db, student_ids)
    teacher_ids = {order.teacher_id for order in order_map.values() if order.teacher_id}
    user_map = {
        user.id: user
        for user in db.query(UnifiedUser)
        .filter(UnifiedUser.id.in_(teacher_ids or {-1}), UnifiedUser.is_deleted.is_(False))
        .all()
    }
    result: dict[int, dict[str, Any] | None] = {}
    for student_id, order in order_map.items():
        teacher_id = order.teacher_id
        if teacher_id is None:
            result[student_id] = None
            continue
        user = user_map.get(teacher_id)
        result[student_id] = {
            "id": teacher_id,
            "name": (user.real_name if user else None) or (user.username if user else None),
        }
    return result


def _schedule_student_class_map(db: Session, student_ids: list[int]) -> dict[int, EducationClass]:
    """Return latest active assigned class keyed by student id."""
    if not student_ids:
        return {}
    rows = (
        db.query(EducationClassStudent, EducationClass)
        .join(EducationClass, EducationClass.id == EducationClassStudent.class_id)
        .filter(
            EducationClassStudent.student_id.in_(student_ids),
            EducationClassStudent.is_deleted.is_(False),
            EducationClassStudent.status == "ACTIVE",
            EducationClass.is_deleted.is_(False),
            EducationClass.status == "ACTIVE",
        )
        .order_by(EducationClassStudent.student_id.asc(), EducationClassStudent.joined_at.desc(), EducationClassStudent.id.desc())
        .all()
    )
    result: dict[int, EducationClass] = {}
    for class_student, class_item in rows:
        if class_student.student_id not in result:
            result[class_student.student_id] = class_item
    return result


def _schedule_student_id_card_map(db: Session, student_ids: list[int]) -> dict[int, str | None]:
    """Return student ID-card numbers keyed by student ID for schedule detail rows."""
    if not student_ids:
        return {}
    rows = (
        db.query(Student.id, Student.id_card_no)
        .filter(Student.id.in_(student_ids), Student.is_deleted.is_(False))
        .all()
    )
    return {student_id: id_card_no for student_id, id_card_no in rows}


def serialize_checkin_record(item: EducationScheduleStudent, schedule: EducationSchedule) -> dict[str, Any]:
    """Serialize one teaching plan check-in record row."""
    sign_date = (item.afternoon_sign_time or item.morning_sign_time or schedule.start_time).date()
    return {
        **serialize_schedule_student(item),
        "recordNo": f"CK{sign_date.strftime('%Y%m%d')}{item.id:04d}",
        "courseName": schedule.course_name,
        "certificateShortName": schedule.certificate_short_name or _certificate_short_name_from_course(schedule.course_name),
        "courseType": schedule.course_type,
        "teacherId": schedule.teacher_id,
        "teacherName": schedule.teacher_name,
        "teacherIds": schedule.teacher_ids or ([schedule.teacher_id] if schedule.teacher_id is not None else []),
        "teacherNames": schedule.teacher_names or ([schedule.teacher_name] if schedule.teacher_name else []),
        "siteId": schedule.site_id,
        "siteName": schedule.site_name,
        "startTime": _serialize_time(schedule.start_time),
        "endTime": _serialize_time(schedule.end_time),
        "scheduleStatus": schedule.status,
    }


def serialize_booking_record(item: EducationBookingRecord, schedule: EducationSchedule | None = None) -> dict[str, Any]:
    """Serialize one education booking record row."""
    capacity_status = _booking_capacity_status(schedule) if schedule is not None else item.capacity_status
    return {
        "id": item.id,
        "scheduleId": item.schedule_id,
        "studentId": item.student_id,
        "studentName": item.student_name,
        "phone": item.phone,
        "studentNo": item.student_no,
        "courseName": item.course_name,
        "certificateShortName": item.certificate_short_name,
        "courseType": item.course_type,
        "teacherId": item.teacher_id,
        "teacherName": item.teacher_name,
        "teacherIds": item.teacher_ids or ([item.teacher_id] if item.teacher_id is not None else []),
        "teacherNames": item.teacher_names or ([item.teacher_name] if item.teacher_name else []),
        "siteId": item.site_id,
        "siteName": item.site_name,
        "startTime": _serialize_time(item.start_time),
        "endTime": _serialize_time(item.end_time),
        "status": item.status,
        "entitlementId": item.entitlement_id,
        "freezeLogId": item.freeze_log_id,
        "consumeLogId": item.consume_log_id,
        "releaseLogId": item.release_log_id,
        "bookingCostCount": item.booking_cost_count,
        "cancelDeadlineAt": _serialize_time(item.cancel_deadline_at),
        "cancelPolicySnapshot": item.cancel_policy_snapshot,
        "approvalMode": item.approval_mode,
        "entitlementStatus": item.entitlement_status,
        "capacityStatus": capacity_status,
        "siteStatus": item.site_status,
        "submittedAt": _serialize_time(item.submitted_at),
        "confirmedAt": _serialize_time(item.confirmed_at),
        "canceledAt": _serialize_time(item.canceled_at),
        "rejectedAt": _serialize_time(item.rejected_at),
        "rejectedBy": item.rejected_by,
        "rejectReason": item.reject_reason,
        "handledBy": item.handled_by,
        "handledAt": _serialize_time(item.handled_at),
        "rescheduleNoticeSentAt": _serialize_time(item.reschedule_notice_sent_at),
        "rescheduleSnapshot": item.reschedule_snapshot,
        "handleRemark": item.handle_remark,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def _build_booking_reschedule_snapshot(
    item: EducationBookingRecord,
    target_schedule: EducationSchedule,
    rescheduled_at: datetime,
    handle_remark: str | None,
) -> dict[str, Any]:
    """Build a JSON snapshot of booking information before rescheduling."""
    return {
        "before": {
            "scheduleId": item.schedule_id,
            "courseName": item.course_name,
            "certificateShortName": item.certificate_short_name,
            "courseType": item.course_type,
            "teacherId": item.teacher_id,
            "teacherName": item.teacher_name,
            "teacherIds": item.teacher_ids or ([item.teacher_id] if item.teacher_id is not None else []),
            "teacherNames": item.teacher_names or ([item.teacher_name] if item.teacher_name else []),
            "siteId": item.site_id,
            "siteName": item.site_name,
            "startTime": _serialize_time(item.start_time),
            "endTime": _serialize_time(item.end_time),
            "capacityStatus": item.capacity_status,
            "siteStatus": item.site_status,
        },
        "targetScheduleId": target_schedule.id,
        "rescheduledAt": _serialize_time(rescheduled_at),
        "handleRemark": handle_remark,
    }


def _latest_student_order_map(db: Session, student_ids: list[int]) -> dict[int, COrder]:
    """Return latest active student orders grouped by student ID."""
    if not student_ids:
        return {}
    rows = (
        db.query(COrder)
        .filter(COrder.student_id.in_(student_ids), COrder.is_deleted.is_(False))
        .order_by(COrder.student_id.asc(), COrder.created_at.desc(), COrder.id.desc())
        .all()
    )
    result: dict[int, COrder] = {}
    for row in rows:
        if row.student_id is not None and row.student_id not in result:
            result[row.student_id] = row
    return result


def _schedule_student_lesson_counts(db: Session, student_ids: list[int], before_time: datetime | None = None) -> dict[int, int]:
    """Return confirmed or completed lesson counts for selected students."""
    if not student_ids:
        return {}
    query = (
        db.query(EducationScheduleStudent.student_id, EducationScheduleStudent.id)
        .join(EducationSchedule, EducationSchedule.id == EducationScheduleStudent.schedule_id)
        .filter(
            EducationScheduleStudent.student_id.in_(student_ids),
            EducationScheduleStudent.is_deleted.is_(False),
            EducationSchedule.is_deleted.is_(False),
            EducationSchedule.status.in_(["CONFIRMED", "COMPLETED"]),
        )
    )
    if before_time is not None:
        query = query.filter(EducationSchedule.start_time <= before_time)
    result: dict[int, int] = {}
    for student_id, _row_id in query.all():
        result[student_id] = result.get(student_id, 0) + 1
    return result


def _latest_practice_exam_map(db: Session, order_ids: list[int]) -> dict[int, str]:
    """Return latest practical exam date text grouped by order ID."""
    if not order_ids:
        return {}
    rows = (
        db.query(EducationExamScore.order_id, func.max(EducationExamScore.exam_time))
        .filter(
            EducationExamScore.order_id.in_(order_ids),
            EducationExamScore.exam_time.is_not(None),
            func.upper(EducationExamScore.subject_type).in_(PRACTICAL_EXAM_SUBJECT_TYPES),
        )
        .group_by(EducationExamScore.order_id)
        .all()
    )
    result: dict[int, str] = {}
    for order_id, exam_time in rows:
        if order_id is not None and exam_time:
            result[order_id] = exam_time.date().isoformat()
    return result


def serialize_schedule_student_print_row(
    item: EducationScheduleStudent,
    *,
    order: COrder | None = None,
    lesson_count: int = 0,
    latest_practice_exam: str | None = None,
) -> dict[str, Any]:
    """Serialize one printable sign sheet student row."""
    professional_type = order.certificate_name or order.product_name if order else None
    return {
        **serialize_schedule_student(item),
        "professionalType": professional_type,
        "academicTeacher": order.teacher_id if order else None,
        "academicTeacherName": None,
        "latestPracticeExam": latest_practice_exam,
        "lessonCount": lesson_count,
    }


def _schedule_student_display_payload(
    db: Session,
    schedule_id: int,
    row: EducationScheduleStudent,
) -> dict[str, Any]:
    """Return one schedule student's display order and printable subject text."""
    rows = _schedule_student_map(db, [schedule_id]).get(schedule_id, [])
    order_map = _latest_student_order_map(db, [item.student_id for item in rows])
    display_index = next((index + 1 for index, item in enumerate(rows) if item.id == row.id), None)
    order = order_map.get(row.student_id)
    return {
        "studentIndex": display_index,
        "studentName": row.student_name,
        "professionalType": (order.certificate_name or order.product_name) if order else None,
    }


def _serialize_teacher_site(item: EducationTeacherSite) -> dict[str, Any]:
    """Serialize one teacher teaching site row."""
    return {"siteId": item.site_id, "siteName": item.site_name}


def serialize_teacher(item: EducationTeacher, sites: list[EducationTeacherSite] | None = None) -> dict[str, Any]:
    """Serialize one education teacher row."""
    site_items = sites if sites is not None else []
    return {
        "id": item.id,
        "teacherName": item.teacher_name,
        "teacherType": item.teacher_type,
        "userId": item.user_id,
        "phone": item.phone,
        "avatarUrl": item.avatar_url,
        "subjects": item.subjects or [],
        "sites": [_serialize_teacher_site(site) for site in site_items],
        "siteIds": [site.site_id for site in site_items],
        "courseCount": item.course_count,
        "studentCount": item.student_count,
        "rating": float(item.rating) if item.rating is not None else None,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def _serialize_auto_schedule_site(item: EducationAutoScheduleRuleSite) -> dict[str, Any]:
    """Serialize one auto schedule rule site row."""
    return {"siteId": item.site_id, "siteName": item.site_name}


def _serialize_auto_schedule_teacher(item: EducationAutoScheduleRuleTeacher) -> dict[str, Any]:
    """Serialize one auto schedule rule teacher row."""
    return {"teacherId": item.teacher_id, "teacherName": item.teacher_name, "userId": item.user_id}


def _serialize_auto_schedule_exclude_date(item: EducationAutoScheduleExcludeDate) -> dict[str, Any]:
    """Serialize one auto schedule rule exclude date row."""
    return {"date": item.exclude_date.isoformat(), "reason": item.reason}


def serialize_auto_schedule_rule(
    item: EducationAutoScheduleRule,
    sites: list[EducationAutoScheduleRuleSite] | None = None,
    teachers: list[EducationAutoScheduleRuleTeacher] | None = None,
    exclude_dates: list[EducationAutoScheduleExcludeDate] | None = None,
) -> dict[str, Any]:
    """Serialize one auto schedule rule row."""
    site_items = sites or []
    teacher_items = teachers or []
    exclude_date_items = exclude_dates or []
    return {
        "id": item.id,
        "ruleCode": item.rule_code,
        "ruleName": item.rule_name,
        "courseName": item.course_name,
        "certificateShortName": item.certificate_short_name or _certificate_short_name_from_course(item.course_name),
        "courseType": item.course_type,
        "sites": [_serialize_auto_schedule_site(row) for row in site_items],
        "siteIds": [row.site_id for row in site_items],
        "teachers": [_serialize_auto_schedule_teacher(row) for row in teacher_items],
        "teacherIds": [row.teacher_id for row in teacher_items],
        "scheduleTimeSlots": item.schedule_time_slots or [],
        "includeWeekends": item.include_weekends,
        "includeHolidays": item.include_holidays,
        "holidayDates": item.holiday_dates or [],
        "excludeDates": [_serialize_auto_schedule_exclude_date(row) for row in exclude_date_items],
        "capacity": item.capacity,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def serialize_class(item: EducationClass, head_teacher_wechat_qr_code_url: str | None = None) -> dict[str, Any]:
    """Serialize one education class row."""
    return {
        "id": item.id,
        "className": item.class_name,
        "classNo": item.class_no,
        "generationMethod": item.generation_method,
        "ruleId": item.rule_id,
        "certificateId": item.certificate_id,
        "productId": item.product_id,
        "headTeacherId": item.head_teacher_id,
        "headTeacherName": item.head_teacher_name,
        "headTeacherWechatQrCodeUrl": head_teacher_wechat_qr_code_url,
        "studentCount": item.student_count,
        "capacity": item.capacity,
        "autoAssignEnabled": item.auto_assign_enabled,
        "sourceOrderId": item.source_order_id,
        "sourceBatchNo": item.source_batch_no,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def serialize_class_student(item: EducationClassStudent) -> dict[str, Any]:
    """Serialize one education class student row."""
    return {
        "id": item.id,
        "classId": item.class_id,
        "studentId": item.student_id,
        "orderId": item.order_id,
        "productId": item.product_id,
        "productName": item.product_name_snapshot,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name_snapshot,
        "studentName": item.student_name_snapshot,
        "phone": item.phone_snapshot,
        "joinedAt": _serialize_time(item.joined_at),
        "joinMethod": item.join_method,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def _serialize_class_student_with_order_teacher(
    item: EducationClassStudent,
    order_teacher_map: dict[int, dict[str, Any] | None],
    student_id_card_map: dict[int, str | None],
) -> dict[str, Any]:
    """Serialize one class student row with the head teacher currently assigned to its order."""
    data = serialize_class_student(item)
    teacher = order_teacher_map.get(item.order_id or -1)
    data["orderHeadTeacherId"] = teacher.get("id") if teacher else None
    data["orderHeadTeacherName"] = teacher.get("name") if teacher else None
    data["idCardNo"] = student_id_card_map.get(item.student_id)
    return data


def _class_student_order_teacher_map(db: Session, students: list[EducationClassStudent]) -> dict[int, dict[str, Any] | None]:
    """Return current order head-teacher summaries keyed by order id for class student rows."""
    order_ids = sorted({row.order_id for row in students if row.order_id})
    if not order_ids:
        return {}
    orders = db.query(COrder).filter(COrder.id.in_(order_ids), COrder.is_deleted.is_(False)).all()
    class_ids = {order.teaching_class_id for order in orders if order.teaching_class_id}
    class_map = {
        item.id: item
        for item in db.query(EducationClass)
        .filter(EducationClass.id.in_(class_ids or {-1}), EducationClass.is_deleted.is_(False))
        .all()
    }
    teacher_ids: set[int] = set()
    teacher_seed: dict[int, tuple[int | None, str | None]] = {}
    for order in orders:
        teacher_id = order.teacher_id
        teacher_name: str | None = None
        class_item = class_map.get(order.teaching_class_id)
        if class_item is not None:
            teacher_id = teacher_id or class_item.head_teacher_id
            teacher_name = class_item.head_teacher_name
        teacher_seed[order.id] = (teacher_id, teacher_name)
        if teacher_id is not None:
            teacher_ids.add(teacher_id)
    user_map = {
        item.id: item
        for item in db.query(UnifiedUser)
        .filter(UnifiedUser.id.in_(teacher_ids or {-1}), UnifiedUser.is_deleted.is_(False))
        .all()
    }
    result: dict[int, dict[str, Any] | None] = {}
    for order_id, (teacher_id, teacher_name) in teacher_seed.items():
        if teacher_id is None:
            result[order_id] = None
            continue
        user = user_map.get(teacher_id)
        result[order_id] = {
            "id": teacher_id,
            "name": teacher_name or (user.real_name if user else None) or (user.username if user else None),
        }
    return result


def _class_student_id_card_map(db: Session, students: list[EducationClassStudent]) -> dict[int, str | None]:
    """Return student ID-card numbers keyed by student id for class student rows."""
    student_ids = sorted({row.student_id for row in students if row.student_id})
    if not student_ids:
        return {}
    rows = (
        db.query(Student.id, Student.id_card_no)
        .filter(Student.id.in_(student_ids), Student.is_deleted.is_(False))
        .all()
    )
    return {student_id: id_card_no for student_id, id_card_no in rows}


def _serialize_class_rule_product(item: EducationClassRuleProduct) -> dict[str, Any]:
    """Serialize one class rule product relation."""
    return {"id": item.id, "productId": item.product_id, "productName": item.product_name_snapshot}


def _serialize_class_rule_teacher(item: EducationClassRuleTeacher) -> dict[str, Any]:
    """Serialize one class rule head teacher relation."""
    return {
        "id": item.id,
        "teacherId": item.teacher_id,
        "teacherName": item.teacher_name_snapshot,
        "weight": item.weight,
    }


def serialize_class_rule(
    item: EducationClassRule,
    products: list[EducationClassRuleProduct] | None = None,
    teachers: list[EducationClassRuleTeacher] | None = None,
) -> dict[str, Any]:
    """Serialize one education class rule row."""
    product_items = products or []
    teacher_items = teachers or []
    return {
        "id": item.id,
        "ruleName": item.rule_name,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name_snapshot,
        "products": [_serialize_class_rule_product(row) for row in product_items],
        "productIds": [row.product_id for row in product_items],
        "productCount": len(product_items),
        "teachers": [_serialize_class_rule_teacher(row) for row in teacher_items],
        "defaultCapacity": item.default_capacity,
        "assignmentCursor": item.assignment_cursor,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def serialize_class_assignment_record(
    item: EducationClassAssignmentRecord,
    student_id_card_map: dict[int, str | None] | None = None,
) -> dict[str, Any]:
    """Serialize one automatic class assignment record."""
    return {
        "id": item.id,
        "orderId": item.order_id,
        "orderNo": item.order_no,
        "studentId": item.student_id,
        "studentName": item.student_name_snapshot,
        "phone": item.phone_snapshot,
        "idCardNo": (student_id_card_map or {}).get(item.student_id or -1),
        "productId": item.product_id,
        "productName": item.product_name_snapshot,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name_snapshot,
        "ruleId": item.rule_id,
        "ruleName": item.rule_name_snapshot,
        "classId": item.class_id,
        "className": item.class_name_snapshot,
        "headTeacherId": item.head_teacher_id,
        "headTeacherName": item.head_teacher_name_snapshot,
        "status": item.status,
        "failureReason": item.failure_reason,
        "retryCount": item.retry_count,
        "handledBy": item.handled_by,
        "handledAt": _serialize_time(item.handled_at),
        "source": item.source,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def _apply_class_assignment_scope(query, visible_user_ids: set[int] | None):
    """Apply related-user data scope to assignment records."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(EducationClassAssignmentRecord.id.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    return query.filter(
        or_(
            EducationClassAssignmentRecord.head_teacher_id.in_(sorted_ids),
            EducationClassAssignmentRecord.created_by.in_(sorted_ids),
        )
    )


def get_class_assignment_stats(
    db: Session,
    *,
    accessible_scopes: set[str] | None = None,
    current_user: UnifiedUser | None = None,
) -> dict[str, int]:
    """Return automatic class assignment counters limited to authorized views."""
    base = db.query(EducationClassAssignmentRecord).filter(EducationClassAssignmentRecord.is_deleted.is_(False))
    if current_user is not None:
        _, visible_user_ids = _get_scope_user_ids(db, current_user, EDUCATION_CLASS_SCOPE_MODULE)
        base = _apply_class_assignment_scope(base, visible_user_ids)
    can_access = lambda scope: accessible_scopes is None or scope in accessible_scopes
    failed_count = base.filter(EducationClassAssignmentRecord.status == "FAILED").count() if can_access("PENDING") else 0
    pending_confirm_count = base.filter(EducationClassAssignmentRecord.status == "PENDING_CONFIRM").count() if can_access("PENDING_CONFIRM") else 0
    success_count = base.filter(EducationClassAssignmentRecord.status == "SUCCESS").count() if can_access("ASSIGNED") else 0
    ignored_count = base.filter(EducationClassAssignmentRecord.status == "IGNORED").count() if can_access("ASSIGNED") else 0
    today_start = datetime.combine(date.today(), time.min)
    today_end = datetime.combine(date.today(), time.max)
    today_head_teacher_assigned_count = base.filter(
        EducationClassAssignmentRecord.status.in_(["SUCCESS", "IGNORED"]),
        EducationClassAssignmentRecord.head_teacher_id.is_not(None),
        EducationClassAssignmentRecord.handled_at >= today_start,
        EducationClassAssignmentRecord.handled_at <= today_end,
    ).count() if can_access("ASSIGNED") else 0
    return {
        "pendingCount": failed_count,
        "pendingConfirmCount": pending_confirm_count,
        "autoAssignedCount": success_count,
        "manualAssignedCount": ignored_count,
        "todayHeadTeacherAssignedCount": today_head_teacher_assigned_count,
        "totalCount": failed_count + pending_confirm_count + success_count + ignored_count,
    }


def _parse_assignment_time_boundary(value: str | None) -> datetime | None:
    """Parse an optional assignment time boundary from request query text."""
    normalized = _normalize_text(value)
    if not normalized:
        return None
    return datetime.fromisoformat(normalized.replace("Z", "+00:00"))


def list_class_head_teacher_options(
    db: Session,
    *,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[UnifiedUser], int]:
    """List active users that own an active education role for class head-teacher selectors."""
    query = (
        db.query(UnifiedUser)
        .join(UnifiedUserRole, UnifiedUserRole.user_id == UnifiedUser.id)
        .join(UnifiedRole, UnifiedRole.id == UnifiedUserRole.role_id)
        .filter(
            UnifiedUser.is_deleted.is_(False),
            UnifiedUser.status == "ACTIVE",
            UnifiedRole.is_deleted.is_(False),
            UnifiedRole.status == "ACTIVE",
            UnifiedRole.name.ilike("%教务%"),
        )
        .distinct()
    )
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                UnifiedUser.real_name.ilike(like),
                UnifiedUser.username.ilike(like),
                UnifiedUser.phone.ilike(like),
                UnifiedUser.email.ilike(like),
            )
        )
    total = query.count()
    rows = query.order_by(UnifiedUser.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    return rows, total


def _get_site_or_404(db: Session, site_id: int) -> EducationSite:
    """Return one active site by ID or raise an error."""
    item = (
        db.query(EducationSite)
        .filter(EducationSite.id == site_id, EducationSite.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDU-SITE-NOT-FOUND-001", "站点不存在", 404)
    return item


def _get_schedule_or_404(db: Session, schedule_id: int) -> EducationSchedule:
    """Return one schedule by ID or raise an error."""
    item = (
        db.query(EducationSchedule)
        .filter(EducationSchedule.id == schedule_id, EducationSchedule.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDU-SCHEDULE-NOT-FOUND-001", "排课不存在", 404)
    return item


def _get_booking_record_or_404(db: Session, booking_id: int) -> EducationBookingRecord:
    """Return one booking record by ID or raise an error."""
    item = (
        db.query(EducationBookingRecord)
        .filter(EducationBookingRecord.id == booking_id, EducationBookingRecord.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDU-BOOKING-RECORD-NOT-FOUND-001", "预约记录不存在", 404)
    return item


def _file_asset_keys(files: list[dict] | None) -> set[str]:
    """Return non-empty storage keys from a JSON file asset list."""
    return {
        str(file_asset.get("key") or "")
        for file_asset in (files or [])
        if isinstance(file_asset, dict) and file_asset.get("key")
    }


def _user_permission_codes(db: Session, user_id: int) -> set[str]:
    """Return active permission codes granted to one backend user."""
    rows = (
        db.query(UnifiedPermission.code)
        .join(UnifiedRolePermission, UnifiedRolePermission.permission_id == UnifiedPermission.id)
        .join(UnifiedUserRole, UnifiedUserRole.role_id == UnifiedRolePermission.role_id)
        .filter(
            UnifiedUserRole.user_id == user_id,
            UnifiedPermission.is_deleted.is_(False),
            UnifiedPermission.status == "ACTIVE",
        )
        .all()
    )
    return {row[0] for row in rows}


def assert_teaching_plan_sign_sheet_file_access(db: Session, schedule_id: int, key: str, current_user: UnifiedUser) -> None:
    """Validate whether the current user can preview one teaching-plan sign-sheet file."""
    permission_codes = _user_permission_codes(db, current_user.id)
    if not permission_codes.intersection(TEACHING_PLAN_VIEW_PERMISSIONS):
        raise AppError("AUTH-FORBIDDEN-002", "缺少权限：education:teaching-plan:view / education:teaching-service-plan:view", 403)
    schedule = _get_schedule_or_404(db, schedule_id)
    if key not in _file_asset_keys(schedule.paper_sign_sheet_files):
        raise AppError("STORAGE-FILE-FORBIDDEN-001", "文件不属于当前教学计划", 403)


def _get_teacher_or_404(db: Session, teacher_id: int) -> EducationTeacher:
    """Return one teacher by ID or raise an error."""
    item = (
        db.query(EducationTeacher)
        .filter(EducationTeacher.id == teacher_id, EducationTeacher.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDU-TEACHER-NOT-FOUND-001", "讲师不存在", 404)
    return item


def _get_auto_schedule_rule_or_404(db: Session, rule_id: int) -> EducationAutoScheduleRule:
    """Return one auto schedule rule by ID or raise an error."""
    item = (
        db.query(EducationAutoScheduleRule)
        .filter(EducationAutoScheduleRule.id == rule_id, EducationAutoScheduleRule.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDU-AUTO-SCHEDULE-RULE-NOT-FOUND-001", "自动排课规则不存在", 404)
    return item


def _get_class_or_404(db: Session, class_id: int) -> EducationClass:
    """Return one education class by ID or raise an error."""
    item = db.query(EducationClass).filter(EducationClass.id == class_id, EducationClass.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("EDU-CLASS-NOT-FOUND-001", "班级不存在", 404)
    return item


def _apply_class_scope(query, visible_user_ids: set[int] | None):
    """Apply related-user data permission to an education class query."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(EducationClass.id.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    return query.filter(or_(EducationClass.head_teacher_id.in_(sorted_ids), EducationClass.created_by.in_(sorted_ids)))


def _get_class_visible_or_404(db: Session, class_id: int, current_user: UnifiedUser | None = None) -> EducationClass:
    """Return one education class only when the current user has data permission."""
    if current_user is None:
        return _get_class_or_404(db, class_id)
    query = db.query(EducationClass).filter(EducationClass.id == class_id, EducationClass.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, EDUCATION_CLASS_SCOPE_MODULE)
    item = _apply_class_scope(query, visible_user_ids).first()
    if item is not None:
        return item
    if db.query(EducationClass.id).filter(EducationClass.id == class_id, EducationClass.is_deleted.is_(False)).first() is None:
        raise AppError("EDU-CLASS-NOT-FOUND-001", "班级不存在", 404)
    raise AppError("EDU-CLASS-FORBIDDEN-001", "无权查看该班级", 403)


def _get_class_rule_or_404(db: Session, rule_id: int) -> EducationClassRule:
    """Return one education class rule by ID or raise an error."""
    item = db.query(EducationClassRule).filter(EducationClassRule.id == rule_id, EducationClassRule.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("EDU-CLASS-RULE-NOT-FOUND-001", "分班规则不存在", 404)
    return item


def _get_user_or_404(db: Session, user_id: int) -> UnifiedUser:
    """Return one active system user by ID or raise an error."""
    item = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
        .first()
    )
    if item is None:
        raise AppError("EDU-TEACHER-USER-NOT-FOUND-001", "系统老师不存在或已停用", 404)
    return item


def _resolve_site_snapshot(db: Session, site_id: int | None) -> tuple[int | None, str | None]:
    """Resolve site ID and name snapshot for a schedule."""
    if site_id is None:
        raise AppError("EDU-SCHEDULE-SITE-REQUIRED-002", "请选择站点", 400)
    site = _get_site_or_404(db, site_id)
    if site.status != "ACTIVE":
        raise AppError("EDU-SITE-DISABLED-001", "请选择启用状态的站点", 400)
    return site.id, site.site_name


def get_site_or_404(db: Session, site_id: int) -> EducationSite:
    """Return one active organization site by ID or raise an error."""
    return _get_site_or_404(db, site_id)


def resolve_default_site_for_user(db: Session, user: UnifiedUser) -> EducationSite:
    """Resolve the default organization site for one user."""
    if user.department_id:
        department = (
            db.query(UnifiedDepartment)
            .filter(UnifiedDepartment.id == user.department_id, UnifiedDepartment.is_deleted.is_(False))
            .first()
        )
        if department and department.site_id:
            site = (
                db.query(EducationSite)
                .filter(
                    EducationSite.id == department.site_id,
                    EducationSite.is_deleted.is_(False),
                    EducationSite.status == "ACTIVE",
                )
                .first()
            )
            if site:
                return site
    site = (
        db.query(EducationSite)
        .filter(EducationSite.is_deleted.is_(False), EducationSite.status == "ACTIVE", EducationSite.is_default.is_(True))
        .order_by(EducationSite.id.asc())
        .first()
    )
    if site:
        return site
    site = (
        db.query(EducationSite)
        .filter(EducationSite.is_deleted.is_(False), EducationSite.status == "ACTIVE")
        .order_by(EducationSite.sort.asc(), EducationSite.id.asc())
        .first()
    )
    if site:
        return site
    raise AppError("ORG-SITE-DEFAULT-001", "未找到可用站点，请先维护组织站点", 400)


def resolve_order_site(db: Session, site_id: int | None, user: UnifiedUser) -> EducationSite:
    """Resolve and validate the site used by one deal order."""
    site = get_site_or_404(db, site_id) if site_id is not None else resolve_default_site_for_user(db, user)
    if site.status != "ACTIVE":
        raise AppError("CRM-C-DEAL-SITE-002", "成交站点不存在或已停用", 400)
    if site.company_id is None:
        raise AppError("CRM-C-DEAL-SITE-001", "请选择成交站点", 400)
    return site


def _resolve_teacher_snapshot(db: Session, teacher_id: int | None, teacher_name: str | None) -> tuple[int | None, str | None]:
    """Resolve teacher system user ID and display name for one schedule."""
    if teacher_id is None:
        return None, _normalize_text(teacher_name)
    user = _get_user_or_404(db, teacher_id)
    return user.id, user.real_name


def _resolve_schedule_teacher_snapshots(
    db: Session,
    payload: EducationScheduleCreateRequest | EducationScheduleUpdateRequest,
) -> tuple[int | None, str | None, list[int], list[str]]:
    """Resolve primary and multi-teacher snapshots for one schedule payload."""
    teacher_ids = [int(teacher_id) for teacher_id in dict.fromkeys(payload.teacher_ids or []) if teacher_id]
    if not teacher_ids and payload.teacher_id is not None:
        teacher_ids = [payload.teacher_id]
    if teacher_ids:
        request_teacher_names = payload.teacher_names or []
        users = (
            db.query(UnifiedUser)
            .filter(UnifiedUser.id.in_(teacher_ids), UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
            .all()
        )
        user_map = {user.id: user for user in users}
        missing_ids = [teacher_id for teacher_id in teacher_ids if teacher_id not in user_map]
        if missing_ids:
            raise AppError("EDU-SCHEDULE-TEACHER-NOT-FOUND-001", f"讲师不存在或已停用：{missing_ids[:10]}", 404)
        fallback_names = [user_map[teacher_id].real_name or user_map[teacher_id].username for teacher_id in teacher_ids]
        teacher_names = request_teacher_names or fallback_names
        primary_name = _normalize_text(payload.teacher_name) or teacher_names[0]
        return teacher_ids[0], primary_name, teacher_ids, teacher_names
    teacher_names = payload.teacher_names or []
    teacher_name = _normalize_text(teacher_names[0] if teacher_names else payload.teacher_name)
    if teacher_name is None:
        return None, None, [], []
    return None, teacher_name, [], teacher_names or [teacher_name]


def _assert_site_code_unique(db: Session, site_code: str, exclude_id: int | None = None) -> None:
    """Ensure one site code is unique among non-deleted sites."""
    query = db.query(EducationSite).filter(
        EducationSite.site_code == site_code,
        EducationSite.is_deleted.is_(False),
    )
    if exclude_id is not None:
        query = query.filter(EducationSite.id != exclude_id)
    if query.first() is not None:
        raise AppError("EDU-SITE-CODE-CONFLICT-001", "站点编码已存在", 409)


def _generate_site_code(db: Session) -> str:
    """Generate a unique organization site code."""
    prefix = "SITE"
    next_number = 1
    while True:
        candidate = f"{prefix}CQAT{next_number:06d}"
        if db.query(EducationSite).filter(EducationSite.site_code == candidate).first() is None:
            return candidate
        next_number += 1


def _get_company_or_404(db: Session, company_id: int) -> UnifiedCompany:
    """Return one company by ID or raise an error."""
    company = (
        db.query(UnifiedCompany)
        .filter(UnifiedCompany.id == company_id, UnifiedCompany.is_deleted.is_(False))
        .first()
    )
    if company is None:
        raise AppError("ORG-SITE-COMPANY-001", "所属公司不存在", 404)
    return company


def _resolve_site_company(db: Session, company_id: int | None) -> UnifiedCompany:
    """Resolve site company, falling back to the first active company for legacy calls."""
    if company_id is not None:
        return _get_company_or_404(db, company_id)
    company = (
        db.query(UnifiedCompany)
        .filter(UnifiedCompany.is_deleted.is_(False), UnifiedCompany.status == "ACTIVE")
        .order_by(UnifiedCompany.id.asc())
        .first()
    )
    if company is None:
        raise AppError("ORG-SITE-COMPANY-002", "请先维护公司后再新增站点", 400)
    return company


def _ensure_single_default_site(db: Session, site: EducationSite) -> None:
    """Ensure only one default site exists under the same company."""
    if not site.is_default or site.company_id is None:
        return
    db.query(EducationSite).filter(
        EducationSite.company_id == site.company_id,
        EducationSite.id != site.id,
        EducationSite.is_deleted.is_(False),
    ).update({EducationSite.is_default: False}, synchronize_session=False)


def _validate_schedule_time(start_time: datetime, end_time: datetime) -> None:
    """Validate schedule start and end time."""
    if end_time <= start_time:
        raise AppError("EDU-SCHEDULE-TIME-001", "结束时间必须晚于开始时间", 400)


def _site_diff(before: dict[str, Any] | None, after: EducationSite) -> dict[str, Any]:
    """Build a compact site change summary."""
    after_data = serialize_site(after)
    return {"before": before, "after": after_data}


def _schedule_diff(before: dict[str, Any] | None, after: EducationSchedule) -> dict[str, Any]:
    """Build a compact schedule change summary."""
    after_data = serialize_schedule(after)
    return {"before": before, "after": after_data}


def _auto_schedule_rule_diff(
    before: dict[str, Any] | None,
    after: EducationAutoScheduleRule,
    sites: list[EducationAutoScheduleRuleSite],
    teachers: list[EducationAutoScheduleRuleTeacher],
    exclude_dates: list[EducationAutoScheduleExcludeDate],
) -> dict[str, Any]:
    """Build a compact auto schedule rule change summary."""
    return {"before": before, "after": serialize_auto_schedule_rule(after, sites, teachers, exclude_dates)}


def _teacher_diff(before: dict[str, Any] | None, after: EducationTeacher, sites: list[EducationTeacherSite]) -> dict[str, Any]:
    """Build a compact teacher change summary."""
    after_data = serialize_teacher(after, sites)
    return {"before": before, "after": after_data}


def _class_diff(before: dict[str, Any] | None, after: EducationClass) -> dict[str, Any]:
    """Build a compact education class change summary."""
    return {"before": before, "after": serialize_class(after)}


def _class_rule_diff(
    before: dict[str, Any] | None,
    after: EducationClassRule,
    products: list[EducationClassRuleProduct],
    teachers: list[EducationClassRuleTeacher],
) -> dict[str, Any]:
    """Build a compact class rule change summary."""
    return {"before": before, "after": serialize_class_rule(after, products, teachers)}


def _teacher_site_map(db: Session, teacher_ids: list[int]) -> dict[int, list[EducationTeacherSite]]:
    """Return teacher teaching sites grouped by teacher ID."""
    if not teacher_ids:
        return {}
    rows = (
        db.query(EducationTeacherSite)
        .filter(EducationTeacherSite.teacher_id.in_(teacher_ids))
        .order_by(EducationTeacherSite.id.asc())
        .all()
    )
    result: dict[int, list[EducationTeacherSite]] = {}
    for row in rows:
        result.setdefault(row.teacher_id, []).append(row)
    return result


def _auto_schedule_rule_relation_maps(
    db: Session,
    rule_ids: list[int],
) -> tuple[
    dict[int, list[EducationAutoScheduleRuleSite]],
    dict[int, list[EducationAutoScheduleRuleTeacher]],
    dict[int, list[EducationAutoScheduleExcludeDate]],
]:
    """Return auto schedule rule relations grouped by rule ID."""
    if not rule_ids:
        return {}, {}, {}
    sites = (
        db.query(EducationAutoScheduleRuleSite)
        .filter(EducationAutoScheduleRuleSite.rule_id.in_(rule_ids))
        .order_by(EducationAutoScheduleRuleSite.id.asc())
        .all()
    )
    teachers = (
        db.query(EducationAutoScheduleRuleTeacher)
        .filter(EducationAutoScheduleRuleTeacher.rule_id.in_(rule_ids))
        .order_by(EducationAutoScheduleRuleTeacher.id.asc())
        .all()
    )
    exclude_dates = (
        db.query(EducationAutoScheduleExcludeDate)
        .filter(EducationAutoScheduleExcludeDate.rule_id.in_(rule_ids))
        .order_by(EducationAutoScheduleExcludeDate.exclude_date.asc(), EducationAutoScheduleExcludeDate.id.asc())
        .all()
    )
    site_map: dict[int, list[EducationAutoScheduleRuleSite]] = {}
    teacher_map: dict[int, list[EducationAutoScheduleRuleTeacher]] = {}
    exclude_date_map: dict[int, list[EducationAutoScheduleExcludeDate]] = {}
    for row in sites:
        site_map.setdefault(row.rule_id, []).append(row)
    for row in teachers:
        teacher_map.setdefault(row.rule_id, []).append(row)
    for row in exclude_dates:
        exclude_date_map.setdefault(row.rule_id, []).append(row)
    return site_map, teacher_map, exclude_date_map


def _assert_auto_schedule_rule_code_unique(db: Session, rule_code: str, exclude_id: int | None = None) -> None:
    """Ensure one auto schedule rule code is unique among non-deleted rules."""
    query = db.query(EducationAutoScheduleRule).filter(
        EducationAutoScheduleRule.rule_code == rule_code,
        EducationAutoScheduleRule.is_deleted.is_(False),
    )
    if exclude_id is not None:
        query = query.filter(EducationAutoScheduleRule.id != exclude_id)
    if query.first() is not None:
        raise AppError("EDU-AUTO-SCHEDULE-RULE-CODE-CONFLICT-001", "自动排课规则编码已存在", 409)


def get_teacher_sites(db: Session, teacher_id: int) -> list[EducationTeacherSite]:
    """Return one teacher's teaching site rows."""
    return _teacher_site_map(db, [teacher_id]).get(teacher_id, [])


def _replace_teacher_sites(db: Session, teacher: EducationTeacher, site_ids: list[int]) -> list[EducationTeacherSite]:
    """Replace one teacher's selectable teaching sites."""
    normalized_ids = list(dict.fromkeys(site_ids))
    db.query(EducationTeacherSite).filter(EducationTeacherSite.teacher_id == teacher.id).delete(synchronize_session=False)
    if not normalized_ids:
        return []
    sites = (
        db.query(EducationSite)
        .filter(EducationSite.id.in_(normalized_ids), EducationSite.is_deleted.is_(False), EducationSite.status == "ACTIVE")
        .all()
    )
    site_map = {site.id: site for site in sites}
    missing_ids = [site_id for site_id in normalized_ids if site_id not in site_map]
    if missing_ids:
        raise AppError("EDU-TEACHER-SITE-INVALID-001", "请选择有效的启用教学站点", 400)
    rows: list[EducationTeacherSite] = []
    for site_id in normalized_ids:
        site = site_map[site_id]
        row = EducationTeacherSite(teacher_id=teacher.id, site_id=site.id, site_name=site.site_name)
        db.add(row)
        rows.append(row)
    db.flush()
    return rows


def _replace_auto_schedule_rule_relations(
    db: Session,
    rule: EducationAutoScheduleRule,
    site_ids: list[int],
    teacher_ids: list[int],
    exclude_dates: list[Any],
) -> tuple[list[EducationAutoScheduleRuleSite], list[EducationAutoScheduleRuleTeacher], list[EducationAutoScheduleExcludeDate]]:
    """Replace auto schedule rule sites, teachers, and exclude dates."""
    normalized_site_ids = list(dict.fromkeys(site_ids))
    normalized_teacher_ids = list(dict.fromkeys(teacher_ids))
    db.query(EducationAutoScheduleRuleSite).filter(EducationAutoScheduleRuleSite.rule_id == rule.id).delete(synchronize_session=False)
    db.query(EducationAutoScheduleRuleTeacher).filter(EducationAutoScheduleRuleTeacher.rule_id == rule.id).delete(synchronize_session=False)
    db.query(EducationAutoScheduleExcludeDate).filter(EducationAutoScheduleExcludeDate.rule_id == rule.id).delete(synchronize_session=False)

    sites = (
        db.query(EducationSite)
        .filter(EducationSite.id.in_(normalized_site_ids), EducationSite.is_deleted.is_(False), EducationSite.status == "ACTIVE")
        .all()
    )
    site_map = {site.id: site for site in sites}
    missing_site_ids = [site_id for site_id in normalized_site_ids if site_id not in site_map]
    if missing_site_ids:
        raise AppError("EDU-AUTO-SCHEDULE-SITE-INVALID-001", "请选择有效的启用教学站点", 400)

    teachers = (
        db.query(EducationTeacher)
        .filter(EducationTeacher.id.in_(normalized_teacher_ids), EducationTeacher.is_deleted.is_(False), EducationTeacher.status == "ACTIVE")
        .all()
    )
    teacher_map = {teacher.id: teacher for teacher in teachers}
    missing_teacher_ids = [teacher_id for teacher_id in normalized_teacher_ids if teacher_id not in teacher_map]
    if missing_teacher_ids:
        raise AppError("EDU-AUTO-SCHEDULE-TEACHER-INVALID-001", "请选择有效的在职讲师", 400)

    site_rows: list[EducationAutoScheduleRuleSite] = []
    teacher_rows: list[EducationAutoScheduleRuleTeacher] = []
    exclude_date_rows: list[EducationAutoScheduleExcludeDate] = []
    for site_id in normalized_site_ids:
        site = site_map[site_id]
        row = EducationAutoScheduleRuleSite(rule_id=rule.id, site_id=site.id, site_name=site.site_name)
        db.add(row)
        site_rows.append(row)
    for teacher_id in normalized_teacher_ids:
        teacher = teacher_map[teacher_id]
        row = EducationAutoScheduleRuleTeacher(
            rule_id=rule.id,
            teacher_id=teacher.id,
            teacher_name=teacher.teacher_name,
            user_id=teacher.user_id,
        )
        db.add(row)
        teacher_rows.append(row)
    seen_dates: set[date] = set()
    for item in exclude_dates:
        exclude_date = item.date
        if exclude_date in seen_dates:
            continue
        seen_dates.add(exclude_date)
        row = EducationAutoScheduleExcludeDate(rule_id=rule.id, exclude_date=exclude_date, reason=_normalize_text(item.reason))
        db.add(row)
        exclude_date_rows.append(row)
    db.flush()
    return site_rows, teacher_rows, exclude_date_rows


def _class_student_map(db: Session, class_ids: list[int]) -> dict[int, list[EducationClassStudent]]:
    """Return active class students grouped by class ID."""
    if not class_ids:
        return {}
    rows = (
        db.query(EducationClassStudent)
        .filter(EducationClassStudent.class_id.in_(class_ids), EducationClassStudent.is_deleted.is_(False))
        .order_by(EducationClassStudent.joined_at.desc(), EducationClassStudent.id.desc())
        .all()
    )
    result: dict[int, list[EducationClassStudent]] = {}
    for row in rows:
        result.setdefault(row.class_id, []).append(row)
    return result


def get_head_teacher_wechat_qr_code_map(db: Session, teacher_ids: list[int]) -> dict[int, str]:
    """Return WeChat QR code URLs keyed by head teacher user id."""
    normalized_ids = sorted({teacher_id for teacher_id in teacher_ids if teacher_id})
    if not normalized_ids:
        return {}
    rows = (
        db.query(UnifiedUserWechatProfile.user_id, UnifiedUserWechatProfile.wechat_qr_code_url)
        .filter(
            UnifiedUserWechatProfile.user_id.in_(normalized_ids),
            UnifiedUserWechatProfile.wechat_qr_code_url.isnot(None),
        )
        .all()
    )
    return {user_id: qr_code_url for user_id, qr_code_url in rows if qr_code_url}


def _class_rule_relation_maps(
    db: Session,
    rule_ids: list[int],
) -> tuple[dict[int, list[EducationClassRuleProduct]], dict[int, list[EducationClassRuleTeacher]]]:
    """Return class rule product and teacher relations grouped by rule ID."""
    if not rule_ids:
        return {}, {}
    products = (
        db.query(EducationClassRuleProduct)
        .filter(EducationClassRuleProduct.rule_id.in_(rule_ids))
        .order_by(EducationClassRuleProduct.id.asc())
        .all()
    )
    teachers = (
        db.query(EducationClassRuleTeacher)
        .filter(EducationClassRuleTeacher.rule_id.in_(rule_ids))
        .order_by(EducationClassRuleTeacher.id.asc())
        .all()
    )
    product_map: dict[int, list[EducationClassRuleProduct]] = {}
    teacher_map: dict[int, list[EducationClassRuleTeacher]] = {}
    for row in products:
        product_map.setdefault(row.rule_id, []).append(row)
    for row in teachers:
        teacher_map.setdefault(row.rule_id, []).append(row)
    return product_map, teacher_map


def _generate_class_no(db: Session) -> str:
    """Generate one readable education class number."""
    today_text = date.today().strftime("%Y%m%d")
    prefix = f"CLS{today_text}"
    latest = (
        db.query(EducationClass.class_no)
        .filter(EducationClass.class_no.like(f"{prefix}%"))
        .order_by(EducationClass.class_no.desc())
        .first()
    )
    next_number = 1
    if latest and latest[0]:
        suffix = latest[0][len(prefix):]
        if suffix.isdigit():
            next_number = int(suffix) + 1
    return f"{prefix}{next_number:04d}"


def _system_operator_id(operator: UnifiedUser | None = None) -> int:
    """Return the operator ID used by background assignment writes."""
    return operator.id if operator else 1


def _is_effective_order(order: COrder) -> bool:
    """Return whether one order can be used for class student pulling."""
    if order.is_deleted or order.student_id is None:
        return False
    if order.order_effect_status != "VALID":
        return False
    if order.payment_status == "PAID":
        return True
    if order.payment_status == "FREE_SERVICE" and order.free_service_approval_status == "APPROVED":
        return True
    if order.service_first and order.service_first_approval_status == "APPROVED":
        return True
    return False


def _is_class_pull_candidate_order(order: COrder) -> bool:
    """Return whether one order is still eligible to be pulled into a class."""
    return (
        _is_effective_order(order)
        and order.teaching_class_id is None
        and order.certificate_status != "CERTIFICATE_RECEIVED"
    )


def _effective_order_filter() -> Any:
    """Return SQL conditions for valid enrolled orders."""
    return and_(
        COrder.is_deleted.is_(False),
        COrder.student_id.isnot(None),
        COrder.order_effect_status == "VALID",
        or_(
            COrder.payment_status == "PAID",
            and_(COrder.payment_status == "FREE_SERVICE", COrder.free_service_approval_status == "APPROVED"),
            and_(COrder.service_first.is_(True), COrder.service_first_approval_status == "APPROVED"),
        ),
    )


def _class_pull_candidate_filter() -> Any:
    """Return SQL conditions for orders eligible to be pulled into a class."""
    active_class_student_exists = exists().where(
        and_(
            EducationClassStudent.student_id == COrder.student_id,
            EducationClassStudent.is_deleted.is_(False),
            EducationClassStudent.status == "ACTIVE",
        )
    )
    return and_(
        _effective_order_filter(),
        COrder.teaching_class_id.is_(None),
        or_(COrder.certificate_status.is_(None), COrder.certificate_status != "CERTIFICATE_RECEIVED"),
        ~active_class_student_exists,
    )


def _update_class_student_count(db: Session, class_id: int) -> int:
    """Recalculate one class active student count."""
    count = (
        db.query(EducationClassStudent)
        .filter(EducationClassStudent.class_id == class_id, EducationClassStudent.is_deleted.is_(False), EducationClassStudent.status == "ACTIVE")
        .count()
    )
    target_class = db.query(EducationClass).filter(EducationClass.id == class_id).first()
    if target_class is not None:
        target_class.student_count = count
        db.add(target_class)
    return count


def _class_student_count_map(db: Session, class_ids: list[int]) -> dict[int, int]:
    """Return non-deleted student counts grouped by class ID."""
    if not class_ids:
        return {}
    rows = (
        db.query(EducationClassStudent.class_id, func.count(EducationClassStudent.id))
        .filter(EducationClassStudent.class_id.in_(class_ids), EducationClassStudent.is_deleted.is_(False))
        .group_by(EducationClassStudent.class_id)
        .all()
    )
    return {class_id: count for class_id, count in rows}


def _replace_class_rule_relations(
    db: Session,
    rule: EducationClassRule,
    product_ids: list[int],
    teachers: list[Any],
    *,
    exclude_rule_id: int | None = None,
) -> tuple[list[EducationClassRuleProduct], list[EducationClassRuleTeacher]]:
    """Replace class rule product and head teacher relations."""
    normalized_product_ids = list(dict.fromkeys(product_ids))
    normalized_teacher_items: list[Any] = []
    seen_teacher_ids: set[int] = set()
    for teacher in teachers:
        if teacher.teacher_id in seen_teacher_ids:
            continue
        seen_teacher_ids.add(teacher.teacher_id)
        normalized_teacher_items.append(teacher)

    products = (
        db.query(CourseProduct)
        .filter(CourseProduct.id.in_(normalized_product_ids), CourseProduct.is_deleted.is_(False))
        .all()
    )
    product_map = {product.id: product for product in products}
    missing_product_ids = [product_id for product_id in normalized_product_ids if product_id not in product_map]
    if missing_product_ids:
        raise AppError("EDU-CLASS-RULE-PRODUCT-NOT-FOUND-001", "请选择有效产品", 400)
    invalid_certificate_ids = [product.id for product in products if product.certificate_id != rule.certificate_id]
    if invalid_certificate_ids:
        raise AppError("EDU-CLASS-RULE-PRODUCT-CERTIFICATE-001", "产品必须属于所选证书", 400)

    if rule.status == "ACTIVE":
        conflict_query = (
            db.query(EducationClassRuleProduct, EducationClassRule)
            .join(EducationClassRule, EducationClassRule.id == EducationClassRuleProduct.rule_id)
            .filter(
                EducationClassRuleProduct.product_id.in_(normalized_product_ids),
                EducationClassRule.is_deleted.is_(False),
                EducationClassRule.status == "ACTIVE",
            )
        )
        if exclude_rule_id is not None:
            conflict_query = conflict_query.filter(EducationClassRule.id != exclude_rule_id)
        conflict = conflict_query.first()
        if conflict is not None:
            raise AppError("EDU-CLASS-RULE-PRODUCT-CONFLICT-001", "同一产品同一时间只能绑定一个启用分班规则", 409)

    user_rows = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.id.in_([item.teacher_id for item in normalized_teacher_items]), UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
        .all()
    )
    user_map = {user.id: user for user in user_rows}
    missing_teacher_ids = [item.teacher_id for item in normalized_teacher_items if item.teacher_id not in user_map]
    if missing_teacher_ids:
        raise AppError("EDU-CLASS-RULE-TEACHER-NOT-FOUND-001", "请选择有效启用班主任", 400)

    db.query(EducationClassRuleProduct).filter(EducationClassRuleProduct.rule_id == rule.id).delete(synchronize_session=False)
    db.query(EducationClassRuleTeacher).filter(EducationClassRuleTeacher.rule_id == rule.id).delete(synchronize_session=False)
    product_rows: list[EducationClassRuleProduct] = []
    teacher_rows: list[EducationClassRuleTeacher] = []
    for product_id in normalized_product_ids:
        product = product_map[product_id]
        row = EducationClassRuleProduct(rule_id=rule.id, product_id=product.id, product_name_snapshot=product.product_name)
        db.add(row)
        product_rows.append(row)
    for item in normalized_teacher_items:
        user = user_map[item.teacher_id]
        row = EducationClassRuleTeacher(
            rule_id=rule.id,
            teacher_id=user.id,
            teacher_name_snapshot=user.real_name or user.username,
            weight=item.weight,
        )
        db.add(row)
        teacher_rows.append(row)
    db.flush()
    return product_rows, teacher_rows


def _class_assignment_snapshot(
    order: COrder,
    student: Student | None = None,
    rule: EducationClassRule | None = None,
    target_class: EducationClass | None = None,
    teacher: EducationClassRuleTeacher | None = None,
) -> dict[str, Any]:
    """Build common automatic class assignment snapshot fields."""
    return {
        "order_id": order.id,
        "order_no": order.order_no,
        "student_id": order.student_id,
        "student_name_snapshot": student.student_name if student else order.customer_name,
        "phone_snapshot": student.phone if student else order.phone,
        "product_id": order.product_id,
        "product_name_snapshot": order.product_name,
        "certificate_id": order.certificate_id,
        "certificate_name_snapshot": order.certificate_name,
        "rule_id": rule.id if rule else None,
        "rule_name_snapshot": rule.rule_name if rule else None,
        "class_id": target_class.id if target_class else None,
        "class_name_snapshot": target_class.class_name if target_class else None,
        "head_teacher_id": target_class.head_teacher_id if target_class else teacher.teacher_id if teacher else None,
        "head_teacher_name_snapshot": target_class.head_teacher_name if target_class else teacher.teacher_name_snapshot if teacher else None,
    }


def _find_active_assignment_record(db: Session, order_id: int, status: str | None = None) -> EducationClassAssignmentRecord | None:
    """Return one non-deleted automatic class assignment record by order and status."""
    query = db.query(EducationClassAssignmentRecord).filter(
        EducationClassAssignmentRecord.order_id == order_id,
        EducationClassAssignmentRecord.is_deleted.is_(False),
    )
    if status:
        query = query.filter(EducationClassAssignmentRecord.status == status)
    return query.order_by(EducationClassAssignmentRecord.id.desc()).first()


def _upsert_assignment_failure(
    db: Session,
    order: COrder,
    reason: str,
    *,
    source: str,
    operator_id: int,
    rule: EducationClassRule | None = None,
    student: Student | None = None,
) -> EducationClassAssignmentRecord:
    """Create or update a failed automatic assignment record without raising."""
    record = _find_active_assignment_record(db, order.id, "FAILED")
    snapshot = _class_assignment_snapshot(order, student, rule)
    if record is None:
        record = EducationClassAssignmentRecord(
            **snapshot,
            status="FAILED",
            failure_reason=reason,
            retry_count=0,
            source=source,
            created_by=operator_id,
            updated_by=operator_id,
        )
    else:
        for key, value in snapshot.items():
            setattr(record, key, value)
        record.failure_reason = reason
        record.source = source
        record.updated_by = operator_id
    db.add(record)
    db.flush()
    _write_class_assignment_system_log(
        db,
        action="education:class-assignment:auto",
        operation_type="ASSIGN",
        content=f"自动分班失败：订单【{order.order_no}】{reason}",
        target_type="education_class_assignment_record",
        target_id=record.id,
        target_name=order.order_no,
        operator_id=operator_id,
        diff_data={"recordId": record.id, "orderId": order.id, "orderNo": order.order_no, "reason": reason},
        success=False,
        source="SYSTEM",
    )
    return record


def _create_assignment_success_record(
    db: Session,
    order: COrder,
    student: Student,
    rule: EducationClassRule,
    target_class: EducationClass,
    *,
    source: str,
    operator_id: int,
    retry_count: int = 0,
) -> EducationClassAssignmentRecord:
    """Create one successful automatic assignment record and clear pending failures."""
    success = _find_active_assignment_record(db, order.id, "SUCCESS")
    snapshot = _class_assignment_snapshot(order, student, rule, target_class)
    if success is None:
        success = EducationClassAssignmentRecord(
            **snapshot,
            status="SUCCESS",
            failure_reason=None,
            retry_count=retry_count,
            handled_by=operator_id,
            handled_at=datetime.now(),
            source=source,
            created_by=operator_id,
            updated_by=operator_id,
        )
    else:
        for key, value in snapshot.items():
            setattr(success, key, value)
        success.failure_reason = None
        success.retry_count = max(success.retry_count, retry_count)
        success.handled_by = operator_id
        success.handled_at = datetime.now()
        success.source = source
        success.updated_by = operator_id
    db.add(success)
    db.query(EducationClassAssignmentRecord).filter(
        EducationClassAssignmentRecord.order_id == order.id,
        EducationClassAssignmentRecord.status == "FAILED",
        EducationClassAssignmentRecord.is_deleted.is_(False),
    ).update(
        {
            EducationClassAssignmentRecord.status: "IGNORED",
            EducationClassAssignmentRecord.failure_reason: "重试成功后自动关闭失败记录",
            EducationClassAssignmentRecord.handled_by: operator_id,
            EducationClassAssignmentRecord.handled_at: datetime.now(),
            EducationClassAssignmentRecord.updated_by: operator_id,
        },
        synchronize_session=False,
    )
    db.flush()
    return success


def _is_enterprise_class_order(db: Session, order: COrder) -> bool:
    """Return whether the order should be treated as an enterprise special class order."""
    if (order.student_order_type or "").upper() in {"ENTERPRISE", "ENTERPRISE_CLASS", "TO_B", "B_END"}:
        return True
    if order.product_id is None:
        return False
    product = db.query(CourseProduct).filter(CourseProduct.id == order.product_id, CourseProduct.is_deleted.is_(False)).first()
    if product is None:
        return False
    return (product.sales_channel or "").upper() in {"TO_B", "P_ENTERPRISE"} or (product.class_tag or "").upper() == "ENTERPRISE_CLASS"


def _find_class_rule_for_order(db: Session, order: COrder) -> EducationClassRule | None:
    """Return the active class rule matched by order product ID."""
    if order.product_id is None:
        return None
    return (
        db.query(EducationClassRule)
        .join(EducationClassRuleProduct, EducationClassRuleProduct.rule_id == EducationClassRule.id)
        .filter(
            EducationClassRuleProduct.product_id == order.product_id,
            EducationClassRule.is_deleted.is_(False),
            EducationClassRule.status == "ACTIVE",
        )
        .order_by(EducationClassRule.id.asc())
        .first()
    )


def _select_weighted_head_teacher(db: Session, rule: EducationClassRule) -> EducationClassRuleTeacher | None:
    """Select one head teacher from rule teachers by weighted round-robin."""
    db.refresh(rule)
    teachers = (
        db.query(EducationClassRuleTeacher)
        .filter(EducationClassRuleTeacher.rule_id == rule.id)
        .order_by(EducationClassRuleTeacher.id.asc())
        .all()
    )
    weighted_queue: list[EducationClassRuleTeacher] = []
    for teacher in teachers:
        weighted_queue.extend([teacher] * max(int(teacher.weight or 1), 1))
    if not weighted_queue:
        return None
    selected = weighted_queue[(rule.assignment_cursor or 0) % len(weighted_queue)]
    rule.assignment_cursor = (rule.assignment_cursor or 0) + 1
    db.add(rule)
    return selected


def _resolve_auto_class_certificate_short_name(db: Session, order: COrder, rule: EducationClassRule) -> str:
    """Return the certificate short name used by automatic class naming."""
    certificate_short_name = None
    certificate_id = order.certificate_id or rule.certificate_id
    if certificate_id is not None:
        certificate_short_name = (
            db.query(Certificate.certificate_short_name)
            .filter(Certificate.id == certificate_id, Certificate.is_deleted.is_(False))
            .scalar()
        )
    return _normalize_text(certificate_short_name) or _normalize_text(rule.certificate_name_snapshot) or _normalize_text(order.certificate_name) or "班级"


def _next_auto_class_name(db: Session, order: COrder, rule: EducationClassRule) -> str:
    """Return the next automatic class name for one rule."""
    locked_rule = (
        db.query(EducationClassRule)
        .filter(EducationClassRule.id == rule.id)
        .with_for_update()
        .one()
    )
    locked_rule.auto_class_sequence = (locked_rule.auto_class_sequence or 0) + 1
    sequence = locked_rule.auto_class_sequence
    db.add(locked_rule)
    certificate_short_name = _resolve_auto_class_certificate_short_name(db, order, locked_rule)
    return f"{certificate_short_name}_{date.today().strftime('%Y%m')}_{sequence}班"

def _find_or_create_auto_class(
    db: Session,
    order: COrder,
    rule: EducationClassRule,
    teacher: EducationClassRuleTeacher,
    *,
    operator_id: int,
) -> tuple[EducationClass, bool]:
    """Find a not-full auto class or create a new one for the matched rule."""
    capacity = max(int(rule.default_capacity or 1), 1)
    student_count_subquery = (
        db.query(EducationClassStudent.class_id, func.count(EducationClassStudent.id).label("student_count"))
        .filter(EducationClassStudent.is_deleted.is_(False))
        .group_by(EducationClassStudent.class_id)
        .subquery()
    )
    target_class = (
        db.query(EducationClass)
        .outerjoin(student_count_subquery, student_count_subquery.c.class_id == EducationClass.id)
        .filter(
            EducationClass.rule_id == rule.id,
            or_(EducationClass.product_id == order.product_id, EducationClass.product_id.is_(None)),
            EducationClass.generation_method.in_(["RULE", "SYSTEM"]),
            EducationClass.head_teacher_id == teacher.teacher_id,
            EducationClass.auto_assign_enabled.is_(True),
            EducationClass.status == "ACTIVE",
            EducationClass.is_deleted.is_(False),
            func.coalesce(student_count_subquery.c.student_count, 0) < func.coalesce(EducationClass.capacity, capacity),
        )
        .order_by(EducationClass.created_at.asc(), EducationClass.id.asc())
        .first()
    )
    if target_class is not None:
        return target_class, False
    target_class = EducationClass(
        class_name=_next_auto_class_name(db, order, rule),
        class_no=_generate_class_no(db),
        generation_method="SYSTEM",
        rule_id=rule.id,
        certificate_id=order.certificate_id or rule.certificate_id,
        product_id=order.product_id,
        head_teacher_id=teacher.teacher_id,
        head_teacher_name=teacher.teacher_name_snapshot,
        student_count=0,
        capacity=capacity,
        auto_assign_enabled=True,
        source_order_id=order.id,
        source_batch_no=f"CLS{date.today().strftime('%Y%m%d')}",
        status="ACTIVE",
        remark=f"自动分班规则：{rule.rule_name}",
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(target_class)
    db.flush()
    return target_class, True


def _assign_order_to_class(
    db: Session,
    order: COrder,
    student: Student,
    target_class: EducationClass,
    *,
    operator_id: int,
) -> EducationClassStudent:
    """Add one order student into a class idempotently."""
    existing = (
        db.query(EducationClassStudent)
        .filter(EducationClassStudent.class_id == target_class.id, EducationClassStudent.student_id == student.id)
        .first()
    )
    payload = {
        "order_id": order.id,
        "product_id": order.product_id,
        "product_name_snapshot": order.product_name,
        "certificate_id": order.certificate_id,
        "certificate_name_snapshot": order.certificate_name,
        "student_name_snapshot": student.student_name,
        "phone_snapshot": student.phone,
        "joined_at": datetime.now(),
        "join_method": "AUTO",
        "status": "ACTIVE",
        "is_deleted": False,
        "updated_by": operator_id,
        "remark": None,
    }
    if existing is None:
        existing = EducationClassStudent(class_id=target_class.id, student_id=student.id, created_by=operator_id, **payload)
    else:
        for key, value in payload.items():
            setattr(existing, key, value)
    db.add(existing)
    order.teaching_class_id = target_class.id
    order.teacher_id = target_class.head_teacher_id
    order.updated_by = operator_id
    db.add(order)
    _update_class_student_count(db, target_class.id)
    db.flush()
    db.refresh(target_class)
    return existing


def transfer_class_student(
    db: Session,
    class_id: int,
    class_student_id: int,
    payload: EducationClassTransferStudentRequest,
    operator_id: int,
) -> dict[str, Any]:
    """Move one active class student into another active class."""
    source_class = _get_class_or_404(db, class_id)
    if payload.target_class_id == class_id:
        raise AppError("EDU-CLASS-TRANSFER-TARGET-SAME-001", "转出目标班级不能是当前班级", 400)
    target_class = _get_class_or_404(db, payload.target_class_id)
    if target_class.status != "ACTIVE":
        raise AppError("EDU-CLASS-TRANSFER-TARGET-INACTIVE-001", "只能转出到启用状态的班级", 400)
    source_row = (
        db.query(EducationClassStudent)
        .filter(
            EducationClassStudent.id == class_student_id,
            EducationClassStudent.class_id == class_id,
            EducationClassStudent.is_deleted.is_(False),
        )
        .first()
    )
    if source_row is None:
        raise AppError("EDU-CLASS-STUDENT-NOT-FOUND-002", "班级学员不存在", 404)
    if source_row.status != "ACTIVE":
        raise AppError("EDU-CLASS-STUDENT-STATUS-001", "只能转出在班学员", 400)

    student = db.query(Student).filter(Student.id == source_row.student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("EDU-CLASS-STUDENT-STUDENT-NOT-FOUND-001", "学员不存在", 404)

    target_existing = (
        db.query(EducationClassStudent)
        .filter(EducationClassStudent.class_id == target_class.id, EducationClassStudent.student_id == student.id)
        .first()
    )
    if target_existing is not None and not target_existing.is_deleted and target_existing.status == "ACTIVE":
        raise AppError("EDU-CLASS-TRANSFER-DUPLICATE-001", "目标班级已存在该学员", 409)

    before_source = serialize_class_student(source_row)
    target_before = serialize_class_student(target_existing) if target_existing is not None else None
    now = datetime.now()
    source_row.is_deleted = True
    source_row.status = "TRANSFERRED"
    source_row.updated_by = operator_id
    db.add(source_row)
    if source_row.order_id is not None:
        order = db.query(COrder).filter(COrder.id == source_row.order_id, COrder.is_deleted.is_(False)).first()
        if order is not None:
            order.teaching_class_id = target_class.id
            order.teacher_id = target_class.head_teacher_id
            order.updated_by = operator_id
            db.add(order)

    target_payload = {
        "order_id": source_row.order_id,
        "product_id": source_row.product_id,
        "product_name_snapshot": source_row.product_name_snapshot,
        "certificate_id": source_row.certificate_id,
        "certificate_name_snapshot": source_row.certificate_name_snapshot,
        "student_name_snapshot": source_row.student_name_snapshot,
        "phone_snapshot": source_row.phone_snapshot,
        "joined_at": now,
        "join_method": "TRANSFER",
        "status": "ACTIVE",
        "is_deleted": False,
        "updated_by": operator_id,
        "remark": None,
    }
    if target_existing is None:
        target_row = EducationClassStudent(class_id=target_class.id, student_id=student.id, created_by=operator_id, **target_payload)
        db.add(target_row)
        db.flush()
    else:
        target_row = target_existing
        for key, value in target_payload.items():
            setattr(target_row, key, value)
        target_row.class_id = target_class.id
        target_row.student_id = student.id
        db.add(target_row)
        db.flush()

    _update_class_student_count(db, source_class.id)
    _update_class_student_count(db, target_class.id)
    db.commit()
    db.refresh(source_class)
    db.refresh(target_class)
    db.refresh(source_row)
    db.refresh(target_row)
    set_audit_target("education_class_student", source_row.id, source_row.student_name_snapshot)
    set_audit_content(f"将班级【{source_class.class_name}】学员【{source_row.student_name_snapshot}】转出到班级【{target_class.class_name}】")
    set_audit_diff(
        {
            "sourceClassId": source_class.id,
            "sourceClassName": source_class.class_name,
            "targetClassId": target_class.id,
            "targetClassName": target_class.class_name,
            "before": before_source,
            "targetBefore": target_before,
            "after": serialize_class_student(target_row),
        }
    )
    return get_class_detail(db, class_id)


def _auto_pull_students_for_rule_class(
    db: Session,
    target_class: EducationClass,
    rule: EducationClassRule,
    *,
    operator_id: int,
) -> int:
    """Pull unassigned effective students into a newly created rule class."""
    capacity = max(int(target_class.capacity or rule.default_capacity or 1), 1)
    current_count = (
        db.query(EducationClassStudent)
        .filter(
            EducationClassStudent.class_id == target_class.id,
            EducationClassStudent.is_deleted.is_(False),
            EducationClassStudent.status == "ACTIVE",
        )
        .count()
    )
    remaining = capacity - current_count
    if remaining <= 0:
        return 0

    rows = (
        db.query(COrder, Student)
        .join(Student, Student.id == COrder.student_id)
        .join(EducationClassRuleProduct, EducationClassRuleProduct.product_id == COrder.product_id)
        .filter(
            EducationClassRuleProduct.rule_id == rule.id,
            COrder.teaching_class_id.is_(None),
            Student.is_deleted.is_(False),
            _effective_order_filter(),
        )
        .order_by(COrder.updated_at.asc(), COrder.id.asc())
        .limit(remaining)
        .all()
    )
    pulled_count = 0
    for order, student in rows:
        class_student = _assign_order_to_class(db, order, student, target_class, operator_id=operator_id)
        _create_assignment_success_record(
            db,
            order,
            student,
            rule,
            target_class,
            source="RULE_CLASS_CREATE",
            operator_id=operator_id,
        )
        pulled_count += 1
        _write_class_assignment_system_log(
            db,
            action="education:class-assignment:auto",
            operation_type="ASSIGN",
            content=f"规则生成班级自动拉取学员【{student.student_name}】到班级【{target_class.class_name}】",
            target_type="education_class_student",
            target_id=class_student.id,
            target_name=student.student_name,
            operator_id=operator_id,
            diff_data={
                "orderId": order.id,
                "orderNo": order.order_no,
                "studentId": student.id,
                "studentName": student.student_name,
                "classId": target_class.id,
                "className": target_class.class_name,
                "ruleId": rule.id,
                "ruleName": rule.rule_name,
            },
        )
    if pulled_count:
        db.refresh(target_class)
    return pulled_count


def _write_class_assignment_system_log(
    db: Session,
    *,
    action: str,
    operation_type: str,
    content: str,
    target_type: str,
    target_id: int | str | None,
    target_name: str | None,
    operator_id: int | None,
    operator_name: str | None = None,
    diff_data: dict[str, Any] | None = None,
    success: bool = True,
    source: str = "SYSTEM",
) -> None:
    """Persist a unified operation log row for non-request automatic assignment actions."""
    item = SystemLog(
        request_id=f"AUTO-CLASS-{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
        module="education",
        module_name="教务管理",
        action=action,
        operation_type=operation_type,
        content=content,
        operator_id=operator_id,
        operator_name=operator_name or "系统",
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        target_name=target_name,
        request_method="SYSTEM",
        request_path="/api/admin/education/class-assignments/auto",
        request_params=None,
        diff_data=json.dumps(diff_data, ensure_ascii=False, default=str) if diff_data is not None else None,
        success=success,
        status_code=200 if success else 500,
        result_code="SUCCESS" if success else "FAILED",
        result_message=None if success else content,
        ip=None,
        user_agent=None,
        duration_ms=0,
        is_sensitive=False,
        source=source,
    )
    db.add(item)
    db.flush()


def _course_count_by_teacher(db: Session, teacher_ids: list[int], teacher_names: list[str]) -> dict[str, int]:
    """Return schedule counts grouped by teacher id or fallback teacher name."""
    result: dict[str, int] = {}
    if teacher_ids:
        rows = (
            db.query(EducationSchedule.teacher_id, EducationSchedule.id)
            .filter(
                EducationSchedule.teacher_id.in_(teacher_ids),
                EducationSchedule.is_deleted.is_(False),
            )
            .all()
        )
        for teacher_id, _schedule_id in rows:
            result[f"id:{teacher_id}"] = result.get(f"id:{teacher_id}", 0) + 1
    normalized_names = [name for name in teacher_names if name]
    if normalized_names:
        rows = (
            db.query(EducationSchedule.teacher_name, EducationSchedule.id)
            .filter(
                EducationSchedule.teacher_id.is_(None),
                EducationSchedule.teacher_name.in_(normalized_names),
                EducationSchedule.is_deleted.is_(False),
            )
            .all()
        )
        for teacher_name, _schedule_id in rows:
            result[f"name:{teacher_name}"] = result.get(f"name:{teacher_name}", 0) + 1
    return result


def _apply_teacher_course_counts(db: Session, teachers: list[EducationTeacher]) -> None:
    """Refresh transient teacher course counts from schedules."""
    user_ids = [item.user_id for item in teachers if item.user_id is not None]
    names = [item.teacher_name for item in teachers]
    count_map = _course_count_by_teacher(db, user_ids, names)
    for item in teachers:
        count = 0
        if item.user_id is not None:
            count = count_map.get(f"id:{item.user_id}", 0)
        if count == 0:
            count = count_map.get(f"name:{item.teacher_name}", 0)
        set_committed_value(item, "course_count", count)


def list_sites(
    db: Session,
    *,
    company_id: int | None = None,
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationSite], int]:
    """List education sites with pagination."""
    query = db.query(EducationSite).filter(EducationSite.is_deleted.is_(False))
    if company_id is not None:
        query = query.filter(EducationSite.company_id == company_id)
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                EducationSite.site_code.ilike(like),
                EducationSite.site_name.ilike(like),
                EducationSite.contact_person.ilike(like),
                EducationSite.contact_phone.ilike(like),
                EducationSite.address.ilike(like),
            )
        )
    if status:
        query = query.filter(EducationSite.status == status)
    total = query.count()
    rows = (
        query.order_by(EducationSite.sort.asc(), EducationSite.created_at.desc(), EducationSite.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def list_site_options(
    db: Session,
    *,
    company_id: int | None = None,
    keyword: str | None = None,
    status: str = "ACTIVE",
) -> list[dict[str, Any]]:
    """Return site options for selectors."""
    query = db.query(EducationSite).filter(EducationSite.is_deleted.is_(False))
    if company_id is not None:
        query = query.filter(EducationSite.company_id == company_id)
    if status:
        query = query.filter(EducationSite.status == status)
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(or_(EducationSite.site_code.ilike(like), EducationSite.site_name.ilike(like)))
    rows = query.order_by(EducationSite.sort.asc(), EducationSite.created_at.desc(), EducationSite.id.desc()).limit(100).all()
    return [
        {
            "id": item.id,
            "companyId": item.company_id,
            "companyName": item.company_name_snapshot,
            "siteName": item.site_name,
            "siteCode": item.site_code,
            "isDefault": item.is_default,
        }
        for item in rows
    ]


def create_site(db: Session, payload: EducationSiteCreateRequest, operator_id: int) -> EducationSite:
    """Create one education site."""
    company = _resolve_site_company(db, payload.company_id)
    site_code = payload.site_code or _generate_site_code(db)
    _assert_site_code_unique(db, site_code)
    item = EducationSite(
        company_id=company.id,
        company_name_snapshot=company.name,
        site_code=site_code,
        site_name=payload.site_name,
        site_type=payload.site_type or "BRANCH",
        contact_person=_normalize_text(payload.contact_person),
        contact_phone=_normalize_text(payload.contact_phone),
        address=_normalize_text(payload.address),
        capacity=payload.capacity,
        sort=payload.sort,
        status=payload.status,
        is_default=payload.is_default,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    _ensure_single_default_site(db, item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_site", item.id, item.site_name)
    set_audit_content(f"新增站点【{item.site_name}】，所属公司【{item.company_name_snapshot or '-'}】")
    set_audit_diff(_site_diff(None, item))
    return item


def update_site(db: Session, site_id: int, payload: EducationSiteUpdateRequest, operator_id: int) -> EducationSite:
    """Update one education site."""
    item = _get_site_or_404(db, site_id)
    before = serialize_site(item)
    company = _resolve_site_company(db, payload.company_id)
    site_code = payload.site_code or item.site_code
    _assert_site_code_unique(db, site_code, exclude_id=site_id)
    item.company_id = company.id
    item.company_name_snapshot = company.name
    item.site_code = site_code
    item.site_name = payload.site_name
    item.site_type = payload.site_type or "BRANCH"
    item.contact_person = _normalize_text(payload.contact_person)
    item.contact_phone = _normalize_text(payload.contact_phone)
    item.address = _normalize_text(payload.address)
    item.capacity = payload.capacity
    item.sort = payload.sort
    item.status = payload.status
    item.is_default = payload.is_default
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.flush()
    _ensure_single_default_site(db, item)
    db.query(EducationSchedule).filter(
        EducationSchedule.site_id == item.id,
        EducationSchedule.is_deleted.is_(False),
    ).update(
        {EducationSchedule.site_name: item.site_name, EducationSchedule.updated_by: operator_id},
        synchronize_session=False,
    )
    db.query(UnifiedDepartment).filter(
        UnifiedDepartment.site_id == item.id,
        UnifiedDepartment.is_deleted.is_(False),
    ).update(
        {UnifiedDepartment.site_name_snapshot: item.site_name, UnifiedDepartment.updated_by: operator_id},
        synchronize_session=False,
    )
    db.query(COrder).filter(
        COrder.site_id == item.id,
        COrder.is_deleted.is_(False),
    ).update(
        {COrder.site_name_snapshot: item.site_name, COrder.company_name_snapshot: item.company_name_snapshot, COrder.updated_by: operator_id},
        synchronize_session=False,
    )
    db.commit()
    db.refresh(item)
    set_audit_target("education_site", item.id, item.site_name)
    set_audit_content(f"修改站点【{item.site_name}】")
    set_audit_diff(_site_diff(before, item))
    return item


def delete_site(db: Session, site_id: int, operator_id: int) -> None:
    """Soft delete one education site."""
    item = _get_site_or_404(db, site_id)
    has_department = (
        db.query(UnifiedDepartment)
        .filter(UnifiedDepartment.site_id == site_id, UnifiedDepartment.is_deleted.is_(False))
        .first()
        is not None
    )
    if has_department:
        raise AppError("EDU-SITE-HAS-DEPARTMENT-001", "该站点已有部门，不能删除", 400)
    has_schedule = (
        db.query(EducationSchedule)
        .filter(EducationSchedule.site_id == site_id, EducationSchedule.is_deleted.is_(False))
        .first()
        is not None
    )
    if has_schedule:
        raise AppError("EDU-SITE-HAS-SCHEDULE-001", "该站点已有排课，不能删除", 400)
    has_order = (
        db.query(COrder)
        .filter(COrder.site_id == site_id, COrder.is_deleted.is_(False))
        .first()
        is not None
    )
    if has_order:
        raise AppError("EDU-SITE-HAS-ORDER-001", "该站点已有成交订单，不能删除", 400)
    before = serialize_site(item)
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_site", item.id, item.site_name)
    set_audit_content(f"删除站点【{item.site_name}】")
    set_audit_diff({"before": before})


def list_schedules(
    db: Session,
    *,
    keyword: str | None = None,
    course_type: str | None = None,
    teacher_name: str | None = None,
    site_id: int | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationSchedule], int]:
    """List education schedules with pagination."""
    _auto_complete_past_confirmed_schedules(db)
    query = db.query(EducationSchedule).filter(EducationSchedule.is_deleted.is_(False))
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                EducationSchedule.course_name.ilike(like),
                EducationSchedule.teacher_name.ilike(like),
                _json_text_ilike(EducationSchedule.teacher_names, normalized_keyword),
                EducationSchedule.site_name.ilike(like),
            )
        )
    if course_type:
        query = query.filter(EducationSchedule.course_type == course_type)
    if teacher_name:
        normalized_teacher_name = teacher_name.strip()
        like = f"%{normalized_teacher_name}%"
        query = query.filter(or_(EducationSchedule.teacher_name.ilike(like), _json_text_ilike(EducationSchedule.teacher_names, normalized_teacher_name)))
    if site_id is not None:
        query = query.filter(EducationSchedule.site_id == site_id)
    if status:
        query = query.filter(EducationSchedule.status == status)
    if start_date:
        query = query.filter(EducationSchedule.start_time >= datetime.combine(datetime.fromisoformat(start_date).date(), time.min))
    if end_date:
        query = query.filter(EducationSchedule.start_time <= datetime.combine(datetime.fromisoformat(end_date).date(), time.max))
    total = query.count()
    rows = (
        query.order_by(EducationSchedule.created_at.desc(), EducationSchedule.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def _schedule_student_map(db: Session, schedule_ids: list[int]) -> dict[int, list[EducationScheduleStudent]]:
    """Return active schedule students grouped by schedule ID."""
    if not schedule_ids:
        return {}
    rows = (
        db.query(EducationScheduleStudent)
        .filter(EducationScheduleStudent.schedule_id.in_(schedule_ids), EducationScheduleStudent.is_deleted.is_(False))
        .order_by(EducationScheduleStudent.id.asc())
        .all()
    )
    result: dict[int, list[EducationScheduleStudent]] = {}
    for row in rows:
        result.setdefault(row.schedule_id, []).append(row)
    return result


def list_teaching_plans(
    db: Session,
    *,
    keyword: str | None = None,
    course_type: str | None = None,
    teacher_name: str | None = None,
    site_id: int | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    plan_category: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List teaching plans based on education schedules."""
    _auto_complete_past_confirmed_schedules(db)
    query = db.query(EducationSchedule).filter(EducationSchedule.is_deleted.is_(False))
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                EducationSchedule.course_name.ilike(like),
                EducationSchedule.teacher_name.ilike(like),
                _json_text_ilike(EducationSchedule.teacher_names, normalized_keyword),
                EducationSchedule.site_name.ilike(like),
            )
        )
    if course_type:
        query = query.filter(EducationSchedule.course_type == course_type)
    if teacher_name:
        normalized_teacher_name = teacher_name.strip()
        like = f"%{normalized_teacher_name}%"
        query = query.filter(or_(EducationSchedule.teacher_name.ilike(like), _json_text_ilike(EducationSchedule.teacher_names, normalized_teacher_name)))
    if site_id is not None:
        query = query.filter(EducationSchedule.site_id == site_id)
    if status:
        query = query.filter(EducationSchedule.status == status)
    if start_date:
        query = query.filter(EducationSchedule.start_time >= datetime.combine(datetime.fromisoformat(start_date).date(), time.min))
    if end_date:
        query = query.filter(EducationSchedule.start_time <= datetime.combine(datetime.fromisoformat(end_date).date(), time.max))
    normalized_category = _normalize_text(plan_category)
    today_start = datetime.combine(date.today(), time.min)
    if normalized_category == "UPCOMING":
        query = query.filter(EducationSchedule.start_time >= today_start)
        order_by = (EducationSchedule.start_time.asc(), EducationSchedule.id.asc())
    elif normalized_category == "ARCHIVED":
        query = query.filter(EducationSchedule.start_time < today_start)
        order_by = (EducationSchedule.start_time.desc(), EducationSchedule.id.desc())
    else:
        order_by = (EducationSchedule.created_at.desc(), EducationSchedule.id.desc())
    total = query.count()
    rows = query.order_by(*order_by).offset((page - 1) * page_size).limit(page_size).all()
    student_map = _schedule_student_map(db, [item.id for item in rows])
    return [serialize_teaching_plan(item, student_map.get(item.id, [])) for item in rows], total


def list_checkin_records(
    db: Session,
    *,
    keyword: str | None = None,
    course_type: str | None = None,
    teacher_name: str | None = None,
    site_id: int | None = None,
    sign_source: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int, dict[str, int | float]]:
    """List teaching plan check-in records with pagination and page stats."""
    query = (
        db.query(EducationScheduleStudent, EducationSchedule)
        .join(EducationSchedule, EducationSchedule.id == EducationScheduleStudent.schedule_id)
        .filter(EducationScheduleStudent.is_deleted.is_(False), EducationSchedule.is_deleted.is_(False))
        .filter(EducationScheduleStudent.attendance_status == "ATTENDED")
    )
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                EducationScheduleStudent.student_name.ilike(like),
                EducationScheduleStudent.phone.ilike(like),
                EducationScheduleStudent.student_no.ilike(like),
                EducationSchedule.course_name.ilike(like),
                EducationSchedule.teacher_name.ilike(like),
                EducationSchedule.site_name.ilike(like),
            )
        )
    if course_type:
        query = query.filter(EducationSchedule.course_type == course_type)
    normalized_teacher_name = _normalize_text(teacher_name)
    if normalized_teacher_name:
        query = query.filter(EducationSchedule.teacher_name.ilike(f"%{normalized_teacher_name}%"))
    if site_id is not None:
        query = query.filter(EducationSchedule.site_id == site_id)
    if sign_source:
        query = query.filter(EducationScheduleStudent.sign_source == sign_source)
    if start_date:
        query = query.filter(EducationSchedule.start_time >= datetime.combine(datetime.fromisoformat(start_date).date(), time.min))
    if end_date:
        query = query.filter(EducationSchedule.start_time <= datetime.combine(datetime.fromisoformat(end_date).date(), time.max))

    total = query.count()
    source_counts = {
        source: count
        for source, count in query.with_entities(EducationScheduleStudent.sign_source, func.count(EducationScheduleStudent.id))
        .group_by(EducationScheduleStudent.sign_source)
        .all()
    }
    rows = (
        query.order_by(
            func.coalesce(
                EducationScheduleStudent.afternoon_sign_time,
                EducationScheduleStudent.morning_sign_time,
                EducationSchedule.start_time,
                EducationScheduleStudent.created_at,
            ).desc(),
            EducationScheduleStudent.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    items = [serialize_checkin_record(student, schedule) for student, schedule in rows]
    return items, total, {
        "recordCount": total,
        "attendedCount": total,
        "qrcodeCount": source_counts.get("QRCODE", 0),
        "manualCount": source_counts.get("MANUAL", 0),
    }


def list_booking_records(
    db: Session,
    *,
    keyword: str | None = None,
    course_type: str | None = None,
    teacher_name: str | None = None,
    site_id: int | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    submitted_start_date: str | None = None,
    submitted_end_date: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int, dict[str, int]]:
    """List education booking records with pagination and summary stats."""
    query = db.query(EducationBookingRecord).filter(EducationBookingRecord.is_deleted.is_(False))
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                EducationBookingRecord.student_name.ilike(like),
                EducationBookingRecord.phone.ilike(like),
                EducationBookingRecord.student_no.ilike(like),
                EducationBookingRecord.course_name.ilike(like),
                EducationBookingRecord.teacher_name.ilike(like),
                cast(EducationBookingRecord.teacher_names, String).ilike(like),
                EducationBookingRecord.site_name.ilike(like),
            )
        )
    if course_type:
        query = query.filter(EducationBookingRecord.course_type == course_type)
    normalized_teacher_name = _normalize_text(teacher_name)
    if normalized_teacher_name:
        like = f"%{normalized_teacher_name}%"
        query = query.filter(or_(EducationBookingRecord.teacher_name.ilike(like), cast(EducationBookingRecord.teacher_names, String).ilike(like)))
    if site_id is not None:
        query = query.filter(EducationBookingRecord.site_id == site_id)
    if status:
        query = query.filter(EducationBookingRecord.status == status)
    if start_date:
        query = query.filter(EducationBookingRecord.start_time >= datetime.combine(datetime.fromisoformat(start_date).date(), time.min))
    if end_date:
        query = query.filter(EducationBookingRecord.start_time <= datetime.combine(datetime.fromisoformat(end_date).date(), time.max))
    if submitted_start_date:
        query = query.filter(EducationBookingRecord.submitted_at >= datetime.combine(datetime.fromisoformat(submitted_start_date).date(), time.min))
    if submitted_end_date:
        query = query.filter(EducationBookingRecord.submitted_at <= datetime.combine(datetime.fromisoformat(submitted_end_date).date(), time.max))

    total = query.count()
    status_counts = {
        row_status: count
        for row_status, count in query.with_entities(EducationBookingRecord.status, func.count(EducationBookingRecord.id))
        .group_by(EducationBookingRecord.status)
        .all()
    }
    today_start = datetime.combine(date.today(), time.min)
    today_end = datetime.combine(date.today(), time.max)
    rows = (
        query.order_by(EducationBookingRecord.created_at.desc(), EducationBookingRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    schedule_ids = [item.schedule_id for item in rows if item.schedule_id is not None]
    schedules = (
        db.query(EducationSchedule)
        .filter(EducationSchedule.id.in_(schedule_ids), EducationSchedule.is_deleted.is_(False))
        .all()
        if schedule_ids
        else []
    )
    schedule_map = {item.id: item for item in schedules}
    return [serialize_booking_record(item, schedule_map.get(item.schedule_id)) for item in rows], total, {
        "todayCount": query.filter(EducationBookingRecord.start_time >= today_start, EducationBookingRecord.start_time <= today_end).count(),
        "pendingCount": status_counts.get("PENDING", 0),
        "confirmedCount": status_counts.get("CONFIRMED", 0),
        "completedCount": status_counts.get("COMPLETED", 0),
        "cancelledCount": status_counts.get("CANCELLED", 0),
    }


def list_booking_student_options(
    db: Session,
    *,
    keyword: str | None = None,
    page_size: int = 10,
) -> list[dict[str, Any]]:
    """Return student options for manual booking."""
    query = db.query(Student).filter(Student.is_deleted.is_(False))
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                Student.student_name.ilike(like),
                Student.phone.ilike(like),
                Student.student_no.ilike(like),
            )
        )
    rows = query.order_by(Student.created_at.desc(), Student.id.desc()).limit(page_size).all()
    return [
        {
            "id": item.id,
            "studentNo": item.student_no,
            "studentName": item.student_name,
            "phone": item.phone,
        }
        for item in rows
    ]


def list_booking_schedule_options(
    db: Session,
    *,
    keyword: str | None = None,
    course_name: str | None = None,
    course_type: str | None = None,
    site_id: int | None = None,
    page_size: int = 10,
) -> list[dict[str, Any]]:
    """Return schedule options for manual booking."""
    _auto_complete_past_confirmed_schedules(db)
    query = db.query(EducationSchedule).filter(
        EducationSchedule.is_deleted.is_(False),
        EducationSchedule.status.in_(["PENDING", "CONFIRMED"]),
    )
    normalized_keyword = _normalize_text(keyword)
    normalized_course_name = _normalize_text(course_name)
    if normalized_course_name:
        query = query.filter(EducationSchedule.course_name == normalized_course_name)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                EducationSchedule.course_name.ilike(like),
                EducationSchedule.teacher_name.ilike(like),
                cast(EducationSchedule.teacher_names, String).ilike(like),
                EducationSchedule.site_name.ilike(like),
            )
        )
    if course_type:
        query = query.filter(EducationSchedule.course_type == course_type)
    if site_id is not None:
        query = query.filter(EducationSchedule.site_id == site_id)
    rows = query.order_by(EducationSchedule.start_time.asc(), EducationSchedule.id.asc()).limit(page_size).all()
    return [serialize_schedule(item) for item in rows]


def get_booking_record_detail(db: Session, booking_id: int) -> dict[str, Any]:
    """Return one education booking record detail."""
    item = _get_booking_record_or_404(db, booking_id)
    schedule = db.query(EducationSchedule).filter(EducationSchedule.id == item.schedule_id, EducationSchedule.is_deleted.is_(False)).first()
    return serialize_booking_record(item, schedule)


def get_booking_record_stats(db: Session) -> dict[str, int]:
    """Return education booking summary counters."""
    today_start = datetime.combine(date.today(), time.min)
    today_end = datetime.combine(date.today(), time.max)
    base = db.query(EducationBookingRecord).filter(EducationBookingRecord.is_deleted.is_(False))
    return {
        "todayCount": base.filter(EducationBookingRecord.start_time >= today_start, EducationBookingRecord.start_time <= today_end).count(),
        "pendingCount": base.filter(EducationBookingRecord.status == "PENDING").count(),
        "confirmedCount": base.filter(EducationBookingRecord.status == "CONFIRMED").count(),
        "cancelledCount": base.filter(EducationBookingRecord.status == "CANCELLED").count(),
        "completedCount": base.filter(EducationBookingRecord.status == "COMPLETED").count(),
    }


def _refresh_schedule_booked_count(db: Session, schedule_id: int) -> None:
    """Refresh the confirmed booking count on one schedule."""
    count = (
        db.query(EducationBookingRecord)
        .filter(
            EducationBookingRecord.schedule_id == schedule_id,
            EducationBookingRecord.is_deleted.is_(False),
            EducationBookingRecord.status.in_(["PENDING", "CONFIRMED", "COMPLETED"]),
        )
        .count()
    )
    schedule = db.query(EducationSchedule).filter(EducationSchedule.id == schedule_id, EducationSchedule.is_deleted.is_(False)).first()
    if schedule is not None:
        schedule.booked_count = count
        db.add(schedule)


def _booking_capacity_status(schedule: EducationSchedule) -> str:
    """Return a readable current capacity status for one schedule."""
    if schedule.capacity is None:
        return "未设置容量"
    active_count = schedule.booked_count or 0
    return f"{active_count}/{schedule.capacity}" if active_count < schedule.capacity else f"{active_count}/{schedule.capacity} 已满"


def booking_free_cancel_before_hours(db: Session) -> int:
    """Return configured free-cancel hours for student bookings."""
    row = (
        db.query(SystemConfig)
        .filter(SystemConfig.config_key == BOOKING_FREE_CANCEL_CONFIG_KEY, SystemConfig.status == "ACTIVE")
        .first()
    )
    try:
        value = int((row.config_value if row else "24") or 24)
    except (TypeError, ValueError):
        value = 24
    return max(0, min(value, 720))


def _booking_cancel_deadline(db: Session, schedule: EducationSchedule) -> tuple[datetime, dict[str, Any]]:
    """Return the free-cancel deadline and policy snapshot for one schedule."""
    hours = booking_free_cancel_before_hours(db)
    deadline = schedule.start_time - timedelta(hours=hours)
    return deadline, {"freeCancelBeforeHours": hours, "consumeWhenCancelWithinHours": True}


def _entitlement_remaining(item: StudentBookingEntitlement) -> int | None:
    """Return remaining count for a booking entitlement, or None for unlimited."""
    if item.total_count is None:
        return None
    return max(0, int(item.total_count or 0) - int(item.used_count or 0) - int(item.frozen_count or 0))


def serialize_booking_entitlement(item: StudentBookingEntitlement | None) -> dict[str, Any]:
    """Serialize one booking entitlement account."""
    if item is None:
        return {
            "hasBookingRight": False,
            "isUnlimited": False,
            "totalCount": 0,
            "usedCount": 0,
            "frozenCount": 0,
            "remainingCount": 0,
            "emptyReason": "当前服务暂未开通自主约课权益",
        }
    remaining = _entitlement_remaining(item)
    return {
        "id": item.id,
        "hasBookingRight": True,
        "isUnlimited": item.total_count is None,
        "totalCount": item.total_count,
        "usedCount": item.used_count or 0,
        "frozenCount": item.frozen_count or 0,
        "remainingCount": remaining,
        "validFrom": _serialize_time(item.valid_from),
        "validUntil": _serialize_time(item.valid_until),
        "status": item.status,
        "emptyReason": None,
    }


def _booking_sku_count(row: CourseProductSku, sku: CourseSku) -> tuple[int | None, bool]:
    """Return booking count from one product SKU row and whether it is unlimited."""
    config: dict[str, Any] = {}
    if isinstance(sku.activation_rule_config, dict):
        config.update(sku.activation_rule_config)
    if isinstance(row.rule_override, dict):
        config.update(row.rule_override)
    limit_type = str(config.get("bookingLimitType") or "").upper()
    if limit_type == "UNLIMITED":
        return None, True
    raw_count = row.limit_count or config.get("bookingLimitCount") or 1
    try:
        count = int(raw_count)
    except (TypeError, ValueError):
        count = 1
    try:
        quantity = int(row.quantity or 1)
    except (TypeError, ValueError):
        quantity = 1
    return max(1, count) * max(1, quantity), False


def _order_booking_entitlement_total(db: Session, order: COrder) -> tuple[int | None, bool]:
    """Return total booking entitlement count configured by one order product."""
    if order.product_id is None:
        return 0, False
    rows = (
        db.query(CourseProductSku, CourseSku)
        .join(CourseSku, CourseSku.id == CourseProductSku.sku_id)
        .filter(
            CourseProductSku.product_id == order.product_id,
            CourseProductSku.status == "ACTIVE",
            CourseSku.is_deleted.is_(False),
            CourseSku.status.in_(["ACTIVE", "PUBLISHED", "ENABLED", "ON_SALE"]),
            offline_booking_sku_filter(),
        )
        .all()
    )
    total = 0
    has_unlimited = False
    for row, sku in rows:
        count, unlimited = _booking_sku_count(row, sku)
        if unlimited:
            has_unlimited = True
        elif count is not None:
            total += count
    if has_unlimited:
        return None, True
    return total, False


def ensure_order_booking_entitlement(db: Session, order: COrder, operator_id: int | None = None) -> StudentBookingEntitlement | None:
    """Ensure an active booking entitlement account exists for one effective order."""
    if order.student_id is None:
        return None
    total_count, is_unlimited = _order_booking_entitlement_total(db, order)
    if not is_unlimited and int(total_count or 0) <= 0:
        return None
    row = (
        db.query(StudentBookingEntitlement)
        .filter(
            StudentBookingEntitlement.order_id == order.id,
            StudentBookingEntitlement.student_id == order.student_id,
            StudentBookingEntitlement.source_type == "ORDER_PURCHASE",
            StudentBookingEntitlement.is_deleted.is_(False),
        )
        .first()
    )
    now = datetime.now()
    if row is None:
        row = StudentBookingEntitlement(
            student_id=order.student_id,
            order_id=order.id,
            product_id=order.product_id,
            source_type="ORDER_PURCHASE",
            source_id=order.id,
            certificate_name=order.certificate_name,
            total_count=None if is_unlimited else int(total_count or 0),
            used_count=0,
            frozen_count=0,
            valid_from=order.paid_at or order.created_at or now,
            valid_until=order.expire_at,
            status="ACTIVE",
            created_by=operator_id,
            updated_by=operator_id,
            remark=f"订单生效生成约课权益，订单号：{order.order_no}",
        )
        db.add(row)
        db.flush()
        _write_entitlement_log(
            db,
            row,
            "GRANT",
            row.total_count or 0,
            reason="订单购买生成约课权益",
            operator_type="SYSTEM",
            operator_id=operator_id,
        )
        return row
    next_total = None if is_unlimited else int(total_count or 0)
    changed = row.total_count != next_total or row.product_id != order.product_id or row.valid_until != order.expire_at
    if changed:
        before_total = row.total_count
        row.total_count = next_total
        row.product_id = order.product_id
        row.certificate_name = order.certificate_name
        row.valid_until = order.expire_at
        row.updated_by = operator_id
        db.add(row)
        _write_entitlement_log(
            db,
            row,
            "ADJUST_ADD" if (next_total or 0) >= (before_total or 0) else "ADJUST_DEDUCT",
            abs((next_total or 0) - (before_total or 0)),
            reason="订单权益配置变更同步",
            operator_type="SYSTEM",
            operator_id=operator_id,
        )
    return row


def _active_booking_entitlement_for_order(db: Session, order: COrder) -> StudentBookingEntitlement | None:
    """Return the active booking entitlement account for one order."""
    row = ensure_order_booking_entitlement(db, order, order.updated_by or order.created_by)
    if row is None:
        return None
    if row.status not in BOOKING_ACTIVE_ENTITLEMENT_STATUSES or row.is_deleted:
        return None
    now = datetime.now(row.valid_until.tzinfo) if row.valid_until and row.valid_until.tzinfo else datetime.now()
    if row.valid_until and row.valid_until < now:
        return None
    return row


def _write_entitlement_log(
    db: Session,
    entitlement: StudentBookingEntitlement,
    change_type: str,
    change_count: int,
    *,
    booking_id: int | None = None,
    schedule_id: int | None = None,
    reason: str | None = None,
    operator_type: str = "SYSTEM",
    operator_id: int | None = None,
    before: tuple[int | None, int, int, int | None] | None = None,
) -> StudentBookingEntitlementLog:
    """Write one booking entitlement change log."""
    if before is None:
        before = (
            entitlement.total_count,
            int(entitlement.used_count or 0),
            int(entitlement.frozen_count or 0),
            _entitlement_remaining(entitlement),
        )
    log = StudentBookingEntitlementLog(
        entitlement_id=entitlement.id,
        student_id=entitlement.student_id,
        order_id=entitlement.order_id,
        booking_id=booking_id,
        schedule_id=schedule_id,
        change_type=change_type,
        change_count=change_count,
        before_total=before[0],
        before_used=before[1],
        before_frozen=before[2],
        before_remaining=before[3],
        after_total=entitlement.total_count,
        after_used=int(entitlement.used_count or 0),
        after_frozen=int(entitlement.frozen_count or 0),
        after_remaining=_entitlement_remaining(entitlement),
        reason=reason,
        operator_type=operator_type,
        operator_id=operator_id,
    )
    db.add(log)
    db.flush()
    return log


def freeze_booking_entitlement(
    db: Session,
    entitlement: StudentBookingEntitlement,
    *,
    booking_id: int,
    schedule_id: int,
    count: int = 1,
    operator_type: str = "SYSTEM",
    operator_id: int | None = None,
) -> StudentBookingEntitlementLog:
    """Freeze booking entitlement count for one pending booking."""
    before = (entitlement.total_count, int(entitlement.used_count or 0), int(entitlement.frozen_count or 0), _entitlement_remaining(entitlement))
    remaining = before[3]
    if remaining is not None and remaining < count:
        raise AppError("EDU-BOOKING-ENTITLEMENT-NOT-ENOUGH", "约课权益次数不足", 400)
    entitlement.frozen_count = int(entitlement.frozen_count or 0) + count
    entitlement.updated_by = operator_id
    db.add(entitlement)
    return _write_entitlement_log(
        db,
        entitlement,
        "FREEZE",
        count,
        booking_id=booking_id,
        schedule_id=schedule_id,
        reason="提交预约冻结约课权益",
        operator_type=operator_type,
        operator_id=operator_id,
        before=before,
    )


def release_booking_entitlement(
    db: Session,
    item: EducationBookingRecord,
    *,
    reason: str,
    operator_type: str = "SYSTEM",
    operator_id: int | None = None,
) -> StudentBookingEntitlementLog | None:
    """Release frozen entitlement count for one booking."""
    if item.entitlement_id is None or item.release_log_id is not None or item.consume_log_id is not None:
        return None
    entitlement = db.query(StudentBookingEntitlement).filter(StudentBookingEntitlement.id == item.entitlement_id).with_for_update().first()
    if entitlement is None:
        return None
    count = int(item.booking_cost_count or 1)
    before = (entitlement.total_count, int(entitlement.used_count or 0), int(entitlement.frozen_count or 0), _entitlement_remaining(entitlement))
    entitlement.frozen_count = max(0, int(entitlement.frozen_count or 0) - count)
    entitlement.updated_by = None if operator_type == "STUDENT" else operator_id
    db.add(entitlement)
    log = _write_entitlement_log(
        db,
        entitlement,
        "RELEASE",
        count,
        booking_id=item.id,
        schedule_id=item.schedule_id,
        reason=reason,
        operator_type=operator_type,
        operator_id=operator_id,
        before=before,
    )
    item.release_log_id = log.id
    item.entitlement_status = "已释放"
    return log


def consume_booking_entitlement(
    db: Session,
    item: EducationBookingRecord,
    *,
    reason: str,
    change_type: str = "CONSUME",
    operator_type: str = "SYSTEM",
    operator_id: int | None = None,
) -> StudentBookingEntitlementLog | None:
    """Convert frozen entitlement count to consumed count for one booking."""
    if item.entitlement_id is None or item.consume_log_id is not None or item.release_log_id is not None:
        return None
    entitlement = db.query(StudentBookingEntitlement).filter(StudentBookingEntitlement.id == item.entitlement_id).with_for_update().first()
    if entitlement is None:
        return None
    count = int(item.booking_cost_count or 1)
    before = (entitlement.total_count, int(entitlement.used_count or 0), int(entitlement.frozen_count or 0), _entitlement_remaining(entitlement))
    entitlement.frozen_count = max(0, int(entitlement.frozen_count or 0) - count)
    entitlement.used_count = int(entitlement.used_count or 0) + count
    entitlement.updated_by = None if operator_type == "STUDENT" else operator_id
    db.add(entitlement)
    log = _write_entitlement_log(
        db,
        entitlement,
        change_type,
        count,
        booking_id=item.id,
        schedule_id=item.schedule_id,
        reason=reason,
        operator_type=operator_type,
        operator_id=operator_id,
        before=before,
    )
    item.consume_log_id = log.id
    item.entitlement_status = "已消耗"
    return log


def _ensure_booking_available(db: Session, student_id: int, schedule: EducationSchedule) -> None:
    """Validate duplicate and time conflict rules for a student booking."""
    active_statuses = ["PENDING", "CONFIRMED"]
    duplicate = (
        db.query(EducationBookingRecord.id)
        .filter(
            EducationBookingRecord.student_id == student_id,
            EducationBookingRecord.schedule_id == schedule.id,
            EducationBookingRecord.status.in_(active_statuses),
            EducationBookingRecord.is_deleted.is_(False),
        )
        .first()
    )
    if duplicate is not None:
        raise AppError("EDU-BOOKING-CREATE-DUPLICATE-001", "该学员已预约当前课节", 400)
    conflict = (
        db.query(EducationBookingRecord)
        .filter(
            EducationBookingRecord.student_id == student_id,
            EducationBookingRecord.status.in_(active_statuses),
            EducationBookingRecord.is_deleted.is_(False),
            EducationBookingRecord.start_time < schedule.end_time,
            EducationBookingRecord.end_time > schedule.start_time,
        )
        .first()
    )
    if conflict is not None:
        raise AppError("EDU-BOOKING-CREATE-TIME-CONFLICT-001", f"该学员已预约同时间段课程【{conflict.course_name}】", 400)
    if schedule.capacity is not None and schedule.booked_count >= schedule.capacity:
        raise AppError("EDU-BOOKING-CREATE-CAPACITY-001", "当前课节容量已满", 400)


def _bind_booking_to_schedule_student(db: Session, item: EducationBookingRecord, operator_id: int) -> int | None:
    """Bind one confirmed booking record to the teaching plan student list."""
    if item.student_id is None:
        return None
    row = (
        db.query(EducationScheduleStudent)
        .filter(
            EducationScheduleStudent.schedule_id == item.schedule_id,
            EducationScheduleStudent.student_id == item.student_id,
        )
        .first()
    )
    if row is None:
        row = EducationScheduleStudent(
            schedule_id=item.schedule_id,
            student_id=item.student_id,
            student_name=item.student_name,
            phone=item.phone,
            student_no=item.student_no,
            attendance_status="PENDING",
            created_by=operator_id,
            updated_by=operator_id,
            remark=f"预约确认自动加入，预约记录ID：{item.id}",
        )
        db.add(row)
        db.flush()
        return row.id
    if row.is_deleted:
        row.is_deleted = False
        row.student_name = item.student_name
        row.phone = item.phone
        row.student_no = item.student_no
        row.attendance_status = row.attendance_status or "PENDING"
        row.updated_by = operator_id
        row.remark = f"预约确认自动恢复，预约记录ID：{item.id}"
        db.add(row)
        return row.id
    row.student_name = item.student_name
    row.phone = item.phone
    row.student_no = item.student_no
    row.updated_by = operator_id
    db.add(row)
    return row.id


def create_booking_record(
    db: Session,
    payload: EducationBookingCreateRequest,
    operator_id: int,
    *,
    order: COrder | None = None,
    operator_type: str = "ADMIN",
) -> dict[str, Any]:
    """Create one manual student booking record."""
    student = db.query(Student).filter(Student.id == payload.student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("EDU-BOOKING-CREATE-STUDENT-NOT-FOUND-001", "学员不存在", 404)
    schedule = _get_schedule_or_404(db, payload.schedule_id)
    if schedule.status not in {"PENDING", "CONFIRMED"}:
        raise AppError("EDU-BOOKING-CREATE-SCHEDULE-STATUS-001", "当前课节状态不可预约", 400)
    _ensure_booking_available(db, student.id, schedule)
    entitlement = _active_booking_entitlement_for_order(db, order) if order is not None else None
    if order is not None and entitlement is None:
        raise AppError("EDU-BOOKING-ENTITLEMENT-MISSING", "当前服务暂无可用约课权益", 403)
    cancel_deadline_at, cancel_policy_snapshot = _booking_cancel_deadline(db, schedule)
    now = datetime.now()
    item = EducationBookingRecord(
        schedule_id=schedule.id,
        student_id=student.id,
        student_name=student.student_name,
        phone=student.phone,
        student_no=student.student_no,
        course_name=schedule.course_name,
        certificate_short_name=schedule.certificate_short_name or _certificate_short_name_from_course(schedule.course_name),
        course_type=schedule.course_type,
        teacher_id=schedule.teacher_id,
        teacher_name=schedule.teacher_name,
        teacher_ids=schedule.teacher_ids,
        teacher_names=schedule.teacher_names,
        site_id=schedule.site_id,
        site_name=schedule.site_name,
        start_time=schedule.start_time,
        end_time=schedule.end_time,
        status="PENDING",
        entitlement_id=entitlement.id if entitlement else None,
        booking_cost_count=1,
        cancel_deadline_at=cancel_deadline_at,
        cancel_policy_snapshot=cancel_policy_snapshot,
        approval_mode="MANUAL",
        entitlement_status="已冻结" if entitlement else "待核对",
        capacity_status=_booking_capacity_status(schedule),
        site_status="待核对",
        submitted_at=now,
        created_by=operator_id,
        updated_by=operator_id,
        remark=_normalize_text(payload.remark),
    )
    db.add(item)
    db.flush()
    if entitlement is not None:
        log = freeze_booking_entitlement(
            db,
            entitlement,
            booking_id=item.id,
            schedule_id=schedule.id,
            count=item.booking_cost_count,
            operator_type=operator_type,
            operator_id=operator_id,
        )
        item.freeze_log_id = log.id
        db.add(item)
    _refresh_schedule_booked_count(db, schedule.id)
    db.commit()
    db.refresh(item)
    result = serialize_booking_record(item)
    set_audit_target("education_booking_record", item.id, item.student_name)
    set_audit_content(f"为学员【{item.student_name}】预约课程【{item.course_name}】")
    set_audit_diff({"after": result})
    return result


def confirm_booking_record(db: Session, booking_id: int, payload: EducationBookingHandleRequest, operator_id: int) -> dict[str, Any]:
    """Confirm one education booking record."""
    item = _get_booking_record_or_404(db, booking_id)
    if item.status in {"CANCELLED", "COMPLETED", "REJECTED", "SCHEDULE_CANCELLED"}:
        raise AppError("EDU-BOOKING-CONFIRM-STATUS-001", "当前预约状态不可确认", 400)
    before = serialize_booking_record(item)
    now = datetime.now()
    item.status = "CONFIRMED"
    item.confirmed_at = item.confirmed_at or now
    item.handled_at = now
    item.handled_by = operator_id
    item.handle_remark = payload.handle_remark
    item.updated_by = operator_id
    db.add(item)
    schedule_student_id = _bind_booking_to_schedule_student(db, item, operator_id)
    _refresh_schedule_booked_count(db, item.schedule_id)
    db.commit()
    db.refresh(item)
    after = serialize_booking_record(item)
    set_audit_target("education_booking_record", item.id, item.student_name)
    set_audit_content(f"确认学员【{item.student_name}】预约【{item.course_name}】")
    set_audit_diff({"before": before, "after": after, "scheduleStudentId": schedule_student_id})
    return after


def cancel_booking_record(
    db: Session,
    booking_id: int,
    payload: EducationBookingHandleRequest,
    operator_id: int,
    *,
    operator_type: str = "ADMIN",
) -> dict[str, Any]:
    """Cancel one education booking record."""
    item = _get_booking_record_or_404(db, booking_id)
    if item.status in {"CANCELLED", "COMPLETED", "REJECTED", "SCHEDULE_CANCELLED"}:
        raise AppError("EDU-BOOKING-CANCEL-STATUS-001", "当前预约状态不可取消", 400)
    before = serialize_booking_record(item)
    now = datetime.now()
    item.status = "CANCELLED"
    item.canceled_at = item.canceled_at or now
    item.handled_at = now
    item.handled_by = None if operator_type == "STUDENT" else operator_id
    item.handle_remark = payload.handle_remark
    item.updated_by = operator_id
    if item.entitlement_id is not None:
        deadline = item.cancel_deadline_at or (item.start_time - timedelta(hours=booking_free_cancel_before_hours(db)))
        comparison_now = datetime.now(deadline.tzinfo) if deadline.tzinfo else now
        if comparison_now <= deadline:
            release_booking_entitlement(db, item, reason="开课前免费取消释放约课权益", operator_type=operator_type, operator_id=operator_id)
        else:
            consume_booking_entitlement(db, item, reason="开课前不足免费取消时间取消，按规则消耗约课权益", operator_type=operator_type, operator_id=operator_id)
    db.add(item)
    _refresh_schedule_booked_count(db, item.schedule_id)
    db.commit()
    db.refresh(item)
    after = serialize_booking_record(item)
    set_audit_target("education_booking_record", item.id, item.student_name)
    set_audit_content(f"取消学员【{item.student_name}】预约【{item.course_name}】")
    set_audit_diff({"before": before, "after": after})
    return after


def reject_booking_record(db: Session, booking_id: int, payload: EducationBookingHandleRequest, operator_id: int) -> dict[str, Any]:
    """Reject one pending booking record and release frozen entitlement."""
    item = _get_booking_record_or_404(db, booking_id)
    if item.status != "PENDING":
        raise AppError("EDU-BOOKING-REJECT-STATUS-001", "只能拒绝待确认预约", 400)
    if not payload.handle_remark:
        raise AppError("EDU-BOOKING-REJECT-REASON-001", "请填写拒绝原因", 400)
    before = serialize_booking_record(item)
    now = datetime.now()
    item.status = "REJECTED"
    item.rejected_at = now
    item.rejected_by = operator_id
    item.reject_reason = payload.handle_remark
    item.handled_at = now
    item.handled_by = operator_id
    item.handle_remark = payload.handle_remark
    item.updated_by = operator_id
    release_booking_entitlement(db, item, reason="后台拒绝预约释放约课权益", operator_type="ADMIN", operator_id=operator_id)
    db.add(item)
    _refresh_schedule_booked_count(db, item.schedule_id)
    db.commit()
    db.refresh(item)
    after = serialize_booking_record(item)
    set_audit_target("education_booking_record", item.id, item.student_name)
    set_audit_content(f"拒绝学员【{item.student_name}】预约【{item.course_name}】，原因：{payload.handle_remark}")
    set_audit_diff({"before": before, "after": after})
    return after


def batch_confirm_booking_records(db: Session, payload: EducationBookingBatchConfirmRequest, operator_id: int) -> dict[str, Any]:
    """Confirm multiple education booking records."""
    rows = (
        db.query(EducationBookingRecord)
        .filter(EducationBookingRecord.id.in_(payload.booking_ids), EducationBookingRecord.is_deleted.is_(False))
        .all()
    )
    row_map = {item.id: item for item in rows}
    missing_ids = [item_id for item_id in payload.booking_ids if item_id not in row_map]
    if missing_ids:
        raise AppError("EDU-BOOKING-BATCH-CONFIRM-MISSING-001", f"预约记录不存在：{missing_ids[:5]}", 404)
    now = datetime.now()
    changed: list[dict[str, Any]] = []
    schedule_ids: set[int] = set()
    for item_id in payload.booking_ids:
        item = row_map[item_id]
        if item.status not in {"PENDING", "CONFIRMED"}:
            continue
        before = serialize_booking_record(item)
        item.status = "CONFIRMED"
        item.confirmed_at = item.confirmed_at or now
        item.handled_at = now
        item.handled_by = operator_id
        item.handle_remark = payload.handle_remark
        item.updated_by = operator_id
        db.add(item)
        schedule_student_id = _bind_booking_to_schedule_student(db, item, operator_id)
        schedule_ids.add(item.schedule_id)
        changed.append({"before": before, "afterId": item.id, "scheduleStudentId": schedule_student_id})
    for schedule_id in schedule_ids:
        _refresh_schedule_booked_count(db, schedule_id)
    db.commit()
    set_audit_target("education_booking_record", payload.booking_ids[0], f"批量确认预约{len(changed)}条")
    set_audit_content(f"批量确认预约{len(changed)}条")
    set_audit_diff({"bookingIds": payload.booking_ids, "changed": changed})
    return {"confirmedCount": len(changed), "bookingIds": payload.booking_ids}


def send_booking_reschedule_notice(db: Session, booking_id: int, payload: EducationBookingHandleRequest, operator_id: int) -> dict[str, Any]:
    """Record one booking reschedule notice or move booking to another schedule."""
    item = _get_booking_record_or_404(db, booking_id)
    before = serialize_booking_record(item)
    old_schedule_id = item.schedule_id
    target_schedule: EducationSchedule | None = None
    handled_at = datetime.now()
    if payload.target_schedule_id is not None:
        if item.status != "PENDING":
            raise AppError("EDU-BOOKING-RESCHEDULE-STATUS-001", "只能改约待确认预约", 400)
        if payload.target_schedule_id == item.schedule_id:
            raise AppError("EDU-BOOKING-RESCHEDULE-SAME-SCHEDULE-001", "目标课程不能和当前课程相同", 400)
        target_schedule = _get_schedule_or_404(db, payload.target_schedule_id)
        if _normalize_text(target_schedule.course_name) != _normalize_text(item.course_name):
            raise AppError("EDU-BOOKING-RESCHEDULE-COURSE-001", "改约课程必须和当前预约课程一致", 400)
        if target_schedule.status not in {"PENDING", "CONFIRMED"}:
            raise AppError("EDU-BOOKING-RESCHEDULE-SCHEDULE-STATUS-001", "目标课程状态不可预约", 400)
        if target_schedule.start_time <= item.start_time:
            raise AppError("EDU-BOOKING-RESCHEDULE-TIME-001", "请选择当前课程之后的目标课程", 400)
        if item.student_id is not None:
            _ensure_booking_available(db, item.student_id, target_schedule)
        item.reschedule_snapshot = _build_booking_reschedule_snapshot(item, target_schedule, handled_at, payload.handle_remark)
        item.schedule_id = target_schedule.id
        item.course_name = target_schedule.course_name
        item.certificate_short_name = target_schedule.certificate_short_name or _certificate_short_name_from_course(target_schedule.course_name)
        item.course_type = target_schedule.course_type
        item.teacher_id = target_schedule.teacher_id
        item.teacher_name = target_schedule.teacher_name
        item.teacher_ids = target_schedule.teacher_ids
        item.teacher_names = target_schedule.teacher_names
        item.site_id = target_schedule.site_id
        item.site_name = target_schedule.site_name
        item.start_time = target_schedule.start_time
        item.end_time = target_schedule.end_time
        item.capacity_status = _booking_capacity_status(target_schedule)
        item.site_status = "待核对"
    item.reschedule_notice_sent_at = handled_at
    item.handled_at = handled_at
    item.handled_by = operator_id
    item.handle_remark = payload.handle_remark
    item.updated_by = operator_id
    db.add(item)
    if payload.target_schedule_id is not None:
        _refresh_schedule_booked_count(db, old_schedule_id)
        _refresh_schedule_booked_count(db, item.schedule_id)
    db.commit()
    db.refresh(item)
    after = serialize_booking_record(item, target_schedule)
    set_audit_target("education_booking_record", item.id, item.student_name)
    action_text = f"将学员【{item.student_name}】预约改到课程【{item.course_name}】" if payload.target_schedule_id is not None else f"向学员【{item.student_name}】发送预约【{item.course_name}】改约通知"
    set_audit_content(action_text)
    set_audit_diff({"before": before, "after": after, "oldScheduleId": old_schedule_id, "targetScheduleId": payload.target_schedule_id})
    return after


def list_teachers(
    db: Session,
    *,
    keyword: str | None = None,
    teacher_type: str | None = None,
    subject: str | None = None,
    site_id: int | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationTeacher], int, dict[int, list[EducationTeacherSite]]]:
    """List education teachers with pagination."""
    query = db.query(EducationTeacher).filter(EducationTeacher.is_deleted.is_(False))
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(or_(EducationTeacher.teacher_name.ilike(like), EducationTeacher.phone.ilike(like)))
    if teacher_type:
        query = query.filter(EducationTeacher.teacher_type == teacher_type)
    normalized_subject = _normalize_text(subject)
    if normalized_subject:
        query = query.filter(cast(EducationTeacher.subjects, String).ilike(f'%"{normalized_subject}"%'))
    if site_id is not None:
        query = query.join(EducationTeacherSite, EducationTeacherSite.teacher_id == EducationTeacher.id).filter(EducationTeacherSite.site_id == site_id)
    if status:
        query = query.filter(EducationTeacher.status == status)
    total = query.count()
    rows = (
        query.order_by(EducationTeacher.created_at.desc(), EducationTeacher.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    _apply_teacher_course_counts(db, rows)
    site_map = _teacher_site_map(db, [item.id for item in rows])
    return rows, total, site_map


def list_auto_schedule_rules(
    db: Session,
    *,
    keyword: str | None = None,
    site_id: int | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[
    list[EducationAutoScheduleRule],
    int,
    dict[int, list[EducationAutoScheduleRuleSite]],
    dict[int, list[EducationAutoScheduleRuleTeacher]],
    dict[int, list[EducationAutoScheduleExcludeDate]],
]:
    """List auto schedule rules with pagination."""
    query = db.query(EducationAutoScheduleRule).filter(EducationAutoScheduleRule.is_deleted.is_(False))
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                EducationAutoScheduleRule.rule_code.ilike(like),
                EducationAutoScheduleRule.rule_name.ilike(like),
                EducationAutoScheduleRule.course_name.ilike(like),
            )
        )
    if site_id is not None:
        query = query.join(EducationAutoScheduleRuleSite, EducationAutoScheduleRuleSite.rule_id == EducationAutoScheduleRule.id).filter(
            EducationAutoScheduleRuleSite.site_id == site_id
        )
    if status:
        query = query.filter(EducationAutoScheduleRule.status == status)
    total = query.count()
    rows = (
        query.order_by(EducationAutoScheduleRule.created_at.desc(), EducationAutoScheduleRule.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    site_map, teacher_map, exclude_date_map = _auto_schedule_rule_relation_maps(db, [item.id for item in rows])
    return rows, total, site_map, teacher_map, exclude_date_map


def list_classes(
    db: Session,
    *,
    keyword: str | None = None,
    head_teacher_id: int | None = None,
    status: str | None = None,
    current_user: UnifiedUser | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationClass], int]:
    """List education classes with backend pagination."""
    query = db.query(EducationClass).filter(EducationClass.is_deleted.is_(False))
    if current_user is not None:
        _, visible_user_ids = _get_scope_user_ids(db, current_user, EDUCATION_CLASS_SCOPE_MODULE)
        query = _apply_class_scope(query, visible_user_ids)
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(or_(EducationClass.class_name.ilike(like), EducationClass.class_no.ilike(like), EducationClass.head_teacher_name.ilike(like)))
    if head_teacher_id is not None:
        query = query.filter(EducationClass.head_teacher_id == head_teacher_id)
    if status:
        query = query.filter(EducationClass.status == status)
    total = query.count()
    rows = query.order_by(EducationClass.created_at.desc(), EducationClass.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    count_map = _class_student_count_map(db, [item.id for item in rows])
    for item in rows:
        set_committed_value(item, "student_count", count_map.get(item.id, 0))
    return rows, total


def list_class_rules(
    db: Session,
    *,
    keyword: str | None = None,
    certificate_id: int | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationClassRule], int, dict[int, list[EducationClassRuleProduct]], dict[int, list[EducationClassRuleTeacher]]]:
    """List education class rules with backend pagination."""
    query = db.query(EducationClassRule).filter(EducationClassRule.is_deleted.is_(False))
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(or_(EducationClassRule.rule_name.ilike(like), EducationClassRule.certificate_name_snapshot.ilike(like)))
    if certificate_id is not None:
        query = query.filter(EducationClassRule.certificate_id == certificate_id)
    if status:
        query = query.filter(EducationClassRule.status == status)
    total = query.count()
    rows = query.order_by(EducationClassRule.created_at.desc(), EducationClassRule.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    product_map, teacher_map = _class_rule_relation_maps(db, [item.id for item in rows])
    return rows, total, product_map, teacher_map


def list_class_assignment_records(
    db: Session,
    *,
    keyword: str | None = None,
    product_name: str | None = None,
    product_id: int | None = None,
    rule_id: int | None = None,
    head_teacher_id: int | None = None,
    assigned_at_start: str | None = None,
    assigned_at_end: str | None = None,
    status: str | None = None,
    assignment_scope: str | None = None,
    current_user: UnifiedUser | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationClassAssignmentRecord], int]:
    """List automatic class assignment records with backend pagination."""
    query = db.query(EducationClassAssignmentRecord).filter(EducationClassAssignmentRecord.is_deleted.is_(False))
    if current_user is not None:
        _, visible_user_ids = _get_scope_user_ids(db, current_user, EDUCATION_CLASS_SCOPE_MODULE)
        query = _apply_class_assignment_scope(query, visible_user_ids)
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                EducationClassAssignmentRecord.order_no.ilike(like),
                EducationClassAssignmentRecord.student_name_snapshot.ilike(like),
                EducationClassAssignmentRecord.phone_snapshot.ilike(like),
                EducationClassAssignmentRecord.product_name_snapshot.ilike(like),
                EducationClassAssignmentRecord.rule_name_snapshot.ilike(like),
                EducationClassAssignmentRecord.class_name_snapshot.ilike(like),
            )
        )
    normalized_product_name = _normalize_text(product_name)
    if normalized_product_name:
        query = query.filter(EducationClassAssignmentRecord.product_name_snapshot.ilike(f"%{normalized_product_name}%"))
    if product_id is not None:
        query = query.filter(EducationClassAssignmentRecord.product_id == product_id)
    if rule_id is not None:
        query = query.filter(EducationClassAssignmentRecord.rule_id == rule_id)
    if head_teacher_id is not None:
        query = query.filter(EducationClassAssignmentRecord.head_teacher_id == head_teacher_id)
    assigned_start = _parse_assignment_time_boundary(assigned_at_start)
    assigned_end = _parse_assignment_time_boundary(assigned_at_end)
    if assignment_scope == "PENDING":
        if assigned_start is not None:
            query = query.filter(EducationClassAssignmentRecord.created_at >= assigned_start)
        if assigned_end is not None:
            query = query.filter(EducationClassAssignmentRecord.created_at <= assigned_end)
        query = query.filter(EducationClassAssignmentRecord.status == "FAILED")
    elif assignment_scope == "PENDING_CONFIRM":
        if assigned_start is not None:
            query = query.filter(EducationClassAssignmentRecord.created_at >= assigned_start)
        if assigned_end is not None:
            query = query.filter(EducationClassAssignmentRecord.created_at <= assigned_end)
        query = query.filter(EducationClassAssignmentRecord.status == "PENDING_CONFIRM")
    elif assignment_scope == "ASSIGNED":
        if assigned_start is not None:
            query = query.filter(EducationClassAssignmentRecord.handled_at >= assigned_start)
        if assigned_end is not None:
            query = query.filter(EducationClassAssignmentRecord.handled_at <= assigned_end)
        query = query.filter(EducationClassAssignmentRecord.status.in_(["SUCCESS", "IGNORED"]))
    if status:
        query = query.filter(EducationClassAssignmentRecord.status == status)
    total = query.count()
    rows = (
        query.order_by(EducationClassAssignmentRecord.created_at.desc(), EducationClassAssignmentRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def class_assignment_student_id_card_map(db: Session, records: list[EducationClassAssignmentRecord]) -> dict[int, str | None]:
    """Return student ID-card numbers keyed by student id for class assignment records."""
    student_ids = sorted({row.student_id for row in records if row.student_id})
    if not student_ids:
        return {}
    rows = (
        db.query(Student.id, Student.id_card_no)
        .filter(Student.id.in_(student_ids), Student.is_deleted.is_(False))
        .all()
    )
    return {student_id: id_card_no for student_id, id_card_no in rows}


def batch_assign_class_assignment_records(
    db: Session,
    payload: EducationClassAssignmentBatchAssignRequest,
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Assign selected paid orders to one head-teacher class and mark records as pending confirmation."""
    class_item = _get_class_or_404(db, payload.class_id)
    record_ids = list(dict.fromkeys(payload.record_ids))
    rows = (
        db.query(EducationClassAssignmentRecord)
        .filter(
            EducationClassAssignmentRecord.id.in_(record_ids),
            EducationClassAssignmentRecord.is_deleted.is_(False),
        )
        .order_by(EducationClassAssignmentRecord.id.asc())
        .all()
    )
    found_ids = {item.id for item in rows}
    missing_ids = [record_id for record_id in record_ids if record_id not in found_ids]
    if missing_ids:
        raise AppError("EDU-CLASS-ASSIGNMENT-BATCH-ASSIGN-NOT-FOUND-001", f"分班记录不存在：{missing_ids[:10]}", 404)

    results: list[dict[str, Any]] = []
    success_count = 0
    failed_count = 0
    skipped_count = 0
    for record in rows:
        try:
            order = db.query(COrder).filter(COrder.id == record.order_id, COrder.is_deleted.is_(False)).first()
            student = db.query(Student).filter(Student.id == record.student_id, Student.is_deleted.is_(False)).first() if record.student_id else None
            if order is None:
                raise AppError("EDU-CLASS-ASSIGNMENT-ORDER-NOT-FOUND-002", "关联订单不存在", 404)
            if student is None:
                raise AppError("EDU-CLASS-ASSIGNMENT-STUDENT-NOT-FOUND-001", "关联学员不存在", 404)
            source_class_id = order.teaching_class_id
            record.class_id = class_item.id
            record.class_name_snapshot = class_item.class_name
            record.head_teacher_id = class_item.head_teacher_id
            record.head_teacher_name_snapshot = class_item.head_teacher_name
            record.status = "PENDING_CONFIRM"
            record.failure_reason = None
            record.handled_by = operator.id
            record.handled_at = datetime.now()
            record.updated_by = operator.id
            db.add(record)
            db.flush()
            results.append(
                {
                    "recordId": record.id,
                    "orderId": order.id,
                    "orderNo": order.order_no,
                    "classId": class_item.id,
                    "className": class_item.class_name,
                    "headTeacherId": class_item.head_teacher_id,
                    "headTeacherName": class_item.head_teacher_name,
                    "sourceClassId": source_class_id,
                    "status": "PENDING_CONFIRM",
                }
            )
            success_count += 1
        except Exception as exc:
            failed_count += 1
            results.append(
                {
                    "recordId": record.id,
                    "orderId": record.order_id,
                    "orderNo": record.order_no,
                    "status": "FAILED",
                    "failureReason": (getattr(exc, "message", None) or str(exc))[:1000],
                }
            )
    db.commit()
    set_audit_target("education_class_assignment_record", record_ids[0], f"班主任分配{len(record_ids)}条")
    set_audit_content(f"班主任分配待确认分班{len(record_ids)}条")
    set_audit_diff({"recordIds": record_ids, "classId": class_item.id, "results": results})
    return {
        "items": results,
        "totalCount": len(results),
        "successCount": success_count,
        "failedCount": failed_count,
        "skippedCount": skipped_count,
    }


def batch_confirm_class_assignment_records(
    db: Session,
    payload: EducationClassAssignmentBatchConfirmRequest,
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Confirm selected pending class assignment records into the assigned state."""
    record_ids = list(dict.fromkeys(payload.record_ids))
    rows = (
        db.query(EducationClassAssignmentRecord)
        .filter(
            EducationClassAssignmentRecord.id.in_(record_ids),
            EducationClassAssignmentRecord.is_deleted.is_(False),
            EducationClassAssignmentRecord.status == "PENDING_CONFIRM",
        )
        .order_by(EducationClassAssignmentRecord.id.asc())
        .all()
    )
    rows = [row for row in rows if row.head_teacher_id == operator.id]
    found_ids = {item.id for item in rows}
    missing_ids = [record_id for record_id in record_ids if record_id not in found_ids]
    if missing_ids:
        raise AppError("EDU-CLASS-ASSIGNMENT-CONFIRM-FORBIDDEN-001", "只能确认分配给本人的待确认记录", 403)

    results: list[dict[str, Any]] = []
    success_count = 0
    failed_count = 0
    skipped_count = 0
    for record in rows:
        try:
            class_item = _get_class_or_404(db, record.class_id)
            if record.head_teacher_id != operator.id:
                raise AppError("EDU-CLASS-ASSIGNMENT-CONFIRM-FORBIDDEN-001", "只能确认分配给本人的待确认记录", 403)
            order = db.query(COrder).filter(COrder.id == record.order_id, COrder.is_deleted.is_(False)).first()
            student = db.query(Student).filter(Student.id == record.student_id, Student.is_deleted.is_(False)).first() if record.student_id else None
            if order is None:
                raise AppError("EDU-CLASS-ASSIGNMENT-ORDER-NOT-FOUND-002", "关联订单不存在", 404)
            if student is None:
                raise AppError("EDU-CLASS-ASSIGNMENT-STUDENT-NOT-FOUND-001", "关联学员不存在", 404)

            source_class_id = order.teaching_class_id
            if source_class_id and source_class_id != class_item.id:
                old_rows = (
                    db.query(EducationClassStudent)
                    .filter(
                        EducationClassStudent.class_id == source_class_id,
                        EducationClassStudent.student_id == student.id,
                        EducationClassStudent.is_deleted.is_(False),
                        EducationClassStudent.status == "ACTIVE",
                    )
                    .all()
                )
                for old_row in old_rows:
                    old_row.is_deleted = True
                    old_row.status = "REMOVED"
                    old_row.updated_by = operator.id
                    old_row.remark = f"确认接收后转入【{class_item.class_name}】"
                    db.add(old_row)
                _update_class_student_count(db, source_class_id)

            class_student = _assign_order_to_class(db, order, student, class_item, operator_id=operator.id)
            record.status = "IGNORED"
            record.failure_reason = None
            record.handled_by = operator.id
            record.handled_at = datetime.now()
            record.updated_by = operator.id
            db.add(record)
            db.add(class_student)
            db.flush()
            results.append(
                {
                    "recordId": record.id,
                    "orderId": order.id,
                    "orderNo": order.order_no,
                    "classId": class_item.id,
                    "className": class_item.class_name,
                    "headTeacherId": class_item.head_teacher_id,
                    "headTeacherName": class_item.head_teacher_name,
                    "status": "SUCCESS",
                }
            )
            success_count += 1
        except Exception as exc:
            failed_count += 1
            results.append(
                {
                    "recordId": record.id,
                    "orderId": record.order_id,
                    "orderNo": record.order_no,
                    "status": "FAILED",
                    "failureReason": (getattr(exc, "message", None) or str(exc))[:1000],
                }
            )
    db.commit()
    set_audit_target("education_class_assignment_record", record_ids[0], f"确认{len(record_ids)}条")
    set_audit_content(f"确认接收分班{len(record_ids)}条")
    set_audit_diff({"recordIds": record_ids, "results": results})
    return {
        "items": results,
        "totalCount": len(results),
        "successCount": success_count,
        "failedCount": failed_count,
        "skippedCount": skipped_count,
    }


def get_auto_schedule_rule_detail(db: Session, rule_id: int) -> dict[str, Any]:
    """Return one auto schedule rule detail."""
    item = _get_auto_schedule_rule_or_404(db, rule_id)
    site_map, teacher_map, exclude_date_map = _auto_schedule_rule_relation_maps(db, [item.id])
    return serialize_auto_schedule_rule(
        item,
        site_map.get(item.id, []),
        teacher_map.get(item.id, []),
        exclude_date_map.get(item.id, []),
    )


def get_class_detail(db: Session, class_id: int, current_user: UnifiedUser | None = None) -> dict[str, Any]:
    """Return one education class detail."""
    item = _get_class_visible_or_404(db, class_id, current_user)
    students = _class_student_map(db, [class_id]).get(class_id, [])
    order_teacher_map = _class_student_order_teacher_map(db, students)
    student_id_card_map = _class_student_id_card_map(db, students)
    qr_code_map = get_head_teacher_wechat_qr_code_map(db, [item.head_teacher_id])
    class_data = serialize_class(item, qr_code_map.get(item.head_teacher_id))
    class_data["studentCount"] = len(students)
    return {
        **class_data,
        "students": [_serialize_class_student_with_order_teacher(row, order_teacher_map, student_id_card_map) for row in students],
    }


def get_class_rule_detail(db: Session, rule_id: int) -> dict[str, Any]:
    """Return one education class rule detail."""
    item = _get_class_rule_or_404(db, rule_id)
    product_map, teacher_map = _class_rule_relation_maps(db, [rule_id])
    return serialize_class_rule(item, product_map.get(rule_id, []), teacher_map.get(rule_id, []))


def trigger_auto_class_assignment_for_order(
    db: Session,
    order: COrder,
    operator: UnifiedUser | None = None,
    *,
    source: str = "ORDER_EFFECTIVE",
) -> EducationClassAssignmentRecord | None:
    """Automatically assign one effective order into an education class."""
    operator_id = _system_operator_id(operator)
    if order.teaching_class_id is not None:
        return _find_active_assignment_record(db, order.id, "SUCCESS")
    if _find_active_assignment_record(db, order.id, "SUCCESS") is not None:
        return _find_active_assignment_record(db, order.id, "SUCCESS")
    student = db.query(Student).filter(Student.id == order.student_id, Student.is_deleted.is_(False)).first() if order.student_id else None
    try:
        if not _is_effective_order(order):
            return _upsert_assignment_failure(db, order, "订单未生效或未绑定学员，暂不自动分班", source=source, operator_id=operator_id, student=student)
        if _is_enterprise_class_order(db, order):
            return _upsert_assignment_failure(db, order, "B端企业专班一期不自动分班，请人工建班处理", source=source, operator_id=operator_id, student=student)
        rule = _find_class_rule_for_order(db, order)
        if rule is None:
            return _upsert_assignment_failure(db, order, "当前产品未命中启用分班规则", source=source, operator_id=operator_id, student=student)
        if student is None:
            return _upsert_assignment_failure(db, order, "订单未绑定有效学员，无法自动分班", source=source, operator_id=operator_id, rule=rule)
        teacher = _select_weighted_head_teacher(db, rule)
        if teacher is None:
            return _upsert_assignment_failure(db, order, "分班规则未配置有效班主任", source=source, operator_id=operator_id, rule=rule, student=student)
        if rule.default_capacity <= 0:
            return _upsert_assignment_failure(db, order, "分班规则默认班级容量异常", source=source, operator_id=operator_id, rule=rule, student=student)
        target_class, created = _find_or_create_auto_class(db, order, rule, teacher, operator_id=operator_id)
        class_student = _assign_order_to_class(db, order, student, target_class, operator_id=operator_id)
        record = _create_assignment_success_record(db, order, student, rule, target_class, source=source, operator_id=operator_id)
        action = "自动建班并分配" if created else "自动分配"
        _write_class_assignment_system_log(
            db,
            action="education:class-assignment:auto",
            operation_type="ASSIGN",
            content=f"{action}学员【{student.student_name}】到班级【{target_class.class_name}】",
            target_type="education_class",
            target_id=target_class.id,
            target_name=target_class.class_name,
            operator_id=operator_id,
            diff_data={
                "assignmentRecordId": record.id,
                "orderId": order.id,
                "orderNo": order.order_no,
                "studentId": student.id,
                "studentName": student.student_name,
                "classId": target_class.id,
                "className": target_class.class_name,
                "ruleId": rule.id,
                "ruleName": rule.rule_name,
                "createdClass": created,
            },
        )
        return record
    except Exception as exc:
        reason = getattr(exc, "message", None) or str(exc)
        return _upsert_assignment_failure(db, order, reason[:1000], source=source, operator_id=operator_id, student=student)


def retry_class_assignment_record(db: Session, record_id: int, operator: UnifiedUser) -> EducationClassAssignmentRecord:
    """Retry one failed automatic class assignment record."""
    record = (
        db.query(EducationClassAssignmentRecord)
        .filter(EducationClassAssignmentRecord.id == record_id, EducationClassAssignmentRecord.is_deleted.is_(False))
        .first()
    )
    if record is None:
        raise AppError("EDU-CLASS-ASSIGNMENT-NOT-FOUND-001", "自动分班记录不存在", 404)
    if record.status != "FAILED":
        raise AppError("EDU-CLASS-ASSIGNMENT-STATUS-001", "只能重试失败状态的自动分班记录", 400)
    order = db.query(COrder).filter(COrder.id == record.order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("EDU-CLASS-ASSIGNMENT-ORDER-NOT-FOUND-001", "关联订单不存在", 404)
    record.retry_count += 1
    record.updated_by = operator.id
    next_retry_count = record.retry_count
    db.add(record)
    db.flush()
    result = trigger_auto_class_assignment_for_order(db, order, operator, source="MANUAL_RETRY")
    if result is None:
        result = record
    result.retry_count = max(result.retry_count, next_retry_count)
    result.updated_by = operator.id
    db.add(result)
    db.commit()
    db.refresh(result)
    set_audit_target("education_class_assignment_record", result.id, result.order_no)
    set_audit_content(f"重试自动分班记录【{result.order_no or result.id}】")
    set_audit_diff({"recordId": record_id, "result": serialize_class_assignment_record(result)})
    return result


def batch_retry_class_assignment_records(
    db: Session,
    payload: EducationClassAssignmentBatchRetryRequest,
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Retry multiple failed automatic class assignment records."""
    results: list[dict[str, Any]] = []
    for record_id in payload.record_ids:
        try:
            item = retry_class_assignment_record(db, record_id, operator)
            results.append({"recordId": record_id, "status": item.status, "failureReason": item.failure_reason})
        except Exception as exc:
            results.append({"recordId": record_id, "status": "FAILED", "failureReason": getattr(exc, "message", None) or str(exc)})
    set_audit_target("education_class_assignment_record", payload.record_ids[0], f"批量重试{len(payload.record_ids)}条")
    set_audit_content(f"批量重试自动分班记录{len(payload.record_ids)}条")
    set_audit_diff({"recordIds": payload.record_ids, "results": results})
    return {"items": results, "successCount": len([item for item in results if item["status"] == "SUCCESS"])}


def backfill_unassigned_effective_orders(
    db: Session,
    payload: EducationClassAssignmentBackfillRequest,
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Trigger automatic assignment for paid effective orders without classes."""
    query = db.query(COrder).filter(
        COrder.is_deleted.is_(False),
        COrder.student_id.isnot(None),
        COrder.teaching_class_id.is_(None),
        _effective_order_filter(),
    )
    if payload.order_ids:
        query = query.filter(COrder.id.in_(payload.order_ids))
    orders = query.order_by(COrder.updated_at.desc(), COrder.id.desc()).limit(payload.limit).all()
    results: list[dict[str, Any]] = []
    for order in orders:
        try:
            record = trigger_auto_class_assignment_for_order(db, order, operator, source="MANUAL_BACKFILL")
            db.commit()
            results.append(
                {
                    "orderId": order.id,
                    "orderNo": order.order_no,
                    "recordId": record.id if record else None,
                    "status": record.status if record else "SKIPPED",
                    "failureReason": record.failure_reason if record else "订单已存在成功分班记录",
                }
            )
        except Exception as exc:
            db.rollback()
            results.append(
                {
                    "orderId": order.id,
                    "orderNo": order.order_no,
                    "recordId": None,
                    "status": "FAILED",
                    "failureReason": (getattr(exc, "message", None) or str(exc))[:1000],
                }
            )
    db.commit()
    success_count = len([item for item in results if item["status"] == "SUCCESS"])
    failed_count = len([item for item in results if item["status"] == "FAILED"])
    skipped_count = len(results) - success_count - failed_count
    set_audit_target("education_class_assignment_record", None, "补偿未分班订单")
    set_audit_content(f"补偿未分班订单{len(results)}条，成功{success_count}条，待处理{failed_count}条")
    set_audit_diff(
        {
            "limit": payload.limit,
            "orderIds": payload.order_ids,
            "totalCount": len(results),
            "successCount": success_count,
            "failedCount": failed_count,
            "skippedCount": skipped_count,
            "results": results,
        }
    )
    return {
        "items": results,
        "totalCount": len(results),
        "successCount": success_count,
        "failedCount": failed_count,
        "skippedCount": skipped_count,
    }


def ignore_class_assignment_record(
    db: Session,
    record_id: int,
    payload: EducationClassAssignmentIgnoreRequest,
    operator: UnifiedUser,
) -> EducationClassAssignmentRecord:
    """Mark one failed automatic class assignment record as ignored."""
    record = (
        db.query(EducationClassAssignmentRecord)
        .filter(EducationClassAssignmentRecord.id == record_id, EducationClassAssignmentRecord.is_deleted.is_(False))
        .first()
    )
    if record is None:
        raise AppError("EDU-CLASS-ASSIGNMENT-NOT-FOUND-002", "自动分班记录不存在", 404)
    if record.status != "FAILED":
        raise AppError("EDU-CLASS-ASSIGNMENT-STATUS-002", "只能忽略失败状态的自动分班记录", 400)
    before = serialize_class_assignment_record(record)
    record.status = "IGNORED"
    record.handled_by = operator.id
    record.handled_at = datetime.now()
    record.remark = _normalize_text(payload.remark)
    record.updated_by = operator.id
    db.add(record)
    db.commit()
    db.refresh(record)
    set_audit_target("education_class_assignment_record", record.id, record.order_no)
    set_audit_content(f"忽略自动分班记录【{record.order_no or record.id}】")
    set_audit_diff({"before": before, "after": serialize_class_assignment_record(record)})
    return record


def get_teacher_stats(db: Session) -> dict[str, int | float]:
    """Return teacher summary counters."""
    base = db.query(EducationTeacher).filter(EducationTeacher.is_deleted.is_(False))
    teachers = base.all()
    _apply_teacher_course_counts(db, teachers)
    total = base.count()
    rating_rows = [float(row[0]) for row in base.with_entities(EducationTeacher.rating).filter(EducationTeacher.rating.isnot(None)).all()]
    average_rating = round(sum(rating_rows) / len(rating_rows), 1) if rating_rows else 0
    return {
        "totalCount": total,
        "fullTimeCount": base.filter(EducationTeacher.teacher_type == "FULL_TIME").count(),
        "partTimeCount": base.filter(EducationTeacher.teacher_type == "PART_TIME").count(),
        "averageRating": average_rating,
    }


def get_schedule_stats(db: Session) -> dict[str, int]:
    """Return schedule summary counters."""
    today = datetime.now().date()
    today_start = datetime.combine(today, time.min)
    today_end = datetime.combine(today, time.max)
    base = db.query(EducationSchedule).filter(EducationSchedule.is_deleted.is_(False))
    return {
        "todayCount": base.filter(EducationSchedule.start_time >= today_start, EducationSchedule.start_time <= today_end).count(),
        "totalCount": base.count(),
        "pendingCount": base.filter(EducationSchedule.status == "PENDING").count(),
        "activeSiteCount": db.query(EducationSite).filter(EducationSite.is_deleted.is_(False), EducationSite.status == "ACTIVE").count(),
    }


def create_schedule(db: Session, payload: EducationScheduleCreateRequest, operator_id: int) -> EducationSchedule:
    """Create one education schedule."""
    _validate_schedule_time(payload.start_time, payload.end_time)
    sign_windows = _normalize_schedule_sign_windows(payload)
    site_id, site_name = _resolve_site_snapshot(db, payload.site_id)
    teacher_id, teacher_name, teacher_ids, teacher_names = _resolve_schedule_teacher_snapshots(db, payload)
    if teacher_id is None and _normalize_text(teacher_name) is None and not teacher_names:
        raise AppError("EDU-SCHEDULE-TEACHER-REQUIRED-001", "请选择讲师", 400)
    course_name = _normalize_text(payload.course_name)
    if course_name is None:
        raise AppError("EDU-SCHEDULE-COURSE-NAME-001", "请输入课程名称", 400)
    certificate_short_name = _normalize_text(payload.certificate_short_name)
    if certificate_short_name is None:
        raise AppError("EDU-SCHEDULE-CERTIFICATE-SHORT-NAME-002", "请选择工种", 400)
    item = EducationSchedule(
        course_name=course_name,
        certificate_short_name=certificate_short_name,
        course_type=payload.course_type,
        teacher_id=teacher_id,
        teacher_name=teacher_name,
        teacher_ids=teacher_ids,
        teacher_names=teacher_names,
        site_id=site_id,
        site_name=site_name,
        start_time=payload.start_time,
        end_time=payload.end_time,
        **sign_windows,
        capacity=payload.capacity,
        booked_count=payload.booked_count,
        status="CONFIRMED" if payload.status == "PENDING" else payload.status,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_schedule", item.id, item.course_name)
    set_audit_content(f"新增排课【{item.course_name}】")
    set_audit_diff(_schedule_diff(None, item))
    return item


def create_teacher(db: Session, payload: EducationTeacherCreateRequest, operator_id: int) -> EducationTeacher:
    """Create one education teacher."""
    if payload.user_id is not None:
        _get_user_or_404(db, payload.user_id)
    item = EducationTeacher(
        teacher_name=payload.teacher_name,
        teacher_type=payload.teacher_type,
        user_id=payload.user_id,
        phone=_normalize_text(payload.phone),
        avatar_url=_normalize_text(payload.avatar_url),
        subjects=payload.subjects,
        course_count=0,
        student_count=payload.student_count,
        rating=payload.rating,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    sites = _replace_teacher_sites(db, item, payload.site_ids)
    db.commit()
    db.refresh(item)
    set_audit_target("education_teacher", item.id, item.teacher_name)
    set_audit_content(f"新增讲师【{item.teacher_name}】")
    set_audit_diff(_teacher_diff(None, item, sites))
    return item


def create_auto_schedule_rule(db: Session, payload: EducationAutoScheduleRuleCreateRequest, operator_id: int) -> EducationAutoScheduleRule:
    """Create one auto schedule rule."""
    _assert_auto_schedule_rule_code_unique(db, payload.rule_code)
    certificate_short_name = _normalize_text(payload.certificate_short_name or payload.course_name)
    if certificate_short_name is None:
        raise AppError("EDU-AUTO-SCHEDULE-CERTIFICATE-SHORT-NAME-001", "请选择证书简称", 400)
    item = EducationAutoScheduleRule(
        rule_code=payload.rule_code,
        rule_name=payload.rule_name,
        course_name=certificate_short_name,
        certificate_short_name=certificate_short_name,
        course_type=payload.course_type,
        schedule_time_slots=[slot.model_dump(by_alias=True) for slot in payload.schedule_time_slots],
        include_weekends=payload.include_weekends,
        include_holidays=payload.include_holidays,
        holiday_dates=[item.isoformat() for item in payload.holiday_dates],
        capacity=payload.capacity,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    sites, teachers, exclude_dates = _replace_auto_schedule_rule_relations(db, item, payload.site_ids, payload.teacher_ids, payload.exclude_dates)
    db.commit()
    db.refresh(item)
    set_audit_target("education_auto_schedule_rule", item.id, item.rule_name)
    set_audit_content(f"新增自动排课规则【{item.rule_name}】")
    set_audit_diff(_auto_schedule_rule_diff(None, item, sites, teachers, exclude_dates))
    return item


def create_class(db: Session, payload: EducationClassCreateRequest, operator_id: int) -> EducationClass:
    """Create one education class."""
    if payload.generation_method not in CLASS_GENERATION_METHODS:
        raise AppError("EDU-CLASS-GENERATION-METHOD-001", "生成方式不正确", 400)
    if payload.status not in CLASS_STATUSES:
        raise AppError("EDU-CLASS-STATUS-001", "班级状态不正确", 400)
    head_teacher = _get_user_or_404(db, payload.head_teacher_id)
    rule: EducationClassRule | None = None
    if payload.generation_method == "RULE":
        if payload.rule_id is None:
            raise AppError("EDU-CLASS-RULE-REQUIRED-001", "规则生成班级必须选择分班规则", 400)
        rule = _get_class_rule_or_404(db, payload.rule_id)
        if rule.status != "ACTIVE":
            raise AppError("EDU-CLASS-RULE-INACTIVE-001", "请选择启用状态的分班规则", 400)
        rule_teacher = (
            db.query(EducationClassRuleTeacher)
            .filter(EducationClassRuleTeacher.rule_id == rule.id, EducationClassRuleTeacher.teacher_id == head_teacher.id)
            .first()
        )
        if rule_teacher is None:
            raise AppError("EDU-CLASS-RULE-TEACHER-001", "班主任必须来自所选分班规则", 400)
    elif payload.rule_id is not None:
        raise AppError("EDU-CLASS-RULE-METHOD-001", "只有规则生成班级可以选择分班规则", 400)
    item = EducationClass(
        class_name=payload.class_name,
        class_no=_generate_class_no(db),
        generation_method=payload.generation_method,
        rule_id=rule.id if rule is not None else None,
        certificate_id=rule.certificate_id if rule is not None else None,
        capacity=rule.default_capacity if rule is not None else None,
        auto_assign_enabled=rule is not None,
        head_teacher_id=head_teacher.id,
        head_teacher_name=head_teacher.real_name or head_teacher.username,
        student_count=0,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    auto_pulled_count = 0
    if rule is not None and item.status == "ACTIVE":
        auto_pulled_count = _auto_pull_students_for_rule_class(db, item, rule, operator_id=operator_id)
    db.commit()
    db.refresh(item)
    set_audit_target("education_class", item.id, item.class_name)
    set_audit_content(f"新增班级【{item.class_name}】")
    audit_diff = _class_diff(None, item)
    if rule is not None:
        audit_diff["ruleId"] = rule.id
        audit_diff["ruleName"] = rule.rule_name
        audit_diff["autoPulledCount"] = auto_pulled_count
    set_audit_diff(audit_diff)
    return item


def create_class_rule(db: Session, payload: EducationClassRuleCreateRequest, operator_id: int) -> EducationClassRule:
    """Create one education class assignment rule."""
    if payload.status not in CLASS_RULE_STATUSES:
        raise AppError("EDU-CLASS-RULE-STATUS-001", "分班规则状态不正确", 400)
    certificate = (
        db.query(Certificate)
        .filter(Certificate.id == payload.certificate_id, Certificate.is_deleted.is_(False), Certificate.status == "ACTIVE")
        .first()
    )
    if certificate is None:
        raise AppError("EDU-CLASS-RULE-CERTIFICATE-NOT-FOUND-001", "请选择有效证书", 400)
    item = EducationClassRule(
        rule_name=payload.rule_name,
        certificate_id=certificate.id,
        certificate_name_snapshot=certificate.certificate_name,
        default_capacity=payload.default_capacity,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    products, teachers = _replace_class_rule_relations(db, item, payload.product_ids, payload.teachers)
    db.commit()
    db.refresh(item)
    set_audit_target("education_class_rule", item.id, item.rule_name)
    set_audit_content(f"新增分班规则【{item.rule_name}】")
    set_audit_diff(_class_rule_diff(None, item, products, teachers))
    return item


def update_schedule(db: Session, schedule_id: int, payload: EducationScheduleUpdateRequest, operator_id: int) -> EducationSchedule:
    """Update one education schedule."""
    item = _get_schedule_or_404(db, schedule_id)
    before = serialize_schedule(item)
    if item.status == "CONFIRMED" and item.start_time.date() < datetime.now().date():
        raise AppError("EDU-SCHEDULE-PAST-CONFIRMED-LOCKED-001", "过往已确认排课不可修改", 400)
    _validate_schedule_time(payload.start_time, payload.end_time)
    sign_windows = _normalize_schedule_sign_windows(payload)
    site_id, site_name = _resolve_site_snapshot(db, payload.site_id)
    teacher_id, teacher_name, teacher_ids, teacher_names = _resolve_schedule_teacher_snapshots(db, payload)
    if teacher_id is None and _normalize_text(teacher_name) is None and not teacher_names:
        raise AppError("EDU-SCHEDULE-TEACHER-REQUIRED-002", "请选择讲师", 400)
    course_name = _normalize_text(payload.course_name)
    if course_name is None:
        raise AppError("EDU-SCHEDULE-COURSE-NAME-002", "请输入课程名称", 400)
    certificate_short_name = _normalize_text(payload.certificate_short_name)
    if certificate_short_name is None:
        raise AppError("EDU-SCHEDULE-CERTIFICATE-SHORT-NAME-003", "请选择工种", 400)
    item.course_name = course_name
    item.certificate_short_name = certificate_short_name
    item.course_type = payload.course_type
    item.teacher_id = teacher_id
    item.teacher_name = teacher_name
    item.teacher_ids = teacher_ids
    item.teacher_names = teacher_names
    item.site_id = site_id
    item.site_name = site_name
    item.start_time = payload.start_time
    item.end_time = payload.end_time
    item.morning_sign_start_time = sign_windows["morning_sign_start_time"]
    item.morning_sign_end_time = sign_windows["morning_sign_end_time"]
    item.afternoon_sign_start_time = sign_windows["afternoon_sign_start_time"]
    item.afternoon_sign_end_time = sign_windows["afternoon_sign_end_time"]
    item.capacity = payload.capacity
    item.booked_count = payload.booked_count
    item.status = payload.status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_schedule", item.id, item.course_name)
    set_audit_content(f"修改排课【{item.course_name}】")
    set_audit_diff(_schedule_diff(before, item))
    return item


def get_teaching_plan_detail(db: Session, schedule_id: int) -> dict[str, Any]:
    """Return teaching plan schedule detail and pulled students."""
    _auto_complete_past_confirmed_schedules(db)
    schedule = _get_schedule_or_404(db, schedule_id)
    rows = _schedule_student_map(db, [schedule_id]).get(schedule_id, [])
    student_ids = [item.student_id for item in rows]
    order_map = _latest_student_order_map(db, student_ids)
    order_teacher_map = _schedule_student_order_teacher_map(db, student_ids)
    class_map = _schedule_student_class_map(db, student_ids)
    student_id_card_map = _schedule_student_id_card_map(db, student_ids)
    lesson_count_map = _schedule_student_lesson_counts(db, student_ids, schedule.start_time)
    latest_practice_exam_map = _latest_practice_exam_map(db, [order.id for order in order_map.values()])
    user_ids = [order.teacher_id for order in order_map.values() if order.teacher_id]
    user_map = {
        user.id: user.real_name or user.username
        for user in db.query(UnifiedUser).filter(UnifiedUser.id.in_(user_ids), UnifiedUser.is_deleted.is_(False)).all()
    } if user_ids else {}
    print_rows = []
    for item in rows:
        order = order_map.get(item.student_id)
        row = serialize_schedule_student_print_row(
            item,
            order=order,
            lesson_count=lesson_count_map.get(item.student_id, 0),
            latest_practice_exam=latest_practice_exam_map.get(order.id) if order else None,
        )
        row["academicTeacherName"] = user_map.get(order.teacher_id) if order and order.teacher_id else None
        print_rows.append(row)
    return {
        **serialize_teaching_plan(schedule, rows),
        "students": [serialize_schedule_student(item, order_teacher_map, order_map, class_map, student_id_card_map) for item in rows],
        "printStudents": print_rows,
    }


def list_class_eligible_students(
    db: Session,
    class_id: int,
    *,
    keyword: str | None = None,
    product_id: int | None = None,
    current_user: UnifiedUser | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List valid enrolled orders for pulling students into one class."""
    _get_class_visible_or_404(db, class_id, current_user)
    query = (
        db.query(COrder, Student)
        .join(Student, Student.id == COrder.student_id)
        .filter(_class_pull_candidate_filter(), Student.is_deleted.is_(False))
    )
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                COrder.order_no.ilike(like),
                COrder.product_name.ilike(like),
                COrder.certificate_name.ilike(like),
                Student.student_name.ilike(like),
                Student.phone.ilike(like),
                Student.id_card_no.ilike(like),
            )
        )
    if product_id is not None:
        query = query.filter(COrder.product_id == product_id)
    total = query.count()
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    items: list[dict[str, Any]] = []
    for order, student in rows:
        items.append(
            {
                "orderId": order.id,
                "orderNo": order.order_no,
                "studentId": student.id,
                "studentName": student.student_name,
                "phone": student.phone,
                "idCardNo": student.id_card_no,
                "productId": order.product_id,
                "productName": order.product_name,
                "certificateId": order.certificate_id,
                "certificateName": order.certificate_name,
                "paymentStatus": order.payment_status,
                "orderEffectStatus": order.order_effect_status,
                "existingClassId": order.teaching_class_id,
                "inCurrentClass": False,
            }
        )
    return items, total


def build_class_student_import_template_workbook() -> bytes:
    """Build the Excel import template for education class students."""
    from io import BytesIO

    from openpyxl import Workbook

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "班级学员导入模板"
    worksheet.append(CLASS_STUDENT_IMPORT_HEADERS)
    worksheet.column_dimensions["A"].width = 18
    worksheet.column_dimensions["B"].width = 18
    worksheet.column_dimensions["C"].width = 28
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def _write_class_student_export_sheet(rows: list[dict[str, Any]]) -> bytes:
    """Build an Excel workbook for class student export rows."""
    from io import BytesIO

    from openpyxl import Workbook

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "班级学员"
    worksheet.append(CLASS_STUDENT_IMPORT_HEADERS)
    for row in rows:
        worksheet.append([row.get("studentName") or "", row.get("idCardNo") or "", row.get("certificateName") or ""])
    worksheet.column_dimensions["A"].width = 18
    worksheet.column_dimensions["B"].width = 18
    worksheet.column_dimensions["C"].width = 28
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def export_class_students_workbook(db: Session, class_id: int, current_user: UnifiedUser | None = None) -> bytes:
    """Export all active students in one education class as an Excel workbook."""
    item = _get_class_visible_or_404(db, class_id, current_user)
    rows = [
        {
            "studentName": class_student.student_name_snapshot,
            "idCardNo": student.id_card_no if student else "",
            "certificateName": class_student.certificate_name_snapshot,
        }
        for class_student, student in (
            db.query(EducationClassStudent, Student)
            .outerjoin(Student, Student.id == EducationClassStudent.student_id)
            .filter(EducationClassStudent.class_id == class_id, EducationClassStudent.is_deleted.is_(False), EducationClassStudent.status == "ACTIVE")
            .order_by(EducationClassStudent.joined_at.desc(), EducationClassStudent.id.desc())
            .all()
        )
    ]
    set_audit_target("education_class", item.id, item.class_name)
    set_audit_content(f"导出班级【{item.class_name}】学员信息，共{len(rows)}人")
    set_audit_diff({"classId": item.id, "className": item.class_name, "total": len(rows)})
    return _write_class_student_export_sheet(rows)


def _normalize_class_student_import_rows(rows: list[EducationClassStudentImportRowRequest]) -> list[dict[str, Any]]:
    """Normalize class student import rows before matching."""
    normalized_rows: list[dict[str, Any]] = []
    for item in rows:
        row = {
            "rowNo": item.row_no,
            "studentName": _normalize_text(item.student_name),
            "idCardNo": _normalize_text(item.id_card_no),
            "certificateName": _normalize_text(item.certificate_name),
        }
        if row["studentName"] or row["idCardNo"] or row["certificateName"]:
            normalized_rows.append(row)
    if not normalized_rows:
        raise AppError("EDU-CLASS-STUDENT-IMPORT-EMPTY", "导入数据为空，请至少填写一行学员信息", 400)
    return normalized_rows


def _class_student_import_query(db: Session, rows: list[dict[str, Any]]) -> list[tuple[COrder, Student]]:
    """Return candidate orders for class student import matching."""
    names = {row["studentName"] for row in rows if row["studentName"]}
    id_card_nos = {row["idCardNo"] for row in rows if row["idCardNo"]}
    certificate_names = {row["certificateName"] for row in rows if row["certificateName"]}
    if not names or not id_card_nos or not certificate_names:
        return []
    return (
        db.query(COrder, Student)
        .join(Student, Student.id == COrder.student_id)
        .filter(
            Student.is_deleted.is_(False),
            Student.student_name.in_(list(names)),
            Student.id_card_no.in_(list(id_card_nos)),
            COrder.certificate_name.in_(list(certificate_names)),
        )
        .order_by(COrder.created_at.desc(), COrder.id.desc())
        .all()
    )


def _class_student_import_candidate_map(candidates: list[tuple[COrder, Student]]) -> dict[tuple[str, str, str], list[tuple[COrder, Student]]]:
    """Group class import candidate orders by student name, ID card number and certificate name."""
    candidate_map: dict[tuple[str, str, str], list[tuple[COrder, Student]]] = {}
    for order, student in candidates:
        key = (student.student_name or "", student.id_card_no or "", order.certificate_name or "")
        candidate_map.setdefault(key, []).append((order, student))
    return candidate_map


def _match_class_student_import_row(
    db: Session,
    class_id: int,
    row: dict[str, Any],
    candidate_map: dict[tuple[str, str, str], list[tuple[COrder, Student]]],
    seen_order_ids: set[int],
) -> dict[str, Any]:
    """Match one import row to a class-pullable order and explain the result."""
    if not row["studentName"]:
        return {**row, "status": "FAILED", "reason": "学员名称不能为空"}
    if not row["idCardNo"]:
        return {**row, "status": "FAILED", "reason": "身份证号不能为空"}
    if not row["certificateName"]:
        return {**row, "status": "FAILED", "reason": "证书名称不能为空"}
    matched = candidate_map.get((row["studentName"], row["idCardNo"], row["certificateName"]), [])
    if not matched:
        return {**row, "status": "FAILED", "reason": "未找到匹配的报名订单"}
    eligible = [(order, student) for order, student in matched if _is_class_pull_candidate_order(order)]
    if not eligible:
        reasons: list[str] = []
        for order, _student in matched[:5]:
            if order.teaching_class_id == class_id:
                reasons.append("学员已在当前班级")
            elif order.teaching_class_id is not None:
                reasons.append("学员已分配到其他班级")
            elif order.certificate_status == "CERTIFICATE_RECEIVED":
                reasons.append("学员已领证")
            elif not _is_effective_order(order):
                reasons.append("订单未生效")
            else:
                reasons.append("不满足入班条件")
        return {**row, "status": "FAILED", "reason": "；".join(dict.fromkeys(reasons)) or "不满足入班条件"}
    if len(eligible) > 1:
        return {**row, "status": "FAILED", "reason": "匹配到多个可导入报名订单，请人工处理"}
    order, student = eligible[0]
    if order.id in seen_order_ids:
        return {**row, "status": "FAILED", "reason": "Excel中存在重复学员报名订单"}
    seen_order_ids.add(order.id)
    return {
        **row,
        "status": "SUCCESS",
        "reason": "可导入",
        "orderId": order.id,
        "orderNo": order.order_no,
        "studentId": student.id,
        "productName": order.product_name,
        "matchedStudentName": student.student_name,
        "matchedIdCardNo": student.id_card_no,
        "matchedPhone": student.phone,
        "matchedCertificateName": order.certificate_name,
    }


def preview_class_student_import(
    db: Session,
    class_id: int,
    rows: list[EducationClassStudentImportRowRequest],
) -> dict[str, Any]:
    """Preview class student Excel import matching and eligibility results."""
    item = _get_class_or_404(db, class_id)
    normalized_rows = _normalize_class_student_import_rows(rows)
    candidates = _class_student_import_query(db, normalized_rows)
    candidate_map = _class_student_import_candidate_map(candidates)
    seen_order_ids: set[int] = set()
    items = [_match_class_student_import_row(db, class_id, row, candidate_map, seen_order_ids) for row in normalized_rows]
    success_count = sum(1 for row in items if row["status"] == "SUCCESS")
    failed_count = len(items) - success_count
    set_audit_target("education_class", item.id, item.class_name)
    set_audit_content(f"预览班级【{item.class_name}】Excel导入学员，成功{success_count}人，失败{failed_count}人")
    set_audit_diff({"classId": item.id, "total": len(items), "successCount": success_count, "failedCount": failed_count, "items": items[:100]})
    return {"total": len(items), "successCount": success_count, "failedCount": failed_count, "items": items}


def _parse_system_log_diff(log: SystemLog) -> dict[str, Any]:
    """Parse a system log diff payload as a dict."""
    if not log.diff_data:
        return {}
    if isinstance(log.diff_data, dict):
        return log.diff_data
    try:
        parsed = json.loads(log.diff_data)
    except (TypeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _diff_contains_schedule_id(diff_data: dict[str, Any], schedule_id: int) -> bool:
    """Return whether a log diff explicitly references the schedule ID."""
    schedule_id_text = str(schedule_id)
    direct_value = diff_data.get("scheduleId")
    if direct_value is not None and str(direct_value) == schedule_id_text:
        return True
    for key in ("scheduleIds", "createdScheduleIds"):
        values = diff_data.get(key)
        if isinstance(values, list) and any(str(value) == schedule_id_text for value in values):
            return True
    request_data = diff_data.get("request")
    if isinstance(request_data, dict):
        return _diff_contains_schedule_id(request_data, schedule_id)
    return False


def list_teaching_plan_operation_logs(db: Session, schedule_id: int, page: int = 1, page_size: int = 50) -> tuple[list[dict], int]:
    """Return operation logs for one teaching plan course and its related students."""
    schedule = _get_schedule_or_404(db, schedule_id)
    student_row_ids = [
        row_id
        for row_id, in db.query(EducationScheduleStudent.id)
        .filter(EducationScheduleStudent.schedule_id == schedule.id)
        .all()
    ]
    schedule_actions = [
        "education:schedule:create",
        "education:schedule:update",
        "education:teaching-plan:pull-students",
        "education:teaching-plan:import-students",
        "education:teaching-plan:upload-sheet",
        "education:teaching-plan:print",
    ]
    schedule_filter = (
        (SystemLog.target_type == "education_schedule")
        & (SystemLog.target_id == str(schedule.id))
        & (SystemLog.action.in_(schedule_actions))
    )
    student_filter = (
        (SystemLog.target_type == "education_schedule_student")
        & (SystemLog.target_id.in_([str(row_id) for row_id in student_row_ids]))
    ) if student_row_ids else None
    query_filter = or_(schedule_filter, student_filter) if student_filter is not None else schedule_filter
    exact_rows = db.query(SystemLog).filter(query_filter).all()

    batch_actions = [
        "education:auto-schedule:generate",
        "education:auto-schedule:confirm",
        "education:auto-schedule:reset",
    ]
    batch_rows = (
        db.query(SystemLog)
        .filter(
            SystemLog.action.in_(batch_actions),
            SystemLog.diff_data.isnot(None),
            SystemLog.diff_data.ilike(f"%{schedule.id}%"),
        )
        .order_by(SystemLog.created_at.desc(), SystemLog.id.desc())
        .all()
    )
    merged_rows: dict[int, SystemLog] = {row.id: row for row in exact_rows}
    for row in batch_rows:
        if _diff_contains_schedule_id(_parse_system_log_diff(row), schedule.id):
            merged_rows[row.id] = row

    sorted_rows = sorted(merged_rows.values(), key=lambda row: (row.created_at, row.id), reverse=True)
    total = len(sorted_rows)
    start = (page - 1) * page_size
    rows = sorted_rows[start:start + page_size]
    return [serialize_operation_log(row) for row in rows], total


def list_class_operation_logs(db: Session, class_id: int, current_user: UnifiedUser | None = None, page: int = 1, page_size: int = 50) -> tuple[list[dict], int]:
    """Return operation logs for one education class and related class students."""
    item = _get_class_visible_or_404(db, class_id, current_user)
    student_row_ids = [
        row_id
        for row_id, in db.query(EducationClassStudent.id)
        .filter(EducationClassStudent.class_id == item.id)
        .all()
    ]
    class_filter = (SystemLog.target_type == "education_class") & (SystemLog.target_id == str(item.id))
    student_filter = (
        (SystemLog.target_type == "education_class_student")
        & (SystemLog.target_id.in_([str(row_id) for row_id in student_row_ids]))
    ) if student_row_ids else None
    assignment_record_ids = [
        row_id
        for row_id, in db.query(EducationClassAssignmentRecord.id)
        .filter(EducationClassAssignmentRecord.class_id == item.id, EducationClassAssignmentRecord.is_deleted.is_(False))
        .all()
    ]
    assignment_record_filter = (
        (SystemLog.target_type == "education_class_assignment_record")
        & (SystemLog.target_id.in_([str(row_id) for row_id in assignment_record_ids]))
    ) if assignment_record_ids else None
    log_filters = [class_filter]
    if student_filter is not None:
        log_filters.append(student_filter)
    if assignment_record_filter is not None:
        log_filters.append(assignment_record_filter)
    query_filter = or_(*log_filters)
    total = db.query(SystemLog).filter(query_filter).count()
    rows = (
        db.query(SystemLog)
        .filter(query_filter)
        .order_by(SystemLog.created_at.desc(), SystemLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return [serialize_operation_log(row) for row in rows], total


def get_public_schedule_signing(db: Session, schedule_id: int) -> dict[str, Any]:
    """Return public schedule sign-in page course information."""
    schedule = _get_schedule_or_404(db, schedule_id)
    return serialize_public_schedule_signing(schedule)


def submit_public_schedule_signing(
    db: Session,
    schedule_id: int,
    payload: EducationPublicScheduleSignRequest,
) -> dict[str, Any]:
    """Submit one public student schedule sign-in by phone."""
    schedule = _get_schedule_or_404(db, schedule_id)
    phone = payload.phone.strip()
    row = (
        db.query(EducationScheduleStudent)
        .filter(
            EducationScheduleStudent.schedule_id == schedule_id,
            EducationScheduleStudent.phone == phone,
            EducationScheduleStudent.is_deleted.is_(False),
        )
        .first()
    )
    if row is None:
        raise AppError("EDU-PUBLIC-SIGN-STUDENT-NOT-IN-SCHEDULE-001", "该手机号不是本课程学员，请联系教务老师确认", 400)
    now = datetime.now(tz=schedule.start_time.tzinfo) if schedule.start_time.tzinfo else datetime.now()
    if now.date() != schedule.start_time.date():
        raise AppError("EDU-PUBLIC-SIGN-DATE-INVALID-001", "当前不在本课程签到日期内，请联系教务老师确认", 400)
    now_time = now.time().replace(tzinfo=None)
    is_morning_window = schedule.morning_sign_start_time <= now_time <= schedule.morning_sign_end_time
    is_afternoon_window = schedule.afternoon_sign_start_time <= now_time <= schedule.afternoon_sign_end_time
    if not is_morning_window and not is_afternoon_window:
        raise AppError("EDU-PUBLIC-SIGN-WINDOW-INVALID-001", "当前不在签到时间范围内，请在规定时间内签到", 400)
    if row.attendance_status == "ATTENDED" and (
        (is_morning_window and row.morning_sign_time is not None) or (is_afternoon_window and row.afternoon_sign_time is not None)
    ):
        raise AppError("EDU-PUBLIC-SIGN-DUPLICATE-001", "学员无需重复签到", 409)
    before = serialize_schedule_student(row)
    row.attendance_status = "ATTENDED"
    row.sign_source = "QRCODE"
    if is_morning_window:
        row.morning_sign_time = now
    if is_afternoon_window:
        row.afternoon_sign_time = now
    db.add(row)
    db.commit()
    db.refresh(row)
    set_audit_target("education_schedule_student", row.id, row.student_name)
    set_audit_content(f"学员【{row.student_name}】扫码签到课程【{schedule.course_name}】")
    set_audit_diff({"before": before, "after": serialize_schedule_student(row), "scheduleId": schedule.id})
    return {
        "success": True,
        "message": "签到成功",
        **_schedule_student_display_payload(db, schedule_id, row),
        "signedAt": _serialize_time(now),
        "schedule": serialize_public_schedule_signing(schedule),
    }


def pull_teaching_plan_students(
    db: Session,
    schedule_id: int,
    payload: EducationTeachingPlanPullStudentsRequest,
    operator_id: int,
) -> dict[str, Any]:
    """Pull selected students into one teaching plan."""
    schedule = _get_schedule_or_404(db, schedule_id)
    student_ids = list(dict.fromkeys(payload.student_ids))
    students = (
        db.query(Student)
        .filter(Student.id.in_(student_ids), Student.is_deleted.is_(False))
        .order_by(Student.id.asc())
        .all()
    )
    found_ids = {item.id for item in students}
    missing_ids = [student_id for student_id in student_ids if student_id not in found_ids]
    if missing_ids:
        raise AppError("EDU-TEACHING-PLAN-STUDENT-NOT-FOUND-001", f"学员不存在：{missing_ids[:10]}", 404)
    unpassed_ids = {
        student_id
        for student_id, in _teaching_plan_unpassed_student_ids_query(db)
        .filter(COrder.student_id.in_(student_ids))
        .all()
    }
    invalid_ids = [student_id for student_id in student_ids if student_id not in unpassed_ids]
    if invalid_ids:
        raise AppError("EDU-TEACHING-PLAN-STUDENT-NO-UNPASSED-ORDER-001", "所选学员无未通过考试的有效订单，无法拉取", 400)
    existing = {
        row.student_id: row
        for row in db.query(EducationScheduleStudent)
        .filter(EducationScheduleStudent.schedule_id == schedule_id, EducationScheduleStudent.student_id.in_(student_ids))
        .all()
    }
    added_ids: list[int] = []
    restored_ids: list[int] = []
    for student in students:
        row = existing.get(student.id)
        if row is None:
            row = EducationScheduleStudent(
                schedule_id=schedule_id,
                student_id=student.id,
                student_name=student.student_name,
                phone=student.phone,
                student_no=student.student_no,
                attendance_status="PENDING",
                created_by=operator_id,
                updated_by=operator_id,
            )
            db.add(row)
            db.flush()
            added_ids.append(row.id)
        elif row.is_deleted:
            row.is_deleted = False
            row.student_name = student.student_name
            row.phone = student.phone
            row.student_no = student.student_no
            row.updated_by = operator_id
            db.add(row)
            restored_ids.append(row.id)
    db.commit()
    set_audit_target("education_schedule", schedule.id, schedule.course_name)
    set_audit_content(f"教学计划【{schedule.course_name}】拉取{len(added_ids) + len(restored_ids)}名学员")
    set_audit_diff({"studentIds": student_ids, "addedIds": added_ids, "restoredIds": restored_ids})
    return get_teaching_plan_detail(db, schedule_id)


def remove_teaching_plan_student(
    db: Session,
    schedule_id: int,
    schedule_student_id: int,
    operator_id: int,
) -> dict[str, Any]:
    """Soft-delete one pulled student from a teaching plan so it can be pulled again later."""
    schedule = _get_schedule_or_404(db, schedule_id)
    row = (
        db.query(EducationScheduleStudent)
        .filter(
            EducationScheduleStudent.id == schedule_student_id,
            EducationScheduleStudent.schedule_id == schedule_id,
            EducationScheduleStudent.is_deleted.is_(False),
        )
        .first()
    )
    if row is None:
        raise AppError("EDU-TEACHING-PLAN-STUDENT-NOT-FOUND-002", "上课学员不存在或已移除", 404)
    before = serialize_schedule_student(row)
    row.is_deleted = True
    row.updated_by = operator_id
    db.add(row)
    db.commit()
    set_audit_target("education_schedule_student", row.id, row.student_name)
    set_audit_content(f"教学计划【{schedule.course_name}】移除学员【{row.student_name}】")
    set_audit_diff({"before": before, "after": {"isDeleted": True}})
    return get_teaching_plan_detail(db, schedule_id)


def _normalize_import_cell(value: str | None) -> str:
    """Normalize one teaching plan import matching cell."""
    return (value or "").strip()


def _import_certificate_filter(certificate_info: str):
    """Build the certificate matching condition for one import row."""
    like = f"%{certificate_info}%"
    return or_(
        COrder.certificate_name.ilike(like),
        Certificate.certificate_name.ilike(like),
        Certificate.certificate_short_name.ilike(like),
    )


def _teaching_plan_unpassed_student_ids_query(db: Session):
    """Return a query for students with at least one valid purchased order not yet passed."""
    return (
        db.query(COrder.student_id)
        .filter(
            _effective_order_filter(),
            or_(COrder.exam_status.is_(None), COrder.exam_status != "PASSED"),
        )
        .distinct()
    )


def _has_unpassed_teaching_plan_order(db: Session, student_id: int) -> bool:
    """Return whether a student has at least one valid purchased order not yet passed."""
    exists_row = (
        db.query(COrder.id)
        .filter(
            _effective_order_filter(),
            COrder.student_id == student_id,
            or_(COrder.exam_status.is_(None), COrder.exam_status != "PASSED"),
        )
        .first()
    )
    return exists_row is not None


def list_teaching_plan_eligible_students(
    db: Session,
    schedule_id: int,
    current_user: UnifiedUser,
    keyword: str | None = None,
    student_status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """List students eligible to pull into one teaching plan."""
    schedule = _get_schedule_or_404(db, schedule_id)
    _, visible_user_ids = _get_scope_user_ids(db, current_user, STUDENT_SCOPE_MODULE)
    query = db.query(Student).filter(Student.is_deleted.is_(False))
    query = _apply_student_scope(query, visible_user_ids)

    unpassed_student_ids = _teaching_plan_unpassed_student_ids_query(db)
    query = query.filter(Student.id.in_(unpassed_student_ids))

    active_schedule_student_ids = (
        db.query(EducationScheduleStudent.student_id)
        .filter(
            EducationScheduleStudent.schedule_id == schedule_id,
            EducationScheduleStudent.is_deleted.is_(False),
            EducationScheduleStudent.student_id.isnot(None),
        )
    )
    query = query.filter(~Student.id.in_(active_schedule_student_ids))

    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            or_(
                Student.student_name.ilike(like),
                Student.phone.ilike(like),
                Student.id_card_no.ilike(like),
            )
        )
    if student_status:
        query = query.filter(Student.student_status == student_status)

    total = query.count()
    rows = query.order_by(Student.created_at.desc(), Student.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    latest_order_map = _latest_order_map(db, rows)
    order_count_map = _student_order_counts(db, [item.id for item in rows])
    student_ids = [item.id for item in rows]
    raw_orders = (
        db.query(COrder)
        .filter(COrder.student_id.in_(student_ids or [-1]), COrder.is_deleted.is_(False))
        .order_by(COrder.student_id.asc(), COrder.created_at.desc(), COrder.id.desc())
        .all()
    )
    latest_order_by_student: dict[int, COrder] = {}
    for order in raw_orders:
        if order.student_id is not None:
            latest_order_by_student.setdefault(order.student_id, order)
    teacher_ids = {order.teacher_id for order in raw_orders if order.teacher_id}
    user_ids = (
        {item.owner_id for item in rows if item.owner_id}
        | {item.source_owner_id for item in rows if item.source_owner_id}
        | teacher_ids
    )
    owner_map = _get_user_profile_map(db, user_ids)
    teacher_name_map = {user_id: profile.get("name") for user_id, profile in owner_map.items()}
    order_preview_map = student_order_preview_map(db, student_ids, teacher_name_map, raw_orders)
    display_orders = [
        latest_order_map.get(item.latest_order_id) if item.latest_order_id else latest_order_by_student.get(item.id)
        for item in rows
    ]
    class_ids = {order.teaching_class_id for order in display_orders if order and order.teaching_class_id}
    class_map = {
        item.id: item
        for item in db.query(EducationClass)
        .filter(EducationClass.id.in_(class_ids or {-1}), EducationClass.is_deleted.is_(False))
        .all()
    }
    result: list[dict] = []
    for item in rows:
        latest_order = latest_order_map.get(item.latest_order_id) if item.latest_order_id else None
        latest_order = latest_order or latest_order_by_student.get(item.id)
        class_item = class_map.get(latest_order.teaching_class_id) if latest_order and latest_order.teaching_class_id else None
        teacher_id = latest_order.teacher_id if latest_order else None
        teacher_name = teacher_name_map.get(teacher_id) if teacher_id else None
        if teacher_id is None and class_item is not None:
            teacher_id = class_item.head_teacher_id
            teacher_name = class_item.head_teacher_name
        row = serialize_student_list_item(
            item,
            latest_order,
            owner_map.get(item.owner_id or -1, {}).get("name"),
            owner_map.get(item.source_owner_id or -1, {}).get("name"),
            order_count_map.get(item.id, item.order_count),
            order_preview_map.get(item.id, []),
        )
        row["classId"] = class_item.id if class_item else None
        row["className"] = class_item.class_name if class_item else None
        row["academicTeacherId"] = teacher_id
        row["academicTeacherName"] = teacher_name
        result.append(row)
    return result, total


def _find_teaching_plan_import_student(
    db: Session,
    *,
    student_name: str,
    id_card_no: str,
    certificate_info: str,
) -> tuple[Student | None, str | None]:
    """Find one student for a teaching plan import row."""
    if not student_name:
        return None, "请填写学员名称"
    if not id_card_no:
        return None, "请填写身份证号"
    if not certificate_info:
        return None, "请填写证书信息"
    query = (
        db.query(Student.id)
        .join(COrder, COrder.student_id == Student.id)
        .outerjoin(Certificate, Certificate.id == COrder.certificate_id)
        .filter(
            Student.is_deleted.is_(False),
            Student.student_name == student_name,
            Student.id_card_no == id_card_no,
            COrder.is_deleted.is_(False),
            _import_certificate_filter(certificate_info),
        )
    )
    student_ids = [row_id for row_id, in query.order_by(Student.id.asc()).distinct().limit(2).all()]
    if not student_ids:
        return None, "未匹配到学员"
    if len(student_ids) > 1:
        return None, "匹配到多名学员，请检查姓名、身份证号和证书信息"
    student = db.query(Student).filter(Student.id == student_ids[0], Student.is_deleted.is_(False)).first()
    return student, None


def import_teaching_plan_students(
    db: Session,
    schedule_id: int,
    payload: EducationTeachingPlanImportStudentsRequest,
    operator_id: int,
) -> dict[str, Any]:
    """Import teaching plan students from parsed Excel rows."""
    schedule = _get_schedule_or_404(db, schedule_id)
    existing = {
        row.student_id: row
        for row in db.query(EducationScheduleStudent)
        .filter(EducationScheduleStudent.schedule_id == schedule_id)
        .all()
    }
    seen_student_ids: set[int] = set()
    items: list[dict[str, Any]] = []
    added_ids: list[int] = []
    restored_ids: list[int] = []

    for row in payload.rows:
        student_name = _normalize_import_cell(row.student_name)
        id_card_no = _normalize_import_cell(row.id_card_no)
        certificate_info = _normalize_import_cell(row.certificate_info)
        result = {
            "rowNo": row.row_no,
            "studentName": student_name,
            "idCardNo": id_card_no,
            "phone": _normalize_import_cell(row.phone),
            "studentNo": _normalize_import_cell(row.student_no),
            "certificateInfo": certificate_info,
            "status": "FAILED",
            "message": "",
            "studentId": None,
            "scheduleStudentId": None,
        }
        student, error = _find_teaching_plan_import_student(
            db,
            student_name=student_name,
            id_card_no=id_card_no,
            certificate_info=certificate_info,
        )
        if error or student is None:
            result["message"] = error or "未匹配到学员"
            items.append(result)
            continue
        result["studentId"] = student.id
        result["studentName"] = student.student_name
        result["idCardNo"] = student.id_card_no
        result["phone"] = student.phone
        result["studentNo"] = student.student_no
        if not _has_unpassed_teaching_plan_order(db, student.id):
            result["status"] = "SKIPPED"
            result["message"] = "该学员无未通过考试的有效订单，无法导入"
            items.append(result)
            continue
        if student.id in seen_student_ids:
            result["status"] = "SKIPPED"
            result["message"] = "Excel内重复，已跳过"
            items.append(result)
            continue
        seen_student_ids.add(student.id)
        existing_row = existing.get(student.id)
        if existing_row and not existing_row.is_deleted:
            result["status"] = "SKIPPED"
            result["message"] = "学员已在当前课程中"
            result["scheduleStudentId"] = existing_row.id
            items.append(result)
            continue
        if existing_row and existing_row.is_deleted:
            existing_row.is_deleted = False
            existing_row.student_name = student.student_name
            existing_row.phone = student.phone
            existing_row.student_no = student.student_no
            existing_row.updated_by = operator_id
            db.add(existing_row)
            restored_ids.append(existing_row.id)
            result["scheduleStudentId"] = existing_row.id
        else:
            schedule_student = EducationScheduleStudent(
                schedule_id=schedule_id,
                student_id=student.id,
                student_name=student.student_name,
                phone=student.phone,
                student_no=student.student_no,
                attendance_status="PENDING",
                created_by=operator_id,
                updated_by=operator_id,
            )
            db.add(schedule_student)
            db.flush()
            existing[student.id] = schedule_student
            added_ids.append(schedule_student.id)
            result["scheduleStudentId"] = schedule_student.id
        result["status"] = "SUCCESS"
        result["message"] = "导入成功"
        items.append(result)

    db.commit()
    success_count = sum(1 for item in items if item["status"] == "SUCCESS")
    skipped_count = sum(1 for item in items if item["status"] == "SKIPPED")
    failed_count = sum(1 for item in items if item["status"] == "FAILED")
    set_audit_target("education_schedule", schedule.id, schedule.course_name)
    set_audit_content(f"教学计划【{schedule.course_name}】Excel导入上课学员，成功{success_count}人")
    set_audit_diff(
        {
            "scheduleId": schedule.id,
            "total": len(payload.rows),
            "successCount": success_count,
            "skippedCount": skipped_count,
            "failedCount": failed_count,
            "addedIds": added_ids,
            "restoredIds": restored_ids,
            "items": items[:100],
        }
    )
    return {
        "total": len(payload.rows),
        "successCount": success_count,
        "skippedCount": skipped_count,
        "failedCount": failed_count,
        "items": items,
        "detail": get_teaching_plan_detail(db, schedule_id),
    }


def _add_class_students_by_order_ids(
    db: Session,
    item: EducationClass,
    order_ids: list[int],
    operator_id: int,
    *,
    join_method: str = "MANUAL",
) -> dict[str, Any]:
    """Add selected enrolled order students into one education class."""
    order_ids = list(dict.fromkeys(order_ids))
    rows = (
        db.query(COrder, Student)
        .join(Student, Student.id == COrder.student_id)
        .filter(COrder.id.in_(order_ids), Student.is_deleted.is_(False))
        .order_by(COrder.id.asc())
        .all()
    )
    order_map = {order.id: (order, student) for order, student in rows}
    missing_ids = [order_id for order_id in order_ids if order_id not in order_map]
    if missing_ids:
        raise AppError("EDU-CLASS-PULL-ORDER-NOT-FOUND-001", f"订单不存在：{missing_ids[:10]}", 404)
    invalid_ids = [order.id for order, _student in order_map.values() if not _is_class_pull_candidate_order(order)]
    if invalid_ids:
        raise AppError("EDU-CLASS-PULL-ORDER-INVALID-001", "只能拉取已生效、未分配班级且未领证的报名订单", 400)

    student_ids = list(dict.fromkeys([student.id for _order, student in order_map.values()]))
    assigned_student_ids = [
        row.student_id
        for row in db.query(EducationClassStudent.student_id)
        .filter(
            EducationClassStudent.student_id.in_(student_ids),
            EducationClassStudent.is_deleted.is_(False),
            EducationClassStudent.status == "ACTIVE",
        )
        .all()
    ]
    if assigned_student_ids:
        raise AppError("EDU-CLASS-PULL-STUDENT-ASSIGNED-001", "所选学员已分配班级，不能重复拉取", 409)
    existing = {
        row.student_id: row
        for row in db.query(EducationClassStudent)
        .filter(EducationClassStudent.class_id == item.id, EducationClassStudent.student_id.in_(student_ids))
        .all()
    }
    duplicate_ids = [student_id for student_id, row in existing.items() if not row.is_deleted and row.status == "ACTIVE"]
    if duplicate_ids:
        raise AppError("EDU-CLASS-PULL-STUDENT-DUPLICATE-001", "所选学员已在当前班级内", 409)

    now = datetime.now()
    added_ids: list[int] = []
    restored_ids: list[int] = []
    student_names: list[str] = []
    for order_id in order_ids:
        order, student = order_map[order_id]
        row = existing.get(student.id)
        row_payload = {
            "order_id": order.id,
            "product_id": order.product_id,
            "product_name_snapshot": order.product_name,
            "certificate_id": order.certificate_id,
            "certificate_name_snapshot": order.certificate_name,
            "student_name_snapshot": student.student_name,
            "phone_snapshot": student.phone,
            "joined_at": now,
            "join_method": join_method,
            "status": "ACTIVE",
            "is_deleted": False,
            "updated_by": operator_id,
            "remark": None,
        }
        if row is None:
            row = EducationClassStudent(
                class_id=item.id,
                student_id=student.id,
                created_by=operator_id,
                **row_payload,
            )
            db.add(row)
            db.flush()
            added_ids.append(row.id)
        else:
            for key, value in row_payload.items():
                setattr(row, key, value)
            db.add(row)
            restored_ids.append(row.id)
        order.teaching_class_id = item.id
        order.teacher_id = item.head_teacher_id
        order.updated_by = operator_id
        db.add(order)
        student_names.append(student.student_name)
    _update_class_student_count(db, item.id)
    return {
        "orderIds": order_ids,
        "studentIds": student_ids,
        "studentNames": student_names,
        "addedIds": added_ids,
        "restoredIds": restored_ids,
    }


def pull_class_students(
    db: Session,
    class_id: int,
    payload: EducationClassPullStudentsRequest,
    operator_id: int,
) -> dict[str, Any]:
    """Pull selected enrolled order students into one education class."""
    item = _get_class_or_404(db, class_id)
    result = _add_class_students_by_order_ids(db, item, payload.order_ids, operator_id, join_method="MANUAL")
    db.commit()
    db.refresh(item)
    set_audit_target("education_class", item.id, item.class_name)
    set_audit_content(f"班级【{item.class_name}】拉取{len(result['addedIds']) + len(result['restoredIds'])}名学员")
    set_audit_diff(
        {
            "classId": item.id,
            **result,
        }
    )
    return get_class_detail(db, class_id)


def confirm_class_student_import(
    db: Session,
    class_id: int,
    payload: EducationClassStudentImportConfirmRequest,
    operator_id: int,
) -> dict[str, Any]:
    """Confirm and import previously previewed eligible class students."""
    item = _get_class_or_404(db, class_id)
    result = _add_class_students_by_order_ids(db, item, payload.order_ids, operator_id, join_method="IMPORT")
    db.commit()
    db.refresh(item)
    imported_count = len(result["addedIds"]) + len(result["restoredIds"])
    set_audit_target("education_class", item.id, item.class_name)
    set_audit_content(f"班级【{item.class_name}】Excel导入{imported_count}名学员")
    set_audit_diff({"classId": item.id, **result})
    return {
        "total": len(payload.order_ids),
        "successCount": imported_count,
        "failedCount": len(payload.order_ids) - imported_count,
        "detail": get_class_detail(db, class_id),
    }


def remove_class_student(db: Session, class_id: int, class_student_id: int, operator_id: int) -> dict[str, Any]:
    """Soft delete one student from an education class."""
    item = _get_class_or_404(db, class_id)
    row = (
        db.query(EducationClassStudent)
        .filter(EducationClassStudent.id == class_student_id, EducationClassStudent.class_id == class_id, EducationClassStudent.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("EDU-CLASS-STUDENT-NOT-FOUND-001", "班级学员不存在", 404)
    before = serialize_class_student(row)
    row.is_deleted = True
    row.status = "REMOVED"
    row.updated_by = operator_id
    db.add(row)
    if row.order_id is not None:
        order = db.query(COrder).filter(COrder.id == row.order_id, COrder.is_deleted.is_(False)).first()
        if order and order.teaching_class_id == class_id:
            order.teaching_class_id = None
            if order.teacher_id == item.head_teacher_id:
                order.teacher_id = None
            order.updated_by = operator_id
            db.add(order)
    _update_class_student_count(db, class_id)
    db.commit()
    db.refresh(item)
    set_audit_target("education_class_student", row.id, row.student_name_snapshot)
    set_audit_content(f"从班级【{item.class_name}】移除学员【{row.student_name_snapshot}】")
    set_audit_diff({"before": before, "classId": item.id, "className": item.class_name})
    return get_class_detail(db, class_id)


def update_teaching_plan_student_attendance(
    db: Session,
    schedule_id: int,
    schedule_student_id: int,
    payload: EducationTeachingPlanAttendanceRequest,
    operator_id: int,
) -> dict[str, Any]:
    """Update one teaching plan student's attendance status."""
    schedule = _get_schedule_or_404(db, schedule_id)
    row = (
        db.query(EducationScheduleStudent)
        .filter(
            EducationScheduleStudent.id == schedule_student_id,
            EducationScheduleStudent.schedule_id == schedule_id,
            EducationScheduleStudent.is_deleted.is_(False),
        )
        .first()
    )
    if row is None:
        raise AppError("EDU-TEACHING-PLAN-STUDENT-NOT-FOUND-002", "排课学员不存在", 404)
    before = serialize_schedule_student(row)
    row.attendance_status = payload.attendance_status
    row.morning_sign_time = payload.morning_sign_time
    row.afternoon_sign_time = payload.afternoon_sign_time
    row.sign_source = "MANUAL"
    row.remark = _normalize_text(payload.remark)
    row.updated_by = operator_id
    db.add(row)
    db.commit()
    set_audit_target("education_schedule_student", row.id, row.student_name)
    after = serialize_schedule_student(row)
    set_audit_content(f"手动登记学员【{row.student_name}】课程【{schedule.course_name}】出勤状态为【{payload.attendance_status}】")
    set_audit_diff({"before": before, "after": after, "scheduleId": schedule.id, "scheduleName": schedule.course_name, "signSource": "MANUAL"})
    return after


def save_teaching_plan_paper_sheet(
    db: Session,
    schedule_id: int,
    payload: EducationTeachingPlanPaperSheetRequest,
    operator_id: int,
) -> dict[str, Any]:
    """Save uploaded paper sign sheet files on a teaching plan."""
    schedule = _get_schedule_or_404(db, schedule_id)
    before = serialize_schedule(schedule)
    schedule.paper_sign_sheet_files = payload.paper_sign_sheet_files
    schedule.updated_by = operator_id
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    set_audit_target("education_schedule", schedule.id, schedule.course_name)
    set_audit_content(f"上传教学计划【{schedule.course_name}】纸质签到表")
    set_audit_diff({"before": before, "after": serialize_schedule(schedule)})
    return serialize_schedule(schedule)


def confirm_schedules(db: Session, payload: EducationScheduleConfirmRequest, operator_id: int) -> dict[str, Any]:
    """Confirm pending schedules and move them into the formal schedule list."""
    schedule_ids = list(dict.fromkeys(payload.schedule_ids))
    rows = (
        db.query(EducationSchedule)
        .filter(EducationSchedule.id.in_(schedule_ids), EducationSchedule.is_deleted.is_(False))
        .order_by(EducationSchedule.start_time.asc(), EducationSchedule.id.asc())
        .all()
    )
    found_ids = {item.id for item in rows}
    missing_ids = [schedule_id for schedule_id in schedule_ids if schedule_id not in found_ids]
    if missing_ids:
        raise AppError("EDU-SCHEDULE-CONFIRM-NOT-FOUND-001", f"排课不存在：{missing_ids[:10]}", 404)

    invalid_status_ids = [item.id for item in rows if item.status != "PENDING"]
    if invalid_status_ids:
        raise AppError("EDU-SCHEDULE-CONFIRM-STATUS-INVALID-001", "只能确认待确认状态的排课", 400)

    before = [serialize_schedule(item) for item in rows]
    for item in rows:
        item.status = "CONFIRMED"
        item.updated_by = operator_id
        db.add(item)
    db.commit()

    confirmed_ids = [item.id for item in rows]
    set_audit_target("education_schedule", confirmed_ids[0], f"确认排班{len(confirmed_ids)}条")
    set_audit_content(f"确认排班{len(confirmed_ids)}条，已进入正式排课列表")
    set_audit_diff({"before": before, "afterStatus": "CONFIRMED", "scheduleIds": confirmed_ids})
    return {"confirmedCount": len(confirmed_ids), "scheduleIds": confirmed_ids}


def reset_auto_generated_pending_schedules(db: Session, payload: EducationScheduleResetPendingRequest, operator_id: int) -> dict[str, Any]:
    """Clear auto-generated pending schedules before they are confirmed."""
    schedule_ids = list(dict.fromkeys(payload.schedule_ids))
    rows = (
        db.query(EducationSchedule)
        .filter(EducationSchedule.id.in_(schedule_ids), EducationSchedule.is_deleted.is_(False))
        .order_by(EducationSchedule.start_time.asc(), EducationSchedule.id.asc())
        .all()
    )
    found_ids = {item.id for item in rows}
    missing_ids = [schedule_id for schedule_id in schedule_ids if schedule_id not in found_ids]
    if missing_ids:
        raise AppError("EDU-SCHEDULE-RESET-NOT-FOUND-001", f"排课不存在：{missing_ids[:10]}", 404)

    invalid_rows = [
        item.id
        for item in rows
        if item.status != "PENDING" or not (item.remark or "").startswith("自动排课规则：")
    ]
    if invalid_rows:
        raise AppError("EDU-SCHEDULE-RESET-SCOPE-INVALID-001", "只能重置自动排课生成的待确认排课", 400)

    before = [serialize_schedule(item) for item in rows]
    for item in rows:
        item.is_deleted = True
        item.updated_by = operator_id
        db.add(item)
    db.commit()

    reset_ids = [item.id for item in rows]
    set_audit_target("education_schedule", reset_ids[0], f"重置待确认排课{len(reset_ids)}条")
    set_audit_content(f"重置自动排课生成的待确认排课{len(reset_ids)}条")
    set_audit_diff({"before": before, "scheduleIds": reset_ids})
    return {"resetCount": len(reset_ids), "scheduleIds": reset_ids}


def update_teacher(db: Session, teacher_id: int, payload: EducationTeacherUpdateRequest, operator_id: int) -> EducationTeacher:
    """Update one education teacher."""
    item = _get_teacher_or_404(db, teacher_id)
    before = serialize_teacher(item, _teacher_site_map(db, [teacher_id]).get(teacher_id, []))
    if payload.user_id is not None:
        _get_user_or_404(db, payload.user_id)
    item.teacher_name = payload.teacher_name
    item.teacher_type = payload.teacher_type
    item.user_id = payload.user_id
    item.phone = _normalize_text(payload.phone)
    item.avatar_url = _normalize_text(payload.avatar_url)
    item.subjects = payload.subjects
    item.student_count = payload.student_count
    item.rating = payload.rating
    item.status = payload.status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.flush()
    sites = _replace_teacher_sites(db, item, payload.site_ids)
    db.commit()
    db.refresh(item)
    set_audit_target("education_teacher", item.id, item.teacher_name)
    set_audit_content(f"修改讲师【{item.teacher_name}】")
    set_audit_diff(_teacher_diff(before, item, sites))
    return item


def update_class(db: Session, class_id: int, payload: EducationClassUpdateRequest, operator_id: int) -> EducationClass:
    """Update one education class."""
    item = _get_class_or_404(db, class_id)
    before = serialize_class(item)
    if payload.generation_method not in CLASS_GENERATION_METHODS:
        raise AppError("EDU-CLASS-GENERATION-METHOD-002", "生成方式不正确", 400)
    if payload.status not in CLASS_STATUSES:
        raise AppError("EDU-CLASS-STATUS-002", "班级状态不正确", 400)
    head_teacher = _get_user_or_404(db, payload.head_teacher_id)
    rule: EducationClassRule | None = None
    if payload.generation_method == "RULE":
        if payload.rule_id is None:
            raise AppError("EDU-CLASS-RULE-REQUIRED-002", "规则生成班级必须选择分班规则", 400)
        rule = _get_class_rule_or_404(db, payload.rule_id)
        if rule.status != "ACTIVE":
            raise AppError("EDU-CLASS-RULE-INACTIVE-002", "请选择启用状态的分班规则", 400)
        rule_teacher = (
            db.query(EducationClassRuleTeacher)
            .filter(EducationClassRuleTeacher.rule_id == rule.id, EducationClassRuleTeacher.teacher_id == head_teacher.id)
            .first()
        )
        if rule_teacher is None:
            raise AppError("EDU-CLASS-RULE-TEACHER-002", "班主任必须来自所选分班规则", 400)
    elif payload.rule_id is not None:
        raise AppError("EDU-CLASS-RULE-METHOD-002", "只有规则生成班级可以选择分班规则", 400)
    item.class_name = payload.class_name
    item.generation_method = payload.generation_method
    item.rule_id = rule.id if rule is not None else None
    item.certificate_id = rule.certificate_id if rule is not None else None
    item.capacity = rule.default_capacity if rule is not None else item.capacity
    item.auto_assign_enabled = rule is not None
    item.head_teacher_id = head_teacher.id
    item.head_teacher_name = head_teacher.real_name or head_teacher.username
    item.status = payload.status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.query(COrder).filter(COrder.teaching_class_id == item.id, COrder.is_deleted.is_(False)).update(
        {COrder.teacher_id: item.head_teacher_id, COrder.updated_by: operator_id},
        synchronize_session=False,
    )
    db.commit()
    db.refresh(item)
    set_audit_target("education_class", item.id, item.class_name)
    set_audit_content(f"修改班级【{item.class_name}】")
    set_audit_diff(_class_diff(before, item))
    return item


def update_class_rule(db: Session, rule_id: int, payload: EducationClassRuleUpdateRequest, operator_id: int) -> EducationClassRule:
    """Update one education class assignment rule."""
    item = _get_class_rule_or_404(db, rule_id)
    product_map, teacher_map = _class_rule_relation_maps(db, [rule_id])
    before = serialize_class_rule(item, product_map.get(rule_id, []), teacher_map.get(rule_id, []))
    if payload.status not in CLASS_RULE_STATUSES:
        raise AppError("EDU-CLASS-RULE-STATUS-002", "分班规则状态不正确", 400)
    certificate = (
        db.query(Certificate)
        .filter(Certificate.id == payload.certificate_id, Certificate.is_deleted.is_(False), Certificate.status == "ACTIVE")
        .first()
    )
    if certificate is None:
        raise AppError("EDU-CLASS-RULE-CERTIFICATE-NOT-FOUND-002", "请选择有效证书", 400)
    item.rule_name = payload.rule_name
    item.certificate_id = certificate.id
    item.certificate_name_snapshot = certificate.certificate_name
    item.default_capacity = payload.default_capacity
    item.status = payload.status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.flush()
    products, teachers = _replace_class_rule_relations(db, item, payload.product_ids, payload.teachers, exclude_rule_id=item.id)
    db.commit()
    db.refresh(item)
    set_audit_target("education_class_rule", item.id, item.rule_name)
    set_audit_content(f"修改分班规则【{item.rule_name}】")
    set_audit_diff(_class_rule_diff(before, item, products, teachers))
    return item


def update_auto_schedule_rule(
    db: Session,
    rule_id: int,
    payload: EducationAutoScheduleRuleUpdateRequest,
    operator_id: int,
) -> EducationAutoScheduleRule:
    """Update one auto schedule rule."""
    item = _get_auto_schedule_rule_or_404(db, rule_id)
    site_map, teacher_map, exclude_date_map = _auto_schedule_rule_relation_maps(db, [rule_id])
    before = serialize_auto_schedule_rule(item, site_map.get(rule_id, []), teacher_map.get(rule_id, []), exclude_date_map.get(rule_id, []))
    _assert_auto_schedule_rule_code_unique(db, payload.rule_code, exclude_id=rule_id)
    certificate_short_name = _normalize_text(payload.certificate_short_name or payload.course_name)
    if certificate_short_name is None:
        raise AppError("EDU-AUTO-SCHEDULE-CERTIFICATE-SHORT-NAME-002", "请选择证书简称", 400)
    item.rule_code = payload.rule_code
    item.rule_name = payload.rule_name
    item.course_name = certificate_short_name
    item.certificate_short_name = certificate_short_name
    item.course_type = payload.course_type
    item.schedule_time_slots = [slot.model_dump(by_alias=True) for slot in payload.schedule_time_slots]
    item.include_weekends = payload.include_weekends
    item.include_holidays = payload.include_holidays
    item.holiday_dates = [row.isoformat() for row in payload.holiday_dates]
    item.capacity = payload.capacity
    item.status = payload.status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.flush()
    sites, teachers, exclude_dates = _replace_auto_schedule_rule_relations(db, item, payload.site_ids, payload.teacher_ids, payload.exclude_dates)
    db.commit()
    db.refresh(item)
    set_audit_target("education_auto_schedule_rule", item.id, item.rule_name)
    set_audit_content(f"修改自动排课规则【{item.rule_name}】")
    set_audit_diff(_auto_schedule_rule_diff(before, item, sites, teachers, exclude_dates))
    return item


def delete_auto_schedule_rule(db: Session, rule_id: int, operator_id: int) -> None:
    """Soft delete one auto schedule rule."""
    item = _get_auto_schedule_rule_or_404(db, rule_id)
    site_map, teacher_map, exclude_date_map = _auto_schedule_rule_relation_maps(db, [rule_id])
    before = serialize_auto_schedule_rule(item, site_map.get(rule_id, []), teacher_map.get(rule_id, []), exclude_date_map.get(rule_id, []))
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_auto_schedule_rule", item.id, item.rule_name)
    set_audit_content(f"删除自动排课规则【{item.rule_name}】")
    set_audit_diff({"before": before})


def delete_class_rule(db: Session, rule_id: int, operator_id: int) -> None:
    """Soft delete one education class assignment rule."""
    item = _get_class_rule_or_404(db, rule_id)
    product_map, teacher_map = _class_rule_relation_maps(db, [rule_id])
    before = serialize_class_rule(item, product_map.get(rule_id, []), teacher_map.get(rule_id, []))
    item.is_deleted = True
    item.status = "DISABLED"
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_class_rule", item.id, item.rule_name)
    set_audit_content(f"删除分班规则【{item.rule_name}】")
    set_audit_diff({"before": before})


def _parse_time_slot(value: dict[str, Any]) -> tuple[time, time]:
    """Parse one schedule time slot from rule settings."""
    start_text = str(value.get("startTime") or "").strip()
    end_text = str(value.get("endTime") or "").strip()
    try:
        start_hour, start_minute = [int(part) for part in start_text.split(":")]
        end_hour, end_minute = [int(part) for part in end_text.split(":")]
        start = time(start_hour, start_minute)
        end = time(end_hour, end_minute)
    except (TypeError, ValueError) as exc:
        raise AppError("EDU-AUTO-SCHEDULE-TIME-SLOT-INVALID-001", "排课时间段格式不正确", 400) from exc
    if end <= start:
        raise AppError("EDU-AUTO-SCHEDULE-TIME-SLOT-INVALID-002", "排课结束时间必须晚于开始时间", 400)
    return start, end


def _daterange(start_date: date, end_date: date) -> list[date]:
    """Return inclusive date list."""
    if end_date < start_date:
        raise AppError("EDU-AUTO-SCHEDULE-DATE-RANGE-INVALID-001", "排课结束日期不能早于开始日期", 400)
    result: list[date] = []
    current = start_date
    while current <= end_date:
        result.append(current)
        current += timedelta(days=1)
    return result


def _auto_schedule_existing_exists(db: Session, site_id: int, start_at: datetime, end_at: datetime) -> bool:
    """Return whether one site already has overlapping schedules."""
    return (
        db.query(EducationSchedule)
        .filter(
            EducationSchedule.site_id == site_id,
            EducationSchedule.is_deleted.is_(False),
            EducationSchedule.start_time < end_at,
            EducationSchedule.end_time > start_at,
        )
        .first()
        is not None
    )


def generate_auto_schedule_plan(db: Session, payload: EducationAutoScheduleGenerateRequest, operator_id: int) -> dict[str, Any]:
    """Generate pending schedules from one auto schedule rule."""
    rule = _get_auto_schedule_rule_or_404(db, payload.rule_id)
    if rule.status != "ACTIVE":
        raise AppError("EDU-AUTO-SCHEDULE-RULE-DISABLED-001", "只能使用启用状态的自动排课规则", 400)
    site_map, teacher_map, exclude_date_map = _auto_schedule_rule_relation_maps(db, [rule.id])
    rule_sites = site_map.get(rule.id, [])
    rule_teachers = teacher_map.get(rule.id, [])
    if not rule_sites:
        raise AppError("EDU-AUTO-SCHEDULE-SITE-EMPTY-001", "自动排课规则未配置站点", 400)
    if not rule_teachers:
        raise AppError("EDU-AUTO-SCHEDULE-TEACHER-EMPTY-001", "自动排课规则未配置老师", 400)

    allowed_site_ids = {row.site_id for row in rule_sites}
    requested_site_ids = list(dict.fromkeys(payload.site_ids or [row.site_id for row in rule_sites]))
    invalid_site_ids = [site_id for site_id in requested_site_ids if site_id not in allowed_site_ids]
    if invalid_site_ids:
        raise AppError("EDU-AUTO-SCHEDULE-SITE-SCOPE-INVALID-001", "只能选择规则内配置的站点生成排课", 400)

    selected_sites = [row for row in rule_sites if row.site_id in requested_site_ids]
    include_weekends = rule.include_weekends if payload.include_weekends is None else payload.include_weekends
    include_holidays = rule.include_holidays if payload.include_holidays is None else payload.include_holidays
    configured_exclude_dates = {row.exclude_date for row in exclude_date_map.get(rule.id, [])}
    requested_exclude_dates = set(payload.exclude_dates)
    holiday_dates = {date.fromisoformat(row) for row in (rule.holiday_dates or [])}
    excluded_dates = configured_exclude_dates | requested_exclude_dates
    start_date, end_date = payload.date_range[0], payload.date_range[1]
    today = datetime.now().date()
    time_slots = [_parse_time_slot(row) for row in (rule.schedule_time_slots or [])]
    if not time_slots:
        raise AppError("EDU-AUTO-SCHEDULE-TIME-SLOT-EMPTY-001", "自动排课规则未配置排课时间", 400)
    certificate_short_name = _normalize_text(rule.certificate_short_name or _certificate_short_name_from_course(rule.course_name) or rule.course_name)
    if certificate_short_name is None:
        raise AppError("EDU-AUTO-SCHEDULE-CERTIFICATE-SHORT-NAME-003", "自动排课规则未配置证书简称", 400)

    created: list[EducationSchedule] = []
    skipped: list[dict[str, Any]] = []
    teacher_cursor = 0
    if payload.overwrite_existing:
        db.query(EducationSchedule).filter(
            EducationSchedule.site_id.in_([row.site_id for row in selected_sites]),
            EducationSchedule.is_deleted.is_(False),
            EducationSchedule.status == "PENDING",
            EducationSchedule.start_time >= datetime.combine(max(start_date, today), time.min),
            EducationSchedule.start_time <= datetime.combine(end_date, time.max),
        ).update({EducationSchedule.is_deleted: True, EducationSchedule.updated_by: operator_id}, synchronize_session=False)
        db.flush()

    for current_date in _daterange(start_date, end_date):
        if current_date < today:
            skipped.append({"date": current_date.isoformat(), "reason": "过往日期不可排课"})
            continue
        if current_date in excluded_dates:
            skipped.append({"date": current_date.isoformat(), "reason": "排除日期"})
            continue
        if current_date.weekday() >= 5 and not include_weekends:
            skipped.append({"date": current_date.isoformat(), "reason": "周末不排课"})
            continue
        if current_date in holiday_dates and not include_holidays:
            skipped.append({"date": current_date.isoformat(), "reason": "节假日不排课"})
            continue
        for site in selected_sites:
            for start_time, end_time in time_slots:
                start_at = datetime.combine(current_date, start_time)
                end_at = datetime.combine(current_date, end_time)
                if _auto_schedule_existing_exists(db, site.site_id, start_at, end_at):
                    skipped.append({"date": current_date.isoformat(), "siteId": site.site_id, "reason": "同站点同时间已有排课"})
                    continue
                teacher = rule_teachers[teacher_cursor % len(rule_teachers)]
                teacher_cursor += 1
                item = EducationSchedule(
                    course_name=_schedule_course_name(certificate_short_name, site.site_name, start_at),
                    certificate_short_name=certificate_short_name,
                    course_type=rule.course_type,
                    teacher_id=teacher.user_id,
                    teacher_name=teacher.teacher_name,
                    site_id=site.site_id,
                    site_name=site.site_name,
                    start_time=start_at,
                    end_time=end_at,
                    morning_sign_start_time=DEFAULT_MORNING_SIGN_START_TIME,
                    morning_sign_end_time=DEFAULT_MORNING_SIGN_END_TIME,
                    afternoon_sign_start_time=DEFAULT_AFTERNOON_SIGN_START_TIME,
                    afternoon_sign_end_time=DEFAULT_AFTERNOON_SIGN_END_TIME,
                    capacity=rule.capacity,
                    booked_count=0,
                    status="PENDING",
                    remark=f"自动排课规则：{rule.rule_name}",
                    created_by=operator_id,
                    updated_by=operator_id,
                )
                db.add(item)
                created.append(item)
    db.flush()
    created_ids = [item.id for item in created]
    db.commit()
    set_audit_target("education_auto_schedule_rule", rule.id, rule.rule_name)
    set_audit_content(f"执行自动排课【{rule.rule_name}】，生成{len(created_ids)}条待确认排课")
    set_audit_diff(
        {
            "rule": get_auto_schedule_rule_detail(db, rule.id),
            "request": payload.model_dump(by_alias=True),
            "createdScheduleIds": created_ids,
            "skipped": skipped[:100],
        }
    )
    return {
        "createdCount": len(created_ids),
        "skippedCount": len(skipped),
        "createdScheduleIds": created_ids,
        "skipped": skipped[:100],
    }


def delete_schedule(db: Session, schedule_id: int, operator_id: int) -> None:
    """Soft delete one education schedule."""
    item = _get_schedule_or_404(db, schedule_id)
    before = serialize_schedule(item)
    booking_rows = (
        db.query(EducationBookingRecord)
        .filter(
            EducationBookingRecord.schedule_id == item.id,
            EducationBookingRecord.status.in_(["PENDING", "CONFIRMED"]),
            EducationBookingRecord.is_deleted.is_(False),
        )
        .all()
    )
    cancelled_booking_ids: list[int] = []
    for booking in booking_rows:
        booking.status = "SCHEDULE_CANCELLED"
        booking.handled_at = datetime.now()
        booking.handled_by = operator_id
        booking.handle_remark = "排课删除，预约自动取消"
        booking.updated_by = operator_id
        release_booking_entitlement(db, booking, reason="排课取消释放约课权益", operator_type="ADMIN", operator_id=operator_id)
        db.add(booking)
        cancelled_booking_ids.append(booking.id)
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    _refresh_schedule_booked_count(db, item.id)
    db.commit()
    set_audit_target("education_schedule", item.id, item.course_name)
    set_audit_content(f"删除排课【{item.course_name}】")
    set_audit_diff({"before": before, "scheduleCancelledBookingIds": cancelled_booking_ids})


def delete_teacher(db: Session, teacher_id: int, operator_id: int) -> None:
    """Soft delete one education teacher."""
    item = _get_teacher_or_404(db, teacher_id)
    before = serialize_teacher(item, _teacher_site_map(db, [teacher_id]).get(teacher_id, []))
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_teacher", item.id, item.teacher_name)
    set_audit_content(f"删除讲师【{item.teacher_name}】")
    set_audit_diff({"before": before})
