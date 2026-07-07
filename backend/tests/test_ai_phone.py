import base64
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.deps import db_dependency, get_current_user
from app.main import app
from app.services import ai_phone
from app.services import ai_phone_messages
from app.models.auth import DataPermissionRule, OperationPermissionRule, UnifiedPermission, UnifiedRole, UnifiedRolePermission, UnifiedUser, UnifiedUserRole
from app.models.ai_phone import (
    AiPhoneCallRecord,
    AiPhoneCallRecordDetail,
    AiPhoneCallRecordMatch,
    AiPhoneDepartment,
    AiPhoneCustomer,
    AiPhoneEmployee,
    AiPhoneSmsRecord,
    AiPhoneVisitRecord,
    AiPhoneWechatCallRecord,
)
from app.db.base import Base
from app.models.business import Customer, FollowRecord, Lead
from fastapi.testclient import TestClient
from app.services.ai_phone_customers import list_ai_phone_customers


@pytest.fixture()
def db_session():
    """Create an isolated in-memory database for AI phone tests."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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


def test_ai_phone_customer_lead_owner_options_use_crm_permission_only(db_session: Session) -> None:
    """Verify lead owner options are available without AI phone employee list permission."""
    role = UnifiedRole(code="CRM_LEAD_ROLE", name="AI客户线索角色", status="ACTIVE", is_system=False, is_deleted=False)
    permission = UnifiedPermission(
        code="crm:ai-customer-lead:list",
        name="查看AI客户线索",
        type="BUTTON",
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    user = UnifiedUser(
        username="lead_owner_user",
        password_hash="x",
        real_name="线索权限用户",
        status="ACTIVE",
        token_version=0,
    )
    employee = AiPhoneEmployee(
        external_id="EMP001",
        employee_name="王负责人",
        employee_status="ACTIVE",
        bind_status="BOUND",
        local_user_id=None,
        is_deleted=False,
    )
    db_session.add_all([role, permission, user, employee])
    db_session.flush()
    user_id = user.id
    db_session.add_all(
        [
            UnifiedUserRole(user_id=user.id, role_id=role.id),
            UnifiedRolePermission(role_id=role.id, permission_id=permission.id),
        ]
    )
    db_session.commit()

    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=user_id)
    app.dependency_overrides[db_dependency] = lambda: db_session

    try:
        response = client.get("/api/admin/ai-phone/customer-leads/owner-options?page=1&pageSize=100")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["total"] == 1
    assert payload["items"][0]["employeeName"] == "王负责人"


def test_ai_phone_customer_lead_departments_fallback_to_customer_snapshots(db_session: Session) -> None:
    """Verify lead department filters still have options when department cache is empty."""
    role = UnifiedRole(code="CRM_LEAD_DEPT_ROLE", name="AI客户线索部门角色", status="ACTIVE", is_system=False, is_deleted=False)
    permission = UnifiedPermission(
        code="crm:ai-customer-lead:list",
        name="查看AI客户线索",
        type="BUTTON",
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    user = UnifiedUser(
        username="lead_department_user",
        password_hash="x",
        real_name="线索部门用户",
        status="ACTIVE",
        token_version=0,
    )
    customer = AiPhoneCustomer(
        external_id="CUST_DEPT_001",
        customer_name="部门客户",
        customer_phone="13800000001",
        department_external_id="DEPT001",
        department_name="市场一部",
        is_deleted=False,
    )
    db_session.add_all([role, permission, user, customer])
    db_session.flush()
    user_id = user.id
    db_session.add_all(
        [
            UnifiedUserRole(user_id=user.id, role_id=role.id),
            UnifiedRolePermission(role_id=role.id, permission_id=permission.id),
        ]
    )
    db_session.commit()

    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=user_id)
    app.dependency_overrides[db_dependency] = lambda: db_session

    try:
        response = client.get("/api/admin/ai-phone/customer-leads/departments")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    items = response.json()["data"]["items"]
    assert items == [
        {
            "id": None,
            "externalId": "DEPT001",
            "parentExternalId": None,
            "departmentName": "市场一部",
            "departmentPath": "市场一部",
            "sort": 1,
            "status": "ACTIVE",
        }
    ]


def test_ai_phone_customer_lead_owner_options_fallback_to_customer_snapshots(db_session: Session) -> None:
    """Verify owner filters still have options when AI phone employee cache is empty."""
    role = UnifiedRole(code="CRM_LEAD_OWNER_FALLBACK_ROLE", name="AI客户线索负责人兜底角色", status="ACTIVE", is_system=False, is_deleted=False)
    permission = UnifiedPermission(
        code="crm:ai-customer-lead:list",
        name="查看AI客户线索",
        type="BUTTON",
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    user = UnifiedUser(
        username="lead_owner_fallback_user",
        password_hash="x",
        real_name="线索负责人兜底用户",
        status="ACTIVE",
        token_version=0,
    )
    customer = AiPhoneCustomer(
        external_id="CUST_OWNER_001",
        customer_name="负责人客户",
        customer_phone="13800000002",
        employee_external_id="EMP-FALLBACK-001",
        employee_name="客户负责人",
        department_name="招生部",
        is_deleted=False,
    )
    db_session.add_all([role, permission, user, customer])
    db_session.flush()
    user_id = user.id
    db_session.add_all(
        [
            UnifiedUserRole(user_id=user.id, role_id=role.id),
            UnifiedRolePermission(role_id=role.id, permission_id=permission.id),
        ]
    )
    db_session.commit()

    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=user_id)
    app.dependency_overrides[db_dependency] = lambda: db_session

    try:
        response = client.get("/api/admin/ai-phone/customer-leads/owner-options?page=1&pageSize=100")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["total"] == 1
    assert payload["items"][0]["employeeId"] == "EMP-FALLBACK-001"
    assert payload["items"][0]["employeeName"] == "客户负责人"
    assert payload["items"][0]["department"] == "招生部"


def test_ai_phone_customer_list_respects_view_operation_scope(db_session: Session) -> None:
    """Verify AI phone customer list honors SELF scope configured on the view permission."""
    role = UnifiedRole(code="CRM_AI_PHONE_SCOPE_ROLE", name="AI客户线索范围角色", status="ACTIVE", is_system=False, is_deleted=False)
    permission = UnifiedPermission(
        code="crm:ai-customer-lead:view",
        name="查看AI客户线索",
        type="BUTTON",
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    current_user = UnifiedUser(
        username="scope_user",
        password_hash="x",
        real_name="范围用户",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    other_user = UnifiedUser(
        username="other_user",
        password_hash="x",
        real_name="其他用户",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    db_session.add_all([role, permission, current_user, other_user])
    db_session.flush()
    db_session.add_all(
        [
            UnifiedUserRole(user_id=current_user.id, role_id=role.id),
            UnifiedRolePermission(role_id=role.id, permission_id=permission.id),
            OperationPermissionRule(
                role_id=role.id,
                permission_id=permission.id,
                scope_type="SELF",
                status="ACTIVE",
            ),
            AiPhoneCustomer(
                external_id="CUST001",
                customer_name="本人客户",
                customer_phone="13800000001",
                normalized_phone="13800000001",
                local_user_id=current_user.id,
                creator_local_user_id=current_user.id,
                created_by=current_user.id,
                is_deleted=False,
            ),
            AiPhoneCustomer(
                external_id="CUST002",
                customer_name="他人客户",
                customer_phone="13800000002",
                normalized_phone="13800000002",
                local_user_id=other_user.id,
                creator_local_user_id=other_user.id,
                created_by=other_user.id,
                is_deleted=False,
            ),
        ]
    )
    db_session.commit()

    result = list_ai_phone_customers(db_session, current_user=current_user, page=1, page_size=10)

    assert result["total"] == 1
    assert [item["customerName"] for item in result["items"]] == ["本人客户"]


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


def test_sync_ai_phone_departments_flattens_tree(monkeypatch, db_session: Session) -> None:
    """Verify AI phone department trees are flattened and upserted locally."""
    class FakeClient:
        def list_departments(self):
            return [
                {
                    "departmentId": "D001",
                    "departmentName": "总部",
                    "children": [{"departmentId": "D002", "departmentName": "销售部"}],
                }
            ]

    monkeypatch.setattr(ai_phone_messages, "AiPhoneClient", lambda: FakeClient())
    monkeypatch.setattr(ai_phone_messages, "_now", lambda: datetime(2026, 5, 27, 9, 0, tzinfo=UTC))

    result = ai_phone_messages.sync_ai_phone_departments(db_session)
    db_session.commit()

    rows = db_session.query(AiPhoneDepartment).order_by(AiPhoneDepartment.external_id.asc()).all()
    assert result["createdCount"] == 2
    assert [row.external_id for row in rows] == ["D001", "D002"]
    assert rows[1].parent_external_id == "D001"
    assert rows[1].department_path == "总部/销售部"


def test_sync_ai_phone_other_message_records(monkeypatch, db_session: Session) -> None:
    """Verify SMS, WeChat call and visit records are synchronized locally."""
    local_user = UnifiedUser(
        username="ai_phone_message_owner",
        password_hash="x",
        real_name="AI消息负责人",
        phone="13800006666",
        status="ACTIVE",
    )
    db_session.add(local_user)
    db_session.flush()
    db_session.add(
        AiPhoneEmployee(
            external_id="E006",
            employee_name="AI消息负责人",
            mobile="13800006666",
            local_user_id=local_user.id,
            bind_status="BOUND",
            is_deleted=False,
        )
    )
    db_session.flush()

    class FakeClient:
        def list_sms_records(self, page: int, page_size: int):
            return {
                "items": [
                    {
                        "smsAutoId": "SMS001",
                        "userId": "E006",
                        "userName": "AI消息负责人",
                        "senderNumber": "13800006666",
                        "receiverNumber": "13900007777",
                        "smsContent": "报名资料已发送",
                        "sendTime": "2026-05-27T08:00:00+00:00",
                    }
                ],
                "total": 1,
            }

        def list_wechat_call_records(self, page: int, page_size: int):
            return {
                "items": [
                    {
                        "wxCallAutoId": "WX001",
                        "userId": "E006",
                        "userName": "AI消息负责人",
                        "wechatNickname": "客户微信",
                        "duration": 88,
                        "callTime": "2026-05-27T08:10:00+00:00",
                    }
                ],
                "total": 1,
            }

        def list_visit_records(self, page: int, page_size: int):
            return {
                "items": [
                    {
                        "visitAutoId": "VISIT001",
                        "userId": "E006",
                        "userName": "AI消息负责人",
                        "customerName": "拜访客户",
                        "customerPhone": "13900008888",
                        "visitTime": "2026-05-27T08:20:00+00:00",
                        "startLocation": "重庆",
                    }
                ],
                "total": 1,
            }

    monkeypatch.setattr(ai_phone_messages, "AiPhoneClient", lambda: FakeClient())
    monkeypatch.setattr(ai_phone_messages, "_now", lambda: datetime(2026, 5, 27, 9, 0, tzinfo=UTC))

    sms_result = ai_phone_messages.sync_ai_phone_sms_records(db_session, lookback_minutes=120, page_size=100, max_pages=1)
    wechat_result = ai_phone_messages.sync_ai_phone_wechat_call_records(db_session, lookback_minutes=120, page_size=100, max_pages=1)
    visit_result = ai_phone_messages.sync_ai_phone_visit_records(db_session, lookback_minutes=120, page_size=100, max_pages=1)
    db_session.commit()

    sms = db_session.query(AiPhoneSmsRecord).filter(AiPhoneSmsRecord.external_id == "SMS001").one()
    wechat = db_session.query(AiPhoneWechatCallRecord).filter(AiPhoneWechatCallRecord.external_id == "WX001").one()
    visit = db_session.query(AiPhoneVisitRecord).filter(AiPhoneVisitRecord.external_id == "VISIT001").one()
    assert sms_result["createdCount"] == 1
    assert wechat_result["createdCount"] == 1
    assert visit_result["createdCount"] == 1
    assert sms.local_user_id == local_user.id
    assert sms.content == "报名资料已发送"
    assert wechat.duration_seconds == 88
    assert visit.customer_name == "拜访客户"


def test_sync_ai_phone_sms_records_uses_checkpoint_and_retry(monkeypatch, db_session: Session) -> None:
    """Verify consistency sync retries transient page errors and advances checkpoint."""
    calls: list[int] = []

    class FakeClient:
        def list_sms_records(self, page: int, page_size: int):
            calls.append(page)
            if len(calls) == 1:
                raise TimeoutError("The read operation timed out")
            return {
                "items": [
                    {
                        "smsAutoId": f"SMS{page:03d}",
                        "userName": "AI消息负责人",
                        "senderNumber": "13800006666",
                        "receiverNumber": "13900007777",
                        "smsContent": f"第{page}页短信",
                        "sendTime": "2026-05-27T08:00:00+00:00",
                    }
                ],
                "total": 10,
            }

    monkeypatch.setattr(ai_phone_messages, "AiPhoneClient", lambda: FakeClient())
    monkeypatch.setattr(ai_phone_messages, "_now", lambda: datetime(2026, 5, 27, 9, 0, tzinfo=UTC))
    monkeypatch.setattr(ai_phone_messages.time, "sleep", lambda _seconds: None)

    result = ai_phone_messages.sync_ai_phone_sms_records(
        db_session,
        lookback_minutes=120,
        page_size=1,
        max_pages=2,
        checkpoint_job_code="AI_PHONE_SMS_CONSISTENCY_DAILY",
        retry_times=2,
        retry_backoff_seconds=[0],
    )
    db_session.commit()

    checkpoint = ai_phone_messages.get_scheduled_job_checkpoint(
        db_session,
        job_code="AI_PHONE_SMS_CONSISTENCY_DAILY",
        sync_type="SMS",
    )
    assert calls == [1, 1, 2]
    assert result["createdCount"] == 2
    assert result["pageFailedCount"] == 0
    assert checkpoint.last_page_no == 2
