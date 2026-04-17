from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedCompany, UnifiedUser
from app.schemas.admin_manage import CompanyCreateRequest, CompanyUpdateRequest
from app.services.admin import create_company, delete_company, update_company

router = APIRouter()


def _serialize_company(item: UnifiedCompany) -> dict:
    return {
        "id": item.id,
        "code": item.code,
        "name": item.name,
        "shortName": item.short_name,
        "creditCode": item.credit_code,
        "legalPerson": item.legal_person,
        "contactPhone": item.contact_phone,
        "address": item.address,
        "logoUrl": item.logo_url,
        "status": item.status,
        "remark": item.remark,
    }


@router.get("/companies")
def list_companies(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    companies = (
        db.query(UnifiedCompany)
        .filter(UnifiedCompany.is_deleted.is_(False))
        .order_by(UnifiedCompany.name.asc(), UnifiedCompany.id.asc())
        .all()
    )
    return success_response([_serialize_company(item) for item in companies], get_request_id())


@router.post("/companies")
def create_company_route(
    payload: CompanyCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:department:create")),
):
    company = create_company(db, payload)
    return success_response(_serialize_company(company), get_request_id(), status_code=201)


@router.put("/companies/{company_id}")
def update_company_route(
    company_id: int,
    payload: CompanyUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:department:update")),
):
    company = update_company(db, company_id, payload)
    return success_response(_serialize_company(company), get_request_id())


@router.delete("/companies/{company_id}")
def delete_company_route(
    company_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:department:delete")),
):
    delete_company(db, company_id)
    return success_response({"deleted": True}, get_request_id())
