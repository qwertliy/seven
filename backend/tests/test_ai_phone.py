import base64
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.services import ai_phone
from app.models.ai_phone import AiPhoneEmployee
from app.db.base import Base
from app.models.auth import UnifiedUser


@pytest.fixture()
def db_session():
    """Create an isolated in-memory database for AI phone tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_encrypt_password_builds_cryptojs_payload() -> None:
    """Verify AI phone login encryption builds the expected CryptoJS-style payload."""
    payload = ai_phone._encrypt_password(
        "secret",
        "重庆瀚联教育科技有限公司",
        "13629767687",
    )

    assert set(payload) == {"encrypted", "timestamp", "nonce", "signature"}
    decoded = base64.b64decode(str(payload["encrypted"]))
    assert decoded.startswith(b"Salted__")
    assert isinstance(payload["timestamp"], int)
    assert len(str(payload["nonce"])) == 32
    assert len(str(payload["signature"])) == 32


def test_build_ai_user_payload_extracts_required_fields() -> None:
    """Verify AI phone employee fields are normalized for the frontend detail modal."""
    item = {
        "name": "张三",
        "userId": 1001,
        "status": 1,
        "appUsers": [
            {
                "userName": "zhangsan@corp",
                "nickName": "张三账号",
                "mobile": "13629767687",
            }
        ],
        "adminUsers": [{"roleName": "主管", "roleId": "supervisor"}],
        "departments": [{"departmentName": "销售部"}],
    }

    payload = ai_phone._build_ai_user_payload(item)

    assert payload["employeeName"] == "张三"
    assert payload["employeeId"] == 1001
    assert payload["appAccount"] == "zhangsan@corp"
    assert payload["mobile"] == "13629767687"
    assert payload["position"] == "主管、supervisor"
    assert payload["department"] == "销售部"
    assert payload["statusText"] == "正常"


def test_extract_list_items_accepts_empty_list() -> None:
    """Verify an empty AI phone employee page is treated as a valid list response."""
    response = {
        "err": None,
        "data": {
            "list": [],
            "pagination": {
                "pageNo": 1,
                "pageSize": 20,
                "total": 0,
            },
        },
    }

    assert ai_phone._extract_list_items(response) == []


def test_sync_ai_phone_employees_upserts_local_cache(monkeypatch, db_session: Session) -> None:
    """Verify AI phone employees are cached locally and bound by mobile."""
    local_user = UnifiedUser(
        username="ai_phone_bound",
        password_hash="x",
        real_name="AI手机绑定用户",
        phone="13800001111",
        status="ACTIVE",
    )
    db_session.add(local_user)
    db_session.flush()

    payload_items = [
        {
            "name": "AI手机绑定用户",
            "userId": "E001",
            "status": 1,
            "appUsers": [{"userName": "bind.user", "nickName": "绑定账号", "mobile": "13800001111"}],
            "departments": [{"departmentName": "市场部"}],
        },
        {
            "name": "AI手机未绑定用户",
            "userId": "E002",
            "status": 1,
            "appUsers": [{"userName": "unbind.user", "nickName": "未绑定账号", "mobile": "13900002222"}],
            "departments": [{"departmentName": "市场部"}],
        },
    ]

    class FakeClient:
        def list_users(self, page: int, page_size: int, keyword: str | None = None):
            return {"items": payload_items, "total": len(payload_items)}

    monkeypatch.setattr(ai_phone, "AiPhoneClient", lambda: FakeClient())

    result = ai_phone.sync_ai_phone_employees(db_session, page_size=100, max_pages=1)
    db_session.commit()

    rows = db_session.query(AiPhoneEmployee).order_by(AiPhoneEmployee.external_id.asc()).all()
    assert result["boundCount"] == 1
    assert result["unboundCount"] == 1
    assert len(rows) == 2
    assert rows[0].bind_status == "BOUND"
    assert rows[0].local_user_id == local_user.id
    assert rows[1].bind_status == "UNBOUND"
    assert rows[1].bind_reason == "本地未找到手机号一致的用户"
