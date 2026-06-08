from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_student
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.business import Student
from app.schemas.student_portal import StudentMaterialSaveRequest
from app.services.student_portal import get_student_materials, save_student_materials

router = APIRouter(prefix="/profile")


@router.get("/materials")
def get_materials_route(
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return current student's material template and submissions."""
    return success_response(get_student_materials(db, current_student), get_request_id())


@router.put("/materials")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="UPDATE",
    action="student:profile:materials:update",
    default_content="学员保存报名资料",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def save_materials_route(
    payload: StudentMaterialSaveRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Save current student's material submissions."""
    return success_response(save_student_materials(db, current_student, payload), get_request_id())
