from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_student
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.business import Student
from app.schemas.student_portal import (
    StudentBasicProfileRequest,
    StudentEducationCertificateOcrRequest,
    StudentIdCardOcrRequest,
    StudentMaterialSaveRequest,
)
from app.services.student_portal import (
    run_student_education_certificate_ocr,
    run_student_id_card_ocr,
    save_student_basic_profile,
    serialize_student_basic_profile,
    get_student_materials,
    save_student_materials,
    validate_student_id_card_ocr,
    validate_student_education_certificate_ocr,
)

router = APIRouter(prefix="/profile")


@router.get("/basic")
def get_basic_profile_route(
    current_student: Student = Depends(get_current_student),
):
    """Return current student's basic identity profile."""
    return success_response(serialize_student_basic_profile(current_student), get_request_id())


@router.put("/basic")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="UPDATE",
    action="student:profile:basic:update",
    default_content="学员保存基础身份信息",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def save_basic_profile_route(
    payload: StudentBasicProfileRequest,
    order_id: int | None = Query(default=None, alias="orderId"),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Save current student's basic identity profile."""
    return success_response(save_student_basic_profile(db, current_student, payload, order_id), get_request_id())


@router.post("/id-card-ocr")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="OCR",
    action="student:profile:id-card-ocr",
    default_content="学员触发身份证 OCR",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def run_id_card_ocr_route(
    payload: StudentIdCardOcrRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Run current student's ID-card OCR."""
    return success_response(run_student_id_card_ocr(db, current_student, payload), get_request_id())


@router.post("/id-card-ocr/validate")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="OCR",
    action="student:profile:id-card-ocr:validate",
    default_content="学员校验身份证 OCR",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def validate_id_card_ocr_route(
    payload: StudentIdCardOcrRequest,
    current_student: Student = Depends(get_current_student),
):
    """Run current student's ID-card OCR validation without saving profile fields."""
    return success_response(validate_student_id_card_ocr(current_student, payload), get_request_id())


@router.post("/education-certificate-ocr")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="OCR",
    action="student:profile:education-certificate-ocr",
    default_content="学员触发学历证明 OCR",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def run_education_certificate_ocr_route(
    payload: StudentEducationCertificateOcrRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Run current student's education-certificate OCR."""
    return success_response(run_student_education_certificate_ocr(db, current_student, payload), get_request_id())


@router.post("/education-certificate-ocr/validate")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="OCR",
    action="student:profile:education-certificate-ocr:validate",
    default_content="学员校验学历证明 OCR",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def validate_education_certificate_ocr_route(
    payload: StudentEducationCertificateOcrRequest,
    current_student: Student = Depends(get_current_student),
):
    """Run current student's education-certificate OCR validation without saving profile fields."""
    return success_response(validate_student_education_certificate_ocr(current_student, payload), get_request_id())


@router.get("/materials")
def get_materials_route(
    order_id: int | None = Query(default=None, alias="orderId"),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Return current student's material template and submissions."""
    return success_response(get_student_materials(db, current_student, order_id), get_request_id())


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
    order_id: int | None = Query(default=None, alias="orderId"),
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Save current student's material submissions."""
    return success_response(save_student_materials(db, current_student, payload, order_id), get_request_id())
