"""Admin endpoints for the isolated new question bank center."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.models.new_question_bank import NewChapter, NewQuestion, NewQuestionBank, NewQuestionBankRule, NewSubject
from app.schemas.new_question_bank import NewBankSaveRequest, NewChapterSaveRequest, NewQuestionSaveRequest, NewRuleSaveRequest, NewSubjectSaveRequest
from app.services import new_question_bank as service

router = APIRouter(prefix="/new-question-bank", tags=["新题库中心"])


def _page(items: list[dict], total: int, page: int, page_size: int) -> dict:
    """Build the standard paginated response payload."""
    return {"items": items, "total": total, "page": page, "pageSize": page_size}


@router.get("/banks")
def list_banks_route(keyword: str | None = None, status: str | None = None, certificate_id: int | None = Query(None, alias="certificateId"), page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100, alias="pageSize"), db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:bank:view"))):
    """List isolated new question banks."""
    items, total = service.list_banks(db, keyword, status, page, page_size, certificate_id)
    return success_response(_page(items, total, page, page_size), get_request_id())


@router.get("/banks/{bank_id}")
def get_bank_route(bank_id: int, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:bank:view"))):
    """Return a question bank and its configured scope."""
    return success_response(service.get_bank(db, bank_id), get_request_id())


@router.post("/banks")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="new-question-bank:bank:create", default_content="新增新题库")
def create_bank_route(payload: NewBankSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:bank:create"))):
    """Create a new question bank."""
    return success_response(service.save_bank(db, payload, current_user.id), get_request_id(), status_code=201)


@router.put("/banks/{bank_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="new-question-bank:bank:update", default_content="修改新题库")
def update_bank_route(bank_id: int, payload: NewBankSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:bank:update"))):
    """Update a new question bank."""
    return success_response(service.save_bank(db, payload, current_user.id, bank_id), get_request_id())


@router.delete("/banks/{bank_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="new-question-bank:bank:delete", default_content="删除新题库")
def delete_bank_route(bank_id: int, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:bank:delete"))):
    """Delete a new question bank."""
    service.delete_item(db, NewQuestionBank, bank_id, "新题库", current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/subjects")
def list_subjects_route(keyword: str | None = None, certificate_id: int | None = Query(None, alias="certificateId"), active_only: bool = Query(False, alias="activeOnly"), page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100, alias="pageSize"), db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:subject:view"))):
    """List independent subjects."""
    items, total = service.list_subjects(db, keyword, page, page_size, certificate_id=certificate_id, active_only=active_only)
    return success_response(_page(items, total, page, page_size), get_request_id())


@router.post("/subjects")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="new-question-bank:subject:create", default_content="新增新科目")
def create_subject_route(payload: NewSubjectSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:subject:create"))):
    """Create a subject."""
    return success_response(service.save_subject(db, payload, current_user.id), get_request_id(), status_code=201)


@router.put("/subjects/{subject_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="new-question-bank:subject:update", default_content="修改新科目")
def update_subject_route(subject_id: int, payload: NewSubjectSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:subject:update"))):
    """Update a subject."""
    return success_response(service.save_subject(db, payload, current_user.id, subject_id), get_request_id())


@router.delete("/subjects/{subject_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="new-question-bank:subject:delete", default_content="删除新科目")
def delete_subject_route(subject_id: int, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:subject:delete"))):
    """Delete a subject."""
    service.delete_item(db, NewSubject, subject_id, "新科目", current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/chapters")
def list_chapters_route(subject_id: int | None = Query(None, alias="subjectId"), keyword: str | None = None, active_only: bool = Query(False, alias="activeOnly"), page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=500, alias="pageSize"), db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:subject:view"))):
    """List chapters."""
    items, total = service.list_chapters(db, subject_id, keyword, page, page_size, active_only=active_only)
    return success_response(_page(items, total, page, page_size), get_request_id())


@router.post("/chapters")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="new-question-bank:subject:create", default_content="新增新章节")
def create_chapter_route(payload: NewChapterSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:subject:create"))):
    """Create a chapter."""
    return success_response(service.save_chapter(db, payload, current_user.id), get_request_id(), status_code=201)


@router.put("/chapters/{chapter_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="new-question-bank:subject:update", default_content="修改新章节")
def update_chapter_route(chapter_id: int, payload: NewChapterSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:subject:update"))):
    """Update a chapter."""
    return success_response(service.save_chapter(db, payload, current_user.id, chapter_id), get_request_id())


@router.delete("/chapters/{chapter_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="new-question-bank:subject:delete", default_content="删除新章节")
def delete_chapter_route(chapter_id: int, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:subject:delete"))):
    """Delete a chapter."""
    service.delete_item(db, NewChapter, chapter_id, "新章节", current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/questions")
def list_questions_route(keyword: str | None = None, bank_id: int | None = Query(None, alias="bankId"), subject_id: int | None = Query(None, alias="subjectId"), chapter_id: int | None = Query(None, alias="chapterId"), page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=500, alias="pageSize"), db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:question:view"))):
    """List questions."""
    items, total = service.list_questions(db, keyword, bank_id, subject_id, chapter_id, page, page_size)
    return success_response(_page(items, total, page, page_size), get_request_id())


@router.get("/questions/{question_id}")
def get_question_route(question_id: int, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:question:view"))):
    """Return question detail."""
    return success_response(service.get_question(db, question_id), get_request_id())


@router.post("/questions")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="new-question-bank:question:create", default_content="新增新题目")
def create_question_route(payload: NewQuestionSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:question:create"))):
    """Create a question."""
    return success_response(service.save_question(db, payload, current_user.id), get_request_id(), status_code=201)


@router.put("/questions/{question_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="new-question-bank:question:update", default_content="修改新题目")
def update_question_route(question_id: int, payload: NewQuestionSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:question:update"))):
    """Update a question."""
    return success_response(service.save_question(db, payload, current_user.id, question_id), get_request_id())


@router.delete("/questions/{question_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="new-question-bank:question:delete", default_content="删除新题目")
def delete_question_route(question_id: int, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:question:delete"))):
    """Delete a question."""
    service.delete_item(db, NewQuestion, question_id, "新题目", current_user.id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/rules")
def list_rules_route(bank_id: int | None = Query(None, alias="bankId"), page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100, alias="pageSize"), db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:rule:view"))):
    """List question bank rules."""
    items, total = service.list_rules(db, bank_id, page, page_size)
    return success_response(_page(items, total, page, page_size), get_request_id())


@router.post("/rules")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="new-question-bank:rule:create", default_content="新增新题库规则")
def create_rule_route(payload: NewRuleSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:rule:create"))):
    """Create a question bank rule."""
    return success_response(service.save_rule(db, payload, current_user.id), get_request_id(), status_code=201)


@router.put("/rules/{rule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="new-question-bank:rule:update", default_content="修改新题库规则")
def update_rule_route(rule_id: int, payload: NewRuleSaveRequest, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:rule:update"))):
    """Update a question bank rule."""
    return success_response(service.save_rule(db, payload, current_user.id, rule_id), get_request_id())


@router.delete("/rules/{rule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="DELETE", action="new-question-bank:rule:delete", default_content="删除新题库规则")
def delete_rule_route(rule_id: int, db: Session = Depends(db_dependency), current_user: UnifiedUser = Depends(require_permission("new-question-bank:rule:delete"))):
    """Delete a question bank rule."""
    service.delete_item(db, NewQuestionBankRule, rule_id, "新题库规则", current_user.id)
    return success_response({"deleted": True}, get_request_id())
