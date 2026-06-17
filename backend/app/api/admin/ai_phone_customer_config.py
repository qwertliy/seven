from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.ai_phone_customer_config import (
    list_ai_phone_customer_channels,
    list_ai_phone_customer_groups,
    list_ai_phone_customer_lifecycle_groups,
    list_ai_phone_customer_tags,
    sync_ai_phone_customer_channels,
    sync_ai_phone_customer_groups,
    sync_ai_phone_customer_lifecycle_groups,
    sync_ai_phone_customer_tags,
)

router = APIRouter(prefix="/ai-phone/customer-config")


@router.get("/lifecycles")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:customer-lifecycle:view",
    default_content="查看AI客户生命周期管理",
    is_sensitive=True,
    record_query=True,
)
def list_customer_lifecycle_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-lifecycle:view")),
):
    """List AI phone customer lifecycle groups."""
    return success_response(list_ai_phone_customer_lifecycle_groups(db), get_request_id())


@router.post("/lifecycles/sync")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="SYNC",
    action="ai-phone:customer-lifecycle:sync",
    default_content="同步AI客户生命周期",
    is_sensitive=True,
)
def sync_customer_lifecycle_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-lifecycle:sync")),
):
    """Sync AI phone customer lifecycle groups."""
    data = sync_ai_phone_customer_lifecycle_groups(db, operator_id=current_user.id)
    db.commit()
    return success_response(data, get_request_id())


@router.get("/groups")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:customer-group:view",
    default_content="查看AI客户分组管理",
    is_sensitive=True,
    record_query=True,
)
def list_customer_group_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-group:view")),
):
    """List AI phone customer intention groups."""
    return success_response(list_ai_phone_customer_groups(db, page=page, page_size=page_size), get_request_id())


@router.post("/groups/sync")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="SYNC",
    action="ai-phone:customer-group:sync",
    default_content="同步AI客户分组",
    is_sensitive=True,
)
def sync_customer_group_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-group:sync")),
):
    """Sync AI phone customer intention groups."""
    data = sync_ai_phone_customer_groups(db, page=page, page_size=page_size, operator_id=current_user.id)
    db.commit()
    return success_response(data, get_request_id())


@router.get("/channels")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:customer-channel:view",
    default_content="查看AI客户渠道管理",
    is_sensitive=True,
    record_query=True,
)
def list_customer_channel_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-channel:view")),
):
    """List AI phone customer source channels."""
    return success_response(list_ai_phone_customer_channels(db, page=page, page_size=page_size), get_request_id())


@router.post("/channels/sync")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="SYNC",
    action="ai-phone:customer-channel:sync",
    default_content="同步AI客户渠道",
    is_sensitive=True,
)
def sync_customer_channel_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-channel:sync")),
):
    """Sync AI phone customer source channels."""
    data = sync_ai_phone_customer_channels(db, page=page, page_size=page_size, operator_id=current_user.id)
    db.commit()
    return success_response(data, get_request_id())


@router.get("/tags")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:customer-tag:view",
    default_content="查看AI客户标签管理",
    is_sensitive=True,
    record_query=True,
)
def list_customer_tag_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-tag:view")),
):
    """List AI phone customer tags."""
    return success_response(list_ai_phone_customer_tags(db, page=page, page_size=page_size), get_request_id())


@router.post("/tags/sync")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="SYNC",
    action="ai-phone:customer-tag:sync",
    default_content="同步AI客户标签",
    is_sensitive=True,
)
def sync_customer_tag_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-tag:sync")),
):
    """Sync AI phone customer tags."""
    data = sync_ai_phone_customer_tags(db, page=page, page_size=page_size, operator_id=current_user.id)
    db.commit()
    return success_response(data, get_request_id())
