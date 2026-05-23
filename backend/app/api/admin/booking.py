from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedDepartment, UnifiedPost, UnifiedUser
from app.schemas.booking import (
    EducationScheduleCreateRequest,
    EducationScheduleUpdateRequest,
    EducationSiteCreateRequest,
    EducationSiteUpdateRequest,
    EducationTeacherCreateRequest,
    EducationTeacherUpdateRequest,
)
from app.services.booking import (
    create_schedule,
    create_site,
    create_teacher,
    delete_schedule,
    delete_site,
    delete_teacher,
    get_schedule_stats,
    get_teacher_sites,
    get_teacher_stats,
    list_schedules,
    list_site_options,
    list_sites,
    list_teachers,
    serialize_schedule,
    serialize_site,
    serialize_teacher,
    update_schedule,
    update_site,
    update_teacher,
)

router = APIRouter()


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
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:site:menu")),
):
    """List education sites with backend pagination."""
    rows, total = list_sites(db, keyword=keyword, status=status, page=page, page_size=page_size)
    return success_response({"items": [serialize_site(item) for item in rows], "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/education/sites/options")
def list_site_options_route(
    keyword: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return active education site options."""
    return success_response(list_site_options(db, keyword=keyword), get_request_id())


@router.post("/education/sites")
@audit_log(module="settings", module_name="系统设置", operation_type="CREATE", action="settings:site:create", default_content="新增站点")
def create_site_route(
    payload: EducationSiteCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:site:create")),
):
    """Create one education site."""
    return success_response(serialize_site(create_site(db, payload, current_user.id)), get_request_id(), status_code=201)


@router.put("/education/sites/{site_id}")
@audit_log(module="settings", module_name="系统设置", operation_type="UPDATE", action="settings:site:update", default_content="修改站点")
def update_site_route(
    site_id: int,
    payload: EducationSiteUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:site:update")),
):
    """Update one education site."""
    return success_response(serialize_site(update_site(db, site_id, payload, current_user.id)), get_request_id())


@router.delete("/education/sites/{site_id}")
@audit_log(module="settings", module_name="系统设置", operation_type="DELETE", action="settings:site:delete", default_content="删除站点")
def delete_site_route(
    site_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:site:delete")),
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
    current_user: UnifiedUser = Depends(require_permission("education:schedule:menu")),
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
    current_user: UnifiedUser = Depends(require_permission("education:teacher:menu")),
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
    current_user: UnifiedUser = Depends(require_permission("education:schedule:menu")),
):
    """Return education schedule stats."""
    return success_response(get_schedule_stats(db), get_request_id())


@router.get("/education/teachers/stats")
def get_teacher_stats_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:teacher:menu")),
):
    """Return education teacher stats."""
    return success_response(get_teacher_stats(db), get_request_id())


@router.get("/education/teachers/system-users")
def list_teacher_system_users_route(
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:teacher:menu")),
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


@router.post("/education/schedules")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:schedule:create", default_content="新增排课")
def create_schedule_route(
    payload: EducationScheduleCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:schedule:create")),
):
    """Create one education schedule."""
    return success_response(serialize_schedule(create_schedule(db, payload, current_user.id)), get_request_id(), status_code=201)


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
