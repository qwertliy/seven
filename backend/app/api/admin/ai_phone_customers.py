from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.ai_phone_customers import (
    get_ai_phone_customer_detail,
    list_ai_phone_customer_departments,
    list_ai_phone_customers,
)

router = APIRouter(prefix="/ai-phone/customers")


@router.get("/departments")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:customer:list",
    default_content="查看AI客户组织架构",
    is_sensitive=True,
    record_query=True,
)
def list_customer_departments_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer:list")),
):
    """Return cached AI phone departments for customer filters."""
    return success_response({"items": list_ai_phone_customer_departments(db)}, get_request_id())


@router.get("")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:customer:list",
    default_content="查看AI客户列表",
    is_sensitive=True,
    record_query=True,
)
def list_customers_route(
    keyword: str | None = Query(None, max_length=80),
    department_external_id: str | None = Query(None, alias="departmentExternalId", max_length=128),
    employee_name: str | None = Query(None, alias="employeeName", max_length=128),
    owner_keyword: str | None = Query(None, alias="ownerKeyword", max_length=128),
    creator_keyword: str | None = Query(None, alias="creatorKeyword", max_length=128),
    customer_status: str | None = Query(None, alias="customerStatus", max_length=64),
    tag: str | None = Query(None, max_length=64),
    source: str | None = Query(None, max_length=128),
    start_time: str | None = Query(None, alias="startTime", max_length=32),
    end_time: str | None = Query(None, alias="endTime", max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer:list")),
):
    """List local AI phone customers."""
    data = list_ai_phone_customers(
        db,
        keyword=keyword,
        department_external_id=department_external_id,
        employee_name=employee_name,
        owner_keyword=owner_keyword,
        creator_keyword=creator_keyword,
        customer_status=customer_status,
        tag=tag,
        source=source,
        start_time=start_time,
        end_time=end_time,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())


@router.get("/{customer_id}")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:customer:detail",
    default_content="查看AI客户详情",
    is_sensitive=True,
    record_query=True,
)
def get_customer_detail_route(
    customer_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer:detail")),
):
    """Return one AI phone customer detail."""
    return success_response(get_ai_phone_customer_detail(db, customer_id), get_request_id())
