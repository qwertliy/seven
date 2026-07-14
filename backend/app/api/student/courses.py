from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_student
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.business import Student
from app.schemas.student_portal import StudentLessonProgressRequest
from app.services.student_portal_learning import get_student_course_detail, get_student_course_overview, save_student_lesson_progress

router = APIRouter(prefix="/courses")


@router.get("/overview")
def get_course_overview_route(
    order_id: int | None = Query(default=None, alias="orderId"),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return current student's authorized course overview."""
    return success_response(get_student_course_overview(db, current_student, order_id), get_request_id())


@router.get("/{course_id}")
def get_course_detail_route(
    course_id: int,
    order_id: int | None = Query(default=None, alias="orderId"),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return current student's authorized course detail."""
    return success_response(get_student_course_detail(db, current_student, course_id, order_id), get_request_id())


@router.post("/lessons/{lesson_id}/progress")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="UPDATE",
    action="student:courses:lesson-progress",
    default_content="学员保存课程学习进度",
    source="WEB_STUDENT",
)
def save_lesson_progress_route(
    lesson_id: int,
    payload: StudentLessonProgressRequest,
    order_id: int | None = Query(default=None, alias="orderId"),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Save current student's lesson learning progress."""
    return success_response(save_student_lesson_progress(db, current_student, lesson_id, payload, order_id), get_request_id())
