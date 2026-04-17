from collections import defaultdict
from collections.abc import Sequence

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedDepartment, UnifiedUser
from app.schemas.admin_manage import DepartmentCreateRequest, DepartmentUpdateRequest
from app.services.admin import create_department, delete_department, update_department

router = APIRouter()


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
def delete_department_route(
    dept_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:department:delete")),
):
    delete_department(db, dept_id)
    return success_response({"deleted": True}, get_request_id())
