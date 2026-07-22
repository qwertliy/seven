from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.mock_exam import MockExamPadSaveRequest
from app.services.mock_exam import get_mock_exam_pad_workbench, save_mock_exam_pad_score


router = APIRouter(prefix="/mock-exams", tags=["Admin Mock Exams"])


@router.get("/teacher-pad/workbench")
def get_teacher_pad_workbench_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:mock-exam-pad:view")),
):
    """Return the teacher PAD mock-exam scoring workbench."""
    return success_response(get_mock_exam_pad_workbench(db), get_request_id())


@router.get("/student-pad/workbench")
def get_student_pad_workbench_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:mock-exam-pad:student-view")),
):
    """Return the student PAD exam workspace for the current task."""
    return success_response(get_mock_exam_pad_workbench(db), get_request_id())


@router.post("/teacher-pad/scores")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:mock-exam-pad:score",
    default_content="保存老师PAD模考评分",
)
def save_teacher_pad_score_route(
    payload: MockExamPadSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:mock-exam-pad:score")),
):
    """Save one teacher-confirmed mock-exam score."""
    result = save_mock_exam_pad_score(db, payload, current_user.id)
    return success_response(result, get_request_id())
