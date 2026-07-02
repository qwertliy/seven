from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_any_permission, require_permission
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.crm_c import get_c_lead_detail
from app.services.operation_logs import (
    can_view_sensitive_log,
    get_operation_log_detail,
    get_operation_log_stats,
    list_operation_logs,
)

router = APIRouter()


@router.get("/system/operation-logs")
def list_operation_logs_route(
    keyword: str | None = Query(default=None),
    operation_type: str | None = Query(default=None, alias="operationType"),
    module: str | None = Query(default=None),
    operator_id: int | None = Query(default=None, alias="operatorId"),
    target_type: str | None = Query(default=None, alias="targetType"),
    target_id: str | None = Query(default=None, alias="targetId"),
    success: bool | None = Query(default=None),
    is_sensitive: bool | None = Query(default=None, alias="isSensitive"),
    created_from: str | None = Query(default=None, alias="createdFrom"),
    created_to: str | None = Query(default=None, alias="createdTo"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:operation-log")),
):
    """List operation logs with pagination."""
    items, total = list_operation_logs(
        db,
        keyword=keyword,
        operation_type=operation_type,
        module=module,
        operator_id=operator_id,
        target_type=target_type,
        target_id=target_id,
        success=success,
        is_sensitive=is_sensitive,
        created_from=created_from,
        created_to=created_to,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/system/operation-logs/stats")
def get_operation_log_stats_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:operation-log")),
):
    """Return operation log stats."""
    return success_response(get_operation_log_stats(db), get_request_id())


@router.get("/system/operation-logs/by-target")
def list_target_operation_logs_route(
    target_type: str = Query(alias="targetType"),
    target_id: str = Query(alias="targetId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List operation logs for one target object."""
    if target_type == "crm_c_lead":
        get_c_lead_detail(db, int(target_id), current_user)
    elif target_type == "education_schedule_student":
        require_any_permission(
            "education:checkin:view",
            "education:teaching-service-checkin:view",
        )(current_user=current_user, db=db)
    elif target_type in {"education_class", "education_class_student", "education_class_assignment_record"}:
        require_permission("education:class:view")(current_user=current_user, db=db)
    elif target_type == "education_class_rule":
        require_permission("education:class-rule:view")(current_user=current_user, db=db)
    elif target_type == "education_course_product":
        require_permission("product:package:view")(current_user=current_user, db=db)
    else:
        require_permission("system:operation-log")(current_user=current_user, db=db)
    items, total = list_operation_logs(
        db,
        target_type=target_type,
        target_id=target_id,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/system/operation-logs/{log_id}")
def get_operation_log_detail_route(
    log_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:operation-log:detail")),
):
    """Return one operation log detail."""
    return success_response(
        get_operation_log_detail(db, log_id, include_sensitive=can_view_sensitive_log(db, current_user)),
        get_request_id(),
    )
