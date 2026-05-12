from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.reminders import (
    ReminderTaskCancelRequest,
    ReminderTaskCreateRequest,
    ReminderTaskUpdateRequest,
)
from app.services.reminders import (
    cancel_reminder_task,
    create_reminder_task,
    done_reminder_task,
    get_reminder_task,
    list_reminder_tasks,
    update_reminder_task,
)
from app.services.reminder_scheduler import dispatch_due_reminder_schedules

router = APIRouter()


@router.get("/reminder-tasks")
def list_reminder_tasks_route(
    biz_type: str | None = Query(default=None, alias="bizType"),
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    start_time: str | None = Query(default=None, alias="startTime"),
    end_time: str | None = Query(default=None, alias="endTime"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List generic reminder tasks visible to the current user."""
    items, total = list_reminder_tasks(
        db,
        current_user=current_user,
        biz_type=biz_type,
        status=status,
        keyword=keyword,
        start_time=start_time,
        end_time=end_time,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total},
        get_request_id(),
    )


@router.post("/reminder-tasks")
def create_reminder_task_route(
    payload: ReminderTaskCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Create one generic reminder task."""
    return success_response(
        create_reminder_task(db, payload, current_user),
        get_request_id(),
        status_code=201,
    )


@router.post("/reminder-tasks/dispatch-due")
def dispatch_due_reminder_schedules_route(
    batch_size: int = Query(default=50, ge=1, le=200, alias="batchSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("reminder:task:dispatch")),
):
    """Manually dispatch due reminder schedules for diagnostics."""
    return success_response(
        dispatch_due_reminder_schedules(db, batch_size=batch_size),
        get_request_id(),
    )


@router.get("/reminder-tasks/{task_id}")
def get_reminder_task_route(
    task_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return one generic reminder task."""
    return success_response(get_reminder_task(db, task_id, current_user), get_request_id())


@router.put("/reminder-tasks/{task_id}")
def update_reminder_task_route(
    task_id: int,
    payload: ReminderTaskUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Update one generic reminder task."""
    return success_response(update_reminder_task(db, task_id, payload, current_user), get_request_id())


@router.post("/reminder-tasks/{task_id}/cancel")
def cancel_reminder_task_route(
    task_id: int,
    payload: ReminderTaskCancelRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Cancel one generic reminder task."""
    return success_response(cancel_reminder_task(db, task_id, payload, current_user), get_request_id())


@router.post("/reminder-tasks/{task_id}/done")
def done_reminder_task_route(
    task_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Mark one generic reminder task as done."""
    return success_response(done_reminder_task(db, task_id, current_user), get_request_id())
