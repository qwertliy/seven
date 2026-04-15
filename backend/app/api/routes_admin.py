from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import (
    UnifiedDepartment,
    UnifiedPermission,
    UnifiedPost,
    UnifiedRole,
    UnifiedRolePermission,
    UnifiedUser,
    UnifiedUserRole,
)
from app.schemas.admin_manage import (
    PermissionCreateRequest,
    PermissionUpdateRequest,
    RoleCreateRequest,
    RoleUpdateRequest,
    UserCreateRequest,
    UserUpdateRequest,
)
from app.services.admin import (
    create_permission,
    create_role,
    create_user,
    delete_permission,
    delete_role,
    delete_user,
    update_permission,
    update_role,
    update_user,
)
from app.services.auth import build_login_payload

router = APIRouter(prefix="/api/auth", tags=["Admin"])


def _user_role_map(db: Session) -> dict[int, list[int]]:
    mapping: dict[int, list[int]] = {}
    rows = db.query(UnifiedUserRole).all()
    for row in rows:
        mapping.setdefault(row.user_id, []).append(row.role_id)
    return mapping


def _role_permission_map(db: Session) -> dict[int, list[int]]:
    mapping: dict[int, list[int]] = {}
    rows = db.query(UnifiedRolePermission).all()
    for row in rows:
        mapping.setdefault(row.role_id, []).append(row.permission_id)
    return mapping


@router.get("/users")
def list_users(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    users = db.query(UnifiedUser).filter(UnifiedUser.is_deleted.is_(False)).all()
    role_mapping = _user_role_map(db)
    data = {
        "items": [
            {
                "id": item.id,
                "username": item.username,
                "realName": item.real_name,
                "phone": item.phone,
                "email": item.email,
                "departmentId": item.department_id,
                "postId": item.post_id,
                "status": item.status,
                "tokenVersion": item.token_version,
                "roleIds": sorted(role_mapping.get(item.id, [])),
            }
            for item in users
        ],
        "page": 1,
        "pageSize": len(users),
        "total": len(users),
    }
    return success_response(data, get_request_id())


@router.post("/users")
def create_user_route(
    payload: UserCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    user = create_user(db, payload)
    return success_response(build_login_payload(db, user), get_request_id(), status_code=201)


@router.put("/users/{user_id}")
def update_user_route(
    user_id: int,
    payload: UserUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    user = update_user(db, user_id, payload)
    return success_response(build_login_payload(db, user), get_request_id())


@router.delete("/users/{user_id}")
def delete_user_route(
    user_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    delete_user(db, user_id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/roles")
def list_roles(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    roles = db.query(UnifiedRole).filter(UnifiedRole.is_deleted.is_(False)).all()
    permission_mapping = _role_permission_map(db)
    data = [
        {
            "id": item.id,
            "code": item.code,
            "name": item.name,
            "dataScope": item.data_scope,
            "status": item.status,
            "isSystem": item.is_system,
            "permissionIds": sorted(permission_mapping.get(item.id, [])),
            "remark": item.remark,
        }
        for item in roles
    ]
    return success_response(data, get_request_id())


@router.post("/roles")
def create_role_route(
    payload: RoleCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    role = create_role(db, payload)
    data = {
        "id": role.id,
        "code": role.code,
        "name": role.name,
        "dataScope": role.data_scope,
        "status": role.status,
        "isSystem": role.is_system,
        "permissionIds": payload.permission_ids,
        "remark": role.remark,
    }
    return success_response(data, get_request_id(), status_code=201)


@router.put("/roles/{role_id}")
def update_role_route(
    role_id: int,
    payload: RoleUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    role = update_role(db, role_id, payload)
    data = {
        "id": role.id,
        "code": role.code,
        "name": role.name,
        "dataScope": role.data_scope,
        "status": role.status,
        "isSystem": role.is_system,
        "permissionIds": payload.permission_ids,
        "remark": role.remark,
    }
    return success_response(data, get_request_id())


@router.delete("/roles/{role_id}")
def delete_role_route(
    role_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    delete_role(db, role_id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/permissions")
def list_permissions(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    permissions = db.query(UnifiedPermission).filter(UnifiedPermission.is_deleted.is_(False)).order_by(UnifiedPermission.sort.asc(), UnifiedPermission.id.asc()).all()
    data = [
        {
            "id": item.id,
            "code": item.code,
            "name": item.name,
            "type": item.type,
            "path": item.path,
            "component": item.component,
            "icon": item.icon,
            "method": item.method,
            "routeName": item.route_name,
            "parentId": item.parent_id,
            "sort": item.sort,
            "status": item.status,
            "remark": item.remark,
        }
        for item in permissions
    ]
    return success_response(data, get_request_id())


@router.post("/permissions")
def create_permission_route(
    payload: PermissionCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    permission = create_permission(db, payload)
    data = {
        "id": permission.id,
        "code": permission.code,
        "name": permission.name,
        "type": permission.type,
        "path": permission.path,
        "component": permission.component,
        "icon": permission.icon,
        "method": permission.method,
        "routeName": permission.route_name,
        "parentId": permission.parent_id,
        "sort": permission.sort,
        "status": permission.status,
        "remark": permission.remark,
    }
    return success_response(data, get_request_id(), status_code=201)


@router.put("/permissions/{permission_id}")
def update_permission_route(
    permission_id: int,
    payload: PermissionUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    permission = update_permission(db, permission_id, payload)
    data = {
        "id": permission.id,
        "code": permission.code,
        "name": permission.name,
        "type": permission.type,
        "path": permission.path,
        "component": permission.component,
        "icon": permission.icon,
        "method": permission.method,
        "routeName": permission.route_name,
        "parentId": permission.parent_id,
        "sort": permission.sort,
        "status": permission.status,
        "remark": permission.remark,
    }
    return success_response(data, get_request_id())


@router.delete("/permissions/{permission_id}")
def delete_permission_route(
    permission_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    delete_permission(db, permission_id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/departments")
def list_departments(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    departments = db.query(UnifiedDepartment).filter(UnifiedDepartment.is_deleted.is_(False)).all()
    data = [{"id": item.id, "code": item.code, "name": item.name, "status": item.status} for item in departments]
    return success_response(data, get_request_id())


@router.get("/posts")
def list_posts(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    posts = db.query(UnifiedPost).filter(UnifiedPost.is_deleted.is_(False)).all()
    data = [{"id": item.id, "code": item.code, "name": item.name, "status": item.status} for item in posts]
    return success_response(data, get_request_id())


@router.get("/me")
def get_me(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    return success_response(build_login_payload(db, current_user)["user"], get_request_id())
