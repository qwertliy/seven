from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import SystemConfig, UnifiedUser


CONFIG_KEY = "education.mock_exam.ai_grading_rules"
CONFIG_NAME = "模拟考试AI评分规则"
STRATEGY_CODES = (
    "ANSWER",
    "ORAL",
    "VIDEO",
    "HOTSPOT",
    "PANEL_2D",
    "PRACTICAL_STEP",
)
LOCKED_REVIEW_CODES = {"ANSWER", "ORAL", "PRACTICAL_STEP"}

DEFAULT_CONFIG: dict[str, Any] = {
    "lowConfidenceThreshold": 60,
    "autoAdoptThreshold": 85,
    "questionStrategies": [
        {"questionType": "ANSWER", "mustReview": True, "autoAdoptHighConfidence": True},
        {"questionType": "ORAL", "mustReview": True, "autoAdoptHighConfidence": True},
        {"questionType": "VIDEO", "mustReview": True, "autoAdoptHighConfidence": False},
        {"questionType": "HOTSPOT", "mustReview": True, "autoAdoptHighConfidence": True},
        {"questionType": "PANEL_2D", "mustReview": True, "autoAdoptHighConfidence": False},
        {"questionType": "PRACTICAL_STEP", "mustReview": True, "autoAdoptHighConfidence": False},
    ],
    "reviewTriggers": {
        "criticalScoreEnabled": True,
        "criticalScoreBandwidth": 5,
        "scoreDifferenceEnabled": True,
        "scoreDifferenceThreshold": 15,
        "keyQuestionTypeEnabled": True,
        "forbiddenPointEnabled": True,
    },
    "scorePointWeights": {"identify": 10, "oral": 15, "operate": 10, "timing": 10},
    "forbiddenEffects": {
        "zeroQuestion": True,
        "blockUntilCorrected": True,
        "zeroExam": False,
    },
    "sampleBackflow": {
        "enabled": True,
        "trainingEnabled": False,
        "highConfidenceAdoptedOnly": True,
    },
}


def _merge_mapping(defaults: dict[str, Any], value: Any) -> dict[str, Any]:
    result = deepcopy(defaults)
    if not isinstance(value, dict):
        return result
    for key, default_value in defaults.items():
        incoming = value.get(key)
        if isinstance(default_value, dict):
            result[key] = _merge_mapping(default_value, incoming)
        elif incoming is not None:
            result[key] = incoming
    return result


def _normalize_strategies(value: Any) -> list[dict[str, Any]]:
    defaults = {item["questionType"]: item for item in DEFAULT_CONFIG["questionStrategies"]}
    items = value if isinstance(value, list) else []
    incoming = {
        item.get("questionType"): item
        for item in items
        if isinstance(item, dict) and item.get("questionType") in defaults
    }
    result = []
    for code in STRATEGY_CODES:
        strategy = _merge_mapping(defaults[code], incoming.get(code))
        if code in LOCKED_REVIEW_CODES:
            strategy["mustReview"] = True
        result.append(strategy)
    return result


def _normalize_config(value: Any) -> dict[str, Any]:
    config = _merge_mapping(DEFAULT_CONFIG, value)
    config["questionStrategies"] = _normalize_strategies(
        value.get("questionStrategies") if isinstance(value, dict) else None
    )
    return config


def _config_row(db: Session) -> SystemConfig | None:
    return db.query(SystemConfig).filter(SystemConfig.config_key == CONFIG_KEY).first()


def _validate_config(config: dict[str, Any]) -> None:
    low = int(config["lowConfidenceThreshold"])
    high = int(config["autoAdoptThreshold"])
    if low >= high:
        raise AppError("AI-GRADING-THRESHOLD-INVALID", "默认采纳阈值必须高于低置信度下限", 400)
    backflow = config["sampleBackflow"]
    if backflow["trainingEnabled"] and not backflow["enabled"]:
        raise AppError("AI-GRADING-BACKFLOW-INVALID", "开启模型训练前必须先开启样本回流", 400)


def get_ai_grading_rules(db: Session) -> dict[str, Any]:
    """Return the persisted mock-exam AI grading rules or safe defaults."""
    row = _config_row(db)
    if row is None or row.status != "ACTIVE":
        return deepcopy(DEFAULT_CONFIG)
    try:
        stored = json.loads(row.config_value)
    except (TypeError, json.JSONDecodeError):
        return deepcopy(DEFAULT_CONFIG)
    return _normalize_config(stored)


def save_ai_grading_rules(
    db: Session,
    payload: dict[str, Any],
    current_user: UnifiedUser,
) -> dict[str, Any]:
    """Validate and persist mock-exam AI grading rules with an audit summary."""
    before = get_ai_grading_rules(db)
    after = _normalize_config(payload)
    _validate_config(after)
    row = _config_row(db)
    serialized = json.dumps(after, ensure_ascii=False)
    if row is None:
        row = SystemConfig(
            config_key=CONFIG_KEY,
            config_value=serialized,
            config_name=CONFIG_NAME,
            status="ACTIVE",
            is_encrypted=False,
            created_by=current_user.id,
            updated_by=current_user.id,
            remark="模拟考试AI评分规则配置页维护",
        )
        db.add(row)
    else:
        row.config_value = serialized
        row.config_name = CONFIG_NAME
        row.status = "ACTIVE"
        row.is_encrypted = False
        row.updated_by = current_user.id
        row.remark = "模拟考试AI评分规则配置页维护"
    db.commit()
    db.refresh(row)
    set_audit_target("system_config", row.id, CONFIG_NAME)
    set_audit_content("修改模拟考试AI评分规则")
    set_audit_diff({"before": before, "after": after})
    return after
