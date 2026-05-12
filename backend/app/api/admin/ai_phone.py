from fastapi import APIRouter, Depends, Query

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.ai_phone import list_bound_enterprise_users
from sqlalchemy.orm import Session

router = APIRouter(prefix="/ai-phone")


@router.get("/employees")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:employee:list",
    default_content="查看AI手机员工列表",
    is_sensitive=True,
    record_query=True,
)
def list_ai_phone_employees_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
    keyword: str | None = Query(None, max_length=80),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:employee:list")),
):
    """List AI phone employees from Gankao SCRM."""
    data = list_bound_enterprise_users(db, page=page, page_size=page_size, keyword=keyword)
    return success_response(data, get_request_id())
