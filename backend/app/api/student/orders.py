from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_student
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.business import Student
from app.services.student_portal_learning import get_student_order_overview

router = APIRouter(prefix="/orders")


@router.get("")
def get_orders_overview_route(
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return all current-student orders for the learner-side order center."""
    return success_response(get_student_order_overview(db, current_student), get_request_id())
