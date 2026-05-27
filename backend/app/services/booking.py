import json
from datetime import date, datetime, time, timedelta
from typing import Any
from urllib.parse import quote

from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.core.config import get_settings
from app.models.auth import SystemLog, UnifiedUser
from app.models.booking import (
    EducationAutoScheduleExcludeDate,
    EducationAutoScheduleRule,
    EducationAutoScheduleRuleSite,
    EducationAutoScheduleRuleTeacher,
    EducationSchedule,
    EducationScheduleStudent,
    EducationSite,
    EducationTeacher,
    EducationTeacherSite,
)
from app.models.business import COrder, Student
from app.models.education_lifecycle import EducationExamScore
from app.services.operation_logs import serialize_operation_log
from app.schemas.booking import (
    EducationAutoScheduleGenerateRequest,
    EducationAutoScheduleRuleCreateRequest,
    EducationAutoScheduleRuleUpdateRequest,
    EducationScheduleConfirmRequest,
    EducationScheduleCreateRequest,
    EducationScheduleResetPendingRequest,
    EducationScheduleUpdateRequest,
    EducationSiteCreateRequest,
    EducationSiteUpdateRequest,
    EducationTeacherCreateRequest,
    EducationTeacherUpdateRequest,
    EducationTeachingPlanAttendanceRequest,
    EducationTeachingPlanPaperSheetRequest,
    EducationTeachingPlanPullStudentsRequest,
    EducationPublicScheduleSignRequest,
)

DEFAULT_MORNING_SIGN_START_TIME = time(7, 30)
DEFAULT_MORNING_SIGN_END_TIME = time(12, 0)
DEFAULT_AFTERNOON_SIGN_START_TIME = time(12, 1)
DEFAULT_AFTERNOON_SIGN_END_TIME = time(19, 0)

AUTO_SCHEDULE_RULE_PERMISSIONS = [
    ("education:teaching:group", "教学管理", "MENU", None, None, "education:menu", 16),
    ("education:teaching-plan:menu", "教学计划", "MENU", "/education/teaching-plans", "EducationTeachingPlanList", "education:teaching:group", 3),
    ("education:checkin:menu", "签到记录", "MENU", "/education/checkins", "EducationCheckinList", "education:teaching:group", 4),
    ("education:teaching-plan:pull-students", "拉取上课学员", "BUTTON", None, None, "education:teaching-plan:menu", 1),
    ("education:teaching-plan:attendance", "登记出勤", "BUTTON", None, None, "education:teaching-plan:menu", 2),
    ("education:teaching-plan:upload-sheet", "上传纸质签到表", "BUTTON", None, None, "education:teaching-plan:menu", 3),
    ("education:teaching-plan:print", "打印签到表", "BUTTON", None, None, "education:teaching-plan:menu", 4),
    ("education:auto-schedule:menu", "自动排课管理", "MENU", "/education/auto-schedules", "EducationAutoScheduleList", "education:teaching:group", 2),
    ("education:auto-schedule:create", "新增自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 1),
    ("education:auto-schedule:update", "编辑自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 2),
    ("education:auto-schedule:delete", "删除自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 3),
    ("education:auto-schedule:generate", "生成自动排课计划", "BUTTON", None, None, "education:auto-schedule:menu", 4),
    ("education:auto-schedule:confirm", "确认排班", "BUTTON", None, None, "education:auto-schedule:menu", 5),
    ("education:auto-schedule:reset", "重置待确认排课", "BUTTON", None, None, "education:auto-schedule:menu", 6),
]

def _normalize_text(value: str | None) -> str | None:
    """Return trimmed text or None."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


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
        "siteCode": item.site_code,
        "siteName": item.site_name,
        "contactPerson": item.contact_person,
        "contactPhone": item.contact_phone,
        "address": item.address,
        "capacity": item.capacity,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def serialize_schedule(item: EducationSchedule) -> dict[str, Any]:
    """Serialize one education schedule row."""
    return {
        "id": item.id,
        "courseName": item.course_name,
        "certificateShortName": item.certificate_short_name or _certificate_short_name_from_course(item.course_name),
        "courseType": item.course_type,
        "teacherId": item.teacher_id,
        "teacherName": item.teacher_name,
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
    return {
        "id": item.id,
        "courseName": item.course_name,
        "certificateShortName": item.certificate_short_name or _certificate_short_name_from_course(item.course_name),
        "courseType": item.course_type,
        "teacherName": item.teacher_name,
        "siteName": item.site_name,
        "startTime": _serialize_time(item.start_time),
        "endTime": _serialize_time(item.end_time),
        "morningSignStartTime": _serialize_clock_time(item.morning_sign_start_time),
        "morningSignEndTime": _serialize_clock_time(item.morning_sign_end_time),
        "afternoonSignStartTime": _serialize_clock_time(item.afternoon_sign_start_time),
        "afternoonSignEndTime": _serialize_clock_time(item.afternoon_sign_end_time),
        "status": item.status,
    }


def serialize_schedule_student(item: EducationScheduleStudent) -> dict[str, Any]:
    """Serialize one schedule student row."""
    return {
        "id": item.id,
        "scheduleId": item.schedule_id,
        "studentId": item.student_id,
        "studentName": item.student_name,
        "phone": item.phone,
        "studentNo": item.student_no,
        "attendanceStatus": item.attendance_status,
        "morningSignTime": _serialize_time(item.morning_sign_time),
        "afternoonSignTime": _serialize_time(item.afternoon_sign_time),
        "signSource": item.sign_source,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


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
        "siteId": schedule.site_id,
        "siteName": schedule.site_name,
        "startTime": _serialize_time(schedule.start_time),
        "endTime": _serialize_time(schedule.end_time),
        "scheduleStatus": schedule.status,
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


def _latest_practice_exam_map(db: Session, student_ids: list[int]) -> dict[int, str]:
    """Return latest practical exam date text grouped by student ID."""
    if not student_ids:
        return {}
    rows = (
        db.query(EducationExamScore.student_id, func.max(EducationExamScore.exam_time))
        .filter(EducationExamScore.student_id.in_(student_ids), EducationExamScore.subject_type == "LEARN")
        .group_by(EducationExamScore.student_id)
        .all()
    )
    result: dict[int, str] = {}
    for student_id, exam_time in rows:
        if exam_time:
            result[student_id] = exam_time.isoformat()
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


def _resolve_teacher_snapshot(db: Session, teacher_id: int | None, teacher_name: str | None) -> tuple[int | None, str | None]:
    """Resolve teacher system user ID and display name for one schedule."""
    if teacher_id is None:
        return None, _normalize_text(teacher_name)
    user = _get_user_or_404(db, teacher_id)
    return user.id, user.real_name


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
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationSite], int]:
    """List education sites with pagination."""
    query = db.query(EducationSite).filter(EducationSite.is_deleted.is_(False))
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


def list_site_options(db: Session, *, keyword: str | None = None, status: str = "ACTIVE") -> list[dict[str, Any]]:
    """Return site options for selectors."""
    query = db.query(EducationSite).filter(EducationSite.is_deleted.is_(False))
    if status:
        query = query.filter(EducationSite.status == status)
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(or_(EducationSite.site_code.ilike(like), EducationSite.site_name.ilike(like)))
    rows = query.order_by(EducationSite.sort.asc(), EducationSite.created_at.desc(), EducationSite.id.desc()).limit(100).all()
    return [{"id": item.id, "siteName": item.site_name, "siteCode": item.site_code} for item in rows]


def create_site(db: Session, payload: EducationSiteCreateRequest, operator_id: int) -> EducationSite:
    """Create one education site."""
    _assert_site_code_unique(db, payload.site_code)
    item = EducationSite(
        site_code=payload.site_code,
        site_name=payload.site_name,
        contact_person=_normalize_text(payload.contact_person),
        contact_phone=_normalize_text(payload.contact_phone),
        address=_normalize_text(payload.address),
        capacity=payload.capacity,
        sort=payload.sort,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_site", item.id, item.site_name)
    set_audit_content(f"新增站点【{item.site_name}】")
    set_audit_diff(_site_diff(None, item))
    return item


def update_site(db: Session, site_id: int, payload: EducationSiteUpdateRequest, operator_id: int) -> EducationSite:
    """Update one education site."""
    item = _get_site_or_404(db, site_id)
    before = serialize_site(item)
    _assert_site_code_unique(db, payload.site_code, exclude_id=site_id)
    item.site_code = payload.site_code
    item.site_name = payload.site_name
    item.contact_person = _normalize_text(payload.contact_person)
    item.contact_phone = _normalize_text(payload.contact_phone)
    item.address = _normalize_text(payload.address)
    item.capacity = payload.capacity
    item.sort = payload.sort
    item.status = payload.status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.flush()
    db.query(EducationSchedule).filter(
        EducationSchedule.site_id == item.id,
        EducationSchedule.is_deleted.is_(False),
    ).update(
        {EducationSchedule.site_name: item.site_name, EducationSchedule.updated_by: operator_id},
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
    has_schedule = (
        db.query(EducationSchedule)
        .filter(EducationSchedule.site_id == site_id, EducationSchedule.is_deleted.is_(False))
        .first()
        is not None
    )
    if has_schedule:
        raise AppError("EDU-SITE-HAS-SCHEDULE-001", "该站点已有排课，不能删除", 400)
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
                EducationSchedule.site_name.ilike(like),
            )
        )
    if course_type:
        query = query.filter(EducationSchedule.course_type == course_type)
    if teacher_name:
        query = query.filter(EducationSchedule.teacher_name.ilike(f"%{teacher_name.strip()}%"))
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
                EducationSchedule.site_name.ilike(like),
            )
        )
    if course_type:
        query = query.filter(EducationSchedule.course_type == course_type)
    if teacher_name:
        query = query.filter(EducationSchedule.teacher_name.ilike(f"%{teacher_name.strip()}%"))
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
    teacher_id, teacher_name = _resolve_teacher_snapshot(db, payload.teacher_id, payload.teacher_name)
    if teacher_id is None and _normalize_text(teacher_name) is None:
        raise AppError("EDU-SCHEDULE-TEACHER-REQUIRED-001", "请选择讲师", 400)
    certificate_short_name = _normalize_text(payload.certificate_short_name or payload.course_name)
    if certificate_short_name is None:
        raise AppError("EDU-SCHEDULE-CERTIFICATE-SHORT-NAME-002", "请选择证书简称", 400)
    item = EducationSchedule(
        course_name=_schedule_course_name(certificate_short_name, site_name, payload.start_time),
        certificate_short_name=certificate_short_name,
        course_type=payload.course_type,
        teacher_id=teacher_id,
        teacher_name=teacher_name,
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


def update_schedule(db: Session, schedule_id: int, payload: EducationScheduleUpdateRequest, operator_id: int) -> EducationSchedule:
    """Update one education schedule."""
    item = _get_schedule_or_404(db, schedule_id)
    before = serialize_schedule(item)
    if item.status == "CONFIRMED" and item.start_time.date() < datetime.now().date():
        raise AppError("EDU-SCHEDULE-PAST-CONFIRMED-LOCKED-001", "过往已确认排课不可修改", 400)
    _validate_schedule_time(payload.start_time, payload.end_time)
    sign_windows = _normalize_schedule_sign_windows(payload)
    site_id, site_name = _resolve_site_snapshot(db, payload.site_id)
    teacher_id, teacher_name = _resolve_teacher_snapshot(db, payload.teacher_id, payload.teacher_name)
    if teacher_id is None and _normalize_text(teacher_name) is None:
        raise AppError("EDU-SCHEDULE-TEACHER-REQUIRED-002", "请选择讲师", 400)
    certificate_short_name = _normalize_text(payload.certificate_short_name or payload.course_name)
    if certificate_short_name is None:
        raise AppError("EDU-SCHEDULE-CERTIFICATE-SHORT-NAME-003", "请选择证书简称", 400)
    item.course_name = _schedule_course_name(certificate_short_name, site_name, payload.start_time)
    item.certificate_short_name = certificate_short_name
    item.course_type = payload.course_type
    item.teacher_id = teacher_id
    item.teacher_name = teacher_name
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
    lesson_count_map = _schedule_student_lesson_counts(db, student_ids, schedule.start_time)
    latest_practice_exam_map = _latest_practice_exam_map(db, student_ids)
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
            latest_practice_exam=latest_practice_exam_map.get(item.student_id),
        )
        row["academicTeacherName"] = user_map.get(order.teacher_id) if order and order.teacher_id else None
        print_rows.append(row)
    return {
        **serialize_teaching_plan(schedule, rows),
        "students": [serialize_schedule_student(item) for item in rows],
        "printStudents": print_rows,
    }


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
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_schedule", item.id, item.course_name)
    set_audit_content(f"删除排课【{item.course_name}】")
    set_audit_diff({"before": before})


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
