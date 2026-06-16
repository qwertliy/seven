from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.ai_phone_customer_fields import (
    delete_ai_phone_customer_field,
    get_ai_phone_customer_field_detail,
    list_ai_phone_customer_fields,
    sync_ai_phone_customer_fields,
    update_ai_phone_customer_field,
)

router = APIRouter(prefix="/ai-phone/customer-fields")


class CustomerFieldOptionRequest(BaseModel):
    """AI phone customer field option payload."""

    label: str = Field(min_length=1, max_length=200)
    value: str | None = Field(default=None, max_length=200)


class CustomerFieldUpdateRequest(BaseModel):
    """AI phone customer field update payload."""

    field_name: str = Field(alias="fieldName", min_length=1, max_length=128)
    input_type: int = Field(alias="inputType", ge=1, le=99)
    field_type: str | None = Field(default=None, alias="fieldType", max_length=64)
    item_enums: list[CustomerFieldOptionRequest] = Field(default_factory=list, alias="itemEnums", max_length=100)
    required: bool = False
    enable: bool = True
    remark: str | None = Field(default=None, max_length=1000)


@router.get("")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:customer-field:view",
    default_content="查看AI客户参数配置",
    is_sensitive=True,
    record_query=True,
)
def list_customer_fields_route(
    keyword: str | None = Query(None, max_length=80),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-field:view")),
):
    """List cached AI phone customer field definitions."""
    return success_response(
        list_ai_phone_customer_fields(db, keyword=keyword, page=page, page_size=page_size),
        get_request_id(),
    )


@router.get("/{field_id}")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:customer-field:detail",
    default_content="查看AI客户参数字段详情",
    is_sensitive=True,
    record_query=True,
)
def get_customer_field_detail_route(
    field_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-field:view")),
):
    """Return one AI phone customer field detail."""
    return success_response(get_ai_phone_customer_field_detail(db, field_id, current_user.id), get_request_id())


@router.post("/sync")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="SYNC",
    action="ai-phone:customer-field:sync",
    default_content="同步AI客户参数配置",
    is_sensitive=True,
)
def sync_customer_fields_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-field:sync")),
):
    """Sync AI phone customer field definitions from the third-party API."""
    result = sync_ai_phone_customer_fields(db, operator_id=current_user.id)
    db.commit()
    return success_response(result, get_request_id())


@router.put("/{field_id}")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="UPDATE",
    action="ai-phone:customer-field:update",
    default_content="编辑AI客户参数字段",
    is_sensitive=True,
)
def update_customer_field_route(
    field_id: int,
    payload: CustomerFieldUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-field:update")),
):
    """Update one AI phone customer field."""
    data = update_ai_phone_customer_field(db, field_id, payload.model_dump(by_alias=True), current_user.id)
    db.commit()
    return success_response(data, get_request_id())


@router.delete("/{field_id}")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="DELETE",
    action="ai-phone:customer-field:delete",
    default_content="删除AI客户参数字段",
    is_sensitive=True,
)
def delete_customer_field_route(
    field_id: int,
    payload: dict[str, Any] | None = Body(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:customer-field:delete")),
):
    """Delete one AI phone customer field."""
    data = delete_ai_phone_customer_field(db, field_id, current_user.id)
    db.commit()
    return success_response(data, get_request_id())
