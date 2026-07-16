import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.exceptions import AppError
from app.models.ai_assistant import AiActionWhitelist, AiIntentConfig, AiKnowledgeSource
from app.models.auth import SystemConfig, UnifiedUser
from app.services.ai_assistant_config import (
    create_intent,
    get_ai_assistant_overview,
    list_intents,
    update_global_config,
)


@pytest.fixture()
def db_session() -> Session:
    """Create an isolated database containing the AI configuration tables."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    for table in [
        AiActionWhitelist.__table__,
        AiIntentConfig.__table__,
        AiKnowledgeSource.__table__,
        SystemConfig.__table__,
    ]:
        table.create(engine)
    database = sessionmaker(bind=engine)()
    try:
        yield database
    finally:
        database.close()


def _user() -> UnifiedUser:
    """Return a lightweight backend user for service calls."""
    return UnifiedUser(id=1, username="admin", password_hash="x", real_name="管理员", status="ACTIVE")


def _seed_actions(db: Session) -> None:
    """Seed one read action and one write action for intent validation."""
    db.add_all(
        [
            AiKnowledgeSource(
                biz_category="进度流程",
                scope_description="报名和考试进度口径",
                isolation_mode="SUBJECT",
                hard_rule_first=True,
                match_score_threshold=60,
                top_k=3,
                escalation_group="edu",
                related_intents=[],
                enabled=True,
                sort_order=1,
            ),
            AiActionWhitelist(
                action_code="query_progress",
                action_name="查进度",
                target_type="lifecycle",
                action_type="READ",
                risk_level="LOW",
                requires_confirmation=False,
                direct_execute=True,
                execution_role="edu",
                enabled=True,
                sort_order=1,
            ),
            AiActionWhitelist(
                action_code="create_booking",
                action_name="创建约课",
                target_type="booking",
                action_type="WRITE",
                risk_level="MEDIUM",
                requires_confirmation=True,
                direct_execute=False,
                execution_role="edu",
                enabled=True,
                sort_order=2,
            ),
        ]
    )
    db.commit()


def test_create_and_paginate_ai_intents(db_session: Session) -> None:
    """Create an intent and verify backend filtering and pagination."""
    _seed_actions(db_session)
    created = create_intent(
        db_session,
        {
            "intentCode": "toc_query_progress",
            "intentName": "报名进度查询",
            "applicableLine": "TOC",
            "riskLevel": "LOW",
            "autoThreshold": 80,
            "humanThreshold": 60,
            "escalationGroup": "edu",
            "boundActions": ["query_progress"],
            "knowledgeScopes": ["进度流程"],
            "enabled": True,
            "sortOrder": 1,
        },
        _user(),
    )

    result = list_intents(
        db_session,
        keyword="进度",
        applicable_line="TOC",
        risk_level="LOW",
        enabled=True,
        page=1,
        page_size=10,
    )

    assert created["intentCode"] == "toc_query_progress"
    assert result["total"] == 1
    assert result["items"][0]["intentName"] == "报名进度查询"


def test_force_escalation_rejects_write_action(db_session: Session) -> None:
    """Reject write actions bound to an intent that always escalates."""
    _seed_actions(db_session)

    with pytest.raises(AppError) as error:
        create_intent(
            db_session,
            {
                "intentCode": "escalate_booking",
                "intentName": "约课强制转人工",
                "applicableLine": "BOTH",
                "riskLevel": "HIGH",
                "forceEscalate": True,
                "autoThreshold": 80,
                "humanThreshold": 60,
                "escalationGroup": "edu",
                "boundActions": ["create_booking"],
            },
            _user(),
        )

    assert error.value.code == "AI-INTENT-ESCALATE-ACTION-CONFLICT"


def test_global_thresholds_validate_and_persist(db_session: Session) -> None:
    """Persist valid global thresholds and reject invalid ordering."""
    result = update_global_config(
        db_session,
        {
            "autoThreshold": 85,
            "humanThreshold": 65,
            "matchScoreThreshold": 62,
            "topK": 5,
            "disclaimer": "AI 回复仅供参考。",
        },
        _user(),
    )

    assert result["topK"] == 5
    assert get_ai_assistant_overview(db_session)["globalConfig"]["autoThreshold"] == 85

    with pytest.raises(AppError) as error:
        update_global_config(
            db_session,
            {
                "autoThreshold": 60,
                "humanThreshold": 60,
                "matchScoreThreshold": 60,
                "topK": 3,
                "disclaimer": "AI 回复仅供参考。",
            },
            _user(),
        )

    assert error.value.code == "AI-CONFIG-THRESHOLD-INVALID"
