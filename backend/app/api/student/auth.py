from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_student
from app.core.operation_audit import audit_log, set_audit_content, set_audit_target
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.business import Student
from app.schemas.student_portal import StudentLoginRequest, StudentRefreshTokenRequest, StudentSmsCodeRequest
from app.services.student_portal import get_student_login_choices, login_student, refresh_student_login, send_student_sms_code

router = APIRouter(prefix="/auth")


@router.post("/sms-code")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="SMS_CODE",
    action="student:auth:sms-code",
    default_content="学员获取登录验证码",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def send_sms_code_route(payload: StudentSmsCodeRequest, db: Session = Depends(db_dependency)):
    """Generate and return a student login code for first-version testing."""
    return success_response(send_student_sms_code(db, payload.phone), get_request_id())


@router.post("/login")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="LOGIN",
    action="student:auth:login",
    default_content="学员登录学员端",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def login_route(payload: StudentLoginRequest, db: Session = Depends(db_dependency)):
    """Login a student with phone and verification code."""
    return success_response(login_student(db, payload.phone, payload.code), get_request_id())


@router.get("/login-choices")
def login_choices_route(phone: str = Query(min_length=1, max_length=32), db: Session = Depends(db_dependency)):
    """Return login choices and matched archive previews for one student phone."""
    from app.services.student_portal import _find_student_by_phone

    student = _find_student_by_phone(db, phone)
    return success_response(get_student_login_choices(db, student), get_request_id())


@router.post("/refresh")
def refresh_token_route(payload: StudentRefreshTokenRequest, db: Session = Depends(db_dependency)):
    """Refresh a student token."""
    return success_response(refresh_student_login(db, payload.refresh_token), get_request_id())


@router.post("/logout")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="LOGOUT",
    action="student:auth:logout",
    default_content="学员退出学员端",
    source="WEB_STUDENT",
)
def logout_route(current_student: Student = Depends(get_current_student)):
    """Logout the current student on the client side."""
    set_audit_target("student", current_student.id, current_student.student_name)
    set_audit_content(f"学员【{current_student.student_name}】退出学员端")
    return success_response({"loggedOut": True}, get_request_id())

