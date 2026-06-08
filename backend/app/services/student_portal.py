from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from random import SystemRandom
from typing import Any

from jose import JWTError, jwt
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.core.security import create_token
from app.models.business import COrder, Student
from app.models.education_lifecycle import StudentMaterialField, StudentMaterialSubmission
from app.schemas.education_lifecycle import MaterialSubmissionSaveRequest
from app.schemas.student_portal import StudentMaterialSaveRequest
from app.services.education_lifecycle import get_material_submissions, save_material_submissions
from app.services.storage import create_private_access_url, create_upload_credential


STUDENT_TOKEN_VERSION = 0
SMS_CODE_EXPIRES_SECONDS = 300
SMS_CODE_RESEND_SECONDS = 60
STUDENT_MATERIAL_BIZ_TYPE = "student/material"
_CODE_RANDOM = SystemRandom()
_SMS_CODES: dict[str, dict[str, Any]] = {}


@dataclass
class StudentActor:
    """Minimal actor object accepted by existing material-save service."""

    id: int
    username: str
    real_name: str


def normalize_phone(value: str) -> str:
    """Normalize one phone number for student lookup."""
    digits = "".join(ch for ch in value if ch.isdigit())
    return digits or value.strip()


def serialize_student(student: Student) -> dict[str, Any]:
    """Serialize the current student for the student portal."""
    return {
        "id": student.id,
        "studentNo": student.student_no,
        "studentName": student.student_name,
        "phone": student.phone,
    }


def _debug_sms_enabled() -> bool:
    """Return whether SMS code can be returned in the response."""
    return get_settings().app_env.strip().lower() not in {"prod", "production"}


def _find_student_by_phone(db: Session, phone: str) -> Student:
    """Find an active student by normalized phone."""
    normalized_phone = normalize_phone(phone)
    student = (
        db.query(Student)
        .filter(
            Student.phone == normalized_phone,
            Student.is_deleted.is_(False),
            Student.student_status == "ACTIVE",
        )
        .first()
    )
    if student is None:
        raise AppError("STUDENT-PORTAL-STUDENT-NOT-FOUND", "未找到学员信息，请联系老师或机构确认手机号", 404)
    return student


def send_student_sms_code(db: Session, phone: str) -> dict[str, Any]:
    """Generate and store one student login code."""
    student = _find_student_by_phone(db, phone)
    normalized_phone = normalize_phone(phone)
    now = datetime.now(UTC)
    existing = _SMS_CODES.get(normalized_phone)
    if existing and existing.get("sent_at") and now - existing["sent_at"] < timedelta(seconds=SMS_CODE_RESEND_SECONDS):
        raise AppError("STUDENT-PORTAL-SMS-TOO-FREQUENT", "验证码发送太频繁，请稍后再试", 429)
    code = f"{_CODE_RANDOM.randint(0, 999999):06d}"
    _SMS_CODES[normalized_phone] = {
        "code": code,
        "student_id": student.id,
        "sent_at": now,
        "expires_at": now + timedelta(seconds=SMS_CODE_EXPIRES_SECONDS),
        "failed_count": 0,
    }
    set_audit_target("student", student.id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】获取登录验证码")
    result = {"expiresIn": SMS_CODE_EXPIRES_SECONDS, "debug": _debug_sms_enabled()}
    if result["debug"]:
        result["code"] = code
    return result


def _build_student_token_payload(student: Student) -> dict[str, Any]:
    """Build student portal token payload."""
    settings = get_settings()
    return {
        "accessToken": create_token(str(student.id), "student_access", STUDENT_TOKEN_VERSION, settings.jwt_access_token_expire_minutes),
        "refreshToken": create_token(str(student.id), "student_refresh", STUDENT_TOKEN_VERSION, settings.jwt_refresh_token_expire_minutes),
        "tokenType": "Bearer",
        "expiresIn": settings.jwt_access_token_expire_minutes * 60,
        "refreshExpiresIn": settings.jwt_refresh_token_expire_minutes * 60,
    }


def login_student(db: Session, phone: str, code: str) -> dict[str, Any]:
    """Login one existing student with phone and code."""
    student = _find_student_by_phone(db, phone)
    normalized_phone = normalize_phone(phone)
    record = _SMS_CODES.get(normalized_phone)
    if record is None or record.get("student_id") != student.id:
        raise AppError("STUDENT-PORTAL-SMS-NOT-SENT", "请先获取验证码", 400)
    if datetime.now(UTC) > record["expires_at"]:
        _SMS_CODES.pop(normalized_phone, None)
        raise AppError("STUDENT-PORTAL-SMS-EXPIRED", "验证码已过期，请重新获取", 400)
    if str(code).strip() != record["code"]:
        record["failed_count"] = int(record.get("failed_count") or 0) + 1
        if record["failed_count"] >= 5:
            _SMS_CODES.pop(normalized_phone, None)
        raise AppError("STUDENT-PORTAL-SMS-INVALID", "验证码错误", 400)
    _SMS_CODES.pop(normalized_phone, None)
    set_audit_target("student", student.id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】登录学员端")
    return {
        "token": _build_student_token_payload(student),
        "student": serialize_student(student),
    }


def refresh_student_login(db: Session, refresh_token: str) -> dict[str, Any]:
    """Refresh one student login."""
    settings = get_settings()
    try:
        decoded = jwt.decode(
            refresh_token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
    except JWTError as exc:
        raise AppError("STUDENT-PORTAL-UNAUTHORIZED", "登录已失效，请重新登录", 401) from exc
    if decoded.get("type") != "student_refresh" or int(decoded.get("tokenVersion", -1)) != STUDENT_TOKEN_VERSION:
        raise AppError("STUDENT-PORTAL-UNAUTHORIZED", "登录已失效，请重新登录", 401)
    student = db.query(Student).filter(Student.id == int(decoded["sub"]), Student.is_deleted.is_(False)).first()
    if student is None or student.student_status != "ACTIVE":
        raise AppError("STUDENT-PORTAL-UNAUTHORIZED", "登录已失效，请重新登录", 401)
    return {
        "token": _build_student_token_payload(student),
        "student": serialize_student(student),
    }


def current_student_payload(db: Session, student: Student) -> dict[str, Any]:
    """Return current student profile summary."""
    payload = serialize_student(student)
    order = _student_order_for_materials(db, student)
    payload["materialStatus"] = _student_material_status(db, student, order.id) if order else "NOT_STARTED"
    return payload


def _student_order_for_materials(db: Session, student: Student) -> COrder | None:
    """Return the latest material order for one student."""
    query = db.query(COrder).filter(
        COrder.student_id == student.id,
        COrder.is_deleted.is_(False),
        or_(COrder.order_effect_status.is_(None), COrder.order_effect_status == "VALID"),
    )
    if student.latest_order_id:
        latest = query.filter(COrder.id == student.latest_order_id).first()
        if latest is not None:
            return latest
    return query.order_by(COrder.created_at.desc().nullslast(), COrder.id.desc()).first()


def _student_actor(student: Student) -> StudentActor:
    """Build a lightweight student actor."""
    return StudentActor(id=student.id, username=student.phone, real_name=student.student_name)


def _completion_for_materials(data: dict[str, Any]) -> dict[str, Any]:
    """Calculate required material completion from template and submissions."""
    fields = ((data.get("template") or {}).get("fields") or []) if isinstance(data.get("template"), dict) else []
    required_fields = [field for field in fields if field.get("isRequired") and field.get("allowStudentFill", True)]
    submissions = data.get("items") if isinstance(data.get("items"), list) else []
    submission_map = {item.get("fieldId"): item for item in submissions if isinstance(item, dict)}
    missing: list[str] = []
    for field in required_fields:
        item = submission_map.get(field.get("fieldId")) or {}
        has_value = _has_material_value(item.get("valueText"), item.get("valueJson"), item.get("fileItems"))
        if not has_value:
            missing.append(str(field.get("fieldCode") or field.get("fieldId")))
    return {
        "requiredTotal": len(required_fields),
        "requiredFilled": max(0, len(required_fields) - len(missing)),
        "missingFieldCodes": missing,
    }


def _has_material_value(value_text: Any, value_json: Any, file_items: Any) -> bool:
    """Return whether one material submission has a meaningful value."""
    if isinstance(value_text, str) and value_text.strip():
        return True
    if value_json not in (None, "", [], {}):
        return True
    return bool(file_items)


def _student_material_status(db: Session, student: Student, order_id: int) -> str:
    """Return simplified student material status for one order."""
    data = get_material_submissions(db, _student_actor(student), order_id)  # type: ignore[arg-type]
    completion = _completion_for_materials(data)
    if completion["requiredTotal"] == 0 and not data.get("items"):
        return "NOT_STARTED"
    return "COMPLETED" if not completion["missingFieldCodes"] else "FILLING"


def get_student_materials(db: Session, student: Student) -> dict[str, Any]:
    """Return the configured material form and current submissions for one student."""
    order = _student_order_for_materials(db, student)
    if order is None:
        raise AppError("STUDENT-PORTAL-ORDER-NOT-FOUND", "未找到需要填写资料的报名订单，请联系老师处理", 404)
    data = get_material_submissions(db, _student_actor(student), order.id)  # type: ignore[arg-type]
    data["student"] = serialize_student(student)
    data["order"] = {
        "id": order.id,
        "orderNo": order.order_no,
        "productName": order.product_name,
        "certificateName": order.certificate_name,
    }
    data["completion"] = _completion_for_materials(data)
    data["materialStatus"] = "COMPLETED" if not data["completion"]["missingFieldCodes"] else ("FILLING" if data.get("items") else "NOT_STARTED")
    return data


def save_student_materials(db: Session, student: Student, payload: StudentMaterialSaveRequest) -> dict[str, Any]:
    """Save material submissions for the current student."""
    order = _student_order_for_materials(db, student)
    if order is None:
        raise AppError("STUDENT-PORTAL-ORDER-NOT-FOUND", "未找到需要填写资料的报名订单，请联系老师处理", 404)
    material_context = get_material_submissions(db, _student_actor(student), order.id)  # type: ignore[arg-type]
    field_map = {
        field.get("fieldId"): field
        for field in ((material_context.get("template") or {}).get("fields") or [])
        if isinstance(field, dict)
    }
    for item in payload.items:
        field = field_map.get(item.field_id)
        if field is None:
            raise AppError("STUDENT-PORTAL-MATERIAL-FIELD-NOT-FOUND", "提交的资料字段不属于当前模板", 400)
        if not field.get("allowStudentFill", True):
            raise AppError("STUDENT-PORTAL-MATERIAL-FIELD-NOT-ALLOW", "该资料字段不允许学员填写", 400)
    material_payload = MaterialSubmissionSaveRequest(items=payload.items)
    data = save_material_submissions(db, _student_actor(student), order.id, material_payload)  # type: ignore[arg-type]
    data["studentId"] = student.id
    data["orderId"] = order.id
    data["completion"] = _completion_for_materials(get_student_materials(db, student))
    data["materialStatus"] = "COMPLETED" if not data["completion"]["missingFieldCodes"] else "FILLING"
    set_audit_target("student_material_submission", order.id, f"学员{student.student_name}资料")
    set_audit_content(f"学员【{student.student_name}】保存报名资料")
    set_audit_diff({"orderId": order.id, "submittedFields": len(payload.items), "materialStatus": data["materialStatus"]})
    return data


def create_student_upload_credential(db: Session, student: Student, filename: str, field_code: str | None = None) -> dict[str, Any]:
    """Create one private upload credential for student material."""
    if field_code:
        exists = (
            db.query(StudentMaterialField.id)
            .filter(StudentMaterialField.field_code == field_code, StudentMaterialField.is_deleted.is_(False))
            .first()
        )
        if exists is None:
            raise AppError("STUDENT-PORTAL-MATERIAL-FIELD-NOT-FOUND", "资料字段不存在", 404)
    set_audit_target("student", student.id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】获取报名资料上传凭证")
    return create_upload_credential(filename=filename, biz_type=STUDENT_MATERIAL_BIZ_TYPE, visibility="PRIVATE")


def _file_items_contain_key(file_items: Any, key: str) -> bool:
    """Return whether serialized file items contain a storage key."""
    if not isinstance(file_items, list):
        return False
    return any(isinstance(item, dict) and item.get("key") == key for item in file_items)


def assert_student_material_file_access(db: Session, student: Student, key: str, field_code: str | None = None) -> None:
    """Ensure a student can access one material file key."""
    query = (
        db.query(StudentMaterialSubmission)
        .join(COrder, StudentMaterialSubmission.order_id == COrder.id)
        .filter(
            StudentMaterialSubmission.student_id == student.id,
            COrder.student_id == student.id,
            COrder.is_deleted.is_(False),
        )
    )
    if field_code:
        query = query.filter(StudentMaterialSubmission.field_code == field_code)
    for item in query.all():
        if _file_items_contain_key(item.file_items, key):
            return
    raise AppError("STUDENT-PORTAL-FILE-FORBIDDEN", "无权访问该资料文件", 403)


def create_student_file_access_url(
    db: Session,
    student: Student,
    key: str,
    expires_seconds: int = 600,
    field_code: str | None = None,
) -> dict[str, Any]:
    """Create a short-lived URL for one student material file."""
    assert_student_material_file_access(db, student, key, field_code)
    set_audit_target("student_material_file", student.id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】访问报名资料文件")
    return create_private_access_url(key=key, visibility="PRIVATE", expires_seconds=expires_seconds)
