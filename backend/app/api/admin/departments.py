from collections import defaultdict
from collections.abc import Sequence

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_any_permission, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedCompany, UnifiedDepartment, UnifiedUser
from app.schemas.booking import EducationSiteCreateRequest, EducationSiteUpdateRequest
from app.schemas.admin_manage import DepartmentCreateRequest, DepartmentUpdateRequest
from app.services.booking import create_site, delete_site, list_site_options, list_sites, resolve_default_site_for_user, serialize_site, update_site
from app.services.admin import create_department, delete_department, update_department

router = APIRouter()


@router.get("/auth/current-organization")
def get_current_organization_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return current user's organization context."""
    department = None
    company = None
    if current_user.department_id:
        department = (
            db.query(UnifiedDepartment)
            .filter(UnifiedDepartment.id == current_user.department_id, UnifiedDepartment.is_deleted.is_(False))
            .first()
        )
    site = resolve_default_site_for_user(db, current_user)
    company_id = site.company_id or (department.company_id if department else None)
    if company_id:
        company = (
            db.query(UnifiedCompany)
            .filter(UnifiedCompany.id == company_id, UnifiedCompany.is_deleted.is_(False))
            .first()
        )
    return success_response(
        {
            "companyId": company.id if company else company_id,
            "companyName": company.name if company else site.company_name_snapshot,
            "siteId": site.id,
            "siteName": site.site_name,
            "departmentId": department.id if department else None,
            "departmentName": department.name if department else None,
        },
        get_request_id(),
    )


def _build_department_leader_id_fallbacks(
    departments: Sequence[UnifiedDepartment],
    users: Sequence[UnifiedUser],
) -> dict[int, int]:
    users_by_real_name: dict[str, list[UnifiedUser]] = defaultdict(list)
    for user in users:
        if user.real_name:
            users_by_real_name[user.real_name.strip()].append(user)

    fallback_ids: dict[int, int] = {}
    for department in departments:
        if department.id is None or department.leader_user_id is not None or not department.leader:
            continue

        matched_users = users_by_real_name.get(department.leader.strip(), [])
        if len(matched_users) == 1:
            fallback_ids[department.id] = matched_users[0].id

    return fallback_ids


@router.get("/departments")
def list_departments(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    departments = (
        db.query(UnifiedDepartment)
        .filter(UnifiedDepartment.is_deleted.is_(False))
        .order_by(
            UnifiedDepartment.company_id.asc(),
            UnifiedDepartment.parent_id.asc().nullsfirst(),
            UnifiedDepartment.sort.asc(),
            UnifiedDepartment.id.asc(),
        )
        .all()
    )
    leader_names = {
        item.leader.strip()
        for item in departments
        if item.leader_user_id is None and item.leader and item.leader.strip()
    }
    fallback_leader_ids: dict[int, int] = {}
    if leader_names:
        users = (
            db.query(UnifiedUser)
            .filter(
                UnifiedUser.real_name.in_(leader_names),
                UnifiedUser.is_deleted.is_(False),
                UnifiedUser.status == "ACTIVE",
            )
            .all()
        )
        fallback_leader_ids = _build_department_leader_id_fallbacks(departments, users)

    data = [
        {
            "id": item.id,
            "code": item.code,
            "name": item.name,
            "companyId": item.company_id,
            "siteId": item.site_id,
            "siteName": item.site_name_snapshot,
            "parentId": item.parent_id,
            "leader": item.leader,
            "leaderId": item.leader_user_id if item.leader_user_id is not None else fallback_leader_ids.get(item.id),
            "phone": item.phone,
            "sort": item.sort,
            "status": item.status,
            "remark": item.remark,
        }
        for item in departments
    ]
    return success_response(data, get_request_id())


@router.post("/departments")
@audit_log(module="auth", module_name="组织管理", operation_type="CREATE", action="auth:department:create", default_content="新增部门")
def create_department_route(
    payload: DepartmentCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:department:create")),
):
    dept = create_department(db, payload)
    data = {
        "id": dept.id,
        "code": dept.code,
        "name": dept.name,
        "companyId": dept.company_id,
        "siteId": dept.site_id,
        "siteName": dept.site_name_snapshot,
        "parentId": dept.parent_id,
        "leader": dept.leader,
        "leaderId": dept.leader_user_id,
        "phone": dept.phone,
        "sort": dept.sort,
        "status": dept.status,
        "remark": dept.remark,
    }
    return success_response(data, get_request_id(), status_code=201)


@router.put("/departments/{dept_id}")
@audit_log(module="auth", module_name="组织管理", operation_type="UPDATE", action="auth:department:update", default_content="修改部门")
def update_department_route(
    dept_id: int,
    payload: DepartmentUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:department:update")),
):
    dept = update_department(db, dept_id, payload)
    data = {
        "id": dept.id,
        "code": dept.code,
        "name": dept.name,
        "companyId": dept.company_id,
        "siteId": dept.site_id,
        "siteName": dept.site_name_snapshot,
        "parentId": dept.parent_id,
        "leader": dept.leader,
        "leaderId": dept.leader_user_id,
        "phone": dept.phone,
        "sort": dept.sort,
        "status": dept.status,
        "remark": dept.remark,
    }
    return success_response(data, get_request_id())


@router.delete("/departments/{dept_id}")
@audit_log(module="auth", module_name="组织管理", operation_type="DELETE", action="auth:department:delete", default_content="删除部门")
def delete_department_route(
    dept_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:department:delete")),
):
    delete_department(db, dept_id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/auth/sites")
def list_auth_sites_route(
    company_id: int | None = Query(default=None, alias="companyId"),
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("auth:site", "settings:site:menu")),
):
    """List organization sites with backend pagination."""
    rows, total = list_sites(db, company_id=company_id, keyword=keyword, status=status, page=page, page_size=page_size)
    return success_response({"items": [serialize_site(item) for item in rows], "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/auth/sites/options")
def list_auth_site_options_route(
    company_id: int | None = Query(default=None, alias="companyId"),
    keyword: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return active organization site options."""
    _ = current_user
    return success_response(list_site_options(db, company_id=company_id, keyword=keyword), get_request_id())


@router.post("/auth/sites")
@audit_log(module="auth", module_name="组织管理", operation_type="CREATE", action="auth:site:create", default_content="新增站点")
def create_auth_site_route(
    payload: EducationSiteCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("auth:site:create", "settings:site:create")),
):
    """Create one organization site."""
    return success_response(serialize_site(create_site(db, payload, current_user.id)), get_request_id(), status_code=201)


@router.put("/auth/sites/{site_id}")
@audit_log(module="auth", module_name="组织管理", operation_type="UPDATE", action="auth:site:update", default_content="修改站点")
def update_auth_site_route(
    site_id: int,
    payload: EducationSiteUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("auth:site:update", "settings:site:update")),
):
    """Update one organization site."""
    return success_response(serialize_site(update_site(db, site_id, payload, current_user.id)), get_request_id())


@router.delete("/auth/sites/{site_id}")
@audit_log(module="auth", module_name="组织管理", operation_type="DELETE", action="auth:site:delete", default_content="删除站点")
def delete_auth_site_route(
    site_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("auth:site:delete", "settings:site:delete")),
):
    """Delete one organization site."""
    delete_site(db, site_id, current_user.id)
    return success_response({"deleted": True}, get_request_id())
