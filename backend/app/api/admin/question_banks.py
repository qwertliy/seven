from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_any_permission, require_permission
from app.core.operation_audit import audit_log, set_audit_content
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.question_banks import (
    ExamPaperRuleSaveRequest,
    ExamPaperSaveRequest,
    QuestionBankChapterSaveRequest,
    QuestionBankSaveRequest,
    QuestionBankSubjectSaveRequest,
    QuestionSaveRequest,
)
from app.schemas.certificates import StatusUpdateRequest
from app.services.question_banks import (
    create_exam_paper,
    create_exam_paper_rule,
    create_question,
    create_question_bank,
    create_question_bank_chapter,
    create_question_bank_subject,
    delete_exam_paper,
    delete_exam_paper_rule,
    delete_question,
    delete_question_bank,
    delete_question_bank_chapter,
    delete_question_bank_subject,
    get_exam_paper_detail,
    get_exam_paper_stats,
    get_question_bank_detail,
    get_question_detail,
    list_exam_paper_rules,
    list_exam_papers,
    list_question_bank_chapters,
    list_question_bank_subjects,
    list_question_bank_tree,
    list_question_banks,
    list_questions,
    update_exam_paper,
    validate_exam_paper,
    update_exam_paper_rule,
    update_question,
    update_question_bank,
    update_question_bank_status,
    update_question_bank_chapter,
    update_question_bank_subject,
)


router = APIRouter()


@router.get("/question-banks")
def list_question_banks_route(
    keyword: str | None = Query(default=None),
    bank_type: str | None = Query(default=None, alias="bankType"),
    status: str | None = Query(default=None),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    updated_after: str | None = Query(default=None, alias="updatedAfter"),
    updated_before: str | None = Query(default=None, alias="updatedBefore"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:view")),
):
    """List question banks with pagination."""
    items, total = list_question_banks(
        db,
        keyword=keyword,
        bank_type=bank_type,
        status=status,
        certificate_id=certificate_id,
        updated_after=updated_after,
        updated_before=updated_before,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/question-banks/tree")
def get_question_bank_tree_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission(
            "education:question-bank:view",
            "education:question-bank-subject:view",
            "education:question-bank-chapter:view",
        )
    ),
):
    """Return question bank tree data."""
    return success_response(list_question_bank_tree(db), get_request_id())


@router.get("/question-banks/{bank_id}")
def get_question_bank_detail_route(
    bank_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:view")),
):
    """Return one question bank detail payload."""
    return success_response(get_question_bank_detail(db, bank_id), get_request_id())


@router.post("/question-banks")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:question-bank:create", default_content="新增题库")
def create_question_bank_route(
    payload: QuestionBankSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:create")),
):
    """Create one question bank."""
    return success_response(create_question_bank(db, payload, operator_id=current_user.id), get_request_id(), status_code=201)


@router.put("/question-banks/{bank_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:question-bank:update", default_content="修改题库")
def update_question_bank_route(
    bank_id: int,
    payload: QuestionBankSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:update")),
):
    """Update one question bank."""
    return success_response(update_question_bank(db, bank_id, payload, operator_id=current_user.id), get_request_id())


@router.put("/question-banks/{bank_id}/status")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:question-bank:update-status", default_content="修改题库状态")
def update_question_bank_status_route(
    bank_id: int,
    payload: StatusUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:update")),
):
    """Update one question bank status."""
    return success_response(update_question_bank_status(db, bank_id, payload.status, operator_id=current_user.id), get_request_id())


@router.delete("/question-banks/{bank_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:question-bank:delete", default_content="删除题库")
def delete_question_bank_route(
    bank_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:delete")),
):
    """Soft delete one question bank."""
    delete_question_bank(db, bank_id, operator_id=current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/question-banks/{bank_id}/subjects")
def list_question_bank_subjects_route(
    bank_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission(
            "education:question-bank:view",
            "education:question-bank-subject:view",
            "education:question-bank-chapter:view",
        )
    ),
):
    """List subjects under one question bank."""
    return success_response(list_question_bank_subjects(db, bank_id), get_request_id())


@router.post("/question-banks/{bank_id}/subjects")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:question-bank:subject:create", default_content="新增科目")
def create_question_bank_subject_route(
    bank_id: int,
    payload: QuestionBankSubjectSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:subject:create")),
):
    """Create one subject under a question bank."""
    return success_response(create_question_bank_subject(db, bank_id, payload, operator_id=current_user.id), get_request_id(), status_code=201)


@router.put("/question-bank-subjects/{subject_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:question-bank:subject:update", default_content="修改科目")
def update_question_bank_subject_route(
    subject_id: int,
    payload: QuestionBankSubjectSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:subject:update")),
):
    """Update one subject."""
    return success_response(update_question_bank_subject(db, subject_id, payload, operator_id=current_user.id), get_request_id())


@router.delete("/question-bank-subjects/{subject_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:question-bank:subject:delete", default_content="删除科目")
def delete_question_bank_subject_route(
    subject_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:subject:delete")),
):
    """Soft delete one subject."""
    delete_question_bank_subject(db, subject_id, operator_id=current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/question-bank-subjects/{subject_id}/chapters")
def list_question_bank_chapters_route(
    subject_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission(
            "education:question-bank:view",
            "education:question-bank-chapter:view",
        )
    ),
):
    """List chapters under one subject."""
    return success_response(list_question_bank_chapters(db, subject_id), get_request_id())


@router.post("/question-banks/{bank_id}/chapters")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:question-bank:chapter:create", default_content="新增章节")
def create_question_bank_chapter_route(
    bank_id: int,
    payload: QuestionBankChapterSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:chapter:create")),
):
    """Create one chapter under a subject."""
    return success_response(create_question_bank_chapter(db, bank_id, payload, operator_id=current_user.id), get_request_id(), status_code=201)


@router.put("/question-bank-chapters/{chapter_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:question-bank:chapter:update", default_content="修改章节")
def update_question_bank_chapter_route(
    chapter_id: int,
    payload: QuestionBankChapterSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:chapter:update")),
):
    """Update one chapter."""
    return success_response(update_question_bank_chapter(db, chapter_id, payload, operator_id=current_user.id), get_request_id())


@router.delete("/question-bank-chapters/{chapter_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:question-bank:chapter:delete", default_content="删除章节")
def delete_question_bank_chapter_route(
    chapter_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:chapter:delete")),
):
    """Soft delete one chapter."""
    delete_question_bank_chapter(db, chapter_id, operator_id=current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/questions")
def list_questions_route(
    keyword: str | None = Query(default=None),
    bank_id: int | None = Query(default=None, alias="bankId"),
    subject_id: int | None = Query(default=None, alias="subjectId"),
    chapter_id: int | None = Query(default=None, alias="chapterId"),
    question_type: str | None = Query(default=None, alias="questionType"),
    status: str | None = Query(default=None),
    is_sprint: bool | None = Query(default=None, alias="isSprint"),
    is_exam_enabled: bool | None = Query(default=None, alias="isExamEnabled"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:view")),
):
    """List questions with pagination and filters."""
    items, total = list_questions(
        db,
        keyword=keyword,
        bank_id=bank_id,
        subject_id=subject_id,
        chapter_id=chapter_id,
        question_type=question_type,
        status=status,
        is_sprint=is_sprint,
        is_exam_enabled=is_exam_enabled,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/questions/{question_id}")
def get_question_detail_route(
    question_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:view")),
):
    """Return one question detail payload."""
    return success_response(get_question_detail(db, question_id), get_request_id())


@router.post("/questions")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:question-bank:question:create", default_content="新增题目")
def create_question_route(
    payload: QuestionSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:question:create")),
):
    """Create one question."""
    return success_response(create_question(db, payload, operator_id=current_user.id), get_request_id(), status_code=201)


@router.put("/questions/{question_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:question-bank:question:update", default_content="修改题目")
def update_question_route(
    question_id: int,
    payload: QuestionSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:question:update")),
):
    """Update one question."""
    return success_response(update_question(db, question_id, payload, operator_id=current_user.id), get_request_id())


@router.delete("/questions/{question_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:question-bank:question:delete", default_content="删除题目")
def delete_question_route(
    question_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:question-bank:question:delete")),
):
    """Soft delete one question."""
    delete_question(db, question_id, operator_id=current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/exam-paper-rules")
def list_exam_paper_rules_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("education:question-bank:exam-rule:view", "education:exam-paper:view")),
):
    """List exam paper rules with pagination."""
    items, total = list_exam_paper_rules(db, keyword=keyword, status=status, certificate_id=certificate_id, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/exam-paper-rules")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:question-bank:exam-rule:create", default_content="新增随机组卷规则")
def create_exam_paper_rule_route(
    payload: ExamPaperRuleSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("education:question-bank:exam-rule:create", "education:exam-paper:rule:create")),
):
    """Create one exam paper rule."""
    return success_response(create_exam_paper_rule(db, payload, operator_id=current_user.id), get_request_id(), status_code=201)


@router.put("/exam-paper-rules/{rule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:question-bank:exam-rule:update", default_content="修改随机组卷规则")
def update_exam_paper_rule_route(
    rule_id: int,
    payload: ExamPaperRuleSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("education:question-bank:exam-rule:update", "education:exam-paper:rule:update")),
):
    """Update one exam paper rule."""
    return success_response(update_exam_paper_rule(db, rule_id, payload, operator_id=current_user.id), get_request_id())


@router.delete("/exam-paper-rules/{rule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:question-bank:exam-rule:delete", default_content="删除随机组卷规则")
def delete_exam_paper_rule_route(
    rule_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("education:question-bank:exam-rule:delete", "education:exam-paper:rule:delete")),
):
    """Soft delete one exam paper rule."""
    delete_exam_paper_rule(db, rule_id, operator_id=current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/exam-papers")
def list_exam_papers_route(
    keyword: str | None = Query(default=None),
    bank_id: int | None = Query(default=None, alias="bankId"),
    status: str | None = Query(default=None),
    paper_type: str | None = Query(default=None, alias="paperType"),
    paper_year: str | None = Query(default=None, alias="paperYear"),
    direction: str | None = Query(default=None),
    validation_status: str | None = Query(default=None, alias="validationStatus"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-paper:view")),
):
    """List exam papers with pagination."""
    items, total = list_exam_papers(
        db,
        keyword=keyword,
        bank_id=bank_id,
        status=status,
        paper_type=paper_type,
        paper_year=paper_year,
        direction=direction,
        validation_status=validation_status,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/exam-papers/stats")
def exam_paper_stats_route(
    keyword: str | None = Query(default=None),
    bank_id: int | None = Query(default=None, alias="bankId"),
    status: str | None = Query(default=None),
    paper_type: str | None = Query(default=None, alias="paperType"),
    paper_year: str | None = Query(default=None, alias="paperYear"),
    direction: str | None = Query(default=None),
    validation_status: str | None = Query(default=None, alias="validationStatus"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-paper:view")),
):
    """Return summary counts for the filtered exam-paper table."""
    return success_response(
        get_exam_paper_stats(
            db,
            keyword=keyword,
            bank_id=bank_id,
            status=status,
            paper_type=paper_type,
            paper_year=paper_year,
            direction=direction,
            validation_status=validation_status,
        ),
        get_request_id(),
    )


@router.get("/exam-papers/export")
@audit_log(module="education", module_name="课程与练考", operation_type="EXPORT", action="education:exam-paper:export", default_content="导出真题清单", record_query=True)
def export_exam_papers_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    paper_year: str | None = Query(default=None, alias="paperYear"),
    direction: str | None = Query(default=None),
    validation_status: str | None = Query(default=None, alias="validationStatus"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-paper:export")),
):
    """Return the filtered true-paper rows used by the audited CSV export."""
    items, total = list_exam_papers(
        db,
        keyword=keyword,
        status=status,
        paper_type="FIXED",
        paper_year=paper_year,
        direction=direction,
        validation_status=validation_status,
        page=1,
        page_size=5000,
    )
    set_audit_content(f"导出真题清单，共{total}条")
    return success_response({"items": items, "total": total}, get_request_id())


@router.get("/exam-papers/{paper_id}")
def get_exam_paper_detail_route(
    paper_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-paper:view")),
):
    """Return one exam paper detail payload."""
    return success_response(get_exam_paper_detail(db, paper_id), get_request_id())


@router.post("/exam-papers")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:exam-paper:create", default_content="新增试卷")
def create_exam_paper_route(
    payload: ExamPaperSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("education:exam-paper:create", "education:exam-paper:import")),
):
    """Create one exam paper."""
    return success_response(create_exam_paper(db, payload, operator_id=current_user.id), get_request_id(), status_code=201)


@router.put("/exam-papers/{paper_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:exam-paper:update", default_content="修改试卷")
def update_exam_paper_route(
    paper_id: int,
    payload: ExamPaperSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-paper:update")),
):
    """Update one exam paper."""
    return success_response(update_exam_paper(db, paper_id, payload, operator_id=current_user.id), get_request_id())


@router.post("/exam-papers/{paper_id}/validate")
@audit_log(module="education", module_name="课程与练考", operation_type="UPDATE", action="education:exam-paper:validate", default_content="校验真题")
def validate_exam_paper_route(
    paper_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-paper:validate")),
):
    """Persist the true-paper validation result."""
    return success_response(validate_exam_paper(db, paper_id, operator_id=current_user.id), get_request_id())


@router.delete("/exam-papers/{paper_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="education:exam-paper:delete", default_content="删除试卷")
def delete_exam_paper_route(
    paper_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-paper:delete")),
):
    """Soft delete one exam paper."""
    delete_exam_paper(db, paper_id, operator_id=current_user.id)
    return success_response({"deleted": True}, get_request_id())
