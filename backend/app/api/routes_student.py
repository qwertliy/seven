from fastapi import APIRouter
from fastapi import Depends
from fastapi import Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_student
from app.api.student.auth import router as auth_router
from app.api.student.courses import router as courses_router
from app.api.student.orders import router as orders_router
from app.api.student.profile import router as profile_router
from app.api.student.quiz import router as quiz_router
from app.api.student.services import router as services_router
from app.api.student.storage import router as storage_router
from app.api.student.todos import router as todos_router
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.business import Student
from app.services.student_portal import current_student_payload, get_student_home_payload

router = APIRouter(prefix="/api/student", tags=["Student"])

router.include_router(auth_router)
router.include_router(profile_router)
router.include_router(storage_router)
router.include_router(courses_router)
router.include_router(quiz_router)
router.include_router(orders_router)
router.include_router(services_router)
router.include_router(todos_router)


@router.get("/me")
def get_me_route(
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return current student profile summary."""
    return success_response(current_student_payload(db, current_student), get_request_id())


@router.get("/home")
def get_home_route(
    order_id: int | None = Query(default=None, alias="orderId"),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return current student home dashboard payload."""
    return success_response(get_student_home_payload(db, current_student, order_id), get_request_id())
