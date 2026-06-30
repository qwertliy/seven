from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from typing import Any

from sqlalchemy import and_, case, func, literal, or_, select, union_all
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import COrder, Student
from app.models.certificate import Certificate
from app.models.product import EducationCourse, EducationCourseChapter, EducationCourseLesson, EducationCourseStudyRecord
from app.schemas.student_learning_records import StudentLearningImportRowRequest
from app.services.crm import _get_scope_user_ids
from app.services.students import _apply_student_scope, _serialize_timestamp


LEARNING_SCOPE_MODULE = "education:student:menu"
IMPORT_HEADERS = ["姓名", "手机号", "身份证号"]
IMPORT_STATUS_LABELS = {
    "MATCHED": "已匹配",
    "NOT_MATCHED": "未匹配",
    "DUPLICATED": "重复匹配",
    "INVALID": "字段错误",
}


@dataclass
class ImportRow:
    """Hold one parsed student-learning import row."""

    row_no: int
    name: str
    phone: str
    id_card_no: str
    status: str
    reason: str
    student_id: int | None = None
    student_no: str | None = None
    student_name: str | None = None
    matched_phone: str | None = None
    matched_id_card_no: str | None = None


def _normalize_text(value: Any) -> str:
    """Normalize one Excel or query text value."""
    if value is None:
        return ""
    return str(value).strip()


def _normalize_phone(value: str) -> str:
    """Normalize phone text for matching."""
    return "".join(ch for ch in value if ch.isdigit()) or value.strip()


def _normalize_id_card(value: str) -> str:
    """Normalize ID card text for matching."""
    return value.strip().upper()


def _duration_text(seconds: int | None) -> str:
    """Format seconds into a Chinese duration text."""
    total = max(0, int(seconds or 0))
    hours = total // 3600
    minutes = (total % 3600) // 60
    second_part = total % 60
    if hours:
        return f"{hours}小时{minutes}分{second_part}秒"
    if minutes:
        return f"{minutes}分{second_part}秒"
    return f"{second_part}秒"


def _format_datetime(value: Any) -> str:
    """Format a datetime value for Excel export."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    text = str(value)
    return text.replace("T", " ")[:19]


def _study_count_expr() -> Any:
    """Return SQL expression for one study record's learning count."""
    raw_count = func.coalesce(EducationCourseStudyRecord.study_num, 0) + func.coalesce(EducationCourseStudyRecord.add_study_num, 0)
    return case((raw_count > 0, raw_count), else_=1)


def _record_complete_expr() -> Any:
    """Return SQL expression that marks one study record completed."""
    return or_(EducationCourseStudyRecord.is_complete_watch.is_(True), func.coalesce(EducationCourseStudyRecord.study_num, 0) >= 1)


def _visible_student_id_select(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    student_ids: list[int] | None = None,
):
    """Build a visible student id select with related-data permission applied."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, LEARNING_SCOPE_MODULE)
    query = _apply_student_scope(db.query(Student.id).filter(Student.is_deleted.is_(False)), visible_user_ids)
    if student_ids is not None:
        query = query.filter(Student.id.in_(student_ids or [-1]))
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                Student.student_name.ilike(like),
                Student.phone.ilike(like),
                Student.id_card_no.ilike(like),
                Student.student_no.ilike(like),
            )
        )
    return query.statement


def _apply_certificate_filters(query, *, certificate_id: int | None, work_type_id: int | None, work_level_id: int | None, work_direction_id: int | None):
    """Apply certificate dimension filters to a query already joined with Certificate."""
    if certificate_id:
        query = query.filter(Certificate.id == certificate_id)
    if work_type_id:
        query = query.filter(Certificate.work_type_id == work_type_id)
    if work_level_id:
        query = query.filter(Certificate.work_level_id == work_level_id)
    if work_direction_id:
        query = query.filter(Certificate.work_direction_id == work_direction_id)
    return query


def _product_certificate_select(db: Session, product_id: int | None):
    """Return a select of certificate ids related to one product filter."""
    if not product_id:
        return None
    return db.query(COrder.certificate_id).filter(
        COrder.product_id == product_id,
        COrder.certificate_id.isnot(None),
        COrder.is_deleted.is_(False),
    ).distinct().statement


def _candidate_dimension_subquery(
    db: Session,
    visible_student_select,
    *,
    product_id: int | None,
    certificate_id: int | None,
    work_type_id: int | None,
    work_level_id: int | None,
    work_direction_id: int | None,
):
    """Build distinct student-certificate dimensions from orders and learning records."""
    order_query = (
        db.query(COrder.student_id.label("student_id"), COrder.certificate_id.label("certificate_id"))
        .join(Certificate, COrder.certificate_id == Certificate.id)
        .filter(
            COrder.student_id.in_(visible_student_select),
            COrder.certificate_id.isnot(None),
            COrder.is_deleted.is_(False),
            Certificate.is_deleted.is_(False),
        )
    )
    if product_id:
        order_query = order_query.filter(COrder.product_id == product_id)
    order_query = _apply_certificate_filters(
        order_query,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
    )

    learning_query = (
        db.query(EducationCourseStudyRecord.student_id.label("student_id"), EducationCourse.certificate_id.label("certificate_id"))
        .join(EducationCourse, EducationCourse.id == EducationCourseStudyRecord.course_id)
        .join(Certificate, Certificate.id == EducationCourse.certificate_id)
        .filter(
            EducationCourseStudyRecord.student_id.in_(visible_student_select),
            EducationCourseStudyRecord.student_id.isnot(None),
            EducationCourse.certificate_id.isnot(None),
            EducationCourseStudyRecord.is_deleted.is_(False),
            EducationCourse.is_deleted.is_(False),
            Certificate.is_deleted.is_(False),
        )
    )
    product_certificate_select = _product_certificate_select(db, product_id)
    if product_certificate_select is not None:
        learning_query = learning_query.filter(EducationCourse.certificate_id.in_(product_certificate_select))
    learning_query = _apply_certificate_filters(
        learning_query,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
    )

    candidate = union_all(order_query.statement, learning_query.statement).subquery()
    return select(candidate.c.student_id, candidate.c.certificate_id).distinct().subquery()


def _learning_stats_subquery(db: Session):
    """Build learning stats grouped by student and certificate."""
    return (
        db.query(
            EducationCourseStudyRecord.student_id.label("student_id"),
            EducationCourse.certificate_id.label("certificate_id"),
            func.count(func.distinct(EducationCourseStudyRecord.lesson_id)).label("studied_lesson_count"),
            func.coalesce(func.sum(_study_count_expr()), 0).label("study_count"),
            func.coalesce(func.sum(EducationCourseStudyRecord.study_time_seconds), 0).label("study_time_seconds"),
            func.min(func.coalesce(EducationCourseStudyRecord.created_at, EducationCourseStudyRecord.last_studied_at)).label("first_studied_at"),
            func.max(EducationCourseStudyRecord.last_studied_at).label("last_studied_at"),
        )
        .join(EducationCourse, EducationCourse.id == EducationCourseStudyRecord.course_id)
        .filter(
            EducationCourseStudyRecord.student_id.isnot(None),
            EducationCourse.certificate_id.isnot(None),
            EducationCourseStudyRecord.is_deleted.is_(False),
            EducationCourse.is_deleted.is_(False),
        )
        .group_by(EducationCourseStudyRecord.student_id, EducationCourse.certificate_id)
        .subquery()
    )


def _certificate_total_lessons_subquery(db: Session):
    """Build total lesson count grouped by certificate."""
    return (
        db.query(
            EducationCourse.certificate_id.label("certificate_id"),
            func.count(func.distinct(EducationCourseLesson.id)).label("total_lesson_count"),
        )
        .join(EducationCourseLesson, EducationCourseLesson.course_id == EducationCourse.id)
        .filter(
            EducationCourse.certificate_id.isnot(None),
            EducationCourse.is_deleted.is_(False),
            EducationCourseLesson.is_deleted.is_(False),
        )
        .group_by(EducationCourse.certificate_id)
        .subquery()
    )


def _summary_base_query(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    product_id: int | None = None,
    certificate_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    learning_status: str | None = None,
    studied_start: str | None = None,
    studied_end: str | None = None,
    student_ids: list[int] | None = None,
):
    """Build the common summary query for list and export."""
    visible_student_select = _visible_student_id_select(
        db,
        current_user,
        keyword=keyword,
        student_ids=student_ids,
    )
    dimension = _candidate_dimension_subquery(
        db,
        visible_student_select,
        product_id=product_id,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
    )
    stats = _learning_stats_subquery(db)
    totals = _certificate_total_lessons_subquery(db)
    total_lessons = func.coalesce(totals.c.total_lesson_count, 0)
    studied_lessons = func.coalesce(stats.c.studied_lesson_count, 0)
    query = (
        db.query(
            Student.id.label("student_id"),
            Student.student_no.label("student_no"),
            Student.student_name.label("student_name"),
            Student.phone.label("phone"),
            Student.id_card_no.label("id_card_no"),
            Certificate.id.label("certificate_id"),
            Certificate.certificate_name.label("certificate_name"),
            total_lessons.label("total_lesson_count"),
            studied_lessons.label("studied_lesson_count"),
            func.coalesce(stats.c.study_count, 0).label("study_count"),
            func.coalesce(stats.c.study_time_seconds, 0).label("study_time_seconds"),
            stats.c.first_studied_at.label("first_studied_at"),
            stats.c.last_studied_at.label("last_studied_at"),
            Student.created_at.label("student_created_at"),
        )
        .select_from(dimension)
        .join(Student, Student.id == dimension.c.student_id)
        .join(Certificate, Certificate.id == dimension.c.certificate_id)
        .outerjoin(stats, and_(stats.c.student_id == dimension.c.student_id, stats.c.certificate_id == dimension.c.certificate_id))
        .outerjoin(totals, totals.c.certificate_id == dimension.c.certificate_id)
        .filter(Student.is_deleted.is_(False), Certificate.is_deleted.is_(False))
    )
    if studied_start:
        query = query.filter(stats.c.last_studied_at >= studied_start)
    if studied_end:
        query = query.filter(stats.c.last_studied_at <= studied_end)
    if learning_status == "UNSTARTED":
        query = query.filter(studied_lessons == 0)
    elif learning_status == "COMPLETED":
        query = query.filter(total_lessons > 0, studied_lessons >= total_lessons)
    elif learning_status == "STUDYING":
        query = query.filter(studied_lessons > 0, or_(total_lessons == 0, studied_lessons < total_lessons))
    return query


def _serialize_summary_row(row: Any) -> dict[str, Any]:
    """Serialize one student-certificate learning summary row."""
    return {
        "studentId": row.student_id,
        "studentNo": row.student_no,
        "studentName": row.student_name,
        "phone": row.phone,
        "idCardNo": row.id_card_no,
        "certificateId": row.certificate_id,
        "certificateName": row.certificate_name,
        "totalLessonCount": int(row.total_lesson_count or 0),
        "studiedLessonCount": int(row.studied_lesson_count or 0),
        "studyCount": int(row.study_count or 0),
        "studyTimeSeconds": int(row.study_time_seconds or 0),
        "firstStudiedAt": _serialize_timestamp(row.first_studied_at),
        "lastStudiedAt": _serialize_timestamp(row.last_studied_at),
    }


def _order_summary_query(query):
    """Apply the default learning summary ordering."""
    student_id_expr = query.column_descriptions[0]["expr"]
    last_studied_expr = query.column_descriptions[12]["expr"]
    student_created_expr = query.column_descriptions[13]["expr"]
    return query.order_by(last_studied_expr.desc().nullslast(), student_created_expr.desc(), student_id_expr.desc())


def list_student_learning_records(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    product_id: int | None = None,
    certificate_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    learning_status: str | None = None,
    studied_start: str | None = None,
    studied_end: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List student certificate learning summaries with backend pagination."""
    query = _summary_base_query(
        db,
        current_user,
        keyword=keyword,
        product_id=product_id,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        learning_status=learning_status,
        studied_start=studied_start,
        studied_end=studied_end,
    )
    total = query.count()
    rows = _order_summary_query(query).offset((page - 1) * page_size).limit(page_size).all()
    return [_serialize_summary_row(row) for row in rows], total


def list_student_learning_lessons(
    db: Session,
    current_user: UnifiedUser,
    student_id: int,
    certificate_id: int,
    *,
    keyword: str | None = None,
    complete_status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List lesson-level learning details for one student and certificate."""
    visible_student_select = _visible_student_id_select(db, current_user, student_ids=[student_id])
    visible = db.execute(select(literal(1)).where(literal(student_id).in_(visible_student_select))).first()
    if visible is None:
        raise AppError("STUDENT-LEARNING-FORBIDDEN", "无权查看该学员学习记录", 403)
    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    certificate = db.query(Certificate).filter(Certificate.id == certificate_id, Certificate.is_deleted.is_(False)).first()
    if student is None or certificate is None:
        raise AppError("STUDENT-LEARNING-NOT-FOUND", "学员或证书不存在", 404)

    complete_flag = func.max(case((_record_complete_expr(), 1), else_=0))
    query = (
        db.query(
            EducationCourseLesson.id.label("lesson_id"),
            EducationCourseLesson.lesson_title.label("lesson_title"),
            EducationCourse.id.label("course_id"),
            EducationCourse.course_name.label("course_name"),
            EducationCourseChapter.id.label("chapter_id"),
            EducationCourseChapter.chapter_name.label("chapter_name"),
            func.coalesce(func.sum(_study_count_expr()), 0).label("study_count"),
            complete_flag.label("is_complete_watch"),
            func.coalesce(func.sum(EducationCourseStudyRecord.study_time_seconds), 0).label("study_time_seconds"),
            func.min(func.coalesce(EducationCourseStudyRecord.created_at, EducationCourseStudyRecord.last_studied_at)).label("first_studied_at"),
            func.max(EducationCourseStudyRecord.last_studied_at).label("last_studied_at"),
        )
        .join(EducationCourse, EducationCourse.id == EducationCourseStudyRecord.course_id)
        .join(EducationCourseChapter, EducationCourseChapter.id == EducationCourseStudyRecord.chapter_id)
        .join(EducationCourseLesson, EducationCourseLesson.id == EducationCourseStudyRecord.lesson_id)
        .filter(
            EducationCourseStudyRecord.student_id == student_id,
            EducationCourse.certificate_id == certificate_id,
            EducationCourseStudyRecord.is_deleted.is_(False),
            EducationCourse.is_deleted.is_(False),
            EducationCourseChapter.is_deleted.is_(False),
            EducationCourseLesson.is_deleted.is_(False),
        )
        .group_by(
            EducationCourseLesson.id,
            EducationCourseLesson.lesson_title,
            EducationCourseLesson.sort,
            EducationCourse.id,
            EducationCourse.course_name,
            EducationCourseChapter.id,
            EducationCourseChapter.chapter_name,
            EducationCourseChapter.sort,
        )
    )
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                EducationCourseLesson.lesson_title.ilike(like),
                EducationCourse.course_name.ilike(like),
                EducationCourseChapter.chapter_name.ilike(like),
            )
        )
    if complete_status == "COMPLETED":
        query = query.having(complete_flag > 0)
    elif complete_status == "UNCOMPLETED":
        query = query.having(complete_flag == 0)

    total = query.count()
    rows = (
        query.order_by(EducationCourse.course_name.asc(), EducationCourseChapter.sort.asc(), EducationCourseLesson.sort.asc(), EducationCourseLesson.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    set_audit_target("student_learning_record", f"{student_id}:{certificate_id}", f"{student.student_name}-{certificate.certificate_name}")
    set_audit_content(f"查看学员【{student.student_name}】证书【{certificate.certificate_name}】学习明细，共{total}条")
    return [
        {
            "lessonId": row.lesson_id,
            "lessonTitle": row.lesson_title,
            "courseId": row.course_id,
            "courseName": row.course_name,
            "chapterId": row.chapter_id,
            "chapterName": row.chapter_name,
            "studyCount": int(row.study_count or 0),
            "isCompleteWatch": bool(row.is_complete_watch),
            "studyTimeSeconds": int(row.study_time_seconds or 0),
            "firstStudiedAt": _serialize_timestamp(row.first_studied_at),
            "lastStudiedAt": _serialize_timestamp(row.last_studied_at),
        }
        for row in rows
    ], total


def _normalize_import_rows(rows: list[StudentLearningImportRowRequest]) -> list[dict[str, str]]:
    """Normalize frontend-parsed import rows before matching."""
    normalized_rows: list[dict[str, str]] = []
    for row in rows:
        name = _normalize_text(row.name)
        phone = _normalize_phone(_normalize_text(row.phone))
        id_card_no = _normalize_id_card(_normalize_text(row.id_card_no))
        if not any([name, phone, id_card_no]):
            continue
        normalized_rows.append({"rowNo": str(row.row_no), "name": name, "phone": phone, "idCardNo": id_card_no})
    if not normalized_rows:
        raise AppError("STUDENT-LEARNING-IMPORT-EMPTY", "导入数据为空，请至少填写一行学员信息", 400)
    return normalized_rows


def _visible_student_rows(db: Session, current_user: UnifiedUser) -> list[Student]:
    """Return all students visible to the current user for import matching."""
    visible_student_select = _visible_student_id_select(db, current_user)
    return db.query(Student).filter(Student.id.in_(visible_student_select), Student.is_deleted.is_(False)).all()


def _pick_match(candidates: list[Student]) -> tuple[str, str, Student | None]:
    """Convert candidate students into an import match status."""
    if len(candidates) == 1:
        return "MATCHED", "", candidates[0]
    if len(candidates) > 1:
        return "DUPLICATED", f"匹配到{len(candidates)}名学员，请补充更精确信息", None
    return "NOT_MATCHED", "未匹配到可见学员", None


def _match_import_row(row: dict[str, str], students: list[Student]) -> ImportRow:
    """Match one raw import row against visible students."""
    row_no = int(row["rowNo"])
    name = row["name"]
    phone = row["phone"]
    id_card_no = row["idCardNo"]
    if not phone and not id_card_no:
        return ImportRow(row_no=row_no, name=name, phone=phone, id_card_no=id_card_no, status="INVALID", reason="手机号和身份证号至少填写一项")

    matchers: list[list[Student]] = []
    if id_card_no:
        matchers.append([student for student in students if _normalize_id_card(student.id_card_no or "") == id_card_no])
    if phone:
        matchers.append([student for student in students if _normalize_phone(student.phone or "") == phone])
    if name and phone:
        matchers.append([student for student in students if student.student_name == name and _normalize_phone(student.phone or "") == phone])
    if name and id_card_no:
        matchers.append([student for student in students if student.student_name == name and _normalize_id_card(student.id_card_no or "") == id_card_no])

    status = "NOT_MATCHED"
    reason = "未匹配到可见学员"
    matched_student: Student | None = None
    for candidates in matchers:
        status, reason, matched_student = _pick_match(candidates)
        if status in {"MATCHED", "DUPLICATED"}:
            break

    return ImportRow(
        row_no=row_no,
        name=name,
        phone=phone,
        id_card_no=id_card_no,
        status=status,
        reason=reason,
        student_id=matched_student.id if matched_student else None,
        student_no=matched_student.student_no if matched_student else None,
        student_name=matched_student.student_name if matched_student else None,
        matched_phone=matched_student.phone if matched_student else None,
        matched_id_card_no=matched_student.id_card_no if matched_student else None,
    )


def preview_student_learning_import(db: Session, current_user: UnifiedUser, rows: list[StudentLearningImportRowRequest]) -> dict[str, Any]:
    """Return student matching preview rows from frontend-parsed import data."""
    raw_rows = _normalize_import_rows(rows)
    students = _visible_student_rows(db, current_user)
    items = [_match_import_row(row, students) for row in raw_rows]
    stats = {
        "total": len(items),
        "matchedCount": sum(1 for item in items if item.status == "MATCHED"),
        "notMatchedCount": sum(1 for item in items if item.status == "NOT_MATCHED"),
        "duplicatedCount": sum(1 for item in items if item.status == "DUPLICATED"),
        "invalidCount": sum(1 for item in items if item.status == "INVALID"),
    }
    set_audit_target("student_learning_import", "preview", "学习记录名单匹配")
    set_audit_content(
        f"学习记录名单匹配预览，共{stats['total']}行，匹配成功{stats['matchedCount']}行，异常{stats['notMatchedCount'] + stats['duplicatedCount'] + stats['invalidCount']}行"
    )
    return {
        "items": [
            {
                "rowNo": item.row_no,
                "name": item.name,
                "phone": item.phone,
                "idCardNo": item.id_card_no,
                "status": item.status,
                "reason": item.reason,
                "studentId": item.student_id,
                "studentNo": item.student_no,
                "studentName": item.student_name,
                "matchedPhone": item.matched_phone,
                "matchedIdCardNo": item.matched_id_card_no,
            }
            for item in items
        ],
        "stats": stats,
    }


def build_import_template_workbook() -> bytes:
    """Build the Excel import template for student learning export matching."""
    from openpyxl import Workbook

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "导入模板"
    worksheet.append(IMPORT_HEADERS)
    worksheet.append(["张三", "13800000000", "500000199001010000"])
    for column in ["A", "B", "C"]:
        worksheet.column_dimensions[column].width = 22
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _write_export_sheet(rows: list[dict[str, Any]]) -> bytes:
    """Build an Excel workbook for student learning summary export."""
    from openpyxl import Workbook

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "学习统计"
    headers = [
        "导入行号",
        "匹配状态",
        "异常原因",
        "姓名",
        "手机号",
        "身份证号",
        "学员编号",
        "证书",
        "总课时数",
        "已学课时数",
        "学习次数",
        "学习时长",
        "开始学习时间",
        "最后学习时间",
    ]
    worksheet.append(headers)
    for row in rows:
        worksheet.append(
            [
                row.get("importRowNo", ""),
                row.get("matchStatus", ""),
                row.get("matchReason", ""),
                row.get("studentName", ""),
                row.get("phone", ""),
                row.get("idCardNo", ""),
                row.get("studentNo", ""),
                row.get("certificateName", ""),
                row.get("totalLessonCount", 0),
                row.get("studiedLessonCount", 0),
                row.get("studyCount", 0),
                row.get("studyTimeText", ""),
                row.get("firstStudiedAt", ""),
                row.get("lastStudiedAt", ""),
            ]
        )
    widths = [12, 12, 30, 16, 18, 24, 18, 30, 12, 12, 12, 16, 22, 22]
    for index, width in enumerate(widths, start=1):
        worksheet.column_dimensions[chr(64 + index)].width = width
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _summary_export_rows(summary_rows: list[dict[str, Any]], import_row: ImportRow | None = None) -> list[dict[str, Any]]:
    """Convert summary rows into Excel row dictionaries."""
    rows: list[dict[str, Any]] = []
    for row in summary_rows:
        rows.append(
            {
                "importRowNo": import_row.row_no if import_row else "",
                "matchStatus": IMPORT_STATUS_LABELS.get(import_row.status, "") if import_row else "",
                "matchReason": import_row.reason if import_row else "",
                "studentName": row["studentName"],
                "phone": row["phone"],
                "idCardNo": row["idCardNo"],
                "studentNo": row["studentNo"],
                "certificateName": row["certificateName"],
                "totalLessonCount": row["totalLessonCount"],
                "studiedLessonCount": row["studiedLessonCount"],
                "studyCount": row["studyCount"],
                "studyTimeText": _duration_text(row["studyTimeSeconds"]),
                "firstStudiedAt": _format_datetime(row["firstStudiedAt"]),
                "lastStudiedAt": _format_datetime(row["lastStudiedAt"]),
            }
        )
    return rows


def export_student_learning_records(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    product_id: int | None = None,
    certificate_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    learning_status: str | None = None,
    studied_start: str | None = None,
    studied_end: str | None = None,
) -> bytes:
    """Export current learning summary filters as an Excel workbook."""
    query = _summary_base_query(
        db,
        current_user,
        keyword=keyword,
        product_id=product_id,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        learning_status=learning_status,
        studied_start=studied_start,
        studied_end=studied_end,
    )
    rows = _order_summary_query(query).limit(50000).all()
    payload = _summary_export_rows([_serialize_summary_row(row) for row in rows])
    set_audit_target("student_learning_record", "export", "学员学习记录导出")
    set_audit_content(f"导出学员学习记录统计，共{len(payload)}行")
    return _write_export_sheet(payload)


def export_student_learning_records_by_import(
    db: Session,
    current_user: UnifiedUser,
    rows: list[StudentLearningImportRowRequest],
    *,
    certificate_id: int | None = None,
) -> bytes:
    """Export learning summaries for students matched from frontend-parsed import data."""
    raw_rows = _normalize_import_rows(rows)
    students = _visible_student_rows(db, current_user)
    import_rows = [_match_import_row(row, students) for row in raw_rows]
    matched_ids = [item.student_id for item in import_rows if item.status == "MATCHED" and item.student_id is not None]
    summary_map: dict[int, list[dict[str, Any]]] = {}
    if matched_ids:
        query = _summary_base_query(db, current_user, certificate_id=certificate_id, student_ids=matched_ids)
        for row in query.order_by(Student.id.asc(), Certificate.certificate_name.asc()).all():
            summary = _serialize_summary_row(row)
            summary_map.setdefault(summary["studentId"], []).append(summary)

    export_rows: list[dict[str, Any]] = []
    for item in import_rows:
        if item.status != "MATCHED" or item.student_id is None:
            export_rows.append(
                {
                    "importRowNo": item.row_no,
                    "matchStatus": IMPORT_STATUS_LABELS.get(item.status, item.status),
                    "matchReason": item.reason,
                    "studentName": item.name,
                    "phone": item.phone,
                    "idCardNo": item.id_card_no,
                }
            )
            continue
        summaries = summary_map.get(item.student_id, [])
        if summaries:
            export_rows.extend(_summary_export_rows(summaries, item))
        else:
            export_rows.append(
                {
                    "importRowNo": item.row_no,
                    "matchStatus": IMPORT_STATUS_LABELS[item.status],
                    "matchReason": "该学员暂无证书学习数据",
                    "studentName": item.student_name or item.name,
                    "phone": item.matched_phone or item.phone,
                    "idCardNo": item.matched_id_card_no or item.id_card_no,
                    "studentNo": item.student_no or "",
                }
            )
    set_audit_target("student_learning_import", "export", "学习记录匹配结果导出")
    set_audit_content(f"按匹配名单导出学员学习统计，导入{len(import_rows)}行，导出{len(export_rows)}行")
    return _write_export_sheet(export_rows)
