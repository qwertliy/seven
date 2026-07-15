from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import (
    CLASS_ASSIGNMENT_VIEW_PERMISSIONS,
    class_assignment_accessible_scopes,
    db_dependency,
    get_current_user,
    require_any_permission,
    require_class_assignment_view,
    require_permission,
)
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedDepartment, UnifiedPost, UnifiedUser
from app.schemas.booking import (
    EducationAutoScheduleGenerateRequest,
    EducationAutoScheduleRuleCreateRequest,
    EducationAutoScheduleRuleUpdateRequest,
    EducationBookingBatchConfirmRequest,
    EducationBookingCreateRequest,
    EducationBookingHandleRequest,
    EducationClassAssignmentBatchAssignRequest,
    EducationClassAssignmentBatchConfirmRequest,
    EducationClassAssignmentBatchRetryRequest,
    EducationClassAssignmentBackfillRequest,
    EducationClassCreateRequest,
    EducationClassPullStudentsRequest,
    EducationClassStudentImportConfirmRequest,
    EducationClassStudentImportRequest,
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
)
from app.services.booking import (
    batch_confirm_booking_records,
    confirm_schedules,
    cancel_booking_record,
    backfill_unassigned_effective_orders,
    batch_assign_class_assignment_records,
    batch_confirm_class_assignment_records,
    build_class_student_import_template_workbook,
    confirm_class_student_import,
    create_booking_record,
    create_auto_schedule_rule,
    create_class,
    create_class_rule,
    create_schedule,
    create_site,
    create_teacher,
    delete_auto_schedule_rule,
    delete_class_rule,
    delete_schedule,
    delete_site,
    delete_teacher,
    export_class_students_workbook,
    generate_auto_schedule_plan,
    get_auto_schedule_rule_detail,
    get_booking_record_detail,
    get_booking_record_stats,
    get_class_detail,
    get_class_rule_detail,
    get_schedule_stats,
    get_teacher_sites,
    get_teacher_stats,
    get_teaching_plan_detail,
    import_teaching_plan_students,
    batch_retry_class_assignment_records,
    class_assignment_student_id_card_map,
    get_class_assignment_stats,
    list_teaching_plan_operation_logs,
    list_class_assignment_records,
    list_class_eligible_students,
    list_class_operation_logs,
    list_class_rules,
    list_classes,
    list_checkin_records,
    list_auto_schedule_rules,
    list_booking_records,
    list_booking_schedule_options,
    list_booking_student_options,
    get_head_teacher_wechat_qr_code_map,
    list_class_head_teacher_options,
    list_schedules,
    list_site_options,
    list_sites,
    list_teachers,
    list_teaching_plan_eligible_students,
    list_teaching_plans,
    pull_teaching_plan_students,
    pull_class_students,
    preview_class_student_import,
    remove_class_student,
    remove_teaching_plan_student,
    transfer_class_student,
    reset_auto_generated_pending_schedules,
    retry_class_assignment_record,
    reject_booking_record,
    serialize_auto_schedule_rule,
    serialize_class_assignment_record,
    serialize_class,
    serialize_class_rule,
    serialize_schedule,
    serialize_site,
    serialize_teacher,
    save_teaching_plan_paper_sheet,
    send_booking_reschedule_notice,
    confirm_booking_record,
    update_teaching_plan_student_attendance,
    update_auto_schedule_rule,
    update_class,
    update_class_rule,
    update_schedule,
    update_site,
    update_teacher,
)

router = APIRouter()


def _xlsx_response(content: bytes, filename: str) -> Response:
    """Build a downloadable xlsx response."""
    encoded_filename = quote(filename)
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
    )


def _serialize_teacher_user_option(
    user: UnifiedUser,
    department_map: dict[int, str],
    post_map: dict[int, str],
) -> dict:
    """Serialize one system user option for teacher matching."""
    return {
        "id": user.id,
        "realName": user.real_name,
        "username": user.username,
        "avatar": user.avatar,
        "phone": user.phone,
        "email": user.email,
        "departmentId": user.department_id,
        "departmentName": department_map.get(user.department_id or -1),
        "postId": user.post_id,
        "postName": post_map.get(user.post_id or -1),
        "status": user.status,
    }


@router.get("/education/sites")
def list_sites_route(
    company_id: int | None = Query(default=None, alias="companyId"),
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("auth:site", "settings:site:view")),
):
    """List education sites with backend pagination."""
    rows, total = list_sites(db, company_id=company_id, keyword=keyword, status=status, page=page, page_size=page_size)
    return success_response({"items": [serialize_site(item) for item in rows], "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/education/sites/options")
def list_site_options_route(
    company_id: int | None = Query(default=None, alias="companyId"),
    keyword: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return active education site options."""
    return success_response(list_site_options(db, company_id=company_id, keyword=keyword), get_request_id())


@router.post("/education/sites")
@audit_log(module="auth", module_name="组织管理", operation_type="CREATE", action="auth:site:create", default_content="新增站点")
def create_site_route(
    payload: EducationSiteCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("auth:site:create", "settings:site:create")),
):
    """Create one education site."""
    return success_response(serialize_site(create_site(db, payload, current_user.id)), get_request_id(), status_code=201)


@router.put("/education/sites/{site_id}")
@audit_log(module="auth", module_name="组织管理", operation_type="UPDATE", action="auth:site:update", default_content="修改站点")
def update_site_route(
    site_id: int,
    payload: EducationSiteUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("auth:site:update", "settings:site:update")),
):
    """Update one education site."""
    return success_response(serialize_site(update_site(db, site_id, payload, current_user.id)), get_request_id())


@router.delete("/education/sites/{site_id}")
@audit_log(module="auth", module_name="组织管理", operation_type="DELETE", action="auth:site:delete", default_content="删除站点")
def delete_site_route(
    site_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("auth:site:delete", "settings:site:delete")),
):
    """Delete one education site."""
    delete_site(db, site_id, current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/education/schedules")
def list_schedules_route(
    keyword: str | None = Query(default=None),
    course_type: str | None = Query(default=None, alias="courseType"),
    teacher_name: str | None = Query(default=None, alias="teacherName"),
    site_id: int | None = Query(default=None, alias="siteId"),
    status: str | None = Query(default=None),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:schedule:view")),
):
    """List education schedules with backend pagination."""
    rows, total = list_schedules(
        db,
        keyword=keyword,
        course_type=course_type,
        teacher_name=teacher_name,
        site_id=site_id,
        status=status,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": [serialize_schedule(item) for item in rows], "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/education/teachers")
def list_teachers_route(
    keyword: str | None = Query(default=None),
    teacher_type: str | None = Query(default=None, alias="teacherType"),
    subject: str | None = Query(default=None),
    site_id: int | None = Query(default=None, alias="siteId"),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:teacher:view")),
):
    """List education teachers with backend pagination."""
    rows, total, site_map = list_teachers(
        db,
        keyword=keyword,
        teacher_type=teacher_type,
        subject=subject,
        site_id=site_id,
        status=status,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": [serialize_teacher(item, site_map.get(item.id, [])) for item in rows], "page": page, "pageSize": page_size, "total": total},
        get_request_id(),
    )


@router.get("/education/schedules/stats")
def get_schedule_stats_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:schedule:view")),
):
    """Return education schedule stats."""
    return success_response(get_schedule_stats(db), get_request_id())


@router.get("/education/teaching-plans")
def list_teaching_plans_route(
    keyword: str | None = Query(default=None),
    course_type: str | None = Query(default=None, alias="courseType"),
    teacher_name: str | None = Query(default=None, alias="teacherName"),
    site_id: int | None = Query(default=None, alias="siteId"),
    status: str | None = Query(default=None),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    plan_category: str | None = Query(default=None, alias="planCategory"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:teaching-plan:view", "education:teaching-service-plan:view")
    ),
):
    """List teaching plans with schedule and attendance counters."""
    rows, total = list_teaching_plans(
        db,
        keyword=keyword,
        course_type=course_type,
        teacher_name=teacher_name,
        site_id=site_id,
        status=status,
        start_date=start_date,
        end_date=end_date,
        plan_category=plan_category,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": rows, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/education/teaching-plans/{schedule_id}")
def get_teaching_plan_detail_route(
    schedule_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:teaching-plan:view", "education:teaching-service-plan:view")
    ),
):
    """Return one teaching plan detail."""
    return success_response(get_teaching_plan_detail(db, schedule_id), get_request_id())


@router.get("/education/teaching-plans/{schedule_id}/operation-logs")
def list_teaching_plan_operation_logs_route(
    schedule_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:teaching-plan:view", "education:teaching-service-plan:view")
    ),
):
    """Return operation logs for one teaching plan course and all pulled students."""
    rows, total = list_teaching_plan_operation_logs(db, schedule_id, page=page, page_size=page_size)
    return success_response({"items": rows, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/education/checkins")
def list_checkin_records_route(
    keyword: str | None = Query(default=None),
    course_type: str | None = Query(default=None, alias="courseType"),
    teacher_name: str | None = Query(default=None, alias="teacherName"),
    site_id: int | None = Query(default=None, alias="siteId"),
    sign_source: str | None = Query(default=None, alias="signSource"),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:checkin:view", "education:teaching-service-checkin:view")
    ),
):
    """List teaching plan check-in records with backend pagination."""
    rows, total, stats = list_checkin_records(
        db,
        keyword=keyword,
        course_type=course_type,
        teacher_name=teacher_name,
        site_id=site_id,
        sign_source=sign_source,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": rows, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/education/bookings")
def list_booking_records_route(
    keyword: str | None = Query(default=None),
    course_type: str | None = Query(default=None, alias="courseType"),
    teacher_name: str | None = Query(default=None, alias="teacherName"),
    site_id: int | None = Query(default=None, alias="siteId"),
    status: str | None = Query(default=None),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    submitted_start_date: str | None = Query(default=None, alias="submittedStartDate"),
    submitted_end_date: str | None = Query(default=None, alias="submittedEndDate"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:view")),
):
    """List education booking records with backend pagination."""
    rows, total, stats = list_booking_records(
        db,
        keyword=keyword,
        course_type=course_type,
        teacher_name=teacher_name,
        site_id=site_id,
        status=status,
        start_date=start_date,
        end_date=end_date,
        submitted_start_date=submitted_start_date,
        submitted_end_date=submitted_end_date,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": rows, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/education/bookings/stats")
def get_booking_record_stats_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:view")),
):
    """Return education booking record stats."""
    return success_response(get_booking_record_stats(db), get_request_id())


@router.get("/education/bookings/student-options")
def list_booking_student_options_route(
    keyword: str | None = Query(default=None),
    page_size: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:create")),
):
    """Return student options for manual booking."""
    return success_response(list_booking_student_options(db, keyword=keyword, page_size=page_size), get_request_id())


@router.get("/education/bookings/schedule-options")
def list_booking_schedule_options_route(
    keyword: str | None = Query(default=None),
    course_name: str | None = Query(default=None, alias="courseName"),
    course_type: str | None = Query(default=None, alias="courseType"),
    site_id: int | None = Query(default=None, alias="siteId"),
    page_size: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:create")),
):
    """Return schedule options for manual booking."""
    return success_response(
        list_booking_schedule_options(db, keyword=keyword, course_name=course_name, course_type=course_type, site_id=site_id, page_size=page_size),
        get_request_id(),
    )


@router.get("/education/bookings/{booking_id}")
def get_booking_record_detail_route(
    booking_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:view")),
):
    """Return one education booking record detail."""
    return success_response(get_booking_record_detail(db, booking_id), get_request_id())


@router.post("/education/bookings")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:booking-record:create", default_content="学员预约")
def create_booking_record_route(
    payload: EducationBookingCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:create")),
):
    """Create one manual student booking record."""
    return success_response(create_booking_record(db, payload, current_user.id), get_request_id(), status_code=201)


@router.post("/education/bookings/batch-confirm")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:booking-record:confirm", default_content="批量确认预约")
def batch_confirm_booking_records_route(
    payload: EducationBookingBatchConfirmRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:confirm")),
):
    """Confirm multiple education booking records."""
    return success_response(batch_confirm_booking_records(db, payload, current_user.id), get_request_id())


@router.post("/education/bookings/{booking_id}/confirm")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:booking-record:confirm", default_content="确认预约")
def confirm_booking_record_route(
    booking_id: int,
    payload: EducationBookingHandleRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:confirm")),
):
    """Confirm one education booking record."""
    return success_response(confirm_booking_record(db, booking_id, payload, current_user.id), get_request_id())


@router.post("/education/bookings/{booking_id}/cancel")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:booking-record:cancel", default_content="取消预约")
def cancel_booking_record_route(
    booking_id: int,
    payload: EducationBookingHandleRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:cancel")),
):
    """Cancel one education booking record."""
    return success_response(cancel_booking_record(db, booking_id, payload, current_user.id), get_request_id())


@router.post("/education/bookings/{booking_id}/reject")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:booking-record:confirm", default_content="拒绝预约")
def reject_booking_record_route(
    booking_id: int,
    payload: EducationBookingHandleRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:confirm")),
):
    """Reject one pending education booking record."""
    return success_response(reject_booking_record(db, booking_id, payload, current_user.id), get_request_id())


@router.post("/education/bookings/{booking_id}/reschedule-notice")
@audit_log(module="education", module_name="教务管理", operation_type="NOTICE", action="education:booking-record:reschedule-notice", default_content="发送预约改约通知")
def send_booking_reschedule_notice_route(
    booking_id: int,
    payload: EducationBookingHandleRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:booking-record:reschedule-notice")),
):
    """Record one education booking reschedule notice."""
    return success_response(send_booking_reschedule_notice(db, booking_id, payload, current_user.id), get_request_id())


@router.get("/education/teaching-plans/{schedule_id}/print-preview")
@audit_log(module="education", module_name="教务管理", operation_type="PRINT", action="education:teaching-plan:print", default_content="打印预览学员签到表")
def get_teaching_plan_print_preview_route(
    schedule_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:teaching-plan:print", "education:teaching-service-plan:print")
    ),
):
    """Return one teaching plan print preview payload and record print preview audit log."""
    return success_response(get_teaching_plan_detail(db, schedule_id), get_request_id())


@router.get("/education/teachers/stats")
def get_teacher_stats_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:teacher:view")),
):
    """Return education teacher stats."""
    return success_response(get_teacher_stats(db), get_request_id())


@router.get("/education/teachers/system-users")
def list_teacher_system_users_route(
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:teacher:view")),
):
    """List active system users for teacher matching."""
    query = db.query(UnifiedUser).filter(UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
    if keyword and keyword.strip():
        like = f"%{keyword.strip()}%"
        query = query.filter(
            UnifiedUser.real_name.ilike(like)
            | UnifiedUser.username.ilike(like)
            | UnifiedUser.phone.ilike(like)
            | UnifiedUser.email.ilike(like)
        )
    total = query.count()
    users = query.order_by(UnifiedUser.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    department_map = {
        item.id: item.name
        for item in db.query(UnifiedDepartment.id, UnifiedDepartment.name).filter(UnifiedDepartment.is_deleted.is_(False)).all()
    }
    post_map = {
        item.id: item.name
        for item in db.query(UnifiedPost.id, UnifiedPost.name).filter(UnifiedPost.is_deleted.is_(False)).all()
    }
    return success_response(
        {
            "items": [_serialize_teacher_user_option(user, department_map, post_map) for user in users],
            "page": page,
            "pageSize": page_size,
            "total": total,
        },
        get_request_id(),
    )


@router.get("/education/classes/head-teachers/options")
def list_class_head_teacher_options_route(
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:view")),
):
    """List active system users for education class head teacher selectors."""
    users, total = list_class_head_teacher_options(db, keyword=keyword, page=page, page_size=page_size)
    department_map = {
        item.id: item.name
        for item in db.query(UnifiedDepartment.id, UnifiedDepartment.name).filter(UnifiedDepartment.is_deleted.is_(False)).all()
    }
    post_map = {
        item.id: item.name
        for item in db.query(UnifiedPost.id, UnifiedPost.name).filter(UnifiedPost.is_deleted.is_(False)).all()
    }
    return success_response(
        {
            "items": [_serialize_teacher_user_option(user, department_map, post_map) for user in users],
            "page": page,
            "pageSize": page_size,
            "total": total,
        },
        get_request_id(),
    )


@router.get("/education/auto-schedule-rules")
def list_auto_schedule_rules_route(
    keyword: str | None = Query(default=None),
    site_id: int | None = Query(default=None, alias="siteId"),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:auto-schedule:view")),
):
    """List auto schedule rules with backend pagination."""
    rows, total, site_map, teacher_map, exclude_date_map = list_auto_schedule_rules(
        db,
        keyword=keyword,
        site_id=site_id,
        status=status,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {
            "items": [
                serialize_auto_schedule_rule(
                    item,
                    site_map.get(item.id, []),
                    teacher_map.get(item.id, []),
                    exclude_date_map.get(item.id, []),
                )
                for item in rows
            ],
            "page": page,
            "pageSize": page_size,
            "total": total,
        },
        get_request_id(),
    )


@router.get("/education/auto-schedule-rules/{rule_id}")
def get_auto_schedule_rule_route(
    rule_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:auto-schedule:view")),
):
    """Return one auto schedule rule detail."""
    return success_response(get_auto_schedule_rule_detail(db, rule_id), get_request_id())


@router.get("/education/classes")
def list_classes_route(
    keyword: str | None = Query(default=None),
    head_teacher_id: int | None = Query(default=None, alias="headTeacherId"),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:view")),
):
    """List education classes with backend pagination."""
    rows, total = list_classes(
        db,
        keyword=keyword,
        head_teacher_id=head_teacher_id,
        status=status,
        current_user=current_user,
        page=page,
        page_size=page_size,
    )
    qr_code_map = get_head_teacher_wechat_qr_code_map(db, [item.head_teacher_id for item in rows])
    return success_response({"items": [serialize_class(item, qr_code_map.get(item.head_teacher_id)) for item in rows], "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/education/classes/students/import-template")
@audit_log(module="education", module_name="教务管理", operation_type="EXPORT", action="education:class:student:import", default_content="下载班级学员导入模板")
def download_class_student_import_template_route(
    current_user: UnifiedUser = Depends(require_permission("education:class:student:import")),
):
    """Download the class student import template."""
    return _xlsx_response(build_class_student_import_template_workbook(), "班级学员导入模板.xlsx")


@router.get("/education/classes/{class_id}")
def get_class_detail_route(
    class_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:view")),
):
    """Return one education class detail."""
    return success_response(get_class_detail(db, class_id, current_user), get_request_id())


@router.get("/education/classes/{class_id}/students/export")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="EXPORT",
    action="education:class:student:export",
    default_content="导出班级学员",
    is_sensitive=True,
)
def export_class_students_route(
    class_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:student:export")),
):
    """Export all students in one education class."""
    return _xlsx_response(export_class_students_workbook(db, class_id, current_user), "班级学员信息.xlsx")


@router.get("/education/classes/{class_id}/eligible-students")
def list_class_eligible_students_route(
    class_id: int,
    keyword: str | None = Query(default=None),
    product_id: int | None = Query(default=None, alias="productId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:student:add")),
):
    """List enrolled students eligible to be pulled into one class."""
    rows, total = list_class_eligible_students(
        db,
        class_id,
        keyword=keyword,
        product_id=product_id,
        current_user=current_user,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": rows, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/education/classes/{class_id}/operation-logs")
def list_class_operation_logs_route(
    class_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:view")),
):
    """Return operation logs for one education class."""
    rows, total = list_class_operation_logs(db, class_id, current_user, page=page, page_size=page_size)
    return success_response({"items": rows, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/education/class-rules")
def list_class_rules_route(
    keyword: str | None = Query(default=None),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class-rule:view")),
):
    """List education class assignment rules."""
    rows, total, product_map, teacher_map = list_class_rules(db, keyword=keyword, certificate_id=certificate_id, status=status, page=page, page_size=page_size)
    return success_response(
        {
            "items": [serialize_class_rule(item, product_map.get(item.id, []), teacher_map.get(item.id, [])) for item in rows],
            "page": page,
            "pageSize": page_size,
            "total": total,
        },
        get_request_id(),
    )


@router.get("/education/class-rules/{rule_id}")
def get_class_rule_detail_route(
    rule_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class-rule:view")),
):
    """Return one education class assignment rule detail."""
    return success_response(get_class_rule_detail(db, rule_id), get_request_id())


@router.get("/education/class-assignments")
def list_class_assignment_records_route(
    keyword: str | None = Query(default=None),
    product_name: str | None = Query(default=None, alias="productName"),
    product_id: int | None = Query(default=None, alias="productId"),
    rule_id: int | None = Query(default=None, alias="ruleId"),
    head_teacher_id: int | None = Query(default=None, alias="headTeacherId"),
    assigned_at_start: str | None = Query(default=None, alias="assignedAtStart"),
    assigned_at_end: str | None = Query(default=None, alias="assignedAtEnd"),
    status: str | None = Query(default=None),
    assignment_scope: str | None = Query(default=None, alias="assignmentScope"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List automatic education class assignment records."""
    require_class_assignment_view(db, current_user, assignment_scope)
    rows, total = list_class_assignment_records(
        db,
        keyword=keyword,
        product_name=product_name,
        product_id=product_id,
        rule_id=rule_id,
        head_teacher_id=head_teacher_id,
        assigned_at_start=assigned_at_start,
        assigned_at_end=assigned_at_end,
        status=status,
        assignment_scope=assignment_scope,
        current_user=current_user,
        page=page,
        page_size=page_size,
    )
    student_id_card_map = class_assignment_student_id_card_map(db, rows)
    return success_response(
        {
            "items": [serialize_class_assignment_record(item, student_id_card_map) for item in rows],
            "page": page,
            "pageSize": page_size,
            "total": total,
        },
        get_request_id(),
    )


@router.get("/education/class-assignments/stats")
def get_class_assignment_stats_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission(*CLASS_ASSIGNMENT_VIEW_PERMISSIONS.values())),
):
    """Return automatic education class assignment stats."""
    return success_response(
        get_class_assignment_stats(
            db,
            accessible_scopes=class_assignment_accessible_scopes(db, current_user),
            current_user=current_user,
        ),
        get_request_id(),
    )


@router.post("/education/schedules")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:schedule:create", default_content="新增排课")
def create_schedule_route(
    payload: EducationScheduleCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:schedule:create")),
):
    """Create one education schedule."""
    return success_response(serialize_schedule(create_schedule(db, payload, current_user.id)), get_request_id(), status_code=201)


@router.post("/education/auto-schedule-rules")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:auto-schedule:create", default_content="新增自动排课规则")
def create_auto_schedule_rule_route(
    payload: EducationAutoScheduleRuleCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:auto-schedule:create")),
):
    """Create one auto schedule rule."""
    return success_response(
        get_auto_schedule_rule_detail(db, create_auto_schedule_rule(db, payload, current_user.id).id),
        get_request_id(),
        status_code=201,
    )


@router.post("/education/classes")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:class:create", default_content="新增班级")
def create_class_route(
    payload: EducationClassCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:create")),
):
    """Create one education class."""
    return success_response(serialize_class(create_class(db, payload, current_user.id)), get_request_id(), status_code=201)


@router.post("/education/classes/{class_id}/students")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:class:student:add", default_content="拉取班级学员")
def pull_class_students_route(
    class_id: int,
    payload: EducationClassPullStudentsRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:student:add")),
):
    """Pull enrolled students into one education class."""
    return success_response(pull_class_students(db, class_id, payload, current_user.id), get_request_id())


@router.post("/education/classes/{class_id}/students/import-preview")
@audit_log(module="education", module_name="教务管理", operation_type="IMPORT", action="education:class:student:import", default_content="预览班级学员导入", is_sensitive=True)
def preview_class_student_import_route(
    class_id: int,
    payload: EducationClassStudentImportRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:student:import")),
):
    """Preview class student Excel import matching and eligibility."""
    return success_response(preview_class_student_import(db, class_id, payload.rows), get_request_id())


@router.post("/education/classes/{class_id}/students/import-confirm")
@audit_log(module="education", module_name="教务管理", operation_type="IMPORT", action="education:class:student:import", default_content="确认导入班级学员", is_sensitive=True)
def confirm_class_student_import_route(
    class_id: int,
    payload: EducationClassStudentImportConfirmRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:student:import")),
):
    """Confirm class student Excel import after preview."""
    return success_response(confirm_class_student_import(db, class_id, payload, current_user.id), get_request_id())


@router.post("/education/class-rules")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:class-rule:create", default_content="新增分班规则")
def create_class_rule_route(
    payload: EducationClassRuleCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class-rule:create")),
):
    """Create one education class assignment rule."""
    return success_response(get_class_rule_detail(db, create_class_rule(db, payload, current_user.id).id), get_request_id(), status_code=201)


@router.post("/education/class-assignments/{record_id}/retry")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:class-assignment:retry", default_content="重试自动分班")
def retry_class_assignment_record_route(
    record_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class-assignment:retry")),
):
    """Retry one failed automatic class assignment record."""
    return success_response(serialize_class_assignment_record(retry_class_assignment_record(db, record_id, current_user)), get_request_id())


@router.post("/education/class-assignments/batch-retry")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:class-assignment:retry", default_content="批量重试自动分班")
def batch_retry_class_assignment_records_route(
    payload: EducationClassAssignmentBatchRetryRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class-assignment:retry")),
):
    """Retry multiple failed automatic class assignment records."""
    return success_response(batch_retry_class_assignment_records(db, payload, current_user), get_request_id())


@router.post("/education/class-assignments/batch-assign")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:class-assignment:batch-assign", default_content="班主任分配自动分班")
def batch_assign_class_assignment_records_route(
    payload: EducationClassAssignmentBatchAssignRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class-assignment:batch-assign")),
):
    """Assign multiple automatic class assignment records to one class."""
    return success_response(batch_assign_class_assignment_records(db, payload, current_user), get_request_id())


@router.post("/education/class-assignments/batch-confirm")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:class-assignment:batch-confirm", default_content="确认接收分班")
def batch_confirm_class_assignment_records_route(
    payload: EducationClassAssignmentBatchConfirmRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class-assignment:batch-confirm")),
):
    """Confirm multiple pending class assignment records into the assigned state."""
    return success_response(batch_confirm_class_assignment_records(db, payload, current_user), get_request_id())


@router.post("/education/class-assignments/backfill")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:class-assignment:backfill", default_content="补偿未分班订单")
def backfill_class_assignment_records_route(
    payload: EducationClassAssignmentBackfillRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class-assignment:backfill")),
):
    """Backfill paid effective C-end orders that have not joined a class."""
    return success_response(backfill_unassigned_effective_orders(db, payload, current_user), get_request_id())


@router.post("/education/teachers")
@audit_log(module="education", module_name="课程管理", operation_type="CREATE", action="education:teacher:create", default_content="新增讲师")
def create_teacher_route(
    payload: EducationTeacherCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:teacher:create")),
):
    """Create one education teacher."""
    item = create_teacher(db, payload, current_user.id)
    return success_response(serialize_teacher(item, get_teacher_sites(db, item.id)), get_request_id(), status_code=201)


@router.post("/education/auto-schedule-rules/generate")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:auto-schedule:generate", default_content="生成自动排课计划")
def generate_auto_schedule_plan_route(
    payload: EducationAutoScheduleGenerateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:auto-schedule:generate")),
):
    """Generate pending schedules from an auto schedule rule."""
    return success_response(generate_auto_schedule_plan(db, payload, current_user.id), get_request_id(), status_code=201)


@router.post("/education/schedules/confirm")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:auto-schedule:confirm", default_content="确认排班")
def confirm_schedules_route(
    payload: EducationScheduleConfirmRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:auto-schedule:confirm")),
):
    """Confirm pending schedules as formal schedules."""
    return success_response(confirm_schedules(db, payload, current_user.id), get_request_id())


@router.post("/education/schedules/reset-auto-pending")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:auto-schedule:reset", default_content="重置待确认排课")
def reset_auto_generated_pending_schedules_route(
    payload: EducationScheduleResetPendingRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:auto-schedule:reset")),
):
    """Clear auto-generated pending schedules."""
    return success_response(reset_auto_generated_pending_schedules(db, payload, current_user.id), get_request_id())


@router.get("/education/teaching-plans/{schedule_id}/eligible-students")
def list_teaching_plan_eligible_students_route(
    schedule_id: int,
    keyword: str | None = Query(default=None, max_length=100),
    student_status: str | None = Query(default=None, alias="studentStatus", max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:teaching-plan:pull-students", "education:teaching-service-plan:pull-students")
    ),
):
    """List students eligible for pulling into one teaching plan."""
    items, total = list_teaching_plan_eligible_students(
        db,
        schedule_id,
        current_user,
        keyword=keyword,
        student_status=student_status,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/education/teaching-plans/{schedule_id}/students")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:teaching-plan:pull-students", default_content="拉取上课学员")
def pull_teaching_plan_students_route(
    schedule_id: int,
    payload: EducationTeachingPlanPullStudentsRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:teaching-plan:pull-students", "education:teaching-service-plan:pull-students")
    ),
):
    """Pull students into one teaching plan."""
    return success_response(pull_teaching_plan_students(db, schedule_id, payload, current_user.id), get_request_id())


@router.post("/education/teaching-plans/{schedule_id}/students/import")
@audit_log(module="education", module_name="教务管理", operation_type="IMPORT", action="education:teaching-plan:import-students", default_content="导入上课学员")
def import_teaching_plan_students_route(
    schedule_id: int,
    payload: EducationTeachingPlanImportStudentsRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:teaching-plan:import-students", "education:teaching-service-plan:import-students")
    ),
):
    """Import students into one teaching plan from parsed Excel rows."""
    return success_response(import_teaching_plan_students(db, schedule_id, payload, current_user.id), get_request_id())


@router.delete("/education/teaching-plans/{schedule_id}/students/{schedule_student_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:teaching-plan:delete-student", default_content="移除上课学员")
def remove_teaching_plan_student_route(
    schedule_id: int,
    schedule_student_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:teaching-plan:delete-student", "education:teaching-service-plan:delete-student")
    ),
):
    """Remove one pulled student from a teaching plan."""
    return success_response(remove_teaching_plan_student(db, schedule_id, schedule_student_id, current_user.id), get_request_id())


@router.put("/education/teaching-plans/{schedule_id}/students/{schedule_student_id}/attendance")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:teaching-plan:attendance", default_content="登记出勤")
def update_teaching_plan_student_attendance_route(
    schedule_id: int,
    schedule_student_id: int,
    payload: EducationTeachingPlanAttendanceRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:teaching-plan:attendance", "education:teaching-service-plan:attendance")
    ),
):
    """Update one teaching plan student's attendance."""
    return success_response(update_teaching_plan_student_attendance(db, schedule_id, schedule_student_id, payload, current_user.id), get_request_id())


@router.put("/education/teaching-plans/{schedule_id}/paper-sign-sheet")
@audit_log(module="education", module_name="教务管理", operation_type="UPLOAD", action="education:teaching-plan:upload-sheet", default_content="上传纸质签到表")
def save_teaching_plan_paper_sheet_route(
    schedule_id: int,
    payload: EducationTeachingPlanPaperSheetRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission("education:teaching-plan:upload-sheet", "education:teaching-service-plan:upload-sheet")
    ),
):
    """Save paper sign sheet attachments."""
    return success_response(save_teaching_plan_paper_sheet(db, schedule_id, payload, current_user.id), get_request_id())


@router.put("/education/schedules/{schedule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:schedule:update", default_content="修改排课")
def update_schedule_route(
    schedule_id: int,
    payload: EducationScheduleUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:schedule:update")),
):
    """Update one education schedule."""
    return success_response(serialize_schedule(update_schedule(db, schedule_id, payload, current_user.id)), get_request_id())


@router.put("/education/auto-schedule-rules/{rule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:auto-schedule:update", default_content="修改自动排课规则")
def update_auto_schedule_rule_route(
    rule_id: int,
    payload: EducationAutoScheduleRuleUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:auto-schedule:update")),
):
    """Update one auto schedule rule."""
    return success_response(
        get_auto_schedule_rule_detail(db, update_auto_schedule_rule(db, rule_id, payload, current_user.id).id),
        get_request_id(),
    )


@router.put("/education/classes/{class_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:class:update", default_content="修改班级")
def update_class_route(
    class_id: int,
    payload: EducationClassUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:update")),
):
    """Update one education class."""
    return success_response(serialize_class(update_class(db, class_id, payload, current_user.id)), get_request_id())


@router.put("/education/class-rules/{rule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:class-rule:update", default_content="修改分班规则")
def update_class_rule_route(
    rule_id: int,
    payload: EducationClassRuleUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class-rule:update")),
):
    """Update one education class assignment rule."""
    return success_response(get_class_rule_detail(db, update_class_rule(db, rule_id, payload, current_user.id).id), get_request_id())


@router.put("/education/teachers/{teacher_id}")
@audit_log(module="education", module_name="课程管理", operation_type="UPDATE", action="education:teacher:update", default_content="修改讲师")
def update_teacher_route(
    teacher_id: int,
    payload: EducationTeacherUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:teacher:update")),
):
    """Update one education teacher."""
    item = update_teacher(db, teacher_id, payload, current_user.id)
    return success_response(serialize_teacher(item, get_teacher_sites(db, item.id)), get_request_id())


@router.delete("/education/schedules/{schedule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:schedule:delete", default_content="删除排课")
def delete_schedule_route(
    schedule_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:schedule:delete")),
):
    """Delete one education schedule."""
    delete_schedule(db, schedule_id, current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.delete("/education/auto-schedule-rules/{rule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:auto-schedule:delete", default_content="删除自动排课规则")
def delete_auto_schedule_rule_route(
    rule_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:auto-schedule:delete")),
):
    """Delete one auto schedule rule."""
    delete_auto_schedule_rule(db, rule_id, current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.delete("/education/classes/{class_id}/students/{class_student_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:class:student:remove", default_content="移除班级学员")
def remove_class_student_route(
    class_id: int,
    class_student_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:student:remove")),
):
    """Remove one student from an education class."""
    return success_response(remove_class_student(db, class_id, class_student_id, current_user.id), get_request_id())


@router.post("/education/classes/{class_id}/students/{class_student_id}/transfer")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:class:student:transfer", default_content="转出班级学员")
def transfer_class_student_route(
    class_id: int,
    class_student_id: int,
    payload: EducationClassTransferStudentRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class:student:transfer")),
):
    """Transfer one student from one education class to another."""
    return success_response(transfer_class_student(db, class_id, class_student_id, payload, current_user.id), get_request_id())


@router.delete("/education/class-rules/{rule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:class-rule:delete", default_content="删除分班规则")
def delete_class_rule_route(
    rule_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:class-rule:delete")),
):
    """Delete one education class assignment rule."""
    delete_class_rule(db, rule_id, current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.delete("/education/teachers/{teacher_id}")
@audit_log(module="education", module_name="课程管理", operation_type="DELETE", action="education:teacher:delete", default_content="删除讲师")
def delete_teacher_route(
    teacher_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:teacher:delete")),
):
    """Delete one education teacher."""
    delete_teacher(db, teacher_id, current_user.id)
    return success_response({"deleted": True}, get_request_id())
