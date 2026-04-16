from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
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
from app.services.data_scope import resolve_data_scope
from app.schemas.admin_manage import (
    AssignRolePermissionsRequest,
    BatchSetDataPermissionsRequest,
    DepartmentCreateRequest,
    DepartmentUpdateRequest,
    PermissionCreateRequest,
    PermissionUpdateRequest,
    ResetPasswordRequest,
    RoleCreateRequest,
    RoleUpdateRequest,
    UserCreateRequest,
    UserUpdateRequest,
)
from app.services.admin import (
    create_department,
    create_permission,
    create_role,
    create_user,
    delete_department,
    delete_permission,
    delete_role,
    delete_user,
    get_role_data_permissions,
    replace_role_permissions,
    reset_user_password,
    set_role_data_permissions,
    update_department,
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


def _role_user_count_map(db: Session) -> dict[int, int]:
    rows = (
        db.query(UnifiedUserRole.role_id, func.count(UnifiedUserRole.user_id).label("cnt"))
        .group_by(UnifiedUserRole.role_id)
        .all()
    )
    return {row.role_id: row.cnt for row in rows}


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
    scope = resolve_data_scope(db, current_user, "auth:user")
    query = db.query(UnifiedUser).filter(UnifiedUser.is_deleted.is_(False))

    if scope["type"] == "DEPT" or scope["type"] == "DEPT_AND_CHILD" or scope["type"] == "CUSTOM":
        dept_ids = scope.get("deptIds", [])
        query = query.filter(UnifiedUser.department_id.in_(dept_ids) if dept_ids else UnifiedUser.id.is_(None))
    elif scope["type"] == "SELF":
        query = query.filter(UnifiedUser.id == current_user.id)

    users = query.order_by(UnifiedUser.id.asc()).all()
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
                "lastLoginAt": item.last_login_at,
                "roleIds": sorted(role_mapping.get(item.id, [])),
            }
            for item in users
        ],
        "total": len(users),
    }
    return success_response(data, get_request_id())


@router.post("/users")
def create_user_route(
    payload: UserCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:user:create")),
):
    user = create_user(db, payload)
    return success_response(build_login_payload(db, user), get_request_id(), status_code=201)


@router.put("/users/{user_id}")
def update_user_route(
    user_id: int,
    payload: UserUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:user:update")),
):
    user = update_user(db, user_id, payload)
    return success_response(build_login_payload(db, user), get_request_id())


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


@router.get("/roles")
def list_roles(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    roles = db.query(UnifiedRole).filter(UnifiedRole.is_deleted.is_(False)).all()
    permission_mapping = _role_permission_map(db)
    user_count_mapping = _role_user_count_map(db)
    data = [
        {
            "id": item.id,
            "code": item.code,
            "name": item.name,
            "dataScope": item.data_scope,
            "status": item.status,
            "isSystem": item.is_system,
            "permissionIds": sorted(permission_mapping.get(item.id, [])),
            "userCount": user_count_mapping.get(item.id, 0),
            "remark": item.remark,
        }
        for item in roles
    ]
    return success_response(data, get_request_id())


@router.post("/roles")
def create_role_route(
    payload: RoleCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:role:create")),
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
        "userCount": 0,
        "remark": role.remark,
    }
    return success_response(data, get_request_id(), status_code=201)


@router.put("/roles/{role_id}")
def update_role_route(
    role_id: int,
    payload: RoleUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:role:update")),
):
    role = update_role(db, role_id, payload)
    user_count_mapping = _role_user_count_map(db)
    data = {
        "id": role.id,
        "code": role.code,
        "name": role.name,
        "dataScope": role.data_scope,
        "status": role.status,
        "isSystem": role.is_system,
        "permissionIds": payload.permission_ids,
        "userCount": user_count_mapping.get(role.id, 0),
        "remark": role.remark,
    }
    return success_response(data, get_request_id())


@router.delete("/roles/{role_id}")
def delete_role_route(
    role_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:role:delete")),
):
    delete_role(db, role_id)
    return success_response({"deleted": True}, get_request_id())


@router.put("/roles/{role_id}/permissions")
def assign_role_permissions_route(
    role_id: int,
    payload: AssignRolePermissionsRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:role:assign-permissions")),
):
    from app.core.exceptions import AppError
    role = db.query(UnifiedRole).filter(UnifiedRole.id == role_id, UnifiedRole.is_deleted.is_(False)).first()
    if role is None:
        raise AppError("ROLE-NOT_FOUND-001", "角色不存在", 404)
    replace_role_permissions(db, role_id, payload.permission_ids)
    db.commit()
    permission_mapping = _role_permission_map(db)
    return success_response({"roleId": role_id, "permissionIds": sorted(permission_mapping.get(role_id, []))}, get_request_id())


@router.get("/roles/{role_id}/data-permissions")
def get_role_data_permissions_route(
    role_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:role:set-data-permission")),
):
    rules = get_role_data_permissions(db, role_id)
    data = [
        {
            "id": r.id,
            "roleId": r.role_id,
            "module": r.module,
            "scopeType": r.scope_type,
            "scopeValue": r.scope_value,
        }
        for r in rules
    ]
    return success_response(data, get_request_id())


@router.put("/roles/{role_id}/data-permissions")
def set_role_data_permissions_route(
    role_id: int,
    payload: BatchSetDataPermissionsRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:role:set-data-permission")),
):
    from app.core.exceptions import AppError
    role = db.query(UnifiedRole).filter(UnifiedRole.id == role_id, UnifiedRole.is_deleted.is_(False)).first()
    if role is None:
        raise AppError("ROLE-NOT_FOUND-001", "角色不存在", 404)
    rules = set_role_data_permissions(db, role_id, payload)
    data = [
        {
            "id": r.id,
            "roleId": r.role_id,
            "module": r.module,
            "scopeType": r.scope_type,
            "scopeValue": r.scope_value,
        }
        for r in rules
    ]
    return success_response(data, get_request_id())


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
    current_user: UnifiedUser = Depends(require_permission("auth:permission:create")),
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
    current_user: UnifiedUser = Depends(require_permission("auth:permission:update")),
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
    current_user: UnifiedUser = Depends(require_permission("auth:permission:delete")),
):
    delete_permission(db, permission_id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/departments")
def list_departments(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    departments = db.query(UnifiedDepartment).filter(UnifiedDepartment.is_deleted.is_(False)).order_by(UnifiedDepartment.sort.asc(), UnifiedDepartment.id.asc()).all()
    data = [
        {
            "id": item.id,
            "code": item.code,
            "name": item.name,
            "parentId": item.parent_id,
            "leader": item.leader,
            "phone": item.phone,
            "sort": item.sort,
            "status": item.status,
            "remark": item.remark,
        }
        for item in departments
    ]
    return success_response(data, get_request_id())


@router.post("/departments")
def create_department_route(
    payload: DepartmentCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:department:create")),
):
    dept = create_department(db, payload)
    data = {
        "id": dept.id,
        "code": dept.code,
        "name": dept.name,
        "parentId": dept.parent_id,
        "leader": dept.leader,
        "phone": dept.phone,
        "sort": dept.sort,
        "status": dept.status,
        "remark": dept.remark,
    }
    return success_response(data, get_request_id(), status_code=201)


@router.put("/departments/{dept_id}")
def update_department_route(
    dept_id: int,
    payload: DepartmentUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:department:update")),
):
    dept = update_department(db, dept_id, payload)
    data = {
        "id": dept.id,
        "code": dept.code,
        "name": dept.name,
        "parentId": dept.parent_id,
        "leader": dept.leader,
        "phone": dept.phone,
        "sort": dept.sort,
        "status": dept.status,
        "remark": dept.remark,
    }
    return success_response(data, get_request_id())


@router.delete("/departments/{dept_id}")
def delete_department_route(
    dept_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:department:delete")),
):
    delete_department(db, dept_id)
    return success_response({"deleted": True}, get_request_id())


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
