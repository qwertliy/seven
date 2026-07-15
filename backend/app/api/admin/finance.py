import csv
from io import StringIO
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_any_permission, require_permission
from app.core.exceptions import AppError
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.crm import FinanceRefundProcessRequest
from app.schemas.admin_manage import (
    COrderFundLedgerApprovalSubmitRequest,
    COrderFundLedgerBatchApprovalSubmitRequest,
    FinanceFundLedgerAllocationRequest,
    FinanceInvoiceChannelApprovalSubmitRequest,
    FinanceFundLedgerIncomeCreateRequest,
    FinanceInvoiceContractApprovalSubmitRequest,
    FinanceInvoiceIssueRequest,
    FinanceMyInvoiceReissueRequest,
    FinanceInvoiceOnlineRedFlushRequest,
    FinanceInvoiceOrderApprovalSubmitRequest,
    FinanceInvoiceRedFlushRequest,
    FinanceInvoiceVoidRequest,
    FinanceProcessRequest,
    FinanceRebateApplicationCreateRequest,
    FinanceRebateApplicationSubmitRequest,
    FinanceReceivableBatchConfirmOrderTailRequest,
    FinanceReceivableConfirmIncomeRequest,
    FinanceSupplierExpenseApplicationSubmitRequest,
    FinanceSupplierExpensePayRequest,
    FinanceSupplierRefundConfirmRequest,
)
from app.services.badge_counts import get_admin_badge_counts
from app.services.c_order_refunds import (
    confirm_finance_refund_application,
    fail_finance_refund_application,
    get_finance_refund_application_detail,
    list_finance_refund_applications,
    retry_finance_refund_application,
)
from app.services.finance import (
    allocate_fund_ledger,
    batch_confirm_order_tail_receivables,
    create_finance_rebate_application,
    create_income_fund_ledger,
    export_finance_appraisal_fee_application_detail,
    export_finance_appraisal_fee_applications,
    get_finance_appraisal_fee_application_detail,
    get_finance_fund_ledger_detail,
    get_finance_invoice_application_detail,
    get_my_finance_invoice_application_detail,
    get_finance_rebate_application_detail,
    get_finance_receivable_detail,
    get_finance_supplier_expense_application_detail,
    confirm_receivable_income,
    list_fund_ledger_allocations,
    list_finance_invoice_applications,
    list_invoice_external_records,
    list_finance_invoice_channel_ledger_candidates,
    list_finance_invoice_contract_ledger_candidates,
    list_finance_invoice_order_candidates,
    list_matchable_fund_ledgers,
    list_receivable_match_ledgers,
    list_finance_rebate_application_candidates,
    list_finance_supplier_expense_application_candidates,
    list_finance_supplier_expense_applications,
    list_finance_appraisal_fee_applications,
    list_finance_fund_ledgers,
    list_finance_rebate_applications,
    list_finance_receivables,
    pay_finance_appraisal_fee_application,
    pay_finance_rebate_application,
    issue_finance_invoice_application,
    online_red_flush_finance_invoice_application,
    retry_auto_issue_finance_invoice_application,
    retry_auto_red_flush_finance_invoice_application,
    reissue_my_finance_invoice_application,
    sync_invoice_application_status,
    red_flush_finance_invoice_application,
    void_finance_invoice_application,
    submit_finance_invoice_channel_approval_request,
    submit_finance_invoice_contract_approval_request,
    submit_finance_invoice_order_approval_request,
    link_c_order_fund_ledger,
    batch_link_c_order_fund_ledger,
    submit_finance_supplier_expense_application_request,
    submit_finance_rebate_application,
    submit_finance_rebate_application_request,
)
from app.services.supplier_finance import (
    confirm_supplier_refund_receivable,
    export_finance_supplier_expense_detail,
    get_finance_supplier_expense_detail,
    list_finance_supplier_expenses,
    pay_finance_supplier_expense,
)

router = APIRouter()


def _csv_response(filename: str, rows: list[dict[str, object]]) -> Response:
    """Build a UTF-8 BOM CSV download response."""
    output = StringIO()
    headers = list(rows[0].keys()) if rows else ["提示"]
    writer = csv.DictWriter(output, fieldnames=headers)
    writer.writeheader()
    if rows:
        writer.writerows(rows)
    else:
        writer.writerow({"提示": "暂无数据"})
    encoded_filename = quote(filename)
    return Response(
        content="\ufeff" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
    )


@router.get("/finance/fund-ledgers")
def list_finance_fund_ledgers_route(
    keyword: str | None = Query(default=None),
    direction: str | None = Query(default=None),
    biz_type: str | None = Query(default=None, alias="bizType"),
    match_status: str | None = Query(default=None, alias="matchStatus"),
    occurred_at_start: str | None = Query(default=None, alias="occurredAtStart"),
    occurred_at_end: str | None = Query(default=None, alias="occurredAtEnd"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:fund-ledger:view")),
):
    """List finance fund ledger records."""
    items, total, stats = list_finance_fund_ledgers(
        db,
        current_user,
        keyword=keyword,
        direction=direction,
        biz_type=biz_type,
        match_status=match_status,
        occurred_at_start=occurred_at_start,
        occurred_at_end=occurred_at_end,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.post("/finance/fund-ledgers/income")
@audit_log(module="finance", module_name="财务管理", operation_type="CREATE", action="finance:fund-ledger:create-income", default_content="添加收款流水", is_sensitive=True)
def create_income_fund_ledger_route(
    payload: FinanceFundLedgerIncomeCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:fund-ledger:create-income")),
):
    """Create one manually entered income fund ledger."""
    return success_response(
        create_income_fund_ledger(
            db,
            current_user,
            receipt_account_id=payload.receipt_account_id,
            channel_id=payload.channel_id,
            amount=payload.amount,
            occurred_at=payload.occurred_at,
            counterparty_name=payload.counterparty_name,
            transaction_no=payload.transaction_no,
            source_no=payload.source_no,
            remark=payload.remark,
        ),
        get_request_id(),
        status_code=201,
    )


@router.get("/finance/fund-ledgers/matchable")
def list_matchable_fund_ledgers_route(
    receipt_account_id: int | None = Query(default=None, alias="receiptAccountId"),
    business_subject_id: int | None = Query(default=None, alias="businessSubjectId"),
    account_type: str | None = Query(default=None, alias="accountType"),
    channel_id: int | None = Query(default=None, alias="channelId"),
    keyword: str | None = Query(default=None),
    ledger_no: str | None = Query(default=None, alias="ledgerNo"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:fund-ledger:view")),
):
    """List income fund ledgers that still have available amount."""
    items, total = list_matchable_fund_ledgers(
        db,
        current_user,
        receipt_account_id=receipt_account_id,
        business_subject_id=business_subject_id,
        account_type=account_type,
        channel_id=channel_id,
        keyword=keyword,
        ledger_no=ledger_no,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/finance/fund-ledgers/{ledger_id}")
def get_finance_fund_ledger_detail_route(
    ledger_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:fund-ledger:detail")),
):
    """Get one finance fund ledger detail."""
    return success_response(get_finance_fund_ledger_detail(db, ledger_id, current_user), get_request_id())


@router.get("/finance/fund-ledgers/{ledger_id}/allocations")
def list_fund_ledger_allocations_route(
    ledger_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:fund-ledger:detail")),
):
    """List allocation records for one fund ledger."""
    return success_response(list_fund_ledger_allocations(db, ledger_id, current_user), get_request_id())


@router.post("/finance/fund-ledgers/{ledger_id}/allocations")
@audit_log(module="finance", module_name="财务管理", operation_type="CREATE", action="finance:fund-ledger:allocate", default_content="分配资金流水", is_sensitive=True)
def allocate_fund_ledger_route(
    ledger_id: int,
    payload: FinanceFundLedgerAllocationRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:fund-ledger:allocate")),
):
    """Allocate one fund ledger to a business target."""
    if payload.allocated_amount is None:
        raise AppError("FINANCE-ALLOC-AMOUNT-001", "分配金额必须大于0", 400)
    allocation = allocate_fund_ledger(
        db,
        ledger_id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        allocated_amount=payload.allocated_amount,
        current_user=current_user,
        remark=payload.remark,
    )
    return success_response({"id": allocation.id}, get_request_id(), status_code=201)


@router.get("/finance/invoice/candidates/orders")
def list_finance_invoice_order_candidates_route(
    keyword: str | None = Query(default=None),
    order_ids: list[int] | None = Query(default=None, alias="orderIds"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:invoice-apply")),
):
    """List order invoice candidates."""
    items, total = list_finance_invoice_order_candidates(db, current_user, keyword=keyword, order_ids=order_ids, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/finance/invoice/candidates/contracts/{contract_id}/fund-ledgers")
def list_finance_invoice_contract_ledger_candidates_route(
    contract_id: int,
    keyword: str | None = Query(default=None),
    only_available: bool = Query(default=True, alias="onlyAvailable"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract:invoice-apply")),
):
    """List contract ledger allocation invoice candidates."""
    items, total = list_finance_invoice_contract_ledger_candidates(
        db,
        contract_id,
        current_user,
        keyword=keyword,
        only_available=only_available,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/finance/invoice/candidates/channels/{channel_id}/fund-ledgers")
def list_finance_invoice_channel_ledger_candidates_route(
    channel_id: int,
    keyword: str | None = Query(default=None),
    only_available: bool = Query(default=True, alias="onlyAvailable"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:invoice-apply")),
):
    """List channel ledger invoice candidates."""
    items, total = list_finance_invoice_channel_ledger_candidates(
        db,
        channel_id,
        current_user,
        keyword=keyword,
        only_available=only_available,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/crm/c-deals/invoice-approval-requests")
@audit_log(module="finance", module_name="财务管理", operation_type="CREATE", action="crm:c-deal:invoice-apply", default_content="提交成交订单开票审批", is_sensitive=True)
def submit_finance_invoice_order_approval_request_route(
    payload: FinanceInvoiceOrderApprovalSubmitRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:invoice-apply")),
):
    """Submit an order invoice approval request."""
    return success_response(submit_finance_invoice_order_approval_request(db, payload, current_user), get_request_id(), status_code=201)


@router.post("/crm/c-deals/{order_id}/fund-ledger-links")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="crm:c-deal:fund-ledger-apply", default_content="关联订单流水", is_sensitive=True)
def link_c_order_fund_ledger_route(
    order_id: int,
    payload: COrderFundLedgerApprovalSubmitRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:fund-ledger-apply")),
):
    """Directly associate one C-end order with a fund ledger."""
    return success_response(
        link_c_order_fund_ledger(
            db,
            order_id,
            fund_ledger_id=payload.fund_ledger_id,
            current_user=current_user,
            remark=payload.remark,
        ),
        get_request_id(),
        status_code=201,
    )


@router.post("/crm/c-deals/{order_id}/fund-ledger-approval-requests")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="crm:c-deal:fund-ledger-apply", default_content="关联订单流水", is_sensitive=True)
def link_c_order_fund_ledger_compat_route(
    order_id: int,
    payload: COrderFundLedgerApprovalSubmitRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:fund-ledger-apply")),
):
    """Directly associate one C-end order with a fund ledger through the legacy path."""
    return success_response(
        link_c_order_fund_ledger(
            db,
            order_id,
            fund_ledger_id=payload.fund_ledger_id,
            current_user=current_user,
            remark=payload.remark,
        ),
        get_request_id(),
        status_code=201,
    )


@router.post("/crm/c-deals/fund-ledger-links/batch")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="crm:c-deal:fund-ledger-apply", default_content="批量关联订单流水", is_sensitive=True)
def batch_link_c_order_fund_ledger_route(
    payload: COrderFundLedgerBatchApprovalSubmitRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:fund-ledger-apply")),
):
    """Directly associate multiple C-end orders with one fund ledger."""
    return success_response(
        batch_link_c_order_fund_ledger(
            db,
            payload.order_ids,
            fund_ledger_id=payload.fund_ledger_id,
            current_user=current_user,
            remark=payload.remark,
        ),
        get_request_id(),
        status_code=201,
    )


@router.post("/crm/c-deals/fund-ledger-approval-requests/batch")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="crm:c-deal:fund-ledger-apply", default_content="批量关联订单流水", is_sensitive=True)
def batch_link_c_order_fund_ledger_compat_route(
    payload: COrderFundLedgerBatchApprovalSubmitRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:fund-ledger-apply")),
):
    """Directly associate multiple C-end orders through the legacy path."""
    return success_response(
        batch_link_c_order_fund_ledger(
            db,
            payload.order_ids,
            fund_ledger_id=payload.fund_ledger_id,
            current_user=current_user,
            remark=payload.remark,
        ),
        get_request_id(),
        status_code=201,
    )


@router.post("/crm/contracts/{contract_id}/invoice-approval-requests")
@audit_log(module="finance", module_name="财务管理", operation_type="CREATE", action="crm:contract:invoice-apply", default_content="提交渠道合同统一开票审批", is_sensitive=True)
def submit_finance_invoice_contract_approval_request_route(
    contract_id: int,
    payload: FinanceInvoiceContractApprovalSubmitRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract:invoice-apply")),
):
    """Submit a contract unified invoice approval request."""
    return success_response(submit_finance_invoice_contract_approval_request(db, contract_id, payload, current_user), get_request_id(), status_code=201)


@router.post("/system/order-channels/{channel_id}/invoice-approval-requests")
@audit_log(module="finance", module_name="财务管理", operation_type="CREATE", action="system:order-channel:invoice-apply", default_content="提交渠道统一开票审批", is_sensitive=True)
def submit_finance_invoice_channel_approval_request_route(
    channel_id: int,
    payload: FinanceInvoiceChannelApprovalSubmitRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:invoice-apply")),
):
    """Submit a channel unified invoice approval request."""
    return success_response(submit_finance_invoice_channel_approval_request(db, channel_id, payload, current_user), get_request_id(), status_code=201)


@router.get("/finance/invoice-applications")
def list_finance_invoice_applications_route(
    keyword: str | None = Query(default=None),
    source_type: str | None = Query(default=None, alias="sourceType"),
    status: str | None = Query(default=None),
    statuses: list[str] | None = Query(default=None),
    created_from: str | None = Query(default=None, alias="createdFrom"),
    created_to: str | None = Query(default=None, alias="createdTo"),
    created_at_start: str | None = Query(default=None, alias="createdAtStart"),
    created_at_end: str | None = Query(default=None, alias="createdAtEnd"),
    issued_at_start: str | None = Query(default=None, alias="issuedAtStart"),
    issued_at_end: str | None = Query(default=None, alias="issuedAtEnd"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:invoice-application:view")),
):
    """List finance invoice applications."""
    items, total, stats = list_finance_invoice_applications(
        db,
        current_user,
        keyword=keyword,
        source_type=source_type,
        status=status,
        statuses=statuses,
        created_from=created_from or created_at_start,
        created_to=created_to or created_at_end,
        issued_from=issued_at_start,
        issued_to=issued_at_end,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/finance/my-invoices")
def list_my_finance_invoice_applications_route(
    keyword: str | None = Query(default=None),
    source_type: str | None = Query(default=None, alias="sourceType"),
    status: str | None = Query(default=None),
    statuses: list[str] | None = Query(default=None),
    created_from: str | None = Query(default=None, alias="createdFrom"),
    created_to: str | None = Query(default=None, alias="createdTo"),
    created_at_start: str | None = Query(default=None, alias="createdAtStart"),
    created_at_end: str | None = Query(default=None, alias="createdAtEnd"),
    issued_at_start: str | None = Query(default=None, alias="issuedAtStart"),
    issued_at_end: str | None = Query(default=None, alias="issuedAtEnd"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List invoice applications submitted by the current user."""
    items, total, stats = list_finance_invoice_applications(
        db,
        current_user,
        keyword=keyword,
        source_type=source_type,
        status=status,
        statuses=statuses,
        created_from=created_from or created_at_start,
        created_to=created_to or created_at_end,
        issued_from=issued_at_start,
        issued_to=issued_at_end,
        mine=True,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/finance/my-invoices/{application_id}")
def get_my_finance_invoice_application_detail_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Get detail for an invoice application submitted by the current user."""
    return success_response(get_my_finance_invoice_application_detail(db, application_id, current_user), get_request_id())


@router.post("/finance/my-invoices/{application_id}/reissue")
@audit_log(module="finance", module_name="发票管理", operation_type="UPDATE", action="invoice:my-invoice:reissue", default_content="重开发票", is_sensitive=True)
def reissue_my_finance_invoice_application_route(
    application_id: int,
    payload: FinanceMyInvoiceReissueRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("invoice:my-invoice:reissue")),
):
    """Red-flush and reissue one invoice application submitted by the current user."""
    return success_response(reissue_my_finance_invoice_application(db, application_id, payload, current_user), get_request_id())


@router.get("/finance/invoice-applications/{application_id}")
def get_finance_invoice_application_detail_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:invoice-application:detail")),
):
    """Get finance invoice application detail."""
    return success_response(get_finance_invoice_application_detail(db, application_id, current_user), get_request_id())


@router.post("/finance/invoice-applications/{application_id}/issue")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:invoice-application:issue", default_content="确认开票", is_sensitive=True)
def issue_finance_invoice_application_route(
    application_id: int,
    payload: FinanceInvoiceIssueRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:invoice-application:issue")),
):
    """Confirm one invoice application as issued."""
    return success_response(issue_finance_invoice_application(db, application_id, payload, current_user), get_request_id())


@router.post("/finance/invoice-applications/{application_id}/retry-auto-issue")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:invoice-application:retry-auto-issue", default_content="重试自动开票", is_sensitive=True)
def retry_auto_issue_finance_invoice_application_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:invoice-application:retry-auto-issue")),
):
    """Retry one failed automatic invoice issue."""
    return success_response(retry_auto_issue_finance_invoice_application(db, application_id, current_user), get_request_id())


@router.post("/finance/invoice-applications/{application_id}/retry-auto-red-flush")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:invoice-application:retry-auto-red-flush", default_content="重试自动红冲", is_sensitive=True)
def retry_auto_red_flush_finance_invoice_application_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:invoice-application:retry-auto-red-flush")),
):
    """Retry one failed automatic red flush."""
    return success_response(retry_auto_red_flush_finance_invoice_application(db, application_id, current_user), get_request_id())


@router.post("/finance/invoice-applications/{application_id}/sync-status")
@audit_log(module="finance", module_name="财务管理", operation_type="SYNC", action="finance:invoice-application:sync-status", default_content="同步开票状态", is_sensitive=True)
def sync_invoice_application_status_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:invoice-application:sync-status")),
):
    """Synchronize one invoice application status."""
    return success_response(sync_invoice_application_status(db, application_id, current_user), get_request_id())


@router.get("/finance/invoice-applications/{application_id}/external-records")
@audit_log(module="finance", module_name="财务管理", operation_type="READ", action="finance:invoice-application:external-record", default_content="查看开票调用记录", is_sensitive=True)
def list_invoice_external_records_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:invoice-application:external-record")),
):
    """List invoice platform call records for one invoice application."""
    return success_response(list_invoice_external_records(db, application_id, current_user), get_request_id())


@router.post("/finance/invoice-applications/{application_id}/red-flush")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:invoice-application:red-flush", default_content="红冲发票", is_sensitive=True)
def red_flush_finance_invoice_application_route(
    application_id: int,
    payload: FinanceInvoiceRedFlushRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:invoice-application:red-flush")),
):
    """Red-flush one invoice application."""
    return success_response(red_flush_finance_invoice_application(db, application_id, payload, current_user), get_request_id())


@router.post("/finance/invoice-applications/{application_id}/online-red-flush")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:invoice-application:red-flush", default_content="发起线上红冲", is_sensitive=True)
def online_red_flush_finance_invoice_application_route(
    application_id: int,
    payload: FinanceInvoiceOnlineRedFlushRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:invoice-application:red-flush")),
):
    """Submit one invoice application to the online invoice platform for red-flush."""
    return success_response(online_red_flush_finance_invoice_application(db, application_id, payload, current_user), get_request_id())


@router.post("/finance/invoice-applications/{application_id}/void")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:invoice-application:void", default_content="作废发票", is_sensitive=True)
def void_finance_invoice_application_route(
    application_id: int,
    payload: FinanceInvoiceVoidRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:invoice-application:void")),
):
    """Void one invoice application."""
    return success_response(void_finance_invoice_application(db, application_id, payload, current_user), get_request_id())


@router.get("/finance/receivables")
def list_finance_receivables_route(
    keyword: str | None = Query(default=None),
    receivable_type: str | None = Query(default=None, alias="receivableType"),
    status: str | None = Query(default=None),
    order_id: int | None = Query(default=None, alias="orderId"),
    created_from: str | None = Query(default=None, alias="createdFrom"),
    created_to: str | None = Query(default=None, alias="createdTo"),
    created_at_start: str | None = Query(default=None, alias="createdAtStart"),
    created_at_end: str | None = Query(default=None, alias="createdAtEnd"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:receivable:view")),
):
    """List finance receivables."""
    items, total = list_finance_receivables(
        db,
        current_user,
        keyword=keyword,
        receivable_type=receivable_type,
        status=status,
        order_id=order_id,
        created_from=created_from or created_at_start,
        created_to=created_to or created_at_end,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/finance/receivables/{receivable_id}")
def get_finance_receivable_detail_route(
    receivable_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:receivable:detail")),
):
    """Get one finance receivable detail."""
    return success_response(get_finance_receivable_detail(db, receivable_id, current_user), get_request_id())


@router.get("/finance/receivables/{receivable_id}/match-ledgers")
def list_receivable_match_ledgers_route(
    receivable_id: int,
    keyword: str | None = Query(default=None),
    ledger_no: str | None = Query(default=None, alias="ledgerNo"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:receivable:confirm-income")),
):
    """List fund ledgers that can be matched to one receivable."""
    items, total = list_receivable_match_ledgers(db, receivable_id, current_user, keyword=keyword, ledger_no=ledger_no, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/finance/receivables/{receivable_id}/confirm-income")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:receivable:confirm-income", default_content="确认应收收入", is_sensitive=True)
def confirm_receivable_income_route(
    receivable_id: int,
    payload: FinanceReceivableConfirmIncomeRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:receivable:confirm-income")),
):
    """Confirm receivable income by matching one fund ledger."""
    return success_response(
        confirm_receivable_income(
            db,
            receivable_id,
            fund_ledger_id=payload.fund_ledger_id,
            settled_amount=payload.settled_amount,
            remark=payload.remark,
            current_user=current_user,
        ),
        get_request_id(),
    )


@router.post("/finance/receivables/batch-confirm-order-tail")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:receivable:confirm-income", default_content="批量关联订单尾款流水", is_sensitive=True)
def batch_confirm_order_tail_receivables_route(
    payload: FinanceReceivableBatchConfirmOrderTailRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:receivable:confirm-income")),
):
    """Confirm multiple partial order tail receivables with one fund ledger."""
    return success_response(
        batch_confirm_order_tail_receivables(
            db,
            order_ids=payload.order_ids,
            fund_ledger_id=payload.fund_ledger_id,
            remark=payload.remark,
            current_user=current_user,
        ),
        get_request_id(),
    )


@router.post("/finance/receivables/{receivable_id}/confirm-supplier-refund")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:supplier-refund-receivable:confirm", default_content="确认供应商退款", is_sensitive=True)
def confirm_supplier_refund_receivable_route(
    receivable_id: int,
    payload: FinanceSupplierRefundConfirmRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:supplier-refund-receivable:confirm")),
):
    """Confirm supplier refund receivable and continue student refund flow."""
    item, order, should_auto_refund = confirm_supplier_refund_receivable(
        db,
        receivable_id,
        current_user,
        actual_refund_amount=payload.actual_refund_amount,
        received_at=payload.received_at,
        payment_method=payload.payment_method,
        remark=payload.remark,
    )
    if should_auto_refund:
        from app.services.c_order_refunds import _execute_auto_refund

        _execute_auto_refund(db, item, current_user)
    db.commit()
    return success_response({"applicationId": item.id, "orderId": order.id, "refundStatus": item.refund_status}, get_request_id())


@router.get("/finance/payables/refund-applications")
def list_finance_refund_applications_route(
    keyword: str | None = Query(default=None),
    approval_status: str | None = Query(default=None, alias="approvalStatus"),
    refund_status: str | None = Query(default=None, alias="refundStatus"),
    only_approved: bool = Query(default=True, alias="onlyApproved"),
    created_at_start: str | None = Query(default=None, alias="createdAtStart"),
    created_at_end: str | None = Query(default=None, alias="createdAtEnd"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:refund-application:view")),
):
    """List finance refund applications."""
    items, total = list_finance_refund_applications(
        db,
        current_user,
        keyword=keyword,
        approval_status=approval_status,
        refund_status=refund_status,
        only_approved=only_approved,
        created_from=created_at_start,
        created_to=created_at_end,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/finance/payables/refund-applications/pending-count")
def count_pending_finance_refund_applications_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:refund-application:view")),
):
    """Count approved refund applications that need finance confirmation."""
    badge_counts = get_admin_badge_counts(db, current_user)
    return success_response({"count": badge_counts["financeRefundPendingCount"]}, get_request_id())


@router.get("/finance/payables/refund-applications/{application_id}")
def get_finance_refund_application_detail_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:refund-application:detail")),
):
    """Get finance refund application detail."""
    return success_response(get_finance_refund_application_detail(db, application_id, current_user), get_request_id())


@router.post("/finance/payables/refund-applications/{application_id}/confirm")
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


@router.post("/finance/payables/refund-applications/{application_id}/retry")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:refund-application:process", default_content="重试线上退费")
def retry_finance_refund_application_route(
    application_id: int,
    payload: FinanceRefundProcessRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:refund-application:process")),
):
    """Retry a failed online refund application."""
    payload = payload or FinanceRefundProcessRequest.model_validate({})
    return success_response(retry_finance_refund_application(db, application_id, payload.remark, current_user), get_request_id())


@router.post("/finance/payables/refund-applications/{application_id}/fail")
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


@router.get("/finance/payables/supplier-expenses")
def list_finance_supplier_expenses_route(
    keyword: str | None = Query(default=None),
    payment_status: str | None = Query(default=None, alias="paymentStatus"),
    paid_at_start: str | None = Query(default=None, alias="paidAtStart"),
    paid_at_end: str | None = Query(default=None, alias="paidAtEnd"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:supplier-expense:view")),
):
    """List supplier expenses."""
    items, total = list_finance_supplier_expenses(
        db,
        current_user,
        keyword=keyword,
        payment_status=payment_status,
        paid_from=paid_at_start,
        paid_to=paid_at_end,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/finance/payables/supplier-expense-applications/candidates")
def list_finance_supplier_expense_application_candidates_route(
    keyword: str | None = Query(default=None),
    supplier_id: int | None = Query(default=None, alias="supplierId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-order:supplier-expense-apply")),
):
    """List supplier expense candidate orders."""
    items, total = list_finance_supplier_expense_application_candidates(
        db,
        current_user,
        keyword=keyword,
        supplier_id=supplier_id,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/finance/payables/supplier-expense-applications/submit")
@audit_log(module="finance", module_name="财务管理", operation_type="CREATE", action="education:student-order:supplier-expense-apply", default_content="提交供应商支出申请")
def submit_finance_supplier_expense_application_request_route(
    payload: FinanceSupplierExpenseApplicationSubmitRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-order:supplier-expense-apply")),
):
    """Create supplier expense application and submit approval."""
    return success_response(submit_finance_supplier_expense_application_request(db, payload, current_user), get_request_id(), status_code=201)


@router.get("/finance/payables/supplier-expense-applications")
def list_finance_supplier_expense_applications_route(
    keyword: str | None = Query(default=None),
    approval_status: str | None = Query(default=None, alias="approvalStatus"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:supplier-expense-application:view")),
):
    """List supplier expense applications."""
    items, total = list_finance_supplier_expense_applications(
        db,
        current_user,
        keyword=keyword,
        approval_status=approval_status,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/finance/payables/supplier-expense-applications/{application_id}")
def get_finance_supplier_expense_application_detail_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:supplier-expense-application:detail")),
):
    """Get supplier expense application detail."""
    return success_response(get_finance_supplier_expense_application_detail(db, application_id, current_user), get_request_id())


@router.get("/finance/payables/supplier-expenses/{expense_id}")
def get_finance_supplier_expense_detail_route(
    expense_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:supplier-expense:detail")),
):
    """Get supplier expense detail."""
    return success_response(get_finance_supplier_expense_detail(db, expense_id, current_user), get_request_id())


@router.get("/finance/payables/supplier-expenses/{expense_id}/items/export-data")
@audit_log(module="finance", module_name="财务管理", operation_type="EXPORT", action="finance:supplier-expense:export", default_content="导出供应商支出明细", is_sensitive=True, record_query=True)
def export_finance_supplier_expense_detail_route(
    expense_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:supplier-expense:export")),
):
    """Return one supplier expense document's detail rows for frontend Excel export."""
    return success_response(export_finance_supplier_expense_detail(db, expense_id, current_user), get_request_id())


@router.post("/finance/payables/supplier-expenses/{expense_id}/pay")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:supplier-expense:pay", default_content="确认供应商付款", is_sensitive=True)
def pay_finance_supplier_expense_route(
    expense_id: int,
    payload: FinanceSupplierExpensePayRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:supplier-expense:pay")),
):
    """Confirm supplier expense payment."""
    payload = payload or FinanceSupplierExpensePayRequest.model_validate({})
    return success_response(
        pay_finance_supplier_expense(
            db,
            expense_id,
            current_user,
            actual_payable_amount=payload.actual_payable_amount,
            paid_at=payload.paid_at,
            payment_method=payload.payment_method,
            remark=payload.remark,
        ),
        get_request_id(),
    )


@router.get("/finance/special/refund-applications")
def list_finance_refund_applications_legacy_route(
    keyword: str | None = Query(default=None),
    approval_status: str | None = Query(default=None, alias="approvalStatus"),
    refund_status: str | None = Query(default=None, alias="refundStatus"),
    only_approved: bool = Query(default=True, alias="onlyApproved"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:refund-application:view")),
):
    """Legacy compatibility route for refund applications."""
    return list_finance_refund_applications_route(
        keyword=keyword,
        approval_status=approval_status,
        refund_status=refund_status,
        only_approved=only_approved,
        page=page,
        page_size=page_size,
        db=db,
        current_user=current_user,
    )


@router.get("/finance/payables/rebate-applications")
def list_finance_rebate_applications_route(
    keyword: str | None = Query(default=None),
    approval_status: str | None = Query(default=None, alias="approvalStatus"),
    payment_status: str | None = Query(default=None, alias="paymentStatus"),
    only_approved: bool = Query(default=True, alias="onlyApproved"),
    created_at_start: str | None = Query(default=None, alias="createdAtStart"),
    created_at_end: str | None = Query(default=None, alias="createdAtEnd"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:rebate-application:view")),
):
    """List finance rebate applications."""
    items, total = list_finance_rebate_applications(
        db,
        current_user,
        keyword=keyword,
        approval_status=approval_status,
        payment_status=payment_status,
        only_approved=only_approved,
        created_from=created_at_start,
        created_to=created_at_end,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/finance/payables/rebate-applications/candidates")
def list_finance_rebate_application_candidates_route(
    keyword: str | None = Query(default=None),
    month: str | None = Query(default=None),
    missing_channel: bool | None = Query(default=None, alias="missingChannel"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:rebate-application:view")),
):
    """List rebate candidate orders."""
    items, total = list_finance_rebate_application_candidates(
        db,
        current_user,
        keyword=keyword,
        month=month,
        missing_channel=missing_channel,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/finance/payables/rebate-applications")
@audit_log(module="finance", module_name="财务管理", operation_type="CREATE", action="finance:rebate-application:create", default_content="新增返费支出")
def create_finance_rebate_application_route(
    payload: FinanceRebateApplicationCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:rebate-application:create")),
):
    """Create one rebate application."""
    return success_response(create_finance_rebate_application(db, payload, current_user), get_request_id(), status_code=201)


@router.post("/finance/payables/rebate-applications/submit")
@audit_log(module="finance", module_name="财务管理", operation_type="CREATE", action="finance:rebate-application:submit", default_content="提交返费审批")
def submit_finance_rebate_application_request_route(
    payload: FinanceRebateApplicationSubmitRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:rebate-application:create")),
):
    """Create rebate application and submit approval in one step."""
    return success_response(submit_finance_rebate_application_request(db, payload, current_user), get_request_id(), status_code=201)


@router.post("/finance/payables/rebate-applications/{application_id}/submit")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:rebate-application:submit", default_content="提交返费审批")
def submit_finance_rebate_application_route(
    application_id: int,
    payload: FinanceProcessRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:rebate-application:submit")),
):
    """Submit one rebate application to approval."""
    payload = payload or FinanceProcessRequest.model_validate({})
    return success_response(submit_finance_rebate_application(db, application_id, current_user, payload.remark), get_request_id())


@router.post("/finance/payables/rebate-applications/{application_id}/pay")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:rebate-application:pay", default_content="确认返费付款")
def pay_finance_rebate_application_route(
    application_id: int,
    payload: FinanceProcessRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:rebate-application:pay")),
):
    """Mark one rebate application as paid."""
    payload = payload or FinanceProcessRequest.model_validate({})
    return success_response(pay_finance_rebate_application(db, application_id, current_user, payload.remark), get_request_id())


@router.get("/finance/payables/rebate-applications/{application_id}")
def get_finance_rebate_application_detail_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:rebate-application:view")),
):
    """Get finance rebate application detail."""
    return success_response(get_finance_rebate_application_detail(db, application_id, current_user), get_request_id())


@router.get("/finance/payables/appraisal-fee-applications")
def list_finance_appraisal_fee_applications_route(
    keyword: str | None = Query(default=None),
    approval_status: str | None = Query(default=None, alias="approvalStatus"),
    payment_status: str | None = Query(default=None, alias="paymentStatus"),
    created_at_start: str | None = Query(default=None, alias="createdAtStart"),
    created_at_end: str | None = Query(default=None, alias="createdAtEnd"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:appraisal-fee-application:view")),
):
    """List finance appraisal fee applications."""
    items, total = list_finance_appraisal_fee_applications(
        db,
        current_user,
        keyword=keyword,
        approval_status=approval_status,
        payment_status=payment_status,
        created_from=created_at_start,
        created_to=created_at_end,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/finance/payables/appraisal-fee-applications/export")
@audit_log(module="finance", module_name="财务管理", operation_type="EXPORT", action="finance:appraisal-fee-application:export", default_content="导出鉴定费支出列表", is_sensitive=True, record_query=True)
def export_finance_appraisal_fee_applications_route(
    keyword: str | None = Query(default=None),
    approval_status: str | None = Query(default=None, alias="approvalStatus"),
    payment_status: str | None = Query(default=None, alias="paymentStatus"),
    created_at_start: str | None = Query(default=None, alias="createdAtStart"),
    created_at_end: str | None = Query(default=None, alias="createdAtEnd"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:appraisal-fee-application:export")),
):
    """Export finance appraisal fee application detail rows."""
    rows, _ = export_finance_appraisal_fee_applications(
        db,
        current_user,
        keyword=keyword,
        approval_status=approval_status,
        payment_status=payment_status,
        created_from=created_at_start,
        created_to=created_at_end,
    )
    return _csv_response("鉴定费支出列表.csv", rows)


@router.get("/finance/payables/appraisal-fee-applications/{application_id}/items/export-data")
@audit_log(module="finance", module_name="财务管理", operation_type="EXPORT", action="finance:appraisal-fee-application:export", default_content="导出鉴定费支出明细", is_sensitive=True, record_query=True)
def export_finance_appraisal_fee_application_detail_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:appraisal-fee-application:export")),
):
    """Return one appraisal fee application's detail rows for frontend Excel export."""
    return success_response(export_finance_appraisal_fee_application_detail(db, application_id, current_user), get_request_id())


@router.post("/finance/payables/appraisal-fee-applications/{application_id}/pay")
@audit_log(module="finance", module_name="财务管理", operation_type="UPDATE", action="finance:appraisal-fee-application:pay", default_content="确认鉴定费付款", is_sensitive=True)
def pay_finance_appraisal_fee_application_route(
    application_id: int,
    payload: FinanceProcessRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:appraisal-fee-application:pay")),
):
    """Mark one appraisal fee application as paid."""
    payload = payload or FinanceProcessRequest.model_validate({})
    return success_response(pay_finance_appraisal_fee_application(db, application_id, current_user, payload.remark), get_request_id())


@router.get("/finance/payables/appraisal-fee-applications/{application_id}")
def get_finance_appraisal_fee_application_detail_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("finance:appraisal-fee-application:detail")),
):
    """Get finance appraisal fee application detail."""
    return success_response(get_finance_appraisal_fee_application_detail(db, application_id, current_user), get_request_id())
