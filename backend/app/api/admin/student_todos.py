from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.student_todos import StudentTodoCancelRequest, StudentTodoCreateRequest, StudentTodoUrgeRequest
from app.services.student_todos import (
    cancel_student_todo_task,
    create_student_todo_task,
    get_admin_student_todo_task,
    list_admin_student_todo_tasks,
    reopen_student_todo_task,
    urge_student_todo_task,
)

router = APIRouter()


@router.get("/student-todo-tasks")
def list_student_todo_tasks_route(
    student_id: int | None = Query(default=None, alias="studentId"),
    order_id: int | None = Query(default=None, alias="orderId"),
    task_type: str | None = Query(default=None, alias="taskType", max_length=64),
    status: str | None = Query(default=None, max_length=32),
    keyword: str | None = Query(default=None, max_length=100),
    start_time: str | None = Query(default=None, alias="startTime", max_length=64),
    end_time: str | None = Query(default=None, alias="endTime", max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-todo:view")),
):
    """List learner-side todo tasks visible to the current admin user."""
    items, total = list_admin_student_todo_tasks(
        db,
        current_user,
        student_id=student_id,
        order_id=order_id,
        task_type=task_type,
        status=status,
        keyword=keyword,
        start_time=start_time,
        end_time=end_time,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/student-todo-tasks")
@audit_log(
    module="education",
    module_name="学员待办",
    operation_type="CREATE",
    action="education:student-todo:create",
    default_content="创建学员待办",
)
def create_student_todo_task_route(
    payload: StudentTodoCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-todo:create")),
):
    """Create one learner-side todo task."""
    return success_response(create_student_todo_task(db, current_user, payload), get_request_id(), status_code=201)


@router.get("/student-todo-tasks/{task_id}")
@audit_log(
    module="education",
    module_name="学员待办",
    operation_type="VIEW",
    action="education:student-todo:view",
    default_content="查看学员待办详情",
    is_sensitive=True,
)
def get_student_todo_task_route(
    task_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-todo:view")),
):
    """Return one learner-side todo task detail."""
    return success_response(get_admin_student_todo_task(db, current_user, task_id), get_request_id())


@router.post("/student-todo-tasks/{task_id}/urge")
@audit_log(
    module="education",
    module_name="学员待办",
    operation_type="NOTICE",
    action="education:student-todo:urge",
    default_content="催办学员待办",
)
def urge_student_todo_task_route(
    task_id: int,
    payload: StudentTodoUrgeRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-todo:urge")),
):
    """Urge one learner-side todo task."""
    return success_response(urge_student_todo_task(db, current_user, task_id, payload), get_request_id())


@router.post("/student-todo-tasks/{task_id}/cancel")
@audit_log(
    module="education",
    module_name="学员待办",
    operation_type="CANCEL",
    action="education:student-todo:cancel",
    default_content="取消学员待办",
)
def cancel_student_todo_task_route(
    task_id: int,
    payload: StudentTodoCancelRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-todo:cancel")),
):
    """Cancel one learner-side todo task."""
    return success_response(cancel_student_todo_task(db, current_user, task_id, payload), get_request_id())


@router.post("/student-todo-tasks/{task_id}/reopen")
@audit_log(
    module="education",
    module_name="学员待办",
    operation_type="UPDATE",
    action="education:student-todo:reopen",
    default_content="重开学员待办",
)
def reopen_student_todo_task_route(
    task_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-todo:reopen")),
):
    """Reopen one learner-side todo task."""
    return success_response(reopen_student_todo_task(db, current_user, task_id), get_request_id())

