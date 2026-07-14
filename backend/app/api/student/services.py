from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_student
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.business import Student
from app.schemas.student_portal import StudentBookingCancelRequest, StudentBookingCreateRequest, StudentInvoiceApplyRequest
from app.services.student_portal_learning import (
    cancel_student_booking,
    create_student_booking,
    get_student_invoice_overview,
    get_student_service_overview,
    list_student_booking_schedules,
    list_student_bookings,
    resubmit_student_invoice_application,
    submit_student_invoice_application,
)

router = APIRouter(prefix="/services")


@router.get("/overview")
def get_services_overview_route(
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return current student's service list overview."""
    return success_response(get_student_service_overview(db, current_student), get_request_id())


@router.get("/{order_id}/booking-schedules")
def list_booking_schedules_route(
    order_id: int,
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=50),
    date_value: str | None = Query(default=None, alias="date"),
    site_id: int | None = Query(default=None, alias="siteId"),
    course_type: str | None = Query(default=None, alias="courseType"),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return available booking schedules for one student service."""
    return success_response(
        list_student_booking_schedules(
            db,
            current_student,
            order_id,
            page_size,
            date_value=date_value,
            site_id=site_id,
            course_type=course_type,
        ),
        get_request_id(),
    )


@router.get("/{order_id}/bookings")
def list_bookings_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return current student's bookings for one service."""
    return success_response(list_student_bookings(db, current_student, order_id), get_request_id())


@router.post("/{order_id}/bookings")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="CREATE",
    action="student:service:booking:create",
    default_content="学员提交自主约课",
    source="WEB_STUDENT",
)
def create_booking_route(
    order_id: int,
    payload: StudentBookingCreateRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Create a student-side booking for one service."""
    return success_response(create_student_booking(db, current_student, order_id, payload.schedule_id, payload.remark), get_request_id(), status_code=201)


@router.post("/{order_id}/bookings/{booking_id}/cancel")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="UPDATE",
    action="student:service:booking:cancel",
    default_content="学员取消自主约课",
    source="WEB_STUDENT",
)
def cancel_booking_route(
    order_id: int,
    booking_id: int,
    payload: StudentBookingCancelRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Cancel current student's own booking."""
    return success_response(cancel_student_booking(db, current_student, order_id, booking_id, payload.handle_remark), get_request_id())


@router.get("/{order_id}/invoices")
def get_invoice_overview_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return invoice summaries and records for current student's orders."""
    return success_response(get_student_invoice_overview(db, current_student, order_id), get_request_id())


@router.post("/{order_id}/invoices/apply")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="CREATE",
    action="student:service:invoice:apply",
    default_content="学员提交开票申请",
    source="WEB_STUDENT",
)
def submit_invoice_application_route(
    order_id: int,
    payload: StudentInvoiceApplyRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Submit one student-side invoice application to backend approval."""
    return success_response(submit_student_invoice_application(db, current_student, order_id, payload), get_request_id(), status_code=201)


@router.post("/{order_id}/invoices/{request_id}/resubmit")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="UPDATE",
    action="student:service:invoice:resubmit",
    default_content="学员修改后重新提交开票申请",
    source="WEB_STUDENT",
)
def resubmit_invoice_application_route(
    order_id: int,
    request_id: int,
    payload: StudentInvoiceApplyRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Resubmit a rejected student-side invoice request without changing its request number."""
    return success_response(resubmit_student_invoice_application(db, current_student, order_id, request_id, payload), get_request_id())


@router.get("/invoices/overview")
def get_invoice_overview_current_student_route(
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return invoice summaries and records for the current student."""
    return success_response(get_student_invoice_overview(db, current_student), get_request_id())
