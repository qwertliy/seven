from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.admin._helpers import build_user_payloads
from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedDepartment, UnifiedUser
from app.schemas.admin_manage import ResetPasswordRequest, UserCreateRequest, UserUpdateRequest
from app.services.admin import create_user, delete_user, reset_user_password, update_user
from app.services.ai_phone import get_bound_user_detail
from app.services.data_scope import resolve_data_scope
from app.services.feishu_contacts import sync_feishu_users_to_local

router = APIRouter()


@router.get("/users")
def list_users(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    query = db.query(UnifiedUser).filter(UnifiedUser.is_deleted.is_(False))

    users = query.order_by(UnifiedUser.id.asc()).all()
    data = {
        "items": build_user_payloads(db, users),
        "total": len(users),
    }
    return success_response(data, get_request_id())


@router.get("/users/page")
def list_users_page(
    username: str | None = Query(default=None, max_length=64),
    real_name: str | None = Query(default=None, alias="realName", max_length=64),
    phone: str | None = Query(default=None, max_length=32),
    company_id: int | None = Query(default=None, alias="companyId"),
    department_id: int | None = Query(default=None, alias="departmentId"),
    post_id: int | None = Query(default=None, alias="postId"),
    status: str | None = Query(default=None, max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:user")),
):
    """Return paginated users for the user management page."""
    scope = resolve_data_scope(db, current_user, "auth:user")
    query = db.query(UnifiedUser).filter(UnifiedUser.is_deleted.is_(False))

    if company_id is not None:
        query = query.outerjoin(UnifiedDepartment, UnifiedDepartment.id == UnifiedUser.department_id)
        query = query.filter(
            UnifiedDepartment.company_id == company_id,
            UnifiedDepartment.is_deleted.is_(False),
        )

    if scope["type"] == "DEPT" or scope["type"] == "DEPT_AND_CHILD" or scope["type"] == "CUSTOM":
        dept_ids = scope.get("deptIds", [])
        query = query.filter(UnifiedUser.department_id.in_(dept_ids) if dept_ids else UnifiedUser.id.is_(None))
    elif scope["type"] == "NONE":
        query = query.filter(UnifiedUser.id.is_(None))
    elif scope["type"] == "SELF":
        query = query.filter(UnifiedUser.id == current_user.id)

    username_keyword = username.strip() if username else ""
    if username_keyword:
        query = query.filter(UnifiedUser.username.ilike(f"%{username_keyword}%"))
    real_name_keyword = real_name.strip() if real_name else ""
    if real_name_keyword:
        query = query.filter(UnifiedUser.real_name.ilike(f"%{real_name_keyword}%"))
    phone_keyword = phone.strip() if phone else ""
    if phone_keyword:
        query = query.filter(UnifiedUser.phone.ilike(f"%{phone_keyword}%"))
    if department_id is not None:
        query = query.filter(UnifiedUser.department_id == department_id)
    if post_id is not None:
        query = query.filter(UnifiedUser.post_id == post_id)
    normalized_status = status.strip() if status else ""
    if normalized_status:
        query = query.filter(UnifiedUser.status == normalized_status)

    total = query.with_entities(func.count(UnifiedUser.id)).scalar() or 0
    users = (
        query.order_by(UnifiedUser.created_at.desc(), UnifiedUser.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    data = {
        "items": build_user_payloads(db, users),
        "page": page,
        "pageSize": page_size,
        "total": total,
    }
    return success_response(data, get_request_id())


@router.post("/users")
def create_user_route(
    payload: UserCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:user:create")),
):
    user = create_user(db, payload)
    return success_response(build_user_payloads(db, [user])[0], get_request_id(), status_code=201)


@router.post("/users/feishu/sync")
def sync_feishu_users_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:user:sync-feishu")),
):
    """Sync Feishu contact users into local users and binding records."""
    result = sync_feishu_users_to_local(db, operator_id=current_user.id)
    return success_response(result, get_request_id())


@router.get("/users/{user_id}/ai-phone")
@audit_log(
    module="auth",
    module_name="系统管理",
    operation_type="PRIVATE_ACCESS",
    action="auth:user:ai-phone",
    default_content="查看用户AI手机信息",
    is_sensitive=True,
    record_query=True,
)
def get_user_ai_phone_route(
    user_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:user:ai-phone")),
):
    """Get the AI phone employee detail bound to a local user by mobile."""
    data = get_bound_user_detail(db, user_id)
    return success_response(data, get_request_id())


@router.put("/users/{user_id}")
def update_user_route(
    user_id: int,
    payload: UserUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:user:update")),
):
    user = update_user(db, user_id, payload)
    return success_response(build_user_payloads(db, [user])[0], get_request_id())


@router.delete("/users/{user_id}")
def delete_user_route(
    user_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:user:delete")),
):
    delete_user(db, user_id)
    return success_response({"deleted": True}, get_request_id())


@router.post("/users/{user_id}/reset-password")
def reset_user_password_route(
    user_id: int,
    payload: ResetPasswordRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:user:reset-password")),
):
    reset_user_password(db, user_id, payload.new_password)
    return success_response({"reset": True}, get_request_id())
