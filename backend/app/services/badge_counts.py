from sqlalchemy.orm import Session

from app.api.deps import _get_user_permission_codes
from app.models.auth import UnifiedUser
from app.services.ai_phone import count_unbound_ai_phone_employees
from app.services.approval_engine import count_my_pending_approval_tasks
from app.services.c_order_refunds import count_pending_finance_refund_applications
from app.services.finance import (
    count_pending_finance_appraisal_fee_applications,
    count_pending_finance_invoice_applications,
    count_pending_finance_rebate_applications,
)
from app.services.notifications import unread_notification_count
from app.services.student_todos import count_admin_pending_student_todos
from app.services.supplier_finance import count_pending_supplier_refund_receivables


def count_pending_ai_assistant_request_queue() -> int:
    """Return pending AI assistant request queue count for the prototype page."""
    return 18


def get_admin_badge_counts(db: Session, current_user: UnifiedUser) -> dict[str, int]:
    """Return global admin badge counts for the current user."""
    permission_codes = _get_user_permission_codes(db, current_user)

    approval_todo_count = 0
    if "approval:task" in permission_codes:
        approval_todo_count = count_my_pending_approval_tasks(db, current_user=current_user)

    finance_refund_pending_count = 0
    if "finance:refund-application:view" in permission_codes:
        finance_refund_pending_count = count_pending_finance_refund_applications(db, current_user)

    ai_phone_employee_unbound_count = 0
    if "ai-phone:employee:list" in permission_codes:
        ai_phone_employee_unbound_count = count_unbound_ai_phone_employees(db)

    finance_rebate_pending_count = 0
    if "finance:rebate-application:view" in permission_codes:
        finance_rebate_pending_count = count_pending_finance_rebate_applications(db, current_user)

    finance_appraisal_fee_pending_count = 0
    if "finance:appraisal-fee-application:view" in permission_codes:
        finance_appraisal_fee_pending_count = count_pending_finance_appraisal_fee_applications(db, current_user)

    finance_invoice_pending_count = 0
    if "finance:invoice-application:view" in permission_codes:
        finance_invoice_pending_count = count_pending_finance_invoice_applications(db, current_user)

    supplier_refund_receivable_pending_count = 0
    if "finance:supplier-refund-receivable:confirm" in permission_codes:
        supplier_refund_receivable_pending_count = count_pending_supplier_refund_receivables(db, current_user)

    student_todo_pending_count = 0
    if "education:student-todo:view" in permission_codes:
        student_todo_pending_count = count_admin_pending_student_todos(db, current_user)

    ai_assistant_request_queue_pending_count = 0
    if "ai-assistant:request-queue:menu" in permission_codes:
        ai_assistant_request_queue_pending_count = count_pending_ai_assistant_request_queue()

    return {
        "approvalTodoCount": approval_todo_count,
        "financeRefundPendingCount": finance_refund_pending_count,
        "financeRebatePendingCount": finance_rebate_pending_count,
        "financeAppraisalFeePendingCount": finance_appraisal_fee_pending_count,
        "financeInvoicePendingCount": finance_invoice_pending_count,
        "supplierRefundReceivablePendingCount": supplier_refund_receivable_pending_count,
        "studentTodoPendingCount": student_todo_pending_count,
        "unreadNotificationCount": unread_notification_count(db, current_user),
        "aiPhoneEmployeeUnboundCount": ai_phone_employee_unbound_count,
        "aiAssistantRequestQueuePendingCount": ai_assistant_request_queue_pending_count,
    }
