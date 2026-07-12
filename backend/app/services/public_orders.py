from __future__ import annotations

import json
from datetime import datetime, time, timedelta
import re
from typing import Any

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm import aliased

from app.models.auth import UnifiedUser
from app.models.business import COrder, Student
from app.models.booking import EducationClass
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.models.education_lifecycle import EducationExamScore
from app.models.product import CourseProduct, CourseProductFeeComponent


PRACTICAL_SUBJECT_CODES = {"LEARN", "PRACTICE", "SKILL"}
THEORY_SUBJECT_CODES = {"THEORY"}
LEGACY_PRODUCT_CODE_PATTERN = re.compile(r"^LEGACY_CLASS_(\d+)$")


def _window_start_for_latest_orders(now: datetime | None = None) -> datetime:
    """Return yesterday 04:00 as the default latest-order window start."""
    current = now or datetime.now()
    yesterday = current.date() - timedelta(days=1)
    return datetime.combine(yesterday, time(hour=4), tzinfo=current.tzinfo)


def _format_datetime(value: object | None) -> str | None:
    """Format API datetime values as SQL-style local datetime strings."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def _legacy_value(payload: dict[str, Any] | None, *keys: str) -> Any:
    """Read the first available value from one legacy payload snapshot."""
    if not isinstance(payload, dict):
        return None
    for key in keys:
        if key in payload and payload[key] is not None:
            return payload[key]
    return None


def _normalize_int(value: Any) -> int | None:
    """Convert numeric-like values into int while preserving missing values."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _legacy_or_id(value: Any) -> int | None:
    """Return legacy_id first, then fallback id when legacy_id is missing."""
    legacy_id = _normalize_int(getattr(value, "legacy_id", None))
    if legacy_id is not None:
        return legacy_id
    return _normalize_int(getattr(value, "id", None))


def _status_code(order: COrder) -> int | None:
    """Return a legacy-compatible user status code when available."""
    legacy_status = _legacy_value(order.legacy_payload, "user_status", "userStatus")
    if legacy_status is not None:
        return _normalize_int(legacy_status)
    if order.is_deleted or order.order_effect_status == "INVALID":
        return 0
    return 2


def _pass_code(value: Any) -> int | None:
    """Return a legacy pass code from current or legacy status values."""
    if value is None:
        return None
    normalized = str(value).strip().upper()
    if normalized in {"PASS", "PASSED", "APPROVED", "QUALIFIED", "1"}:
        return 1
    if normalized in {"FAIL", "FAILED", "REJECTED", "UNQUALIFIED", "2"}:
        return 2
    return _normalize_int(value)


def _score_value(value: Any) -> int | float | str | None:
    """Serialize one score value in a legacy-friendly form."""
    normalized = _normalize_int(value)
    if normalized is not None:
        return normalized
    if value is None:
        return None
    try:
        numeric_value = float(value)
    except (TypeError, ValueError):
        return value
    return int(numeric_value) if numeric_value.is_integer() else numeric_value


def _refund_code(order: COrder) -> int:
    """Return a legacy-compatible refund code."""
    legacy_refund = _legacy_value(order.legacy_payload, "is_refund", "isRefund")
    normalized_legacy = _normalize_int(legacy_refund)
    if normalized_legacy is not None:
        return normalized_legacy
    if (order.refunded_amount or 0) > 0 or order.refund_status in {
        "REFUNDED",
        "PARTIAL_REFUNDED",
        "APPROVED",
    }:
        return 1
    return 2


def _product_legacy_id(
    order: COrder,
    product: CourseProduct | None,
    legacy_payload: dict[str, Any],
) -> int | None:
    """Return the legacy class_class id for one order product."""
    legacy_product_id = _normalize_int(_legacy_value(legacy_payload, "class_class_id", "classClassId"))
    if legacy_product_id is not None:
        return legacy_product_id
    if order.legacy_class_id is not None:
        return order.legacy_class_id
    product_legacy_class_id = getattr(product, "legacy_class_id", None) if product else None
    if product_legacy_class_id is not None:
        return product_legacy_class_id
    if product and product.product_code:
        matched = LEGACY_PRODUCT_CODE_PATTERN.match(product.product_code)
        if matched:
            return int(matched.group(1))
    return None


def _legacy_dimension_id(row: Any) -> int:
    """Return the legacy dimension ID used by Hanlian Academy product tables."""
    legacy_id = _normalize_int(getattr(row, "legacy_id", None))
    if legacy_id is not None:
        return legacy_id
    return int(row.id)


def _hanlian_status(value: str | None, *, deleted: bool = False) -> int:
    """Convert local status values to Hanlian's 1/0 effective flag."""
    if deleted:
        return 0
    return 1 if (value or "").strip().upper() in {"ACTIVE", "ON_SHELF"} else 0


def _status_text(status: int) -> str:
    """Return the Chinese status label expected by legacy product sync."""
    return "上架" if status == 1 else "下架"


def _money_int(value: Any) -> int | None:
    """Convert a money value to the integer format consumed by Hanlian product sync."""
    if value is None:
        return None
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _latest_score_pass(scores: list[EducationExamScore], subject_codes: set[str]) -> int | None:
    """Return the latest pass code for one subject group."""
    matched_scores = [
        score
        for score in scores
        if (score.subject_type or "").strip().upper() in subject_codes
    ]
    if not matched_scores:
        return None
    latest = max(
        matched_scores,
        key=lambda score: (
            score.round_no or 0,
            score.payment_no or 0,
            score.attempt_no or 0,
            score.exam_time or datetime.min,
            score.id or 0,
        ),
    )
    return _pass_code(latest.pass_status)


def _latest_subject_score(scores: list[EducationExamScore], subject_codes: set[str]) -> EducationExamScore | None:
    """Return the latest score row for one subject group."""
    matched_scores = [
        score
        for score in scores
        if (score.subject_type or "").strip().upper() in subject_codes
    ]
    if not matched_scores:
        return None
    return max(
        matched_scores,
        key=lambda score: (
            score.round_no or 0,
            score.payment_no or 0,
            score.attempt_no or 0,
            score.exam_time or datetime.min,
            score.id or 0,
        ),
    )


def _student_exam_info(scores: list[EducationExamScore]) -> str | None:
    """Return the legacy examInfo JSON string for one student."""
    theory_score = _latest_subject_score(scores, THEORY_SUBJECT_CODES)
    operate_score = _latest_subject_score(scores, PRACTICAL_SUBJECT_CODES)
    if theory_score is None and operate_score is None:
        return None
    exam_info = {
        "lastTheoryTime": _format_datetime(theory_score.exam_time if theory_score else None) or "",
        "lastTheoryScore": _score_value(theory_score.score) if theory_score else 0,
        "isTheoryPass": 1 if theory_score and _pass_code(theory_score.pass_status) == 1 else 0,
        "lastOperateTime": _format_datetime(operate_score.exam_time if operate_score else None) or "",
        "lastOperateScore": _score_value(operate_score.score) if operate_score else 0,
        "isOperatePass": 1 if operate_score and _pass_code(operate_score.pass_status) == 1 else 0,
    }
    return json.dumps(exam_info, ensure_ascii=False, separators=(",", ":"))


def _exam_pass_code(order: COrder, scores: list[EducationExamScore], legacy_payload: dict[str, Any]) -> int | None:
    """Return the overall exam pass code for one order."""
    legacy_pass = _pass_code(_legacy_value(legacy_payload, "is_pass_exam", "isPassExam"))
    if legacy_pass is not None:
        return legacy_pass
    known_passes = [_pass_code(score.pass_status) for score in scores if _pass_code(score.pass_status) is not None]
    if known_passes and all(value == 1 for value in known_passes):
        return 1
    if any(value == 2 for value in known_passes):
        return 2
    return _pass_code(order.exam_status)


def _student_exam_pass_code(scores: list[EducationExamScore]) -> int:
    """Return the legacy overall pass code for one student exam batch."""
    theory_pass = _latest_score_pass(scores, THEORY_SUBJECT_CODES)
    operate_pass = _latest_score_pass(scores, PRACTICAL_SUBJECT_CODES)
    return 1 if theory_pass == 1 and operate_pass == 1 else 0


def _teacher_name(
    teacher: UnifiedUser | None,
    education_class: EducationClass | None,
    class_teacher: UnifiedUser | None,
) -> str | None:
    """Return the class head teacher display name."""
    if teacher:
        return teacher.real_name or teacher.username
    if class_teacher:
        return class_teacher.real_name or class_teacher.username
    return education_class.head_teacher_name if education_class else None


def _serialize_latest_order(row: tuple[Any, ...], scores: list[EducationExamScore] | None = None) -> dict[str, Any]:
    """Serialize one C-end order for the public latest-order API."""
    (
        order,
        student,
        product,
        _certificate,
        work_type,
        work_level,
        work_direction,
        teacher,
        education_class,
        class_teacher,
    ) = row
    scores = scores or []
    legacy_payload = order.legacy_payload if isinstance(order.legacy_payload, dict) else {}
    student_num = order.legacy_student_num or _legacy_value(legacy_payload, "student_num", "studentNum")
    student_name = student.student_name if student else order.customer_name
    student_phone = student.phone if student else order.phone
    sex = student.gender if student else _legacy_value(legacy_payload, "sex", "gender")
    product_legacy_id = _product_legacy_id(order, product, legacy_payload)
    return {
        "id": order.id,
        "name": student_name,
        "user_id": order.owner_id,
        "student_num": student_num,
        "phone_number": student_phone,
        "identity_num": (
            student.id_card_no
            if student
            else _legacy_value(
                legacy_payload,
                "identity_num",
                "identityNum",
                "id_card_no",
                "idCardNo",
            )
        ),
        "user_status": _status_code(order),
        "sex": _normalize_int(sex),
        "word_class_id": _legacy_or_id(work_type) if work_type is not None else _normalize_int(
            _legacy_value(legacy_payload, "word_class_id", "wordClassId")
        ),
        "card_level_class_id": _legacy_or_id(work_level)
        if work_level is not None
        else _normalize_int(
            _legacy_value(legacy_payload, "card_level_class_id", "cardLevelClassId")
        ),
        "word_direction_class_id": _legacy_or_id(work_direction) if work_direction is not None else _normalize_int(
            _legacy_value(legacy_payload, "word_direction_class_id", "wordDirectionClassId")
        ),
        "class_class_id": product_legacy_id,
        "learn_pass": _latest_score_pass(scores, PRACTICAL_SUBJECT_CODES)
        or _pass_code(_legacy_value(legacy_payload, "learn_pass", "learnPass", "learn_status", "learnStatus")),
        "theory_pass": _latest_score_pass(scores, THEORY_SUBJECT_CODES)
        or _pass_code(
            _legacy_value(legacy_payload, "theory_pass", "theoryPass", "theory_status", "theoryStatus")
        ),
        "is_pass_exam": _exam_pass_code(order, scores, legacy_payload),
        "is_refund": _refund_code(order),
        "created_at": _format_datetime(order.created_at),
        "teacherName": _teacher_name(teacher, education_class, class_teacher),
        "teacherPhone": (teacher.phone if teacher else None) or (class_teacher.phone if class_teacher else None),
    }


def _student_exam_match_key(
    phone: object | None,
    name: object | None,
    identity_num: object | None,
    word_class_id: object | None,
    card_level_class_id: object | None,
    word_direction_class_id: object | None,
    class_class_id: object | None,
) -> tuple[str, str, str, str, str, str, str]:
    """Return a normalized match key for one student exam request or row."""
    return tuple("" if value is None else str(value).strip() for value in (
        phone,
        name,
        identity_num,
        word_class_id,
        card_level_class_id,
        word_direction_class_id,
        class_class_id,
    ))


def _student_exam_row_query(db: Session, item: dict[str, Any]):
    """Build one exact-match query for a public student exam score request item."""
    tel = (item.get("tel") or "").strip()
    real_name = (item.get("realName") or "").strip()
    id_card = (item.get("idCard") or "").strip()
    word_class_id = _normalize_int(item.get("wordClassId"))
    card_level_class_id = _normalize_int(item.get("cardLevelClassId"))
    word_direction_class_id = _normalize_int(item.get("wordDirectionClassId"))
    class_class_id = _normalize_int(item.get("classClassId"))

    query = (
        db.query(
            COrder,
            Student,
            CourseProduct,
            Certificate,
            WorkType,
            WorkLevel,
            WorkDirection,
        )
        .join(Student, Student.id == COrder.student_id)
        .outerjoin(CourseProduct, CourseProduct.id == COrder.product_id)
        .outerjoin(Certificate, Certificate.id == func.coalesce(COrder.certificate_id, CourseProduct.certificate_id))
        .outerjoin(WorkType, WorkType.id == Certificate.work_type_id)
        .outerjoin(WorkLevel, WorkLevel.id == Certificate.work_level_id)
        .outerjoin(WorkDirection, WorkDirection.id == Certificate.work_direction_id)
        .filter(COrder.is_deleted.is_(False), Student.is_deleted.is_(False))
    )
    if tel:
        query = query.filter(Student.phone == tel)
    if real_name:
        query = query.filter(Student.student_name == real_name)
    if id_card:
        query = query.filter(Student.id_card_no == id_card)
    if word_class_id is not None:
        query = query.filter(or_(WorkType.legacy_id == word_class_id, and_(WorkType.legacy_id.is_(None), WorkType.id == word_class_id)))
    if card_level_class_id is not None:
        query = query.filter(or_(WorkLevel.legacy_id == card_level_class_id, and_(WorkLevel.legacy_id.is_(None), WorkLevel.id == card_level_class_id)))
    if word_direction_class_id is not None:
        query = query.filter(or_(WorkDirection.legacy_id == word_direction_class_id, and_(WorkDirection.legacy_id.is_(None), WorkDirection.id == word_direction_class_id)))
    if class_class_id is not None:
        query = query.filter(
            or_(
                COrder.legacy_class_id == class_class_id,
                CourseProduct.legacy_class_id == class_class_id,
                CourseProduct.product_code == f"LEGACY_CLASS_{class_class_id}",
            )
    )
    return query.order_by(COrder.created_at.desc(), COrder.id.desc()).limit(1)


def _student_teacher_row_query(db: Session, item: dict[str, Any]):
    """Build one exact-match query for a public student teacher request item."""
    tel = (item.get("tel") or "").strip()
    real_name = (item.get("realName") or "").strip()
    id_card = (item.get("idCard") or "").strip()
    word_class_id = _normalize_int(item.get("wordClassId"))
    card_level_class_id = _normalize_int(item.get("cardLevelClassId"))
    word_direction_class_id = _normalize_int(item.get("wordDirectionClassId"))
    class_class_id = _normalize_int(item.get("classClassId"))

    teacher_alias = aliased(UnifiedUser)
    class_teacher_alias = aliased(UnifiedUser)
    query = (
        db.query(
            COrder,
            Student,
            CourseProduct,
            Certificate,
            WorkType,
            WorkLevel,
            WorkDirection,
            teacher_alias,
            EducationClass,
            class_teacher_alias,
        )
        .join(Student, Student.id == COrder.student_id)
        .outerjoin(CourseProduct, CourseProduct.id == COrder.product_id)
        .outerjoin(Certificate, Certificate.id == func.coalesce(COrder.certificate_id, CourseProduct.certificate_id))
        .outerjoin(WorkType, WorkType.id == Certificate.work_type_id)
        .outerjoin(WorkLevel, WorkLevel.id == Certificate.work_level_id)
        .outerjoin(WorkDirection, WorkDirection.id == Certificate.work_direction_id)
        .outerjoin(teacher_alias, teacher_alias.id == COrder.teacher_id)
        .outerjoin(EducationClass, EducationClass.id == COrder.teaching_class_id)
        .outerjoin(class_teacher_alias, class_teacher_alias.id == EducationClass.head_teacher_id)
        .filter(COrder.is_deleted.is_(False), Student.is_deleted.is_(False))
    )
    if tel:
        query = query.filter(Student.phone == tel)
    if real_name:
        query = query.filter(Student.student_name == real_name)
    if id_card:
        query = query.filter(Student.id_card_no == id_card)
    if word_class_id is not None:
        query = query.filter(or_(WorkType.legacy_id == word_class_id, and_(WorkType.legacy_id.is_(None), WorkType.id == word_class_id)))
    if card_level_class_id is not None:
        query = query.filter(
            or_(WorkLevel.legacy_id == card_level_class_id, and_(WorkLevel.legacy_id.is_(None), WorkLevel.id == card_level_class_id))
        )
    if word_direction_class_id is not None:
        query = query.filter(
            or_(
                WorkDirection.legacy_id == word_direction_class_id,
                and_(WorkDirection.legacy_id.is_(None), WorkDirection.id == word_direction_class_id),
            )
        )
    if class_class_id is not None:
        query = query.filter(
            or_(
                COrder.legacy_class_id == class_class_id,
                CourseProduct.legacy_class_id == class_class_id,
                CourseProduct.product_code == f"LEGACY_CLASS_{class_class_id}",
            )
        )
    return query.order_by(COrder.created_at.desc(), COrder.id.desc()).limit(1)


def _serialize_student_exam_score(row: tuple[Any, ...], scores: list[EducationExamScore] | None = None, user_id: int | None = None) -> dict[str, Any]:
    """Serialize one student exam score response row."""
    order, student, product, _certificate, work_type, work_level, work_direction = row
    scores = scores or []
    exam_info = _student_exam_info(scores)
    return {
        "userId": user_id,
        "tel": student.phone if student else order.phone,
        "realName": student.student_name if student else order.customer_name,
        "idCard": student.id_card_no if student else None,
        "classClassId": _product_legacy_id(order, product, order.legacy_payload if isinstance(order.legacy_payload, dict) else {}),
        "wordClassId": _legacy_or_id(work_type) if work_type is not None else None,
        "cardLevelClassId": _legacy_or_id(work_level) if work_level is not None else None,
        "wordDirectionClassId": _legacy_or_id(work_direction) if work_direction is not None else None,
        "examInfo": exam_info,
        "isPass": _student_exam_pass_code(scores),
        "mark": 1,
    }


def _student_teacher_name(
    teacher: UnifiedUser | None,
    education_class: EducationClass | None,
    class_teacher: UnifiedUser | None,
) -> str | None:
    """Return the matched teacher display name for one student course row."""
    if teacher and (teacher.real_name or teacher.username):
        return teacher.real_name or teacher.username
    if class_teacher and (class_teacher.real_name or class_teacher.username):
        return class_teacher.real_name or class_teacher.username
    if education_class and education_class.head_teacher_name:
        return education_class.head_teacher_name
    return None


def _student_teacher_phone(
    teacher: UnifiedUser | None,
    class_teacher: UnifiedUser | None,
) -> str | None:
    """Return the matched teacher phone for one student course row."""
    if teacher and teacher.phone:
        return teacher.phone
    if class_teacher and class_teacher.phone:
        return class_teacher.phone
    return None


def _serialize_student_teacher_score(row: tuple[Any, ...], user_id: int | None = None) -> dict[str, Any]:
    """Serialize one student teacher response row."""
    order, student, product, _certificate, work_type, work_level, work_direction, teacher, education_class, class_teacher = row
    teacher_name = _student_teacher_name(teacher, education_class, class_teacher)
    teacher_phone = _student_teacher_phone(teacher, class_teacher)
    mark = 1 if teacher_name and teacher_name != "王艺" else 0
    payload = {
        "userId": user_id,
        "tel": student.phone if student else order.phone,
        "realName": student.student_name if student else order.customer_name,
        "idCard": student.id_card_no if student else None,
        "classClassId": _product_legacy_id(order, product, order.legacy_payload if isinstance(order.legacy_payload, dict) else {}),
        "wordClassId": work_type.legacy_id if work_type else None,
        "cardLevelClassId": work_level.legacy_id if work_level else None,
        "wordDirectionClassId": work_direction.legacy_id if work_direction else None,
        "teacherName": teacher_name,
        "teacherTel": teacher_phone,
        "mark": mark,
    }
    return payload


def list_public_latest_orders(db: Session, limit: int = 1000) -> list[dict[str, Any]]:
    """Return latest C-end orders created from yesterday 04:00 to now."""
    bounded_limit = min(max(limit, 1), 5000)
    window_start = _window_start_for_latest_orders()
    teacher_alias = aliased(UnifiedUser)
    class_teacher_alias = aliased(UnifiedUser)
    rows = (
        db.query(
            COrder,
            Student,
            CourseProduct,
            Certificate,
            WorkType,
            WorkLevel,
            WorkDirection,
            teacher_alias,
            EducationClass,
            class_teacher_alias,
        )
        .outerjoin(Student, Student.id == COrder.student_id)
        .outerjoin(CourseProduct, CourseProduct.id == COrder.product_id)
        .outerjoin(Certificate, Certificate.id == func.coalesce(COrder.certificate_id, CourseProduct.certificate_id))
        .outerjoin(WorkType, WorkType.id == Certificate.work_type_id)
        .outerjoin(WorkLevel, WorkLevel.id == Certificate.work_level_id)
        .outerjoin(WorkDirection, WorkDirection.id == Certificate.work_direction_id)
        .outerjoin(teacher_alias, teacher_alias.id == COrder.teacher_id)
        .outerjoin(EducationClass, EducationClass.id == COrder.teaching_class_id)
        .outerjoin(class_teacher_alias, class_teacher_alias.id == EducationClass.head_teacher_id)
        .filter(
            COrder.is_deleted.is_(False),
            COrder.created_at >= window_start,
            COrder.created_at <= datetime.now(),
        )
        .order_by(COrder.created_at.desc(), COrder.id.desc())
        .limit(bounded_limit)
        .all()
    )
    order_ids = [row[0].id for row in rows]
    score_map: dict[int, list[EducationExamScore]] = {order_id: [] for order_id in order_ids}
    if order_ids:
        score_rows = (
            db.query(EducationExamScore)
            .filter(EducationExamScore.order_id.in_(order_ids))
            .order_by(
                EducationExamScore.order_id.asc(),
                EducationExamScore.round_no.asc(),
                EducationExamScore.payment_no.asc(),
                EducationExamScore.attempt_no.asc(),
                EducationExamScore.id.asc(),
            )
            .all()
        )
        for score in score_rows:
            if score.order_id is not None:
                score_map.setdefault(score.order_id, []).append(score)
    return [_serialize_latest_order(row, score_map.get(row[0].id, [])) for row in rows]


def list_public_student_exam_scores(db: Session, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return latest exam scores for one batch of public student keys."""
    if not items:
        return []
    matched_rows: dict[int, tuple[Any, ...]] = {}
    order_ids: list[int] = []
    for index, item in enumerate(items):
        row = _student_exam_row_query(db, item).first()
        if row is None:
            continue
        matched_rows[index] = row
        order = row[0]
        if order.id is not None:
            order_ids.append(order.id)

    score_map: dict[int, list[EducationExamScore]] = {order_id: [] for order_id in order_ids}
    if order_ids:
        score_rows = (
            db.query(EducationExamScore)
            .filter(EducationExamScore.order_id.in_(sorted(set(order_ids))))
            .order_by(
                EducationExamScore.order_id.asc(),
                EducationExamScore.round_no.asc(),
                EducationExamScore.payment_no.asc(),
                EducationExamScore.attempt_no.asc(),
                EducationExamScore.id.asc(),
            )
            .all()
        )
        for score in score_rows:
            if score.order_id is not None:
                score_map.setdefault(score.order_id, []).append(score)
    result: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        matched_row = matched_rows.get(index)
        if matched_row is None:
            result.append({**item, "mark": 0})
        else:
            order = matched_row[0]
            result.append(
                {
                    **_serialize_student_exam_score(matched_row, score_map.get(order.id, []), item.get("userId")),
                    "userId": item.get("userId"),
                }
            )
    return result


def list_public_student_teacher_sync(db: Session, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return latest matched teacher info for one batch of student keys."""
    if not items:
        return []
    matched_rows: dict[int, tuple[Any, ...]] = {}
    for index, item in enumerate(items):
        row = _student_teacher_row_query(db, item).first()
        if row is not None:
            matched_rows[index] = row
    result: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        matched_row = matched_rows.get(index)
        if matched_row is None:
            result.append({**item, "mark": 0})
        else:
            result.append(_serialize_student_teacher_score(matched_row, item.get("userId")))
    return result


def _serialize_hanlian_word_class(item: WorkType) -> dict[str, Any]:
    """Serialize one work type for Hanlian product-class synchronization."""
    status = _hanlian_status(item.status, deleted=item.is_deleted)
    return {
        "id": _legacy_dimension_id(item),
        "type": item.work_type_category or item.code or str(item.id),
        "name": item.name,
        "status": status,
        "status_text": _status_text(status),
    }


def _serialize_hanlian_card_level_class(item: WorkLevel, work_type: WorkType | None) -> dict[str, Any]:
    """Serialize one work level for Hanlian product-class synchronization."""
    status = _hanlian_status(item.status, deleted=item.is_deleted)
    return {
        "id": _legacy_dimension_id(item),
        "name": item.name,
        "status": status,
        "status_text": _status_text(status),
        "word_class_id": _legacy_dimension_id(work_type) if work_type is not None else item.work_type_id,
        "money": None,
    }


def _serialize_hanlian_word_direction_class(
    item: WorkDirection,
    work_type: WorkType | None,
    work_level: WorkLevel | None,
) -> dict[str, Any]:
    """Serialize one work direction for Hanlian product-class synchronization."""
    status = _hanlian_status(item.status, deleted=item.is_deleted)
    return {
        "id": _legacy_dimension_id(item),
        "name": item.name,
        "status": status,
        "status_text": _status_text(status),
        "word_class_id": _legacy_dimension_id(work_type) if work_type is not None else item.work_type_id,
        "card_level_class_id": _legacy_dimension_id(work_level) if work_level is not None else item.work_level_id,
    }


def _serialize_hanlian_product_class(
    item: CourseProduct,
    certificate: Certificate,
    work_type: WorkType | None,
    work_level: WorkLevel | None,
    work_direction: WorkDirection | None,
    appraisal_amounts: dict[int, int],
) -> dict[str, Any]:
    """Serialize one course product as Hanlian product_class data."""
    status = _hanlian_status(item.status, deleted=item.is_deleted)
    legacy_class_id = int(item.legacy_class_id) if item.legacy_class_id is not None else item.id
    return {
        "id": legacy_class_id,
        "name": item.product_name,
        "status": status,
        "status_text": _status_text(status),
        "word_class_id": _legacy_dimension_id(work_type) if work_type is not None else certificate.work_type_id,
        "card_level_class_id": _legacy_dimension_id(work_level) if work_level is not None else certificate.work_level_id,
        "word_direction_class_id": _legacy_dimension_id(work_direction) if work_direction is not None else certificate.work_direction_id,
        "money": _money_int(item.sale_price),
        "class_rule_id": item.class_rule_id,
        "appraisalMoney": appraisal_amounts.get(item.id, 0),
        "new_system_product_id": item.id,
        "product_code": item.product_code,
    }


def _appraisal_fee_amounts(db: Session, product_ids: list[int]) -> dict[int, int]:
    """Return appraisal-fee totals keyed by product ID for Hanlian product sync."""
    if not product_ids:
        return {}
    rows = (
        db.query(CourseProductFeeComponent)
        .filter(
            CourseProductFeeComponent.product_id.in_(product_ids),
            CourseProductFeeComponent.component_type == "APPRAISAL_FEE",
            CourseProductFeeComponent.status == "ACTIVE",
            CourseProductFeeComponent.is_deleted.is_(False),
        )
        .all()
    )
    result: dict[int, int] = {}
    for row in rows:
        result[row.product_id] = result.get(row.product_id, 0) + (_money_int(row.amount) or 0)
    return result


def get_hanlian_product_class_sync_data(db: Session) -> dict[str, list[dict[str, Any]]]:
    """Return product dimensions and product classes in Hanlian's legacy sync shape."""
    work_types = db.query(WorkType).filter(WorkType.is_deleted.is_(False)).order_by(WorkType.sort.asc(), WorkType.id.asc()).all()
    work_levels = db.query(WorkLevel).filter(WorkLevel.is_deleted.is_(False)).order_by(WorkLevel.sort.asc(), WorkLevel.id.asc()).all()
    work_directions = (
        db.query(WorkDirection)
        .filter(WorkDirection.is_deleted.is_(False))
        .order_by(WorkDirection.sort.asc(), WorkDirection.id.asc())
        .all()
    )
    product_rows = (
        db.query(CourseProduct, Certificate, WorkType, WorkLevel, WorkDirection)
        .join(Certificate, Certificate.id == CourseProduct.certificate_id)
        .outerjoin(WorkType, WorkType.id == Certificate.work_type_id)
        .outerjoin(WorkLevel, WorkLevel.id == Certificate.work_level_id)
        .outerjoin(WorkDirection, WorkDirection.id == Certificate.work_direction_id)
        .filter(
            CourseProduct.is_deleted.is_(False),
            Certificate.is_deleted.is_(False),
        )
        .order_by(CourseProduct.legacy_class_id.is_(None).asc(), CourseProduct.legacy_class_id.asc(), CourseProduct.id.asc())
        .all()
    )
    product_ids = [row[0].id for row in product_rows]
    appraisal_amounts = _appraisal_fee_amounts(db, product_ids)
    work_type_map = {item.id: item for item in work_types}
    work_level_map = {item.id: item for item in work_levels}
    return {
        "word_class": [_serialize_hanlian_word_class(item) for item in work_types],
        "card_level_class_data": [
            _serialize_hanlian_card_level_class(item, work_type_map.get(item.work_type_id))
            for item in work_levels
        ],
        "word_direction_class_data": [
            _serialize_hanlian_word_direction_class(
                item,
                work_type_map.get(item.work_type_id),
                work_level_map.get(item.work_level_id) if item.work_level_id is not None else None,
            )
            for item in work_directions
        ],
        "class_class_data": [
            _serialize_hanlian_product_class(product, certificate, work_type, work_level, work_direction, appraisal_amounts)
            for product, certificate, work_type, work_level, work_direction in product_rows
        ],
    }
