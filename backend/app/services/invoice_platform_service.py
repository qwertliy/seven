from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.business import FinanceInvoiceAdjustmentRecord, FinanceInvoiceApplication


def execute_auto_issue(db: Session, application: FinanceInvoiceApplication, *, operator_id: int | None = None) -> Any:
    """Execute automatic invoice issue through Fapiaoyun."""
    from app.services.fapiaoyun_invoice import execute_auto_issue

    return execute_auto_issue(db, application, operator_id=operator_id)


def execute_auto_red_flush(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> Any:
    """Execute automatic red flush through Fapiaoyun."""
    from app.services.fapiaoyun_invoice import execute_auto_red_flush

    return execute_auto_red_flush(db, application, adjustment, operator_id=operator_id)


def sync_invoice_result(
    db: Session,
    application: FinanceInvoiceApplication,
    *,
    operator_id: int | None = None,
) -> Any:
    """Synchronize the Fapiaoyun blue invoice result."""
    from app.services.fapiaoyun_invoice import sync_invoice_result

    return sync_invoice_result(db, application, operator_id=operator_id)


def sync_red_flush_result(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> Any:
    """Synchronize the Fapiaoyun red flush result."""
    from app.services.fapiaoyun_invoice import sync_red_flush_result

    return sync_red_flush_result(db, application, adjustment, operator_id=operator_id)


def sync_red_invoice_number(
    db: Session,
    application: FinanceInvoiceApplication,
    adjustment: FinanceInvoiceAdjustmentRecord,
    *,
    operator_id: int | None = None,
) -> Any:
    """Synchronize the Fapiaoyun red invoice number."""
    from app.services.fapiaoyun_invoice import sync_red_invoice_number

    return sync_red_invoice_number(db, application, adjustment, operator_id=operator_id)


def handle_invoice_callback(db: Session, payload: dict[str, Any], verify_token: str | None) -> dict[str, Any]:
    """Handle a public Fapiaoyun invoice callback."""
    from app.services.fapiaoyun_invoice import handle_invoice_callback

    return handle_invoice_callback(db, payload, verify_token)
