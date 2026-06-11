from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_student
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.business import Student
from app.schemas.student_portal import StudentFileAccessUrlRequest, StudentUploadCredentialRequest
from app.services.student_portal import create_student_file_access_url, create_student_upload_credential

router = APIRouter(prefix="/storage")


@router.post("/upload-credential")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="UPLOAD_CREDENTIAL",
    action="student:storage:upload-credential",
    default_content="学员获取报名资料上传凭证",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def create_upload_credential_route(
    payload: StudentUploadCredentialRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Create a private upload credential for student materials."""
    return success_response(
        create_student_upload_credential(db, current_student, payload.filename, payload.field_code),
        get_request_id(),
    )


@router.post("/access-url")
@audit_log(
    module="student",
    module_name="学员端",
    operation_type="FILE_ACCESS",
    action="student:storage:access-url",
    default_content="学员访问报名资料文件",
    is_sensitive=True,
    source="WEB_STUDENT",
)
def create_access_url_route(
    payload: StudentFileAccessUrlRequest,
    db: Session = Depends(db_dependency),
    current_student: Student = Depends(get_current_student),
):
    """Create a short-lived access URL for one saved material file."""
    return success_response(
        create_student_file_access_url(
            db,
            current_student,
            payload.key,
            expires_seconds=payload.expires_seconds,
            field_code=payload.field_code,
        ),
        get_request_id(),
    )
