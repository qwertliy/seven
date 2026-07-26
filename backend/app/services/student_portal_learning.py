from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.booking import EducationBookingRecord, EducationSchedule
from app.models.auth import UnifiedUser
from app.models.approval import ApprovalActionLog
from app.models.business import (
    COrder,
    FinanceInvoiceApplication,
    FinanceInvoiceApplicationItem,
    FinanceInvoiceApprovalRequest,
    FinanceInvoiceApprovalRequestItem,
    Student,
)
from app.models.product import (
    CourseProduct,
    CourseProductSku,
    CourseSku,
    EducationCourse,
    EducationCourseChapter,
    EducationCourseLesson,
    EducationCourseStudyRecord,
)
from app.models.question_bank import PracticeAnswer, Question, QuestionBank, StudentWrongQuestion
from app.models.question_bank import QuestionBankChapter, QuestionBankSubject
from app.models.new_question_bank import NewChapter, NewQuestion, NewQuestionBank, NewQuestionBankChapter
from app.schemas.booking import EducationBookingCreateRequest, EducationBookingHandleRequest
from app.services.booking import (
    booking_free_cancel_before_hours,
    cancel_booking_record,
    create_booking_record,
    ensure_order_booking_entitlement,
    is_offline_booking_sku,
    serialize_booking_entitlement,
    serialize_booking_record,
    serialize_schedule,
)
from app.schemas.admin_manage import FinanceInvoiceOrderApprovalSubmitRequest
from app.schemas.student_portal import StudentInvoiceApplyRequest
from app.services.finance import (
    _invoice_info_snapshot_from_order_item,
    _submit_invoice_approval,
    list_finance_invoice_order_candidates,
    submit_finance_invoice_order_approval_request,
)
from app.services.course_products import order_fee_item_map
from app.services.student_portal import (
    _student_display_name,
    _student_login_order_previews,
    _student_material_status,
    _student_portal_active_order_filters,
    serialize_student,
)
from app.services.c_order_events import list_c_order_events
from app.services.order_question_entitlements import list_student_question_entitlements


ACTIVE_STATUSES = {"ACTIVE", "PUBLISHED", "ENABLED", "ON_SALE"}
ONLINE_COURSE_CATEGORY = "ONLINE_COURSE"
QUESTION_BANK_CATEGORY = "QUESTION_BANK"
OFFLINE_BOOKING_CATEGORY = "OFFLINE_BOOKING"


def _iso(value: Any) -> str | None:
    """Return one datetime-like value as ISO text."""
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _money(value: Any) -> str:
    """Return a money-like value as plain decimal text."""
    if value is None:
        return "0.00"
    return f"{float(value):.2f}"


def _decimal_money(value: Any) -> Decimal:
    """Return one money-like value as Decimal for invoice calculations."""
    if value is None:
        return Decimal("0.00")
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except Exception:
        return Decimal("0.00")


def _student_order_status(order: COrder) -> tuple[str, str]:
    """Map backend order/payment states into student-facing order status."""
    payment_status = str(order.payment_status or "").upper()
    status = str(order.status or "").upper()
    effect_status = str(order.order_effect_status or "").upper()
    refund_status = str(order.refund_status or "").upper()
    if (
        effect_status in {"INVALID", "CANCELED", "CANCELLED"}
        or status in {"CANCELED", "CANCELLED", "CLOSED"}
        or payment_status in {"CANCELED", "CANCELLED", "CLOSED", "REFUNDED", "REFUND_SUCCESS"}
        or refund_status in {"REFUNDED", "REFUND_SUCCESS"}
    ):
        return "CLOSED", "已关闭"
    order_amount = float(order.amount or 0)
    paid_amount = float(order.paid_amount or 0)
    if payment_status in {"PAID", "FREE_SERVICE"} or status in {"PAID", "FREE_SERVICE"} or (order_amount > 0 and paid_amount >= order_amount):
        return "PAID", "已支付"
    return "UNPAID", "待支付"


def _student_order_service_status(order: COrder, status: str) -> str:
    """Return the service status text shown on the learner-side order page."""
    if status == "CLOSED":
        return order.order_effect_reason or order.cancel_reason or "订单已关闭"
    if status == "UNPAID":
        return "支付后生效"
    if order.order_effect_status == "VALID":
        return "服务进行中"
    return order.order_effect_reason or "服务状态待更新"


def _student_order_invoice_status(order: COrder, status: str) -> str:
    """Return a compact invoice status text for one student order."""
    if status != "PAID":
        return "支付后可申请"
    if order.invoice_status:
        invoice_status_map = {
            "NOT_INVOICED": "可申请开票",
            "PARTIAL_INVOICED": "部分已开票",
            "INVOICED": "已开票",
            "PENDING": "开票处理中",
            "APPROVING": "开票审批中",
            "REJECTED": "开票被驳回",
        }
        return invoice_status_map.get(str(order.invoice_status).upper(), order.invoice_status)
    return "可申请开票"


def _serialize_student_order(order: COrder, timeline: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Serialize one current-student order for the learner-side order center."""
    status, status_text = _student_order_status(order)
    if timeline is None:
        timeline = []
    timeline_titles = {str(item.get("title") or "") for item in timeline}
    if status == "PAID" and "支付成功" not in timeline_titles:
        timeline.insert(0, {"title": "支付成功", "time": order.paid_at or _iso(order.updated_at)})
    elif status == "CLOSED" and "订单已关闭" not in timeline_titles and "订单已取消" not in timeline_titles:
        timeline.insert(0, {"title": "订单已关闭", "time": _iso(order.canceled_at) or _iso(order.updated_at)})
    elif status == "UNPAID" and "待支付" not in timeline_titles:
        timeline.insert(0, {"title": "待支付", "time": _iso(order.created_at)})
    if not any(item.get("eventType") == "ORDER_CREATED" or item.get("title") == "订单创建" for item in timeline):
        timeline.append({"title": "订单创建", "time": _iso(order.created_at)})
    return {
        "id": order.id,
        "orderNo": order.order_no,
        "productName": order.product_name,
        "certificateName": order.certificate_name,
        "status": status,
        "statusText": status_text,
        "amount": float(order.amount or 0),
        "paidAmount": float(order.paid_amount or 0),
        "createdAt": _iso(order.created_at),
        "paidAt": order.paid_at,
        "paymentMethod": order.deal_pay_method or ("免费服务" if status == "PAID" and float(order.amount or 0) <= 0 else None),
        "serviceStatus": _student_order_service_status(order, status),
        "invoiceStatus": _student_order_invoice_status(order, status),
        "timeline": timeline,
    }


def get_student_order_overview(db: Session, student: Student) -> dict[str, Any]:
    """Return all non-deleted orders that belong to the current student."""
    rows = (
        db.query(COrder)
        .filter(COrder.student_id == student.id, COrder.is_deleted.is_(False))
        .order_by(COrder.created_at.desc().nullslast(), COrder.id.desc())
        .limit(100)
        .all()
    )
    items = [_serialize_student_order(item, list_c_order_events(db, item.id)) for item in rows]
    stats = {
        "total": len(items),
        "unpaid": sum(1 for item in items if item["status"] == "UNPAID"),
        "paid": sum(1 for item in items if item["status"] == "PAID"),
        "closed": sum(1 for item in items if item["status"] == "CLOSED"),
    }
    return {"items": items, "total": len(items), "stats": stats}


def _selected_order(db: Session, student: Student, order_id: int | None = None) -> COrder | None:
    """Return a readable order that belongs to the current student."""
    query = db.query(COrder).filter(COrder.student_id == student.id, *_student_portal_active_order_filters())
    if order_id is not None:
        order = query.filter(COrder.id == order_id).first()
        if order is None:
            raise AppError("STUDENT-PORTAL-ORDER-FORBIDDEN", "未找到当前学员的报名服务", 404)
        return order
    if student.latest_order_id:
        order = query.filter(COrder.id == student.latest_order_id).first()
        if order is not None:
            return order
    return (
        query
        .order_by(COrder.created_at.desc().nullslast(), COrder.id.desc())
        .first()
    )


def _enabled_skus(db: Session, product_id: int | None) -> list[CourseSku]:
    """Return enabled SKU rows for one product."""
    if product_id is None:
        return []
    rows = (
        db.query(CourseSku)
        .join(CourseProductSku, CourseProductSku.sku_id == CourseSku.id)
        .filter(
            CourseProductSku.product_id == product_id,
            CourseProductSku.status == "ACTIVE",
            CourseSku.is_deleted.is_(False),
            CourseSku.status.in_(sorted(ACTIVE_STATUSES)),
        )
        .order_by(CourseProductSku.sort.asc(), CourseProductSku.id.asc())
        .all()
    )
    return rows


def _resource_id_from_ref(ref: Any, resource_type: str) -> int | None:
    """Extract one resource id from a SKU resource reference."""
    if not isinstance(ref, dict):
        return None
    ref_type = str(ref.get("resourceType") or ref.get("resource_type") or ref.get("type") or "").strip()
    if ref_type and ref_type.upper() != resource_type:
        return None
    raw_id = ref.get("resourceId") or ref.get("resource_id") or ref.get("id")
    try:
        value = int(raw_id)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _resource_ids(skus: list[CourseSku], category: str, resource_type: str) -> list[int]:
    """Return ordered resource ids from enabled SKU resource refs."""
    seen: set[int] = set()
    ids: list[int] = []
    for sku in skus:
        if sku.category != category:
            continue
        refs = sku.resource_refs if isinstance(sku.resource_refs, list) else []
        for ref in refs:
            resource_id = _resource_id_from_ref(ref, resource_type)
            if resource_id is not None and resource_id not in seen:
                seen.add(resource_id)
                ids.append(resource_id)
    return ids


def _course_resource_ids(skus: list[CourseSku]) -> list[int]:
    """Return authorized online-course resource ids from SKU refs."""
    return _resource_ids(skus, ONLINE_COURSE_CATEGORY, ONLINE_COURSE_CATEGORY)


def _question_bank_resource_ids(skus: list[CourseSku]) -> list[int]:
    """Return authorized question-bank resource ids from SKU refs."""
    return _resource_ids(skus, QUESTION_BANK_CATEGORY, QUESTION_BANK_CATEGORY)


def _has_sku_category(skus: list[CourseSku], category: str) -> bool:
    """Return whether enabled SKUs contain one category."""
    return any(item.category == category for item in skus)


def _has_offline_booking_sku(skus: list[CourseSku]) -> bool:
    """Return whether enabled SKUs contain offline booking entitlement."""
    return any(is_offline_booking_sku(item) for item in skus)


def _course_lesson_count(db: Session, course_id: int) -> int:
    """Return active lesson count for one course."""
    return int(
        db.query(func.count(EducationCourseLesson.id))
        .filter(
            EducationCourseLesson.course_id == course_id,
            EducationCourseLesson.is_deleted.is_(False),
            EducationCourseLesson.status == "ACTIVE",
        )
        .scalar()
        or 0
    )


def _course_progress(db: Session, student_id: int, course_id: int) -> dict[str, Any]:
    """Return progress statistics for one student and course."""
    lesson_count = _course_lesson_count(db, course_id)
    records = (
        db.query(EducationCourseStudyRecord)
        .filter(
            EducationCourseStudyRecord.student_id == student_id,
            EducationCourseStudyRecord.course_id == course_id,
            EducationCourseStudyRecord.is_deleted.is_(False),
        )
        .all()
    )
    studied_lessons = len({item.lesson_id for item in records if item.progress_seconds > 0 or item.is_complete_watch})
    complete_lessons = len({item.lesson_id for item in records if item.is_complete_watch})
    study_seconds = sum(int(item.study_time_seconds or 0) for item in records)
    progress_percent = round((complete_lessons / lesson_count) * 100) if lesson_count else 0
    return {
        "totalLessons": lesson_count,
        "studiedLessons": studied_lessons,
        "completeLessons": complete_lessons,
        "studySeconds": study_seconds,
        "studyHours": round(study_seconds / 3600, 1),
        "progressPercent": progress_percent,
    }


def _serialize_course(db: Session, student_id: int, course: EducationCourse) -> dict[str, Any]:
    """Serialize one authorized course for the student portal."""
    progress = _course_progress(db, student_id, course.id)
    return {
        "id": course.id,
        "courseName": course.course_name,
        "categoryName": course.category_name,
        "courseType": course.course_type,
        "coverUrl": course.cover_url,
        "teacherName": course.teacher_name or "教务老师",
        "lessonCount": course.lesson_count or progress["totalLessons"],
        "studentCount": course.student_count,
        "intro": course.course_intro,
        "status": course.status,
        "progress": progress,
    }


def _serialize_lesson(db: Session, student_id: int, lesson: EducationCourseLesson) -> dict[str, Any]:
    """Serialize one course lesson with current student progress."""
    record = (
        db.query(EducationCourseStudyRecord)
        .filter(
            EducationCourseStudyRecord.student_id == student_id,
            EducationCourseStudyRecord.lesson_id == lesson.id,
            EducationCourseStudyRecord.is_deleted.is_(False),
        )
        .first()
    )
    return {
        "id": lesson.id,
        "courseId": lesson.course_id,
        "chapterId": lesson.chapter_id,
        "lessonTitle": lesson.lesson_title,
        "coverUrl": lesson.cover_url,
        "content": lesson.content,
        "durationSeconds": lesson.duration_seconds or (lesson.duration_minutes or 0) * 60,
        "durationMinutes": lesson.duration_minutes,
        "videoUrl": lesson.video_url,
        "videoInfo": lesson.video_info,
        "attachments": lesson.attachments,
        "isFree": lesson.is_free,
        "progressSeconds": record.progress_seconds if record else 0,
        "maxProgressSeconds": record.max_progress_seconds if record else 0,
        "studyTimeSeconds": record.study_time_seconds if record else 0,
        "isCompleteWatch": bool(record.is_complete_watch) if record else False,
        "lastStudiedAt": _iso(record.last_studied_at) if record else None,
    }


def get_student_course_overview(db: Session, student: Student, order_id: int | None = None) -> dict[str, Any]:
    """Return course overview for the current student's selected order."""
    order = _selected_order(db, student, order_id)
    skus = _enabled_skus(db, order.product_id if order else None)
    course_ids = _course_resource_ids(skus)
    courses = (
        db.query(EducationCourse)
        .filter(
            EducationCourse.id.in_(course_ids),
            EducationCourse.is_deleted.is_(False),
            EducationCourse.status.in_(sorted(ACTIVE_STATUSES)),
        )
        .order_by(EducationCourse.id.asc())
        .all()
        if course_ids
        else []
    )
    serialized_courses = [_serialize_course(db, student.id, item) for item in courses]
    current_course = serialized_courses[0] if serialized_courses else None
    total_lessons = sum(item["progress"]["totalLessons"] for item in serialized_courses)
    studied_lessons = sum(item["progress"]["studiedLessons"] for item in serialized_courses)
    study_seconds = sum(item["progress"]["studySeconds"] for item in serialized_courses)
    has_online_sku = any(item.category == ONLINE_COURSE_CATEGORY for item in skus)
    return {
        "student": serialize_student(student),
        "displayName": _student_display_name(student),
        "selectedArchive": _order_archive(order) if order else None,
        "rights": {
            "hasOnlineCourseSku": has_online_sku,
            "hasBoundCourseResources": bool(course_ids),
            "emptyReason": None if serialized_courses else ("当前服务暂未配置线上课程资源，请联系教务" if has_online_sku else "当前服务不包含线上课程"),
        },
        "courses": serialized_courses,
        "currentCourse": current_course,
        "currentLesson": _first_course_lesson(db, student.id, current_course["id"]) if current_course else None,
        "stats": {
            "totalCourses": len(serialized_courses),
            "totalLessons": total_lessons,
            "studiedLessons": studied_lessons,
            "studyHours": round(study_seconds / 3600, 1),
            "progressPercent": round((studied_lessons / total_lessons) * 100) if total_lessons else 0,
        },
    }


def _first_course_lesson(db: Session, student_id: int, course_id: int) -> dict[str, Any] | None:
    """Return the first active lesson for one course."""
    lesson = (
        db.query(EducationCourseLesson)
        .filter(
            EducationCourseLesson.course_id == course_id,
            EducationCourseLesson.is_deleted.is_(False),
            EducationCourseLesson.status == "ACTIVE",
        )
        .order_by(EducationCourseLesson.sort.asc(), EducationCourseLesson.id.asc())
        .first()
    )
    return _serialize_lesson(db, student_id, lesson) if lesson else None


def _assert_course_access(db: Session, student: Student, course_id: int, order_id: int | None = None) -> COrder:
    """Ensure the selected order grants access to one course."""
    order = _selected_order(db, student, order_id)
    if order is None:
        raise AppError("STUDENT-PORTAL-ORDER-NOT-FOUND", "未找到当前学员的报名服务", 404)
    course_ids = _course_resource_ids(_enabled_skus(db, order.product_id))
    if course_id not in course_ids:
        raise AppError("STUDENT-PORTAL-COURSE-FORBIDDEN", "当前服务未授权该课程", 403)
    return order


def get_student_course_detail(db: Session, student: Student, course_id: int, order_id: int | None = None) -> dict[str, Any]:
    """Return authorized course detail with chapters and lessons."""
    _assert_course_access(db, student, course_id, order_id)
    course = (
        db.query(EducationCourse)
        .filter(EducationCourse.id == course_id, EducationCourse.is_deleted.is_(False), EducationCourse.status.in_(sorted(ACTIVE_STATUSES)))
        .first()
    )
    if course is None:
        raise AppError("STUDENT-PORTAL-COURSE-NOT-FOUND", "课程不存在或已下架", 404)
    chapters = (
        db.query(EducationCourseChapter)
        .filter(
            EducationCourseChapter.course_id == course_id,
            EducationCourseChapter.is_deleted.is_(False),
            EducationCourseChapter.status == "ACTIVE",
        )
        .order_by(EducationCourseChapter.sort.asc(), EducationCourseChapter.id.asc())
        .all()
    )
    lessons = (
        db.query(EducationCourseLesson)
        .filter(
            EducationCourseLesson.course_id == course_id,
            EducationCourseLesson.is_deleted.is_(False),
            EducationCourseLesson.status == "ACTIVE",
        )
        .order_by(EducationCourseLesson.sort.asc(), EducationCourseLesson.id.asc())
        .all()
    )
    lessons_by_chapter: dict[int, list[EducationCourseLesson]] = {}
    for lesson in lessons:
        lessons_by_chapter.setdefault(lesson.chapter_id, []).append(lesson)
    return {
        "course": _serialize_course(db, student.id, course),
        "chapters": [
            {
                "chapterId": chapter.id,
                "chapterName": chapter.chapter_name,
                "description": chapter.description,
                "lessons": [_serialize_lesson(db, student.id, item) for item in lessons_by_chapter.get(chapter.id, [])],
            }
            for chapter in chapters
        ],
        "progress": _course_progress(db, student.id, course.id),
    }


def save_student_lesson_progress(
    db: Session,
    student: Student,
    lesson_id: int,
    payload: Any,
    order_id: int | None = None,
) -> dict[str, Any]:
    """Persist current student's learning progress for one authorized lesson."""
    lesson = (
        db.query(EducationCourseLesson)
        .filter(EducationCourseLesson.id == lesson_id, EducationCourseLesson.is_deleted.is_(False))
        .first()
    )
    if lesson is None:
        raise AppError("STUDENT-PORTAL-LESSON-NOT-FOUND", "课时不存在", 404)
    _assert_course_access(db, student, lesson.course_id, order_id)
    record = (
        db.query(EducationCourseStudyRecord)
        .filter(
            EducationCourseStudyRecord.student_id == student.id,
            EducationCourseStudyRecord.lesson_id == lesson.id,
            EducationCourseStudyRecord.is_deleted.is_(False),
        )
        .first()
    )
    now = datetime.now(UTC)
    if record is None:
        record = EducationCourseStudyRecord(
            student_id=student.id,
            course_id=lesson.course_id,
            chapter_id=lesson.chapter_id,
            lesson_id=lesson.id,
            source_type="STUDENT_PORTAL",
        )
    record.progress_seconds = max(0, int(payload.progress_seconds or 0))
    record.max_progress_seconds = max(int(record.max_progress_seconds or 0), int(payload.max_progress_seconds or 0), record.progress_seconds)
    record.study_time_seconds = max(0, int(record.study_time_seconds or 0) + int(payload.study_time_seconds or 0))
    record.is_complete_watch = bool(payload.is_complete_watch) or bool(record.is_complete_watch)
    record.last_studied_at = now
    record.updated_by = student.id
    db.add(record)
    db.commit()
    db.refresh(record)
    set_audit_target("education_course_study_record", record.id, lesson.lesson_title)
    set_audit_content(f"学员【{student.student_name}】保存课程学习进度")
    set_audit_diff(
        {
            "studentId": student.id,
            "courseId": lesson.course_id,
            "lessonId": lesson.id,
            "progressSeconds": record.progress_seconds,
            "maxProgressSeconds": record.max_progress_seconds,
            "studyTimeSeconds": record.study_time_seconds,
            "isCompleteWatch": record.is_complete_watch,
        }
    )
    return _serialize_lesson(db, student.id, lesson)


def get_student_quiz_home(db: Session, student: Student, order_id: int | None = None) -> dict[str, Any]:
    """Return quiz home data using the selected order's immutable entitlement snapshots."""
    order = _selected_order(db, student, order_id)
    entitlements = list_student_question_entitlements(db, student, order.id if order else None)
    bank_ids = list(dict.fromkeys(item.question_bank_id for item in entitlements))
    banks = (
        db.query(NewQuestionBank)
        .filter(NewQuestionBank.id.in_(bank_ids), NewQuestionBank.is_deleted.is_(False), NewQuestionBank.status == "ACTIVE")
        .order_by(NewQuestionBank.id.asc())
        .all()
        if bank_ids
        else []
    )
    bank = banks[0] if banks else None
    bank_chapters: list[dict[str, Any]] = []
    chapter_access: dict[tuple[int, int], set[str]] = {}
    for entitlement in entitlements:
        for chapter_id in entitlement.chapter_ids or []:
            chapter_access.setdefault((entitlement.question_bank_id, int(chapter_id)), set()).add(entitlement.question_scope_type)
    answered_counts: dict[int, int] = {}
    wrong_counts: dict[int, int] = {}
    if bank:
        chapter_rows = (
            db.query(NewQuestionBankChapter.bank_id, NewChapter)
            .join(NewChapter, NewQuestionBankChapter.chapter_id == NewChapter.id)
            .filter(
                NewQuestionBankChapter.bank_id == bank.id,
                NewChapter.is_deleted.is_(False),
                NewChapter.status == "ACTIVE",
            )
            .order_by(NewChapter.sort.asc(), NewChapter.id.asc())
            .all()
        )
        question_counts: dict[int, int] = {}
        for chapter_id, is_sprint, count in db.query(NewQuestion.chapter_id, NewQuestion.is_sprint, func.count(NewQuestion.id)).filter(
            NewQuestion.chapter_id.in_([chapter.id for _, chapter in chapter_rows]),
            NewQuestion.is_deleted.is_(False),
            NewQuestion.status == "ACTIVE",
        ).group_by(NewQuestion.chapter_id, NewQuestion.is_sprint).all():
            access_types = chapter_access.get((bank.id, int(chapter_id)), set())
            if "BOTH" in access_types or (bool(is_sprint) and "SPRINT" in access_types) or (not bool(is_sprint) and "NORMAL" in access_types):
                question_counts[int(chapter_id)] = question_counts.get(int(chapter_id), 0) + int(count or 0)
        answered_counts = {
            int(chapter_id): int(count or 0)
            for chapter_id, count in (
                db.query(PracticeAnswer.chapter_id, func.count(PracticeAnswer.id))
                .filter(
                    PracticeAnswer.student_id == student.id,
                    PracticeAnswer.is_deleted.is_(False),
                    PracticeAnswer.chapter_id.isnot(None),
                )
                .group_by(PracticeAnswer.chapter_id)
                .all()
            )
        }
        wrong_counts = {
            int(chapter_id): int(count or 0)
            for chapter_id, count in (
                db.query(StudentWrongQuestion.chapter_id, func.count(StudentWrongQuestion.id))
                .filter(
                    StudentWrongQuestion.student_id == student.id,
                    StudentWrongQuestion.is_deleted.is_(False),
                    StudentWrongQuestion.status == "ACTIVE",
                    StudentWrongQuestion.chapter_id.isnot(None),
                )
                .group_by(StudentWrongQuestion.chapter_id)
                .all()
            )
        }
        for _, chapter in chapter_rows:
            chapter_question_count = int(question_counts.get(chapter.id, 0))
            chapter_answered_count = int(answered_counts.get(chapter.id, 0))
            chapter_wrong_count = int(wrong_counts.get(chapter.id, 0))
            progress_percent = round((chapter_answered_count / chapter_question_count) * 100) if chapter_question_count else 0
            bank_chapters.append(
                {
                    "id": chapter.id,
                    "chapterName": chapter.chapter_name,
                    "questionCount": chapter_question_count,
                    "answeredCount": chapter_answered_count,
                    "wrongCount": chapter_wrong_count,
                    "progressPercent": progress_percent,
                    "summary": f"已刷 {chapter_answered_count} 题 · {chapter_wrong_count} 个错题" if chapter_question_count else "暂无题目",
                    "enabled": bool(chapter_question_count),
                    "accessStatus": "OPEN" if chapter_question_count else "LOCKED",
                }
            )
    question_count = (
        sum(item["questionCount"] for item in bank_chapters)
        if bank
        else 0
    )
    answered_count = int(db.query(func.count(PracticeAnswer.id)).filter(PracticeAnswer.student_id == student.id, PracticeAnswer.is_deleted.is_(False)).scalar() or 0)
    correct_count = int(
        db.query(func.count(PracticeAnswer.id))
        .filter(PracticeAnswer.student_id == student.id, PracticeAnswer.is_deleted.is_(False), PracticeAnswer.is_correct.is_(True))
        .scalar()
        or 0
    )
    wrong_todo_count = int(
        db.query(func.count(StudentWrongQuestion.id))
        .filter(
            StudentWrongQuestion.student_id == student.id,
            StudentWrongQuestion.is_deleted.is_(False),
            StudentWrongQuestion.status == "ACTIVE",
        )
        .scalar()
        or 0
    )
    accuracy = round((correct_count / answered_count) * 100) if answered_count else 0
    basic_enabled = any(item.question_scope_type in {"NORMAL", "BOTH"} for item in entitlements)
    sprint_enabled = any(item.question_scope_type in {"SPRINT", "BOTH"} for item in entitlements)
    return {
        "student": serialize_student(student),
        "displayName": _student_display_name(student),
        "selectedArchive": _order_archive(order) if order else None,
        "bank": {
            "id": bank.id,
            "bankName": bank.bank_name,
            "bankType": bank.bank_type,
            "questionCount": question_count,
        }
        if bank
        else None,
        "rights": {
            "hasQuizRight": bool(entitlements),
            "basicEnabled": basic_enabled,
            "sprintEnabled": sprint_enabled,
            "sprintOpenAt": None,
            "emptyReason": None if entitlements else "当前订单暂未生成题库权益，请联系教务",
        },
        "todayPractice": {
            "title": "今日练习建议",
            "summary": "章节练习闭环暂未开放，请先查看题库权益和错题统计",
            "enabled": False,
        },
        "entries": [
            {"code": "CHAPTER", "title": "章节练习", "desc": "按章节刷题", "enabled": bool(bank_chapters), "message": "章节练习暂未开放" if not bank_chapters else "请选择章节开始练习"},
            {"code": "WRONG", "title": "错题本", "desc": f"{wrong_todo_count} 道待重练", "enabled": False, "message": "错题本二阶段开放"},
            {"code": "FAVORITE", "title": "收藏题", "desc": "收藏表待补齐", "enabled": False, "message": "收藏题二阶段开放"},
        ],
        "stats": {
            "questionCount": question_count,
            "answeredCount": answered_count,
            "continuousDays": 0,
            "averageAccuracy": accuracy,
            "wrongTodoCount": wrong_todo_count,
            "favoriteCount": 0,
        },
        "chapters": bank_chapters,
    }


def get_student_service_overview(db: Session, student: Student) -> dict[str, Any]:
    """Return student services built from existing orders and product rights."""
    order_previews = _student_login_order_previews(db, student)
    order_ids = [int(item["id"]) for item in order_previews if item.get("id")]
    orders = (
        db.query(COrder)
        .filter(COrder.id.in_(order_ids), COrder.student_id == student.id, COrder.is_deleted.is_(False))
        .order_by(COrder.created_at.desc().nullslast(), COrder.id.desc())
        .all()
        if order_ids
        else []
    )
    services = [_serialize_service(db, student, order) for order in orders]
    return {
        "student": serialize_student(student),
        "displayName": _student_display_name(student),
        "services": services,
        "stats": {
            "total": len(services),
            "active": len([item for item in services if item["statusCode"] == "ACTIVE"]),
            "completed": len([item for item in services if item["statusCode"] == "COMPLETED"]),
            "inactive": len([item for item in services if item["statusCode"] in {"CANCELED", "EXPIRED"}]),
        },
    }


def _serialize_service(db: Session, student: Student, order: COrder) -> dict[str, Any]:
    """Serialize one order as a student-facing service."""
    skus = _enabled_skus(db, order.product_id)
    course_ids = _course_resource_ids(skus)
    bank_ids = _question_bank_resource_ids(skus)
    product = db.query(CourseProduct).filter(CourseProduct.id == order.product_id, CourseProduct.is_deleted.is_(False)).first() if order.product_id else None
    status_code, status_text = _service_status(order)
    material_status = _student_material_status(db, student, order.id)
    return {
        "id": order.id,
        "orderNo": order.order_no,
        "serviceName": order.product_name,
        "certificateName": order.certificate_name,
        "classTag": product.class_tag if product else None,
        "statusCode": status_code,
        "statusText": status_text,
        "createdAt": _iso(order.created_at),
        "expireAt": _iso(order.expire_at),
        "amount": _money(order.amount),
        "paidAmount": _money(order.paid_amount),
        "materialStatus": material_status,
        "rights": [
            {"code": "COURSE", "title": "线上课程", "enabled": bool(course_ids), "summary": f"{len(course_ids)} 门课程" if course_ids else "暂未配置课程"},
            {"code": "QUIZ", "title": "题库练习", "enabled": bool(bank_ids or order.certificate_id), "summary": "已匹配题库" if (bank_ids or order.certificate_id) else "暂未开通"},
            {"code": "BOOKING", "title": "自主约课", "enabled": _has_offline_booking_sku(skus), "summary": "可查看可约课节"},
            {"code": "INVOICE", "title": "发票自助", "enabled": True, "summary": "查看订单发票"},
        ],
        "actions": [
            {"code": "MATERIAL", "title": "资料填写", "enabled": True},
            {"code": "COURSE", "title": "去学习", "enabled": bool(course_ids)},
            {"code": "QUIZ", "title": "去题库", "enabled": bool(bank_ids or order.certificate_id)},
        ],
    }


def _service_status(order: COrder) -> tuple[str, str]:
    """Map order state to student-facing service state."""
    now = datetime.now(UTC)
    if order.order_effect_status != "VALID" or order.status in {"CANCELED", "CANCELLED", "REFUNDED"} or order.refund_status in {"REFUNDED", "REFUND_SUCCESS"}:
        return "CANCELED", "已取消"
    if order.expire_at and order.expire_at < now:
        return "EXPIRED", "已过期"
    if order.certificate_status in {"RECEIVED", "ISSUED"}:
        return "COMPLETED", "已完成"
    return "ACTIVE", "进行中"


def _order_archive(order: COrder | None) -> dict[str, Any] | None:
    """Serialize selected order as archive-like payload."""
    if order is None:
        return None
    return {
        "id": order.id,
        "orderNo": order.order_no,
        "productName": order.product_name,
        "certificateName": order.certificate_name,
        "expireAt": _iso(order.expire_at),
        "selectionTitle": order.certificate_name or order.product_name,
        "selectionSubtitle": _iso(order.expire_at) or _iso(order.created_at),
    }


def _assert_student_order(db: Session, student: Student, order_id: int) -> COrder:
    """Return one current-student order or raise."""
    order = _selected_order(db, student, order_id)
    if order is None:
        raise AppError("STUDENT-PORTAL-ORDER-NOT-FOUND", "未找到当前学员的报名服务", 404)
    return order


def _assert_order_active_for_service(order: COrder) -> None:
    """Ensure a service order can still perform student-side writes."""
    status_code, _status_text = _service_status(order)
    if status_code != "ACTIVE":
        raise AppError("STUDENT-PORTAL-SERVICE-INACTIVE", "当前服务已取消、过期或完成，不能继续操作", 400)


def _schedule_matches_order(order: COrder, schedule: EducationSchedule) -> bool:
    """Return whether one schedule can be shown for an order."""
    certificate = (order.certificate_name or "").strip()
    if not certificate:
        return True
    short_name = (schedule.certificate_short_name or "").strip()
    course_name = (schedule.course_name or "").strip()
    return certificate == short_name or certificate in course_name or short_name in certificate


def _booking_query_for_order(db: Session, student: Student, order: COrder):
    """Build a booking query scoped by student and current service certificate."""
    query = db.query(EducationBookingRecord).filter(
        EducationBookingRecord.student_id == student.id,
        EducationBookingRecord.is_deleted.is_(False),
    )
    if order.certificate_name:
        query = query.filter(
            or_(
                EducationBookingRecord.certificate_short_name == order.certificate_name,
                EducationBookingRecord.course_name.ilike(f"%{order.certificate_name}%"),
            )
    )
    return query


def _now_for_datetime(value: datetime) -> datetime:
    """Return a current timestamp comparable with the given datetime value."""
    return datetime.now(value.tzinfo) if value.tzinfo else datetime.now()


def _booking_cancel_tip(item: EducationBookingRecord, free_cancel_hours: int) -> dict[str, Any]:
    """Return student-facing cancel availability and consequence text."""
    if item.status not in {"PENDING", "CONFIRMED"}:
        return {"canCancel": False, "cancelWillRelease": False, "cancelTip": "当前预约状态不可取消"}
    deadline = item.cancel_deadline_at or (item.start_time - timedelta(hours=free_cancel_hours))
    now = _now_for_datetime(deadline)
    will_release = now <= deadline
    return {
        "canCancel": True,
        "cancelWillRelease": will_release,
        "cancelTip": f"当前距开课超过{free_cancel_hours}小时，取消后将释放{item.booking_cost_count or 1}次约课权益"
        if will_release
        else f"距开课不足{free_cancel_hours}小时，取消后将消耗{item.booking_cost_count or 1}次约课权益",
    }


def _with_booking_student_fields(item: dict[str, Any], record: EducationBookingRecord, free_cancel_hours: int) -> dict[str, Any]:
    """Merge student-facing booking fields into a serialized booking record."""
    status_text = {
        "PENDING": "待确认",
        "CONFIRMED": "已预约",
        "COMPLETED": "已完成",
        "CANCELLED": "已取消",
        "REJECTED": "已拒绝",
        "SCHEDULE_CANCELLED": "排课已取消",
    }.get(record.status, record.status)
    return {**item, "statusText": status_text, **_booking_cancel_tip(record, free_cancel_hours)}


def list_student_booking_schedules(
    db: Session,
    student: Student,
    order_id: int,
    page_size: int = 10,
    *,
    date_value: str | None = None,
    site_id: int | None = None,
    course_type: str | None = None,
) -> dict[str, Any]:
    """Return available booking schedules for the current student's service."""
    order = _assert_student_order(db, student, order_id)
    _assert_order_active_for_service(order)
    skus = _enabled_skus(db, order.product_id)
    has_booking_right = _has_offline_booking_sku(skus)
    entitlement = ensure_order_booking_entitlement(db, order, order.updated_by or order.created_by)
    free_cancel_hours = booking_free_cancel_before_hours(db)
    if not has_booking_right:
        rights = serialize_booking_entitlement(None)
        rights["freeCancelBeforeHours"] = free_cancel_hours
        rights["approvalMode"] = "MANUAL"
        return {"items": [], "total": 0, "rights": rights, "rightsSummary": rights, "filters": {"dates": [], "sites": [], "courseTypes": []}}
    now = datetime.now()
    query = db.query(EducationSchedule).filter(
        EducationSchedule.is_deleted.is_(False),
        EducationSchedule.status.in_(["PENDING", "CONFIRMED"]),
        EducationSchedule.start_time >= now,
    )
    booked_schedule_ids = [
        row[0]
        for row in _booking_query_for_order(db, student, order)
        .filter(EducationBookingRecord.status.in_(["PENDING", "CONFIRMED"]))
        .with_entities(EducationBookingRecord.schedule_id)
        .all()
    ]
    if booked_schedule_ids:
        query = query.filter(EducationSchedule.id.notin_(booked_schedule_ids))
    if date_value:
        try:
            selected_date = datetime.fromisoformat(date_value).date()
            query = query.filter(
                EducationSchedule.start_time >= datetime.combine(selected_date, time.min),
                EducationSchedule.start_time <= datetime.combine(selected_date, time.max),
            )
        except ValueError:
            pass
    if site_id is not None:
        query = query.filter(EducationSchedule.site_id == site_id)
    if course_type:
        query = query.filter(EducationSchedule.course_type == course_type)
    rows = query.order_by(EducationSchedule.start_time.asc(), EducationSchedule.id.asc()).limit(max(1, min(page_size, 50)) * 3).all()
    matched = [item for item in rows if _schedule_matches_order(order, item)][: max(1, min(page_size, 50))]
    rights = serialize_booking_entitlement(entitlement)
    rights["hasBookingRight"] = bool(has_booking_right and entitlement is not None)
    rights["freeCancelBeforeHours"] = free_cancel_hours
    rights["approvalMode"] = "MANUAL"
    if entitlement is None:
        rights["emptyReason"] = "当前服务暂无可用约课次数"
    site_options = []
    seen_sites: set[int] = set()
    course_type_options = []
    seen_types: set[str] = set()
    date_options = []
    seen_dates: set[str] = set()
    for row in rows:
        if row.site_id and row.site_id not in seen_sites:
            seen_sites.add(row.site_id)
            site_options.append({"label": row.site_name or f"校区{row.site_id}", "value": row.site_id})
        if row.course_type and row.course_type not in seen_types:
            seen_types.add(row.course_type)
            course_type_options.append({"label": row.course_type, "value": row.course_type})
        day = row.start_time.date().isoformat()
        if day not in seen_dates:
            seen_dates.add(day)
            date_options.append({"label": day, "value": day})
    return {
        "items": [
            {
                **serialize_schedule(item),
                "remainingCapacity": None if item.capacity is None else max(0, int(item.capacity or 0) - int(item.booked_count or 0)),
                "canBook": rights.get("isUnlimited") or int(rights.get("remainingCount") or 0) > 0,
                "bookBlockReason": None if (rights.get("isUnlimited") or int(rights.get("remainingCount") or 0) > 0) else "约课权益次数不足",
                "cancelDeadlineAt": _iso(item.start_time - timedelta(hours=free_cancel_hours)),
            }
            for item in matched
        ],
        "total": len(matched),
        "rights": rights,
        "rightsSummary": rights,
        "filters": {"dates": date_options, "sites": site_options, "courseTypes": course_type_options},
    }


def list_student_bookings(db: Session, student: Student, order_id: int) -> dict[str, Any]:
    """Return current student's booking records for one service."""
    order = _assert_student_order(db, student, order_id)
    free_cancel_hours = booking_free_cancel_before_hours(db)
    rows = _booking_query_for_order(db, student, order).order_by(EducationBookingRecord.start_time.desc(), EducationBookingRecord.id.desc()).limit(50).all()
    schedule_ids = [item.schedule_id for item in rows]
    schedule_map = {
        item.id: item
        for item in db.query(EducationSchedule).filter(EducationSchedule.id.in_(schedule_ids), EducationSchedule.is_deleted.is_(False)).all()
    } if schedule_ids else {}
    return {
        "items": [_with_booking_student_fields(serialize_booking_record(item, schedule_map.get(item.schedule_id)), item, free_cancel_hours) for item in rows],
        "total": len(rows),
    }


def create_student_booking(db: Session, student: Student, order_id: int, schedule_id: int, remark: str | None = None) -> dict[str, Any]:
    """Create a student-side booking for one service schedule."""
    order = _assert_student_order(db, student, order_id)
    _assert_order_active_for_service(order)
    skus = _enabled_skus(db, order.product_id)
    if not _has_offline_booking_sku(skus):
        raise AppError("STUDENT-PORTAL-BOOKING-RIGHT-MISSING", "当前服务暂未开通自主约课权益", 403)
    schedule = db.query(EducationSchedule).filter(EducationSchedule.id == schedule_id, EducationSchedule.is_deleted.is_(False)).first()
    if schedule is None:
        raise AppError("STUDENT-PORTAL-SCHEDULE-NOT-FOUND", "课节不存在", 404)
    if not _schedule_matches_order(order, schedule):
        raise AppError("STUDENT-PORTAL-SCHEDULE-FORBIDDEN", "该课节不属于当前服务可约范围", 403)
    result = create_booking_record(
        db,
        EducationBookingCreateRequest(studentId=student.id, scheduleId=schedule_id, remark=remark),
        student.id,
        order=order,
        operator_type="STUDENT",
    )
    set_audit_target("education_booking_record", result.get("id"), student.student_name)
    set_audit_content(f"学员【{student.student_name}】提交自主约课【{result.get('courseName')}】")
    set_audit_diff({"orderId": order.id, "scheduleId": schedule_id, "bookingId": result.get("id")})
    return result


def cancel_student_booking(db: Session, student: Student, order_id: int, booking_id: int, handle_remark: str | None = None) -> dict[str, Any]:
    """Cancel a current student's own booking."""
    order = _assert_student_order(db, student, order_id)
    _assert_order_active_for_service(order)
    booking = (
        db.query(EducationBookingRecord)
        .filter(EducationBookingRecord.id == booking_id, EducationBookingRecord.student_id == student.id, EducationBookingRecord.is_deleted.is_(False))
        .first()
    )
    if booking is None:
        raise AppError("STUDENT-PORTAL-BOOKING-NOT-FOUND", "预约记录不存在", 404)
    if order.certificate_name and not (
        booking.certificate_short_name == order.certificate_name or order.certificate_name in (booking.course_name or "")
    ):
        raise AppError("STUDENT-PORTAL-BOOKING-FORBIDDEN", "该预约不属于当前服务", 403)
    result = cancel_booking_record(
        db,
        booking_id,
        EducationBookingHandleRequest(handleRemark=handle_remark or "学员端自主取消"),
        student.id,
        operator_type="STUDENT",
    )
    set_audit_target("education_booking_record", booking_id, student.student_name)
    set_audit_content(f"学员【{student.student_name}】取消自主约课【{booking.course_name}】")
    set_audit_diff({"orderId": order.id, "bookingId": booking_id})
    return result


def _invoice_amounts(db: Session, order_id: int) -> dict[str, float]:
    """Return invoice amount summary for one order."""
    active_statuses = ["PENDING_ISSUE", "ISSUED", "PENDING_RED_FLUSH", "PARTIAL_RED_FLUSHED", "EXCEPTION"]
    issued = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApplicationItem.invoice_amount - FinanceInvoiceApplicationItem.red_flushed_amount), 0))
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.order_id == order_id,
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(active_statuses),
        )
        .scalar()
        or 0
    )
    approving = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApprovalRequest.requested_amount), 0))
        .filter(
            FinanceInvoiceApprovalRequest.order_id == order_id,
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.approval_status.in_(["PENDING_APPROVAL", "APPROVING", "APPROVED"]),
        )
        .scalar()
        or 0
    )
    return {"issued": float(issued), "approving": float(approving)}


def _serialize_student_invoice(row: FinanceInvoiceApplication, order: COrder | None = None) -> dict[str, Any]:
    """Serialize one invoice application for student portal display."""
    return {
        "id": row.id,
        "applicationNo": row.application_no,
        "sourceNo": row.source_no,
        "orderId": order.id if order else row.order_id,
        "orderNo": order.order_no if order else row.source_no,
        "productName": order.product_name if order else None,
        "certificateName": order.certificate_name if order else None,
        "invoiceTitle": row.invoice_title,
        "invoiceType": row.invoice_type,
        "invoiceAmount": float(row.invoice_amount or 0),
        "issuedAmount": float(row.issued_amount or 0),
        "status": row.status,
        "invoiceNo": row.invoice_no,
        "invoiceCode": row.invoice_code,
        "issuedAt": _iso(row.issued_at),
        "eInvoiceUrl": row.e_invoice_url,
        "invoiceFiles": row.invoice_files or [],
        "createdAt": _iso(row.created_at),
        "updatedAt": _iso(row.updated_at),
        "redFlushedAt": _iso(row.red_flushed_at),
        "redFlushReason": row.red_flush_reason,
    }


def _serialize_student_invoice_request(
    db: Session,
    row: FinanceInvoiceApprovalRequest,
    order: COrder | None = None,
) -> dict[str, Any]:
    """Serialize one invoice approval request for student portal display."""
    reject_reason = None
    if row.approval_status == "APPROVAL_REJECTED":
        source_snapshot = row.source_snapshot if isinstance(row.source_snapshot, dict) else {}
        reject_reason = source_snapshot.get("convertError")
        if not reject_reason and row.approval_instance_id:
            reject_reason = (
                db.query(ApprovalActionLog.comment)
                .filter(
                    ApprovalActionLog.instance_id == row.approval_instance_id,
                    ApprovalActionLog.action == "REJECT",
                    ApprovalActionLog.is_deleted.is_(False),
                )
                .order_by(ApprovalActionLog.id.desc())
                .first()
            )
            reject_reason = reject_reason[0] if reject_reason else None
    return {
        "id": row.id,
        "applicationNo": row.request_no,
        "orderId": order.id if order else row.order_id,
        "orderNo": order.order_no if order else row.source_no,
        "productName": order.product_name if order else None,
        "certificateName": order.certificate_name if order else None,
        "invoiceTitle": row.invoice_title,
        "invoiceType": row.invoice_type,
        "invoiceAmount": float(row.requested_amount or 0),
        "issuedAmount": 0,
        "status": row.approval_status,
        "invoiceNo": None,
        "invoiceCode": None,
        "issuedAt": None,
        "eInvoiceUrl": None,
        "invoiceFiles": [],
        "createdAt": _iso(row.created_at),
        "updatedAt": _iso(row.updated_at),
        "buyerEmail": row.buyer_email,
        "buyerMobile": row.buyer_mobile,
        "rejectReason": reject_reason,
        "redFlushedAt": None,
        "redFlushReason": None,
    }


def _student_invoice_fee_items(db: Session, order: COrder) -> list[dict[str, Any]]:
    """Return paid amount composition rows for one student invoice order."""
    fee_items = order_fee_item_map(db, [order.id]).get(order.id, [])
    if not fee_items:
        return [
            {
                "id": 0,
                "componentName": order.product_name or order.certificate_name or "报名服务",
                "componentType": "ORDER",
                "amount": float(_decimal_money(order.amount)),
                "paidAmount": float(_decimal_money(order.paid_amount)),
                "refundedAmount": float(_decimal_money(getattr(order, "refunded_amount", 0))),
            }
        ]
    return [
        {
            "id": item.get("id"),
            "componentName": item.get("componentName") or "费用项目",
            "componentType": item.get("componentType") or "",
            "amount": float(_decimal_money(item.get("amount"))),
            "paidAmount": float(_decimal_money(item.get("paidAmount"))),
            "refundedAmount": float(_decimal_money(item.get("refundedAmount"))),
        }
        for item in fee_items
    ]


def _student_invoice_order_summary(db: Session, order: COrder) -> dict[str, Any]:
    """Return student-facing invoice summary for one order."""
    amount_summary = _invoice_amounts(db, order.id)
    paid_amount_decimal = _decimal_money(order.paid_amount)
    invoice_base_amount = paid_amount_decimal
    issued_amount = min(_decimal_money(amount_summary["issued"]), invoice_base_amount)
    approving_amount = min(_decimal_money(amount_summary["approving"]), max(invoice_base_amount - issued_amount, Decimal("0.00")))
    available = max(invoice_base_amount - issued_amount - approving_amount, Decimal("0.00"))
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "productName": order.product_name,
        "certificateName": order.certificate_name,
        "paidAmount": float(paid_amount_decimal),
        "invoiceBaseAmount": float(invoice_base_amount),
        "issuedInvoiceAmount": float(issued_amount),
        "approvingInvoiceAmount": float(approving_amount),
        "availableInvoiceAmount": float(available),
        "feeItems": _student_invoice_fee_items(db, order),
        "canApply": available > 0,
        "applyMessage": "学员端开票申请需走财务审批，本阶段先开放查看与下载" if available > 0 else "当前订单暂无可开票金额",
    }


def _student_invoice_applicant(db: Session, order: COrder) -> UnifiedUser:
    """Return the backend user who should submit one student-side invoice approval."""
    user_id = order.owner_id or order.created_by
    if not user_id:
        raise AppError("STUDENT-INVOICE-APPLICANT-MISSING", "订单未配置负责人，暂不能提交开票申请", 400)
    user = db.query(UnifiedUser).filter(UnifiedUser.id == int(user_id), UnifiedUser.is_deleted.is_(False)).first()
    if user is None or user.status != "ACTIVE":
        raise AppError("STUDENT-INVOICE-APPLICANT-INACTIVE", "订单负责人账号不可用，暂不能提交开票申请", 400)
    return user


def submit_student_invoice_application(db: Session, student: Student, order_id: int, payload: StudentInvoiceApplyRequest) -> dict[str, Any]:
    """Submit one student-side invoice application through the unified finance approval flow."""
    order = _assert_student_order(db, student, order_id)
    summary = _student_invoice_order_summary(db, order)
    available = _decimal_money(summary["availableInvoiceAmount"])
    requested_amount = _decimal_money(payload.requested_amount)
    if available <= Decimal("0.00"):
        raise AppError("STUDENT-INVOICE-AMOUNT-EMPTY", "当前订单暂无可开票金额", 400)
    if requested_amount <= Decimal("0.00"):
        raise AppError("STUDENT-INVOICE-AMOUNT-INVALID", "本次申请金额必须大于0", 400)
    if requested_amount > available:
        raise AppError("STUDENT-INVOICE-AMOUNT-EXCEED", "申请金额不能超过剩余可开金额", 400)

    applicant = _student_invoice_applicant(db, order)
    candidates, _total = list_finance_invoice_order_candidates(db, applicant, order_ids=[order.id], page=1, page_size=10)
    if len(candidates) != 1:
        raise AppError("STUDENT-INVOICE-SOURCE-AMBIGUOUS", "该订单存在多笔收款来源，请联系班主任或财务协助开票", 400)
    candidate = candidates[0]
    candidate_available = _decimal_money(candidate.get("availableAmount"))
    if requested_amount > candidate_available:
        raise AppError("STUDENT-INVOICE-AMOUNT-EXCEED", "申请金额不能超过剩余可开金额", 400)

    student_remark = f"学员端提交：{student.student_name or order.customer_name}"
    if payload.invoice_content:
        student_remark += f"；开票内容：{payload.invoice_content}"
    if payload.remark:
        student_remark += f"；备注：{payload.remark}"
    request_payload = FinanceInvoiceOrderApprovalSubmitRequest.model_validate(
        {
            "applicationMode": "SINGLE",
            "invoiceTitle": payload.invoice_title,
            "titleType": payload.title_type,
            "taxNo": payload.tax_no,
            "personIdNo": payload.person_id_no,
            "invoiceType": "NORMAL",
            "buyerEmail": payload.buyer_email,
            "buyerMobile": payload.buyer_mobile or order.phone or student.phone,
            "advanceInvoice": False,
            "remark": student_remark,
            "items": [
                {
                    "orderId": order.id,
                    "fundLedgerId": candidate.get("fundLedgerId"),
                    "allocationId": candidate.get("allocationId"),
                    "requestedAmount": float(requested_amount),
                    "invoiceTitle": payload.invoice_title,
                    "titleType": payload.title_type,
                    "taxNo": payload.tax_no,
                    "personIdNo": payload.person_id_no,
                    "invoiceType": "NORMAL",
                    "buyerEmail": payload.buyer_email,
                    "buyerMobile": payload.buyer_mobile or order.phone or student.phone,
                    "remark": student_remark,
                }
            ],
        }
    )
    result = submit_finance_invoice_order_approval_request(db, request_payload, applicant)
    set_audit_target("finance_invoice_approval_request", result.get("id"), result.get("requestNo"))
    set_audit_content(f"学员【{student.student_name}】提交开票申请【{result.get('requestNo')}】，金额：¥{float(requested_amount):.2f}")
    set_audit_diff({"orderId": order.id, "requestNo": result.get("requestNo"), "requestedAmount": float(requested_amount)})
    return result


class _StudentInvoiceItemPayload:
    """Provide the fields needed by finance invoice snapshot helpers."""

    def __init__(self, order_id: int, payload: StudentInvoiceApplyRequest, amount: Decimal, buyer_mobile: str | None) -> None:
        self.order_id = order_id
        self.requested_amount = float(amount)
        self.invoice_title = payload.invoice_title
        self.title_type = payload.title_type
        self.tax_no = payload.tax_no
        self.person_id_no = payload.person_id_no
        self.invoice_type = "NORMAL"
        self.buyer_address = None
        self.buyer_phone = None
        self.buyer_bank_name = None
        self.buyer_bank_account = None
        self.buyer_email = payload.buyer_email
        self.buyer_mobile = buyer_mobile
        self.remark = payload.remark


def _student_invoice_remark(student: Student, order: COrder, payload: StudentInvoiceApplyRequest, prefix: str = "学员端提交") -> str:
    """Build the finance invoice remark shown in approval details."""
    student_remark = f"{prefix}：{student.student_name or order.customer_name}"
    if payload.invoice_content:
        student_remark += f"；开票内容：{payload.invoice_content}"
    if payload.remark:
        student_remark += f"；备注：{payload.remark}"
    return student_remark


def _assert_student_rejected_invoice_request(
    db: Session,
    student: Student,
    order: COrder,
    request_id: int,
) -> FinanceInvoiceApprovalRequest:
    """Return a rejected invoice approval request owned by the current student."""
    request = (
        db.query(FinanceInvoiceApprovalRequest)
        .filter(
            FinanceInvoiceApprovalRequest.id == request_id,
            FinanceInvoiceApprovalRequest.order_id == order.id,
            FinanceInvoiceApprovalRequest.student_id == student.id,
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
        )
        .first()
    )
    if request is None:
        raise AppError("STUDENT-INVOICE-REQUEST-NOT-FOUND", "开票申请不存在", 404)
    if request.approval_status != "APPROVAL_REJECTED":
        raise AppError("STUDENT-INVOICE-REQUEST-STATUS", "只有已驳回的开票申请可以重新申请", 400)
    if request.application_id is not None:
        raise AppError("STUDENT-INVOICE-REQUEST-CONVERTED", "该开票申请已生成正式开票单，不能重新申请", 400)
    return request


def resubmit_student_invoice_application(
    db: Session,
    student: Student,
    order_id: int,
    request_id: int,
    payload: StudentInvoiceApplyRequest,
) -> dict[str, Any]:
    """Update and resubmit a rejected student-side invoice request, keeping its request number."""
    order = _assert_student_order(db, student, order_id)
    request = _assert_student_rejected_invoice_request(db, student, order, request_id)
    requested_amount = _decimal_money(payload.requested_amount)
    if requested_amount <= Decimal("0.00"):
        raise AppError("STUDENT-INVOICE-AMOUNT-INVALID", "本次申请金额必须大于0", 400)

    applicant = _student_invoice_applicant(db, order)
    candidates, _total = list_finance_invoice_order_candidates(db, applicant, order_ids=[order.id], page=1, page_size=10)
    if len(candidates) != 1:
        raise AppError("STUDENT-INVOICE-SOURCE-AMBIGUOUS", "该订单存在多笔收款来源，请联系班主任或财务协助开票", 400)
    candidate = candidates[0]
    candidate_available = _decimal_money(candidate.get("availableAmount"))
    if requested_amount > candidate_available:
        raise AppError("STUDENT-INVOICE-AMOUNT-EXCEED", "申请金额不能超过剩余可开金额", 400)

    buyer_mobile = payload.buyer_mobile or order.phone or student.phone
    student_remark = _student_invoice_remark(student, order, payload, "学员端修改后重新提交")
    item_payload = _StudentInvoiceItemPayload(order.id, payload, requested_amount, buyer_mobile)
    items = (
        db.query(FinanceInvoiceApprovalRequestItem)
        .filter(
            FinanceInvoiceApprovalRequestItem.request_id == request.id,
            FinanceInvoiceApprovalRequestItem.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApprovalRequestItem.id.asc())
        .all()
    )
    if len(items) != 1:
        raise AppError("STUDENT-INVOICE-REQUEST-ITEM", "该开票申请来源异常，请联系班主任或财务协助处理", 400)
    item = items[0]

    request.invoice_title = payload.invoice_title
    request.title_type = payload.title_type
    request.tax_no = payload.tax_no
    request.person_id_no = payload.person_id_no
    request.invoice_type = "NORMAL"
    request.buyer_email = payload.buyer_email
    request.buyer_mobile = buyer_mobile
    request.received_amount = candidate["receivedAmount"]
    request.issued_amount = candidate["issuedAmount"]
    request.approving_amount = candidate["approvingAmount"]
    request.available_amount = candidate["availableAmount"]
    request.requested_amount = float(requested_amount)
    request.advance_invoice = False
    request.advance_amount = 0
    request.advance_reason = None
    request.approval_instance_id = None
    request.application_id = None
    request.applied_at = datetime.now(UTC)
    request.updated_by = applicant.id
    request.remark = student_remark
    source_snapshot = request.source_snapshot if isinstance(request.source_snapshot, dict) else {}
    source_snapshot.pop("convertError", None)
    request.source_snapshot = {
        **source_snapshot,
        "tax": {
            "invoiceTitle": payload.invoice_title,
            "titleType": payload.title_type,
            "taxNo": payload.tax_no,
            "personIdNo": payload.person_id_no,
            "invoiceType": "NORMAL",
            "buyerEmail": payload.buyer_email,
            "buyerMobile": buyer_mobile,
        },
        "resubmittedFromStudent": True,
    }

    item.item_type = "ORDER_LEDGER" if candidate.get("fundLedgerId") else "ORDER"
    item.source_table = "finance_fund_ledgers" if candidate.get("fundLedgerId") else "c_orders"
    item.source_id = candidate.get("fundLedgerId") or order.id
    item.source_no = candidate.get("ledgerNo") or order.order_no
    item.order_id = order.id
    item.order_no = order.order_no
    item.student_id = order.student_id
    item.student_name_snapshot = order.customer_name
    item.phone_snapshot = order.phone
    item.customer_id = order.customer_id
    item.customer_name_snapshot = order.customer_name
    item.product_id = order.product_id
    item.product_name_snapshot = order.product_name
    item.fund_ledger_id = candidate.get("fundLedgerId")
    item.ledger_no = candidate.get("ledgerNo")
    item.allocation_id = candidate.get("allocationId")
    item.received_amount = candidate["receivedAmount"]
    item.issued_amount = candidate["issuedAmount"]
    item.approving_amount = candidate["approvingAmount"]
    item.available_amount = candidate["availableAmount"]
    item.requested_amount = float(requested_amount)
    item.updated_by = applicant.id
    item.remark = student_remark
    item.source_snapshot = {
        **candidate,
        "invoiceInfo": _invoice_info_snapshot_from_order_item(item_payload, item_payload),
    }

    try:
        instance = _submit_invoice_approval(db, request, applicant, [item])
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(request)
    set_audit_target("finance_invoice_approval_request", request.id, request.request_no)
    set_audit_content(f"学员【{student.student_name}】修改后重新提交开票申请【{request.request_no}】，金额：¥{float(requested_amount):.2f}")
    set_audit_diff({"orderId": order.id, "requestId": request.id, "requestNo": request.request_no, "approvalInstanceId": instance.id, "requestedAmount": float(requested_amount)})
    return _serialize_student_invoice_request(db, request, order)


def _merge_invoice_summaries(summaries: list[dict[str, Any]], fallback: dict[str, Any]) -> dict[str, Any]:
    """Return aggregate invoice summary while preserving the legacy summary shape."""
    if not summaries:
        return fallback
    paid = sum(float(item.get("paidAmount") or 0) for item in summaries)
    invoice_base = sum(float(item.get("invoiceBaseAmount") or item.get("availableInvoiceAmount") or 0) for item in summaries)
    issued = sum(float(item.get("issuedInvoiceAmount") or 0) for item in summaries)
    approving = sum(float(item.get("approvingInvoiceAmount") or 0) for item in summaries)
    available = sum(float(item.get("availableInvoiceAmount") or 0) for item in summaries)
    return {
        "orderId": fallback.get("orderId"),
        "orderNo": fallback.get("orderNo"),
        "productName": fallback.get("productName"),
        "certificateName": fallback.get("certificateName"),
        "paidAmount": round(paid, 2),
        "invoiceBaseAmount": round(invoice_base, 2),
        "issuedInvoiceAmount": round(issued, 2),
        "approvingInvoiceAmount": round(approving, 2),
        "availableInvoiceAmount": round(available, 2),
        "feeItems": [],
        "canApply": available > 0,
        "applyMessage": "可按具体产品分别申请开票" if available > 0 else "当前学员暂无可开票金额",
    }


def get_student_invoice_overview(db: Session, student: Student, order_id: int | None = None) -> dict[str, Any]:
    """Return invoice summaries and records for the current student."""
    order_previews = _student_login_order_previews(db, student)
    order_ids = [int(item["id"]) for item in order_previews if item.get("id")]
    current_order = _assert_student_order(db, student, order_id) if order_id else None
    if current_order and current_order.id not in order_ids:
        order_ids.append(current_order.id)
    orders = (
        db.query(COrder)
        .filter(COrder.id.in_(order_ids), COrder.student_id == student.id, COrder.is_deleted.is_(False))
        .order_by(COrder.created_at.desc().nullslast(), COrder.id.desc())
        .all()
        if order_ids
        else ([current_order] if current_order else [])
    )
    order_map = {item.id: item for item in orders}
    summaries = [_student_invoice_order_summary(db, item) for item in orders]
    current_summary = (
        next((item for item in summaries if item["orderId"] == current_order.id), _student_invoice_order_summary(db, current_order))
        if current_order
        else (summaries[0] if summaries else {
            "orderId": 0,
            "orderNo": "",
            "productName": None,
            "certificateName": None,
            "paidAmount": 0,
            "invoiceBaseAmount": 0,
            "issuedInvoiceAmount": 0,
            "approvingInvoiceAmount": 0,
            "availableInvoiceAmount": 0,
            "feeItems": [],
            "canApply": False,
            "applyMessage": "当前学员暂无可开票金额",
        })
    )

    scoped_order_ids = list(order_map.keys())
    item_application_ids = [
        int(row[0])
        for row in db.query(FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.order_id.in_(scoped_order_ids),
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
        )
        .all()
    ]
    item_order_rows = (
        db.query(FinanceInvoiceApplicationItem.application_id, FinanceInvoiceApplicationItem.order_id)
        .filter(
            FinanceInvoiceApplicationItem.order_id.in_(scoped_order_ids),
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApplicationItem.id.asc())
        .all()
    )
    application_order_map = {int(application_id): int(item_order_id) for application_id, item_order_id in item_order_rows if item_order_id}
    rows = (
        db.query(FinanceInvoiceApplication)
        .filter(
            FinanceInvoiceApplication.is_deleted.is_(False),
            or_(
                FinanceInvoiceApplication.id.in_(item_application_ids) if item_application_ids else False,
                FinanceInvoiceApplication.order_id.in_(scoped_order_ids),
                (FinanceInvoiceApplication.source_table == "c_orders") & (FinanceInvoiceApplication.source_id.in_(scoped_order_ids)),
            ),
        )
        .order_by(FinanceInvoiceApplication.created_at.desc().nullslast(), FinanceInvoiceApplication.id.desc())
        .limit(50)
        .all()
    )
    request_rows = (
        db.query(FinanceInvoiceApprovalRequest)
        .filter(
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.order_id.in_(scoped_order_ids),
            FinanceInvoiceApprovalRequest.application_id.is_(None),
            FinanceInvoiceApprovalRequest.approval_status.in_(["PENDING_APPROVAL", "APPROVING", "APPROVED", "APPROVAL_REJECTED"]),
        )
        .order_by(FinanceInvoiceApprovalRequest.created_at.desc().nullslast(), FinanceInvoiceApprovalRequest.id.desc())
        .limit(50)
        .all()
    )
    return {
        "summary": _merge_invoice_summaries(summaries, current_summary),
        "summaries": summaries,
        "items": [
            _serialize_student_invoice(
                item,
                order_map.get(item.order_id or 0) or order_map.get(application_order_map.get(item.id, 0)) or order_map.get(item.source_id or 0),
            )
            for item in rows
        ] + [
            _serialize_student_invoice_request(
                db,
                item,
                order_map.get(item.order_id or 0) or order_map.get(item.source_id or 0),
            )
            for item in request_rows
        ],
        "total": len(rows) + len(request_rows),
    }
