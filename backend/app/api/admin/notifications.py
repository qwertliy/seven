from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.admin_manage import OperationNotificationSaveRequest
from app.services.badge_counts import get_admin_badge_counts
from app.services.notifications import (
    list_notifications,
    list_operation_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    get_operation_notification,
    operation_notification_statistics,
    save_operation_notification,
    send_operation_notification,
    delete_operation_notification,
)

router = APIRouter()


@router.get("/operation-notifications")
def list_operation_notifications_route(
    keyword: str | None = Query(default=None),
    message_type: str | None = Query(default=None, alias="messageType"),
    status: str | None = Query(default=None),
    sent_date: str | None = Query(default=None, alias="sentDate"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    _: UnifiedUser = Depends(require_permission("operation:notification:view")),
):
    """List operation notification records with backend pagination."""
    items, total = list_operation_notifications(
        db,
        keyword=keyword,
        message_type=message_type,
        status=status,
        sent_date=sent_date,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total},
        get_request_id(),
    )


@router.get("/operation-notifications/statistics")
def operation_notification_statistics_route(
    db: Session = Depends(db_dependency),
    _: UnifiedUser = Depends(require_permission("operation:notification:view")),
):
    """Return aggregate operation notification statistics."""
    return success_response(operation_notification_statistics(db), get_request_id())


@router.get("/operation-notifications/{notification_id}")
def get_operation_notification_route(
    notification_id: int,
    db: Session = Depends(db_dependency),
    _: UnifiedUser = Depends(require_permission("operation:notification:view")),
):
    """Return one operation notification detail."""
    return success_response(get_operation_notification(db, notification_id), get_request_id())


@router.post("/operation-notifications")
@audit_log(
    module="operation_notification",
    module_name="运营管理",
    operation_type="CREATE",
    action="operation:notification:create",
    default_content="新建消息通知",
)
def create_operation_notification_route(
    payload: OperationNotificationSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("operation:notification:create")),
):
    """Create an operation notification draft or send it immediately."""
    return success_response(
        save_operation_notification(
            db,
            current_user=current_user,
            title=payload.title,
            message_type=payload.message_type,
            content=payload.content,
            target_type=payload.target_type,
            target_user_ids=payload.target_user_ids,
            link_url=payload.link_url,
        ),
        get_request_id(),
    )


@router.put("/operation-notifications/{notification_id}")
@audit_log(
    module="operation_notification",
    module_name="运营管理",
    operation_type="UPDATE",
    action="operation:notification:update",
    default_content="编辑消息通知",
)
def update_operation_notification_route(
    notification_id: int,
    payload: OperationNotificationSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("operation:notification:update")),
):
    """Update one draft operation notification and optionally send it."""
    return success_response(
        save_operation_notification(
            db,
            current_user=current_user,
            notification_id=notification_id,
            title=payload.title,
            message_type=payload.message_type,
            content=payload.content,
            target_type=payload.target_type,
            target_user_ids=payload.target_user_ids,
            link_url=payload.link_url,
        ),
        get_request_id(),
    )


@router.post("/operation-notifications/{notification_id}/send")
@audit_log(
    module="operation_notification",
    module_name="运营管理",
    operation_type="SEND",
    action="operation:notification:send",
    default_content="发送消息通知",
)
def send_operation_notification_route(
    notification_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("operation:notification:send")),
):
    """Send one draft operation notification."""
    return success_response(
        send_operation_notification(db, notification_id=notification_id, current_user=current_user),
        get_request_id(),
    )


@router.delete("/operation-notifications/{notification_id}")
@audit_log(
    module="operation_notification",
    module_name="运营管理",
    operation_type="DELETE",
    action="operation:notification:delete",
    default_content="删除消息通知",
)
def delete_operation_notification_route(
    notification_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("operation:notification:delete")),
):
    """Soft-delete one operation notification management record."""
    return success_response(
        delete_operation_notification(db, notification_id=notification_id, current_user=current_user),
        get_request_id(),
    )


@router.get("/notifications")
def list_notifications_route(
    status: str | None = Query(default=None),
    message_type: str | None = Query(default=None, alias="messageType"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List site notifications for the current user."""
    items, total = list_notifications(
        db,
        current_user=current_user,
        status=status,
        message_type=message_type,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total},
        get_request_id(),
    )


@router.get("/notifications/unread-count")
def unread_notification_count_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return current user's unread site notification count."""
    badge_counts = get_admin_badge_counts(db, current_user)
    return success_response({"count": badge_counts["unreadNotificationCount"]}, get_request_id())


@router.post("/notifications/{notification_id}/read")
@audit_log(module="notification", module_name="通知中心", operation_type="READ", action="notification:read", default_content="标记通知已读")
def mark_notification_read_route(
    notification_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("notification:read")),
):
    """Mark one site notification as read."""
    return success_response(mark_notification_read(db, notification_id, current_user), get_request_id())


@router.post("/notifications/read-all")
@audit_log(module="notification", module_name="通知中心", operation_type="READ_ALL", action="notification:read", default_content="全部通知已读")
def mark_all_notifications_read_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("notification:read")),
):
    """Mark all current user's site notifications as read."""
    return success_response(mark_all_notifications_read(db, current_user), get_request_id())
