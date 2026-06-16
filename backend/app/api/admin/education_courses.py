from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log, set_audit_content, set_audit_target
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.education_course import (
    CourseChapterBindingSaveRequest,
    EducationCourseCategoryCreateRequest,
    EducationCourseCategoryUpdateRequest,
    EducationCourseChapterSaveRequest,
    EducationCourseCreateRequest,
    EducationCourseLessonSaveRequest,
    EducationCourseUpdateRequest,
)
from app.schemas.question_banks import QuestionBankChapterSaveRequest, QuestionBankSubjectSaveRequest
from app.services.education_courses import (
    COURSE_STATUS_LABELS,
    COURSE_TYPE_LABELS,
    create_category,
    create_course,
    create_course_chapter,
    create_course_lesson,
    delete_category,
    ensure_course_system_bank,
    get_course_detail,
    get_course_stats,
    list_chapter_bound_courses,
    list_course_system_tree,
    list_category_tree,
    list_course_categories,
    list_course_chapters,
    list_courses as list_courses_service,
    serialize_category,
    serialize_course,
    update_category,
    update_course,
    update_course_chapter,
    update_course_lesson,
    update_course_status,
    replace_chapter_bound_courses,
)
from app.services.question_banks import (
    create_question_bank_chapter,
    create_question_bank_subject,
    update_question_bank_chapter,
    update_question_bank_subject,
)

router = APIRouter()


@router.get("/education/course-system/tree")
def list_course_system_tree_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-system:view")),
):
    """Return certificate-centered course system tree."""
    return success_response(list_course_system_tree(db), get_request_id())


@router.post("/education/course-system/certificates/{certificate_id}/ensure-bank")
@audit_log(
    module="education",
    module_name="课程体系管理",
    operation_type="CREATE",
    action="education:course-system:subject:create",
    default_content="初始化课程体系题库",
)
def ensure_course_system_bank_route(
    certificate_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-system:subject:create")),
):
    """Ensure one course-system question bank exists for a certificate."""
    item = ensure_course_system_bank(db, certificate_id, current_user.id)
    return success_response(
        {
            "bankId": item.id,
            "bankCode": item.bank_code,
            "bankName": item.bank_name,
            "certificateId": item.certificate_id,
        },
        get_request_id(),
        status_code=201,
    )


@router.post("/education/course-system/banks/{bank_id}/subjects")
@audit_log(
    module="education",
    module_name="课程体系管理",
    operation_type="CREATE",
    action="education:course-system:subject:create",
    default_content="新增课程体系科目",
)
def create_course_system_subject_route(
    bank_id: int,
    payload: QuestionBankSubjectSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-system:subject:create")),
):
    """Create one course-system subject."""
    return success_response(create_question_bank_subject(db, bank_id, payload, current_user.id), get_request_id(), status_code=201)


@router.put("/education/course-system/subjects/{subject_id}")
@audit_log(
    module="education",
    module_name="课程体系管理",
    operation_type="UPDATE",
    action="education:course-system:subject:update",
    default_content="编辑课程体系科目",
)
def update_course_system_subject_route(
    subject_id: int,
    payload: QuestionBankSubjectSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-system:subject:update")),
):
    """Update one course-system subject."""
    return success_response(update_question_bank_subject(db, subject_id, payload, current_user.id), get_request_id())


@router.post("/education/course-system/banks/{bank_id}/chapters")
@audit_log(
    module="education",
    module_name="课程体系管理",
    operation_type="CREATE",
    action="education:course-system:chapter:create",
    default_content="新增课程体系章节",
)
def create_course_system_chapter_route(
    bank_id: int,
    payload: QuestionBankChapterSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-system:chapter:create")),
):
    """Create one course-system chapter."""
    return success_response(create_question_bank_chapter(db, bank_id, payload, current_user.id), get_request_id(), status_code=201)


@router.put("/education/course-system/chapters/{chapter_id}")
@audit_log(
    module="education",
    module_name="课程体系管理",
    operation_type="UPDATE",
    action="education:course-system:chapter:update",
    default_content="编辑课程体系章节",
)
def update_course_system_chapter_route(
    chapter_id: int,
    payload: QuestionBankChapterSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-system:chapter:update")),
):
    """Update one course-system chapter."""
    return success_response(update_question_bank_chapter(db, chapter_id, payload, current_user.id), get_request_id())


@router.get("/education/course-system/chapters/{chapter_id}/courses")
def list_course_system_chapter_courses_route(
    chapter_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-system:view")),
):
    """Return courses bound to one course-system chapter."""
    return success_response(list_chapter_bound_courses(db, chapter_id), get_request_id())


@router.put("/education/course-system/chapters/{chapter_id}/courses")
@audit_log(
    module="education",
    module_name="课程体系管理",
    operation_type="UPDATE",
    action="education:course-system:course-bind",
    default_content="维护章节关联课程",
)
def replace_course_system_chapter_courses_route(
    chapter_id: int,
    payload: CourseChapterBindingSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-system:course-bind")),
):
    """Replace course bindings for one course-system chapter."""
    return success_response(replace_chapter_bound_courses(db, chapter_id, payload, current_user.id), get_request_id())


@router.get("/education/courses")
def list_courses(
    keyword: str | None = Query(default=None),
    category_id: int | None = Query(default=None, alias="categoryId"),
    category_name: str | None = Query(default=None, alias="categoryName"),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    course_type: str | None = Query(default=None, alias="courseType"),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:view")),
):
    """List courses with backend pagination."""
    rows, total = list_courses_service(
        db,
        keyword=keyword,
        category_id=category_id,
        category_name=category_name,
        certificate_id=certificate_id,
        course_type=course_type,
        status=status,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {
            "items": [serialize_course(item) for item in rows],
            "page": page,
            "pageSize": page_size,
            "total": total,
        },
        get_request_id(),
    )


@router.get("/education/courses/stats")
def get_course_stats_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:view")),
):
    """Return course list summary statistics."""
    return success_response(get_course_stats(db), get_request_id())


@router.get("/education/courses/categories")
def list_course_categories_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:view")),
):
    """Return available course category options."""
    return success_response(list_course_categories(db), get_request_id())


@router.get("/education/course-categories/tree")
def list_course_category_tree_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-category:view")),
):
    """Return course category tree."""
    return success_response(list_category_tree(db), get_request_id())


@router.post("/education/course-categories")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="CREATE",
    action="education:course-category:create",
    default_content="新增课程分类",
)
def create_course_category_route(
    payload: EducationCourseCategoryCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-category:create")),
):
    """Create one course category."""
    item = create_category(db, payload, current_user.id)
    return success_response(serialize_category(item), get_request_id(), status_code=201)


@router.put("/education/course-categories/{category_id}")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="UPDATE",
    action="education:course-category:update",
    default_content="编辑课程分类",
)
def update_course_category_route(
    category_id: int,
    payload: EducationCourseCategoryUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-category:update")),
):
    """Update one course category."""
    item = update_category(db, category_id, payload, current_user.id)
    return success_response(serialize_category(item), get_request_id())


@router.delete("/education/course-categories/{category_id}")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="DELETE",
    action="education:course-category:delete",
    default_content="删除课程分类",
)
def delete_course_category_route(
    category_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course-category:delete")),
):
    """Delete one course category."""
    item = delete_category(db, category_id, current_user.id)
    return success_response(serialize_category(item), get_request_id())


@router.get("/education/courses/export")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="EXPORT",
    action="education:course:export",
    default_content="导出课程列表",
    record_query=True,
)
def export_courses_route(
    keyword: str | None = Query(default=None),
    category_id: int | None = Query(default=None, alias="categoryId"),
    category_name: str | None = Query(default=None, alias="categoryName"),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    course_type: str | None = Query(default=None, alias="courseType"),
    status: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:export")),
):
    """Export current course query result as CSV."""
    rows, total = list_courses_service(
        db,
        keyword=keyword,
        category_id=category_id,
        category_name=category_name,
        certificate_id=certificate_id,
        course_type=course_type,
        status=status,
        page=1,
        page_size=10000,
    )
    set_audit_target("education_course", "export", "课程列表导出")
    set_audit_content(f"导出课程列表，共{total}条")
    header = ["课程名称", "课程分类", "绑定证书", "课程类型", "价格", "课时数", "学员数", "讲师", "状态", "创建时间"]
    lines = [",".join(header)]
    for item in rows:
        course_data = serialize_course(item)
        values = [
            item.course_name,
            course_data["categoryName"],
            course_data.get("certificateName") or "",
            COURSE_TYPE_LABELS.get(item.course_type, item.course_type),
            str(item.price or 0),
            str(item.lesson_count),
            str(item.student_count),
            item.teacher_name or "",
            COURSE_STATUS_LABELS.get(item.status, item.status),
            item.created_at.strftime("%Y-%m-%d %H:%M") if item.created_at else "",
        ]
        lines.append(",".join(f'"{str(value).replace(chr(34), chr(34) + chr(34))}"' for value in values))
    filename = quote("课程列表.csv")
    return Response(
        "\ufeff" + "\n".join(lines),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )


@router.get("/education/courses/{course_id}")
def get_course_detail_route(
    course_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:view")),
):
    """Return one course detail."""
    return success_response(get_course_detail(db, course_id), get_request_id())


@router.get("/education/courses/{course_id}/chapters")
def list_course_chapters_route(
    course_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:view")),
):
    """Return standalone chapters for one course."""
    return success_response(list_course_chapters(db, course_id), get_request_id())


@router.post("/education/courses/{course_id}/chapters")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="CREATE",
    action="education:course:chapter:create",
    default_content="新增课程章节",
)
def create_course_chapter_route(
    course_id: int,
    payload: EducationCourseChapterSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:chapter:create")),
):
    """Create one standalone course chapter."""
    return success_response(create_course_chapter(db, course_id, payload, current_user.id), get_request_id(), status_code=201)


@router.put("/education/courses/{course_id}/chapters/{chapter_id}")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="UPDATE",
    action="education:course:chapter:update",
    default_content="编辑课程章节",
)
def update_course_chapter_route(
    course_id: int,
    chapter_id: int,
    payload: EducationCourseChapterSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:chapter:update")),
):
    """Update one standalone course chapter."""
    return success_response(update_course_chapter(db, course_id, chapter_id, payload, current_user.id), get_request_id())


@router.post("/education/courses/{course_id}/chapters/{chapter_id}/lessons")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="CREATE",
    action="education:course:lesson:create",
    default_content="新增课程课时",
)
def create_course_lesson_route(
    course_id: int,
    chapter_id: int,
    payload: EducationCourseLessonSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:lesson:create")),
):
    """Create one lesson under a standalone course chapter."""
    return success_response(create_course_lesson(db, course_id, chapter_id, payload, current_user.id), get_request_id(), status_code=201)


@router.put("/education/courses/{course_id}/chapters/{chapter_id}/lessons/{lesson_id}")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="UPDATE",
    action="education:course:lesson:update",
    default_content="编辑课程课时",
)
def update_course_lesson_route(
    course_id: int,
    chapter_id: int,
    lesson_id: int,
    payload: EducationCourseLessonSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:lesson:update")),
):
    """Update one lesson under a standalone course chapter."""
    return success_response(update_course_lesson(db, course_id, chapter_id, lesson_id, payload, current_user.id), get_request_id())


@router.post("/education/courses")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="CREATE",
    action="education:course:create",
    default_content="新增课程",
)
def create_course_route(
    payload: EducationCourseCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:create")),
):
    """Create one course."""
    item = create_course(db, payload, current_user.id)
    return success_response(serialize_course(item), get_request_id(), status_code=201)


@router.put("/education/courses/{course_id}")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="UPDATE",
    action="education:course:update",
    default_content="编辑课程",
)
def update_course_route(
    course_id: int,
    payload: EducationCourseUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:update")),
):
    """Update one course."""
    item = update_course(db, course_id, payload, current_user.id)
    return success_response(serialize_course(item), get_request_id())


@router.put("/education/courses/{course_id}/on-shelf")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="UPDATE",
    action="education:course:on-shelf",
    default_content="上架课程",
)
def on_shelf_course_route(
    course_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:on-shelf")),
):
    """Put one course on shelf."""
    item = update_course_status(db, course_id, "ON_SHELF", current_user.id)
    return success_response(serialize_course(item), get_request_id())


@router.put("/education/courses/{course_id}/off-shelf")
@audit_log(
    module="education",
    module_name="课程管理",
    operation_type="UPDATE",
    action="education:course:off-shelf",
    default_content="下架课程",
)
def off_shelf_course_route(
    course_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:course:off-shelf")),
):
    """Take one course off shelf."""
    item = update_course_status(db, course_id, "OFF_SHELF", current_user.id)
    return success_response(serialize_course(item), get_request_id())
