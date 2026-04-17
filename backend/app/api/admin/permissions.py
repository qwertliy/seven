from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedPermission, UnifiedUser
from app.schemas.admin_manage import PermissionCreateRequest, PermissionUpdateRequest
from app.services.admin import create_permission, delete_permission, update_permission

router = APIRouter()


@router.get("/permissions")
def list_permissions(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    permissions = (
        db.query(UnifiedPermission)
        .filter(UnifiedPermission.is_deleted.is_(False))
        .order_by(UnifiedPermission.sort.asc(), UnifiedPermission.id.asc())
        .all()
    )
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
