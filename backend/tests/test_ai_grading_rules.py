from copy import deepcopy

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.exceptions import AppError
from app.models.auth import SystemConfig, UnifiedUser
from app.services.ai_grading_rules import DEFAULT_CONFIG, get_ai_grading_rules, save_ai_grading_rules


@pytest.fixture()
def db_session() -> Session:
    """Create an isolated database containing the global configuration table."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SystemConfig.__table__.create(engine)
    database = sessionmaker(bind=engine)()
    try:
        yield database
    finally:
        database.close()


def _user() -> UnifiedUser:
    """Return a lightweight backend user for service calls."""
    return UnifiedUser(id=1, username="admin", password_hash="x", real_name="管理员", status="ACTIVE")


def _payload() -> dict:
    """Return a valid rule payload based on the page defaults."""
    payload = deepcopy(DEFAULT_CONFIG)
    payload["questionStrategies"][0]["mustReview"] = False
    payload["questionStrategies"][1]["mustReview"] = False
    payload["questionStrategies"][5]["mustReview"] = False
    return payload


def test_save_rules_persists_and_enforces_locked_reviews(db_session: Session) -> None:
    """Persist rule changes while keeping mandatory review question types locked."""
    payload = _payload()
    payload["autoAdoptThreshold"] = 88
    saved = save_ai_grading_rules(db_session, payload, _user())

    assert saved["autoAdoptThreshold"] == 88
    assert saved["questionStrategies"][0]["mustReview"] is True
    assert saved["questionStrategies"][1]["mustReview"] is True
    assert saved["questionStrategies"][5]["mustReview"] is True
    assert get_ai_grading_rules(db_session) == saved


def test_save_rules_rejects_invalid_threshold_order(db_session: Session) -> None:
    """Reject a low-confidence threshold that reaches the adoption threshold."""
    payload = _payload()
    payload["lowConfidenceThreshold"] = 85
    payload["autoAdoptThreshold"] = 85

    with pytest.raises(AppError) as error:
        save_ai_grading_rules(db_session, payload, _user())

    assert error.value.code == "AI-GRADING-THRESHOLD-INVALID"


def test_training_requires_sample_backflow(db_session: Session) -> None:
    """Reject model training when reviewed sample collection is disabled."""
    payload = _payload()
    payload["sampleBackflow"]["enabled"] = False
    payload["sampleBackflow"]["trainingEnabled"] = True

    with pytest.raises(AppError) as error:
        save_ai_grading_rules(db_session, payload, _user())

    assert error.value.code == "AI-GRADING-BACKFLOW-INVALID"
