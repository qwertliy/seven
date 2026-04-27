from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.exceptions import AppError
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.storage import FileAccessUrlRequest, UploadCredentialRequest
from app.services.crm import assert_bidding_file_access
from app.services.storage import create_private_access_url, create_upload_credential

router = APIRouter()


@router.post("/storage/upload-credential")
def create_upload_credential_route(
    payload: UploadCredentialRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("storage:upload")),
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
def create_file_access_url_route(
    payload: FileAccessUrlRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("storage:upload")),
):
    """Create one short-lived URL for reading a Qiniu file."""
    visibility = payload.visibility.strip().upper()
    if visibility != "PUBLIC" and (not payload.biz_type or not payload.biz_id):
        raise AppError("STORAGE-FILE-CONTEXT-001", "私有文件访问必须提供业务上下文", 400)
    if payload.biz_type == "crm/bidding" and payload.biz_id:
        assert_bidding_file_access(db, payload.biz_id, payload.key, current_user)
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
