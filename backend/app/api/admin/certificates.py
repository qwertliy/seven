from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.certificates import (
    CertificateCreateRequest,
    CertificateUpdateRequest,
    StatusUpdateRequest,
)
from app.services.certificates import (
    create_certificate,
    get_certificate_detail as get_certificate_detail_service,
    list_certificate_options,
    list_certificates as list_certificates_service,
    serialize_certificate,
    update_certificate,
    update_certificate_status,
)

router = APIRouter()


@router.get("/certificates")
def list_certificates(
    keyword: str | None = Query(default=None),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List certificate records with pagination and scope filters."""
    rows, total = list_certificates_service(
        db,
        keyword=keyword,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        status=status,
        page=page,
        page_size=page_size,
    )
    items = [
        serialize_certificate(certificate, work_type_name, work_level_name, work_direction_name)
        for certificate, work_type_name, work_level_name, work_direction_name in rows
    ]
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total},
        get_request_id(),
    )


@router.get("/certificates/{certificate_id}")
def get_certificate_detail_route(
    certificate_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Fetch a single certificate detail record."""
    certificate, work_type_name, work_level_name, work_direction_name = get_certificate_detail_service(
        db,
        certificate_id,
    )
    return success_response(
        serialize_certificate(certificate, work_type_name, work_level_name, work_direction_name),
        get_request_id(),
    )


@router.post("/certificates")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="CREATE",
    action="education:certificate:create",
    default_content="新增证书",
)
def create_certificate_route(
    payload: CertificateCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("certificate:create")),
):
    """Create a certificate record."""
    certificate = create_certificate(db, payload)
    detail_row = get_certificate_detail_service(db, certificate.id)
    certificate, work_type_name, work_level_name, work_direction_name = detail_row
    return success_response(
        serialize_certificate(
            certificate,
            work_type_name,
            work_level_name,
            work_direction_name,
        ),
        get_request_id(),
        status_code=201,
    )


@router.put("/certificates/{certificate_id}")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:certificate:update",
    default_content="修改证书",
)
def update_certificate_route(
    certificate_id: int,
    payload: CertificateUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("certificate:update")),
):
    """Update a certificate record."""
    certificate = update_certificate(db, certificate_id, payload)
    detail_row = get_certificate_detail_service(db, certificate.id)
    certificate, work_type_name, work_level_name, work_direction_name = detail_row
    return success_response(
        serialize_certificate(
            certificate,
            work_type_name,
            work_level_name,
            work_direction_name,
        ),
        get_request_id(),
    )


@router.put("/certificates/{certificate_id}/status")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:certificate:update-status",
    default_content="修改证书状态",
)
def update_certificate_status_route(
    certificate_id: int,
    payload: StatusUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("certificate:update")),
):
    """Update the status of a certificate record."""
    certificate = update_certificate_status(db, certificate_id, payload)
    detail_row = get_certificate_detail_service(db, certificate.id)
    certificate, work_type_name, work_level_name, work_direction_name = detail_row
    return success_response(
        serialize_certificate(
            certificate,
            work_type_name,
            work_level_name,
            work_direction_name,
        ),
        get_request_id(),
    )


@router.get("/certificate-options")
def get_certificate_options(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return active certificate options for downstream forms."""
    return success_response(list_certificate_options(db), get_request_id())
