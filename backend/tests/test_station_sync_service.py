from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime

from app.services.station_sync.service import StationSyncService, StationSyncTraceCollector
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.auth import UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.business import COrder, Student, Customer
from app.models.certificate import Certificate, WorkType
from app.models.education_lifecycle import EducationExamArrangement, EducationExamRule, EducationExamRuleSite, EducationExamRuleSubject, EducationExamScore, EducationSyncTask, StudentMaterialSubmission
from app.models.product import CourseProduct
from app.services.education_lifecycle import _derived_lifecycle_rows, create_sync_task, get_exam_rule_detail, get_exam_score_detail, lifecycle_base_query, list_exam_rules, list_sync_tasks, save_exam_rule, save_exam_scores, update_exam_arrangement
from app.schemas.education_lifecycle import ExamArrangementUpdateRequest, ExamRuleSaveRequest, ExamScoreSaveRequest
from app.core.config import get_settings
from app.services.station_sync.runner import run_station_sync_coroutine, run_station_sync_coroutines, stop_station_sync_async_runner
from app.models.scheduled_job import ScheduledJob
from app.services.scheduled_job_handlers import _staff_target_query


class _FakeRequest:
    """Provide one fake Playwright request."""

    def __init__(self, url: str, method: str = "GET", post_data: str = "") -> None:
        self.url = url
        self.method = method
        self.post_data = post_data


class _FakeResponse:
    """Provide one fake Playwright response."""

    def __init__(self, url: str, payload) -> None:
        self.url = url
        self.status = 200
        self._payload = payload

    async def json(self):
        return self._payload

    async def text(self):
        return str(self._payload)


class _FakePage:
    """Provide one fake browser page."""

    url = "https://example.test/login"

    async def title(self):
        return "鉴定站登录"


class _FakeLocator:
    """Provide a minimal fake Playwright locator."""

    def last(self):
        return self

    def locator(self, *_args, **_kwargs):
        return self

    async def click(self):
        return None


class _FakeStandardFlowPage:
    """Provide fake page operations for the standard station flow."""

    async def fill(self, *_args, **_kwargs):
        return None

    async def wait_for_selector(self, *_args, **_kwargs):
        return None

    def locator(self, *_args, **_kwargs):
        return _FakeLocator()


def test_response_object_normalizes_nested_data() -> None:
    """Verify nested station responses are normalized into plain dicts."""
    service = StationSyncService()

    assert service._response_object({"data": {"examUserIndex": "3240"}}) == {"examUserIndex": "3240"}
    assert service._response_object({"data": [{"examUserIndex": "3240"}]}) == {"examUserIndex": "3240"}


def test_response_list_normalizes_common_shapes() -> None:
    """Verify station responses with list wrappers are normalized into rows."""
    service = StationSyncService()

    assert service._response_list({"data": {"showList": [{"a": 1}, {"a": 2}]}}) == [{"a": 1}, {"a": 2}]
    assert service._response_list({"data": [{"a": 1}, {"a": 2}]}) == [{"a": 1}, {"a": 2}]


def test_parse_admission_ticket_payload_accepts_station_fields() -> None:
    """Verify admission ticket parsing accepts real station field names."""
    service = StationSyncService()

    payload = service._parse_admission_ticket_payload(
        {
            "data": {
                "admissionTicketNumber": "TK-001",
                "spotName": "某鉴定站",
                "spotAddress": "四川省成都市",
                "subject": [
                    {"type": "1", "examinationDate": "2026-06-01 09:00:00"},
                    {"type": "2", "examinationDate": "2026-06-01 14:00:00"},
                ],
            }
        }
    )

    assert payload["admissionTicketNo"] == "TK-001"
    assert payload["examSite"] == "某鉴定站"
    assert payload["examAddress"] == "四川省成都市"
    assert payload["theoryTime"] == {"time": "2026-06-01", "timeQuan": "上午"}
    assert payload["learnTime"] == {"time": "2026-06-01", "timeQuan": "下午"}


def test_parse_theory_preselect_payload_accepts_nested_lists() -> None:
    """Verify theory preselect parsing accepts list-like station payloads."""
    service = StationSyncService()

    payload = service._parse_theory_preselect_payload(
        {
            "data": {
                "showList": [
                    {"choiceStatus": "0", "startDate": "2026-06-01 09:00:00"},
                    {"choiceStatus": "1", "startDate": "2026-06-03 14:00:00", "spotName": "A考点", "spotAddress": "B地址"},
                ]
            }
        }
    )

    assert payload["theoryTime"] == {"time": "2026-06-03", "timeQuan": "下午"}
    assert payload["learnTime"] == {"time": "2026-06-03", "timeQuan": "上午"}
    assert payload["examSite"] == "A考点"
    assert payload["examAddress"] == "B地址"


def test_trace_collector_records_request_response_and_checkpoint() -> None:
    """Verify trace collector keeps request, response and page checkpoints."""
    trace = StationSyncTraceCollector("exam-time")
    page = _FakePage()
    request = _FakeRequest("https://station.example/queryCurrPrepareSignUpInfo", "POST", "{\"idCard\":\"***\"}")
    response = _FakeResponse("https://station.example/queryCurrPrepareSignUpInfo", {"success": True, "data": []})

    trace.record_request(request)
    trace.record_response(response)
    asyncio.run(trace.record_page_state(page, "login-opened"))
    trace.record_body(response.url, {"success": True})

    snapshot = trace.snapshot()

    assert snapshot["traceLabel"] == "exam-time"
    assert snapshot["eventCount"] == 4
    assert snapshot["events"][0]["kind"] == "request"
    assert snapshot["events"][1]["kind"] == "response"
    assert snapshot["events"][2]["kind"] == "checkpoint"
    assert snapshot["events"][3]["kind"] == "body"


def test_station_sync_runner_reuses_one_event_loop() -> None:
    """Verify station sync coroutines run on one long-lived event loop."""
    async def current_loop_id() -> int:
        return id(asyncio.get_running_loop())

    first_loop_id = run_station_sync_coroutine(current_loop_id())
    second_loop_id = run_station_sync_coroutine(current_loop_id())
    stop_station_sync_async_runner()

    assert first_loop_id == second_loop_id


def test_station_sync_runner_runs_many_with_limited_concurrency() -> None:
    """Verify station sync runner executes multiple station coroutines concurrently."""
    async def slow_value(value: int) -> int:
        await asyncio.sleep(0.1)
        return value

    started_at = time.monotonic()
    results = run_station_sync_coroutines([slow_value(index) for index in range(5)], concurrency=5)
    elapsed = time.monotonic() - started_at
    stop_station_sync_async_runner()

    assert results == [0, 1, 2, 3, 4]
    assert elapsed < 0.35


def test_build_audit_rejection_payload_returns_structured_result() -> None:
    """Verify rejected audit records are returned as a payload instead of an exception."""
    service = StationSyncService()

    payload = service._build_audit_rejection_payload({"lczt": "10", "ybmlczt": "", "shbz": "资料不符合要求"})

    assert payload["success"] is True
    assert payload["registrationStatus"] == "REJECTED"
    assert payload["auditRemark"] == "资料不符合要求"
    assert "未通过" in payload["message"]


def test_build_pre_registration_payload_keeps_status_10_as_success() -> None:
    """Verify status 10 with a returned pre-registration number is accepted."""
    service = StationSyncService()

    payload = service._build_pre_registration_payload({"lczt": "10", "ybmlczt": "10", "examUserIndex": "339"})

    assert payload["success"] is True
    assert payload["examUserIndex"] == "339"
    assert payload["stationSignupStatus"] == "10"
    assert payload["stationAuditStatus"] == "10"
    assert "预报名编号: 339" in payload["message"]
    assert "registrationStatus" not in payload


def test_standard_flow_fetches_index_when_audit_status_is_empty(monkeypatch) -> None:
    """Verify status 10 with yspzt=2 fetches the pre-registration number."""
    service = StationSyncService()
    page = _FakeStandardFlowPage()

    async def fake_login(_page, *, trace=None):
        return {"success": True, "data": {"prepareSignUpInfo": {"hasPrepareSignUp": "1", "lczt": "10", "ybmlczt": None, "yspzt": "2"}}}

    async def fake_try_request(_page, keyword: str, *, trace_label=None, trace=None):
        if keyword == "queryCurrPrepareSignUpInfo":
            return {
                "success": True,
                "data": {
                    "showList": [
                        {
                            "lczt": "10",
                            "ybmlczt": None,
                            "shbz": None,
                            "yspzt": "2",
                            "ybmzj": 9273499,
                        }
                    ]
                },
            }
        if keyword == "queryCurrPrepareSignUpIndexInfo":
            return {"success": True, "data": {"examUserIndex": "9273499"}}
        return None

    monkeypatch.setattr(service, "_login_with_captcha_retry", fake_login)
    monkeypatch.setattr(service, "_try_request_with_response", fake_try_request)

    payload = asyncio.run(service._run_standard_flow(page, id_card="513433199612254515", password="pass"))

    assert payload["success"] is True
    assert payload["examUserIndex"] == "9273499"
    assert payload["stationSignupStatus"] == "10"
    assert payload["stationAuditStatus"] == ""
    assert "预报名编号: 9273499" in payload["message"]
    assert "registrationStatus" not in payload


def test_standard_flow_prefers_pre_registration_index_over_stale_reject_remark(monkeypatch) -> None:
    """Verify a returned pre-registration number wins over a stale reject remark."""
    service = StationSyncService()
    page = _FakeStandardFlowPage()

    async def fake_login(_page, *, trace=None):
        return {"success": True, "data": {"prepareSignUpInfo": {"hasPrepareSignUp": "1", "lczt": "10", "ybmlczt": "10", "shbz": "请重新上传清晰的承诺书原件照片。", "yspzt": "2"}}}

    async def fake_try_request(_page, keyword: str, *, trace_label=None, trace=None):
        if keyword == "queryCurrPrepareSignUpInfo":
            return {
                "success": True,
                "data": {
                    "showList": [
                        {
                            "lczt": "10",
                            "ybmlczt": "10",
                            "shbz": "请重新上传清晰的承诺书原件照片。",
                            "yspzt": "2",
                            "ybmzj": 9269482,
                        }
                    ]
                },
            }
        if keyword == "queryCurrPrepareSignUpIndexInfo":
            return {"success": True, "data": {"examUserIndex": "5836"}}
        return None

    monkeypatch.setattr(service, "_login_with_captcha_retry", fake_login)
    monkeypatch.setattr(service, "_try_request_with_response", fake_try_request)

    payload = asyncio.run(service._run_standard_flow(page, id_card="511011199910113209", password="pass"))

    assert payload["success"] is True
    assert payload["examUserIndex"] == "5836"
    assert payload["stationSignupStatus"] == "10"
    assert payload["stationAuditStatus"] == "10"
    assert "预报名编号: 5836" in payload["message"]
    assert "registrationStatus" not in payload


def test_response_list_accepts_prepare_signup_info_object() -> None:
    """Verify prepareSignUpInfo objects can be normalized into a one-row list."""
    service = StationSyncService()

    rows = service._response_list({"data": {"prepareSignUpInfo": {"lczt": "10", "shbz": "资料不符合要求"}}}, "prepareSignUpInfo")

    assert rows == [{"lczt": "10", "shbz": "资料不符合要求"}]


def test_usable_signup_records_ignores_empty_no_signup_placeholder() -> None:
    """Verify empty hasPrepareSignUp=2 login payloads do not become status rows."""
    service = StationSyncService()

    rows = service._usable_signup_records(
        [
            {"hasPrepareSignUp": "2", "lczt": None, "ybmlczt": None, "shbz": None},
            {"hasPrepareSignUp": "1", "lczt": "10", "ybmlczt": "10"},
        ]
    )

    assert rows == [{"hasPrepareSignUp": "1", "lczt": "10", "ybmlczt": "10"}]


def test_parse_admission_ticket_payload_extracts_subject_times() -> None:
    """Verify admission ticket parsing keeps subject-level exam times."""
    service = StationSyncService()

    payload = service._parse_admission_ticket_payload(
        {
            "data": {
                "admissionTicketNumber": "TK-002",
                "subject": [
                    {"type": "1", "examinationDate": "2026-06-01 09:00:00"},
                    {"type": "2", "examinationDate": "2026-06-01 14:00:00"},
                ],
            }
        }
    )

    assert payload["admissionTicketNo"] == "TK-002"
    assert payload["theoryTime"] == {"time": "2026-06-01", "timeQuan": "上午"}
    assert payload["learnTime"] == {"time": "2026-06-01", "timeQuan": "下午"}


def _make_db():
    """Create one isolated SQLite database for station sync lifecycle tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def _seed_operator(db):
    """Seed one operator user."""
    role = UnifiedRole(id=1, code="SUPER_ADMIN", name="超级管理员", data_scope="ALL")
    user = UnifiedUser(id=1, username="admin", password_hash="hashed", real_name="管理员", status="ACTIVE", token_version=0, is_deleted=False)
    db.add_all([role, user, UnifiedUserRole(user_id=1, role_id=1)])
    db.commit()
    return user


def _seed_order(db):
    """Seed one order with one student and one material submission."""
    customer = Customer(customer_name="张三", phone="13800138000", owner_id=1, status="DEAL", is_deleted=False, created_by=1, updated_by=1)
    work_type = WorkType(code="FIRE", name="消防设施操作员", status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
    db.add_all([customer, work_type])
    db.flush()
    certificate = Certificate(certificate_name="消防设施操作员", certificate_code="CERT-001", work_type_id=work_type.id, status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
    student = Student(student_no="S0001", student_name="李四", phone="13800138000", id_card_no="510202198210134737", owner_id=1, student_status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
    db.add_all([certificate, student])
    db.flush()
    product = CourseProduct(product_code="CP0001", product_name="消防设施操作员", certificate_id=certificate.id, product_type="STANDARD_CLASS", sales_channel="OFFLINE", sale_price=1, status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
    db.add(product)
    db.flush()
    order = COrder(order_no="O0001", customer_id=customer.id, owner_id=1, customer_name="张三", phone="13800138000", product_id=product.id, product_name="消防设施操作员", amount=1, paid_amount=1, payment_status="PAID", status="PAID", enrollment_status="REVIEWING", certificate_id=certificate.id, student_id=student.id, is_deleted=False, created_by=1, updated_by=1)
    db.add(order)
    db.flush()
    submission = StudentMaterialSubmission(order_id=order.id, student_id=student.id, field_id=1, field_code="id_card", field_name="身份证号", review_status="PENDING", created_by=1, updated_by=1)
    arrangement = EducationExamArrangement(order_id=order.id, student_id=student.id, round_no=1, payment_no=1, attempt_no=1, registration_status="SUBMITTED", created_by=1, updated_by=1)
    db.add_all([submission, arrangement])
    db.flush()
    db.commit()
    return order, student


def _seed_order_with_exam_time(db, *, order_no: str, student_no: str, id_card_no: str, exam_time: datetime) -> tuple[COrder, Student]:
    """Seed one order with one student and one arrangement carrying an exam time."""
    customer = Customer(customer_name=f"客户{order_no}", phone=f"13800138{order_no[-2:]}", owner_id=1, status="DEAL", is_deleted=False, created_by=1, updated_by=1)
    work_type = db.query(WorkType).filter(WorkType.code == "FIRE").first()
    if work_type is None:
        work_type = WorkType(code="FIRE", name="消防设施操作员", status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
        db.add(work_type)
        db.flush()
    certificate = db.query(Certificate).filter(Certificate.work_type_id == work_type.id).first()
    if certificate is None:
        certificate = Certificate(certificate_name="消防设施操作员", certificate_code=f"CERT-{order_no}", work_type_id=work_type.id, status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
        db.add(certificate)
        db.flush()
    student = Student(student_no=student_no, student_name=f"学员{order_no}", phone=f"13800139{order_no[-2:]}", id_card_no=id_card_no, owner_id=1, student_status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
    db.add_all([customer, student])
    db.flush()
    order = COrder(order_no=order_no, customer_id=customer.id, owner_id=1, customer_name=customer.customer_name, phone=customer.phone, product_name="消防设施操作员", amount=1, paid_amount=1, payment_status="PAID", status="PAID", enrollment_status="REVIEWING", certificate_id=certificate.id, student_id=student.id, is_deleted=False, created_by=1, updated_by=1)
    db.add(order)
    db.flush()
    arrangement = EducationExamArrangement(order_id=order.id, student_id=student.id, round_no=1, payment_no=1, attempt_no=1, registration_status="SUBMITTED", preselected_exam_time=exam_time, created_by=1, updated_by=1)
    db.add(arrangement)
    db.commit()
    return order, student


def test_create_sync_task_marks_rejected_material(monkeypatch) -> None:
    """Verify rejected audit sync writes material review status and reason."""
    db = _make_db()
    user = _seed_operator(db)
    _seed_order(db)

    class _FakeService:
        async def get_exam_time(self, *, id_card: str, password: str, is_single_pass: bool = False, trace=None):
            return {"success": True, "message": "资料审核未通过, 审核备注: 资料不符合要求", "registrationStatus": "REJECTED", "auditRemark": "资料不符合要求", "stationSignupStatus": "10", "stationAuditStatus": ""}

    monkeypatch.setattr("app.services.education_lifecycle.get_station_sync_service", lambda: _FakeService())
    monkeypatch.setattr("app.services.education_lifecycle._station_password_for_student", lambda: "pass")

    result = create_sync_task(db, user, 1, "AUDIT_STATUS_SYNC")

    submission = db.query(StudentMaterialSubmission).filter(StudentMaterialSubmission.order_id == 1).first()
    arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == 1).first()
    assert result["taskStatus"] == "SUCCESS"
    assert submission.review_status == "REJECTED"
    assert submission.issue_reason == "资料不符合要求"
    assert arrangement.registration_status == "REJECTED"


def test_lifecycle_base_query_excludes_invalid_orders() -> None:
    """Verify invalid orders are removed from lifecycle workflows."""
    db = _make_db()
    user = _seed_operator(db)
    order, _student = _seed_order(db)
    order.order_effect_status = "INVALID"
    db.commit()

    rows = lifecycle_base_query(db, user).all()

    assert rows == []


def test_lifecycle_base_query_excludes_unpaid_orders() -> None:
    """Verify unpaid orders are removed from lifecycle workflows."""
    db = _make_db()
    user = _seed_operator(db)
    order, _student = _seed_order(db)
    order.payment_status = "UNPAID"
    order.status = "PENDING_PAY"
    order.paid_amount = 0
    db.commit()

    rows = lifecycle_base_query(db, user).all()

    assert rows == []


def test_lifecycle_base_query_keeps_orders_without_student_row() -> None:
    """Verify lifecycle rows still load when the student row is missing."""
    db = _make_db()
    user = _seed_operator(db)
    order, student = _seed_order(db)
    order.student_id = None
    db.commit()

    rows = lifecycle_base_query(db, user).all()
    assert len(rows) == 1
    row = _derived_lifecycle_rows(db, rows)[0]
    assert row["orderId"] == order.id
    assert row["studentId"] is None
    assert row["studentName"] == order.customer_name


def test_create_sync_task_stores_admission_ticket_exam_time(monkeypatch) -> None:
    """Verify admission ticket sync writes admission ticket time into arrangement."""
    db = _make_db()
    user = _seed_operator(db)
    _seed_order(db)

    class _FakeService:
        async def get_exam_time(self, *, id_card: str, password: str, is_single_pass: bool = False, trace=None):
            return {
                "success": True,
                "message": "查询成功",
                "stationSignupStatus": "60",
                "stationAuditStatus": "60",
                "admissionTicketNo": "TK-002",
                "theoryTime": {"time": "2026-05-29", "timeQuan": "上午"},
                "learnTime": {"time": "2026-05-29", "timeQuan": "下午"},
            }

    monkeypatch.setattr("app.services.education_lifecycle.get_station_sync_service", lambda: _FakeService())
    monkeypatch.setattr("app.services.education_lifecycle._station_password_for_student", lambda: "pass")
    arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == 1).first()
    arrangement.preselected_exam_time = datetime(2026, 5, 28, 9, 0)
    arrangement.makeup_type = "MAKEUP"
    db.commit()

    result = create_sync_task(db, user, 1, "ADMISSION_TICKET_SYNC")

    arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == 1).first()
    assert result["taskStatus"] == "SUCCESS"
    assert arrangement.admission_ticket_no == "TK-002"
    assert arrangement.admission_exam_time == datetime(2026, 5, 29, 9, 0)
    assert arrangement.preselected_exam_time == datetime(2026, 5, 28, 9, 0)
    assert arrangement.time_mismatch is True
    assert arrangement.makeup_type == "NORMAL"
    scores = {item.subject_type: item for item in db.query(EducationExamScore).filter(EducationExamScore.order_id == 1).all()}
    assert scores["THEORY"].exam_time == datetime(2026, 5, 29, 9, 0)
    assert scores["LEARN"].exam_time == datetime(2026, 5, 29, 14, 0)
    assert scores["THEORY"].makeup_type == "NORMAL"
    assert scores["LEARN"].makeup_type == "NORMAL"


def test_audit_sync_with_admission_fact_promotes_to_exam_time(monkeypatch) -> None:
    """Verify material-stage sync still promotes to exam time when admission data exists."""
    db = _make_db()
    user = _seed_operator(db)
    _seed_order(db)

    class _FakeService:
        async def get_exam_time(self, *, id_card: str, password: str, is_single_pass: bool = False, trace=None):
            return {
                "success": True,
                "message": "查询成功",
                "stationSignupStatus": "60",
                "stationAuditStatus": "60",
                "admissionTicketNo": "TK-003",
                "theoryTime": {"time": "2026-05-29", "timeQuan": "上午"},
                "learnTime": {"time": "2026-05-29", "timeQuan": "下午"},
            }

    monkeypatch.setattr("app.services.education_lifecycle.get_station_sync_service", lambda: _FakeService())
    monkeypatch.setattr("app.services.education_lifecycle._station_password_for_student", lambda: "pass")

    result = create_sync_task(db, user, 1, "AUDIT_STATUS_SYNC")

    arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == 1).first()
    assert result["taskStatus"] == "SUCCESS"
    assert arrangement.registration_status == "APPROVED"
    assert arrangement.admission_ticket_no == "TK-003"
    assert arrangement.admission_exam_time == datetime(2026, 5, 29, 9, 0)
    assert arrangement.is_shortlisted is True
    scores = {item.subject_type: item for item in db.query(EducationExamScore).filter(EducationExamScore.order_id == 1).all()}
    assert set(scores) == {"THEORY", "LEARN"}
    assert scores["THEORY"].pass_status == "UNKNOWN"
    assert scores["LEARN"].exam_time == datetime(2026, 5, 29, 14, 0)


def test_audit_sync_with_only_pre_registration_stays_not_shortlisted(monkeypatch) -> None:
    """Verify pre-registration number alone does not enter exam-time confirmation."""
    db = _make_db()
    user = _seed_operator(db)
    _seed_order(db)

    class _FakeService:
        async def get_exam_time(self, *, id_card: str, password: str, is_single_pass: bool = False, trace=None):
            return {
                "success": True,
                "message": "报名成功, 预报名编号: 339",
                "stationSignupStatus": "60",
                "stationAuditStatus": "60",
                "examUserIndex": "339",
            }

    monkeypatch.setattr("app.services.education_lifecycle.get_station_sync_service", lambda: _FakeService())
    monkeypatch.setattr("app.services.education_lifecycle._station_password_for_student", lambda: "pass")

    result = create_sync_task(db, user, 1, "AUDIT_STATUS_SYNC")

    arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == 1).first()
    assert result["taskStatus"] == "SUCCESS"
    assert arrangement.registration_status == "APPROVED"
    assert arrangement.pre_registration_no == "339"
    assert arrangement.is_shortlisted is False
    assert arrangement.shortlisted_at is None


def test_fire_operator_station_sync_targets_skip_invalid_orders() -> None:
    """Verify scheduled station scan excludes invalid lifecycle orders."""
    db = _make_db()
    try:
        valid_order, _ = _seed_order(db)
        certificate = db.query(Certificate).filter(Certificate.id == valid_order.certificate_id).first()
        invalid_customer = Customer(customer_name="王五", phone="13800138001", owner_id=1, status="DEAL", is_deleted=False, created_by=1, updated_by=1)
        db.add(invalid_customer)
        db.flush()
        invalid_student = Student(student_no="S0002", student_name="赵六", phone="13800138001", id_card_no="510202198210134738", owner_id=1, student_status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
        db.add(invalid_student)
        db.flush()
        invalid_order = COrder(
            order_no="O0002",
            customer_id=invalid_customer.id,
            owner_id=1,
            customer_name="王五",
            phone="13800138001",
            product_id=1,
            product_name="消防设施操作员",
            amount=1,
            paid_amount=0,
            payment_status="UNPAID",
            status="PENDING_PAY",
            enrollment_status="REVIEWING",
            certificate_id=certificate.id,
            certificate_name=certificate.certificate_name,
            student_id=invalid_student.id,
            order_effect_status="INVALID",
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
        db.add(invalid_order)
        db.flush()
        db.add(
            EducationExamArrangement(
                order_id=invalid_order.id,
                student_id=invalid_student.id,
                round_no=1,
                payment_no=1,
                attempt_no=1,
                registration_status="SUBMITTED",
                created_by=1,
                updated_by=1,
            )
        )
        db.commit()

        job = ScheduledJob(
            job_code="FIRE_AUDIT_SYNC_TEST",
            job_name="鉴定站报名审核同步测试",
            category="EDUCATION",
            handler_key="fire_operator_station_sync",
            enabled=False,
            running_status="IDLE",
            timeout_seconds=120,
            batch_size=20,
            interval_minutes=30,
            lookback_minutes=35,
            max_concurrency=1,
            retry_count=0,
            status="ACTIVE",
            settings={"workType": "FIRE_OPERATOR", "syncTaskTypes": ["SUBMITTED_ONLY"]},
        )
        db.add(job)
        db.commit()

        targets = _staff_target_query(db, job, "SUBMITTED_ONLY")

        assert any(item["orderId"] == valid_order.id for item in targets)
        assert all(item["orderId"] != invalid_order.id for item in targets)
    finally:
        db.close()


def test_fire_operator_score_due_targets_use_any_exam_time_and_skip_scored_orders() -> None:
    """Verify score sync targets due exam-time-confirming orders without effective scores."""
    db = _make_db()
    try:
        order, student = _seed_order(db)
        arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == order.id).first()
        arrangement.preselected_exam_time = datetime(2026, 6, 1, 9, 0)
        arrangement.admission_exam_time = None
        db.add(arrangement)
        db.commit()

        job = ScheduledJob(
            job_code="FIRE_SCORE_SYNC_TEST",
            job_name="鉴定站成绩同步测试",
            category="EDUCATION",
            handler_key="fire_operator_station_sync",
            enabled=False,
            running_status="IDLE",
            timeout_seconds=120,
            batch_size=20,
            interval_minutes=30,
            lookback_minutes=35,
            max_concurrency=1,
            retry_count=0,
            status="ACTIVE",
            settings={"workType": "FIRE_OPERATOR", "syncTaskTypes": ["SCORE_DUE"]},
        )
        db.add(job)
        db.commit()

        targets = _staff_target_query(db, job, "SCORE_DUE")
        assert any(item["orderId"] == order.id for item in targets)

        certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first()
        rule = EducationExamRule(
            work_type_id=certificate.work_type_id,
            rule_name="消防设施操作员考试规则",
            subject_mode="MULTI",
            free_makeup_count=1,
            status="ACTIVE",
            is_deleted=False,
            created_by=1,
            updated_by=1,
        )
        db.add(rule)
        db.flush()
        theory = EducationExamRuleSubject(rule_id=rule.id, subject_code="THEORY", subject_name="理论", pass_score=60, sort=1, required=True, created_by=1, updated_by=1)
        db.add(theory)
        db.flush()
        db.add(
            EducationExamScore(
                order_id=order.id,
                student_id=student.id,
                arrangement_id=arrangement.id,
                round_no=1,
                payment_no=1,
                attempt_no=1,
                makeup_type="NORMAL",
                rule_subject_id=theory.id,
                subject_type="THEORY",
                subject_name="理论",
                score=88,
                pass_status="PASSED",
                exam_time=datetime(2026, 6, 1, 9, 0),
                created_by=1,
                updated_by=1,
            )
        )
        db.commit()

        assert _staff_target_query(db, job, "SCORE_DUE") == []

        empty_score_order, empty_score_student = _seed_order_with_exam_time(
            db,
            order_no="O0002",
            student_no="S0002",
            id_card_no="510202198210134738",
            exam_time=datetime(2026, 6, 1, 9, 0),
        )
        empty_score_arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == empty_score_order.id).first()
        db.add(
            EducationExamScore(
                order_id=empty_score_order.id,
                student_id=empty_score_student.id,
                arrangement_id=empty_score_arrangement.id,
                round_no=1,
                payment_no=1,
                attempt_no=1,
                makeup_type="NORMAL",
                rule_subject_id=theory.id,
                subject_type="THEORY",
                subject_name="理论",
                score=None,
                pass_status="UNKNOWN",
                exam_time=datetime(2026, 6, 1, 9, 0),
                created_by=1,
                updated_by=1,
            )
        )
        db.commit()

        assert any(item["orderId"] == empty_score_order.id for item in _staff_target_query(db, job, "SCORE_DUE"))
    finally:
        db.close()


def test_score_sync_updates_legacy_subject_row_and_keeps_pending_practice(monkeypatch) -> None:
    """Verify station score sync updates existing legacy rows instead of creating duplicates."""
    db = _make_db()
    user = _seed_operator(db)
    order, student = _seed_order(db)
    certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first()
    rule = EducationExamRule(
        work_type_id=certificate.work_type_id,
        rule_name="消防设施操作员考试规则",
        subject_mode="MULTI",
        free_makeup_count=1,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(rule)
    db.flush()
    theory = EducationExamRuleSubject(rule_id=rule.id, subject_code="THEORY", subject_name="理论", pass_score=60, sort=1, required=True, created_by=user.id, updated_by=user.id)
    practice = EducationExamRuleSubject(rule_id=rule.id, subject_code="PRACTICE", subject_name="实操", pass_score=60, sort=2, required=True, created_by=user.id, updated_by=user.id)
    db.add_all([theory, practice])
    db.flush()
    arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == order.id).first()
    arrangement.preselected_exam_time = datetime(2026, 2, 5, 0, 0)
    arrangement.admission_exam_time = datetime(2026, 2, 5, 0, 0)
    db.add_all(
        [
            EducationExamScore(order_id=order.id, student_id=student.id, arrangement_id=arrangement.id, round_no=1, payment_no=1, attempt_no=1, makeup_type="NORMAL", rule_subject_id=practice.id, subject_type="PRACTICE", subject_name="实操", score=None, pass_status="UNKNOWN", exam_time=datetime(2026, 2, 5, 0, 0), legacy_exam_id=22915, created_by=user.id, updated_by=user.id),
            EducationExamScore(order_id=order.id, student_id=student.id, arrangement_id=arrangement.id, round_no=1, payment_no=1, attempt_no=1, makeup_type="NORMAL", rule_subject_id=theory.id, subject_type="THEORY", subject_name="理论", score=None, pass_status="UNKNOWN", exam_time=datetime(2026, 2, 5, 0, 0), legacy_exam_id=22915, created_by=user.id, updated_by=user.id),
        ]
    )
    db.commit()

    class _FakeService:
        async def get_exam_score(self, *, id_card: str, password: str, trace=None):
            return {
                "success": True,
                "message": "成绩查询成功",
                "theoryGrade": 81,
                "theoryPass": 1,
                "theoryTime": {"time": "2026-02-05", "timeQuan": "下午"},
                "learnGrade": None,
                "learnPass": None,
                "learnTime": {"time": "2026-02-05", "timeQuan": "上午"},
            }

    monkeypatch.setattr("app.services.education_lifecycle.get_station_sync_service", lambda: _FakeService())
    monkeypatch.setattr("app.services.education_lifecycle._station_password_for_student", lambda: "pass")

    result = create_sync_task(db, user, order.id, "SCORE_SYNC")

    rows = db.query(EducationExamScore).filter(EducationExamScore.order_id == order.id).order_by(EducationExamScore.subject_type.asc()).all()
    scores = {item.subject_type: item for item in rows}
    assert result["taskStatus"] == "SUCCESS"
    assert len(rows) == 2
    assert scores["THEORY"].score == 81
    assert scores["THEORY"].pass_status == "PASSED"
    assert scores["THEORY"].legacy_exam_id == 22915
    assert scores["PRACTICE"].score is None
    assert scores["PRACTICE"].pass_status == "UNKNOWN"


def test_score_sync_marks_station_exam_lack_two_as_absent(monkeypatch) -> None:
    """Verify station examLack=2 means absent while examLack=1 is a normal score."""
    db = _make_db()
    user = _seed_operator(db)
    order, student = _seed_order(db)
    certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first()
    rule = EducationExamRule(
        work_type_id=certificate.work_type_id,
        rule_name="消防设施操作员考试规则",
        subject_mode="MULTI",
        free_makeup_count=1,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(rule)
    db.flush()
    theory = EducationExamRuleSubject(rule_id=rule.id, subject_code="THEORY", subject_name="理论", pass_score=60, sort=1, required=True, created_by=user.id, updated_by=user.id)
    practice = EducationExamRuleSubject(rule_id=rule.id, subject_code="PRACTICE", subject_name="实操", pass_score=60, sort=2, required=True, created_by=user.id, updated_by=user.id)
    db.add_all([theory, practice])
    db.flush()
    arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == order.id).first()
    db.add_all(
        [
            EducationExamScore(order_id=order.id, student_id=student.id, arrangement_id=arrangement.id, round_no=1, payment_no=1, attempt_no=1, makeup_type="NORMAL", rule_subject_id=practice.id, subject_type="PRACTICE", subject_name="实操", score=None, pass_status="UNKNOWN", legacy_exam_id=22915, created_by=user.id, updated_by=user.id),
            EducationExamScore(order_id=order.id, student_id=student.id, arrangement_id=arrangement.id, round_no=1, payment_no=1, attempt_no=1, makeup_type="NORMAL", rule_subject_id=theory.id, subject_type="THEORY", subject_name="理论", score=None, pass_status="UNKNOWN", legacy_exam_id=22915, created_by=user.id, updated_by=user.id),
        ]
    )
    db.commit()

    class _FakeService:
        async def get_exam_score(self, *, id_card: str, password: str, trace=None):
            return {
                "success": True,
                "message": "成绩查询成功",
                "theoryGrade": "81.0",
                "theoryPass": 1,
                "theoryAbsent": "1",
                "theoryTime": {"time": "2026-02-05", "timeQuan": "下午"},
                "learnGrade": None,
                "learnPass": None,
                "learnAbsent": "2",
                "learnTime": None,
            }

    monkeypatch.setattr("app.services.education_lifecycle.get_station_sync_service", lambda: _FakeService())
    monkeypatch.setattr("app.services.education_lifecycle._station_password_for_student", lambda: "pass")

    create_sync_task(db, user, order.id, "SCORE_SYNC")

    scores = {item.subject_type: item for item in db.query(EducationExamScore).filter(EducationExamScore.order_id == order.id).all()}
    assert scores["THEORY"].score == 81
    assert scores["THEORY"].pass_status == "PASSED"
    assert scores["PRACTICE"].score is None
    assert scores["PRACTICE"].pass_status == "ABSENT"


def test_exam_detail_normalizes_first_attempt_makeup_type() -> None:
    """Verify the first exam attempt is returned as a normal attempt."""
    db = _make_db()
    user = _seed_operator(db)
    order, student = _seed_order(db)
    arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == order.id).first()
    arrangement.makeup_type = "MAKEUP"
    score = EducationExamScore(
        order_id=order.id,
        student_id=student.id,
        arrangement_id=arrangement.id,
        round_no=1,
        payment_no=1,
        attempt_no=1,
        makeup_type="MAKEUP",
        subject_type="THEORY",
        subject_name="理论",
        pass_status="UNKNOWN",
        exam_time=datetime(2026, 5, 29, 9, 0),
        exam_time_period="上午",
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(score)
    db.commit()

    detail = get_exam_score_detail(db, user, order.id)
    record = detail["records"][0]

    assert record["makeupType"] == "NORMAL"
    assert record["makeupTypeName"] == "正考"
    assert record["isMakeup"] is False
    assert db.query(EducationExamArrangement).filter(EducationExamArrangement.id == arrangement.id).first().makeup_type == "NORMAL"
    assert db.query(EducationExamScore).filter(EducationExamScore.id == score.id).first().makeup_type == "NORMAL"


def test_save_exam_rule_persists_exam_sites() -> None:
    """Verify exam rule site options are saved and returned with the rule."""
    db = _make_db()
    user = _seed_operator(db)
    order, _student = _seed_order(db)
    certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first()

    payload = ExamRuleSaveRequest.model_validate(
        {
            "workTypeId": certificate.work_type_id,
            "ruleName": "消防设施操作员考试规则",
            "subjectMode": "SINGLE",
            "timeNodes": [{"examMonthDay": "05-01", "sort": 1, "required": True}],
            "subjects": [{"subjectCode": "DEFAULT", "subjectName": "考试科目", "passScore": 60, "sort": 1, "required": True}],
            "sites": [{"siteName": "成都鉴定站", "sort": 1}, {"siteName": "绵阳鉴定站", "sort": 2}],
            "freeMakeupCount": 1,
            "freeMakeupValidDays": 365,
            "status": "ACTIVE",
        }
    )

    saved = save_exam_rule(db, user, payload)
    items, total = list_exam_rules(db, work_type_id=certificate.work_type_id)
    detail = get_exam_rule_detail(db, saved["id"])

    assert total == 1
    assert [item["siteName"] for item in saved["sites"]] == ["成都鉴定站", "绵阳鉴定站"]
    assert [item["siteName"] for item in items[0]["sites"]] == ["成都鉴定站", "绵阳鉴定站"]
    assert [item["siteName"] for item in detail["sites"]] == ["成都鉴定站", "绵阳鉴定站"]

    update_payload = ExamRuleSaveRequest.model_validate(
        {
            **payload.model_dump(by_alias=True),
            "sites": [{"siteName": "成都鉴定站", "sort": 1}],
        }
    )
    updated = save_exam_rule(db, user, update_payload, rule_id=saved["id"])

    assert [item["siteName"] for item in updated["sites"]] == ["成都鉴定站"]
    assert db.query(EducationExamRuleSite).filter(EducationExamRuleSite.rule_id == saved["id"], EducationExamRuleSite.is_deleted.is_(False)).count() == 1


def test_save_exam_scores_generates_fixed_full_attempt_subjects() -> None:
    """Verify full-subject attempts save fixed rule subjects and derive results."""
    db = _make_db()
    user = _seed_operator(db)
    order, _student = _seed_order(db)
    certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first()
    rule = EducationExamRule(
        work_type_id=certificate.work_type_id,
        rule_name="消防设施操作员考试规则",
        subject_mode="MULTI",
        free_makeup_count=1,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(rule)
    db.flush()
    theory = EducationExamRuleSubject(rule_id=rule.id, subject_code="THEORY", subject_name="理论", pass_score=60, sort=1, required=True, created_by=user.id, updated_by=user.id)
    learn = EducationExamRuleSubject(rule_id=rule.id, subject_code="LEARN", subject_name="实操", pass_score=70, sort=2, required=True, created_by=user.id, updated_by=user.id)
    db.add_all([theory, learn])
    db.commit()

    payload = ExamScoreSaveRequest.model_validate(
        {
            "batches": [
                {
                    "roundNo": 1,
                    "paymentNo": 1,
                    "attemptNo": 2,
                    "makeupType": "FREE_RETAKE",
                    "subjects": [{"ruleSubjectId": theory.id, "score": 59, "passStatus": "PASSED", "examTime": "2026-05-29T09:00:00"}],
                }
            ]
        }
    )

    detail = save_exam_scores(db, user, order.id, payload, operation_scope={"type": "ALL"})
    scores = {item.subject_type: item for item in db.query(EducationExamScore).filter(EducationExamScore.order_id == order.id).all()}

    assert set(scores) == {"THEORY", "LEARN"}
    assert scores["THEORY"].subject_name == "理论"
    assert scores["THEORY"].pass_status == "FAILED"
    assert scores["THEORY"].makeup_type == "FREE_RETAKE"
    assert scores["LEARN"].subject_name == "实操"
    assert scores["LEARN"].pass_status == "UNKNOWN"
    assert detail["examStatus"] == "WAIT_EXAM"


def test_update_exam_arrangement_creates_fixed_subject_exam_times() -> None:
    """Verify admission exam time creates rule-subject exam placeholders."""
    db = _make_db()
    user = _seed_operator(db)
    order, _student = _seed_order(db)
    certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first()
    rule = EducationExamRule(
        work_type_id=certificate.work_type_id,
        rule_name="消防设施操作员考试规则",
        subject_mode="MULTI",
        free_makeup_count=1,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(rule)
    db.flush()
    theory = EducationExamRuleSubject(rule_id=rule.id, subject_code="THEORY", subject_name="理论", pass_score=60, sort=1, required=True, created_by=user.id, updated_by=user.id)
    learn = EducationExamRuleSubject(rule_id=rule.id, subject_code="LEARN", subject_name="实操", pass_score=70, sort=2, required=True, created_by=user.id, updated_by=user.id)
    db.add_all([theory, learn])
    db.commit()

    payload = ExamArrangementUpdateRequest.model_validate(
        {
            "admissionExamTime": "2026-06-15",
            "admissionTicketNo": "ZK20260615001",
        }
    )

    result = update_exam_arrangement(db, user, order.id, payload)
    scores = {item.subject_type: item for item in db.query(EducationExamScore).filter(EducationExamScore.order_id == order.id).all()}

    assert result["subjects"] == ["理论", "实操"]
    assert set(scores) == {"THEORY", "LEARN"}
    assert scores["THEORY"].exam_time.date().isoformat() == "2026-06-15"
    assert scores["LEARN"].exam_time.date().isoformat() == "2026-06-15"
    assert scores["THEORY"].pass_status == "UNKNOWN"
    assert scores["LEARN"].pass_status == "UNKNOWN"


def test_save_exam_scores_keeps_fixed_subjects_when_payload_omits_them() -> None:
    """Verify fixed subjects are protected from accidental deletion."""
    db = _make_db()
    user = _seed_operator(db)
    order, student = _seed_order(db)
    certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first()
    rule = EducationExamRule(
        work_type_id=certificate.work_type_id,
        rule_name="消防设施操作员考试规则",
        subject_mode="MULTI",
        free_makeup_count=1,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(rule)
    db.flush()
    theory = EducationExamRuleSubject(rule_id=rule.id, subject_code="THEORY", subject_name="理论", pass_score=60, sort=1, required=True, created_by=user.id, updated_by=user.id)
    learn = EducationExamRuleSubject(rule_id=rule.id, subject_code="LEARN", subject_name="实操", pass_score=70, sort=2, required=True, created_by=user.id, updated_by=user.id)
    db.add_all([theory, learn])
    db.flush()
    db.add_all(
        [
            EducationExamScore(order_id=order.id, student_id=student.id, round_no=1, payment_no=1, attempt_no=1, makeup_type="NORMAL", rule_subject_id=theory.id, subject_type="THEORY", subject_name="理论", score=88, pass_status="PASSED", created_by=user.id, updated_by=user.id),
            EducationExamScore(order_id=order.id, student_id=student.id, round_no=1, payment_no=1, attempt_no=1, makeup_type="NORMAL", rule_subject_id=learn.id, subject_type="LEARN", subject_name="实操", score=91, pass_status="PASSED", created_by=user.id, updated_by=user.id),
        ]
    )
    db.commit()

    payload = ExamScoreSaveRequest.model_validate(
        {
            "batches": [
                {
                    "roundNo": 2,
                    "paymentNo": 2,
                    "attemptNo": 1,
                    "makeupType": "RETAKE",
                    "subjects": [{"subjectType": "THEORY", "subjectName": "理论", "score": 75, "passStatus": "PASSED"}],
                }
            ]
        }
    )

    save_exam_scores(db, user, order.id, payload, operation_scope={"type": "ALL"})
    normal_scores = db.query(EducationExamScore).filter(EducationExamScore.order_id == order.id, EducationExamScore.makeup_type == "NORMAL").all()

    assert {item.subject_type for item in normal_scores} == {"THEORY", "LEARN"}


def test_save_exam_scores_deletes_explicit_fixed_attempt() -> None:
    """Verify explicitly deleted fixed-subject attempts are removed."""
    db = _make_db()
    user = _seed_operator(db)
    order, student = _seed_order(db)
    certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first()
    rule = EducationExamRule(
        work_type_id=certificate.work_type_id,
        rule_name="消防设施操作员考试规则",
        subject_mode="MULTI",
        free_makeup_count=1,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(rule)
    db.flush()
    theory = EducationExamRuleSubject(rule_id=rule.id, subject_code="THEORY", subject_name="理论", pass_score=60, sort=1, required=True, created_by=user.id, updated_by=user.id)
    learn = EducationExamRuleSubject(rule_id=rule.id, subject_code="LEARN", subject_name="实操", pass_score=70, sort=2, required=True, created_by=user.id, updated_by=user.id)
    db.add_all([theory, learn])
    db.flush()
    arrangement = EducationExamArrangement(
        order_id=order.id,
        student_id=student.id,
        round_no=1,
        payment_no=1,
        attempt_no=1,
        makeup_type="NORMAL",
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(arrangement)
    db.flush()
    db.add_all(
        [
            EducationExamScore(order_id=order.id, student_id=student.id, arrangement_id=arrangement.id, round_no=1, payment_no=1, attempt_no=1, makeup_type="NORMAL", rule_subject_id=theory.id, subject_type="THEORY", subject_name="理论", score=88, pass_status="PASSED", created_by=user.id, updated_by=user.id),
            EducationExamScore(order_id=order.id, student_id=student.id, arrangement_id=arrangement.id, round_no=1, payment_no=1, attempt_no=1, makeup_type="NORMAL", rule_subject_id=learn.id, subject_type="LEARN", subject_name="实操", score=91, pass_status="PASSED", created_by=user.id, updated_by=user.id),
        ]
    )
    db.commit()

    payload = ExamScoreSaveRequest.model_validate(
        {
            "batches": [],
            "deletedAttempts": [{"roundNo": 1, "paymentNo": 1, "attemptNo": 1}],
        }
    )

    detail = save_exam_scores(db, user, order.id, payload, operation_scope={"type": "ALL"})

    assert db.query(EducationExamScore).filter(EducationExamScore.order_id == order.id).count() == 0
    assert db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == order.id).count() == 0
    assert detail["batches"] == []


def test_save_exam_scores_generates_makeup_subjects_from_previous_failures() -> None:
    """Verify makeup attempts are limited to the previous failed subjects."""
    db = _make_db()
    user = _seed_operator(db)
    order, student = _seed_order(db)
    certificate = db.query(Certificate).filter(Certificate.id == order.certificate_id).first()
    rule = EducationExamRule(
        work_type_id=certificate.work_type_id,
        rule_name="消防设施操作员考试规则",
        subject_mode="MULTI",
        free_makeup_count=1,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(rule)
    db.flush()
    theory = EducationExamRuleSubject(rule_id=rule.id, subject_code="THEORY", subject_name="理论", pass_score=60, sort=1, required=True, created_by=user.id, updated_by=user.id)
    learn = EducationExamRuleSubject(rule_id=rule.id, subject_code="LEARN", subject_name="实操", pass_score=70, sort=2, required=True, created_by=user.id, updated_by=user.id)
    db.add_all([theory, learn])
    db.flush()
    db.add_all(
        [
            EducationExamScore(order_id=order.id, student_id=student.id, round_no=1, payment_no=1, attempt_no=1, makeup_type="NORMAL", rule_subject_id=theory.id, subject_type="THEORY", subject_name="理论", score=88, pass_status="PASSED", created_by=user.id, updated_by=user.id),
            EducationExamScore(order_id=order.id, student_id=student.id, round_no=1, payment_no=1, attempt_no=1, makeup_type="NORMAL", rule_subject_id=learn.id, subject_type="LEARN", subject_name="实操", score=55, pass_status="FAILED", created_by=user.id, updated_by=user.id),
        ]
    )
    db.commit()

    payload = ExamScoreSaveRequest.model_validate(
        {
            "batches": [
                {
                    "roundNo": 1,
                    "paymentNo": 1,
                    "attemptNo": 2,
                    "makeupType": "MAKEUP",
                    "subjects": [],
                }
            ]
        }
    )

    save_exam_scores(db, user, order.id, payload, operation_scope={"type": "ALL"})
    makeup_scores = db.query(EducationExamScore).filter(EducationExamScore.order_id == order.id, EducationExamScore.makeup_type == "MAKEUP").all()

    assert len(makeup_scores) == 1
    assert makeup_scores[0].subject_type == "LEARN"
    assert makeup_scores[0].subject_name == "实操"
    assert makeup_scores[0].pass_status == "UNKNOWN"


def test_lifecycle_list_uses_sync_task_material_rejection_reason() -> None:
    """Verify material rejection reason falls back to station sync task payload."""
    db = _make_db()
    user = _seed_operator(db)
    order, _student = _seed_order(db)
    for submission in db.query(StudentMaterialSubmission).filter(StudentMaterialSubmission.order_id == order.id).all():
        submission.review_status = "PENDING"
        submission.issue_reason = None
    arrangement = db.query(EducationExamArrangement).filter(EducationExamArrangement.order_id == order.id).first()
    arrangement.registration_status = "REJECTED"
    arrangement.remark = None
    task = EducationSyncTask(
        order_id=order.id,
        student_id=order.student_id,
        task_type="AUDIT_STATUS_SYNC",
        task_status="SUCCESS",
        response_summary={"stationPayload": {"auditRemark": "身份证照片不清晰"}},
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(task)
    db.commit()

    row = (
        db.query(COrder, Student, Certificate, WorkType)
        .join(Student, COrder.student_id == Student.id)
        .outerjoin(Certificate, COrder.certificate_id == Certificate.id)
        .outerjoin(WorkType, Certificate.work_type_id == WorkType.id)
        .filter(COrder.id == order.id)
        .first()
    )
    items = _derived_lifecycle_rows(db, [row], material_status_map={order.id: "REJECTED"})

    assert items[0]["materialIssueReason"] == "身份证照片不清晰"


def test_list_sync_tasks_returns_history_detail() -> None:
    """Verify sync task history API returns request and response summaries."""
    db = _make_db()
    user = _seed_operator(db)
    order, _student = _seed_order(db)
    task = EducationSyncTask(
        order_id=order.id,
        student_id=order.student_id,
        task_type="AUDIT_STATUS_SYNC",
        task_status="FAILED",
        error_message="资料审核未通过",
        request_payload={"idCardNoMasked": "5102**********4737"},
        response_summary={"message": "资料审核未通过", "stationPayload": {"auditRemark": "资料缺失"}},
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(task)
    db.commit()

    result = list_sync_tasks(db, user, order.id)

    assert result["total"] == 1
    assert result["items"][0]["taskStatus"] == "FAILED"
    assert result["items"][0]["requestPayload"]["idCardNoMasked"] == "5102**********4737"
    assert result["items"][0]["responseSummary"]["stationPayload"]["auditRemark"] == "资料缺失"
