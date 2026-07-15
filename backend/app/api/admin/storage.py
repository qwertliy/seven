from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user
from app.core.exceptions import AppError
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.storage import FileAccessUrlRequest, FilePreviewHtmlRequest, UploadCredentialRequest
from app.services.c_order_refunds import assert_refund_file_access
from app.services.booking import assert_teaching_plan_sign_sheet_file_access
from app.services.crm import assert_bidding_file_access, assert_contract_file_access
from app.services.crm_c import assert_c_service_first_file_access
from app.services.education_lifecycle import assert_student_material_file_access
from app.services.finance import assert_invoice_file_access, assert_rebate_file_access
from app.services.storage import create_private_access_url, create_upload_credential, create_word_preview_html

router = APIRouter()


@router.post("/storage/upload-credential")
def create_upload_credential_route(
    payload: UploadCredentialRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Create one Qiniu direct-upload credential."""
    _ = db
    _ = current_user
    return success_response(
        create_upload_credential(
            filename=payload.filename,
            biz_type=payload.biz_type,
            visibility=payload.visibility,
        ),
        get_request_id(),
    )


@router.post("/storage/access-url")
@audit_log(
    module="storage",
    module_name="文件存储",
    operation_type="FILE_ACCESS",
    action="storage:access-url",
    default_content="获取私有文件访问地址",
    is_sensitive=True,
)
def create_file_access_url_route(
    payload: FileAccessUrlRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Create one short-lived URL for reading a Qiniu file."""
    visibility = payload.visibility.strip().upper()
    if visibility != "PUBLIC" and (not payload.biz_type or not payload.biz_id):
        raise AppError("STORAGE-FILE-CONTEXT-001", "私有文件访问必须提供业务上下文", 400)
    if payload.biz_type == "crm/bidding" and payload.biz_id:
        assert_bidding_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "crm_contract" and payload.biz_id:
        assert_contract_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "finance_rebate" and payload.biz_id:
        assert_rebate_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "finance_invoice" and payload.biz_id:
        assert_invoice_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "finance_refund" and payload.biz_id:
        assert_refund_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "crm_c_service_first" and payload.biz_id:
        assert_c_service_first_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "education/teaching-plan/sign-sheet" and payload.biz_id:
        assert_teaching_plan_sign_sheet_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "education/student-material" and payload.biz_id:
        assert_student_material_file_access(db, current_user, payload.biz_id, payload.key)
    elif visibility != "PUBLIC":
        raise AppError("STORAGE-FILE-CONTEXT-002", "当前业务文件暂未接入访问校验", 400)
    return success_response(
        create_private_access_url(
            key=payload.key,
            visibility=payload.visibility,
            expires_seconds=payload.expires_seconds,
        ),
        get_request_id(),
    )


@router.post("/storage/preview-html")
def create_file_preview_html_route(
    payload: FilePreviewHtmlRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Create one HTML preview page for private Word files."""
    visibility = payload.visibility.strip().upper()
    if visibility != "PRIVATE":
        raise AppError("STORAGE-DOC-PREVIEW-003", "仅私有Word文件需要生成在线预览", 400)
    suffix = (payload.filename or payload.key or "").lower()
    if suffix.endswith(".doc") and not suffix.endswith(".docx"):
        raise AppError("STORAGE-DOC-PREVIEW-004", "当前仅支持DOCX在线预览，请下载DOC文件查看", 400)
    if not payload.biz_type or not payload.biz_id:
        raise AppError("STORAGE-FILE-CONTEXT-001", "私有文件访问必须提供业务上下文", 400)
    if payload.biz_type == "crm/bidding":
        assert_bidding_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "crm_contract":
        assert_contract_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "finance_rebate":
        assert_rebate_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "finance_invoice":
        assert_invoice_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "finance_refund":
        assert_refund_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "crm_c_service_first":
        assert_c_service_first_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "education/teaching-plan/sign-sheet":
        assert_teaching_plan_sign_sheet_file_access(db, payload.biz_id, payload.key, current_user)
    elif payload.biz_type == "education/student-material":
        assert_student_material_file_access(db, current_user, payload.biz_id, payload.key)
    else:
        raise AppError("STORAGE-FILE-CONTEXT-002", "当前业务文件暂未接入访问校验", 400)
    file_url = create_private_access_url(
        key=payload.key,
        visibility=payload.visibility,
        expires_seconds=payload.expires_seconds,
    )["url"]
    html = create_word_preview_html(file_url=file_url, filename=payload.filename)
    return HTMLResponse(content=html, status_code=200)
