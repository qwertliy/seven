from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log, set_audit_content, set_audit_diff, set_audit_target
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.ai_phone_customer_crm_delivery import deliver_ai_phone_customers_to_crm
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


@router.post("/sync-crm")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="SYNC",
    action="ai-phone:customer:sync-crm",
    default_content="同步AI客户到CRM",
    is_sensitive=True,
)
def sync_customers_to_crm_route(
    payload: dict[str, object] | None = Body(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer:sync-crm")),
):
    """Deliver AI phone customers and follow records to CRM."""
    raw_ids = (payload or {}).get("customerIds")
    customer_ids = [int(item) for item in raw_ids] if isinstance(raw_ids, list) else None
    result = deliver_ai_phone_customers_to_crm(db, customer_ids=customer_ids, operator_id=current_user.id)
    db.commit()
    set_audit_target("ai_phone_customer", customer_ids[0] if customer_ids else None, "AI客户CRM同步")
    set_audit_content(
        "同步AI客户到CRM："
        f"目标{result.get('targetCount', 0)}个，"
        f"新增客户{result.get('customerCreatedCount', 0)}个，"
        f"新增跟进{result.get('followCreatedCount', 0)}条"
    )
    set_audit_diff({"request": {"customerIds": customer_ids}, "result": result})
    return success_response(result, get_request_id())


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
