from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.crm import FinanceRefundProcessRequest
from app.services.badge_counts import get_admin_badge_counts
from app.services.c_order_refunds import (
    confirm_finance_refund_application,
    fail_finance_refund_application,
    get_finance_refund_application_detail,
    list_finance_refund_applications,
)

router = APIRouter()


@router.get("/finance/special/refund-applications")
def list_finance_refund_applications_route(
    keyword: str | None = Query(default=None),
    approval_status: str | None = Query(default=None, alias="approvalStatus"),
    refund_status: str | None = Query(default=None, alias="refundStatus"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:refund-application:menu")),
):
    """List finance refund applications."""
    items, total = list_finance_refund_applications(
        db,
        current_user,
        keyword=keyword,
        approval_status=approval_status,
        refund_status=refund_status,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/finance/special/refund-applications/pending-count")
def count_pending_finance_refund_applications_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:refund-application:menu")),
):
    """Count approved refund applications that need finance confirmation."""
    badge_counts = get_admin_badge_counts(db, current_user)
    return success_response({"count": badge_counts["financeRefundPendingCount"]}, get_request_id())


@router.get("/finance/special/refund-applications/{application_id}")
def get_finance_refund_application_detail_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:refund-application:detail")),
):
    """Get finance refund application detail."""
    return success_response(get_finance_refund_application_detail(db, application_id, current_user), get_request_id())


@router.post("/finance/special/refund-applications/{application_id}/confirm")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:refund-application:process", default_content="确认手动退费")
def confirm_finance_refund_application_route(
    application_id: int,
    payload: FinanceRefundProcessRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:refund-application:process")),
):
    """Confirm a manual refund application."""
    payload = payload or FinanceRefundProcessRequest.model_validate({})
    return success_response(confirm_finance_refund_application(db, application_id, payload.remark, current_user), get_request_id())


@router.post("/finance/special/refund-applications/{application_id}/fail")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:refund-application:process", default_content="标记退费失败")
def fail_finance_refund_application_route(
    application_id: int,
    payload: FinanceRefundProcessRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:refund-application:process")),
):
    """Mark a refund application as failed."""
    payload = payload or FinanceRefundProcessRequest.model_validate({})
    return success_response(fail_finance_refund_application(db, application_id, payload.remark, current_user), get_request_id())
