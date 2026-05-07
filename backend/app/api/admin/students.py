from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.students import list_students


router = APIRouter()


@router.get("/students")
def list_students_route(
    keyword: str | None = Query(default=None, max_length=100),
    student_status: str | None = Query(default=None, alias="studentStatus", max_length=32),
    product_id: int | None = Query(default=None, alias="productId"),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    enrolled_start: str | None = Query(default=None, alias="enrolledStart", max_length=64),
    enrolled_end: str | None = Query(default=None, alias="enrolledEnd", max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:menu")),
):
    """List student master records with server-side filters and pagination."""
    items, total, stats = list_students(
        db,
        current_user,
        keyword=keyword,
        student_status=student_status,
        product_id=product_id,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        enrolled_start=enrolled_start,
        enrolled_end=enrolled_end,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats},
        get_request_id(),
    )
