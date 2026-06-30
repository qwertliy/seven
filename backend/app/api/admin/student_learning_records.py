from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.student_learning_records import StudentLearningImportExportRequest, StudentLearningImportRequest
from app.services.student_learning_records import (
    build_import_template_workbook,
    export_student_learning_records,
    export_student_learning_records_by_import,
    list_student_learning_lessons,
    list_student_learning_records,
    preview_student_learning_import,
)


router = APIRouter()


def _xlsx_response(content: bytes, filename: str) -> Response:
    """Build a downloadable xlsx response."""
    encoded_filename = quote(filename)
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
    )


@router.get("/student-learning-records")
def list_student_learning_records_route(
    keyword: str | None = Query(default=None, max_length=100),
    product_id: int | None = Query(default=None, alias="productId"),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    learning_status: str | None = Query(default=None, alias="learningStatus", max_length=32),
    studied_start: str | None = Query(default=None, alias="studiedStart", max_length=64),
    studied_end: str | None = Query(default=None, alias="studiedEnd", max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-learning-record:view")),
):
    """List student certificate learning summaries."""
    items, total = list_student_learning_records(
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
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/student-learning-records/{student_id}/certificates/{certificate_id}/lessons")
@audit_log(
    module="education",
    module_name="学员学习记录",
    operation_type="VIEW",
    action="education:student-learning-record:detail",
    default_content="查看学员学习明细",
    is_sensitive=True,
    record_query=True,
)
def list_student_learning_lessons_route(
    student_id: int,
    certificate_id: int,
    keyword: str | None = Query(default=None, max_length=100),
    complete_status: str | None = Query(default=None, alias="completeStatus", max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-learning-record:detail")),
):
    """List lesson learning details for one student certificate."""
    items, total = list_student_learning_lessons(
        db,
        current_user,
        student_id,
        certificate_id,
        keyword=keyword,
        complete_status=complete_status,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/student-learning-records/import-template")
@audit_log(
    module="education",
    module_name="学员学习记录",
    operation_type="EXPORT",
    action="education:student-learning-record:template",
    default_content="下载学员学习记录导入模板",
)
def download_student_learning_import_template_route(
    current_user: UnifiedUser = Depends(require_permission("education:student-learning-record:template")),
):
    """Download the student learning import template."""
    return _xlsx_response(build_import_template_workbook(), "学员学习记录导入模板.xlsx")


@router.post("/student-learning-records/import-preview")
@audit_log(
    module="education",
    module_name="学员学习记录",
    operation_type="IMPORT",
    action="education:student-learning-record:import",
    default_content="导入学员学习记录名单匹配预览",
    is_sensitive=True,
)
def preview_student_learning_import_route(
    payload: StudentLearningImportRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-learning-record:import")),
):
    """Preview student matching result for frontend-parsed import rows."""
    return success_response(preview_student_learning_import(db, current_user, payload.rows), get_request_id())


@router.post("/student-learning-records/import-export")
@audit_log(
    module="education",
    module_name="学员学习记录",
    operation_type="EXPORT",
    action="education:student-learning-record:export",
    default_content="按导入名单导出学员学习统计",
    is_sensitive=True,
)
def export_student_learning_import_route(
    payload: StudentLearningImportExportRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-learning-record:export")),
):
    """Export student learning summaries for frontend-parsed import rows."""
    content = export_student_learning_records_by_import(db, current_user, payload.rows, certificate_id=payload.certificate_id)
    return _xlsx_response(content, "学员学习情况统计表.xlsx")


@router.get("/student-learning-records/export")
@audit_log(
    module="education",
    module_name="学员学习记录",
    operation_type="EXPORT",
    action="education:student-learning-record:export",
    default_content="导出学员学习记录统计",
    is_sensitive=True,
    record_query=True,
)
def export_student_learning_records_route(
    keyword: str | None = Query(default=None, max_length=100),
    product_id: int | None = Query(default=None, alias="productId"),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    learning_status: str | None = Query(default=None, alias="learningStatus", max_length=32),
    studied_start: str | None = Query(default=None, alias="studiedStart", max_length=64),
    studied_end: str | None = Query(default=None, alias="studiedEnd", max_length=64),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-learning-record:export")),
):
    """Export student learning summaries by current filters."""
    content = export_student_learning_records(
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
    return _xlsx_response(content, "学员学习记录统计.xlsx")
