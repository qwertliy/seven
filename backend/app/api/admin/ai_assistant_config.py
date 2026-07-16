from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.ai_assistant_config import (
    create_intent,
    get_ai_assistant_overview,
    list_actions,
    list_intents,
    list_knowledge_sources,
    update_action,
    update_global_config,
    update_intent,
    update_knowledge_source,
)


router = APIRouter(prefix="/ai-assistant/config")


class IntentConfigRequest(BaseModel):
    """AI intent create or update request payload."""

    intentCode: str = Field(..., min_length=2, max_length=128, pattern=r"^[a-z][a-z0-9_]*$")
    intentName: str = Field(..., min_length=2, max_length=128)
    applicableLine: str = Field(..., max_length=16)
    riskLevel: str = Field(..., max_length=16)
    requiresConfirmation: bool = False
    forceEscalate: bool = False
    autoThreshold: int = Field(default=80, ge=1, le=100)
    humanThreshold: int = Field(default=60, ge=0, le=99)
    escalationGroup: str = Field(default="edu", max_length=32)
    boundActions: list[str] = Field(default_factory=list, max_length=50)
    knowledgeScopes: list[str] = Field(default_factory=list, max_length=50)
    enabled: bool = True
    sortOrder: int = Field(default=0, ge=0, le=9999)
    remark: str | None = Field(default=None, max_length=500)


class ActionConfigRequest(BaseModel):
    """AI action whitelist update request payload."""

    actionName: str = Field(..., min_length=1, max_length=128)
    targetType: str = Field(..., min_length=1, max_length=64)
    actionType: str = Field(..., max_length=32)
    riskLevel: str = Field(..., max_length=16)
    requiresConfirmation: bool = False
    directExecute: bool = False
    executionRole: str = Field(..., min_length=1, max_length=255)
    endpoint: str | None = Field(default=None, max_length=500)
    enabled: bool = True
    remark: str | None = Field(default=None, max_length=500)


class KnowledgeSourceRequest(BaseModel):
    """AI knowledge source update request payload."""

    scopeDescription: str = Field(..., min_length=2, max_length=2000)
    isolationMode: str = Field(default="SUBJECT", max_length=32)
    hardRuleFirst: bool = True
    matchScoreThreshold: int = Field(default=60, ge=0, le=100)
    topK: int = Field(default=3, ge=1, le=20)
    escalationGroup: str = Field(default="edu", max_length=32)
    relatedIntents: list[str] = Field(default_factory=list, max_length=100)
    enabled: bool = True
    remark: str | None = Field(default=None, max_length=500)


class GlobalConfigRequest(BaseModel):
    """AI assistant global threshold update payload."""

    autoThreshold: int = Field(default=80, ge=1, le=100)
    humanThreshold: int = Field(default=60, ge=0, le=99)
    matchScoreThreshold: int = Field(default=60, ge=0, le=100)
    topK: int = Field(default=3, ge=1, le=20)
    disclaimer: str = Field(..., min_length=2, max_length=500)


@router.get("/overview")
def get_ai_assistant_overview_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-assistant:config:view")),
):
    """Return AI assistant configuration statistics."""
    _ = current_user
    return success_response(get_ai_assistant_overview(db), get_request_id())


@router.get("/intents")
def list_ai_intents_route(
    keyword: str | None = Query(default=None, max_length=100),
    applicable_line: str | None = Query(default=None, alias="applicableLine", max_length=16),
    risk_level: str | None = Query(default=None, alias="riskLevel", max_length=16),
    enabled: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-assistant:config:view")),
):
    """List AI intent configurations with backend pagination."""
    _ = current_user
    data = list_intents(
        db,
        keyword=keyword,
        applicable_line=applicable_line,
        risk_level=risk_level,
        enabled=enabled,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())


@router.get("/actions")
def list_ai_actions_route(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-assistant:config:view")),
):
    """List AI action whitelist configurations."""
    _ = current_user
    return success_response(list_actions(db, page=page, page_size=page_size), get_request_id())


@router.get("/knowledge-sources")
def list_ai_knowledge_sources_route(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-assistant:config:view")),
):
    """List AI knowledge source configurations."""
    _ = current_user
    return success_response(list_knowledge_sources(db, page=page, page_size=page_size), get_request_id())


@router.post("/intents")
@audit_log(
    module="ai_assistant",
    module_name="AI助理",
    operation_type="CREATE",
    action="ai-assistant:config:create",
    default_content="新增AI意图配置",
)
def create_ai_intent_route(
    payload: IntentConfigRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-assistant:config:create")),
):
    """Create one AI intent configuration."""
    return success_response(create_intent(db, payload.model_dump(), current_user), get_request_id(), status_code=201)


@router.put("/intents/{intent_id}")
@audit_log(
    module="ai_assistant",
    module_name="AI助理",
    operation_type="UPDATE",
    action="ai-assistant:config:update",
    default_content="修改AI意图配置",
)
def update_ai_intent_route(
    intent_id: int,
    payload: IntentConfigRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-assistant:config:update")),
):
    """Update one AI intent configuration."""
    return success_response(update_intent(db, intent_id, payload.model_dump(), current_user), get_request_id())


@router.put("/actions/{action_id}")
@audit_log(
    module="ai_assistant",
    module_name="AI助理",
    operation_type="UPDATE",
    action="ai-assistant:config:update",
    default_content="修改AI动作白名单",
)
def update_ai_action_route(
    action_id: int,
    payload: ActionConfigRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-assistant:config:update")),
):
    """Update one AI action whitelist configuration."""
    return success_response(update_action(db, action_id, payload.model_dump(), current_user), get_request_id())


@router.put("/knowledge-sources/{source_id}")
@audit_log(
    module="ai_assistant",
    module_name="AI助理",
    operation_type="UPDATE",
    action="ai-assistant:config:update",
    default_content="修改AI知识源配置",
)
def update_ai_knowledge_source_route(
    source_id: int,
    payload: KnowledgeSourceRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-assistant:config:update")),
):
    """Update one AI knowledge source configuration."""
    return success_response(update_knowledge_source(db, source_id, payload.model_dump(), current_user), get_request_id())


@router.put("/global")
@audit_log(
    module="ai_assistant",
    module_name="AI助理",
    operation_type="UPDATE",
    action="ai-assistant:config:update",
    default_content="修改AI助理全局阈值",
)
def update_ai_global_config_route(
    payload: GlobalConfigRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-assistant:config:update")),
):
    """Update global AI assistant confidence thresholds."""
    return success_response(update_global_config(db, payload.model_dump(), current_user), get_request_id())
