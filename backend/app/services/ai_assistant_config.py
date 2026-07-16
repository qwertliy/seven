from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.ai_assistant import AiActionWhitelist, AiIntentConfig, AiKnowledgeSource
from app.models.auth import SystemConfig, UnifiedUser


GLOBAL_CONFIG_KEY = "ai_assistant.global_thresholds"
DEFAULT_GLOBAL_CONFIG = {
    "autoThreshold": 80,
    "humanThreshold": 60,
    "matchScoreThreshold": 60,
    "topK": 3,
    "disclaimer": "AI 回复仅供参考，涉及退款/费用等会转人工客服处理。",
}
VALID_LINES = {"TOC", "TOB", "BOTH"}
VALID_RISKS = {"LOW", "MEDIUM", "HIGH"}
VALID_ACTION_TYPES = {"READ", "DRAFT", "WRITE", "HIGH_RISK"}
VALID_GROUPS = {"edu", "fin", "sales", "admin"}


def _serialize_timestamp(value: datetime | None) -> str | None:
    """Serialize one timestamp for an API response."""
    return value.isoformat() if value else None


def serialize_intent(row: AiIntentConfig) -> dict[str, Any]:
    """Serialize one intent configuration."""
    return {
        "id": row.id,
        "intentCode": row.intent_code,
        "intentName": row.intent_name,
        "applicableLine": row.applicable_line,
        "riskLevel": row.risk_level,
        "requiresConfirmation": row.requires_confirmation,
        "forceEscalate": row.force_escalate,
        "autoThreshold": row.auto_threshold,
        "humanThreshold": row.human_threshold,
        "escalationGroup": row.escalation_group,
        "boundActions": row.bound_actions or [],
        "knowledgeScopes": row.knowledge_scopes or [],
        "enabled": row.enabled,
        "sortOrder": row.sort_order,
        "remark": row.remark,
        "createdAt": _serialize_timestamp(row.created_at),
        "updatedAt": _serialize_timestamp(row.updated_at),
    }


def serialize_action(row: AiActionWhitelist) -> dict[str, Any]:
    """Serialize one action whitelist configuration."""
    return {
        "id": row.id,
        "actionCode": row.action_code,
        "actionName": row.action_name,
        "targetType": row.target_type,
        "actionType": row.action_type,
        "riskLevel": row.risk_level,
        "requiresConfirmation": row.requires_confirmation,
        "directExecute": row.direct_execute,
        "executionRole": row.execution_role,
        "endpoint": row.endpoint,
        "enabled": row.enabled,
        "sortOrder": row.sort_order,
        "remark": row.remark,
        "updatedAt": _serialize_timestamp(row.updated_at),
    }


def serialize_knowledge_source(row: AiKnowledgeSource) -> dict[str, Any]:
    """Serialize one knowledge source configuration."""
    return {
        "id": row.id,
        "bizCategory": row.biz_category,
        "scopeDescription": row.scope_description,
        "isolationMode": row.isolation_mode,
        "hardRuleFirst": row.hard_rule_first,
        "matchScoreThreshold": row.match_score_threshold,
        "topK": row.top_k,
        "escalationGroup": row.escalation_group,
        "relatedIntents": row.related_intents or [],
        "enabled": row.enabled,
        "sortOrder": row.sort_order,
        "remark": row.remark,
        "updatedAt": _serialize_timestamp(row.updated_at),
    }


def _global_config_row(db: Session) -> SystemConfig | None:
    """Return the persisted global AI assistant configuration row."""
    return db.query(SystemConfig).filter(SystemConfig.config_key == GLOBAL_CONFIG_KEY).first()


def get_global_config(db: Session) -> dict[str, Any]:
    """Return global AI assistant thresholds with defaults."""
    row = _global_config_row(db)
    if row is None:
        return dict(DEFAULT_GLOBAL_CONFIG)
    try:
        stored = json.loads(row.config_value)
    except (TypeError, json.JSONDecodeError):
        stored = {}
    return {**DEFAULT_GLOBAL_CONFIG, **stored}


def get_ai_assistant_overview(db: Session) -> dict[str, Any]:
    """Return statistics used by the AI assistant configuration page."""
    intents = db.query(AiIntentConfig)
    enabled_count = intents.filter(AiIntentConfig.enabled.is_(True)).count()
    action_rows = db.query(AiActionWhitelist.action_type).filter(AiActionWhitelist.enabled.is_(True)).all()
    action_type_counts = {key: 0 for key in VALID_ACTION_TYPES}
    for (action_type,) in action_rows:
        if action_type in action_type_counts:
            action_type_counts[action_type] += 1
    global_config = get_global_config(db)
    return {
        "intentCount": intents.count(),
        "configuredIntentCount": intents.filter(AiIntentConfig.force_escalate.is_(False)).count(),
        "enabledIntentCount": enabled_count,
        "enabledConfiguredIntentCount": intents.filter(
            AiIntentConfig.force_escalate.is_(False), AiIntentConfig.enabled.is_(True)
        ).count(),
        "forcedEscalationCount": intents.filter(AiIntentConfig.force_escalate.is_(True)).count(),
        "actionCount": len(action_rows),
        "actionTypeCounts": action_type_counts,
        "knowledgeSourceCount": db.query(AiKnowledgeSource).count(),
        "globalConfig": global_config,
    }


def list_intents(
    db: Session,
    *,
    keyword: str | None,
    applicable_line: str | None,
    risk_level: str | None,
    enabled: bool | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """List AI intent configurations with backend filtering and pagination."""
    query = db.query(AiIntentConfig)
    normalized_keyword = str(keyword or "").strip()
    if normalized_keyword:
        pattern = f"%{normalized_keyword}%"
        query = query.filter(or_(AiIntentConfig.intent_code.ilike(pattern), AiIntentConfig.intent_name.ilike(pattern)))
    if applicable_line:
        query = query.filter(AiIntentConfig.applicable_line == applicable_line.upper())
    if risk_level:
        query = query.filter(AiIntentConfig.risk_level == risk_level.upper())
    if enabled is not None:
        query = query.filter(AiIntentConfig.enabled.is_(enabled))
    total = query.count()
    rows = query.order_by(AiIntentConfig.sort_order.asc(), AiIntentConfig.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [serialize_intent(row) for row in rows], "page": page, "pageSize": page_size, "total": total}


def list_actions(db: Session, *, page: int, page_size: int) -> dict[str, Any]:
    """List AI action whitelist configurations with backend pagination."""
    query = db.query(AiActionWhitelist)
    total = query.count()
    rows = query.order_by(AiActionWhitelist.sort_order.asc(), AiActionWhitelist.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [serialize_action(row) for row in rows], "page": page, "pageSize": page_size, "total": total}


def list_knowledge_sources(db: Session, *, page: int, page_size: int) -> dict[str, Any]:
    """List AI knowledge source configurations with backend pagination."""
    query = db.query(AiKnowledgeSource)
    total = query.count()
    rows = query.order_by(AiKnowledgeSource.sort_order.asc(), AiKnowledgeSource.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [serialize_knowledge_source(row) for row in rows], "page": page, "pageSize": page_size, "total": total}


def _validate_thresholds(auto_threshold: int, human_threshold: int) -> None:
    """Validate confidence threshold ordering."""
    if human_threshold >= auto_threshold:
        raise AppError("AI-CONFIG-THRESHOLD-INVALID", "转人工阈值必须小于自动执行阈值", 400)


def _validate_intent_payload(db: Session, payload: dict[str, Any], current: AiIntentConfig | None = None) -> dict[str, Any]:
    """Normalize and validate one intent payload."""
    intent_code = str(payload.get("intentCode") or (current.intent_code if current else "")).strip()
    intent_name = str(payload.get("intentName") or (current.intent_name if current else "")).strip()
    if not intent_code or not intent_name:
        raise AppError("AI-INTENT-REQUIRED", "意图码和意图名称不能为空", 400)
    duplicate = db.query(AiIntentConfig).filter(AiIntentConfig.intent_code == intent_code)
    if current is not None:
        duplicate = duplicate.filter(AiIntentConfig.id != current.id)
    if duplicate.first() is not None:
        raise AppError("AI-INTENT-CODE-DUPLICATE", "意图码已存在", 409)
    applicable_line = str(payload.get("applicableLine") or (current.applicable_line if current else "TOC")).upper()
    risk_level = str(payload.get("riskLevel") or (current.risk_level if current else "LOW")).upper()
    escalation_group = str(payload.get("escalationGroup") or (current.escalation_group if current else "edu"))
    if applicable_line not in VALID_LINES or risk_level not in VALID_RISKS or escalation_group not in VALID_GROUPS:
        raise AppError("AI-INTENT-OPTION-INVALID", "意图配置选项不正确", 400)
    auto_threshold = int(payload.get("autoThreshold", current.auto_threshold if current else 80))
    human_threshold = int(payload.get("humanThreshold", current.human_threshold if current else 60))
    _validate_thresholds(auto_threshold, human_threshold)
    bound_actions = list(payload.get("boundActions", current.bound_actions if current else []) or [])
    existing_actions = {
        row.action_code: row for row in db.query(AiActionWhitelist).filter(AiActionWhitelist.action_code.in_(bound_actions)).all()
    }
    if len(existing_actions) != len(set(bound_actions)):
        raise AppError("AI-INTENT-ACTION-INVALID", "绑定动作不在白名单中", 400)
    force_escalate = bool(payload.get("forceEscalate", current.force_escalate if current else False))
    if force_escalate and any(existing_actions[code].action_type in {"WRITE", "HIGH_RISK"} for code in bound_actions):
        raise AppError("AI-INTENT-ESCALATE-ACTION-CONFLICT", "强制转人工意图不能绑定写动作", 400)
    knowledge_scopes = list(payload.get("knowledgeScopes", current.knowledge_scopes if current else []) or [])
    existing_scopes = {
        row.biz_category
        for row in db.query(AiKnowledgeSource.biz_category).filter(
            AiKnowledgeSource.biz_category.in_(knowledge_scopes)
        ).all()
    }
    if len(existing_scopes) != len(set(knowledge_scopes)):
        raise AppError("AI-INTENT-KNOWLEDGE-INVALID", "知识库范围不存在", 400)
    return {
        "intent_code": intent_code,
        "intent_name": intent_name,
        "applicable_line": applicable_line,
        "risk_level": risk_level,
        "requires_confirmation": bool(payload.get("requiresConfirmation", current.requires_confirmation if current else False)),
        "force_escalate": force_escalate,
        "auto_threshold": auto_threshold,
        "human_threshold": human_threshold,
        "escalation_group": escalation_group,
        "bound_actions": bound_actions,
        "knowledge_scopes": knowledge_scopes,
        "enabled": bool(payload.get("enabled", current.enabled if current else True)),
        "sort_order": int(payload.get("sortOrder", current.sort_order if current else 0)),
        "remark": str(payload.get("remark") or "").strip() or None,
    }


def create_intent(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Create one AI intent configuration and attach business audit details."""
    values = _validate_intent_payload(db, payload)
    row = AiIntentConfig(**values, created_by=current_user.id, updated_by=current_user.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    after = serialize_intent(row)
    set_audit_target("ai_intent_config", row.id, row.intent_name)
    set_audit_content(f"新增AI意图【{row.intent_name}】")
    set_audit_diff({"after": after})
    return after


def update_intent(db: Session, intent_id: int, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Update one AI intent configuration and attach business audit details."""
    row = db.query(AiIntentConfig).filter(AiIntentConfig.id == intent_id).first()
    if row is None:
        raise AppError("AI-INTENT-NOT-FOUND", "意图配置不存在", 404)
    before = serialize_intent(row)
    for key, value in _validate_intent_payload(db, payload, row).items():
        setattr(row, key, value)
    row.updated_by = current_user.id
    db.commit()
    db.refresh(row)
    after = serialize_intent(row)
    set_audit_target("ai_intent_config", row.id, row.intent_name)
    set_audit_content(f"修改AI意图【{row.intent_name}】")
    set_audit_diff({"before": before, "after": after})
    return after


def update_action(db: Session, action_id: int, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Update one AI action whitelist configuration."""
    row = db.query(AiActionWhitelist).filter(AiActionWhitelist.id == action_id).first()
    if row is None:
        raise AppError("AI-ACTION-NOT-FOUND", "动作白名单配置不存在", 404)
    before = serialize_action(row)
    action_type = str(payload.get("actionType", row.action_type)).upper()
    risk_level = str(payload.get("riskLevel", row.risk_level)).upper()
    if action_type not in VALID_ACTION_TYPES or risk_level not in VALID_RISKS:
        raise AppError("AI-ACTION-OPTION-INVALID", "动作配置选项不正确", 400)
    if action_type == "HIGH_RISK" and risk_level != "HIGH":
        raise AppError("AI-ACTION-RISK-INVALID", "高风险动作的风险等级必须为高", 400)
    direct_execute = bool(payload.get("directExecute", row.direct_execute))
    if direct_execute and action_type in {"WRITE", "HIGH_RISK"}:
        raise AppError("AI-ACTION-DIRECT-EXECUTE-FORBIDDEN", "写动作和高风险动作不能直接执行", 400)
    action_name = str(payload.get("actionName", row.action_name)).strip()
    target_type = str(payload.get("targetType", row.target_type)).strip()
    execution_role = str(payload.get("executionRole", row.execution_role)).strip()
    if not action_name or not target_type or not execution_role:
        raise AppError("AI-ACTION-REQUIRED", "动作名称、目标对象和执行角色不能为空", 400)
    row.action_name = action_name
    row.target_type = target_type
    row.action_type = action_type
    row.risk_level = risk_level
    row.requires_confirmation = bool(payload.get("requiresConfirmation", row.requires_confirmation))
    row.direct_execute = direct_execute
    row.execution_role = execution_role
    row.endpoint = str(payload.get("endpoint") or "").strip() or None
    row.enabled = bool(payload.get("enabled", row.enabled))
    row.remark = str(payload.get("remark") or "").strip() or None
    row.updated_by = current_user.id
    db.commit()
    db.refresh(row)
    after = serialize_action(row)
    set_audit_target("ai_action_whitelist", row.id, row.action_name)
    set_audit_content(f"修改AI动作白名单【{row.action_name}】")
    set_audit_diff({"before": before, "after": after})
    return after


def update_knowledge_source(db: Session, source_id: int, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Update one AI knowledge source configuration."""
    row = db.query(AiKnowledgeSource).filter(AiKnowledgeSource.id == source_id).first()
    if row is None:
        raise AppError("AI-KNOWLEDGE-NOT-FOUND", "知识源配置不存在", 404)
    before = serialize_knowledge_source(row)
    escalation_group = str(payload.get("escalationGroup", row.escalation_group))
    if escalation_group not in VALID_GROUPS:
        raise AppError("AI-KNOWLEDGE-GROUP-INVALID", "转人工目标组不正确", 400)
    row.scope_description = str(payload.get("scopeDescription", row.scope_description)).strip()
    isolation_mode = str(payload.get("isolationMode", row.isolation_mode)).upper()
    if isolation_mode not in {"SUBJECT", "GLOBAL"}:
        raise AppError("AI-KNOWLEDGE-ISOLATION-INVALID", "主体隔离模式不正确", 400)
    row.isolation_mode = isolation_mode
    row.hard_rule_first = bool(payload.get("hardRuleFirst", row.hard_rule_first))
    row.match_score_threshold = int(payload.get("matchScoreThreshold", row.match_score_threshold))
    row.top_k = int(payload.get("topK", row.top_k))
    row.escalation_group = escalation_group
    related_intents = list(payload.get("relatedIntents", row.related_intents) or [])
    matched_intents = {
        item.intent_code
        for item in db.query(AiIntentConfig.intent_code).filter(AiIntentConfig.intent_code.in_(related_intents)).all()
    }
    if len(matched_intents) != len(set(related_intents)):
        raise AppError("AI-KNOWLEDGE-INTENT-INVALID", "关联意图不存在", 400)
    row.related_intents = related_intents
    row.enabled = bool(payload.get("enabled", row.enabled))
    row.remark = str(payload.get("remark") or "").strip() or None
    row.updated_by = current_user.id
    db.commit()
    db.refresh(row)
    after = serialize_knowledge_source(row)
    set_audit_target("ai_knowledge_source", row.id, row.biz_category)
    set_audit_content(f"修改AI知识源【{row.biz_category}】")
    set_audit_diff({"before": before, "after": after})
    return after


def update_global_config(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Update global AI assistant confidence thresholds."""
    before = get_global_config(db)
    after = {
        "autoThreshold": int(payload.get("autoThreshold", before["autoThreshold"])),
        "humanThreshold": int(payload.get("humanThreshold", before["humanThreshold"])),
        "matchScoreThreshold": int(payload.get("matchScoreThreshold", before["matchScoreThreshold"])),
        "topK": int(payload.get("topK", before["topK"])),
        "disclaimer": str(payload.get("disclaimer", before["disclaimer"])).strip(),
    }
    _validate_thresholds(after["autoThreshold"], after["humanThreshold"])
    row = _global_config_row(db)
    if row is None:
        row = SystemConfig(
            config_key=GLOBAL_CONFIG_KEY,
            config_name="AI助理全局阈值",
            config_value=json.dumps(after, ensure_ascii=False),
            status="ACTIVE",
            is_encrypted=False,
            created_by=current_user.id,
            updated_by=current_user.id,
            remark="意图与知识配置页维护",
        )
        db.add(row)
    else:
        row.config_value = json.dumps(after, ensure_ascii=False)
        row.updated_by = current_user.id
    db.commit()
    db.refresh(row)
    set_audit_target("system_config", row.id, "AI助理全局阈值")
    set_audit_content("修改AI助理全局置信度阈值")
    set_audit_diff({"before": before, "after": after})
    return after
