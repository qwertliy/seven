from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_student
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.business import Student
from app.services.student_portal_learning import get_student_quiz_home

router = APIRouter(prefix="/quiz")


@router.get("/home")
def get_quiz_home_route(
    order_id: int | None = Query(default=None, alias="orderId"),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return current student's quiz home overview."""
    return success_response(get_student_quiz_home(db, current_student, order_id), get_request_id())
