from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.operation_audit import audit_log, set_audit_content, set_audit_operator, set_audit_target
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.chrome_plugin import ChromePluginLoginRequest, FireSignupFillLogRequest
from app.services.auth import login
from app.services.chrome_plugin import (
    PLUGIN_PERMISSION_CODE,
    build_plugin_login_payload,
    build_plugin_user_payload,
    get_fire_login_credential,
    get_fire_register_credential,
    get_fire_signup_profile,
    list_pending_students,
    record_fire_register_fill_log,
    record_fire_signup_fill_log,
)

router = APIRouter(prefix="/chrome-plugin")


@router.post("/auth/login")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="LOGIN",
    action="edu:chrome_plugin:login",
    default_content="登录 Chrome 插件",
    is_sensitive=True,
    source="CHROME_PLUGIN",
)
def login_chrome_plugin_route(payload: ChromePluginLoginRequest, db: Session = Depends(db_dependency)):
    """Login from the Chrome plugin and return plugin permission state."""
    login_result = login(db, payload.username, payload.password)
    user = db.query(UnifiedUser).filter(UnifiedUser.id == login_result["user"]["id"]).first()
    if user is not None:
        set_audit_operator(user)
        set_audit_target("auth_user", user.id, user.real_name)
        set_audit_content(f"用户【{user.real_name}】登录 Chrome 插件")
        return success_response(build_plugin_login_payload(db, user), get_request_id())
    return success_response(login_result, get_request_id())


@router.get("/me")
def get_chrome_plugin_me_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return current Chrome plugin user and permission state."""
    return success_response(build_plugin_user_payload(db, current_user), get_request_id())


@router.get("/students/pending")
def list_pending_students_route(
    keyword: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None, max_length=32),
    exam_status: str | None = Query(default=None, alias="examStatus", max_length=32),
    course_id: int | None = Query(default=None, alias="courseId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission(PLUGIN_PERMISSION_CODE)),
):
    """List students that can be handled by the Chrome plugin."""
    items, total = list_pending_students(
        db,
        current_user,
        keyword=keyword,
        status=status,
        exam_status=exam_status,
        course_id=course_id,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/students/{student_id}/fire-login-credential")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="VIEW",
    action="edu:chrome_plugin:fire-login-credential",
    default_content="获取消防平台登录凭证",
    is_sensitive=True,
    source="CHROME_PLUGIN",
)
def get_fire_login_credential_route(
    student_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission(PLUGIN_PERMISSION_CODE)),
):
    """Return a short-lived fire platform login credential for one student."""
    return success_response(get_fire_login_credential(db, current_user, student_id), get_request_id())


@router.post("/students/{student_id}/fire-register-credential")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="VIEW",
    action="edu:chrome_plugin:fire-register-credential",
    default_content="获取消防平台注册资料",
    is_sensitive=True,
    source="CHROME_PLUGIN",
)
def get_fire_register_credential_route(
    student_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission(PLUGIN_PERMISSION_CODE)),
):
    """Return short-lived fire platform register fields for one student."""
    return success_response(get_fire_register_credential(db, current_user, student_id), get_request_id())


@router.get("/students/{student_id}/fire-signup-profile")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="VIEW",
    action="edu:chrome_plugin:fire-signup-profile",
    default_content="查看消防报名资料",
    is_sensitive=True,
    record_query=True,
    source="CHROME_PLUGIN",
)
def get_fire_signup_profile_route(
    student_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission(PLUGIN_PERMISSION_CODE)),
):
    """Return fire signup profile fields for one student."""
    return success_response(get_fire_signup_profile(db, current_user, student_id), get_request_id())


@router.post("/students/{student_id}/fire-signup-profile/fill-log")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="edu:chrome_plugin:fire-signup-fill",
    default_content="填写消防报名资料",
    is_sensitive=True,
    source="CHROME_PLUGIN",
)
def record_fire_signup_fill_log_route(
    student_id: int,
    payload: FireSignupFillLogRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission(PLUGIN_PERMISSION_CODE)),
):
    """Record one Chrome plugin fire signup autofill result."""
    return success_response(record_fire_signup_fill_log(db, current_user, student_id, payload), get_request_id())


@router.post("/students/{student_id}/fire-register/fill-log")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="edu:chrome_plugin:fire-register-fill",
    default_content="填写消防平台注册信息",
    is_sensitive=True,
    source="CHROME_PLUGIN",
)
def record_fire_register_fill_log_route(
    student_id: int,
    payload: FireSignupFillLogRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission(PLUGIN_PERMISSION_CODE)),
):
    """Record one Chrome plugin fire register autofill result."""
    return success_response(record_fire_register_fill_log(db, current_user, student_id, payload), get_request_id())
