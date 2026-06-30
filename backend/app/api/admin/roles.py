from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.admin._helpers import role_permission_map, role_user_count_map
from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.exceptions import AppError
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedRole, UnifiedUser
from app.schemas.admin_manage import (
    AssignRolePermissionsRequest,
    BatchSetDataPermissionsRequest,
    BatchSetOperationPermissionScopesRequest,
    RoleCreateRequest,
    RoleUpdateRequest,
)
from app.services.admin import (
    create_role,
    delete_role,
    get_role_data_permissions,
    get_role_operation_permission_scopes,
    replace_role_permissions,
    set_role_data_permissions,
    set_role_operation_permission_scopes,
    update_role,
)

router = APIRouter()


def _get_role_or_404(db: Session, role_id: int) -> UnifiedRole:
    role = db.query(UnifiedRole).filter(UnifiedRole.id == role_id, UnifiedRole.is_deleted.is_(False)).first()
    if role is None:
        raise AppError("ROLE-NOT_FOUND-001", "角色不存在", 404)
    return role


def _serialize_operation_permission_scope(rule) -> dict:
    """Serialize one role operation permission scope rule."""
    return {
        "id": rule.id,
        "roleId": rule.role_id,
        "permissionId": rule.permission_id,
        "scopeType": rule.scope_type,
        "scopeValue": rule.scope_value,
        "relatedUserFields": rule.related_user_fields or [],
        "defaultUserField": rule.default_user_field,
        "permissionCode": rule.permission.code if rule.permission else "",
        "permissionName": rule.permission.name if rule.permission else "",
        "permissionType": rule.permission.type if rule.permission else "",
        "permissionParentId": rule.permission.parent_id if rule.permission else None,
    }


@router.get("/roles")
def list_roles(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    roles = db.query(UnifiedRole).filter(UnifiedRole.is_deleted.is_(False)).all()
    permission_mapping = role_permission_map(db)
    user_count_mapping = role_user_count_map(db)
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
    user_count_mapping = role_user_count_map(db)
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
    _get_role_or_404(db, role_id)
    replace_role_permissions(db, role_id, payload.permission_ids)
    db.commit()
    permission_mapping = role_permission_map(db)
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
    _get_role_or_404(db, role_id)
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


@router.get("/roles/{role_id}/operation-permission-scopes")
def get_role_operation_permission_scopes_route(
    role_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:role:set-data-permission")),
):
    rules = get_role_operation_permission_scopes(db, role_id)
    data = [_serialize_operation_permission_scope(rule) for rule in rules]
    return success_response(data, get_request_id())


@router.put("/roles/{role_id}/operation-permission-scopes")
def set_role_operation_permission_scopes_route(
    role_id: int,
    payload: BatchSetOperationPermissionScopesRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:role:set-data-permission")),
):
    _get_role_or_404(db, role_id)
    rules = set_role_operation_permission_scopes(db, role_id, payload)
    data = [_serialize_operation_permission_scope(rule) for rule in rules]
    return success_response(data, get_request_id())
