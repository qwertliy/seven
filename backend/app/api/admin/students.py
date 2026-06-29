from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_any_permission, require_permission
from app.core.exceptions import AppError
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.models.business import Student
from app.schemas.education_lifecycle import MaterialSubmissionSaveRequest
from app.schemas.student_portal import StudentBasicProfileRequest, StudentEducationCertificateOcrRequest, StudentIdCardOcrRequest
from app.schemas.students import (
    StudentChangeApplicationCreateRequest,
    StudentOrderSupplierAssignRequest,
    StudentSaveRequest,
    StudentUpdateRequest,
)
from app.services.education_lifecycle import get_student_material_context, save_student_material_context
from app.services.student_portal import (
    run_student_education_certificate_ocr,
    run_student_id_card_ocr,
    save_student_basic_profile,
    serialize_student_basic_profile,
)
from app.services.crm import _get_scope_user_ids
from app.services.students import (
    assign_student_order_suppliers,
    create_student,
    get_student_detail,
    list_student_order_supplier_assignable,
    list_student_orders,
    list_students,
    update_student,
    _can_access_student,
    _can_access_student_by_related_order,
)
from app.services.student_change_applications import (
    create_student_change_application,
    get_student_change_application_detail,
    list_student_change_applications,
)


router = APIRouter()


@router.get("/students")
def list_students_route(
    keyword: str | None = Query(default=None, max_length=100),
    student_status: str | None = Query(default=None, alias="studentStatus", max_length=32),
    teacher_id: int | None = Query(default=None, alias="teacherId"),
    product_id: int | None = Query(default=None, alias="productId"),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    enrolled_start: str | None = Query(default=None, alias="enrolledStart", max_length=64),
    enrolled_end: str | None = Query(default=None, alias="enrolledEnd", max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:view")),
):
    """List student master records with server-side filters and pagination."""
    items, total, stats = list_students(
        db,
        current_user,
        keyword=keyword,
        student_status=student_status,
        teacher_id=teacher_id,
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


@router.get("/student-orders")
def list_student_orders_route(
    keyword: str | None = Query(default=None, max_length=100),
    teacher_id: int | None = Query(default=None, alias="teacherId"),
    product_id: int | None = Query(default=None, alias="productId"),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    effective_start: str | None = Query(default=None, alias="effectiveStart", max_length=64),
    effective_end: str | None = Query(default=None, alias="effectiveEnd", max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-order:view")),
):
    """List effective student orders with server-side filters and pagination."""
    items, total, stats = list_student_orders(
        db,
        current_user,
        keyword=keyword,
        teacher_id=teacher_id,
        product_id=product_id,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        effective_start=effective_start,
        effective_end=effective_end,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/student-orders/supplier-assignable")
def list_student_order_supplier_assignable_route(
    keyword: str | None = Query(default=None, max_length=100),
    product_id: int | None = Query(default=None, alias="productId", ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-order:supplier-assign")),
):
    """List student orders that can be assigned to supplier product prices."""
    return success_response(
        list_student_order_supplier_assignable(
            db,
            current_user,
            keyword=keyword,
            product_id=product_id,
            page=page,
            page_size=page_size,
        ),
        get_request_id(),
    )


@router.post("/student-orders/supplier-assign")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:student-order:supplier-assign",
    default_content="分配订单供应商",
)
def assign_student_order_suppliers_route(
    payload: StudentOrderSupplierAssignRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-order:supplier-assign")),
):
    """Assign supplier product prices to selected student orders."""
    return success_response(assign_student_order_suppliers(db, current_user, payload), get_request_id())


@router.get("/students/{student_id}")
@audit_log(
    module="education",
    module_name="学员管理",
    operation_type="VIEW",
    action="education:course-study-record:view",
    default_content="查看学员详情和学习记录",
    is_sensitive=True,
)
def get_student_detail_route(
    student_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:detail")),
):
    """Fetch one student detail page payload."""
    return success_response(get_student_detail(db, current_user, student_id), get_request_id())


@router.get("/students/{student_id}/basic-profile")
def get_student_basic_profile_route(
    student_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:detail")),
):
    """Fetch one student's basic identity profile payload."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student:menu")
    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("STUDENT-NOT-FOUND", "学员不存在", 404)
    if not _can_access_student(student, visible_user_ids) and not _can_access_student_by_related_order(db, student.id, visible_user_ids):
        raise AppError("STUDENT-FORBIDDEN", "无权查看该学员", 403)
    return success_response(serialize_student_basic_profile(student), get_request_id())


@router.put("/students/{student_id}/basic-profile")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:student:update",
    default_content="编辑学员基础资料",
    is_sensitive=True,
)
def save_student_basic_profile_route(
    student_id: int,
    payload: StudentBasicProfileRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:update")),
):
    """Save one student's basic identity profile."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student:menu")
    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("STUDENT-NOT-FOUND", "学员不存在", 404)
    if not _can_access_student(student, visible_user_ids) and not _can_access_student_by_related_order(db, student.id, visible_user_ids):
        raise AppError("STUDENT-FORBIDDEN", "无权编辑该学员", 403)
    return success_response(save_student_basic_profile(db, student, payload), get_request_id())


@router.put("/students/{student_id}")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:student:update",
    default_content="编辑学员信息",
    is_sensitive=True,
)
def update_student_route(
    student_id: int,
    payload: StudentUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:update")),
):
    """Submit student edit as approval flow is required for direct profile changes."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student:menu")
    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("STUDENT-NOT-FOUND", "学员不存在", 404)
    if not _can_access_student(student, visible_user_ids) and not _can_access_student_by_related_order(db, student.id, visible_user_ids):
        raise AppError("STUDENT-FORBIDDEN", "无权编辑该学员", 403)
    raise AppError("STUDENT-EDIT-APPROVAL-ONLY", "学员信息修改请通过提交审批完成", 400)


@router.post("/students/{student_id}/id-card-ocr")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="OCR",
    action="education:student:id-card-ocr",
    default_content="触发学员身份证OCR",
    is_sensitive=True,
)
def run_student_id_card_ocr_route(
    student_id: int,
    payload: StudentIdCardOcrRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:id-card-ocr")),
):
    """Run one student's ID-card OCR and persist recognized fields."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student:menu")
    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("STUDENT-NOT-FOUND", "学员不存在", 404)
    if not _can_access_student(student, visible_user_ids) and not _can_access_student_by_related_order(db, student.id, visible_user_ids):
        raise AppError("STUDENT-FORBIDDEN", "无权操作该学员", 403)
    return success_response(run_student_id_card_ocr(db, student, payload), get_request_id())


@router.post("/students/{student_id}/education-certificate-ocr")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="OCR",
    action="education:student:education-certificate-ocr",
    default_content="触发学员学历证明OCR",
    is_sensitive=True,
)
def run_student_education_certificate_ocr_route(
    student_id: int,
    payload: StudentEducationCertificateOcrRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:education-certificate-ocr")),
):
    """Run one student's education-certificate OCR and persist recognized fields."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student:menu")
    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("STUDENT-NOT-FOUND", "学员不存在", 404)
    if not _can_access_student(student, visible_user_ids) and not _can_access_student_by_related_order(db, student.id, visible_user_ids):
        raise AppError("STUDENT-FORBIDDEN", "无权操作该学员", 403)
    return success_response(run_student_education_certificate_ocr(db, student, payload), get_request_id())


@router.get("/students/{student_id}/materials")
def get_student_materials_route(
    student_id: int,
    order_id: int | None = Query(default=None, alias="orderId"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("education:student:detail", "education:student:material:update", "crm:c-deal:material:update")),
):
    """Fetch the material template and submitted values for one student."""
    return success_response(get_student_material_context(db, current_user, student_id, order_id=order_id), get_request_id())


@router.post("/students/{student_id}/materials")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:student:material:update",
    default_content="保存学员资料",
)
def save_student_materials_route(
    student_id: int,
    payload: MaterialSubmissionSaveRequest,
    order_id: int | None = Query(default=None, alias="orderId"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("education:student:material:update", "crm:c-deal:material:update")),
):
    """Save material submissions from the student list entry."""
    return success_response(save_student_material_context(db, current_user, student_id, payload, order_id=order_id), get_request_id())


@router.post("/students")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="CREATE",
    action="education:student:create",
    default_content="新增学员",
)
def create_student_route(
    payload: StudentSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:create")),
):
    """Create one student master profile."""
    return success_response(create_student(db, current_user, payload), get_request_id(), status_code=201)


@router.put("/students/{student_id}")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:student:update",
    default_content="编辑学员",
)
def update_student_route(
    student_id: int,
    payload: StudentUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:update")),
):
    """Update one student master profile."""
    return success_response(update_student(db, current_user, student_id, payload), get_request_id())


@router.post("/students/{student_id}/change-applications")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="CREATE",
    action="education:student:change-apply",
    default_content="提交学员信息变更审批",
)
def create_student_change_application_route(
    student_id: int,
    payload: StudentChangeApplicationCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:change-apply")),
):
    """Submit one student profile change application."""
    return success_response(create_student_change_application(db, current_user, student_id, payload), get_request_id(), status_code=201)


@router.get("/students/{student_id}/change-applications")
def list_student_change_applications_route(
    student_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:change-history")),
):
    """List student profile change application history."""
    items, total = list_student_change_applications(db, current_user, student_id, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/student-change-applications/{application_id}")
def get_student_change_application_detail_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student:change-history")),
):
    """Fetch one student profile change application."""
    return success_response(get_student_change_application_detail(db, current_user, application_id), get_request_id())
