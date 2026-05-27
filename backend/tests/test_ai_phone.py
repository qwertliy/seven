import base64
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.services import ai_phone
from app.services import ai_phone_messages
from app.models.ai_phone import AiPhoneCallRecord, AiPhoneCallRecordDetail, AiPhoneCallRecordMatch, AiPhoneEmployee
from app.db.base import Base
from app.models.auth import UnifiedUser
from app.models.business import Customer, FollowRecord, Lead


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


def test_sync_ai_phone_call_records_auto_creates_lead(monkeypatch, db_session: Session) -> None:
    """Verify unmatched AI phone calls create a lead for the bound employee."""
    local_user = UnifiedUser(
        username="ai_phone_sales",
        password_hash="x",
        real_name="AI手机销售",
        phone="13800001111",
        status="ACTIVE",
    )
    db_session.add(local_user)
    db_session.flush()
    db_session.add(
        AiPhoneEmployee(
            external_id="E001",
            employee_name="AI手机销售",
            mobile="13800001111",
            local_user_id=local_user.id,
            bind_status="BOUND",
            is_deleted=False,
        )
    )
    db_session.flush()

    call_items = [
        {
            "callRecordAutoId": "CALL001",
            "userId": "E001",
            "userName": "AI手机销售",
            "customerName": "新线索",
            "peerNumber": "13900002222",
            "selfNumber": "13800001111",
            "callType": "out",
            "duration": 66,
            "callTime": "2026-05-27T08:00:00+00:00",
        }
    ]

    class FakeClient:
        def list_call_records(self, page: int, page_size: int):
            return {"items": call_items, "total": len(call_items)}

        def get_call_record_detail(self, external_id: str):
            return {
                "data": {
                    "callRecordAutoId": external_id,
                    "aiInsight": {
                        "task": {"autoId": "T001", "taskStatus": "completed"},
                        "result": {
                            "llmContent": {
                                "用户画像": {
                                    "AI速览标签": ["报考咨询", "需求明确"],
                                    "客户关键信息": [
                                        {"要点": "客户核心诉求", "描述": "客户关注消防证书报名周期"}
                                    ],
                                },
                                "跟进建议": ["建议当天回访"],
                                "通话摘要": "客户关注消防证书报名周期，建议当天回访。",
                            },
                            "totalTokens": 123,
                            "startTime": "2026-05-27T08:00:01Z",
                            "endTime": "2026-05-27T08:00:02Z",
                        },
                    },
                    "transcriptText": "销售：您好，了解一下证书报名。",
                }
            }

    monkeypatch.setattr(ai_phone_messages, "AiPhoneClient", lambda: FakeClient())
    monkeypatch.setattr(ai_phone_messages, "_now", lambda: datetime(2026, 5, 27, 9, 0, tzinfo=UTC))

    result = ai_phone_messages.sync_ai_phone_call_records(db_session, lookback_minutes=10080, page_size=100, max_pages=1)
    db_session.commit()

    lead = db_session.query(Lead).filter(Lead.phone == "13900002222").one()
    call = db_session.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.external_id == "CALL001").one()
    matches = db_session.query(AiPhoneCallRecordMatch).filter(AiPhoneCallRecordMatch.call_record_id == call.id).all()
    follow = db_session.query(FollowRecord).filter(FollowRecord.biz_type == "lead", FollowRecord.biz_id == lead.id).one()
    detail = db_session.query(AiPhoneCallRecordDetail).filter(AiPhoneCallRecordDetail.call_record_id == call.id).one()
    assert result["autoCreatedLeadCount"] == 1
    assert result["followRecordCount"] == 1
    assert lead.owner_id == local_user.id
    assert lead.source_code == "ai_phone"
    assert lead.follow_count == 1
    assert lead.follow_status == "in_progress"
    assert "## 用户画像" in follow.content
    assert "客户关注消防证书报名周期" in follow.content
    assert "AI手机通话第三方ID：CALL001" in follow.content
    assert "startTime" not in follow.content
    assert "totalTokens" not in follow.content
    assert detail.ai_insight_json is not None
    assert "## 用户画像" in (detail.ai_insight or "")
    assert call.local_user_id == local_user.id
    assert call.bind_status == "AUTO_CREATED_LEAD"
    assert call.auto_created_lead_id == lead.id
    assert len(matches) == 1
    assert matches[0].target_type == "LEAD"
    assert matches[0].target_id == lead.id

    result = ai_phone_messages.sync_ai_phone_call_records(db_session, lookback_minutes=10080, page_size=100, max_pages=1)
    db_session.commit()
    assert result["autoCreatedLeadCount"] == 0
    assert result["followRecordCount"] == 0
    assert db_session.query(Lead).filter(Lead.phone == "13900002222").count() == 1
    assert db_session.query(FollowRecord).filter(FollowRecord.biz_type == "lead", FollowRecord.biz_id == lead.id).count() == 1


def test_sync_ai_phone_call_records_creates_follow_for_existing_lead(monkeypatch, db_session: Session) -> None:
    """Verify a single matched lead receives one AI phone follow record."""
    local_user = UnifiedUser(
        username="ai_phone_owner",
        password_hash="x",
        real_name="AI手机负责人",
        phone="13800001112",
        status="ACTIVE",
    )
    db_session.add(local_user)
    db_session.flush()
    db_session.add(
        AiPhoneEmployee(
            external_id="E002",
            employee_name="AI手机负责人",
            mobile="13800001112",
            local_user_id=local_user.id,
            bind_status="BOUND",
            is_deleted=False,
        )
    )
    lead = Lead(
        lead_name="已有线索",
        phone="13900004444",
        stage="new_clue",
        owner_id=local_user.id,
        status="ACTIVE",
        is_deleted=False,
        created_by=local_user.id,
    )
    db_session.add(lead)
    db_session.flush()

    call_items = [
        {
            "callRecordAutoId": "CALL003",
            "userId": "E002",
            "userName": "AI手机负责人",
            "customerName": "已有线索",
            "peerNumber": "13900004444",
            "callTime": "2026-05-27T08:00:00+00:00",
        }
    ]

    class FakeClient:
        def list_call_records(self, page: int, page_size: int):
            return {"items": call_items, "total": len(call_items)}

        def get_call_record_detail(self, external_id: str):
            return {"data": {"aiAnalysis": {"summary": "客户表示本周方便继续沟通。"}}}

    monkeypatch.setattr(ai_phone_messages, "AiPhoneClient", lambda: FakeClient())
    monkeypatch.setattr(ai_phone_messages, "_now", lambda: datetime(2026, 5, 27, 9, 0, tzinfo=UTC))

    result = ai_phone_messages.sync_ai_phone_call_records(db_session, lookback_minutes=10080, page_size=100, max_pages=1)
    db_session.commit()

    call = db_session.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.external_id == "CALL003").one()
    follow = db_session.query(FollowRecord).filter(FollowRecord.biz_type == "lead", FollowRecord.biz_id == lead.id).one()
    assert result["followRecordCount"] == 1
    assert call.bind_status == "LEAD_MATCHED"
    assert "客户表示本周方便继续沟通" in follow.content
    assert db_session.query(AiPhoneCallRecordMatch).filter(AiPhoneCallRecordMatch.call_record_id == call.id).count() == 1


def test_sync_ai_phone_call_records_hides_empty_ai_insight_shell(monkeypatch, db_session: Session) -> None:
    """Verify empty AI insight JSON shells are not displayed in follow records."""
    local_user = UnifiedUser(
        username="ai_phone_empty_owner",
        password_hash="x",
        real_name="AI手机空分析负责人",
        phone="13800001113",
        status="ACTIVE",
    )
    db_session.add(local_user)
    db_session.flush()
    db_session.add(
        AiPhoneEmployee(
            external_id="E003",
            employee_name="AI手机空分析负责人",
            mobile="13800001113",
            local_user_id=local_user.id,
            bind_status="BOUND",
            is_deleted=False,
        )
    )
    lead = Lead(
        lead_name="空分析线索",
        phone="13900005555",
        stage="new_clue",
        owner_id=local_user.id,
        status="ACTIVE",
        is_deleted=False,
        created_by=local_user.id,
    )
    db_session.add(lead)
    db_session.flush()

    call_items = [
        {
            "callRecordAutoId": "CALL004",
            "userId": "E003",
            "userName": "AI手机空分析负责人",
            "customerName": "空分析线索",
            "peerNumber": "13900005555",
            "callTime": "2026-05-27T08:00:00+00:00",
        }
    ]

    class FakeClient:
        def list_call_records(self, page: int, page_size: int):
            return {"items": call_items, "total": len(call_items)}

        def get_call_record_detail(self, external_id: str):
            return {"data": {"aiInsight": {"task": None, "result": None}}}

    monkeypatch.setattr(ai_phone_messages, "AiPhoneClient", lambda: FakeClient())
    monkeypatch.setattr(ai_phone_messages, "_now", lambda: datetime(2026, 5, 27, 9, 0, tzinfo=UTC))

    result = ai_phone_messages.sync_ai_phone_call_records(db_session, lookback_minutes=10080, page_size=100, max_pages=1)
    db_session.commit()

    follow = db_session.query(FollowRecord).filter(FollowRecord.biz_type == "lead", FollowRecord.biz_id == lead.id).one()
    detail = db_session.query(AiPhoneCallRecordDetail).join(AiPhoneCallRecord).filter(AiPhoneCallRecord.external_id == "CALL004").one()
    assert result["followRecordCount"] == 1
    assert "通话详情暂未返回AI分析内容" in follow.content
    assert '"task"' not in follow.content
    assert '"result"' not in follow.content
    assert detail.ai_insight is None
    assert detail.ai_insight_json == {"task": None, "result": None}


def test_sync_ai_phone_call_records_marks_multi_match(monkeypatch, db_session: Session) -> None:
    """Verify calls with multiple CRM matches are marked for manual confirmation."""
    db_session.add(Customer(customer_name="已有客户", phone="13900003333", status="ACTIVE", is_deleted=False))
    db_session.add(Lead(lead_name="已有线索", phone="13900003333", status="ACTIVE", is_deleted=False))
    db_session.flush()

    call_items = [
        {
            "callRecordAutoId": "CALL002",
            "employeeName": "未知员工",
            "customerName": "重复客户",
            "peerNumber": "13900003333",
            "callTime": "2026-05-27T08:00:00+00:00",
        }
    ]

    class FakeClient:
        def list_call_records(self, page: int, page_size: int):
            return {"items": call_items, "total": len(call_items)}

    monkeypatch.setattr(ai_phone_messages, "AiPhoneClient", lambda: FakeClient())
    monkeypatch.setattr(ai_phone_messages, "_now", lambda: datetime(2026, 5, 27, 9, 0, tzinfo=UTC))

    ai_phone_messages.sync_ai_phone_call_records(db_session, lookback_minutes=10080, page_size=100, max_pages=1)
    db_session.commit()

    call = db_session.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.external_id == "CALL002").one()
    assert call.bind_status == "MULTI_MATCH"
    assert call.matched_customer_count == 1
    assert call.matched_lead_count == 1
    assert db_session.query(AiPhoneCallRecordMatch).filter(AiPhoneCallRecordMatch.call_record_id == call.id).count() == 2
