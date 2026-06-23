from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.auth import UnifiedUser
from app.models.business import FinanceInvoiceAdjustmentRecord, FinanceInvoiceApplication
from app.services.invoice_platform import InvoicePlatformName, get_invoice_platform_name


def execute_auto_issue(db: Session, application: FinanceInvoiceApplication, *, operator_id: int | None = None) -> Any:
    """Execute automatic invoice issue on the active platform."""
    if get_invoice_platform_name() == InvoicePlatformName.FAPIAOYUN:
        from app.services.fapiaoyun_invoice import execute_auto_issue

        return execute_auto_issue(db, application, operator_id=operator_id)
    from app.services.baiwang_invoice import execute_auto_issue

    return execute_auto_issue(db, application, operator_id=operator_id)


def execute_auto_red_flush(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> Any:
    """Execute automatic red flush on the active platform."""
    if get_invoice_platform_name() == InvoicePlatformName.FAPIAOYUN:
        from app.services.fapiaoyun_invoice import execute_auto_red_flush

        return execute_auto_red_flush(db, application, adjustment, operator_id=operator_id)
    from app.services.baiwang_invoice import execute_auto_red_flush

    return execute_auto_red_flush(db, application, adjustment, operator_id=operator_id)


def sync_invoice_result(
    db: Session,
    application: FinanceInvoiceApplication,
    *,
    operator_id: int | None = None,
) -> Any:
    """Synchronize the active platform's blue invoice result."""
    if get_invoice_platform_name() == InvoicePlatformName.FAPIAOYUN:
        from app.services.fapiaoyun_invoice import sync_invoice_result

        return sync_invoice_result(db, application, operator_id=operator_id)
    from app.services.baiwang_invoice import sync_invoice_result

    return sync_invoice_result(db, application, operator_id=operator_id)


def sync_red_flush_result(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> Any:
    """Synchronize the active platform's red flush result."""
    if get_invoice_platform_name() == InvoicePlatformName.FAPIAOYUN:
        from app.services.fapiaoyun_invoice import sync_red_flush_result

        return sync_red_flush_result(db, application, adjustment, operator_id=operator_id)
    from app.services.baiwang_invoice import sync_red_flush_result

    return sync_red_flush_result(db, application, adjustment, operator_id=operator_id)


def sync_red_invoice_number(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> Any:
    """Synchronize the red invoice number on the active platform."""
    if get_invoice_platform_name() == InvoicePlatformName.FAPIAOYUN:
        from app.services.fapiaoyun_invoice import sync_red_invoice_number

        return sync_red_invoice_number(db, application, adjustment, operator_id=operator_id)
    from app.services.baiwang_invoice import sync_red_invoice_number

    return sync_red_invoice_number(db, application, adjustment, operator_id=operator_id)


def handle_invoice_callback(db: Session, payload: dict[str, Any], verify_token: str | None) -> dict[str, Any]:
    """Handle a public invoice callback on the active platform."""
    if get_invoice_platform_name() == InvoicePlatformName.FAPIAOYUN:
        from app.services.fapiaoyun_invoice import handle_invoice_callback

        return handle_invoice_callback(db, payload, verify_token)
    from app.services.baiwang_invoice import handle_baiwang_invoice_callback

    return handle_baiwang_invoice_callback(db, payload, verify_token)

