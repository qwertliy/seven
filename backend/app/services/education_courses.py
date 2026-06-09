from decimal import Decimal

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.certificate import Certificate
from app.models.product import (
    EducationCourse,
    EducationCourseCategory,
    EducationCourseChapter,
    EducationCourseChapterBinding,
    EducationCourseLesson,
)
from app.models.question_bank import QuestionBank, QuestionBankChapter, QuestionBankSubject
from app.schemas.education_course import (
    CourseChapterBindingSaveRequest,
    EducationCourseCategoryCreateRequest,
    EducationCourseCategoryUpdateRequest,
    EducationCourseChapterSaveRequest,
    EducationCourseCreateRequest,
    EducationCourseLessonSaveRequest,
    EducationCourseUpdateRequest,
)
from app.services.code_generation import (
    education_course_category_code,
    education_course_code,
    ensure_unique_code,
    pending_code,
)
from app.services.question_banks import _chapter_snapshot, _subject_snapshot
from app.services.product_skus import money_to_str, normalize_text


COURSE_TYPES = {"RECORDED", "LIVE", "OFFLINE"}
COURSE_STATUSES = {"DRAFT", "ON_SHELF", "OFF_SHELF"}
COURSE_TYPE_LABELS = {"RECORDED": "录播", "LIVE": "直播", "OFFLINE": "线下"}
COURSE_STATUS_LABELS = {"DRAFT": "草稿", "ON_SHELF": "已上架", "OFF_SHELF": "已下架"}
CATEGORY_STATUSES = {"ACTIVE", "DISABLED"}
CATEGORY_STATUS_LABELS = {"ACTIVE": "启用", "DISABLED": "禁用"}
CATEGORY_ICONS = {"fire", "shield", "building", "badge"}
COURSE_CHAPTER_STATUSES = {"ACTIVE", "DISABLED"}


def validate_course_payload(payload: EducationCourseCreateRequest | EducationCourseUpdateRequest) -> None:
    """Validate course enum and numeric fields."""
    if payload.course_type not in COURSE_TYPES:
        raise AppError("EDUCATION-COURSE-TYPE-001", "课程类型不正确", 400)
    if payload.status not in COURSE_STATUSES:
        raise AppError("EDUCATION-COURSE-STATUS-001", "课程状态不正确", 400)
    if payload.price is not None and Decimal(str(payload.price)) < 0:
        raise AppError("EDUCATION-COURSE-PRICE-001", "课程价格不能小于0", 400)


def get_active_category_or_404(db: Session, category_id: int) -> EducationCourseCategory:
    """Fetch one active non-deleted course category or raise a 404 error."""
    item = get_category_or_404(db, category_id)
    if item.status != "ACTIVE":
        raise AppError("EDUCATION-COURSE-CATEGORY-DISABLED", "课程分类已停用，不能绑定课程", 400)
    return item


def get_active_certificate_or_404(db: Session, certificate_id: int) -> Certificate:
    """Fetch one active non-deleted certificate or raise a 404 error."""
    item = (
        db.query(Certificate)
        .filter(Certificate.id == certificate_id, Certificate.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDUCATION-COURSE-CERTIFICATE-NOT-FOUND", "证书不存在", 404)
    if item.status != "ACTIVE":
        raise AppError("EDUCATION-COURSE-CERTIFICATE-DISABLED", "证书已停用，不能绑定课程", 400)
    return item


def validate_category_payload(
    db: Session,
    payload: EducationCourseCategoryCreateRequest | EducationCourseCategoryUpdateRequest,
    category_id: int | None = None,
) -> None:
    """Validate course category payload and parent relation."""
    if payload.status not in CATEGORY_STATUSES:
        raise AppError("EDUCATION-COURSE-CATEGORY-STATUS-001", "分类状态不正确", 400)
    if payload.icon_key not in CATEGORY_ICONS:
        raise AppError("EDUCATION-COURSE-CATEGORY-ICON-001", "分类图标不正确", 400)
    if payload.parent_id is None:
        return
    if category_id is not None and payload.parent_id == category_id:
        raise AppError("EDUCATION-COURSE-CATEGORY-PARENT-SELF", "上级分类不能选择自身", 400)
    parent = get_category_or_404(db, payload.parent_id)
    if parent.parent_id is not None:
        raise AppError("EDUCATION-COURSE-CATEGORY-LEVEL", "课程分类最多支持两级", 400)


def _display_value(value: object | None, labels: dict[str, str] | None = None) -> str:
    """Convert an audit value into readable Chinese text."""
    if value is None or value == "":
        return "空"
    if isinstance(value, bool):
        return "是" if value else "否"
    text = str(value)
    return labels.get(text, text) if labels else text


def _course_snapshot(item: EducationCourse) -> dict[str, object | None]:
    """Return auditable course fields."""
    return {
        "course_code": item.course_code,
        "course_name": item.course_name,
        "category_name": item.category_name,
        "certificate_id": item.certificate_id,
        "certificate_name": _course_certificate_name(item),
        "course_type": item.course_type,
        "price": money_to_str(item.price),
        "course_intro": item.course_intro,
        "validity_days": item.validity_days,
        "teacher_id": item.teacher_id,
        "teacher_name": item.teacher_name,
        "status": item.status,
        "is_trial": item.is_trial,
        "remark": item.remark,
    }


def _category_snapshot(item: EducationCourseCategory) -> dict[str, object | None]:
    """Return auditable course category fields."""
    return {
        "category_code": item.category_code,
        "category_name": item.category_name,
        "parent_id": item.parent_id,
        "icon_key": item.icon_key,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
    }


def _course_change_diff(before: dict[str, object | None], after: dict[str, object | None]) -> list[dict[str, str]]:
    """Build changed course fields for operation audit."""
    field_labels: list[tuple[str, str, dict[str, str] | None]] = [
        ("course_intro", "课程简介", None),
        ("validity_days", "有效期天数", None),
        ("course_name", "课程名称", None),
        ("category_name", "课程分类", None),
        ("certificate_name", "证书", None),
        ("course_type", "课程类型", COURSE_TYPE_LABELS),
        ("price", "价格", None),
        ("teacher_name", "讲师", None),
        ("status", "状态", COURSE_STATUS_LABELS),
        ("is_trial", "是否引流课", None),
        ("remark", "备注", None),
    ]
    changes: list[dict[str, str]] = []
    for field_name, label, labels in field_labels:
        old_value = before.get(field_name)
        new_value = after.get(field_name)
        if old_value != new_value:
            changes.append(
                {
                    "field": field_name,
                    "fieldName": label,
                    "oldValue": _display_value(old_value, labels),
                    "newValue": _display_value(new_value, labels),
                }
            )
    return changes


def _category_change_diff(before: dict[str, object | None], after: dict[str, object | None]) -> list[dict[str, str]]:
    """Build changed category fields for operation audit."""
    field_labels: list[tuple[str, str, dict[str, str] | None]] = [
        ("category_name", "分类名称", None),
        ("parent_id", "上级分类", None),
        ("icon_key", "分类图标", None),
        ("sort", "排序", None),
        ("status", "状态", CATEGORY_STATUS_LABELS),
        ("remark", "备注", None),
    ]
    changes: list[dict[str, str]] = []
    for field_name, label, labels in field_labels:
        old_value = before.get(field_name)
        new_value = after.get(field_name)
        if old_value != new_value:
            changes.append(
                {
                    "field": field_name,
                    "fieldName": label,
                    "oldValue": _display_value(old_value, labels),
                    "newValue": _display_value(new_value, labels),
                }
            )
    return changes


def _audit_course(item: EducationCourse, content: str, diff_data: list[dict[str, str]] | None = None) -> None:
    """Set operation audit metadata for one course."""
    set_audit_target("education_course", item.id, item.course_name)
    set_audit_content(content)
    if diff_data is not None:
        set_audit_diff(diff_data)


def _audit_category(item: EducationCourseCategory, content: str, diff_data: list[dict[str, str]] | None = None) -> None:
    """Set operation audit metadata for one course category."""
    set_audit_target("education_course_category", item.id, item.category_name)
    set_audit_content(content)
    if diff_data is not None:
        set_audit_diff(diff_data)


def _set_course_code(db: Session, item: EducationCourse) -> None:
    """Assign a readable system-generated course code."""
    item.course_code = ensure_unique_code(db, EducationCourse, "course_code", education_course_code(item.id), item.id)


def _set_category_code(db: Session, item: EducationCourseCategory) -> None:
    """Assign a readable system-generated category code."""
    item.category_code = ensure_unique_code(db, EducationCourseCategory, "category_code", education_course_category_code(item.id), item.id)


def _course_system_bank_code(certificate_id: int) -> str:
    """Build a stable system-generated question bank code for one certificate."""
    return f"KCTX{certificate_id:06d}"


def _course_system_course_count_map(db: Session, names: set[str]) -> dict[str, int]:
    """Count courses by category name for subject and chapter display."""
    if not names:
        return {}
    rows = (
        db.query(EducationCourse.category_name, func.count(EducationCourse.id))
        .filter(
            EducationCourse.is_deleted.is_(False),
            EducationCourse.category_name.in_(names),
        )
        .group_by(EducationCourse.category_name)
        .all()
    )
    return {str(name): int(count or 0) for name, count in rows if name}


def _course_chapter_binding_count_map(db: Session, chapter_ids: list[int]) -> dict[int, int]:
    """Return active binding counts keyed by chapter id."""
    if not chapter_ids:
        return {}
    rows = (
        db.query(EducationCourseChapterBinding.chapter_id, func.count(EducationCourseChapterBinding.id))
        .filter(
            EducationCourseChapterBinding.chapter_id.in_(chapter_ids),
            EducationCourseChapterBinding.is_deleted.is_(False),
            EducationCourseChapterBinding.status == "ACTIVE",
        )
        .group_by(EducationCourseChapterBinding.chapter_id)
        .all()
    )
    return {int(chapter_id): int(count or 0) for chapter_id, count in rows}


def ensure_course_system_bank(
    db: Session,
    certificate_id: int,
    operator_id: int | None = None,
) -> QuestionBank:
    """Ensure one system question bank exists for course-system subjects."""
    certificate = (
        db.query(Certificate)
        .filter(Certificate.id == certificate_id, Certificate.is_deleted.is_(False))
        .first()
    )
    if certificate is None:
        raise AppError("COURSE-SYSTEM-CERTIFICATE-NOT-FOUND", "证书不存在", 404)

    bank = (
        db.query(QuestionBank)
        .filter(
            QuestionBank.certificate_id == certificate_id,
            QuestionBank.bank_code == _course_system_bank_code(certificate_id),
            QuestionBank.is_deleted.is_(False),
        )
        .first()
    )
    if bank is not None:
        return bank

    bank = QuestionBank(
        bank_code=_course_system_bank_code(certificate_id),
        bank_name=f"{certificate.certificate_name}课程体系",
        bank_type="BASIC",
        certificate_id=certificate.id,
        work_type_id=certificate.work_type_id,
        work_level_id=certificate.work_level_id,
        work_direction_id=certificate.work_direction_id,
        status="ACTIVE",
        created_by=operator_id,
        updated_by=operator_id,
        remark="课程体系管理自动创建",
    )
    db.add(bank)
    db.commit()
    db.refresh(bank)
    set_audit_target("education_course_system", bank.id, bank.bank_name)
    set_audit_content(f"初始化课程体系题库【{bank.bank_name}】")
    set_audit_diff({"certificateId": certificate_id, "bankCode": bank.bank_code})
    return bank


def list_course_system_tree(db: Session) -> dict:
    """Return certificate-centered subject and chapter tree data."""
    certificates = (
        db.query(Certificate)
        .filter(Certificate.is_deleted.is_(False), Certificate.status == "ACTIVE")
        .order_by(Certificate.created_at.desc(), Certificate.id.desc())
        .all()
    )
    certificate_ids = [item.id for item in certificates]
    banks = (
        db.query(QuestionBank)
        .filter(
            QuestionBank.certificate_id.in_(certificate_ids),
            QuestionBank.is_deleted.is_(False),
        )
        .order_by(QuestionBank.created_at.desc(), QuestionBank.id.desc())
        .all()
        if certificate_ids
        else []
    )
    bank_ids = [item.id for item in banks]
    subjects = (
        db.query(QuestionBankSubject)
        .filter(
            QuestionBankSubject.bank_id.in_(bank_ids),
            QuestionBankSubject.is_deleted.is_(False),
        )
        .order_by(QuestionBankSubject.sort.asc(), QuestionBankSubject.id.asc())
        .all()
        if bank_ids
        else []
    )
    subject_ids = [item.id for item in subjects]
    chapters = (
        db.query(QuestionBankChapter)
        .filter(
            QuestionBankChapter.subject_id.in_(subject_ids),
            QuestionBankChapter.is_deleted.is_(False),
        )
        .order_by(QuestionBankChapter.sort.asc(), QuestionBankChapter.id.asc())
        .all()
        if subject_ids
        else []
    )

    binding_counts = _course_chapter_binding_count_map(db, [item.id for item in chapters])
    chapters_by_subject: dict[int, list[dict]] = {}
    for chapter in chapters:
        chapters_by_subject.setdefault(chapter.subject_id, []).append(
            {**_chapter_snapshot(chapter), "courseCount": binding_counts.get(chapter.id, 0)}
        )

    subjects_by_bank: dict[int, list[dict]] = {}
    for subject in subjects:
        chapter_items = chapters_by_subject.get(subject.id, [])
        subjects_by_bank.setdefault(subject.bank_id, []).append(
            {
                **_subject_snapshot(subject),
                "courseCount": sum(chapter["courseCount"] for chapter in chapter_items),
                "chapterCount": len(chapter_items),
                "chapters": chapter_items,
            }
        )

    banks_by_certificate: dict[int, QuestionBank] = {}
    for bank in banks:
        if bank.certificate_id is not None and bank.certificate_id not in banks_by_certificate:
            banks_by_certificate[bank.certificate_id] = bank

    items: list[dict] = []
    for certificate in certificates:
        bank = banks_by_certificate.get(certificate.id)
        subject_items = subjects_by_bank.get(bank.id, []) if bank else []
        chapter_count = sum(len(subject["chapters"]) for subject in subject_items)
        course_count = sum(subject["courseCount"] for subject in subject_items)
        items.append(
            {
                "id": certificate.id,
                "certificateName": certificate.certificate_name,
                "certificateCode": certificate.certificate_code,
                "certificateShortName": certificate.certificate_short_name,
                "bankId": bank.id if bank else None,
                "subjectCount": len(subject_items),
                "chapterCount": chapter_count,
                "courseCount": course_count,
                "subjects": subject_items,
            }
        )
    return {"items": items}


def list_chapter_bound_courses(db: Session, chapter_id: int) -> dict:
    """Return courses bound to one course-system chapter."""
    chapter = (
        db.query(QuestionBankChapter)
        .filter(QuestionBankChapter.id == chapter_id, QuestionBankChapter.is_deleted.is_(False))
        .first()
    )
    if chapter is None:
        raise AppError("COURSE-SYSTEM-CHAPTER-NOT-FOUND", "章节不存在", 404)
    rows = (
        db.query(EducationCourse, EducationCourseChapterBinding)
        .join(EducationCourseChapterBinding, EducationCourseChapterBinding.course_id == EducationCourse.id)
        .filter(
            EducationCourseChapterBinding.chapter_id == chapter_id,
            EducationCourseChapterBinding.is_deleted.is_(False),
            EducationCourse.is_deleted.is_(False),
        )
        .order_by(EducationCourseChapterBinding.sort.asc(), EducationCourse.created_at.desc(), EducationCourse.id.desc())
        .all()
    )
    return {
        "chapterId": chapter_id,
        "courseIds": [course.id for course, _binding in rows],
        "items": [serialize_course(course) for course, _binding in rows],
    }


def replace_chapter_bound_courses(
    db: Session,
    chapter_id: int,
    payload: CourseChapterBindingSaveRequest,
    operator_id: int | None = None,
) -> dict:
    """Replace active course bindings for one course-system chapter."""
    chapter = (
        db.query(QuestionBankChapter)
        .filter(QuestionBankChapter.id == chapter_id, QuestionBankChapter.is_deleted.is_(False))
        .first()
    )
    if chapter is None:
        raise AppError("COURSE-SYSTEM-CHAPTER-NOT-FOUND", "章节不存在", 404)

    course_ids = list(dict.fromkeys(payload.course_ids))
    courses = (
        db.query(EducationCourse)
        .filter(EducationCourse.id.in_(course_ids), EducationCourse.is_deleted.is_(False))
        .all()
        if course_ids
        else []
    )
    found_ids = {item.id for item in courses}
    missing_ids = [item_id for item_id in course_ids if item_id not in found_ids]
    if missing_ids:
        raise AppError("COURSE-SYSTEM-COURSE-NOT-FOUND", f"课程不存在：{missing_ids[0]}", 404)
    inactive_courses = [item for item in courses if item.status != "ON_SHELF"]
    if inactive_courses:
        raise AppError(
            "COURSE-SYSTEM-COURSE-NOT-ON-SHELF",
            f"只能绑定已上架课程：{inactive_courses[0].course_name}",
            400,
        )

    existing = (
        db.query(EducationCourseChapterBinding)
        .filter(EducationCourseChapterBinding.chapter_id == chapter_id)
        .all()
    )
    existing_by_course_id = {item.course_id: item for item in existing}
    before_ids = [item.course_id for item in existing if item.status == "ACTIVE" and not item.is_deleted]

    for binding in existing:
        if binding.course_id not in found_ids:
            binding.is_deleted = True
            binding.status = "DISABLED"
            binding.updated_by = operator_id

    for index, course_id in enumerate(course_ids):
        binding = existing_by_course_id.get(course_id)
        if binding is None:
            binding = EducationCourseChapterBinding(
                course_id=course_id,
                subject_id=chapter.subject_id,
                chapter_id=chapter.id,
                sort=index,
                status="ACTIVE",
                created_by=operator_id,
                updated_by=operator_id,
            )
            db.add(binding)
        else:
            binding.subject_id = chapter.subject_id
            binding.sort = index
            binding.status = "ACTIVE"
            binding.is_deleted = False
            binding.updated_by = operator_id

    set_audit_target("education_course_chapter_binding", chapter.id, chapter.chapter_name)
    set_audit_content(f"维护章节【{chapter.chapter_name}】关联课程，共{len(course_ids)}门")
    set_audit_diff({"beforeCourseIds": before_ids, "afterCourseIds": course_ids})
    db.commit()
    return list_chapter_bound_courses(db, chapter_id)


def _course_category_name(item: EducationCourse) -> str:
    """Return the current category name for one course."""
    category = getattr(item, "category", None)
    if category is not None and not category.is_deleted:
        return category.category_name
    return item.category_name


def _course_certificate_name(item: EducationCourse) -> str | None:
    """Return the current certificate name for one course."""
    certificate = getattr(item, "certificate", None)
    if certificate is not None and not certificate.is_deleted:
        return certificate.certificate_name
    return None


def serialize_course(item: EducationCourse) -> dict:
    """Serialize one course list item."""
    return {
        "id": item.id,
        "courseCode": item.course_code,
        "courseName": item.course_name,
        "categoryId": item.category_id,
        "categoryName": _course_category_name(item),
        "certificateId": item.certificate_id,
        "certificateName": _course_certificate_name(item),
        "courseType": item.course_type,
        "price": money_to_str(item.price),
        "courseIntro": item.course_intro,
        "validityDays": item.validity_days,
        "legacyProductCourseId": item.legacy_product_course_id,
        "legacyWordClassId": item.legacy_word_class_id,
        "legacyCardLevelClassId": item.legacy_card_level_class_id,
        "legacyWordDirectionClassId": item.legacy_word_direction_class_id,
        "legacyCourseKind": item.legacy_course_kind,
        "coverUrl": item.cover_url,
        "sourceType": item.source_type,
        "lessonCount": item.lesson_count,
        "studentCount": item.student_count,
        "teacherId": item.teacher_id,
        "teacherName": item.teacher_name,
        "status": item.status,
        "isTrial": item.is_trial,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _lesson_snapshot(item: EducationCourseLesson) -> dict:
    """Return one standalone course lesson for API responses."""
    return {
        "id": item.id,
        "courseId": item.course_id,
        "chapterId": item.chapter_id,
        "lessonTitle": item.lesson_title,
        "legacyVideoArticleId": item.legacy_video_article_id,
        "coverUrl": item.cover_url,
        "content": item.content,
        "durationSeconds": item.duration_seconds,
        "videoInfo": item.video_info,
        "attachments": item.attachments,
        "readNumber": item.read_number,
        "playNumber": item.play_number,
        "legacyWatchCount": item.legacy_watch_count,
        "sourceType": item.source_type,
        "durationMinutes": item.duration_minutes,
        "sort": item.sort,
        "status": item.status,
        "isFree": item.is_free,
        "videoUrl": item.video_url,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _course_chapter_snapshot(item: EducationCourseChapter, lessons: list[EducationCourseLesson] | None = None) -> dict:
    """Return one standalone course chapter for API responses."""
    lesson_rows = lessons or []
    lesson_items = [_lesson_snapshot(lesson) for lesson in lesson_rows]
    return {
        "id": item.id,
        "courseId": item.course_id,
        "chapterName": item.chapter_name,
        "legacyVideoChapterId": item.legacy_video_chapter_id,
        "description": item.description,
        "sourceType": item.source_type,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
        "lessonCount": len(lesson_items),
        "durationMinutes": sum(lesson.duration_minutes for lesson in lesson_rows),
        "lessons": lesson_items,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def list_course_chapters(db: Session, course_id: int) -> list[dict]:
    """Return standalone chapters and lessons for one course."""
    get_course_or_404(db, course_id)
    chapters = (
        db.query(EducationCourseChapter)
        .filter(EducationCourseChapter.course_id == course_id, EducationCourseChapter.is_deleted.is_(False))
        .order_by(EducationCourseChapter.sort.asc(), EducationCourseChapter.id.asc())
        .all()
    )
    lessons = (
        db.query(EducationCourseLesson)
        .filter(EducationCourseLesson.course_id == course_id, EducationCourseLesson.is_deleted.is_(False))
        .order_by(EducationCourseLesson.sort.asc(), EducationCourseLesson.id.asc())
        .all()
    )
    lessons_by_chapter: dict[int, list[EducationCourseLesson]] = {}
    for lesson in lessons:
        lessons_by_chapter.setdefault(lesson.chapter_id, []).append(lesson)
    return [_course_chapter_snapshot(chapter, lessons_by_chapter.get(chapter.id, [])) for chapter in chapters]


def get_course_chapter_or_404(db: Session, course_id: int, chapter_id: int) -> EducationCourseChapter:
    """Fetch one standalone course chapter or raise a 404 error."""
    item = (
        db.query(EducationCourseChapter)
        .filter(
            EducationCourseChapter.id == chapter_id,
            EducationCourseChapter.course_id == course_id,
            EducationCourseChapter.is_deleted.is_(False),
        )
        .first()
    )
    if item is None:
        raise AppError("EDUCATION-COURSE-CHAPTER-NOT-FOUND", "课程章节不存在", 404)
    return item


def validate_course_chapter_payload(
    db: Session,
    course_id: int,
    payload: EducationCourseChapterSaveRequest,
    chapter_id: int | None = None,
) -> str:
    """Validate standalone course chapter payload and return normalized name."""
    chapter_name = payload.chapter_name.strip()
    if not chapter_name:
        raise AppError("EDUCATION-COURSE-CHAPTER-NAME-REQUIRED", "章节名称不能为空", 400)
    if payload.status not in COURSE_CHAPTER_STATUSES:
        raise AppError("EDUCATION-COURSE-CHAPTER-STATUS-INVALID", "章节状态不正确", 400)
    duplicate_query = db.query(EducationCourseChapter.id).filter(
        EducationCourseChapter.course_id == course_id,
        EducationCourseChapter.chapter_name == chapter_name,
        EducationCourseChapter.is_deleted.is_(False),
    )
    if chapter_id is not None:
        duplicate_query = duplicate_query.filter(EducationCourseChapter.id != chapter_id)
    if duplicate_query.first() is not None:
        raise AppError("EDUCATION-COURSE-CHAPTER-NAME-DUPLICATED", "当前课程下已存在同名章节", 400)
    return chapter_name


def validate_course_lesson_payload(
    db: Session,
    chapter_id: int,
    payload: EducationCourseLessonSaveRequest,
    lesson_id: int | None = None,
) -> str:
    """Validate standalone course lesson payload and return normalized title."""
    lesson_title = payload.lesson_title.strip()
    if not lesson_title:
        raise AppError("EDUCATION-COURSE-LESSON-TITLE-REQUIRED", "课时标题不能为空", 400)
    if payload.status not in COURSE_CHAPTER_STATUSES:
        raise AppError("EDUCATION-COURSE-LESSON-STATUS-INVALID", "课时状态不正确", 400)
    duplicate_query = db.query(EducationCourseLesson.id).filter(
        EducationCourseLesson.chapter_id == chapter_id,
        EducationCourseLesson.lesson_title == lesson_title,
        EducationCourseLesson.is_deleted.is_(False),
    )
    if lesson_id is not None:
        duplicate_query = duplicate_query.filter(EducationCourseLesson.id != lesson_id)
    if duplicate_query.first() is not None:
        raise AppError("EDUCATION-COURSE-LESSON-TITLE-DUPLICATED", "当前章节下已存在同名课时", 400)
    return lesson_title


def refresh_course_lesson_count(db: Session, course_id: int) -> int:
    """Refresh a course lesson counter from active lesson rows."""
    lesson_count = (
        db.query(func.count(EducationCourseLesson.id))
        .filter(EducationCourseLesson.course_id == course_id, EducationCourseLesson.is_deleted.is_(False))
        .scalar()
        or 0
    )
    db.query(EducationCourse).filter(EducationCourse.id == course_id).update(
        {EducationCourse.lesson_count: int(lesson_count)},
        synchronize_session=False,
    )
    return int(lesson_count)


def create_course_chapter(
    db: Session,
    course_id: int,
    payload: EducationCourseChapterSaveRequest,
    operator_id: int | None = None,
) -> dict:
    """Create one standalone course chapter."""
    course = get_course_or_404(db, course_id)
    chapter_name = validate_course_chapter_payload(db, course.id, payload)
    item = EducationCourseChapter(
        course_id=course.id,
        chapter_name=chapter_name,
        sort=payload.sort,
        status=payload.status,
        created_by=operator_id,
        updated_by=operator_id,
        remark=normalize_text(payload.remark),
    )
    db.add(item)
    db.flush()
    set_audit_target("education_course_chapter", item.id, item.chapter_name)
    set_audit_content(f"新增课程【{course.course_name}】章节【{item.chapter_name}】")
    set_audit_diff({"courseId": course.id, "chapterName": item.chapter_name})
    db.commit()
    db.refresh(item)
    return _course_chapter_snapshot(item, [])


def update_course_chapter(
    db: Session,
    course_id: int,
    chapter_id: int,
    payload: EducationCourseChapterSaveRequest,
    operator_id: int | None = None,
) -> dict:
    """Update one standalone course chapter."""
    item = get_course_chapter_or_404(db, course_id, chapter_id)
    chapter_name = validate_course_chapter_payload(db, course_id, payload, chapter_id)
    before = {"chapterName": item.chapter_name, "sort": item.sort, "status": item.status, "remark": item.remark}
    item.chapter_name = chapter_name
    item.sort = payload.sort
    item.status = payload.status
    item.updated_by = operator_id
    item.remark = normalize_text(payload.remark)
    set_audit_target("education_course_chapter", item.id, item.chapter_name)
    set_audit_content(f"编辑课程章节【{item.chapter_name}】")
    set_audit_diff({"before": before, "after": {"chapterName": item.chapter_name, "sort": item.sort, "status": item.status, "remark": item.remark}})
    db.commit()
    db.refresh(item)
    lessons = (
        db.query(EducationCourseLesson)
        .filter(EducationCourseLesson.chapter_id == item.id, EducationCourseLesson.is_deleted.is_(False))
        .order_by(EducationCourseLesson.sort.asc(), EducationCourseLesson.id.asc())
        .all()
    )
    return _course_chapter_snapshot(item, lessons)


def create_course_lesson(
    db: Session,
    course_id: int,
    chapter_id: int,
    payload: EducationCourseLessonSaveRequest,
    operator_id: int | None = None,
) -> dict:
    """Create one lesson under a standalone course chapter."""
    chapter = get_course_chapter_or_404(db, course_id, chapter_id)
    lesson_title = validate_course_lesson_payload(db, chapter.id, payload)
    item = EducationCourseLesson(
        course_id=course_id,
        chapter_id=chapter.id,
        lesson_title=lesson_title,
        duration_minutes=payload.duration_minutes,
        sort=payload.sort,
        status=payload.status,
        is_free=payload.is_free,
        video_url=normalize_text(payload.video_url),
        created_by=operator_id,
        updated_by=operator_id,
        remark=normalize_text(payload.remark),
    )
    db.add(item)
    db.flush()
    set_audit_target("education_course_lesson", item.id, item.lesson_title)
    set_audit_content(f"新增课程章节【{chapter.chapter_name}】课时【{item.lesson_title}】")
    set_audit_diff({"courseId": course_id, "chapterId": chapter.id, "lessonTitle": item.lesson_title})
    refresh_course_lesson_count(db, course_id)
    db.commit()
    db.refresh(item)
    return _lesson_snapshot(item)


def update_course_lesson(
    db: Session,
    course_id: int,
    chapter_id: int,
    lesson_id: int,
    payload: EducationCourseLessonSaveRequest,
    operator_id: int | None = None,
) -> dict:
    """Update one lesson under a standalone course chapter."""
    get_course_chapter_or_404(db, course_id, chapter_id)
    item = (
        db.query(EducationCourseLesson)
        .filter(
            EducationCourseLesson.id == lesson_id,
            EducationCourseLesson.course_id == course_id,
            EducationCourseLesson.chapter_id == chapter_id,
            EducationCourseLesson.is_deleted.is_(False),
        )
        .first()
    )
    if item is None:
        raise AppError("EDUCATION-COURSE-LESSON-NOT-FOUND", "课程课时不存在", 404)
    lesson_title = validate_course_lesson_payload(db, chapter_id, payload, lesson_id)
    before = {
        "lessonTitle": item.lesson_title,
        "durationMinutes": item.duration_minutes,
        "sort": item.sort,
        "status": item.status,
        "isFree": item.is_free,
    }
    item.lesson_title = lesson_title
    item.duration_minutes = payload.duration_minutes
    item.sort = payload.sort
    item.status = payload.status
    item.is_free = payload.is_free
    item.video_url = normalize_text(payload.video_url)
    item.updated_by = operator_id
    item.remark = normalize_text(payload.remark)
    set_audit_target("education_course_lesson", item.id, item.lesson_title)
    set_audit_content(f"编辑课程课时【{item.lesson_title}】")
    set_audit_diff({"before": before, "after": _lesson_snapshot(item)})
    db.commit()
    db.refresh(item)
    return _lesson_snapshot(item)


def _certificate_items(rows) -> list[dict]:
    """Serialize certificate rows for course detail."""
    return [
        {
            "id": row.id,
            "certificateName": row.certificate_name,
            "certificateCode": row.certificate_code,
            "certificateShortName": row.certificate_short_name,
        }
        for row in rows
    ]


def _course_certificates(course: EducationCourse) -> list[dict]:
    """Return the certificate bound directly on one course."""
    certificate = getattr(course, "certificate", None)
    if certificate is None or certificate.is_deleted:
        return []
    return [
        {
            "id": certificate.id,
            "certificateName": certificate.certificate_name,
            "certificateCode": certificate.certificate_code,
            "certificateShortName": certificate.certificate_short_name,
        }
    ]


def get_course_detail(db: Session, course_id: int) -> dict:
    """Return one course detail with standalone course chapters."""
    course = get_course_or_404(db, course_id)
    chapters = list_course_chapters(db, course_id)
    lesson_count = sum(chapter["lessonCount"] for chapter in chapters)
    certificates = _course_certificates(course)
    detail = serialize_course(course)
    detail.update(
        {
            "chapters": chapters,
            "subjects": [],
            "certificates": certificates,
            "stats": {
                "studentCount": course.student_count,
                "lessonCount": lesson_count or course.lesson_count,
                "completionRate": None,
                "rating": None,
            },
        }
    )
    return detail


def serialize_category(item: EducationCourseCategory, course_count: int = 0, children: list[dict] | None = None) -> dict:
    """Serialize one course category tree node."""
    return {
        "id": item.id,
        "categoryCode": item.category_code,
        "categoryName": item.category_name,
        "parentId": item.parent_id,
        "iconKey": item.icon_key,
        "sort": item.sort,
        "status": item.status,
        "courseCount": course_count,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
        "children": children or [],
    }


def list_courses(
    db: Session,
    keyword: str | None = None,
    category_id: int | None = None,
    category_name: str | None = None,
    certificate_id: int | None = None,
    course_type: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationCourse], int]:
    """List courses with backend filters and pagination."""
    query = (
        db.query(EducationCourse)
        .options(joinedload(EducationCourse.category), joinedload(EducationCourse.certificate))
        .filter(EducationCourse.is_deleted.is_(False))
    )
    if keyword:
        normalized = keyword.strip()
        query = query.filter(
            or_(
                EducationCourse.course_name.ilike(f"%{normalized}%"),
                EducationCourse.course_code.ilike(f"%{normalized}%"),
                EducationCourse.teacher_name.ilike(f"%{normalized}%"),
            )
        )
    if category_id:
        query = query.filter(EducationCourse.category_id == category_id)
    elif category_name:
        query = query.filter(EducationCourse.category_name == category_name)
    if certificate_id:
        query = query.filter(EducationCourse.certificate_id == certificate_id)
    if course_type:
        query = query.filter(EducationCourse.course_type == course_type)
    if status:
        query = query.filter(EducationCourse.status == status)
    total = query.count()
    rows = (
        query.order_by(EducationCourse.created_at.desc(), EducationCourse.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def list_course_categories(db: Session) -> list[dict]:
    """Return active course category options for filters."""
    category_rows = (
        db.query(EducationCourseCategory)
        .filter(EducationCourseCategory.is_deleted.is_(False), EducationCourseCategory.status == "ACTIVE")
        .order_by(EducationCourseCategory.sort.asc(), EducationCourseCategory.id.asc())
        .all()
    )
    return [{"id": item.id, "categoryName": item.category_name} for item in category_rows]


def category_course_count_map(db: Session, categories: list[EducationCourseCategory]) -> dict[int, int]:
    """Return course counts keyed by category id with parent totals included."""
    category_by_id = {item.id: item for item in categories}
    name_to_category = {item.category_name: item for item in categories}
    counts = {item.id: 0 for item in categories}
    rows = (
        db.query(EducationCourse.category_id, EducationCourse.category_name, func.count(EducationCourse.id))
        .filter(EducationCourse.is_deleted.is_(False))
        .group_by(EducationCourse.category_id, EducationCourse.category_name)
        .all()
    )
    for category_id, category_name, count in rows:
        category = category_by_id.get(category_id) if category_id else name_to_category.get(category_name)
        if category is None:
            continue
        counts[category.id] = counts.get(category.id, 0) + int(count)
        if category.parent_id is not None:
            counts[category.parent_id] = counts.get(category.parent_id, 0) + int(count)
    return counts


def list_category_tree(db: Session) -> list[dict]:
    """Return course categories as a two-level tree."""
    rows = (
        db.query(EducationCourseCategory)
        .filter(EducationCourseCategory.is_deleted.is_(False))
        .order_by(EducationCourseCategory.sort.asc(), EducationCourseCategory.id.asc())
        .all()
    )
    counts = category_course_count_map(db, rows)
    children_by_parent: dict[int, list[EducationCourseCategory]] = {}
    roots: list[EducationCourseCategory] = []
    for item in rows:
        if item.parent_id is None:
            roots.append(item)
        else:
            children_by_parent.setdefault(item.parent_id, []).append(item)
    return [
        serialize_category(
            root,
            counts.get(root.id, 0),
            [serialize_category(child, counts.get(child.id, 0)) for child in children_by_parent.get(root.id, [])],
        )
        for root in roots
    ]


def get_category_or_404(db: Session, category_id: int) -> EducationCourseCategory:
    """Fetch one non-deleted course category or raise a 404 error."""
    item = (
        db.query(EducationCourseCategory)
        .filter(EducationCourseCategory.id == category_id, EducationCourseCategory.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDUCATION-COURSE-CATEGORY-NOT-FOUND", "课程分类不存在", 404)
    return item


def create_category(
    db: Session,
    payload: EducationCourseCategoryCreateRequest,
    operator_id: int | None = None,
) -> EducationCourseCategory:
    """Create one course category."""
    validate_category_payload(db, payload)
    item = EducationCourseCategory(
        category_code=pending_code("FL"),
        category_name=payload.category_name.strip(),
        parent_id=payload.parent_id,
        icon_key=payload.icon_key,
        sort=payload.sort,
        status=payload.status,
        created_by=operator_id,
        updated_by=operator_id,
        remark=normalize_text(payload.remark),
    )
    db.add(item)
    db.flush()
    _set_category_code(db, item)
    _audit_category(item, f"新增课程分类【{item.category_name}】", _category_change_diff({}, _category_snapshot(item)))
    db.commit()
    db.refresh(item)
    return item


def update_category(
    db: Session,
    category_id: int,
    payload: EducationCourseCategoryUpdateRequest,
    operator_id: int | None = None,
) -> EducationCourseCategory:
    """Update one course category."""
    validate_category_payload(db, payload, category_id)
    item = get_category_or_404(db, category_id)
    if item.parent_id is None and payload.parent_id is not None:
        child_count = (
            db.query(EducationCourseCategory.id)
            .filter(EducationCourseCategory.parent_id == item.id, EducationCourseCategory.is_deleted.is_(False))
            .count()
        )
        if child_count:
            raise AppError("EDUCATION-COURSE-CATEGORY-HAS-CHILDREN", "存在子分类时不能改为子分类", 400)
    before = _category_snapshot(item)
    item.category_name = payload.category_name.strip()
    item.parent_id = payload.parent_id
    item.icon_key = payload.icon_key
    item.sort = payload.sort
    item.status = payload.status
    item.updated_by = operator_id
    item.remark = normalize_text(payload.remark)
    if before.get("category_name") != item.category_name:
        (
            db.query(EducationCourse)
            .filter(EducationCourse.category_id == item.id, EducationCourse.is_deleted.is_(False))
            .update({EducationCourse.category_name: item.category_name, EducationCourse.updated_by: operator_id})
        )
    changes = _category_change_diff(before, _category_snapshot(item))
    _audit_category(
        item,
        f"修改课程分类【{item.category_name}】"
        + ("；".join([f"{change['fieldName']}由【{change['oldValue']}】改为【{change['newValue']}】" for change in changes]) if changes else "，未变更字段"),
        changes,
    )
    db.commit()
    db.refresh(item)
    return item


def delete_category(db: Session, category_id: int, operator_id: int | None = None) -> EducationCourseCategory:
    """Soft delete one course category after dependency validation."""
    item = get_category_or_404(db, category_id)
    child_count = (
        db.query(EducationCourseCategory.id)
        .filter(EducationCourseCategory.parent_id == category_id, EducationCourseCategory.is_deleted.is_(False))
        .count()
    )
    if child_count:
        raise AppError("EDUCATION-COURSE-CATEGORY-HAS-CHILDREN", "存在子分类，不能删除", 400)
    course_count = (
        db.query(EducationCourse.id)
        .filter(EducationCourse.category_id == item.id, EducationCourse.is_deleted.is_(False))
        .count()
    )
    if course_count:
        raise AppError("EDUCATION-COURSE-CATEGORY-HAS-COURSES", "分类下存在课程，不能删除", 400)
    item.is_deleted = True
    item.updated_by = operator_id
    _audit_category(item, f"删除课程分类【{item.category_name}】", _category_change_diff(_category_snapshot(item), {"is_deleted": True}))
    db.commit()
    db.refresh(item)
    return item


def get_course_stats(db: Session) -> dict:
    """Return course list summary statistics."""
    base_query = db.query(EducationCourse).filter(EducationCourse.is_deleted.is_(False))
    return {
        "total": base_query.count(),
        "onShelf": base_query.filter(EducationCourse.status == "ON_SHELF").count(),
        "offShelf": base_query.filter(EducationCourse.status == "OFF_SHELF").count(),
        "studentCount": base_query.with_entities(func.coalesce(func.sum(EducationCourse.student_count), 0)).scalar() or 0,
    }


def get_course_or_404(db: Session, course_id: int) -> EducationCourse:
    """Fetch one non-deleted course or raise a 404 error."""
    item = (
        db.query(EducationCourse)
        .options(joinedload(EducationCourse.category), joinedload(EducationCourse.certificate))
        .filter(EducationCourse.id == course_id, EducationCourse.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDUCATION-COURSE-NOT-FOUND", "课程不存在", 404)
    return item


def create_course(db: Session, payload: EducationCourseCreateRequest, operator_id: int | None = None) -> EducationCourse:
    """Create a course list item."""
    validate_course_payload(payload)
    category = get_active_category_or_404(db, payload.category_id)
    certificate = get_active_certificate_or_404(db, payload.certificate_id)
    item = EducationCourse(
        course_code=pending_code("KC"),
        course_name=payload.course_name.strip(),
        category_id=category.id,
        category_name=category.category_name,
        certificate_id=certificate.id,
        certificate=certificate,
        course_type=payload.course_type,
        price=payload.price,
        course_intro=normalize_text(payload.course_intro),
        validity_days=payload.validity_days,
        lesson_count=0,
        student_count=0,
        teacher_id=payload.teacher_id,
        teacher_name=normalize_text(payload.teacher_name),
        status=payload.status,
        is_trial=payload.is_trial,
        created_by=operator_id,
        updated_by=operator_id,
        remark=normalize_text(payload.remark),
    )
    db.add(item)
    db.flush()
    _set_course_code(db, item)
    _audit_course(item, f"新增课程【{item.course_name}】", _course_change_diff({}, _course_snapshot(item)))
    db.commit()
    db.refresh(item)
    return item


def update_course(
    db: Session,
    course_id: int,
    payload: EducationCourseUpdateRequest,
    operator_id: int | None = None,
) -> EducationCourse:
    """Update one course list item."""
    validate_course_payload(payload)
    category = get_active_category_or_404(db, payload.category_id)
    certificate = get_active_certificate_or_404(db, payload.certificate_id)
    item = get_course_or_404(db, course_id)
    before = _course_snapshot(item)
    item.course_name = payload.course_name.strip()
    item.category_id = category.id
    item.category_name = category.category_name
    item.certificate_id = certificate.id
    item.certificate = certificate
    item.course_type = payload.course_type
    item.price = payload.price
    item.course_intro = normalize_text(payload.course_intro)
    item.validity_days = payload.validity_days
    item.teacher_id = payload.teacher_id
    item.teacher_name = normalize_text(payload.teacher_name)
    item.status = payload.status
    item.is_trial = payload.is_trial
    item.updated_by = operator_id
    item.remark = normalize_text(payload.remark)
    changes = _course_change_diff(before, _course_snapshot(item))
    _audit_course(
        item,
        f"修改课程【{item.course_name}】"
        + ("；".join([f"{change['fieldName']}由【{change['oldValue']}】改为【{change['newValue']}】" for change in changes]) if changes else "，未变更字段"),
        changes,
    )
    db.commit()
    db.refresh(item)
    return item


def update_course_status(db: Session, course_id: int, status: str, operator_id: int | None = None) -> EducationCourse:
    """Update one course shelf status."""
    if status not in COURSE_STATUSES:
        raise AppError("EDUCATION-COURSE-STATUS-001", "课程状态不正确", 400)
    item = get_course_or_404(db, course_id)
    before_status = item.status
    item.status = status
    item.updated_by = operator_id
    _audit_course(
        item,
        f"将课程【{item.course_name}】状态由【{_display_value(before_status, COURSE_STATUS_LABELS)}】改为【{_display_value(status, COURSE_STATUS_LABELS)}】",
        [
            {
                "field": "status",
                "fieldName": "状态",
                "oldValue": _display_value(before_status, COURSE_STATUS_LABELS),
                "newValue": _display_value(status, COURSE_STATUS_LABELS),
            }
        ],
    )
    db.commit()
    db.refresh(item)
    return item
