from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_student
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.business import Student
from app.schemas.student_todos import StudentTodoConfirmRequest, StudentTodoSubmitRequest
from app.services.student_todos import (
    confirm_student_todo_task,
    get_current_student_todo_summary,
    get_current_student_todo_task,
    list_current_student_todo_tasks,
    mark_student_todo_read,
    start_student_todo_task,
    submit_student_todo_task,
)

router = APIRouter(prefix="/todos")


@router.get("/summary")
def get_student_todo_summary_route(
    limit: int = Query(default=3, ge=1, le=10),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return current student's active todo summary."""
    return success_response(get_current_student_todo_summary(db, current_student, limit=limit), get_request_id())


@router.get("")
def list_student_todos_route(
    status: str | None = Query(default=None, max_length=32),
    task_type: str | None = Query(default=None, alias="taskType", max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=50),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """List current student's todo tasks."""
    items, total = list_current_student_todo_tasks(
        db,
        current_student,
        status=status,
        task_type=task_type,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/{task_id}")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="VIEW",
    action="student:todo:view",
    default_content="学员查看待办详情",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def get_student_todo_route(
    task_id: int,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return one current-student todo detail."""
    return success_response(get_current_student_todo_task(db, current_student, task_id), get_request_id())


@router.post("/{task_id}/read")
def read_student_todo_route(
    task_id: int,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Mark one current-student todo as read."""
    return success_response(mark_student_todo_read(db, current_student, task_id), get_request_id())


@router.post("/{task_id}/start")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="UPDATE",
    action="student:todo:start",
    default_content="学员开始办理待办",
    source="WEB_STUDENT",
)
def start_student_todo_route(
    task_id: int,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Mark one current-student todo as in progress."""
    return success_response(start_student_todo_task(db, current_student, task_id), get_request_id())


@router.post("/{task_id}/submit")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="UPDATE",
    action="student:todo:submit",
    default_content="学员提交待办",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def submit_student_todo_route(
    task_id: int,
    payload: StudentTodoSubmitRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Submit one current-student generic todo."""
    return success_response(submit_student_todo_task(db, current_student, task_id, payload), get_request_id())


@router.post("/{task_id}/confirm")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="UPDATE",
    action="student:todo:confirm",
    default_content="学员确认待办",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def confirm_student_todo_route(
    task_id: int,
    payload: StudentTodoConfirmRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Confirm and complete one current-student todo."""
    return success_response(confirm_student_todo_task(db, current_student, task_id, payload), get_request_id())

