from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import COrder, Student
from app.models.education_lifecycle import EducationExamArrangement, EducationExamScore, StudentMaterialField, StudentMaterialSubmission
from app.services.auth import build_login_payload, build_token_payload
from app.services.data_scope import resolve_operation_data_scope
from app.services.storage import create_private_access_url
from app.services.students import EFFECTIVE_ORDER_STATUSES


PLUGIN_PERMISSION_CODE = "edu:chrome_plugin"
PLUGIN_SCOPE_MODULE = "education:student-order:menu"
PLUGIN_RELATED_USER_FIELDS = [
    "order.owner_id",
    "order.created_by",
    "order.recruiter_id",
    "order.source_owner_id",
    "order.teacher_id",
    "student.owner_id",
    "student.recruiter_id",
    "student.source_owner_id",
    "student.created_by",
]

GENDER_TEXT = {"0": "未知", "1": "男", "2": "女"}
CANDIDATE_IDENTITY_TEXT = {
    "EMPLOYED": "在职人员",
    "UNEMPLOYED": "待业人员",
    "FRESH_GRADUATE": "应届毕业生",
}
EXAM_SCORE_STATUS_LABELS = {
    "WAIT_EXAM": "待考试/待出成绩",
    "PARTIAL_FAILED": "部分科目未通过",
    "FAILED": "全科未通过",
    "PASSED": "已通过",
}

MATERIAL_FIELD_ALIASES = {
    "nation": {"fire_signup_nation", "nation", "民族"},
    "person_type": {"fire_signup_person_type", "person_type", "personType", "人员类型"},
    "id_card_region": {"fire_signup_id_card_region", "id_card_region", "idCardRegion", "身份证省市区", "户籍省市区"},
    "political_status": {"fire_signup_political_status", "political_status", "politicalStatus", "政治面貌"},
    "id_card_address": {"fire_signup_id_card_address", "id_card_address", "idCardAddress", "身份证地址", "户籍地址"},
    "candidate_identity": {"fire_signup_candidate_identity", "candidate_identity", "candidateIdentity", "报考身份", "人员身份"},
    "work_unit": {"fire_signup_work_unit", "work_unit", "workUnit", "工作单位", "单位名称"},
    "work_start_date": {"fire_signup_work_start_date", "work_start_date", "workStartDate", "参加工作时间"},
    "school_name": {"fire_signup_school_name", "school_name", "schoolName", "所在学校", "学校名称"},
    "major_name": {"fire_signup_major_name", "major_name", "majorName", "majorNameText", "专业名称", "所学专业"},
    "graduation_date": {"fire_signup_graduation_date", "graduation_date", "graduationDate", "毕业时间"},
    "contact_region": {"fire_signup_contact_region", "contact_region", "contactRegion", "联系省市区", "现居住省市区"},
    "contact_address": {"fire_signup_contact_address", "contact_address", "contactAddress", "详细地址", "联系地址"},
    "photo": {"fire_signup_photo", "photo", "photoUrl", "photoFile", "考生照片", "证件照"},
    "qualification": {"fire_signup_qualification", "qualification", "申报资格"},
    "education_certificate": {"fire_signup_education_certificate", "educationCertificate", "学历证明"},
    "candidate_commitment": {"fire_signup_candidate_commitment", "candidateCommitment", "考生承诺书"},
    "other_attachments": {"fire_signup_other_attachments", "otherAttachments", "其他报名附件"},
}


def _serialize_timestamp(value: object | None) -> str | None:
    """Serialize a nullable timestamp into API text."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _mask_mobile(value: str | None) -> str | None:
    """Mask one mobile number for display."""
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) < 7:
        return value[:2] + "****"
    return f"{digits[:3]}****{digits[-4:]}"


def _mask_id_card(value: str | None) -> str | None:
    """Mask one ID card number for display."""
    if not value:
        return None
    if len(value) <= 8:
        return value[:2] + "****"
    return f"{value[:3]}***********{value[-4:]}"


def _clean_text(value: object | None) -> str | None:
    """Normalize a nullable text value."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _birth_date_from_id_card(value: str | None) -> str | None:
    """Extract birth date from a valid 18-digit ID card number."""
    if not value or len(value) < 14:
        return None
    birthday = value[6:14]
    if not re.fullmatch(r"\d{8}", birthday):
        return None
    return f"{birthday[:4]}-{birthday[4:6]}-{birthday[6:8]}"


def _age_from_birth_date(value: str | None) -> int | None:
    """Calculate age by birth date text."""
    if not value:
        return None
    try:
        birth = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None
    today = datetime.now(UTC).date()
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def _candidate_identity(student: Student) -> str:
    """Return candidate identity code from student employment state."""
    if student.is_employed is True:
        return "EMPLOYED"
    if student.is_employed is False:
        return "UNEMPLOYED"
    return "EMPLOYED"


def _has_plugin_permission(db: Session, user: UnifiedUser) -> bool:
    """Return whether the user owns the Chrome plugin permission."""
    login_payload = build_login_payload(db, user)
    return PLUGIN_PERMISSION_CODE in set(login_payload.get("permissionCodes", []))


def ensure_plugin_permission(db: Session, user: UnifiedUser) -> None:
    """Raise an error when the user cannot use the Chrome plugin."""
    if not _has_plugin_permission(db, user):
        raise AppError("CHROME-PLUGIN-FORBIDDEN", "暂无 Chrome 插件使用权限，请联系管理员开通", 403)


def _scope_visible_user_ids(db: Session, current_user: UnifiedUser, scope: dict[str, Any]) -> set[int] | None:
    """Convert a Chrome plugin operation data scope into visible related user ids."""
    scope_type = scope.get("type")
    if scope_type == "ALL":
        return None
    if scope_type == "NONE":
        return set()
    if scope_type == "SELF":
        return {current_user.id}

    dept_ids = scope.get("deptIds") or []
    if not dept_ids:
        return set()
    return {
        row[0]
        for row in db.query(UnifiedUser.id)
        .filter(
            UnifiedUser.department_id.in_(dept_ids),
            UnifiedUser.is_deleted.is_(False),
            UnifiedUser.status == "ACTIVE",
        )
        .all()
    }


def _plugin_order_scope_columns(scope: dict[str, Any]) -> list[Any]:
    """Return related user columns used by the Chrome plugin data scope."""
    field_columns = {
        "order.owner_id": COrder.owner_id,
        "order.created_by": COrder.created_by,
        "order.recruiter_id": COrder.recruiter_id,
        "order.source_owner_id": COrder.source_owner_id,
        "order.teacher_id": COrder.teacher_id,
        "student.owner_id": Student.owner_id,
        "student.recruiter_id": Student.recruiter_id,
        "student.source_owner_id": Student.source_owner_id,
        "student.created_by": Student.created_by,
    }
    configured_fields = [
        *(scope.get("relatedUserFields") or []),
        *([scope.get("defaultUserField")] if scope.get("defaultUserField") else []),
    ]
    selected_fields = list(dict.fromkeys(configured_fields or PLUGIN_RELATED_USER_FIELDS))
    return [field_columns[field] for field in selected_fields if field in field_columns]


def _plugin_visible_user_ids(db: Session, current_user: UnifiedUser) -> tuple[dict[str, Any], set[int] | None]:
    """Resolve Chrome plugin permission data scope into a visible user-id set."""
    scope = resolve_operation_data_scope(db, current_user, PLUGIN_PERMISSION_CODE, PLUGIN_SCOPE_MODULE)
    return scope, _scope_visible_user_ids(db, current_user, scope)


def build_plugin_user_payload(db: Session, user: UnifiedUser) -> dict[str, Any]:
    """Build current plugin user payload."""
    login_payload = build_login_payload(db, user)
    return {
        "user": {
            "id": user.id,
            "username": user.username,
            "name": user.real_name,
            "mobile": _mask_mobile(user.phone),
        },
        "hasPluginPermission": PLUGIN_PERMISSION_CODE in set(login_payload["permissionCodes"]),
        "permissions": login_payload["permissionCodes"],
    }


def build_plugin_login_payload(db: Session, user: UnifiedUser) -> dict[str, Any]:
    """Build Chrome plugin login response from an authenticated user."""
    login_payload = build_login_payload(db, user)
    has_permission = PLUGIN_PERMISSION_CODE in set(login_payload["permissionCodes"])
    return {
        "token": build_token_payload(user),
        "user": {
            "id": user.id,
            "username": user.username,
            "name": user.real_name,
            "mobile": _mask_mobile(user.phone),
        },
        "hasPluginPermission": has_permission,
        "permissions": login_payload["permissionCodes"],
    }


def _visible_student_order_query(db: Session, current_user: UnifiedUser):
    """Return base student-order query scoped to the current user."""
    scope, visible_user_ids = _plugin_visible_user_ids(db, current_user)
    query = db.query(COrder, Student).join(Student, COrder.student_id == Student.id).filter(
        COrder.is_deleted.is_(False),
        Student.is_deleted.is_(False),
        COrder.product_id.isnot(None),
        COrder.student_id.isnot(None),
        COrder.order_effect_status == "VALID",
        COrder.status.in_(sorted(EFFECTIVE_ORDER_STATUSES)),
    )
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(COrder.id.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    columns = _plugin_order_scope_columns(scope)
    if not columns:
        return query.filter(COrder.id.in_([-1]))
    return query.filter(or_(*(column.in_(sorted_ids) for column in columns)))


def _latest_visible_order_for_student(db: Session, current_user: UnifiedUser, student_id: int) -> tuple[COrder, Student]:
    """Return latest visible effective order for one student."""
    row = (
        _visible_student_order_query(db, current_user)
        .filter(Student.id == student_id)
        .order_by(COrder.created_at.desc(), COrder.id.desc())
        .first()
    )
    if row is None:
        raise AppError("CHROME-PLUGIN-STUDENT-NOT-FOUND", "未找到可访问的待填报学员", 404)
    return row


def _material_value_map(db: Session, order_id: int) -> dict[str, Any]:
    """Return material submission values keyed by normalized field aliases."""
    submissions = (
        db.query(StudentMaterialSubmission, StudentMaterialField)
        .join(StudentMaterialField, StudentMaterialSubmission.field_id == StudentMaterialField.id)
        .filter(StudentMaterialSubmission.order_id == order_id)
        .order_by(StudentMaterialSubmission.created_at.desc(), StudentMaterialSubmission.id.desc())
        .all()
    )
    result: dict[str, Any] = {}
    for submission, field in submissions:
        raw_value: Any = submission.value_text
        if raw_value in (None, "") and submission.value_json not in (None, [], {}):
            raw_value = submission.value_json
        if raw_value in (None, "") and submission.file_items:
            raw_value = submission.file_items
        if raw_value not in (None, "", [], {}) and field.options_json:
            raw_value = _material_value_with_label(raw_value, field.options_json)
        candidates = {submission.field_code, submission.field_name}
        for target_key, aliases in MATERIAL_FIELD_ALIASES.items():
            if candidates & aliases and target_key not in result:
                result[target_key] = raw_value
                break
    return result


def _material_value_with_label(value: Any, options: list[dict[str, Any]]) -> Any:
    """Attach readable option labels to configured option values."""
    option_map = {
        str(item.get("value") or item.get("label") or "").strip(): str(item.get("label") or item.get("value") or "").strip()
        for item in options
        if str(item.get("value") or item.get("label") or "").strip()
    }
    if isinstance(value, list):
        labels = [option_map.get(str(item).strip(), str(item).strip()) for item in value]
        return {"value": value, "label": "、".join(label for label in labels if label)}
    if isinstance(value, dict):
        raw_value = value.get("value")
        if raw_value is not None:
            return {**value, "label": option_map.get(str(raw_value).strip(), str(value.get("label") or raw_value).strip())}
        return value
    text = str(value).strip()
    return {"value": text, "label": option_map.get(text, text)}


def _material_text(values: dict[str, Any], key: str) -> str | None:
    """Return one material value as text."""
    value = values.get(key)
    if isinstance(value, list):
        return None
    if isinstance(value, dict):
        for candidate in ("label", "text", "name", "value"):
            if candidate in value:
                return _clean_text(value.get(candidate))
        return None
    return _clean_text(value)


def _material_region(values: dict[str, Any], key: str) -> dict[str, str] | None:
    """Return a province/city/district object from material values."""
    value = values.get(key)
    if isinstance(value, dict):
        return {
            "province": _clean_text(value.get("province")) or "",
            "city": _clean_text(value.get("city")) or "",
            "district": _clean_text(value.get("district")) or "",
        }
    if isinstance(value, list):
        items = [_clean_text(item) or "" for item in value[:3]]
        return {
            "province": items[0] if len(items) > 0 else "",
            "city": items[1] if len(items) > 1 else "",
            "district": items[2] if len(items) > 2 else "",
        }
    return None


def _student_region(value: Any) -> dict[str, str] | None:
    """Return a province/city/district object from student master profile."""
    if isinstance(value, dict):
        return {
            "province": _clean_text(value.get("province")) or "",
            "city": _clean_text(value.get("city")) or "",
            "district": _clean_text(value.get("district")) or "",
        }
    if isinstance(value, str):
        parts = [item.strip() for item in re.split(r"[\s/,，-]+", value) if item.strip()]
        if parts:
            return {
                "province": parts[0] if len(parts) > 0 else "",
                "city": parts[1] if len(parts) > 1 else "",
                "district": parts[2] if len(parts) > 2 else "",
            }
    return None


def _photo_payload(values: dict[str, Any], student: Student | None = None) -> dict[str, Any] | None:
    """Build a photo payload from student profile or material file values."""
    if student is not None:
        student_file = _student_file_payload(student.candidate_photo_file, "考生照片")
        if student_file:
            return student_file
    value = values.get("photo")
    item: dict[str, Any] | None = None
    if isinstance(value, list) and value and isinstance(value[0], dict):
        item = value[0]
    elif isinstance(value, dict):
        item = value
    if not item:
        return None
    key = _clean_text(item.get("key"))
    visibility = _clean_text(item.get("visibility")) or "PRIVATE"
    url = _clean_text(item.get("url"))
    if not url and key:
        url = create_private_access_url(key=key, visibility=visibility, expires_seconds=3600)["url"]
    return {
        "name": item.get("name") or item.get("filename") or "考生照片",
        "key": key,
        "url": url,
        "visibility": visibility,
    }


def _material_file_payloads(values: dict[str, Any], key: str, default_name: str) -> list[dict[str, Any]]:
    """Build private file payloads from material file values."""
    value = values.get(key)
    raw_items = value if isinstance(value, list) else [value] if isinstance(value, dict) else []
    files: list[dict[str, Any]] = []
    for index, item in enumerate(raw_items):
        if not isinstance(item, dict):
            continue
        file_key = _clean_text(item.get("key"))
        if not file_key:
            continue
        visibility = _clean_text(item.get("visibility")) or "PRIVATE"
        url = _clean_text(item.get("url")) or create_private_access_url(key=file_key, visibility=visibility, expires_seconds=3600)["url"]
        files.append(
            {
                "name": item.get("name") or item.get("filename") or f"{default_name}{index + 1}",
                "key": file_key,
                "url": url,
                "visibility": visibility,
            }
        )
    return files


def _student_file_payload(file_item: Any, default_name: str) -> dict[str, Any] | None:
    """Build a private file payload from student master file JSON."""
    if not isinstance(file_item, dict):
        return None
    key = _clean_text(file_item.get("key"))
    if not key:
        return None
    visibility = _clean_text(file_item.get("visibility")) or "PRIVATE"
    url = _clean_text(file_item.get("url"))
    if not url:
        url = create_private_access_url(key=key, visibility=visibility, expires_seconds=3600)["url"]
    return {
        "name": file_item.get("name") or file_item.get("filename") or default_name,
        "key": key,
        "url": url,
        "visibility": visibility,
    }


def _missing_fields(profile: dict[str, Any]) -> list[str]:
    """Return readable missing fields for signup profile."""
    required = [
        ("nation", "民族"),
        ("idCardRegion", "户口所在地"),
        ("idCardAddress", "身份证地址"),
        ("candidateIdentity", "报考身份"),
        ("contactRegion", "联系省市区"),
        ("contactAddress", "详细地址"),
    ]
    identity = profile.get("candidateIdentity")
    if identity and identity != "FRESH_GRADUATE":
        required.extend([("workUnit", "工作单位"), ("workStartDate", "参加工作时间")])
    if identity == "FRESH_GRADUATE":
        required.extend([("schoolName", "所在学校"), ("graduationDate", "毕业时间")])
    required.append(("educationCertificateFiles", "学历证明"))
    return [label for key, label in required if not profile.get(key)]


def _latest_exam_batch_map(db: Session, order_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Return latest exam batch summary keyed by order id."""
    if not order_ids:
        return {}
    rows: list[tuple[int, int | None, int | None, int | None]] = []
    arrangement_rows = (
        db.query(
            EducationExamArrangement.order_id,
            EducationExamArrangement.round_no,
            EducationExamArrangement.payment_no,
            EducationExamArrangement.attempt_no,
        )
        .filter(EducationExamArrangement.order_id.in_(order_ids))
        .all()
    )
    score_rows = (
        db.query(
            EducationExamScore.order_id,
            EducationExamScore.round_no,
            EducationExamScore.payment_no,
            EducationExamScore.attempt_no,
        )
        .filter(EducationExamScore.order_id.in_(order_ids))
        .all()
    )
    rows.extend(arrangement_rows)
    rows.extend(score_rows)
    latest: dict[int, tuple[int, int, int]] = {}
    for order_id, round_no, payment_no, attempt_no in rows:
        key = (round_no or 1, payment_no or round_no or 1, attempt_no or 1)
        if order_id not in latest or key > latest[order_id]:
            latest[order_id] = key
    return {
        order_id: {
            "examRoundNo": key[0],
            "examPaymentNo": key[1],
            "examAttemptNo": key[2],
            "examBatchText": f"第{key[0]}批次 / 第{key[2]}次考试",
        }
        for order_id, key in latest.items()
    }


def list_pending_students(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    exam_status: str | None = None,
    course_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List Chrome plugin pending signup students with backend pagination."""
    ensure_plugin_permission(db, current_user)
    query = _visible_student_order_query(db, current_user)
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                Student.student_name.ilike(like),
                Student.phone.ilike(like),
                Student.id_card_no.ilike(like),
                Student.student_no.ilike(like),
                COrder.order_no.ilike(like),
                COrder.product_name.ilike(like),
                COrder.certificate_name.ilike(like),
            )
        )
    if course_id:
        query = query.filter(COrder.product_id == course_id)
    if status and status != "ALL":
        if status == "PENDING":
            query = query.filter(or_(COrder.enrollment_status.is_(None), COrder.enrollment_status.in_(["FILLING", "REJECTED"])))
        else:
            query = query.filter(COrder.enrollment_status == status)
    if exam_status and exam_status != "ALL":
        if exam_status == "WAIT_EXAM":
            query = query.filter(or_(COrder.exam_status.is_(None), COrder.exam_status == "WAIT_EXAM"))
        else:
            query = query.filter(COrder.exam_status == exam_status)

    total = query.count()
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    exam_batch_map = _latest_exam_batch_map(db, [order.id for order, _student in rows])
    items: list[dict[str, Any]] = []
    for order, student in rows:
        values = _material_value_map(db, order.id)
        profile = _build_signup_profile(order, student, values)
        missing_fields = _missing_fields(profile)
        normalized_exam_status = order.exam_status or "WAIT_EXAM"
        exam_batch = exam_batch_map.get(order.id, {})
        items.append(
            {
                "studentId": student.id,
                "orderId": order.id,
                "studentName": student.student_name,
                "mobileMasked": _mask_mobile(student.phone),
                "idCardNoMasked": _mask_id_card(student.id_card_no),
                "courseName": order.product_name or order.course_name or order.certificate_name,
                "certificateName": order.certificate_name,
                "signupStatus": "PENDING" if missing_fields else "READY",
                "examStatus": normalized_exam_status,
                "examStatusName": EXAM_SCORE_STATUS_LABELS.get(normalized_exam_status, normalized_exam_status),
                "examRoundNo": exam_batch.get("examRoundNo"),
                "examPaymentNo": exam_batch.get("examPaymentNo"),
                "examAttemptNo": exam_batch.get("examAttemptNo"),
                "examBatchText": exam_batch.get("examBatchText") or "未登记考试批次",
                "lastUpdatedAt": _serialize_timestamp(order.updated_at or order.created_at),
                "missingFields": missing_fields,
            }
        )
    return items, total


def _build_signup_profile(order: COrder, student: Student, values: dict[str, Any]) -> dict[str, Any]:
    """Build one fire signup profile from student, order and material values."""
    birth_date = _birth_date_from_id_card(student.id_card_no)
    candidate_identity = _material_text(values, "candidate_identity") or _candidate_identity(student)
    education_certificate_file = _student_file_payload(student.education_certificate_file, "学历证明")
    if candidate_identity in CANDIDATE_IDENTITY_TEXT.values():
        candidate_identity_text = candidate_identity
        reverse_map = {value: key for key, value in CANDIDATE_IDENTITY_TEXT.items()}
        candidate_identity = reverse_map.get(candidate_identity_text, candidate_identity)
    else:
        candidate_identity_text = CANDIDATE_IDENTITY_TEXT.get(candidate_identity, candidate_identity)

    return {
        "studentId": student.id,
        "orderId": order.id,
        "name": student.student_name,
        "gender": student.gender,
        "genderText": GENDER_TEXT.get(student.gender, student.gender),
        "idCardNoMasked": _mask_id_card(student.id_card_no),
        "mobileMasked": _mask_mobile(student.phone),
        "birthDate": birth_date,
        "age": student.age or _age_from_birth_date(birth_date),
        "nation": student.nation or _material_text(values, "nation"),
        "personType": _material_text(values, "person_type"),
        "personTypeText": _material_text(values, "person_type"),
        "idCardRegion": _student_region(student.household_region) or _material_region(values, "id_card_region"),
        "politicalStatus": _material_text(values, "political_status"),
        "politicalStatusText": _material_text(values, "political_status"),
        "idCardAddress": student.id_card_address or _material_text(values, "id_card_address") or student.contact_address,
        "idCardFrontFile": _student_file_payload(student.id_card_front_file, "身份证正面"),
        "idCardBackFile": _student_file_payload(student.id_card_back_file, "身份证反面"),
        "candidateIdentity": candidate_identity,
        "candidateIdentityText": candidate_identity_text,
        "workUnit": _material_text(values, "work_unit") or student.company_name,
        "workStartDate": _material_text(values, "work_start_date"),
        "occupation": "其他行业",
        "occupationText": "其他行业",
        "schoolName": student.school_name or _material_text(values, "school_name"),
        "educationLevel": None,
        "educationLevelText": None,
        "majorName": None,
        "majorNameText": None,
        "schoolType": "其他",
        "schoolTypeText": "其他",
        "graduationDate": student.graduation_date or _material_text(values, "graduation_date"),
        "contactRegion": _material_region(values, "contact_region"),
        "contactAddress": _material_text(values, "contact_address") or student.contact_address,
        "photo": _photo_payload(values, student),
        "qualification": _material_text(values, "qualification"),
        "qualificationText": _material_text(values, "qualification"),
        "educationCertificateFiles": [education_certificate_file] if education_certificate_file else _material_file_payloads(values, "education_certificate", "学历证明"),
        "candidateCommitmentFiles": _material_file_payloads(values, "candidate_commitment", "考生承诺书"),
        "otherAttachmentFiles": _material_file_payloads(values, "other_attachments", "其他报名附件"),
    }


def get_fire_signup_profile(db: Session, current_user: UnifiedUser, student_id: int) -> dict[str, Any]:
    """Return one fire signup profile for Chrome plugin autofill."""
    ensure_plugin_permission(db, current_user)
    order, student = _latest_visible_order_for_student(db, current_user, student_id)
    values = _material_value_map(db, order.id)
    profile = _build_signup_profile(order, student, values)
    profile["missingFields"] = _missing_fields(profile)
    set_audit_target("education_student", student.id, student.student_name)
    set_audit_content(f"查看学员【{student.student_name}】消防报名资料")
    set_audit_diff({"字段范围": "报名基础信息", "缺失字段": profile["missingFields"]})
    return profile


def get_fire_login_credential(db: Session, current_user: UnifiedUser, student_id: int) -> dict[str, Any]:
    """Return one short-lived fire platform login credential."""
    ensure_plugin_permission(db, current_user)
    order, student = _latest_visible_order_for_student(db, current_user, student_id)
    password = get_settings().station_sync_default_password
    if not student.id_card_no:
        raise AppError("CHROME-PLUGIN-ID-CARD-MISSING", "该学员未维护身份证号，无法一键登录", 400)
    if not password:
        raise AppError("CHROME-PLUGIN-PASSWORD-MISSING", "鉴定站默认密码未配置，无法一键登录", 400)
    set_audit_target("education_student", student.id, student.student_name)
    set_audit_content(f"获取学员【{student.student_name}】消防平台登录凭证")
    set_audit_diff({"目标平台": "消防职业技能鉴定考试网", "账号": _mask_id_card(student.id_card_no)})
    return {
        "studentId": student.id,
        "orderId": order.id,
        "studentName": student.student_name,
        "mobile": student.phone,
        "mobileMasked": _mask_mobile(student.phone),
        "idCardNo": _mask_id_card(student.id_card_no),
        "loginAccount": student.id_card_no,
        "loginPassword": password,
        "expiresIn": 60,
    }


def get_fire_register_credential(db: Session, current_user: UnifiedUser, student_id: int) -> dict[str, Any]:
    """Return one short-lived fire platform register credential."""
    ensure_plugin_permission(db, current_user)
    order, student = _latest_visible_order_for_student(db, current_user, student_id)
    password = get_settings().station_sync_default_password
    if not student.phone:
        raise AppError("CHROME-PLUGIN-MOBILE-MISSING", "该学员未维护手机号，无法一键注册", 400)
    if not student.student_name:
        raise AppError("CHROME-PLUGIN-NAME-MISSING", "该学员未维护姓名，无法一键注册", 400)
    if not student.id_card_no:
        raise AppError("CHROME-PLUGIN-ID-CARD-MISSING", "该学员未维护身份证号，无法一键注册", 400)
    if not password:
        raise AppError("CHROME-PLUGIN-PASSWORD-MISSING", "鉴定站默认密码未配置，无法一键注册", 400)
    set_audit_target("education_student", student.id, student.student_name)
    set_audit_content(f"获取学员【{student.student_name}】消防平台注册资料")
    set_audit_diff(
        {
            "目标平台": "消防职业技能鉴定考试网",
            "手机号": _mask_mobile(student.phone),
            "身份证号": _mask_id_card(student.id_card_no),
            "订单ID": order.id,
        }
    )
    return {
        "studentId": student.id,
        "orderId": order.id,
        "studentName": student.student_name,
        "mobile": student.phone,
        "mobileMasked": _mask_mobile(student.phone),
        "idCardNo": student.id_card_no,
        "idCardNoMasked": _mask_id_card(student.id_card_no),
        "loginPassword": password,
        "expiresIn": 60,
    }


def record_fire_signup_fill_log(
    db: Session,
    current_user: UnifiedUser,
    student_id: int,
    payload: Any,
) -> dict[str, bool]:
    """Record Chrome plugin fire signup autofill result in operation audit."""
    ensure_plugin_permission(db, current_user)
    _, student = _latest_visible_order_for_student(db, current_user, student_id)
    set_audit_target("education_student", student.id, student.student_name)
    set_audit_content(f"填写学员【{student.student_name}】消防报名资料")
    set_audit_diff(
        {
            "目标页面": payload.target_url,
            "成功字段": payload.success_fields,
            "跳过字段": payload.skipped_fields,
            "失败字段": payload.failed_fields,
            "客户端版本": payload.client_version,
        }
    )
    return {"success": True}


def record_fire_register_fill_log(
    db: Session,
    current_user: UnifiedUser,
    student_id: int,
    payload: Any,
) -> dict[str, bool]:
    """Record Chrome plugin fire register autofill result in operation audit."""
    ensure_plugin_permission(db, current_user)
    _, student = _latest_visible_order_for_student(db, current_user, student_id)
    set_audit_target("education_student", student.id, student.student_name)
    set_audit_content(f"填写学员【{student.student_name}】消防平台注册信息")
    set_audit_diff(
        {
            "目标页面": payload.target_url,
            "成功字段": payload.success_fields,
            "跳过字段": payload.skipped_fields,
            "失败字段": payload.failed_fields,
            "客户端版本": payload.client_version,
        }
    )
    return {"success": True}
