from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from app.services.station_sync.service import StationSyncService, StationSyncTraceCollector
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.auth import UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.business import COrder, Student, Customer
from app.models.certificate import Certificate, WorkType
from app.models.education_lifecycle import EducationExamArrangement, EducationExamRule, EducationExamRuleSubject, EducationExamScore, EducationSyncTask, StudentMaterialSubmission
from app.services.education_lifecycle import _derived_lifecycle_rows, create_sync_task, get_exam_score_detail, list_sync_tasks, save_exam_scores
from app.schemas.education_lifecycle import ExamScoreSaveRequest
from app.core.config import get_settings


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


def test_build_audit_rejection_payload_returns_structured_result() -> None:
    """Verify rejected audit records are returned as a payload instead of an exception."""
    service = StationSyncService()

    payload = service._build_audit_rejection_payload({"lczt": "10", "ybmlczt": "", "shbz": "资料不符合要求"})

    assert payload["success"] is True
    assert payload["registrationStatus"] == "REJECTED"
    assert payload["auditRemark"] == "资料不符合要求"
    assert "未通过" in payload["message"]


def test_response_list_accepts_prepare_signup_info_object() -> None:
    """Verify prepareSignUpInfo objects can be normalized into a one-row list."""
    service = StationSyncService()

    rows = service._response_list({"data": {"prepareSignUpInfo": {"lczt": "10", "shbz": "资料不符合要求"}}}, "prepareSignUpInfo")

    assert rows == [{"lczt": "10", "shbz": "资料不符合要求"}]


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
    order = COrder(order_no="O0001", customer_id=customer.id, owner_id=1, customer_name="张三", phone="13800138000", product_name="消防设施操作员", amount=1, paid_amount=0, payment_status="UNPAID", status="PENDING_PAY", enrollment_status="REVIEWING", certificate_id=certificate.id, student_id=student.id, is_deleted=False, created_by=1, updated_by=1)
    db.add(order)
    db.flush()
    submission = StudentMaterialSubmission(order_id=order.id, student_id=student.id, field_id=1, field_code="id_card", field_name="身份证号", review_status="PENDING", created_by=1, updated_by=1)
    arrangement = EducationExamArrangement(order_id=order.id, student_id=student.id, round_no=1, payment_no=1, attempt_no=1, registration_status="SUBMITTED", created_by=1, updated_by=1)
    db.add_all([submission, arrangement])
    db.flush()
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

    detail = save_exam_scores(db, user, order.id, payload)
    scores = {item.subject_type: item for item in db.query(EducationExamScore).filter(EducationExamScore.order_id == order.id).all()}

    assert set(scores) == {"THEORY", "LEARN"}
    assert scores["THEORY"].subject_name == "理论"
    assert scores["THEORY"].pass_status == "FAILED"
    assert scores["THEORY"].makeup_type == "FREE_RETAKE"
    assert scores["LEARN"].subject_name == "实操"
    assert scores["LEARN"].pass_status == "UNKNOWN"
    assert detail["examStatus"] == "WAIT_EXAM"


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

    save_exam_scores(db, user, order.id, payload)
    normal_scores = db.query(EducationExamScore).filter(EducationExamScore.order_id == order.id, EducationExamScore.makeup_type == "NORMAL").all()

    assert {item.subject_type for item in normal_scores} == {"THEORY", "LEARN"}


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

    save_exam_scores(db, user, order.id, payload)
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
