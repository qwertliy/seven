from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.ai_grading_rules import AiGradingRuleSaveRequest
from app.services.ai_grading_rules import get_ai_grading_rules, save_ai_grading_rules


router = APIRouter(prefix="/mock-exams/ai-grading-rules")


@router.get("")
def get_ai_grading_rules_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:mock-exam:ai-grading-rule:view")),
):
    """Return the global mock-exam AI grading rules."""
    return success_response(get_ai_grading_rules(db), get_request_id())


@router.put("")
@audit_log(
    module="education",
    module_name="模拟考试",
    operation_type="UPDATE",
    action="education:mock-exam:ai-grading-rule:update",
    default_content="修改模拟考试AI评分规则",
)
def save_ai_grading_rules_route(
    payload: AiGradingRuleSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:mock-exam:ai-grading-rule:update")),
):
    """Validate and save the global mock-exam AI grading rules."""
    return success_response(
        save_ai_grading_rules(db, payload.model_dump(), current_user),
        get_request_id(),
    )
