from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.admin._helpers import user_role_map_for_users
from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.config import get_settings
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.approval import UserFeishuBinding
from app.models.auth import UnifiedCompany, UnifiedDepartment, UnifiedPost, UnifiedUser, UnifiedUserWechatProfile
from app.schemas.admin_manage import ResetPasswordRequest, UserCreateRequest, UserUpdateRequest
from app.services.admin import create_user, delete_user, reset_user_password, update_user
from app.services.ai_phone import get_bound_user_detail
from app.services.data_scope import resolve_data_scope
from app.services.feishu_contacts import sync_feishu_users_to_local

router = APIRouter()


def _build_user_payloads(db: Session, users: list[UnifiedUser]) -> list[dict]:
    """Build frontend user payloads for user list and detail responses."""
    settings = get_settings()
    user_ids = [item.id for item in users]
    role_mapping = user_role_map_for_users(db, user_ids)
    departments = (
        db.query(UnifiedDepartment.id, UnifiedDepartment.company_id, UnifiedDepartment.name)
        .filter(UnifiedDepartment.is_deleted.is_(False))
        .all()
    )
    department_company_map = {item.id: item.company_id for item in departments}
    department_name_map = {item.id: item.name for item in departments}
    company_ids = sorted({company_id for company_id in department_company_map.values()})
    company_name_map: dict[int, str] = {}
    if company_ids:
        company_name_map = {
            item.id: item.name
            for item in db.query(UnifiedCompany.id, UnifiedCompany.name)
            .filter(
                UnifiedCompany.id.in_(company_ids),
                UnifiedCompany.is_deleted.is_(False),
            )
            .all()
        }
    post_name_map = {
        item.id: item.name
        for item in db.query(UnifiedPost.id, UnifiedPost.name)
        .filter(UnifiedPost.is_deleted.is_(False))
        .all()
    }
    wechat_profile_map: dict[int, UnifiedUserWechatProfile] = {}
    if user_ids:
        wechat_profile_map = {
            item.user_id: item
            for item in db.query(UnifiedUserWechatProfile)
            .filter(UnifiedUserWechatProfile.user_id.in_(user_ids))
            .all()
        }
    binding_map: dict[int, UserFeishuBinding] = {}
    if user_ids:
        binding_map = {
            item.user_id: item
            for item in db.query(UserFeishuBinding)
            .filter(
                UserFeishuBinding.user_id.in_(user_ids),
                UserFeishuBinding.tenant_key == settings.feishu_tenant_key,
                UserFeishuBinding.is_deleted.is_(False),
            )
            .all()
        }

    return [
        {
            "id": item.id,
            "username": item.username,
            "realName": item.real_name,
            "avatar": item.avatar,
            "phone": item.phone,
            "email": item.email,
            "wechat": wechat_profile_map.get(item.id).wechat if wechat_profile_map.get(item.id) else None,
            "wechatQrCodeUrl": wechat_profile_map.get(item.id).wechat_qr_code_url if wechat_profile_map.get(item.id) else None,
            "companyId": department_company_map.get(item.department_id),
            "companyName": company_name_map.get(department_company_map.get(item.department_id)),
            "departmentId": item.department_id,
            "departmentName": department_name_map.get(item.department_id),
            "postId": item.post_id,
            "postName": post_name_map.get(item.post_id),
            "status": item.status,
            "tokenVersion": item.token_version,
            "lastLoginAt": item.last_login_at,
            "roleIds": sorted(role_mapping.get(item.id, [])),
            "feishuOpenId": binding_map.get(item.id).feishu_open_id if binding_map.get(item.id) else None,
            "feishuUserId": binding_map.get(item.id).feishu_user_id if binding_map.get(item.id) else None,
            "feishuBindingStatus": binding_map.get(item.id).status if binding_map.get(item.id) else "UNBOUND",
            "feishuLastSyncedAt": binding_map.get(item.id).last_synced_at if binding_map.get(item.id) else None,
        }
        for item in users
    ]


@router.get("/users")
def list_users(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    scope = resolve_data_scope(db, current_user, "auth:user")
    query = db.query(UnifiedUser).filter(UnifiedUser.is_deleted.is_(False))

    if scope["type"] == "DEPT" or scope["type"] == "DEPT_AND_CHILD" or scope["type"] == "CUSTOM":
        dept_ids = scope.get("deptIds", [])
        query = query.filter(UnifiedUser.department_id.in_(dept_ids) if dept_ids else UnifiedUser.id.is_(None))
    elif scope["type"] == "NONE":
        query = query.filter(UnifiedUser.id.is_(None))
    elif scope["type"] == "SELF":
        query = query.filter(UnifiedUser.id == current_user.id)

    users = query.order_by(UnifiedUser.id.asc()).all()
    data = {
        "items": _build_user_payloads(db, users),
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
        "items": _build_user_payloads(db, users),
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
    return success_response(_build_user_payloads(db, [user])[0], get_request_id(), status_code=201)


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
    return success_response(_build_user_payloads(db, [user])[0], get_request_id())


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
