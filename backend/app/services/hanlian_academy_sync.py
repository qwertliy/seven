from __future__ import annotations

from datetime import UTC, datetime
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.auth import UnifiedUser
from app.models.business import COrder, HanlianAcademyStudentSyncRecord, Student
from app.models.booking import EducationClass
from app.models.product import CourseProduct


SYNC_SCENE_PAID_ORDER = "PAID_ORDER"
SYNC_SCENE_STUDENT_REPLACEMENT = "STUDENT_REPLACEMENT"
PAID_ORDER_SYNC_ENDPOINT_PATH = "/api/suffix/new-system/synchronous/acceptStudentPaidSync"
STUDENT_REPLACEMENT_SYNC_ENDPOINT_PATH = "/api/suffix/new-system/synchronous/exchangeStudentSpecialSync"


def _stable_json(value: dict[str, Any]) -> str:
    """Return compact JSON text for outbound Hanlian Academy requests."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _normalize_int(value: Any) -> int | None:
    """Convert numeric-like values to int while preserving empty values."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _configured_product_class_id(product_id: int | None) -> int | None:
    """Return configured Hanlian Academy product class id by local product id."""
    if not product_id:
        return None
    raw_map = get_settings().hanlian_academy_product_class_map
    if not raw_map:
        return None
    try:
        parsed = json.loads(raw_map)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    return _normalize_int(parsed.get(str(product_id)) or parsed.get(product_id))


def _student_gender_code(student: Student | None, order: COrder) -> int:
    """Return Hanlian Academy gender code from student or order snapshot."""
    raw_gender = student.gender if student is not None else None
    if raw_gender is None and isinstance(order.student_material_snapshot, dict):
        raw_gender = order.student_material_snapshot.get("sex")
    normalized = str(raw_gender if raw_gender is not None else "0").strip()
    if normalized in {"1", "男", "MALE"}:
        return 1
    return 0


def _legacy_class_id(db: Session, order: COrder) -> int | None:
    """Return the Hanlian Academy product class id for one paid order."""
    if order.legacy_class_id is not None:
        return int(order.legacy_class_id)
    legacy_payload = order.legacy_payload if isinstance(order.legacy_payload, dict) else {}
    legacy_value = _normalize_int(legacy_payload.get("class_class_id") or legacy_payload.get("classClassId"))
    if legacy_value is not None:
        return legacy_value
    if not order.product_id:
        return None
    product = db.query(CourseProduct).filter(CourseProduct.id == order.product_id).first()
    if product is None:
        return None
    if product.legacy_class_id is not None:
        return int(product.legacy_class_id)
    configured_value = _configured_product_class_id(order.product_id)
    if configured_value is not None:
        return configured_value
    if not product.product_code:
        return None
    prefix = "LEGACY_CLASS_"
    if product.product_code.startswith(prefix):
        return _normalize_int(product.product_code[len(prefix) :])
    return None


def _teacher_snapshot(db: Session, order: COrder) -> tuple[str | None, str | None]:
    """Return teacher name and phone for Hanlian Academy course payload."""
    if order.teacher_id:
        from app.models.auth import UnifiedUser

        teacher = db.query(UnifiedUser).filter(UnifiedUser.id == order.teacher_id).first()
        if teacher is not None:
            return teacher.real_name or teacher.username, teacher.phone
    if order.teaching_class_id:
        education_class = db.query(EducationClass).filter(EducationClass.id == order.teaching_class_id).first()
        if education_class is not None:
            if education_class.head_teacher_id:
                from app.models.auth import UnifiedUser

                teacher = db.query(UnifiedUser).filter(UnifiedUser.id == education_class.head_teacher_id).first()
                if teacher is not None:
                    return teacher.real_name or teacher.username, teacher.phone
            return education_class.head_teacher_name, None
    return None, None


def build_paid_student_sync_payload(db: Session, order: COrder, student: Student | None) -> dict[str, Any]:
    """Build Hanlian Academy paid-student synchronization payload."""
    class_class_id = _legacy_class_id(db, order)
    if class_class_id is None:
        raise ValueError("订单缺少瀚联学苑课程映射 class_class_id")
    teacher_name, teacher_phone = _teacher_snapshot(db, order)
    student_name = student.student_name if student is not None else order.customer_name
    phone_number = student.phone if student is not None else order.phone
    identity_num = student.id_card_no if student is not None else None
    if identity_num is None and isinstance(order.student_material_snapshot, dict):
        identity_num = order.student_material_snapshot.get("idCardNo")
    return {
        "name": student_name,
        "student_num": student.student_no if student is not None else order.legacy_student_num,
        "phone_number": phone_number,
        "identity_num": identity_num,
        "user_status": 2,
        "sex": _student_gender_code(student, order),
        "courses": [
            {
                "class_class_id": class_class_id,
                "is_pass_exam": 0,
                "is_refund": 2,
                "teacher_name": teacher_name,
                "teacher_phone": teacher_phone,
            }
        ],
    }


def build_student_replacement_sync_payload(
    db: Session,
    source_order: COrder,
    source_student: Student | None,
    target_order: COrder,
    target_student: Student | None,
) -> dict[str, Any]:
    """Build Hanlian Academy student-replacement synchronization payload."""
    product_class_id = _legacy_class_id(db, source_order)
    if product_class_id is None:
        raise ValueError("订单缺少瀚联学苑课程映射 product_class_id")
    old_name = source_student.student_name if source_student is not None else source_order.customer_name
    old_student_num = source_student.student_no if source_student is not None else source_order.legacy_student_num
    old_phone = source_student.phone if source_student is not None else source_order.phone
    old_identity_num = source_student.id_card_no if source_student is not None else None
    if old_identity_num is None and isinstance(source_order.student_material_snapshot, dict):
        old_identity_num = source_order.student_material_snapshot.get("idCardNo")
    new_name = target_student.student_name if target_student is not None else target_order.customer_name
    new_phone = target_student.phone if target_student is not None else target_order.phone
    new_identity_num = target_student.id_card_no if target_student is not None else None
    if new_identity_num is None and isinstance(target_order.student_material_snapshot, dict):
        new_identity_num = target_order.student_material_snapshot.get("idCardNo")
    required_values = {
        "旧学员姓名": old_name,
        "旧学员学号": old_student_num,
        "旧学员手机号": old_phone,
        "旧学员身份证号": old_identity_num,
        "新学员姓名": new_name,
        "新学员手机号": new_phone,
        "新学员身份证号": new_identity_num,
    }
    missing = [label for label, value in required_values.items() if value is None or str(value).strip() == ""]
    if missing:
        raise ValueError(f"换人同步缺少必填信息：{'、'.join(missing)}")
    return {
        "productClassId": product_class_id,
        "oldStudentInfo": {
            "name": old_name,
            "student_num": old_student_num,
            "phone_number": old_phone,
            "identity_num": old_identity_num,
        },
        "newStudentInfo": {
            "name": new_name,
            "phone_number": new_phone,
            "identity_num": new_identity_num,
            "sex": _student_gender_code(target_student, target_order),
        },
    }


def _endpoint_url(path: str) -> str | None:
    """Return configured Hanlian Academy sync URL for one endpoint path."""
    settings = get_settings()
    base_url = (settings.hanlian_academy_base_url or "").strip().rstrip("/")
    if not base_url:
        return None
    return f"{base_url}{path}"


def _post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Post JSON to Hanlian Academy and return the parsed response."""
    timeout = max(3, get_settings().hanlian_academy_request_timeout_seconds)
    request = Request(
        url=url,
        data=_stable_json(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"瀚联学苑同步接口请求失败：HTTP {exc.code} {raw[:300]}") from exc
    except URLError as exc:
        raise RuntimeError(f"瀚联学苑同步接口连接失败：{exc.reason}") from exc
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"瀚联学苑同步接口返回非JSON：{raw[:300]}") from exc
    if not isinstance(parsed, dict):
        raise RuntimeError("瀚联学苑同步接口返回格式异常")
    if parsed.get("success") is not True or str(parsed.get("code")) not in {"200", "SUCCESS"}:
        raise RuntimeError(str(parsed.get("msg") or parsed.get("message") or "瀚联学苑同步失败"))
    return parsed


def sync_paid_order_to_hanlian_academy(
    db: Session,
    order: COrder,
    student: Student | None,
    current_user: UnifiedUser | None = None,
) -> HanlianAcademyStudentSyncRecord | None:
    """Synchronize one paid C-end order to Hanlian Academy without raising to callers."""
    settings = get_settings()
    if not settings.hanlian_academy_sync_enabled:
        return None
    endpoint_url = _endpoint_url(PAID_ORDER_SYNC_ENDPOINT_PATH)
    if not endpoint_url:
        return None
    record = (
        db.query(HanlianAcademyStudentSyncRecord)
        .filter(
            HanlianAcademyStudentSyncRecord.order_id == order.id,
            HanlianAcademyStudentSyncRecord.sync_scene == SYNC_SCENE_PAID_ORDER,
        )
        .first()
    )
    operator_id = current_user.id if current_user else (order.updated_by or order.created_by or 1)
    if record is None:
        record = HanlianAcademyStudentSyncRecord(
            order_id=order.id,
            order_no=order.order_no,
            sync_scene=SYNC_SCENE_PAID_ORDER,
            created_by=operator_id,
        )
        db.add(record)
        db.flush()
    if record.status == "SUCCESS":
        return record
    try:
        request_payload = build_paid_student_sync_payload(db, order, student)
        response_payload = _post_json(endpoint_url, request_payload)
        record.status = "SUCCESS"
        record.response_code = str(response_payload.get("code") or "")
        record.response_message = str(response_payload.get("msg") or response_payload.get("message") or "成功")[:500]
        record.response_payload = response_payload
        record.last_error = None
    except Exception as exc:  # pragma: no cover - caller must never lose paid order because of remote sync
        request_payload = record.request_payload
        if request_payload is None:
            try:
                request_payload = build_paid_student_sync_payload(db, order, student)
            except Exception:
                request_payload = None
        record.status = "FAILED"
        record.response_code = None
        record.response_message = None
        record.response_payload = None
        record.last_error = str(exc)[:2000]
    record.order_no = order.order_no
    record.student_id = student.id if student is not None else order.student_id
    record.student_name = student.student_name if student is not None else order.customer_name
    record.phone = student.phone if student is not None else order.phone
    record.endpoint_url = endpoint_url
    record.request_payload = request_payload
    record.attempt_count = (record.attempt_count or 0) + 1
    record.last_synced_at = datetime.now(UTC)
    record.updated_by = operator_id
    db.add(record)
    db.commit()
    return record


def sync_student_replacement_to_hanlian_academy(
    db: Session,
    source_order: COrder,
    source_student: Student | None,
    target_order: COrder,
    target_student: Student | None,
    current_user: UnifiedUser | None = None,
) -> HanlianAcademyStudentSyncRecord | None:
    """Synchronize one approved student replacement to Hanlian Academy without raising to callers."""
    settings = get_settings()
    if not settings.hanlian_academy_sync_enabled:
        return None
    endpoint_url = _endpoint_url(STUDENT_REPLACEMENT_SYNC_ENDPOINT_PATH)
    if not endpoint_url:
        return None
    record = (
        db.query(HanlianAcademyStudentSyncRecord)
        .filter(
            HanlianAcademyStudentSyncRecord.order_id == target_order.id,
            HanlianAcademyStudentSyncRecord.sync_scene == SYNC_SCENE_STUDENT_REPLACEMENT,
        )
        .first()
    )
    operator_id = current_user.id if current_user else (target_order.updated_by or target_order.created_by or 1)
    if record is None:
        record = HanlianAcademyStudentSyncRecord(
            order_id=target_order.id,
            order_no=target_order.order_no,
            sync_scene=SYNC_SCENE_STUDENT_REPLACEMENT,
            created_by=operator_id,
        )
        db.add(record)
        db.flush()
    if record.status == "SUCCESS":
        return record
    try:
        request_payload = build_student_replacement_sync_payload(db, source_order, source_student, target_order, target_student)
        response_payload = _post_json(endpoint_url, request_payload)
        record.status = "SUCCESS"
        record.response_code = str(response_payload.get("code") or "")
        record.response_message = str(response_payload.get("msg") or response_payload.get("message") or "成功")[:500]
        record.response_payload = response_payload
        record.last_error = None
    except Exception as exc:  # pragma: no cover - caller must never lose replacement result because of remote sync
        request_payload = record.request_payload
        if request_payload is None:
            try:
                request_payload = build_student_replacement_sync_payload(db, source_order, source_student, target_order, target_student)
            except Exception:
                request_payload = None
        record.status = "FAILED"
        record.response_code = None
        record.response_message = None
        record.response_payload = None
        record.last_error = str(exc)[:2000]
    record.order_no = target_order.order_no
    record.student_id = target_student.id if target_student is not None else target_order.student_id
    record.student_name = target_student.student_name if target_student is not None else target_order.customer_name
    record.phone = target_student.phone if target_student is not None else target_order.phone
    record.endpoint_url = endpoint_url
    record.request_payload = request_payload
    record.attempt_count = (record.attempt_count or 0) + 1
    record.last_synced_at = datetime.now(UTC)
    record.updated_by = operator_id
    record.remark = f"订单换人同步，原订单：{source_order.order_no}"
    db.add(record)
    db.commit()
    return record
