from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log, set_audit_content
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.true_exam import TrueExamTaskSaveRequest
from app.services.true_exams import (
    create_true_exam_task,
    delete_true_exam_task,
    get_true_exam_stats,
    get_true_exam_submission_detail,
    get_true_exam_task_detail,
    list_true_exam_submissions,
    list_true_exam_tasks,
    update_true_exam_task,
)


router = APIRouter(prefix="/true-exams", tags=["Admin True Exams"])


@router.get("/stats")
def true_exam_stats_route(
    keyword: str | None = Query(default=None),
    paper_id: int | None = Query(default=None, alias="paperId"),
    status: str | None = Query(default=None),
    scope_name: str | None = Query(default=None, alias="scopeName"),
    paper_year: str | None = Query(default=None, alias="paperYear"),
    direction: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:true-exam-task:view")),
):
    """Return true-exam dashboard statistics."""
    return success_response(
        get_true_exam_stats(
            db,
            keyword=keyword,
            paper_id=paper_id,
            status=status,
            scope_name=scope_name,
            paper_year=paper_year,
            direction=direction,
        ),
        get_request_id(),
    )


@router.get("/tasks")
def list_true_exam_tasks_route(
    keyword: str | None = Query(default=None),
    paper_id: int | None = Query(default=None, alias="paperId"),
    status: str | None = Query(default=None),
    scope_name: str | None = Query(default=None, alias="scopeName"),
    paper_year: str | None = Query(default=None, alias="paperYear"),
    direction: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:true-exam-task:view")),
):
    """Return paginated true-exam tasks."""
    items, total = list_true_exam_tasks(
        db,
        keyword=keyword,
        paper_id=paper_id,
        status=status,
        scope_name=scope_name,
        paper_year=paper_year,
        direction=direction,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/tasks/export")
@audit_log(module="education", module_name="课程与练考", operation_type="EXPORT", action="education:true-exam-task:export", default_content="导出真题考试", record_query=True)
def export_true_exam_tasks_route(
    keyword: str | None = Query(default=None),
    paper_id: int | None = Query(default=None, alias="paperId"),
    status: str | None = Query(default=None),
    scope_name: str | None = Query(default=None, alias="scopeName"),
    paper_year: str | None = Query(default=None, alias="paperYear"),
    direction: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:true-exam-task:export")),
):
    """Return the filtered true-exam rows used by the audited CSV export."""
    items, total = list_true_exam_tasks(
        db,
        keyword=keyword,
        paper_id=paper_id,
        status=status,
        scope_name=scope_name,
        paper_year=paper_year,
        direction=direction,
        page=1,
        page_size=5000,
    )
    set_audit_content(f"导出真题考试，共{total}条")
    return success_response({"items": items, "total": total}, get_request_id())


@router.get("/tasks/{task_id}")
def get_true_exam_task_detail_route(
    task_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:true-exam-task:view")),
):
    """Return one true-exam task detail payload."""
    return success_response(get_true_exam_task_detail(db, task_id), get_request_id())


@router.get("/tasks/{task_id}/submissions")
def list_true_exam_submissions_route(
    task_id: int,
    keyword: str | None = Query(default=None),
    answer_status: str | None = Query(default=None, alias="answerStatus"),
    result_status: str | None = Query(default=None, alias="resultStatus"),
    sync_status: str | None = Query(default=None, alias="syncStatus"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:true-exam-task:detail")),
):
    """Return read-only learner submissions for one true-exam task."""
    data, _ = list_true_exam_submissions(
        db,
        task_id,
        keyword=keyword,
        answer_status=answer_status,
        result_status=result_status,
        sync_status=sync_status,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())


@router.get("/tasks/{task_id}/submissions/export")
@audit_log(module="education", module_name="课程与练考", operation_type="EXPORT", action="education:true-exam-task:export", default_content="导出学员作答清单", record_query=True)
def export_true_exam_submissions_route(
    task_id: int,
    keyword: str | None = Query(default=None),
    answer_status: str | None = Query(default=None, alias="answerStatus"),
    result_status: str | None = Query(default=None, alias="resultStatus"),
    sync_status: str | None = Query(default=None, alias="syncStatus"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:true-exam-task:export")),
):
    """Return the filtered learner answer rows for the audited CSV export."""
    data, total = list_true_exam_submissions(
        db,
        task_id,
        keyword=keyword,
        answer_status=answer_status,
        result_status=result_status,
        sync_status=sync_status,
        page=1,
        page_size=5000,
    )
    set_audit_content(f"导出学员作答清单，共{total}条")
    return success_response({"items": data["items"], "total": total}, get_request_id())


@router.get("/tasks/{task_id}/submissions/{submission_id}")
def get_true_exam_submission_detail_route(
    task_id: int,
    submission_id: str,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:true-exam-task:detail")),
):
    """Return one read-only learner answer detail."""
    return success_response(get_true_exam_submission_detail(db, task_id, submission_id), get_request_id())


@router.post("/tasks")
@audit_log(module="education", module_name="课程与练考", operation_type="CREATE", action="education:true-exam-task:create", default_content="新增真题考试")
def create_true_exam_task_route(payload: TrueExamTaskSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("education:true-exam-task:create"))):
    """Create one true-exam task."""
    return success_response(create_true_exam_task(db, payload, current_user.id), get_request_id(), status_code=201)


@router.put("/tasks/{task_id}")
@audit_log(module="education", module_name="课程与练考", operation_type="UPDATE", action="education:true-exam-task:update", default_content="修改真题考试")
def update_true_exam_task_route(task_id: int, payload: TrueExamTaskSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("education:true-exam-task:update"))):
    """Update one true-exam task."""
    return success_response(update_true_exam_task(db, task_id, payload, current_user.id), get_request_id())


@router.delete("/tasks/{task_id}")
@audit_log(module="education", module_name="课程与练考", operation_type="DELETE", action="education:true-exam-task:delete", default_content="删除真题考试")
def delete_true_exam_task_route(task_id: int, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("education:true-exam-task:delete"))):
    """Delete one true-exam task."""
    delete_true_exam_task(db, task_id, current_user.id)
    return success_response({"deleted": True}, get_request_id())
