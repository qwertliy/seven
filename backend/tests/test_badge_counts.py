from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.deps import db_dependency, get_current_user
from app.main import app
import app.services.badge_counts as badge_counts_service


def test_admin_badge_counts_route_returns_aggregated_counts() -> None:
    client = TestClient(app)
    fake_user = SimpleNamespace(id=1)

    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[db_dependency] = lambda: object()
    original_permissions = badge_counts_service._get_user_permission_codes
    original_approval_count = badge_counts_service.count_my_pending_approval_tasks
    original_refund_count = badge_counts_service.count_pending_finance_refund_applications
    original_unread_count = badge_counts_service.unread_notification_count
    original_unbound_count = badge_counts_service.count_unbound_ai_phone_employees

    try:
        badge_counts_service._get_user_permission_codes = lambda db, current_user: {
            "approval:task",
            "finance:refund-application:menu",
            "ai-phone:employee:list",
        }
        badge_counts_service.count_my_pending_approval_tasks = lambda db, current_user: 7
        badge_counts_service.count_pending_finance_refund_applications = lambda db, current_user: 3
        badge_counts_service.unread_notification_count = lambda db, current_user: 11
        badge_counts_service.count_unbound_ai_phone_employees = lambda db: 5

        response = client.get("/api/admin/badge-counts")
    finally:
        app.dependency_overrides.clear()
        badge_counts_service._get_user_permission_codes = original_permissions
        badge_counts_service.count_my_pending_approval_tasks = original_approval_count
        badge_counts_service.count_pending_finance_refund_applications = original_refund_count
        badge_counts_service.unread_notification_count = original_unread_count
        badge_counts_service.count_unbound_ai_phone_employees = original_unbound_count

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"] == {
        "approvalTodoCount": 7,
        "financeRefundPendingCount": 3,
        "financeRebatePendingCount": 0,
        "financeAppraisalFeePendingCount": 0,
        "financeInvoicePendingCount": 0,
        "supplierRefundReceivablePendingCount": 0,
        "unreadNotificationCount": 11,
        "aiPhoneEmployeeUnboundCount": 5,
    }
