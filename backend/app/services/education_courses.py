from decimal import Decimal

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.product import EducationCourse
from app.schemas.education_course import EducationCourseCreateRequest, EducationCourseUpdateRequest
from app.services.code_generation import education_course_code, ensure_unique_code, pending_code
from app.services.product_skus import money_to_str, normalize_text


COURSE_TYPES = {"RECORDED", "LIVE", "OFFLINE"}
COURSE_STATUSES = {"DRAFT", "ON_SHELF", "OFF_SHELF"}
COURSE_TYPE_LABELS = {"RECORDED": "录播", "LIVE": "直播", "OFFLINE": "线下"}
COURSE_STATUS_LABELS = {"DRAFT": "草稿", "ON_SHELF": "已上架", "OFF_SHELF": "已下架"}


def validate_course_payload(payload: EducationCourseCreateRequest | EducationCourseUpdateRequest) -> None:
    """Validate course enum and numeric fields."""
    if payload.course_type not in COURSE_TYPES:
        raise AppError("EDUCATION-COURSE-TYPE-001", "课程类型不正确", 400)
    if payload.status not in COURSE_STATUSES:
        raise AppError("EDUCATION-COURSE-STATUS-001", "课程状态不正确", 400)
    if payload.price is not None and Decimal(str(payload.price)) < 0:
        raise AppError("EDUCATION-COURSE-PRICE-001", "课程价格不能小于0", 400)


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
        "course_type": item.course_type,
        "price": money_to_str(item.price),
        "lesson_count": item.lesson_count,
        "student_count": item.student_count,
        "teacher_id": item.teacher_id,
        "teacher_name": item.teacher_name,
        "status": item.status,
        "is_trial": item.is_trial,
        "remark": item.remark,
    }


def _course_change_diff(before: dict[str, object | None], after: dict[str, object | None]) -> list[dict[str, str]]:
    """Build changed course fields for operation audit."""
    field_labels: list[tuple[str, str, dict[str, str] | None]] = [
        ("course_name", "课程名称", None),
        ("category_name", "课程分类", None),
        ("course_type", "课程类型", COURSE_TYPE_LABELS),
        ("price", "价格", None),
        ("lesson_count", "课时数", None),
        ("student_count", "学员数", None),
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


def _audit_course(item: EducationCourse, content: str, diff_data: list[dict[str, str]] | None = None) -> None:
    """Set operation audit metadata for one course."""
    set_audit_target("education_course", item.id, item.course_name)
    set_audit_content(content)
    if diff_data is not None:
        set_audit_diff(diff_data)


def _set_course_code(db: Session, item: EducationCourse) -> None:
    """Assign a readable system-generated course code."""
    item.course_code = ensure_unique_code(db, EducationCourse, "course_code", education_course_code(item.id), item.id)


def serialize_course(item: EducationCourse) -> dict:
    """Serialize one course list item."""
    return {
        "id": item.id,
        "courseCode": item.course_code,
        "courseName": item.course_name,
        "categoryName": item.category_name,
        "courseType": item.course_type,
        "price": money_to_str(item.price),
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


def list_courses(
    db: Session,
    keyword: str | None = None,
    category_name: str | None = None,
    course_type: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationCourse], int]:
    """List courses with backend filters and pagination."""
    query = db.query(EducationCourse).filter(EducationCourse.is_deleted.is_(False))
    if keyword:
        normalized = keyword.strip()
        query = query.filter(
            or_(
                EducationCourse.course_name.ilike(f"%{normalized}%"),
                EducationCourse.course_code.ilike(f"%{normalized}%"),
                EducationCourse.teacher_name.ilike(f"%{normalized}%"),
            )
        )
    if category_name:
        query = query.filter(EducationCourse.category_name == category_name)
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


def list_course_categories(db: Session) -> list[str]:
    """Return distinct course category names for filters."""
    rows = (
        db.query(EducationCourse.category_name)
        .filter(EducationCourse.is_deleted.is_(False))
        .group_by(EducationCourse.category_name)
        .order_by(EducationCourse.category_name.asc())
        .all()
    )
    return [row[0] for row in rows if row[0]]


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
    item = db.query(EducationCourse).filter(EducationCourse.id == course_id, EducationCourse.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("EDUCATION-COURSE-NOT-FOUND", "课程不存在", 404)
    return item


def create_course(db: Session, payload: EducationCourseCreateRequest, operator_id: int | None = None) -> EducationCourse:
    """Create a course list item."""
    validate_course_payload(payload)
    item = EducationCourse(
        course_code=pending_code("KC"),
        course_name=payload.course_name.strip(),
        category_name=payload.category_name.strip(),
        course_type=payload.course_type,
        price=payload.price,
        lesson_count=payload.lesson_count,
        student_count=payload.student_count,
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
    item = get_course_or_404(db, course_id)
    before = _course_snapshot(item)
    item.course_name = payload.course_name.strip()
    item.category_name = payload.category_name.strip()
    item.course_type = payload.course_type
    item.price = payload.price
    item.lesson_count = payload.lesson_count
    item.student_count = payload.student_count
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
