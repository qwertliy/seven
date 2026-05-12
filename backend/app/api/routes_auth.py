from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user
from app.core.operation_audit import audit_log, set_audit_content, set_audit_operator, set_audit_target
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.auth import LoginRequest, RefreshTokenRequest
from app.services.auth import build_login_payload, login, refresh_login

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post("/login")
@audit_log(module="auth", module_name="系统管理", operation_type="LOGIN", action="auth:login", default_content="用户登录系统", is_sensitive=True)
def login_route(payload: LoginRequest, db: Session = Depends(db_dependency)):
    result = login(db, payload.username, payload.password)
    user = db.query(UnifiedUser).filter(UnifiedUser.id == result["user"]["id"]).first()
    set_audit_operator(user)
    set_audit_target("auth_user", result["user"]["id"], result["user"]["realName"])
    set_audit_content(f"用户【{result['user']['realName']}】登录系统")
    return success_response(result, get_request_id())


@router.post("/refresh")
def refresh_token(payload: RefreshTokenRequest, db: Session = Depends(db_dependency)):
    result = refresh_login(db, payload.refresh_token)
    return success_response(result, get_request_id())


@router.post("/logout")
@audit_log(module="auth", module_name="系统管理", operation_type="LOGOUT", action="auth:logout", default_content="用户退出系统")
def logout(current_user: UnifiedUser = Depends(get_current_user), db: Session = Depends(db_dependency)):
    current_user.token_version += 1
    db.add(current_user)
    db.commit()
    set_audit_target("auth_user", current_user.id, current_user.real_name)
    set_audit_content(f"用户【{current_user.real_name}】退出系统")
    return success_response({"loggedOut": True}, get_request_id())


@router.get("/me")
def get_me(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    return success_response(build_login_payload(db, current_user), get_request_id())
