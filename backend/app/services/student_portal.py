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
from app.models.auth import UnifiedUser, UnifiedUserWechatProfile
from app.models.booking import EducationClass, EducationClassStudent
from app.models.business import COrder, Student
from app.models.education_lifecycle import StudentMaterialField, StudentMaterialSubmission
from app.schemas.education_lifecycle import MaterialSubmissionSaveRequest
from app.schemas.student_portal import (
    StudentBasicProfileRequest,
    StudentEducationCertificateOcrRequest,
    StudentIdCardOcrRequest,
    StudentMaterialSaveRequest,
)
from app.services.education_lifecycle import add_material_flow_record, get_material_submissions, save_material_submissions
from app.services.storage import create_private_access_url, create_upload_credential
from app.services.students import EFFECTIVE_ORDER_STATUSES, serialize_student_order_preview
from app.services.students import _file_asset_payload, _normalize_json, _normalize_text
from app.services.students import _student_learning_payload
from app.services.student_todos import (
    complete_student_todo_by_business,
    get_current_student_todo_summary,
)
from app.services.vision_recognition import recognize_education_certificate, recognize_id_card


STUDENT_TOKEN_VERSION = 0
SMS_CODE_EXPIRES_SECONDS = 300
SMS_CODE_RESEND_SECONDS = 60
STUDENT_MATERIAL_BIZ_TYPE = "student/material"
STUDENT_AVATAR_BIZ_TYPE = "student/avatar"
STUDENT_ID_CARD_BIZ_TYPE = "student/id-card"
STUDENT_EDUCATION_CERTIFICATE_BIZ_TYPE = "student/education-certificate"
STUDENT_CANDIDATE_PHOTO_BIZ_TYPE = "student/candidate-photo"
STUDENT_BASIC_PROFILE_FILE_FIELD_CODES = {"avatar", "id_card_front", "id_card_back", "education_certificate", "candidate_photo"}
MIGRATED_BASIC_PROFILE_MATERIAL_FIELD_CODES = {
    "fire_signup_school_name",
    "fire_signup_major_name",
    "fire_signup_graduation_date",
    "fire_signup_education_certificate",
}
MIGRATED_BASIC_PROFILE_REVIEW_GROUPS = {
    "education": {
        "fire_signup_school_name",
        "fire_signup_major_name",
        "fire_signup_graduation_date",
        "fire_signup_education_certificate",
    },
}
STUDENT_PORTAL_EXCLUDED_ORDER_STATUSES = {"CANCELED", "CANCELLED", "REFUNDED"}
STUDENT_PORTAL_EXCLUDED_REFUND_STATUSES = {"REFUNDED", "REFUND_SUCCESS"}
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


def _file_asset_view_payload(file_item: dict | None, *, expires_seconds: int = 600) -> dict | None:
    """Return one stored file asset with a short-lived accessible URL."""
    file_data = _file_asset_payload(file_item)
    if not file_data:
        return None
    if not file_data.get("url"):
        file_data["url"] = create_private_access_url(
            key=str(file_data["key"]),
            visibility=file_data.get("visibility") or "PRIVATE",
            expires_seconds=expires_seconds,
        )["url"]
    if not file_data.get("previewUrl"):
        file_data["previewUrl"] = file_data["url"]
    return file_data


def serialize_student(student: Student) -> dict[str, Any]:
    """Serialize the current student for the student portal."""
    return {
        "id": student.id,
        "studentNo": student.student_no,
        "studentName": student.student_name,
        "phone": student.phone,
        "avatar": student.avatar,
        "idCardNo": student.id_card_no,
        "gender": student.gender,
        "email": student.email,
        "age": student.age,
        "nation": student.nation,
        "householdRegion": student.household_region,
        "idCardAddress": student.id_card_address,
        "idCardValidPeriod": student.id_card_valid_period,
        "idCardFrontFile": _file_asset_view_payload(student.id_card_front_file),
        "idCardBackFile": _file_asset_view_payload(student.id_card_back_file),
        "idCardOcrStatus": student.id_card_ocr_status,
        "idCardOcrAt": student.id_card_ocr_at.isoformat() if student.id_card_ocr_at else None,
        "schoolName": student.school_name,
        "graduationDate": student.graduation_date,
        "educationCertificateFile": _file_asset_view_payload(student.education_certificate_file),
        "educationCertificateOcrStatus": student.education_certificate_ocr_status,
        "educationCertificateOcrAt": student.education_certificate_ocr_at.isoformat() if student.education_certificate_ocr_at else None,
        "candidatePhotoFile": _file_asset_view_payload(student.candidate_photo_file),
    }


def serialize_student_basic_profile(student: Student) -> dict[str, Any]:
    """Serialize current student's basic identity profile."""
    return {
        **serialize_student(student),
        "wechat": student.wechat,
        "educationLevel": student.education_level,
        "region": student.region,
        "isEmployed": student.is_employed,
        "companyName": student.company_name,
        "companyPost": student.company_post,
        "contactAddress": student.contact_address,
        "idCardOcrRaw": student.id_card_ocr_raw,
        "educationCertificateOcrRaw": student.education_certificate_ocr_raw,
    }


def _debug_sms_enabled() -> bool:
    """Return whether SMS code can be returned in the response."""
    return get_settings().app_env.strip().lower() not in {"prod", "production"}


def _find_student_by_phone(db: Session, phone: str) -> Student:
    """Find a non-deleted student by normalized phone."""
    normalized_phone = normalize_phone(phone)
    student = (
        db.query(Student)
        .filter(
            Student.phone == normalized_phone,
            Student.is_deleted.is_(False),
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


def _student_portal_active_order_filters() -> tuple[Any, ...]:
    """Return common filters for orders that still grant student portal service access."""
    return (
        COrder.is_deleted.is_(False),
        COrder.product_id.isnot(None),
        COrder.order_effect_status == "VALID",
        COrder.status.in_(sorted(EFFECTIVE_ORDER_STATUSES)),
        or_(COrder.status.is_(None), COrder.status.notin_(sorted(STUDENT_PORTAL_EXCLUDED_ORDER_STATUSES))),
        or_(COrder.payment_status.is_(None), COrder.payment_status.notin_(sorted(STUDENT_PORTAL_EXCLUDED_ORDER_STATUSES))),
        or_(COrder.refund_status.is_(None), COrder.refund_status.notin_(sorted(STUDENT_PORTAL_EXCLUDED_REFUND_STATUSES))),
    )


def _student_login_order_previews(db: Session, student: Student) -> list[dict[str, Any]]:
    """Return effective student order previews used by the login selection flow."""
    rows = (
        db.query(COrder)
        .filter(
            COrder.student_id == student.id,
            *_student_portal_active_order_filters(),
        )
        .order_by(COrder.created_at.desc().nullslast(), COrder.id.desc())
        .all()
    )
    latest_order_id = student.latest_order_id
    previews: list[dict[str, Any]] = []
    for row in rows:
        preview = serialize_student_order_preview(row)
        preview["isCurrent"] = row.id == latest_order_id
        preview["selectionTitle"] = row.certificate_name or row.product_name
        preview["selectionSubtitle"] = (
            row.expire_at.date().isoformat() if getattr(row, "expire_at", None) else (row.created_at.date().isoformat() if getattr(row, "created_at", None) else "")
        )
        previews.append(preview)
    return previews


def _student_display_name(student: Student) -> str:
    """Return a short display name for the current student."""
    name = _normalize_text(student.student_name) or ""
    if not name:
        return "学员"
    if len(name) <= 2:
        return name
    return f"{name[0]}*{name[-1]}"


def get_student_login_choices(db: Session, student: Student) -> dict[str, Any]:
    """Return the login decision payload shown after a successful student login."""
    order_previews = _student_login_order_previews(db, student)
    matched_count = len(order_previews)
    return {
        "choices": [
            {
                "code": "MATCHED_ARCHIVE",
                "title": "命中报名档案",
                "description": f"手机号匹配到 {matched_count} 个身份档案，请选择本次进入的产品",
                "count": matched_count,
                "available": matched_count > 0,
            },
            {
                "code": "UNMATCHED_ARCHIVE",
                "title": "未命中报名档案",
                "description": "未查询到报名记录，进入访客态（公开课程 + 留言联系教务）",
                "count": 0,
                "available": True,
            },
        ],
        "orders": order_previews,
        "matchedCount": matched_count,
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
        "loginChoices": get_student_login_choices(db, student),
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
    if student is None:
        raise AppError("STUDENT-PORTAL-UNAUTHORIZED", "登录已失效，请重新登录", 401)
    return {
        "token": _build_student_token_payload(student),
        "student": serialize_student(student),
    }


def current_student_payload(db: Session, student: Student, order_id: int | None = None) -> dict[str, Any]:
    """Return current student profile summary."""
    payload = serialize_student(student)
    order = _student_order_for_materials(db, student, order_id)
    payload["materialStatus"] = _student_material_status(db, student, order.id) if order else "NOT_STARTED"
    return payload


def _home_progress_step(value: str | None) -> int:
    """Map one material status into a coarse home progress step."""
    status = _normalize_text(value) or ""
    mapping = {
        "NOT_STARTED": 1,
        "FILLING": 2,
        "COMPLETED": 3,
    }
    return mapping.get(status, 1)


def _home_todo_items(db: Session, student: Student, order: COrder | None, learning_data: dict[str, Any], unread_count: int) -> list[dict[str, Any]]:
    """Build the home todo snippets from existing student data."""
    todo_summary = get_current_student_todo_summary(db, student, limit=5)
    todo_items = []
    for task in todo_summary.get("items") or []:
        task_type = str(task.get("taskType") or "")
        todo_items.append(
            {
                "id": task.get("id"),
                "taskType": task_type,
                "status": task.get("status"),
                "actionType": task.get("actionType"),
                "actionUrl": task.get("actionUrl"),
                "orderId": task.get("orderId"),
                "title": task.get("title") or "待办事项",
                "desc": task.get("content") or "请及时处理该事项",
                "tag": "需处理" if task.get("status") in {"PENDING", "VIEWED"} else "办理中",
                "color": "warn" if task_type == "PAYMENT_PENDING" else ("danger" if task_type.startswith("MATERIAL") else "info"),
                "icon": "icon-daiban" if task_type == "PAYMENT_PENDING" else ("icon-bianji" if task_type.startswith("MATERIAL") else "icon-laba"),
            }
        )
    if todo_items:
        return todo_items[:5]
    items: list[dict[str, Any]] = []
    if order is None:
        return items
    material_status = _student_material_status(db, student, order.id) if order else "NOT_STARTED"
    if material_status != "COMPLETED":
        items.append(
            {
                "title": "报名资料待完善",
                "desc": "请先补齐报名资料，避免影响后续审核。",
                "tag": "需处理",
                "color": "danger",
                "icon": "icon-bianji",
            }
        )
    if learning_data.get("learningStats", {}).get("progressPercent", 0) < 100 and learning_data.get("learningRecords"):
        items.append(
            {
                "title": "待完成学习记录",
                "desc": "最近的学习记录仍有未完成内容。",
                "tag": "学习中",
                "color": "info",
                "icon": "icon-tiku",
            }
        )
    if unread_count > 0:
        items.append(
            {
                "title": "站内消息未读",
                "desc": f"当前有 {unread_count} 条未读通知，请及时查看。",
                "tag": "未读",
                "color": "warn",
                "icon": "icon-laba",
            }
        )
    if not items:
        items.append(
            {
                "title": "暂无待办事项",
                "desc": "当前没有需要立即处理的事项。",
                "tag": "正常",
                "color": "success",
                "icon": "icon-daiban",
            }
        )
    return items[:5]


def _home_next_lesson(db: Session, student: Student, learning_data: dict[str, Any], order: COrder | None) -> dict[str, Any] | None:
    """Build a next-lesson card from existing learning records or order data."""
    records = learning_data.get("learningRecords") if isinstance(learning_data.get("learningRecords"), list) else []
    latest_record = records[0] if records else None
    if isinstance(latest_record, dict) and latest_record.get("courseName") and latest_record.get("lessonTitle"):
        studied_at = latest_record.get("lastStudiedAt")
        return {
            "tag": "最近学习",
            "title": str(latest_record.get("lessonTitle") or ""),
            "startAt": studied_at,
            "endAt": studied_at,
            "address": str(latest_record.get("courseName") or ""),
            "teacher": "教务老师",
        }
    if order is None:
        return None
    created_at = order.created_at.isoformat() if getattr(order, "created_at", None) else None
    return {
        "tag": "当前报名",
        "title": order.product_name,
        "startAt": created_at,
        "endAt": created_at,
        "address": order.certificate_name or order.order_no,
        "teacher": "教务老师",
    }


def get_student_home_payload(db: Session, student: Student, order_id: int | None = None) -> dict[str, Any]:
    """Return the student home dashboard payload."""
    orders = _student_login_order_previews(db, student)
    active_order = _student_order_for_materials(db, student, order_id)
    selected_archive = next((item for item in orders if active_order and item["id"] == active_order.id), None)
    if selected_archive is None and orders:
        selected_archive = orders[0]
    if active_order is None and selected_archive:
        active_order = (
            db.query(COrder)
            .filter(
                COrder.id == int(selected_archive["id"]),
                COrder.student_id == student.id,
                *_student_portal_active_order_filters(),
            )
            .first()
        )
    learning_data = _student_learning_payload(db, student.id)
    material_status = current_student_payload(db, student, active_order.id if active_order else order_id).get("materialStatus", "NOT_STARTED")
    unread_count = 0
    next_lesson = _home_next_lesson(db, student, learning_data, active_order)
    stats = learning_data.get("learningStats") or {}
    return {
        "student": serialize_student(student),
        "displayName": _student_display_name(student),
        "selectedArchive": selected_archive,
        "archives": orders,
        "stats": {
            "studyCount": str(len(orders)),
            "studyHours": str(int(stats.get("learningDurationHours") or 0)),
            "certificateCount": str(len(learning_data.get("learningCertificates") or [])),
        },
        "service": {
            "title": active_order.product_name,
            "sub": selected_archive.get("selectionSubtitle") if selected_archive else material_status,
            "progressStep": _home_progress_step(material_status),
            "currentProgress": material_status,
        }
        if active_order
        else None,
        "todoItems": _home_todo_items(db, student, active_order, learning_data, unread_count),
        "todoCount": len(_home_todo_items(db, student, active_order, learning_data, unread_count)),
        "nextLesson": next_lesson,
        "practice": {
            "title": f"{active_order.product_name} · 今日练习建议" if active_order else "今日练习建议",
            "summary": f"已学习 {int(stats.get('studiedLessons') or 0)} 课时 · 学习时长 {int(stats.get('learningDurationHours') or 0)} 小时",
        },
        "notices": {"count": unread_count, "items": []},
        "noticeItems": [],
        "materialStatus": material_status,
    }


def _student_file_has_key(file_item: Any, key: str) -> bool:
    """Return whether one file payload owns a key."""
    return isinstance(file_item, dict) and file_item.get("key") == key


def _student_file_asset_has_key(file_item: Any) -> bool:
    """Return whether one saved file payload points to an uploaded asset."""
    return isinstance(file_item, dict) and bool(_normalize_text(file_item.get("key")))


def _assert_student_id_card_file_access(student: Student, key: str) -> bool:
    """Return whether one key belongs to current student's ID-card files."""
    return _student_file_has_key(student.id_card_front_file, key) or _student_file_has_key(student.id_card_back_file, key)


def _profile_material_sections(update_fields: set[str]) -> list[tuple[str, str]]:
    """Return profile-backed material sections touched by one save request."""
    sections: list[tuple[str, str]] = []
    if update_fields & {"nation", "household_region", "id_card_address", "id_card_valid_period", "id_card_front_file", "id_card_back_file"}:
        sections.append(("identity", "身份证件认证"))
    if update_fields & {"school_name", "graduation_date", "education_certificate_file"}:
        sections.append(("education", "学历证明"))
    if "candidate_photo_file" in update_fields:
        sections.append(("candidate_photo", "二寸白底证件照"))
    return sections


def save_student_basic_profile(db: Session, student: Student, payload: StudentBasicProfileRequest, order_id: int | None = None) -> dict[str, Any]:
    """Save current student's basic identity profile."""
    before = serialize_student_basic_profile(student)
    update_fields = payload.model_fields_set
    material_order = _student_order_for_materials(db, student, order_id)
    if "avatar" in update_fields:
        student.avatar = _normalize_text(payload.avatar)
    if "student_name" in update_fields:
        student.student_name = _normalize_text(payload.student_name) or student.student_name
    if "gender" in update_fields:
        student.gender = _normalize_text(payload.gender) or "0"
    if "email" in update_fields:
        student.email = _normalize_text(payload.email)
    if "nation" in update_fields:
        student.nation = _normalize_text(payload.nation)
    if "household_region" in update_fields:
        student.household_region = _normalize_json(payload.household_region)
    if "id_card_address" in update_fields:
        student.id_card_address = _normalize_text(payload.id_card_address)
    if "id_card_valid_period" in update_fields:
        student.id_card_valid_period = _normalize_text(payload.id_card_valid_period)
    if "id_card_front_file" in update_fields:
        student.id_card_front_file = _file_asset_payload(payload.id_card_front_file)
        if not _student_file_asset_has_key(student.id_card_front_file):
            student.id_card_ocr_status = None
            student.id_card_ocr_raw = None
            student.id_card_ocr_at = None
        elif payload.id_card_ocr_status == "SUCCESS":
            student.id_card_ocr_status = "SUCCESS"
    if "id_card_back_file" in update_fields:
        student.id_card_back_file = _file_asset_payload(payload.id_card_back_file)
    if "school_name" in update_fields:
        student.school_name = _normalize_text(payload.school_name)
    if "graduation_date" in update_fields:
        student.graduation_date = _normalize_text(payload.graduation_date)
    if "education_certificate_file" in update_fields:
        student.education_certificate_file = _file_asset_payload(payload.education_certificate_file)
        if not _student_file_asset_has_key(student.education_certificate_file):
            student.education_certificate_ocr_status = None
            student.education_certificate_ocr_raw = None
            student.education_certificate_ocr_at = None
        elif payload.education_certificate_ocr_status == "SUCCESS":
            student.education_certificate_ocr_status = "SUCCESS"
    if "candidate_photo_file" in update_fields:
        student.candidate_photo_file = _file_asset_payload(payload.candidate_photo_file)
    for field_code, field_name in _profile_material_sections(update_fields):
        if material_order:
            add_material_flow_record(
                db,
                order_id=material_order.id,
                student_id=student.id,
                field_code=field_code,
                field_name=field_name,
                action_type="SUBMITTED",
                from_status=None,
                to_status="PENDING",
                operator_type="STUDENT",
                operator_id=student.id,
                operator_name=student.student_name,
                payload={"profileFields": sorted(update_fields)},
            )
    student.updated_by = student.id
    db.add(student)
    db.commit()
    db.refresh(student)
    after = serialize_student_basic_profile(student)
    set_audit_target("student", student.id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】保存基础身份信息")
    set_audit_diff(
        {
            "before": {
                "avatar": before.get("avatar"),
                "studentName": before.get("studentName"),
                "gender": before.get("gender"),
                "email": before.get("email"),
                "nation": before.get("nation"),
                "householdRegion": before.get("householdRegion"),
                "idCardAddress": before.get("idCardAddress"),
                "idCardValidPeriod": before.get("idCardValidPeriod"),
                "schoolName": before.get("schoolName"),
                "graduationDate": before.get("graduationDate"),
                "candidatePhotoFile": before.get("candidatePhotoFile"),
                "idCardOcrStatus": before.get("idCardOcrStatus"),
                "educationCertificateOcrStatus": before.get("educationCertificateOcrStatus"),
            },
            "after": {
                "avatar": after.get("avatar"),
                "studentName": after.get("studentName"),
                "gender": after.get("gender"),
                "email": after.get("email"),
                "nation": after.get("nation"),
                "householdRegion": after.get("householdRegion"),
                "idCardAddress": after.get("idCardAddress"),
                "idCardValidPeriod": after.get("idCardValidPeriod"),
                "schoolName": after.get("schoolName"),
                "graduationDate": after.get("graduationDate"),
                "candidatePhotoFile": after.get("candidatePhotoFile"),
                "idCardOcrStatus": after.get("idCardOcrStatus"),
                "educationCertificateOcrStatus": after.get("educationCertificateOcrStatus"),
            },
        }
    )
    return serialize_student_basic_profile(student)


def _gender_code_from_text(value: str | None) -> str | None:
    """Convert OCR gender text into student gender code."""
    if value in {"男", "1"}:
        return "1"
    if value in {"女", "2"}:
        return "2"
    return None


def _birth_age(value: str | None) -> int | None:
    """Calculate age from OCR birth date text."""
    if not value:
        return None
    try:
        birth = datetime.fromisoformat(value[:10]).date()
    except ValueError:
        return None
    today = datetime.now(UTC).date()
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def _household_region_from_address(value: str | None) -> dict[str, Any] | None:
    """Build a conservative region payload from an ID-card address."""
    address = _normalize_text(value)
    if not address:
        return None
    municipalities = ("北京市", "天津市", "上海市", "重庆市")
    for municipality in municipalities:
        short_name = municipality[:2]
        if address.startswith(municipality) or address.startswith(short_name):
            district = ""
            remaining = address[len(municipality) :] if address.startswith(municipality) else address[len(short_name) :]
            for marker in ("区", "县"):
                if marker in remaining:
                    district = remaining.split(marker, 1)[0] + marker
                    break
            return {
                "codes": [],
                "province": municipality,
                "city": municipality,
                "district": district,
                "detail": address,
            }

    province = ""
    city = ""
    district = ""
    for marker in ("省", "自治区"):
        if marker in address:
            province = address.split(marker, 1)[0] + marker
            break
    remaining = address[len(province) :] if province else address
    if "市" in remaining:
        city = remaining.split("市", 1)[0] + "市"
        remaining = remaining[len(city) :]
    for marker in ("区", "县", "旗"):
        if marker in remaining:
            district = remaining.split(marker, 1)[0] + marker
            break
    return {
        "codes": [],
        "province": province,
        "city": city,
        "district": district,
        "detail": address,
    }


def _temporary_url_for_file(file_item: dict | None) -> str | None:
    """Build short-lived URL for OCR input."""
    if not isinstance(file_item, dict) or not file_item.get("key"):
        return None
    return create_private_access_url(key=str(file_item["key"]), visibility=file_item.get("visibility") or "PRIVATE", expires_seconds=600)["url"]


def _id_card_valid_period_text(recognized: dict[str, Any]) -> str | None:
    """Build display text for ID-card validity recognized from OCR."""
    valid_from = _normalize_text(recognized.get("validFrom"))
    valid_to = _normalize_text(recognized.get("validTo"))
    if valid_from and valid_to:
        return f"{valid_from} 至 {valid_to}"
    return valid_to or valid_from


def run_student_id_card_ocr(db: Session, student: Student, payload: StudentIdCardOcrRequest) -> dict[str, Any]:
    """Run current student's ID-card OCR and persist recognized fields."""
    front_file = _file_asset_payload(payload.front_file) or student.id_card_front_file
    back_file = _file_asset_payload(payload.back_file) or student.id_card_back_file
    if not front_file and not back_file:
        raise AppError("STUDENT-PORTAL-ID-CARD-FILE-MISSING", "请先上传身份证正反面", 400)
    if front_file:
        student.id_card_front_file = front_file
    if back_file:
        student.id_card_back_file = back_file
    try:
        recognized = recognize_id_card(_temporary_url_for_file(front_file), _temporary_url_for_file(back_file))
    except AppError as exc:
        student.id_card_ocr_status = "NOT_CONFIGURED" if exc.code in {
            "ID-CARD-OCR-NOT-CONFIGURED",
        } else "FAILED"
        student.id_card_ocr_raw = {"code": exc.code, "message": exc.message}
        student.id_card_ocr_at = datetime.now(UTC)
        db.add(student)
        db.commit()
        set_audit_target("student", student.id, student.student_name)
        set_audit_content(f"学员【{student.student_name}】触发身份证 OCR，结果：{exc.message}")
        set_audit_diff({"status": student.id_card_ocr_status, "message": exc.message})
        return {"status": student.id_card_ocr_status, "message": exc.message, "profile": serialize_student_basic_profile(student)}

    id_card_no = _normalize_text(recognized.get("idCardNo"))
    if id_card_no and student.id_card_no and id_card_no.upper() != student.id_card_no.upper():
        raise AppError("STUDENT-PORTAL-ID-CARD-CONFLICT", "OCR识别身份证号与当前学员身份证号不一致，请联系老师处理", 400)
    student.student_name = _normalize_text(recognized.get("name")) or student.student_name
    student.id_card_no = id_card_no or student.id_card_no
    student.gender = _gender_code_from_text(_normalize_text(recognized.get("gender"))) or student.gender
    student.age = student.age or _birth_age(_normalize_text(recognized.get("birthDate")))
    student.nation = _normalize_text(recognized.get("nation")) or student.nation
    student.id_card_address = _normalize_text(recognized.get("idCardAddress")) or student.id_card_address
    student.id_card_valid_period = _id_card_valid_period_text(recognized) or student.id_card_valid_period
    if not student.household_region:
        student.household_region = _normalize_json(recognized.get("householdRegion")) or _household_region_from_address(student.id_card_address)
    student.id_card_ocr_status = "SUCCESS"
    student.id_card_ocr_raw = recognized
    student.id_card_ocr_at = datetime.now(UTC)
    db.add(student)
    db.commit()
    db.refresh(student)
    set_audit_target("student", student.id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】完成身份证 OCR 并回填基础信息")
    set_audit_diff({"status": "SUCCESS", "recognized": recognized})
    return {"status": "SUCCESS", "message": "识别成功", "recognized": recognized, "profile": serialize_student_basic_profile(student)}


def validate_student_id_card_ocr(student: Student, payload: StudentIdCardOcrRequest) -> dict[str, Any]:
    """Run current student's ID-card OCR without persisting profile changes."""
    front_file = _file_asset_payload(payload.front_file)
    back_file = _file_asset_payload(payload.back_file)
    if not front_file and not back_file:
        raise AppError("STUDENT-PORTAL-ID-CARD-FILE-MISSING", "请先上传身份证正反面", 400)
    try:
        recognized = recognize_id_card(_temporary_url_for_file(front_file), _temporary_url_for_file(back_file))
    except AppError as exc:
        status = "NOT_CONFIGURED" if exc.code in {"ID-CARD-OCR-NOT-CONFIGURED"} else "FAILED"
        set_audit_target("student", student.id, student.student_name)
        set_audit_content(f"学员【{student.student_name}】校验身份证 OCR，结果：{exc.message}")
        set_audit_diff({"status": status, "message": exc.message})
        return {"status": status, "message": exc.message, "recognized": None}

    id_card_no = _normalize_text(recognized.get("idCardNo"))
    if id_card_no and student.id_card_no and id_card_no.upper() != student.id_card_no.upper():
        raise AppError("STUDENT-PORTAL-ID-CARD-CONFLICT", "OCR识别身份证号与当前学员身份证号不一致，请联系老师处理", 400)

    set_audit_target("student", student.id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】完成身份证 OCR 校验")
    set_audit_diff({"status": "SUCCESS", "recognized": recognized})
    return {
        "status": "SUCCESS",
        "message": "识别成功",
        "recognized": recognized,
        "profilePatch": {
            "studentName": _normalize_text(recognized.get("name")) or student.student_name,
            "idCardNo": id_card_no or student.id_card_no,
            "gender": _gender_code_from_text(_normalize_text(recognized.get("gender"))) or student.gender,
            "age": student.age or _birth_age(_normalize_text(recognized.get("birthDate"))),
            "nation": _normalize_text(recognized.get("nation")) or student.nation,
            "idCardAddress": _normalize_text(recognized.get("idCardAddress")) or student.id_card_address,
            "idCardValidPeriod": _id_card_valid_period_text(recognized) or student.id_card_valid_period,
            "householdRegion": _normalize_json(recognized.get("householdRegion")) or _household_region_from_address(_normalize_text(recognized.get("idCardAddress"))) or student.household_region,
        },
    }


def run_student_education_certificate_ocr(
    db: Session,
    student: Student,
    payload: StudentEducationCertificateOcrRequest,
) -> dict[str, Any]:
    """Run current student's education-certificate OCR and persist recognized fields."""
    certificate_file = _file_asset_payload(payload.file) or student.education_certificate_file
    if not certificate_file:
        raise AppError("STUDENT-PORTAL-EDUCATION-CERTIFICATE-FILE-MISSING", "请先上传学历证明附件", 400)
    student.education_certificate_file = certificate_file
    try:
        recognized = recognize_education_certificate(_temporary_url_for_file(certificate_file))
    except AppError as exc:
        student.education_certificate_ocr_status = "NOT_CONFIGURED" if exc.code in {
            "EDUCATION-CERTIFICATE-OCR-NOT-CONFIGURED",
        } else "FAILED"
        student.education_certificate_ocr_raw = {"code": exc.code, "message": exc.message}
        student.education_certificate_ocr_at = datetime.now(UTC)
        db.add(student)
        db.commit()
        set_audit_target("student", student.id, student.student_name)
        set_audit_content(f"学员【{student.student_name}】触发学历证明 OCR，结果：{exc.message}")
        set_audit_diff({"status": student.education_certificate_ocr_status, "message": exc.message})
        return {"status": student.education_certificate_ocr_status, "message": exc.message, "profile": serialize_student_basic_profile(student)}

    student.school_name = _normalize_text(recognized.get("schoolName")) or student.school_name
    student.graduation_date = _normalize_text(recognized.get("graduationDate")) or student.graduation_date
    student.education_certificate_ocr_status = "SUCCESS"
    student.education_certificate_ocr_raw = recognized
    student.education_certificate_ocr_at = datetime.now(UTC)
    db.add(student)
    db.commit()
    db.refresh(student)
    set_audit_target("student", student.id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】完成学历证明 OCR 并回填基础信息")
    set_audit_diff({"status": "SUCCESS", "recognized": recognized})
    return {"status": "SUCCESS", "message": "识别成功", "recognized": recognized, "profile": serialize_student_basic_profile(student)}


def validate_student_education_certificate_ocr(student: Student, payload: StudentEducationCertificateOcrRequest) -> dict[str, Any]:
    """Run current student's education-certificate OCR without persisting profile changes."""
    certificate_file = _file_asset_payload(payload.file)
    if not certificate_file:
        raise AppError("STUDENT-PORTAL-EDUCATION-CERTIFICATE-FILE-MISSING", "请先上传学历证明附件", 400)
    try:
        recognized = recognize_education_certificate(_temporary_url_for_file(certificate_file))
    except AppError as exc:
        status = "NOT_CONFIGURED" if exc.code in {"EDUCATION-CERTIFICATE-OCR-NOT-CONFIGURED"} else "FAILED"
        set_audit_target("student", student.id, student.student_name)
        set_audit_content(f"学员【{student.student_name}】校验学历证明 OCR，结果：{exc.message}")
        set_audit_diff({"status": status, "message": exc.message})
        return {"status": status, "message": exc.message, "recognized": None}

    set_audit_target("student", student.id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】完成学历证明 OCR 校验")
    set_audit_diff({"status": "SUCCESS", "recognized": recognized})
    return {
        "status": "SUCCESS",
        "message": "识别成功",
        "recognized": recognized,
        "profilePatch": {
            "schoolName": _normalize_text(recognized.get("schoolName")) or student.school_name,
            "graduationDate": _normalize_text(recognized.get("graduationDate")) or student.graduation_date,
        },
    }


def _student_order_for_materials(db: Session, student: Student, order_id: int | None = None) -> COrder | None:
    """Return the latest material order for one student."""
    query = db.query(COrder).filter(
        COrder.student_id == student.id,
        *_student_portal_active_order_filters(),
    )
    if order_id is not None:
        selected = query.filter(COrder.id == order_id).first()
        if selected is not None:
            return selected
    if student.latest_order_id:
        latest = query.filter(COrder.id == student.latest_order_id).first()
        if latest is not None:
            return latest
    return query.order_by(COrder.created_at.desc().nullslast(), COrder.id.desc()).first()


def _student_order_head_teacher(db: Session, order: COrder) -> dict[str, Any] | None:
    """Return the head teacher contact shown to student after order assignment."""
    teacher_id = order.teacher_id
    teacher_name: str | None = None
    teacher: UnifiedUser | None = None
    if teacher_id is not None:
        teacher = (
            db.query(UnifiedUser)
            .filter(UnifiedUser.id == teacher_id, UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
            .first()
        )
        if teacher is not None:
            teacher_name = teacher.real_name or teacher.username
    else:
        row = (
            db.query(EducationClass, EducationClassStudent)
            .join(EducationClassStudent, EducationClassStudent.class_id == EducationClass.id)
            .filter(
                EducationClassStudent.order_id == order.id,
                EducationClassStudent.is_deleted.is_(False),
                EducationClassStudent.status == "ACTIVE",
                EducationClass.is_deleted.is_(False),
                EducationClass.status == "ACTIVE",
            )
            .order_by(EducationClassStudent.joined_at.desc(), EducationClassStudent.id.desc())
            .first()
        )
        if row is not None:
            education_class, _class_student = row
            teacher_id = education_class.head_teacher_id
            teacher_name = education_class.head_teacher_name
    if teacher_id is None:
        return None
    if teacher is None:
        teacher = (
            db.query(UnifiedUser)
            .filter(UnifiedUser.id == teacher_id, UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
            .first()
        )
    profile = (
        db.query(UnifiedUserWechatProfile)
        .filter(UnifiedUserWechatProfile.user_id == teacher_id)
        .first()
    )
    return {
        "id": teacher_id,
        "name": teacher_name or (teacher.real_name if teacher else None) or (teacher.username if teacher else None),
        "phone": teacher.phone if teacher else None,
        "wechat": profile.wechat if profile else None,
        "wechatQrCodeUrl": profile.wechat_qr_code_url if profile else None,
    }


def _student_actor(student: Student) -> StudentActor:
    """Build a lightweight student actor."""
    return StudentActor(id=student.id, username=student.phone, real_name=student.student_name)


def _completion_for_materials(data: dict[str, Any]) -> dict[str, Any]:
    """Calculate required material completion from template and submissions."""
    fields = ((data.get("template") or {}).get("fields") or []) if isinstance(data.get("template"), dict) else []
    submissions = data.get("items") if isinstance(data.get("items"), list) else []
    submission_map = {item.get("fieldId"): item for item in submissions if isinstance(item, dict)}
    field_by_code = {field.get("fieldCode"): field for field in fields if isinstance(field, dict)}
    required_fields = [field for field in fields if field.get("isRequired") and field.get("allowStudentFill", True)]
    required_field_ids = {field.get("fieldId") for field in required_fields}
    identity_field = field_by_code.get("fire_signup_candidate_identity")
    identity_item = submission_map.get(identity_field.get("fieldId")) if identity_field else None
    identity_value = None
    if isinstance(identity_item, dict):
        identity_value = identity_item.get("valueText") or identity_item.get("valueJson")
    if _candidate_identity_requires_work(identity_value):
        for field_code in ("fire_signup_work_unit", "fire_signup_work_start_date"):
            field = field_by_code.get(field_code)
            if field and field.get("allowStudentFill", True) and field.get("fieldId") not in required_field_ids:
                required_fields.append(field)
                required_field_ids.add(field.get("fieldId"))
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


def _filter_migrated_material_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Remove fields that have migrated from material template into student profile."""
    template = data.get("template")
    if not isinstance(template, dict):
        return data
    original_fields = [field for field in template.get("fields") or [] if isinstance(field, dict)]
    fields = [field for field in original_fields if field.get("fieldCode") not in MIGRATED_BASIC_PROFILE_MATERIAL_FIELD_CODES]
    removed_fields = [field for field in original_fields if field.get("fieldCode") in MIGRATED_BASIC_PROFILE_MATERIAL_FIELD_CODES]
    removed_field_ids = {field.get("fieldId") for field in removed_fields}
    removed_items = [item for item in data.get("items") or [] if item.get("fieldId") in removed_field_ids]
    item_by_field_id = {item.get("fieldId"): item for item in removed_items if isinstance(item, dict)}
    migrated_review: dict[str, dict[str, Any]] = {}
    for group_key, field_codes in MIGRATED_BASIC_PROFILE_REVIEW_GROUPS.items():
        group_fields = [field for field in removed_fields if field.get("fieldCode") in field_codes]
        group_items = [item_by_field_id.get(field.get("fieldId")) for field in group_fields]
        group_items = [item for item in group_items if isinstance(item, dict)]
        rejected_items = [item for item in group_items if item.get("reviewStatus") == "REJECTED"]
        if rejected_items:
            migrated_review[group_key] = {
                "reviewStatus": "REJECTED",
                "issueReasons": [
                    {
                        "fieldName": item.get("fieldName"),
                        "issueReason": item.get("issueReason"),
                    }
                    for item in rejected_items
                    if item.get("issueReason")
                ],
            }
        elif group_items and all(item.get("reviewStatus") == "APPROVED" for item in group_items):
            migrated_review[group_key] = {"reviewStatus": "APPROVED", "issueReasons": []}
        elif group_items:
            migrated_review[group_key] = {"reviewStatus": "PENDING", "issueReasons": []}
    data["template"] = {**template, "fields": fields}
    data["items"] = [item for item in data.get("items") or [] if item.get("fieldId") not in removed_field_ids]
    data["migratedReview"] = migrated_review
    return data


def _has_material_value(value_text: Any, value_json: Any, file_items: Any) -> bool:
    """Return whether one material submission has a meaningful value."""
    if isinstance(value_text, str) and value_text.strip():
        return True
    if value_json not in (None, "", [], {}):
        return True
    return bool(file_items)


def _student_material_status(db: Session, student: Student, order_id: int) -> str:
    """Return simplified student material status for one order."""
    data = _filter_migrated_material_fields(get_material_submissions(db, _student_actor(student), order_id))  # type: ignore[arg-type]
    return _material_status_from_context(data)


def _material_status_from_context(data: dict[str, Any]) -> str:
    """Return student-visible material status from completion and review state."""
    completion = _completion_for_materials(data)
    items = [item for item in data.get("items") or [] if isinstance(item, dict)]
    if completion["requiredTotal"] == 0 and not items:
        return "NOT_STARTED"
    if any(item.get("reviewStatus") == "REJECTED" for item in items):
        return "REJECTED"
    migrated_review = data.get("migratedReview") if isinstance(data.get("migratedReview"), dict) else {}
    if any(item.get("reviewStatus") == "REJECTED" for item in migrated_review.values() if isinstance(item, dict)):
        return "REJECTED"
    if completion["missingFieldCodes"]:
        return "FILLING"
    fields = ((data.get("template") or {}).get("fields") or []) if isinstance(data.get("template"), dict) else []
    review_field_ids = {field.get("fieldId") for field in fields if isinstance(field, dict) and field.get("needReview")}
    review_items = [item for item in items if item.get("fieldId") in review_field_ids]
    if review_items and all(item.get("reviewStatus") == "APPROVED" for item in review_items):
        return "COMPLETED"
    return "PENDING_REVIEW"


def get_student_materials(db: Session, student: Student, order_id: int | None = None) -> dict[str, Any]:
    """Return the configured material form and current submissions for one student."""
    order = _student_order_for_materials(db, student, order_id)
    if order is None:
        raise AppError("STUDENT-PORTAL-ORDER-NOT-FOUND", "未找到需要填写资料的报名订单，请联系老师处理", 404)
    data = _filter_migrated_material_fields(get_material_submissions(db, _student_actor(student), order.id))  # type: ignore[arg-type]
    data["student"] = serialize_student(student)
    data["order"] = {
        "id": order.id,
        "orderNo": order.order_no,
        "productName": order.product_name,
        "certificateName": order.certificate_name,
        "headTeacher": _student_order_head_teacher(db, order),
    }
    data["completion"] = _completion_for_materials(data)
    data["materialStatus"] = _material_status_from_context(data)
    return data


def _submission_has_value(item: MaterialSubmissionSaveRequest | Any) -> bool:
    """Return whether one submitted material item contains a value."""
    return _has_material_value(item.value_text, item.value_json, item.file_items)


def _material_item_value(item: MaterialSubmissionSaveRequest | dict[str, Any] | Any, key: str) -> Any:
    """Read one material item value from a request model, serialized dict, or ORM row."""
    if isinstance(item, dict):
        return item.get(key)
    snake_key = {
        "valueText": "value_text",
        "valueJson": "value_json",
        "fileItems": "file_items",
    }.get(key, key)
    return getattr(item, snake_key, None)


def _material_item_has_value(item: MaterialSubmissionSaveRequest | dict[str, Any] | Any | None) -> bool:
    """Return whether one submitted or existing material item contains a value."""
    if item is None:
        return False
    return _has_material_value(
        _material_item_value(item, "valueText"),
        _material_item_value(item, "valueJson"),
        _material_item_value(item, "fileItems"),
    )


def _candidate_identity_requires_work(value: Any) -> bool:
    """Return whether candidate identity requires work information."""
    identity = _normalize_text(value)
    if identity in {"", "FRESH_GRADUATE", "应届毕业生"}:
        return False
    return True


def _validate_student_material_business_rules(
    field_map: dict[int, dict[str, Any]],
    payload: StudentMaterialSaveRequest,
    existing_items: list[dict[str, Any]] | None = None,
) -> None:
    """Validate material cross-field rules that are not expressible in static template config."""
    item_by_field_code = {
        field_map[item.field_id].get("fieldCode"): item
        for item in payload.items
        if item.field_id in field_map
    }
    for item in existing_items or []:
        field_code = item.get("fieldCode")
        if field_code and field_code not in item_by_field_code:
            item_by_field_code[field_code] = item
    identity_item = item_by_field_code.get("fire_signup_candidate_identity")
    identity_value = _material_item_value(identity_item, "valueText") if identity_item else None
    identity_json = _material_item_value(identity_item, "valueJson") if identity_item else None
    if not identity_value and isinstance(identity_json, str):
        identity_value = identity_json
    if _candidate_identity_requires_work(identity_value):
        for field_code, field_name in (
            ("fire_signup_work_unit", "工作单位"),
            ("fire_signup_work_start_date", "参加工作时间"),
        ):
            item = item_by_field_code.get(field_code)
            if not _material_item_has_value(item):
                raise AppError("STUDENT-PORTAL-MATERIAL-WORK-INFO-REQUIRED", f"报考身份非应届毕业生时，请填写{field_name}", 400)


def save_student_materials(db: Session, student: Student, payload: StudentMaterialSaveRequest, order_id: int | None = None) -> dict[str, Any]:
    """Save material submissions for the current student."""
    order = _student_order_for_materials(db, student, order_id)
    if order is None:
        raise AppError("STUDENT-PORTAL-ORDER-NOT-FOUND", "未找到需要填写资料的报名订单，请联系老师处理", 404)
    material_context = get_material_submissions(db, _student_actor(student), order.id)  # type: ignore[arg-type]
    material_context = _filter_migrated_material_fields(material_context)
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
    _validate_student_material_business_rules(field_map, payload, material_context.get("items") or [])
    material_payload = MaterialSubmissionSaveRequest(items=payload.items)
    data = save_material_submissions(db, _student_actor(student), order.id, material_payload)  # type: ignore[arg-type]
    data["studentId"] = student.id
    data["orderId"] = order.id
    material_context_after_save = get_student_materials(db, student, order.id)
    data["completion"] = _completion_for_materials(material_context_after_save)
    data["materialStatus"] = _material_status_from_context(material_context_after_save)
    if data["materialStatus"] == "COMPLETED":
        completed_count = 0
        for task_type in ("MATERIAL_FILL", "MATERIAL_REJECTED"):
            completed_count += complete_student_todo_by_business(
                db,
                task_type=task_type,
                order_id=order.id,
                student_id=student.id,
                content="学员报名资料已补齐，自动完成待办",
            )
        if completed_count:
            db.flush()
    set_audit_target("student_material_submission", order.id, f"学员{student.student_name}资料")
    set_audit_content(f"学员【{student.student_name}】保存报名资料")
    set_audit_diff({"orderId": order.id, "submittedFields": len(payload.items), "materialStatus": data["materialStatus"]})
    return data


def create_student_upload_credential(db: Session, student: Student, filename: str, field_code: str | None = None) -> dict[str, Any]:
    """Create one private upload credential for student material."""
    if field_code == "avatar":
        biz_type = STUDENT_AVATAR_BIZ_TYPE
    elif field_code in {"id_card_front", "id_card_back"}:
        biz_type = STUDENT_ID_CARD_BIZ_TYPE
    elif field_code == "education_certificate":
        biz_type = STUDENT_EDUCATION_CERTIFICATE_BIZ_TYPE
    elif field_code == "candidate_photo":
        biz_type = STUDENT_CANDIDATE_PHOTO_BIZ_TYPE
    else:
        biz_type = STUDENT_MATERIAL_BIZ_TYPE
    if field_code:
        if field_code in STUDENT_BASIC_PROFILE_FILE_FIELD_CODES:
            set_audit_target("student", student.id, student.student_name)
            file_name = {
                "avatar": "头像",
                "education_certificate": "学历证明附件",
                "candidate_photo": "考生照片",
            }.get(field_code, "身份证附件")
            set_audit_content(f"学员【{student.student_name}】获取{file_name}上传凭证")
            return create_upload_credential(filename=filename, biz_type=biz_type, visibility="PRIVATE")
        exists = (
            db.query(StudentMaterialField.id)
            .filter(StudentMaterialField.field_code == field_code, StudentMaterialField.is_deleted.is_(False))
            .first()
        )
        if exists is None:
            raise AppError("STUDENT-PORTAL-MATERIAL-FIELD-NOT-FOUND", "资料字段不存在", 404)
    set_audit_target("student", student.id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】获取报名资料上传凭证")
    return create_upload_credential(filename=filename, biz_type=biz_type, visibility="PRIVATE")


def _file_items_contain_key(file_items: Any, key: str) -> bool:
    """Return whether serialized file items contain a storage key."""
    if not isinstance(file_items, list):
        return False
    return any(isinstance(item, dict) and item.get("key") == key for item in file_items)


def _file_asset_has_key(file_asset: Any, key: str) -> bool:
    """Return whether one serialized file asset matches a storage key."""
    return isinstance(file_asset, dict) and file_asset.get("key") == key


def assert_student_material_file_access(db: Session, student: Student, key: str, field_code: str | None = None) -> None:
    """Ensure a student can access one material file key."""
    if (field_code in (None, "avatar")) and student.avatar == key:
        return
    if _assert_student_id_card_file_access(student, key):
        return
    if (
        (field_code in (None, "education_certificate"))
        and _file_asset_has_key(student.education_certificate_file, key)
    ):
        return
    if (
        (field_code in (None, "candidate_photo"))
        and _file_asset_has_key(student.candidate_photo_file, key)
    ):
        return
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
