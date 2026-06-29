from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.badge_counts import get_admin_badge_counts
from app.services.notifications import (
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)

router = APIRouter()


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
