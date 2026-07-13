import csv
from io import StringIO
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_any_permission, require_operation_data_scope, require_permission
from app.core.exceptions import AppError
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.models.business import Contract, EnterpriseContact, Opportunity
from app.schemas.crm import (
    BiddingLibraryCreateRequest,
    BiddingLibraryFromBiddingRequest,
    BiddingLibraryUpdateRequest,
    BusinessEnrollmentStatisticSyncRequest,
    BusinessReportWorkTypeSettingsUpdateRequest,
    BusinessEnrollmentReportExportRequest,
    ContractCreateRequest,
    ContractEntityPayload,
    ContractUpdateRequest,
    CCustomerCreateRequest,
    CCustomerUpdateRequest,
    CCrmAiPhoneSyncRequest,
    CConfirmDealRequest,
    CDealImportRequest,
    CContractTemplateSaveRequest,
    CContractTemplateVariableRequest,
    CLeadAssignRequest,
    CLeadBatchAssignRequest,
    CLeadBatchClaimRequest,
    CLeadBatchReleaseRequest,
    CLeadCreateRequest,
    CLeadReleaseRequest,
    CLeadReminderUpdateRequest,
    CLeadStageUpdateRequest,
    CLeadUpdateRequest,
    COrderProductChangeFundLedgerConfirmRequest,
    COrderProductChangeApplicationCreateRequest,
    COrderSkuPurchaseCreateRequest,
    COrderStudentReplacementApplicationCreateRequest,
    COrderRefundApplicationBatchCreateRequest,
    COrderRefundApplicationCreateRequest,
    COrderCancelRequest,
    CPaymentRecordCreateRequest,
    CrmLeadRuleUpdateRequest,
    EnterpriseContactCreateRequest,
    EnterpriseContactUpdateRequest,
    EnterpriseCreateRequest,
    EnterpriseUpdateRequest,
    FieldDefinitionCreateRequest,
    FieldDefinitionUpdateRequest,
    FieldOptionCreateRequest,
    FieldOptionSortRequest,
    FieldOptionUpdateRequest,
    FollowRecordCreateRequest,
    OpportunityBiddingCreateRequest,
    OpportunityBiddingUpdateRequest,
    OpportunityContactCreateRequest,
    OpportunityContactUpdateRequest,
    OpportunityIntelligenceRecordCreateRequest,
    OpportunityIntelligenceRecordUpdateRequest,
    OpportunityCreateRequest,
    OpportunityStageChangeRequest,
    OpportunityUpdateRequest,
    ProjectCreateRequest,
    ProjectStageChangeRequest,
    ProjectUpdateRequest,
    RecruitmentTargetSaveRequest,
    SystemReceiptAccountCreateRequest,
    SystemReceiptAccountStatusRequest,
    SystemReceiptAccountUpdateRequest,
    SystemTagCreateRequest,
    SystemTagGroupCreateRequest,
    SystemTagGroupStatusRequest,
    SystemTagGroupUpdateRequest,
    SystemTagUpdateRequest,
)
from app.schemas.admin_manage import FinanceFundLedgerAllocationRequest, SystemInvoiceSubjectsUpdateRequest
from app.schemas.admin_manage import SystemBusinessSubjectSaveRequest, SystemBusinessSubjectStatusRequest
from app.schemas.admin_manage import SystemPaymentChannelConfigSaveRequest, SystemPaymentChannelConfigStatusRequest
from app.schemas.chinaums_pay import ChinaumsBatchBillQrCodeCreateRequest, ChinaumsBillQrCodeCreateRequest, ChinaumsPaymentSyncRequest, ChinaumsRefundRequest
from app.services.crm_c import (
    add_c_contract_template_variable,
    assign_c_lead,
    batch_assign_c_leads,
    batch_claim_c_leads,
    batch_release_c_leads,
    build_c_contract_pdf_download,
    claim_c_lead,
    create_c_customer,
    create_c_lead,
    create_c_payment_record,
    create_c_order_sku_purchase,
    create_c_contract_template,
    create_customer_follow_record,
    create_field_definition,
    create_field_option,
    create_receipt_account,
    create_tag,
    create_tag_group,
    delete_field_option,
    create_lead_follow_record,
    export_c_customers,
    export_c_leads,
    export_c_orders,
    get_c_customer_detail,
    get_c_contract_detail,
    get_c_lead_detail,
    get_default_c_contract_template,
    get_crm_lead_rule,
    list_c_customers,
    list_c_contracts,
    list_c_contract_templates,
    list_c_contract_template_options,
    list_c_contract_template_variable_fields,
    list_c_contract_template_variables,
    list_c_contract_template_versions,
    list_c_follow_records,
    list_c_follow_reminders,
    list_c_deal_product_options,
    list_c_leads,
    list_c_crm_meta_options,
    list_c_orders,
    get_c_order_detail,
    list_c_order_approval_history,
    list_c_order_ledger_records,
    list_c_order_refund_history,
    list_c_payment_records,
    match_c_deal_student,
    list_field_definitions,
    list_field_option_groups,
    list_receipt_account_options,
    list_receipt_accounts,
    list_tag_options,
    list_tag_groups,
    list_tags,
    list_lead_assignment_records,
    record_c_contract_download,
    release_c_lead,
    confirm_c_deal,
    initiate_c_contract_signing,
    cancel_c_order,
    simulate_c_order_payment,
    sort_field_options,
    sync_c_customers_to_ai_phone,
    sync_c_leads_to_ai_phone,
    update_c_customer,
    update_default_c_contract_template,
    update_c_contract_template,
    set_default_c_contract_template,
    update_c_lead,
    update_lead_stage,
    update_lead_reminder,
    update_crm_lead_rule,
    update_field_definition,
    update_field_option,
    update_receipt_account,
    update_receipt_account_status,
    update_tag,
    update_tag_group,
    update_tag_group_status,
    serialize_c_customer,
    serialize_c_lead,
)
from app.services.business_report_export import export_business_enrollment_report
from app.services.business_reports import (
    get_business_enrollment_report,
    get_business_report_work_type_settings,
    sync_business_enrollment_statistics,
    update_business_report_work_type_settings,
)
from app.services.recruitment_targets import get_recruitment_targets, save_recruitment_targets
from app.services.chinaums_pay import (
    check_chinaums_payment_qrcode_support,
    create_appraisal_fee_advance_payment_qrcode,
    create_batch_chinaums_payment_qrcode,
    create_chinaums_payment_qrcode,
    get_appraisal_fee_advance_payment_status,
    get_chinaums_payment_status,
    refund_chinaums_payment,
    refresh_chinaums_payment_qrcode,
    simulate_appraisal_fee_advance_payment,
    sync_appraisal_fee_advance_payment_status,
    sync_chinaums_payment_status,
)
from app.services.crm_c import (
    get_c_order_hanlian_sync_log_detail,
    get_paid_order_hanlian_sync_log,
    list_c_order_hanlian_sync_logs,
    refresh_c_order_hanlian_sync,
    refresh_paid_order_hanlian_sync,
)
from app.services.c_deal_import import build_c_deal_import_template_workbook, import_c_deals
from app.services.c_order_refunds import batch_create_c_order_refund_applications, create_c_order_refund_application, get_c_order_refundable
from app.services.c_order_product_changes import (
    create_c_order_product_change_application,
    create_product_change_payment_qrcode,
    confirm_product_change_bank_transfer_payment,
    list_c_order_product_change_candidates,
    list_c_order_product_change_applications,
    preview_c_order_product_change,
    simulate_product_change_extra_payment,
    sync_product_change_payment_status,
)
from app.services.c_order_student_replacements import (
    create_c_order_student_replacement_application,
    get_c_order_student_replacement_application_detail,
    list_c_order_student_replacement_applications,
    list_student_replacement_candidate_orders,
)
from app.services.finance import (
    bind_fund_ledger_to_channel,
    create_business_subject,
    create_payment_channel_config,
    get_invoice_subject_options,
    list_business_subject_options,
    list_business_subjects,
    list_invoice_subject_settings,
    list_channel_matchable_fund_ledgers,
    list_contract_fund_allocations,
    list_payment_business_subject_options,
    list_payment_channel_configs,
    set_default_business_subject,
    set_default_payment_channel_config,
    update_business_subject,
    update_business_subject_status,
    update_invoice_subject_options,
    update_payment_channel_config,
    update_payment_channel_config_status,
)
from app.services.crm import (
    create_bidding_library,
    create_bidding_library_from_bidding,
    create_contract,
    create_contract_entity,
    create_enterprise,
    create_enterprise_contact,
    create_opportunity,
    create_opportunity_bidding,
    create_opportunity_contact,
    create_opportunity_follow_record,
    create_opportunity_intelligence_record,
    create_project,
    create_project_follow_record,
    get_enterprise_detail,
    get_bidding_detail,
    get_contract_detail,
    get_opportunity_detail,
    get_project_detail,
    list_contract_related_orders,
    list_contact_options,
    list_bidding_library,
    list_biddings,
    list_contract_entities,
    list_contracts,
    list_crm_meta_options,
    list_enterprise_options,
    list_enterprises,
    list_opportunity_intelligence_records,
    list_opportunities,
    list_projects,
    serialize_enterprise,
    serialize_enterprise_contact,
    serialize_follow_record,
    serialize_bidding_library,
    serialize_contract,
    serialize_opportunity,
    serialize_opportunity_bidding,
    serialize_opportunity_contact,
    serialize_opportunity_intelligence_record,
    serialize_project,
    update_enterprise,
    update_enterprise_contact,
    update_bidding_library,
    update_contract,
    update_opportunity,
    update_opportunity_bidding,
    update_opportunity_contact,
    update_opportunity_intelligence_record,
    update_project,
    change_opportunity_stage,
    change_project_stage,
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


def _pdf_response(content: bytes, filename: str) -> Response:
    """Build a downloadable PDF response."""
    encoded_filename = quote(filename)
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
    )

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


@router.get("/crm/business-reports/work-type-settings")
def get_business_report_work_type_settings_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:business-report:menu")),
):
    """Return configured business-report work type settings."""
    _ = current_user
    return success_response(get_business_report_work_type_settings(db), get_request_id())


@router.put("/crm/business-reports/work-type-settings")
@audit_log(
    module="crm",
    module_name="CRM绠＄悊",
    operation_type="UPDATE",
    action="crm:business-report:work-type-setting",
    default_content="璁剧疆鎷涚敓鐪嬫澘缁熻宸ョ",
)
def update_business_report_work_type_settings_route(
    payload: BusinessReportWorkTypeSettingsUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:business-report:work-type-setting")),
):
    """Update configured business-report work type settings."""
    return success_response(
        update_business_report_work_type_settings(db, payload.selected_names, current_user),
        get_request_id(),
    )


@router.get("/crm/business-reports/enrollment")
def get_business_enrollment_report_route(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    department: str | None = Query(default=None),
    group_name: str | None = Query(default=None, alias="groupName"),
    keyword: str | None = Query(default=None),
    selected_names: str | None = Query(default=None, alias="selectedNames"),
    work_types: str | None = Query(default=None, alias="workTypes"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:business-report:menu")),
):
    """Return the monthly business enrollment report."""
    _ = current_user
    return success_response(
        get_business_enrollment_report(
            db,
            year,
            month,
            department=department,
            group_name=group_name,
            keyword=keyword,
            selected_names=selected_names,
            work_types=work_types,
        ),
        get_request_id(),
    )


@router.post("/crm/business-reports/enrollment/sync")
@audit_log(
    module="crm",
    module_name="CRM绠＄悊",
    operation_type="SYNC",
    action="crm:business-report:sync",
    default_content="鎵嬪姩缁熻涓氬姟鎶ヨ〃",
)
def sync_business_enrollment_report_route(
    payload: BusinessEnrollmentStatisticSyncRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:business-report:sync")),
):
    """Synchronize monthly business enrollment statistics from orders."""
    return success_response(
        sync_business_enrollment_statistics(
            db,
            payload.year,
            payload.month,
            current_user,
            selected_names=payload.selected_names,
            work_types=payload.work_types,
        ),
        get_request_id(),
    )


@router.get("/crm/business-reports/enrollment/export")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="EXPORT",
    action="crm:business-report:export",
    default_content="导出招生看板",
    record_query=True,
)
def export_business_enrollment_report_route(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    department: str | None = Query(default=None),
    group_name: str | None = Query(default=None, alias="groupName"),
    keyword: str | None = Query(default=None),
    selected_names: str | None = Query(default=None, alias="selectedNames"),
    request: Request = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:business-report:export")),
):
    """Export the monthly business enrollment report as xlsx."""
    _ = current_user
    request_selected_names = []
    if request is not None:
        request_selected_names = request.query_params.getlist("selectedNames") or request.query_params.getlist("selectedNames[]")
    content = export_business_enrollment_report(
        db,
        year,
        month,
        department=department,
        group_name=group_name,
        keyword=keyword,
        selected_names=request_selected_names or selected_names,
    )
    return _xlsx_response(content, f"招生看板-{year:04d}-{month:02d}.xlsx")


@router.get("/crm/recruitment-targets")
def get_recruitment_targets_route(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:recruitment-target:menu")),
):
    """Return monthly recruitment target settings."""
    _ = current_user
    return success_response(get_recruitment_targets(db, year, month), get_request_id())


@router.put("/crm/recruitment-targets")
@audit_log(
    module="crm",
    module_name="CRM绠＄悊",
    operation_type="UPDATE",
    action="crm:recruitment-target:save",
    default_content="淇濆瓨鎷涚敓鎸囨爣",
)
def save_recruitment_targets_route(
    payload: RecruitmentTargetSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:recruitment-target:save")),
):
    """Save monthly recruitment target settings."""
    return success_response(save_recruitment_targets(db, payload, current_user), get_request_id())


@router.get("/crm/c-leads/options")
def get_c_crm_field_options_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return grouped field options for C-end CRM pages."""
    return success_response(list_field_option_groups(db), get_request_id())


@router.get("/crm/c-meta-options")
def get_c_crm_meta_options_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return C-end CRM form options and data-scope hints."""
    return success_response(list_c_crm_meta_options(db, current_user), get_request_id())


@router.get("/crm/c-leads")
def list_c_leads_route(
    keyword: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    deal_status: str | None = Query(default=None, alias="dealStatus"),
    follow_status: str | None = Query(default=None, alias="followStatus"),
    assign_status: str | None = Query(default=None, alias="assignStatus"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    city: str | None = Query(default=None),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    created_from: str | None = Query(default=None, alias="createdFrom"),
    created_to: str | None = Query(default=None, alias="createdTo"),
    tag_ids: str | None = Query(default=None, alias="tagIds"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:list")),
):
    """List C-end lead records with pagination."""
    items, total, stats = list_c_leads(
        db,
        current_user=current_user,
        keyword=keyword,
        channel=channel,
        stage=stage,
        deal_status=deal_status,
        follow_status=follow_status,
        assign_status=assign_status,
        owner_id=owner_id,
        city=city,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        created_from=created_from,
        created_to=created_to,
        tag_ids=tag_ids,
        in_public_pool=False,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/crm/c-leads/export")
@audit_log(
    module="crm",
    module_name="C端线索",
    operation_type="EXPORT",
    action="crm:c-lead:export",
    default_content="导出C端线索列表",
    record_query=True,
)
def export_c_leads_route(
    keyword: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    deal_status: str | None = Query(default=None, alias="dealStatus"),
    follow_status: str | None = Query(default=None, alias="followStatus"),
    assign_status: str | None = Query(default=None, alias="assignStatus"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    city: str | None = Query(default=None),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    created_from: str | None = Query(default=None, alias="createdFrom"),
    created_to: str | None = Query(default=None, alias="createdTo"),
    tag_ids: str | None = Query(default=None, alias="tagIds"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:export")),
):
    """Export C-end lead records by current filters."""
    rows = export_c_leads(
        db,
        current_user=current_user,
        keyword=keyword,
        channel=channel,
        stage=stage,
        deal_status=deal_status,
        follow_status=follow_status,
        assign_status=assign_status,
        owner_id=owner_id,
        city=city,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        created_from=created_from,
        created_to=created_to,
        tag_ids=tag_ids,
        in_public_pool=False,
    )
    return _csv_response("C端线索列表.csv", rows)


@router.post("/crm/c-leads")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:c-lead:create", default_content="鏂板C绔嚎绱?")
def create_c_lead_route(
    payload: CLeadCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:create")),
):
    """Create one C-end lead."""
    return success_response(serialize_c_lead(create_c_lead(db, payload, current_user)), get_request_id(), status_code=201)


@router.get("/crm/c-leads/pool")
def list_c_lead_pool_route(
    keyword: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    deal_status: str | None = Query(default=None, alias="dealStatus"),
    follow_status: str | None = Query(default=None, alias="followStatus"),
    city: str | None = Query(default=None),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    created_from: str | None = Query(default=None, alias="createdFrom"),
    created_to: str | None = Query(default=None, alias="createdTo"),
    tag_ids: str | None = Query(default=None, alias="tagIds"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:pool")),
):
    """List C-end public pool leads."""
    items, total, stats = list_c_leads(
        db,
        current_user=current_user,
        keyword=keyword,
        channel=channel,
        stage=stage,
        deal_status=deal_status,
        follow_status=follow_status,
        city=city,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        created_from=created_from,
        created_to=created_to,
        tag_ids=tag_ids,
        in_public_pool=True,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/crm/c-leads/assignments")
def list_c_lead_assignments_route(
    keyword: str | None = Query(default=None),
    action_type: str | None = Query(default=None, alias="actionType"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:assign-manage")),
):
    """List C-end lead assignment operation records."""
    items, total = list_lead_assignment_records(db, current_user, keyword=keyword, action_type=action_type, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/crm/c-leads/{lead_id}")
def get_c_lead_detail_route(
    lead_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Fetch one C-end lead detail payload."""
    return success_response(get_c_lead_detail(db, lead_id, current_user), get_request_id())


@router.put("/crm/c-leads/{lead_id}")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="UPDATE", action="crm:c-lead:update", default_content="淇敼C绔嚎绱?")
def update_c_lead_route(
    lead_id: int,
    payload: CLeadUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:update")),
):
    """Update one C-end lead."""
    return success_response(serialize_c_lead(update_c_lead(db, lead_id, payload, current_user)), get_request_id())


@router.put("/crm/c-leads/{lead_id}/reminder")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="UPDATE", action="crm:c-lead:reminder", default_content="璁剧疆绾跨储璺熻繘鎻愰啋")
def update_c_lead_reminder_route(
    lead_id: int,
    payload: CLeadReminderUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:reminder")),
):
    """Update only the next follow reminder time for one C-end lead."""
    return success_response(serialize_c_lead(update_lead_reminder(db, lead_id, payload, current_user)), get_request_id())


@router.put("/crm/c-leads/{lead_id}/stage")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="UPDATE", action="crm:c-lead:update", default_content="淇敼绾跨储闃舵")
def update_c_lead_stage_route(
    lead_id: int,
    payload: CLeadStageUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:update")),
):
    """Update only one C-end lead stage."""
    return success_response(serialize_c_lead(update_lead_stage(db, lead_id, payload, current_user)), get_request_id())


@router.post("/crm/c-leads/{lead_id}/assign")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="ASSIGN", action="crm:c-lead:assign", default_content="鍒嗛厤C绔嚎绱?")
def assign_c_lead_route(
    lead_id: int,
    payload: CLeadAssignRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:assign")),
):
    """Assign one C-end lead."""
    return success_response(serialize_c_lead(assign_c_lead(db, lead_id, payload, current_user)), get_request_id())


@router.post("/crm/c-leads/batch-assign")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="BATCH_ASSIGN", action="crm:c-lead:assign", default_content="鎵归噺閲嶆柊鍒嗛厤C绔嚎绱?")
def batch_assign_c_leads_route(
    payload: CLeadBatchAssignRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:assign")),
):
    """Batch assign C-end leads."""
    return success_response(batch_assign_c_leads(db, payload, current_user), get_request_id())


@router.post("/crm/c-leads/batch-release")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="BATCH_RELEASE", action="crm:c-lead:release", default_content="鎵归噺鍥炴敹C绔嚎绱㈣嚦鍏捣姹?")
def batch_release_c_leads_route(
    payload: CLeadBatchReleaseRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:release")),
):
    """Batch release C-end leads to public pool."""
    return success_response(batch_release_c_leads(db, payload, current_user), get_request_id())


@router.post("/crm/c-leads/sync/ai-phone")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="SYNC", action="crm:c-lead:sync-ai-phone", default_content="鍚屾绾跨储鍒癆I鎵嬫満")
def sync_c_leads_to_ai_phone_route(
    payload: CCrmAiPhoneSyncRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:sync-ai-phone")),
):
    """Batch import C-end leads into AI phone SCRM."""
    return success_response(sync_c_leads_to_ai_phone(db, payload, current_user), get_request_id())


@router.post("/crm/c-leads/{lead_id}/claim")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CLAIM", action="crm:c-lead:claim", default_content="棰嗗彇C绔嚎绱?")
def claim_c_lead_route(
    lead_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:claim")),
):
    """Claim one C-end lead from public pool."""
    return success_response(serialize_c_lead(claim_c_lead(db, lead_id, current_user)), get_request_id())


@router.post("/crm/c-leads/batch-claim")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="BATCH_CLAIM", action="crm:c-lead:claim", default_content="鎵归噺棰嗗彇C绔嚎绱?")
def batch_claim_c_leads_route(
    payload: CLeadBatchClaimRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:claim")),
):
    """Batch claim C-end leads from public pool."""
    return success_response(batch_claim_c_leads(db, payload, current_user), get_request_id())


@router.post("/crm/c-leads/{lead_id}/release")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="RELEASE", action="crm:c-lead:release", default_content="閫€鍥濩绔嚎绱㈠埌鍏捣")
def release_c_lead_route(
    lead_id: int,
    payload: CLeadReleaseRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:release")),
):
    """Release one C-end lead to public pool."""
    return success_response(serialize_c_lead(release_c_lead(db, lead_id, payload, current_user)), get_request_id())


@router.post("/crm/c-leads/{lead_id}/follow-records")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="FOLLOW", action="crm:c-lead:follow", default_content="鏂板绾跨储璺熻繘璁板綍")
def create_c_lead_follow_record_route(
    lead_id: int,
    payload: FollowRecordCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-lead:follow")),
):
    """Create one C-end lead follow record."""
    return success_response(serialize_follow_record(create_lead_follow_record(db, lead_id, payload, current_user)), get_request_id(), status_code=201)


@router.get("/crm/c-customers")
def list_c_customers_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    city: str | None = Query(default=None),
    tag_ids: str | None = Query(default=None, alias="tagIds"),
    created_from: str | None = Query(default=None, alias="createdFrom"),
    created_to: str | None = Query(default=None, alias="createdTo"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-customer:list")),
):
    """List C-end customer records with pagination."""
    items, total, stats = list_c_customers(
        db,
        current_user,
        keyword=keyword,
        status=status,
        owner_id=owner_id,
        city=city,
        tag_ids=tag_ids,
        created_from=created_from,
        created_to=created_to,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/crm/c-customers/export")
@audit_log(
    module="crm",
    module_name="客户跟进",
    operation_type="EXPORT",
    action="crm:c-customer:export",
    default_content="导出客户列表",
    record_query=True,
)
def export_c_customers_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    city: str | None = Query(default=None),
    tag_ids: str | None = Query(default=None, alias="tagIds"),
    created_from: str | None = Query(default=None, alias="createdFrom"),
    created_to: str | None = Query(default=None, alias="createdTo"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-customer:export")),
):
    """Export C-end customer records by current filters."""
    rows = export_c_customers(
        db,
        current_user,
        keyword=keyword,
        status=status,
        owner_id=owner_id,
        city=city,
        tag_ids=tag_ids,
        created_from=created_from,
        created_to=created_to,
    )
    return _csv_response("客户列表.csv", rows)


@router.post("/crm/c-customers")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:c-customer:create", default_content="鏂板C绔鎴?")
def create_c_customer_route(
    payload: CCustomerCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-customer:create")),
):
    """Create one C-end customer."""
    return success_response(serialize_c_customer(create_c_customer(db, payload, current_user)), get_request_id(), status_code=201)


@router.get("/crm/c-customers/{customer_id}")
def get_c_customer_detail_route(
    customer_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-customer:list")),
):
    """Fetch one C-end customer detail payload."""
    return success_response(get_c_customer_detail(db, customer_id, current_user), get_request_id())


@router.put("/crm/c-customers/{customer_id}")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="UPDATE", action="crm:c-customer:update", default_content="淇敼C绔鎴?")
def update_c_customer_route(
    customer_id: int,
    payload: CCustomerUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-customer:update")),
):
    """Update one C-end customer."""
    return success_response(serialize_c_customer(update_c_customer(db, customer_id, payload, current_user)), get_request_id())


@router.post("/crm/c-customers/{customer_id}/follow-records")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="FOLLOW", action="crm:c-customer:follow", default_content="鏂板瀹㈡埛璺熻繘璁板綍")
def create_c_customer_follow_record_route(
    customer_id: int,
    payload: FollowRecordCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-customer:follow")),
):
    """Create one C-end customer follow record."""
    return success_response(serialize_follow_record(create_customer_follow_record(db, customer_id, payload, current_user)), get_request_id(), status_code=201)


@router.post("/crm/c-customers/sync/ai-phone")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="SYNC", action="crm:c-customer:sync-ai-phone", default_content="鍚屾瀹㈡埛鍒癆I鎵嬫満")
def sync_c_customers_to_ai_phone_route(
    payload: CCrmAiPhoneSyncRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-customer:sync-ai-phone")),
):
    """Batch import C-end customers into AI phone SCRM."""
    return success_response(sync_c_customers_to_ai_phone(db, payload, current_user), get_request_id())


@router.get("/crm/c-follow-records")
def list_c_follow_records_route(
    biz_type: str | None = Query(default=None, alias="bizType"),
    keyword: str | None = Query(default=None),
    follow_way: str | None = Query(default=None, alias="followWay"),
    result_status: str | None = Query(default=None, alias="resultStatus"),
    follow_date: str | None = Query(default=None, alias="followDate"),
    follow_date_from: str | None = Query(default=None, alias="followDateFrom"),
    follow_date_to: str | None = Query(default=None, alias="followDateTo"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-customer:follow-record")),
):
    """List C-end follow records."""
    items, total, stats = list_c_follow_records(
        db,
        current_user,
        biz_type=biz_type,
        keyword=keyword,
        follow_way=follow_way,
        result_status=result_status,
        follow_date=follow_date,
        follow_date_from=follow_date_from,
        follow_date_to=follow_date_to,
        owner_id=owner_id,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/crm/c-follow-reminders")
def list_c_follow_reminders_route(
    reminder_type: str | None = Query(default=None, alias="reminderType"),
    biz_type: str | None = Query(default=None, alias="bizType"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    reminder_date: str | None = Query(default=None, alias="reminderDate"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-customer:follow-remind")),
):
    """List C-end follow reminders."""
    items, total, stats = list_c_follow_reminders(
        db,
        current_user,
        reminder_type=reminder_type,
        biz_type=biz_type,
        owner_id=owner_id,
        reminder_date=reminder_date,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.post("/crm/c-deals/confirm")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:c-deal:create", default_content="纭C绔垚浜?", is_sensitive=True)
def confirm_c_deal_route(
    payload: CConfirmDealRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:create")),
):
    """Confirm one C-end deal and generate order plus electronic contract."""
    return success_response(confirm_c_deal(db, payload, current_user), get_request_id(), status_code=201)


@router.get("/crm/c-deals/import-template")
@audit_log(module="crm", module_name="成交管理", operation_type="EXPORT", action="crm:c-deal:import", default_content="下载成交订单导入模板")
def download_c_deal_import_template_route(
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:import")),
):
    """Download the C-end deal import template."""
    _ = current_user
    return _xlsx_response(build_c_deal_import_template_workbook(), "订单导入模板.xlsx")


@router.post("/crm/c-deals/import")
@audit_log(module="crm", module_name="成交管理", operation_type="IMPORT", action="crm:c-deal:import", default_content="导入成交订单", is_sensitive=True)
def import_c_deals_route(
    payload: CDealImportRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:import")),
):
    """Import C-end deal orders from frontend-parsed rows."""
    return success_response(import_c_deals(db, payload, current_user), get_request_id())


@router.get("/crm/c-deals/student-match")
def match_c_deal_student_route(
    phone: str | None = Query(default=None),
    id_card_no: str | None = Query(default=None, alias="idCardNo"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:create")),
):
    """Match an existing student for C-end deal confirmation."""
    _ = current_user
    return success_response(match_c_deal_student(db, phone=phone, id_card_no=id_card_no), get_request_id())


@router.get("/crm/c-deals/product-options")
def list_c_deal_product_options_route(
    keyword: str | None = Query(default=None),
    student_id: int | None = Query(default=None, alias="studentId"),
    phone: str | None = Query(default=None),
    id_card_no: str | None = Query(default=None, alias="idCardNo"),
    limit: int = Query(default=500, ge=1, le=1000),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("crm:c-deal:create", "crm:c-deal:list", "crm:c-contract:list")),
):
    """List on-shelf product packages available for C-end deal confirmation."""
    _ = current_user
    return success_response(
        list_c_deal_product_options(
            db,
            keyword=keyword,
            limit=limit,
            student_id=student_id,
            phone=phone,
            id_card_no=id_card_no,
        ),
        get_request_id(),
    )


@router.get("/crm/c-deals")
def list_c_orders_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    payment_status: str | None = Query(default=None, alias="paymentStatus"),
    invoice_status: str | None = Query(default=None, alias="invoiceStatus"),
    payment_business_subject_id: int | None = Query(default=None, alias="paymentBusinessSubjectId"),
    company_id: int | None = Query(default=None, alias="companyId"),
    site_id: int | None = Query(default=None, alias="siteId"),
    channel_id: int | None = Query(default=None, alias="channelId"),
    product_id: int | None = Query(default=None, alias="productId"),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    teacher_id: int | None = Query(default=None, alias="teacherId"),
    has_invoice: bool | None = Query(default=None, alias="hasInvoice"),
    created_at_start: str | None = Query(default=None, alias="createdAtStart"),
    created_at_end: str | None = Query(default=None, alias="createdAtEnd"),
    paid_at_start: str | None = Query(default=None, alias="paidAtStart"),
    paid_at_end: str | None = Query(default=None, alias="paidAtEnd"),
    sort_field: str | None = Query(default=None, alias="sortField"),
    sort_order: str | None = Query(default=None, alias="sortOrder"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:list")),
):
    """List C-end deal orders."""
    items, total, stats = list_c_orders(
        db,
        current_user=current_user,
        keyword=keyword,
        status=status,
        payment_status=payment_status,
        invoice_status=invoice_status,
        payment_business_subject_id=payment_business_subject_id,
        company_id=company_id,
        site_id=site_id,
        channel_id=channel_id,
        product_id=product_id,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        owner_id=owner_id,
        teacher_id=teacher_id,
        has_invoice=has_invoice,
        created_at_start=created_at_start,
        created_at_end=created_at_end,
        paid_at_start=paid_at_start,
        paid_at_end=paid_at_end,
        sort_field=sort_field,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/crm/c-deals/export")
@audit_log(
    module="crm",
    module_name="成交管理",
    operation_type="EXPORT",
    action="crm:c-deal:export",
    default_content="导出成交订单列表",
    record_query=True,
)
def export_c_orders_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    payment_status: str | None = Query(default=None, alias="paymentStatus"),
    invoice_status: str | None = Query(default=None, alias="invoiceStatus"),
    payment_business_subject_id: int | None = Query(default=None, alias="paymentBusinessSubjectId"),
    company_id: int | None = Query(default=None, alias="companyId"),
    site_id: int | None = Query(default=None, alias="siteId"),
    channel_id: int | None = Query(default=None, alias="channelId"),
    product_id: int | None = Query(default=None, alias="productId"),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    teacher_id: int | None = Query(default=None, alias="teacherId"),
    has_invoice: bool | None = Query(default=None, alias="hasInvoice"),
    created_at_start: str | None = Query(default=None, alias="createdAtStart"),
    created_at_end: str | None = Query(default=None, alias="createdAtEnd"),
    paid_at_start: str | None = Query(default=None, alias="paidAtStart"),
    paid_at_end: str | None = Query(default=None, alias="paidAtEnd"),
    sort_field: str | None = Query(default=None, alias="sortField"),
    sort_order: str | None = Query(default=None, alias="sortOrder"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:export")),
):
    """Export C-end deal orders by current filters."""
    rows = export_c_orders(
        db,
        current_user=current_user,
        keyword=keyword,
        status=status,
        payment_status=payment_status,
        invoice_status=invoice_status,
        payment_business_subject_id=payment_business_subject_id,
        company_id=company_id,
        site_id=site_id,
        channel_id=channel_id,
        product_id=product_id,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        owner_id=owner_id,
        teacher_id=teacher_id,
        has_invoice=has_invoice,
        created_at_start=created_at_start,
        created_at_end=created_at_end,
        paid_at_start=paid_at_start,
        paid_at_end=paid_at_end,
        sort_field=sort_field,
        sort_order=sort_order,
    )
    return _csv_response("成交订单列表.csv", rows)


@router.get("/crm/c-deals/product-change-candidates")
@audit_log(module="crm", module_name="CRM管理", operation_type="QUERY", action="crm:c-order:product-change-apply", default_content="搜索产品变更候选订单")
def list_c_order_product_change_candidates_route(
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:product-change-apply")),
):
    """Search candidate source orders for product change."""
    return success_response(list_c_order_product_change_candidates(db, current_user, keyword, page=page, page_size=page_size), get_request_id())


@router.post("/crm/c-deals/{order_id}/simulate-payment")
def simulate_c_order_payment_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("crm:c-deal:pay", "education:lifecycle:fire-operator:appraisal-fee:advance-payment")),
):
    """Temporarily mark one C-end deal order as paid."""
    return success_response(simulate_c_order_payment(db, order_id, current_user), get_request_id())


@router.post("/crm/c-deals/{order_id}/cancel")
@audit_log(module="crm", module_name="CRM管理", operation_type="UPDATE", action="crm:c-deal:cancel", default_content="取消成交订单")
def cancel_c_order_route(
    order_id: int,
    payload: COrderCancelRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:cancel")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "crm:c-deal:cancel",
            fallback_module="crm:c-deal:list",
        )
    ),
):
    """Cancel one C-end deal order."""
    return success_response(cancel_c_order(db, order_id, payload.reason, current_user, operation_scope), get_request_id())


@router.post("/crm/c-deals/{order_id}/payment/qrcode")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:c-deal:pay", default_content="鐢熸垚閾惰仈鏀粯鐮?")
def create_c_deal_payment_qrcode_route(
    order_id: int,
    payload: ChinaumsBillQrCodeCreateRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("crm:c-deal:pay", "education:lifecycle:fire-operator:appraisal-fee:advance-payment")),
):
    """Create one Chinaums payment QR code for a C-end deal order."""
    payload = payload or ChinaumsBillQrCodeCreateRequest.model_validate({})
    payload = ChinaumsBillQrCodeCreateRequest.model_validate(
        {
            "orderId": order_id,
            "businessSubjectId": payload.business_subject_id,
            "amountCent": payload.amount_cent,
            "expireMinutes": payload.expire_minutes,
            "remark": payload.remark,
        }
    )
    return success_response(create_chinaums_payment_qrcode(db, payload, current_user), get_request_id())


@router.get("/crm/c-deals/{order_id}/payment/qrcode/check")
def check_c_deal_payment_qrcode_route(
    order_id: int,
    business_subject_id: int | None = Query(default=None, alias="businessSubjectId"),
    amount_cent: int | None = Query(default=None, alias="amountCent", ge=1),
    expire_minutes: int = Query(default=30, alias="expireMinutes", ge=5, le=1440),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:pay")),
):
    """Check whether one C-end deal order supports Chinaums payment QR code."""
    payload = ChinaumsBillQrCodeCreateRequest.model_validate(
        {
            "orderId": order_id,
            "businessSubjectId": business_subject_id,
            "amountCent": amount_cent,
            "expireMinutes": expire_minutes,
        }
    )
    return success_response(check_chinaums_payment_qrcode_support(db, payload, current_user), get_request_id())


@router.post("/crm/c-deals/{order_id}/payment/qrcode/refresh")
@audit_log(module="crm", module_name="CRM管理", operation_type="CREATE", action="crm:c-deal:pay-refresh", default_content="刷新银联支付码")
def refresh_c_deal_payment_qrcode_route(
    order_id: int,
    payload: ChinaumsBillQrCodeCreateRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:pay-refresh")),
):
    """Refresh one Chinaums payment QR code for a C-end deal order."""
    payload = payload or ChinaumsBillQrCodeCreateRequest.model_validate({})
    payload = ChinaumsBillQrCodeCreateRequest.model_validate(
        {
            "orderId": order_id,
            "businessSubjectId": payload.business_subject_id,
            "amountCent": payload.amount_cent,
            "expireMinutes": payload.expire_minutes,
            "remark": payload.remark,
        }
    )
    return success_response(refresh_chinaums_payment_qrcode(db, payload, current_user), get_request_id())


@router.post("/crm/c-deals/payment/qrcode/batch")
@audit_log(module="crm", module_name="CRM管理", operation_type="CREATE", action="crm:c-deal:pay", default_content="批量生成银联支付码")
def create_batch_c_deal_payment_qrcode_route(
    payload: ChinaumsBatchBillQrCodeCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:pay")),
):
    """Create one Chinaums payment QR code for multiple C-end deal orders."""
    return success_response(create_batch_chinaums_payment_qrcode(db, payload, current_user), get_request_id())


@router.get("/crm/c-deals/{order_id}/payment/status")
def get_c_deal_payment_status_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("crm:c-deal:list", "education:lifecycle:fire-operator:appraisal-fee:advance-payment")),
):
    """Get one Chinaums payment status for a C-end deal order."""
    payload = ChinaumsPaymentSyncRequest.model_validate({"orderId": order_id})
    return success_response(get_chinaums_payment_status(db, payload, current_user), get_request_id())


@router.get("/crm/c-deals/{order_id}/refundable")
def get_c_order_refundable_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:list")),
):
    """Get refundable amount and SKU options for one C-end order."""
    return success_response(get_c_order_refundable(db, order_id, current_user), get_request_id())


@router.post("/crm/c-deals/sku-purchases")
@audit_log(module="crm", module_name="CRM管理", operation_type="CREATE", action="crm:c-order:sku-purchase:create", default_content="创建SKU单购订单")
def create_c_order_sku_purchase_route(
    payload: COrderSkuPurchaseCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:sku-purchase:create")),
):
    """Create one standalone SKU purchase C-end order."""
    return success_response(create_c_order_sku_purchase(db, payload, current_user), get_request_id(), status_code=201)


@router.get("/crm/c-deals/{order_id}")
def get_c_order_detail_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:list")),
):
    """Get one C-end deal order detail."""
    return success_response(get_c_order_detail(db, current_user, order_id), get_request_id())


@router.post("/crm/c-deals/{order_id}/hanlian-sync")
@audit_log(module="crm", module_name="CRM管理", operation_type="SYNC", action="crm:c-deal:hanlian-sync", default_content="推送学员产品信息")
def refresh_c_order_hanlian_sync_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:hanlian-sync")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "crm:c-deal:hanlian-sync",
            fallback_module="crm:c-deal:list",
        )
    ),
):
    """Retry Hanlian Academy sync for one C-end deal order."""
    return success_response(refresh_c_order_hanlian_sync(db, order_id, current_user, operation_scope=operation_scope), get_request_id())


@router.get("/crm/c-deals/{order_id}/hanlian-sync")
def get_c_order_hanlian_sync_log_route(
    order_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:hanlian-sync-log")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "crm:c-deal:hanlian-sync-log",
            fallback_module="crm:c-deal:list",
        )
    ),
):
    """Get the Hanlian Academy sync log list for one C-end deal order."""
    return success_response(list_c_order_hanlian_sync_logs(db, order_id, current_user, page=page, page_size=page_size, operation_scope=operation_scope), get_request_id())


@router.get("/crm/c-deals/{order_id}/hanlian-sync/{sync_record_id}")
def get_c_order_hanlian_sync_log_detail_route(
    order_id: int,
    sync_record_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:hanlian-sync-log")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "crm:c-deal:hanlian-sync-log",
            fallback_module="crm:c-deal:list",
        )
    ),
):
    """Get one Hanlian Academy sync log detail for a C-end deal order."""
    return success_response(get_c_order_hanlian_sync_log_detail(db, order_id, sync_record_id, current_user, operation_scope), get_request_id())


@router.get("/crm/c-deals/{order_id}/refund-history")
def get_c_order_refund_history_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:refund-history")),
):
    """Get refund history for one C-end order."""
    return success_response(list_c_order_refund_history(db, current_user, order_id), get_request_id())


@router.get("/crm/c-deals/{order_id}/approval-history")
def get_c_order_approval_history_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:list")),
):
    """Get all approval instances related to one C-end order."""
    return success_response(list_c_order_approval_history(db, current_user, order_id), get_request_id())


@router.get("/crm/c-deals/{order_id}/ledger-records")
def get_c_order_ledger_records_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:ledger-records")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "crm:c-deal:ledger-records",
            fallback_module="crm:c-deal:list",
        )
    ),
):
    """Get all order-related ledger records for one C-end order."""
    return success_response(list_c_order_ledger_records(db, current_user, order_id, operation_scope), get_request_id())


@router.get("/crm/c-deals/{order_id}/product-change/preview")
def preview_c_order_product_change_route(
    order_id: int,
    target_product_id: int = Query(alias="targetProductId"),
    source_keyword: str | None = Query(default=None, alias="sourceKeyword"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:product-change-apply")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "crm:c-order:product-change-apply",
            fallback_module="crm:c-deal:list",
        )
    ),
):
    """Preview product change fee differences for one C-end order."""
    return success_response(preview_c_order_product_change(db, order_id, target_product_id, current_user, operation_scope, source_keyword), get_request_id())


@router.post("/crm/c-deals/{order_id}/product-change-applications")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:c-order:product-change-apply", default_content="鎻愪氦浜у搧鍙樻洿鐢宠")
def create_c_order_product_change_application_route(
    order_id: int,
    payload: COrderProductChangeApplicationCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:product-change-apply")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "crm:c-order:product-change-apply",
            fallback_module="crm:c-deal:list",
        )
    ),
):
    """Create one product change application for a C-end order."""
    return success_response(create_c_order_product_change_application(db, order_id, payload, current_user, operation_scope), get_request_id(), status_code=201)


@router.get("/crm/c-deals/{order_id}/product-change-applications")
def list_c_order_product_change_applications_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:product-change:list")),
):
    """List product change applications for one C-end order."""
    return success_response(list_c_order_product_change_applications(db, order_id, current_user), get_request_id())


@router.get("/crm/c-deals/{order_id}/student-replacement/candidates")
def list_student_replacement_candidate_orders_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:student-replacement-apply")),
):
    """List candidate orders for a C-order student replacement application."""
    return success_response(list_student_replacement_candidate_orders(db, order_id, current_user), get_request_id())


@router.post("/crm/c-deals/student-replacement-applications")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:c-order:student-replacement-apply", default_content="鎻愪氦璁㈠崟鎹汉鐢宠")
def create_c_order_student_replacement_application_route(
    payload: COrderStudentReplacementApplicationCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:student-replacement-apply")),
):
    """Create one student replacement application for a C-end order."""
    return success_response(create_c_order_student_replacement_application(db, payload, current_user), get_request_id(), status_code=201)


@router.get("/crm/c-deals/student-replacement-applications/{application_id}")
def get_c_order_student_replacement_application_detail_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:student-replacement:list")),
):
    """Get one student replacement application detail."""
    return success_response(get_c_order_student_replacement_application_detail(db, application_id, current_user), get_request_id())


@router.get("/crm/c-deals/{order_id}/student-replacement-applications")
def list_c_order_student_replacement_applications_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:student-replacement:list")),
):
    """List student replacement applications for one C-end order."""
    return success_response(list_c_order_student_replacement_applications(db, order_id, current_user), get_request_id())


@router.post("/crm/c-deals/product-change-applications/{application_id}/extra-payment/qrcode")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:c-order:product-change:pay", default_content="鐢熸垚浜у搧鍙樻洿琛ユ鏀粯鐮?")
def create_product_change_payment_qrcode_route(
    application_id: int,
    payload: ChinaumsBillQrCodeCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:product-change:pay")),
):
    """Create product change extra-payment QR code."""
    return success_response(create_product_change_payment_qrcode(db, application_id, payload.expire_minutes, current_user, payload.remark), get_request_id())


@router.post("/crm/c-deals/product-change-applications/{application_id}/extra-payment/sync")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="SYNC", action="crm:c-order:product-change:pay", default_content="鍚屾浜у搧鍙樻洿琛ユ鐘舵€?")
def sync_product_change_payment_status_route(
    application_id: int,
    payload: ChinaumsPaymentSyncRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:product-change:pay")),
):
    """Sync product change extra-payment status."""
    return success_response(sync_product_change_payment_status(db, application_id, payload, current_user), get_request_id())


@router.post("/crm/c-deals/product-change-applications/{application_id}/extra-payment/fund-ledger")
@audit_log(module="crm", module_name="CRM管理", operation_type="UPDATE", action="crm:c-order:product-change:pay", default_content="确认产品变更对公转账补款")
def confirm_product_change_bank_transfer_payment_route(
    application_id: int,
    payload: COrderProductChangeFundLedgerConfirmRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:product-change:pay")),
):
    """Confirm product-change extra payment by bank-transfer fund ledger."""
    return success_response(confirm_product_change_bank_transfer_payment(db, application_id, payload.fund_ledger_id, current_user, payload.remark), get_request_id())


@router.post("/crm/c-deals/product-change-applications/{application_id}/simulate-payment")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="UPDATE", action="crm:c-order:product-change:pay", default_content="妯℃嫙浜у搧鍙樻洿琛ユ")
def simulate_product_change_extra_payment_route(
    application_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-order:product-change:pay")),
):
    """Simulate product change extra payment in local development."""
    return success_response(simulate_product_change_extra_payment(db, application_id, current_user), get_request_id())


@router.post("/crm/c-deals/{order_id}/refund-applications")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:c-deal:refund-apply", default_content="鎻愪氦閫€璐圭敵璇?")
def create_c_order_refund_application_route(
    order_id: int,
    payload: COrderRefundApplicationCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:refund-apply")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "crm:c-deal:refund-apply",
            fallback_module="crm:c-deal:list",
        )
    ),
):
    """Create one refund application and submit approval."""
    return success_response(create_c_order_refund_application(db, order_id, payload, current_user, operation_scope), get_request_id(), status_code=201)


@router.post("/crm/c-deals/refund-applications/batch")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="BATCH_CREATE", action="crm:c-deal:refund-apply", default_content="鎵归噺鎻愪氦閫€璐圭敵璇?")
def batch_create_c_order_refund_application_route(
    payload: COrderRefundApplicationBatchCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:refund-apply-batch")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "crm:c-deal:refund-apply-batch",
            fallback_module="crm:c-deal:list",
        )
    ),
):
    """Batch create full-refund applications for multiple orders."""
    return success_response(
        batch_create_c_order_refund_applications(
            db,
            [item.model_dump(by_alias=False) for item in payload.items],
            payload.refund_reason,
            payload.attachment_files,
            payload.convert_to_refund_student,
            payload.remark,
            current_user,
            operation_scope,
        ),
        get_request_id(),
        status_code=201,
    )


@router.post("/crm/c-deals/{order_id}/payment/sync")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="SYNC", action="crm:c-deal:pay-sync", default_content="鍚屾閾惰仈鏀粯鐘舵€?")
def sync_c_deal_payment_status_route(
    order_id: int,
    payload: ChinaumsPaymentSyncRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("crm:c-deal:pay-sync", "education:lifecycle:fire-operator:appraisal-fee:advance-payment")),
):
    """Synchronize one Chinaums payment status for a C-end deal order."""
    payload = payload or ChinaumsPaymentSyncRequest.model_validate({})
    payload = ChinaumsPaymentSyncRequest.model_validate({"orderId": order_id, "remark": payload.remark})
    return success_response(sync_chinaums_payment_status(db, payload, current_user), get_request_id())


@router.post("/finance/appraisal-fee-advance-payments/{advance_payment_id}/payment/qrcode")
@audit_log(module="finance", module_name="璐㈠姟绠＄悊", operation_type="CREATE", action="education:lifecycle:fire-operator:appraisal-fee:advance-payment", default_content="鐢熸垚浠ｇ即閴村畾璐规敮浠樼爜", is_sensitive=True)
def create_appraisal_fee_advance_payment_qrcode_route(
    advance_payment_id: int,
    payload: ChinaumsBillQrCodeCreateRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:appraisal-fee:advance-payment")),
):
    """Create one Chinaums payment QR code for an appraisal fee advance payment."""
    payload = payload or ChinaumsBillQrCodeCreateRequest.model_validate({})
    return success_response(create_appraisal_fee_advance_payment_qrcode(db, advance_payment_id, payload, current_user), get_request_id())


@router.get("/finance/appraisal-fee-advance-payments/{advance_payment_id}/payment/status")
def get_appraisal_fee_advance_payment_status_route(
    advance_payment_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:appraisal-fee:advance-payment")),
):
    """Get local payment status for an appraisal fee advance payment."""
    return success_response(get_appraisal_fee_advance_payment_status(db, advance_payment_id, current_user), get_request_id())


@router.post("/finance/appraisal-fee-advance-payments/{advance_payment_id}/payment/sync")
@audit_log(module="finance", module_name="璐㈠姟绠＄悊", operation_type="SYNC", action="education:lifecycle:fire-operator:appraisal-fee:advance-payment", default_content="鍚屾浠ｇ即閴村畾璐规敮浠樼姸鎬?", is_sensitive=True)
def sync_appraisal_fee_advance_payment_status_route(
    advance_payment_id: int,
    payload: ChinaumsPaymentSyncRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:appraisal-fee:advance-payment")),
):
    """Synchronize one appraisal fee advance payment status."""
    payload = payload or ChinaumsPaymentSyncRequest.model_validate({})
    return success_response(sync_appraisal_fee_advance_payment_status(db, advance_payment_id, payload, current_user), get_request_id())


@router.post("/finance/appraisal-fee-advance-payments/{advance_payment_id}/simulate-payment")
@audit_log(module="finance", module_name="璐㈠姟绠＄悊", operation_type="UPDATE", action="education:lifecycle:fire-operator:appraisal-fee:advance-payment", default_content="妯℃嫙浠ｇ即閴村畾璐规敮浠?", is_sensitive=True)
def simulate_appraisal_fee_advance_payment_route(
    advance_payment_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:appraisal-fee:advance-payment")),
):
    """Simulate a successful payment for one appraisal fee advance payment."""
    return success_response(simulate_appraisal_fee_advance_payment(db, advance_payment_id, current_user), get_request_id())


@router.post("/crm/c-payments/{payment_id}/refund")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:c-payment:refund", default_content="鍙戣捣閾惰仈閫€娆?")
def refund_c_payment_route(
    payment_id: int,
    payload: ChinaumsRefundRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-payment:refund")),
):
    """Create one Chinaums refund request for a paid order."""
    payload = ChinaumsRefundRequest.model_validate(
        {
            "paymentRecordId": payment_id,
            "refundAmountCent": payload.refund_amount_cent,
            "refundReason": payload.refund_reason,
            "remark": payload.remark,
        }
    )
    return success_response(refund_chinaums_payment(db, payload, current_user), get_request_id(), status_code=201)


@router.post("/crm/c-payments/{payment_id}/hanlian-sync")
@audit_log(module="crm", module_name="CRM管理", operation_type="SYNC", action="crm:c-payment:hanlian-sync", default_content="推送学员产品信息")
def refresh_paid_order_hanlian_sync_route(
    payment_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-payment:hanlian-sync")),
):
    """Retry Hanlian Academy sync for one paid payment record."""
    return success_response(refresh_paid_order_hanlian_sync(db, payment_id, current_user), get_request_id())


@router.get("/crm/c-payments/{payment_id}/hanlian-sync")
def get_paid_order_hanlian_sync_log_route(
    payment_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-payment:hanlian-sync-log")),
):
    """Get the Hanlian Academy sync log for one paid payment record."""
    return success_response(get_paid_order_hanlian_sync_log(db, payment_id, current_user), get_request_id())


@router.get("/crm/c-contracts")
def list_c_contracts_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    sign_status: str | None = Query(default=None, alias="signStatus"),
    sign_status_group: str | None = Query(default=None, alias="signStatusGroup"),
    product_id: int | None = Query(default=None, alias="productId"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    created_from: str | None = Query(default=None, alias="createdFrom"),
    created_to: str | None = Query(default=None, alias="createdTo"),
    sort_field: str | None = Query(default=None, alias="sortField"),
    sort_order: str | None = Query(default=None, alias="sortOrder"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:list")),
):
    """List C-end electronic contracts."""
    items, total, stats = list_c_contracts(
        db,
        current_user=current_user,
        keyword=keyword,
        status=status,
        sign_status=sign_status,
        sign_status_group=sign_status_group,
        product_id=product_id,
        owner_id=owner_id,
        created_from=created_from,
        created_to=created_to,
        sort_field=sort_field,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/crm/c-contract-templates")
def list_c_contract_templates_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:template")),
):
    """List C-end contract templates."""
    _ = current_user
    items, total = list_c_contract_templates(db, keyword=keyword, status=status, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/crm/c-contract-templates/options")
def list_c_contract_template_options_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:create")),
):
    """List C-end contract templates for deal confirmation."""
    _ = current_user
    return success_response(list_c_contract_template_options(db), get_request_id())


@router.get("/crm/c-contract-templates/variables")
def list_c_contract_template_variables_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:template")),
):
    """List C-end contract template variables."""
    _ = current_user
    return success_response(list_c_contract_template_variables(db), get_request_id())


@router.get("/crm/c-contract-templates/variable-fields")
def list_c_contract_template_variable_fields_route(
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:template")),
):
    """List selectable C-end contract template variable fields."""
    _ = current_user
    return success_response(list_c_contract_template_variable_fields(), get_request_id())


@router.post("/crm/c-contract-templates/variables")
def add_c_contract_template_variable_route(
    payload: CContractTemplateVariableRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:template:update")),
):
    """Validate and return one custom C-end contract template variable."""
    _ = current_user
    return success_response(add_c_contract_template_variable(db, payload), get_request_id(), status_code=201)


@router.post("/crm/c-contract-templates")
def create_c_contract_template_route(
    payload: CContractTemplateSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:template:update")),
):
    """Create one C-end contract template."""
    return success_response(create_c_contract_template(db, payload, current_user), get_request_id(), status_code=201)


@router.get("/crm/c-contract-templates/{template_id}/versions")
def list_c_contract_template_versions_route(
    template_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:template")),
):
    """List C-end contract template versions."""
    _ = current_user
    return success_response(list_c_contract_template_versions(db, template_id), get_request_id())


@router.put("/crm/c-contract-templates/{template_id}")
def update_c_contract_template_route(
    template_id: int,
    payload: CContractTemplateSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:template:update")),
):
    """Update one C-end contract template."""
    return success_response(update_c_contract_template(db, template_id, payload, current_user), get_request_id())


@router.post("/crm/c-contract-templates/{template_id}/default")
def set_default_c_contract_template_route(
    template_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:template:update")),
):
    """Set one C-end contract template as default."""
    return success_response(set_default_c_contract_template(db, template_id, current_user), get_request_id())


@router.get("/crm/c-contracts/template")
def get_c_contract_template_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:template")),
):
    """Fetch the default C-end electronic contract template."""
    return success_response(get_default_c_contract_template(db, current_user), get_request_id())


@router.put("/crm/c-contracts/template")
def update_c_contract_template_route(
    payload: CContractTemplateSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:template:update")),
):
    """Update the default C-end electronic contract template."""
    return success_response(update_default_c_contract_template(db, payload, current_user), get_request_id())


@router.get("/crm/c-contracts/{contract_id}")
def get_c_contract_detail_route(
    contract_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:list")),
):
    """Fetch one C-end electronic contract detail."""
    return success_response(get_c_contract_detail(db, contract_id, current_user), get_request_id())



@router.get("/crm/c-contracts/{contract_id}/download")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="DOWNLOAD",
    action="crm:c-contract:download",
    default_content="下载C端电子合同PDF",
    is_sensitive=True,
)
def download_c_contract_pdf_route(
    contract_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:download")),
):
    """Download one C-end electronic contract as a PDF file."""
    content, filename = build_c_contract_pdf_download(db, contract_id, current_user)
    return _pdf_response(content, filename)


@router.post("/crm/c-contracts/{contract_id}/download-log")
@audit_log(
    module="crm",
    module_name="CRM绠＄悊",
    operation_type="DOWNLOAD",
    action="crm:c-contract:download",
    default_content="涓嬭浇C绔數瀛愬悎鍚孭DF",
    is_sensitive=True,
)
def record_c_contract_download_route(
    contract_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:download")),
):
    """Record one C-end electronic contract PDF download."""
    return success_response(record_c_contract_download(db, contract_id, current_user), get_request_id())


@router.post("/crm/c-contracts/{contract_id}/sign")
def sign_c_contract_route(
    contract_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-contract:sign")),
):
    """Create one public signing link for a C-end electronic contract."""
    return success_response(initiate_c_contract_signing(db, contract_id, current_user), get_request_id())


@router.get("/crm/c-payments")
def list_c_payment_records_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    paid_from: str | None = Query(default=None, alias="paidFrom"),
    paid_to: str | None = Query(default=None, alias="paidTo"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-payment:list")),
):
    """List C-end payment records."""
    items, total, stats = list_c_payment_records(
        db,
        current_user,
        keyword=keyword,
        status=status,
        paid_from=paid_from,
        paid_to=paid_to,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.post("/crm/c-payments")
def create_c_payment_record_route(
    payload: CPaymentRecordCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-payment:create")),
):
    """Create one C-end payment record."""
    return success_response(create_c_payment_record(db, payload, current_user), get_request_id(), status_code=201)


@router.get("/settings/crm-lead-rules")
def get_crm_lead_rule_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:crm-lead-rule")),
):
    """Fetch global C-end lead rules."""
    return success_response(get_crm_lead_rule(db), get_request_id())


@router.put("/settings/crm-lead-rules")
def update_crm_lead_rule_route(
    payload: CrmLeadRuleUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:crm-lead-rule:update")),
):
    """Update global C-end lead rules."""
    return success_response(update_crm_lead_rule(db, payload, current_user), get_request_id())


@router.get("/settings/receipt-accounts")
def list_receipt_accounts_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:receipt-account")),
):
    """List receipt accounts."""
    items, total = list_receipt_accounts(db, keyword=keyword, status=status, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/settings/receipt-accounts/options")
def list_receipt_account_options_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:c-deal:create")),
):
    """List active receipt account options for deal confirmation."""
    return success_response(list_receipt_account_options(db), get_request_id())


@router.get("/settings/invoice-subjects")
def get_invoice_subjects_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("settings:business-subject", "crm:c-deal:invoice-apply", "crm:contract:invoice-apply", "system:order-channel:invoice-apply")),
):
    """List configured invoice subjects."""
    _ = current_user
    return success_response({"subjects": get_invoice_subject_options(db), "items": list_invoice_subject_settings(db)}, get_request_id())


@router.put("/settings/invoice-subjects")
@audit_log(module="settings", module_name="系统设置", operation_type="UPDATE", action="settings:business-subject:update", default_content="编辑主体配置")
def update_invoice_subjects_route(
    payload: SystemInvoiceSubjectsUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:business-subject:update")),
):
    """Update configured invoice subjects."""
    items = update_invoice_subject_options(db, payload, current_user)
    return success_response({"subjects": [item["subjectName"] for item in items], "items": items}, get_request_id())


@router.get("/settings/business-subjects")
def list_business_subjects_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:business-subject")),
):
    """List business subjects."""
    _ = current_user
    items, total = list_business_subjects(db, keyword=keyword, status=status, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/settings/business-subjects/options")
def list_business_subject_options_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission(
            "settings:business-subject",
            "settings:receipt-account",
            "crm:c-deal:create",
            "crm:c-deal:list",
            "crm:c-deal:invoice-apply",
        )
    ),
):
    """List active business subject options."""
    _ = current_user
    return success_response(list_business_subject_options(db), get_request_id())


@router.get("/settings/business-subjects/payment-options")
def list_payment_business_subject_options_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("settings:payment-channel-config", "crm:c-deal:create", "crm:c-deal:pay")),
):
    """List active business subjects that can be used for online payment."""
    _ = current_user
    return success_response(list_payment_business_subject_options(db), get_request_id())


@router.post("/settings/business-subjects")
@audit_log(module="settings", module_name="系统设置", operation_type="CREATE", action="settings:business-subject:create", default_content="新增主体")
def create_business_subject_route(
    payload: SystemBusinessSubjectSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:business-subject:create")),
):
    """Create one business subject."""
    return success_response(create_business_subject(db, payload, current_user), get_request_id(), status_code=201)


@router.put("/settings/business-subjects/{subject_id}")
@audit_log(module="settings", module_name="系统设置", operation_type="UPDATE", action="settings:business-subject:update", default_content="编辑主体")
def update_business_subject_route(
    subject_id: int,
    payload: SystemBusinessSubjectSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:business-subject:update")),
):
    """Update one business subject."""
    return success_response(update_business_subject(db, subject_id, payload, current_user), get_request_id())


@router.patch("/settings/business-subjects/{subject_id}/status")
@audit_log(module="settings", module_name="系统设置", operation_type="UPDATE", action="settings:business-subject:status", default_content="启停主体")
def update_business_subject_status_route(
    subject_id: int,
    payload: SystemBusinessSubjectStatusRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:business-subject:status")),
):
    """Enable or disable one business subject."""
    return success_response(update_business_subject_status(db, subject_id, payload, current_user), get_request_id())


@router.patch("/settings/business-subjects/{subject_id}/default")
@audit_log(module="settings", module_name="系统设置", operation_type="UPDATE", action="settings:business-subject:default", default_content="设置默认主体")
def set_default_business_subject_route(
    subject_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:business-subject:default")),
):
    """Set one active business subject as default."""
    return success_response(set_default_business_subject(db, subject_id, current_user), get_request_id())


@router.get("/settings/payment-channel-configs")
def list_payment_channel_configs_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    business_subject_id: int | None = Query(default=None, alias="businessSubjectId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:payment-channel-config")),
):
    """List online payment channel configurations."""
    _ = current_user
    items, total = list_payment_channel_configs(
        db,
        keyword=keyword,
        status=status,
        business_subject_id=business_subject_id,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/settings/payment-channel-configs")
@audit_log(module="settings", module_name="系统设置", operation_type="CREATE", action="settings:payment-channel-config:create", default_content="新增在线支付配置")
def create_payment_channel_config_route(
    payload: SystemPaymentChannelConfigSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:payment-channel-config:create")),
):
    """Create one online payment channel configuration."""
    return success_response(create_payment_channel_config(db, payload, current_user), get_request_id(), status_code=201)


@router.put("/settings/payment-channel-configs/{config_id}")
@audit_log(module="settings", module_name="系统设置", operation_type="UPDATE", action="settings:payment-channel-config:update", default_content="编辑在线支付配置")
def update_payment_channel_config_route(
    config_id: int,
    payload: SystemPaymentChannelConfigSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:payment-channel-config:update")),
):
    """Update one online payment channel configuration."""
    return success_response(update_payment_channel_config(db, config_id, payload, current_user), get_request_id())


@router.patch("/settings/payment-channel-configs/{config_id}/status")
@audit_log(module="settings", module_name="系统设置", operation_type="UPDATE", action="settings:payment-channel-config:status", default_content="启停在线支付配置")
def update_payment_channel_config_status_route(
    config_id: int,
    payload: SystemPaymentChannelConfigStatusRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:payment-channel-config:status")),
):
    """Enable or disable one online payment channel configuration."""
    return success_response(update_payment_channel_config_status(db, config_id, payload, current_user), get_request_id())


@router.patch("/settings/payment-channel-configs/{config_id}/default")
@audit_log(module="settings", module_name="系统设置", operation_type="UPDATE", action="settings:payment-channel-config:default", default_content="设置默认在线支付配置")
def set_default_payment_channel_config_route(
    config_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:payment-channel-config:default")),
):
    """Set one online payment channel configuration as subject default."""
    return success_response(set_default_payment_channel_config(db, config_id, current_user), get_request_id())


@router.post("/settings/receipt-accounts")
@audit_log(module="settings", module_name="绯荤粺璁剧疆", operation_type="CREATE", action="settings:receipt-account:create", default_content="鏂板鏀舵璐︽埛", is_sensitive=True)
def create_receipt_account_route(
    payload: SystemReceiptAccountCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:receipt-account:create")),
):
    """Create one receipt account."""
    return success_response(create_receipt_account(db, payload, current_user), get_request_id(), status_code=201)


@router.put("/settings/receipt-accounts/{account_id}")
@audit_log(module="settings", module_name="绯荤粺璁剧疆", operation_type="UPDATE", action="settings:receipt-account:update", default_content="缂栬緫鏀舵璐︽埛", is_sensitive=True)
def update_receipt_account_route(
    account_id: int,
    payload: SystemReceiptAccountUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:receipt-account:update")),
):
    """Update one receipt account."""
    return success_response(update_receipt_account(db, account_id, payload, current_user), get_request_id())


@router.patch("/settings/receipt-accounts/{account_id}/status")
@audit_log(module="settings", module_name="绯荤粺璁剧疆", operation_type="UPDATE", action="settings:receipt-account:status", default_content="鍚仠鏀舵璐︽埛")
def update_receipt_account_status_route(
    account_id: int,
    payload: SystemReceiptAccountStatusRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:receipt-account:status")),
):
    """Enable or disable one receipt account."""
    return success_response(update_receipt_account_status(db, account_id, payload, current_user), get_request_id())


@router.get("/settings/tag-groups")
def list_tag_groups_route(
    keyword: str | None = Query(default=None),
    module: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:tag")),
):
    """List tag groups."""
    return success_response(list_tag_groups(db, keyword=keyword, module=module), get_request_id())


@router.post("/settings/tag-groups")
@audit_log(module="settings", module_name="绯荤粺璁剧疆", operation_type="CREATE", action="settings:tag-group:create", default_content="鏂板鏍囩鍒嗙粍")
def create_tag_group_route(
    payload: SystemTagGroupCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:tag-group:create")),
):
    """Create one tag group."""
    return success_response(create_tag_group(db, payload, current_user), get_request_id(), status_code=201)


@router.put("/settings/tag-groups/{group_id}")
@audit_log(module="settings", module_name="绯荤粺璁剧疆", operation_type="UPDATE", action="settings:tag-group:update", default_content="缂栬緫鏍囩鍒嗙粍")
def update_tag_group_route(
    group_id: int,
    payload: SystemTagGroupUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:tag-group:update")),
):
    """Update one tag group."""
    return success_response(update_tag_group(db, group_id, payload, current_user), get_request_id())


@router.patch("/settings/tag-groups/{group_id}/status")
@audit_log(module="settings", module_name="绯荤粺璁剧疆", operation_type="UPDATE", action="settings:tag-group:status", default_content="鍚仠鏍囩鍒嗙粍")
def update_tag_group_status_route(
    group_id: int,
    payload: SystemTagGroupStatusRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:tag-group:status")),
):
    """Enable or disable one tag group."""
    return success_response(update_tag_group_status(db, group_id, payload, current_user), get_request_id())


@router.get("/settings/tag-groups/{group_id}/tags")
def list_tags_route(
    group_id: int,
    keyword: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:tag")),
):
    """List tags under one group."""
    return success_response(list_tags(db, group_id, keyword=keyword), get_request_id())


@router.get("/settings/tags/options")
def list_tag_options_route(
    module: str = Query(default="CUSTOMER"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("settings:tag", "crm:c-lead:list", "crm:c-customer:list")),
):
    """List active tag options for CRM forms and filters."""
    return success_response(list_tag_options(db, module=module), get_request_id())


@router.post("/settings/tag-groups/{group_id}/tags")
@audit_log(module="settings", module_name="绯荤粺璁剧疆", operation_type="CREATE", action="settings:tag:create", default_content="鏂板鏍囩")
def create_tag_route(
    group_id: int,
    payload: SystemTagCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:tag:create")),
):
    """Create one tag."""
    return success_response(create_tag(db, group_id, payload, current_user), get_request_id(), status_code=201)


@router.put("/settings/tags/{tag_id}")
@audit_log(module="settings", module_name="绯荤粺璁剧疆", operation_type="UPDATE", action="settings:tag:update", default_content="缂栬緫鏍囩")
def update_tag_route(
    tag_id: int,
    payload: SystemTagUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:tag:update")),
):
    """Update one tag."""
    return success_response(update_tag(db, tag_id, payload, current_user), get_request_id())


@router.get("/settings/fields")
def list_fields_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:field")),
):
    """List configurable field definitions."""
    items, total = list_field_definitions(db, keyword=keyword, status=status, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/settings/fields")
def create_field_route(
    payload: FieldDefinitionCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:field:create")),
):
    """Create one configurable field."""
    return success_response(create_field_definition(db, payload, current_user), get_request_id(), status_code=201)


@router.put("/settings/fields/{field_id}")
def update_field_route(
    field_id: int,
    payload: FieldDefinitionUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:field:update")),
):
    """Update one configurable field."""
    return success_response(update_field_definition(db, field_id, payload, current_user), get_request_id())


@router.post("/settings/fields/{field_id}/options")
def create_field_option_route(
    field_id: int,
    payload: FieldOptionCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:field-option:create")),
):
    """Create one configurable field option."""
    return success_response(create_field_option(db, field_id, payload, current_user), get_request_id(), status_code=201)


@router.put("/settings/fields/{field_id}/options/sort")
def sort_field_options_route(
    field_id: int,
    payload: FieldOptionSortRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:field-option:sort")),
):
    """Sort configurable field options."""
    return success_response(sort_field_options(db, field_id, payload, current_user), get_request_id())


@router.put("/settings/fields/{field_id}/options/{option_id}")
def update_field_option_route(
    field_id: int,
    option_id: int,
    payload: FieldOptionUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:field-option:update")),
):
    """Update one configurable field option."""
    _ = field_id
    return success_response(update_field_option(db, option_id, payload, current_user), get_request_id())


@router.delete("/settings/fields/{field_id}/options/{option_id}")
def delete_field_option_route(
    field_id: int,
    option_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:field-option:delete")),
):
    """Delete one configurable field option."""
    _ = field_id
    delete_field_option(db, option_id, current_user)
    return success_response({"deleted": True}, get_request_id())


@router.get("/crm/meta-options")
def get_crm_meta_options(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return shared CRM form options."""
    return success_response(list_crm_meta_options(db, current_user), get_request_id())


@router.get("/crm/enterprises/options")
def get_enterprise_options(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return enterprise options for CRM selectors."""
    return success_response(list_enterprise_options(db, current_user), get_request_id())


@router.get("/crm/contacts/options")
def get_contact_options(
    enterprise_id: int = Query(alias="enterpriseId"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return contact options scoped to one enterprise."""
    return success_response(list_contact_options(db, enterprise_id, current_user), get_request_id())


@router.get("/crm/enterprises")
def list_enterprises_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    city: str | None = Query(default=None),
    industry: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise")),
):
    """List enterprise records with pagination."""
    items, total, stats = list_enterprises(
        db,
        current_user=current_user,
        keyword=keyword,
        status=status,
        owner_id=owner_id,
        city=city,
        industry=industry,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats},
        get_request_id(),
    )


@router.post("/crm/enterprises")
def create_enterprise_route(
    payload: EnterpriseCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise:create")),
):
    """Create one enterprise record."""
    item = create_enterprise(db, payload, current_user)
    return success_response(serialize_enterprise(item), get_request_id(), status_code=201)


@router.put("/crm/enterprises/{enterprise_id}")
def update_enterprise_route(
    enterprise_id: int,
    payload: EnterpriseUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise:update")),
):
    """Update one enterprise record."""
    item = update_enterprise(db, enterprise_id, payload, current_user)
    return success_response(serialize_enterprise(item), get_request_id())


@router.get("/crm/enterprises/{enterprise_id}")
def get_enterprise_detail_route(
    enterprise_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise")),
):
    """Fetch one enterprise detail payload."""
    return success_response(get_enterprise_detail(db, enterprise_id, current_user), get_request_id())


@router.post("/crm/contacts")
def create_enterprise_contact_route(
    payload: EnterpriseContactCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise:update")),
):
    """Create one enterprise contact."""
    item = create_enterprise_contact(db, payload, current_user)
    return success_response(serialize_enterprise_contact(item), get_request_id(), status_code=201)


@router.put("/crm/contacts/{contact_id}")
def update_enterprise_contact_route(
    contact_id: int,
    payload: EnterpriseContactUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise:update")),
):
    """Update one enterprise contact."""
    item = update_enterprise_contact(db, contact_id, payload, current_user)
    return success_response(serialize_enterprise_contact(item), get_request_id())


@router.get("/crm/opportunities")
def list_opportunities_route(
    keyword: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    opportunity_type: str | None = Query(default=None, alias="opportunityType"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    enterprise_id: int | None = Query(default=None, alias="enterpriseId"),
    need_bidding: bool | None = Query(default=None, alias="needBidding"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity")),
):
    """List opportunity records with stage summaries."""
    items, total, stats, stage_summary = list_opportunities(
        db,
        current_user=current_user,
        keyword=keyword,
        stage=stage,
        opportunity_type=opportunity_type,
        owner_id=owner_id,
        enterprise_id=enterprise_id,
        need_bidding=need_bidding,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {
            "items": items,
            "page": page,
            "pageSize": page_size,
            "total": total,
            "stats": stats,
            "stageSummary": stage_summary,
        },
        get_request_id(),
    )


@router.post("/crm/opportunities")
def create_opportunity_route(
    payload: OpportunityCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:create")),
):
    """Create one opportunity."""
    item = create_opportunity(db, payload, current_user)
    return success_response(serialize_opportunity(item), get_request_id(), status_code=201)


@router.put("/crm/opportunities/{opportunity_id}")
def update_opportunity_route(
    opportunity_id: int,
    payload: OpportunityUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Update one opportunity."""
    item = update_opportunity(db, opportunity_id, payload, current_user)
    return success_response(serialize_opportunity(item), get_request_id())


@router.get("/crm/opportunities/{opportunity_id}")
def get_opportunity_detail_route(
    opportunity_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity")),
):
    """Fetch one opportunity detail payload."""
    return success_response(get_opportunity_detail(db, opportunity_id, current_user), get_request_id())


@router.post("/crm/opportunities/{opportunity_id}/change-stage")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="UPDATE", action="crm:opportunity:change-stage", default_content="鎺ㄨ繘鍟嗘満闃舵")
def change_opportunity_stage_route(
    opportunity_id: int,
    payload: OpportunityStageChangeRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:change-stage")),
):
    """Change one opportunity stage."""
    item = change_opportunity_stage(db, opportunity_id, payload, current_user)
    return success_response(serialize_opportunity(item), get_request_id())


@router.post("/crm/opportunities/{opportunity_id}/follow-records")
def create_opportunity_follow_record_route(
    opportunity_id: int,
    payload: FollowRecordCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:follow:create")),
):
    """Create one opportunity follow record."""
    item = create_opportunity_follow_record(db, opportunity_id, payload, current_user)
    return success_response(serialize_follow_record(item), get_request_id(), status_code=201)


@router.post("/crm/opportunities/{opportunity_id}/contacts")
def create_opportunity_contact_route(
    opportunity_id: int,
    payload: OpportunityContactCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Create one opportunity key contact."""
    item = create_opportunity_contact(db, opportunity_id, payload, current_user)
    contact = (
        db.query(EnterpriseContact)
        .filter(EnterpriseContact.id == item.contact_id, EnterpriseContact.is_deleted.is_(False))
        .first()
    )
    return success_response(serialize_opportunity_contact(item, contact), get_request_id(), status_code=201)


@router.put("/crm/opportunity-contacts/{opportunity_contact_id}")
def update_opportunity_contact_route(
    opportunity_contact_id: int,
    payload: OpportunityContactUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Update one opportunity key contact."""
    item = update_opportunity_contact(db, opportunity_contact_id, payload, current_user)
    contact = (
        db.query(EnterpriseContact)
        .filter(EnterpriseContact.id == item.contact_id, EnterpriseContact.is_deleted.is_(False))
        .first()
    )
    return success_response(serialize_opportunity_contact(item, contact), get_request_id())


@router.get("/crm/opportunities/{opportunity_id}/intelligence-records")
def list_opportunity_intelligence_records_route(
    opportunity_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List one opportunity intelligence timeline."""
    return success_response(
        list_opportunity_intelligence_records(db, opportunity_id, current_user),
        get_request_id(),
    )


@router.post("/crm/opportunities/{opportunity_id}/intelligence-records")
@audit_log(module="crm", module_name="CRM管理", operation_type="CREATE", action="crm:opportunity:update", default_content="新增商机情报")
def create_opportunity_intelligence_record_route(
    opportunity_id: int,
    payload: OpportunityIntelligenceRecordCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Create one opportunity intelligence timeline record."""
    item = create_opportunity_intelligence_record(db, opportunity_id, payload, current_user)
    contact = (
        db.query(EnterpriseContact)
        .filter(EnterpriseContact.id == item.contact_id, EnterpriseContact.is_deleted.is_(False))
        .first()
    )
    opportunity = db.query(Opportunity).filter(Opportunity.id == item.opportunity_id, Opportunity.is_deleted.is_(False)).first()
    return success_response(
        serialize_opportunity_intelligence_record(item, contact, opportunity),
        get_request_id(),
        status_code=201,
    )


@router.put("/crm/opportunity-intelligence-records/{intelligence_record_id}")
@audit_log(module="crm", module_name="CRM管理", operation_type="UPDATE", action="crm:opportunity:update", default_content="修改商机情报")
def update_opportunity_intelligence_record_route(
    intelligence_record_id: int,
    payload: OpportunityIntelligenceRecordUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Update one opportunity intelligence timeline record."""
    item = update_opportunity_intelligence_record(db, intelligence_record_id, payload, current_user)
    contact = (
        db.query(EnterpriseContact)
        .filter(EnterpriseContact.id == item.contact_id, EnterpriseContact.is_deleted.is_(False))
        .first()
    )
    opportunity = db.query(Opportunity).filter(Opportunity.id == item.opportunity_id, Opportunity.is_deleted.is_(False)).first()
    return success_response(
        serialize_opportunity_intelligence_record(item, contact, opportunity),
        get_request_id(),
    )


@router.post("/crm/opportunities/{opportunity_id}/biddings")
def create_opportunity_bidding_route(
    opportunity_id: int,
    payload: OpportunityBiddingCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Create one opportunity bidding record."""
    item = create_opportunity_bidding(db, opportunity_id, payload, current_user)
    return success_response(serialize_opportunity_bidding(item), get_request_id(), status_code=201)


@router.put("/crm/biddings/{bidding_id}")
def update_opportunity_bidding_route(
    bidding_id: int,
    payload: OpportunityBiddingUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Update one opportunity bidding record."""
    item = update_opportunity_bidding(db, bidding_id, payload, current_user)
    return success_response(serialize_opportunity_bidding(item), get_request_id())


@router.get("/crm/biddings/{bidding_id}")
def get_bidding_detail_route(
    bidding_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding")),
):
    """Fetch one bidding detail payload."""
    return success_response(get_bidding_detail(db, bidding_id, current_user), get_request_id())


@router.get("/crm/biddings")
def list_biddings_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    bidding_type: str | None = Query(default=None, alias="biddingType"),
    bid_deadline: str | None = Query(default=None, alias="bidDeadline"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding")),
):
    """List bidding records."""
    items, total, stats = list_biddings(
        db,
        current_user=current_user,
        keyword=keyword,
        status=status,
        bidding_type=bidding_type,
        bid_deadline=bid_deadline,
        owner_id=owner_id,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats},
        get_request_id(),
    )


@router.post("/crm/biddings/{bidding_id}/sync-library")
def sync_bidding_to_library_route(
    bidding_id: int,
    payload: BiddingLibraryFromBiddingRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding-library:create")),
):
    """Create or update a bidding library record from one bidding."""
    item = create_bidding_library_from_bidding(db, bidding_id, payload, current_user)
    return success_response(serialize_bidding_library(item), get_request_id(), status_code=201)


@router.get("/crm/bidding-library")
def list_bidding_library_route(
    keyword: str | None = Query(default=None),
    bidding_cycle: str | None = Query(default=None, alias="biddingCycle"),
    project_type: str | None = Query(default=None, alias="projectType"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding-library")),
):
    """List bidding library records."""
    items, total, stats, reminders = list_bidding_library(
        db,
        current_user=current_user,
        keyword=keyword,
        bidding_cycle=bidding_cycle,
        project_type=project_type,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {
            "items": items,
            "page": page,
            "pageSize": page_size,
            "total": total,
            "stats": stats,
            "reminders": reminders,
        },
        get_request_id(),
    )


@router.post("/crm/bidding-library")
def create_bidding_library_route(
    payload: BiddingLibraryCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding-library:create")),
):
    """Create one bidding library record."""
    item = create_bidding_library(db, payload, current_user)
    return success_response(serialize_bidding_library(item), get_request_id(), status_code=201)


@router.put("/crm/bidding-library/{bidding_library_id}")
def update_bidding_library_route(
    bidding_library_id: int,
    payload: BiddingLibraryUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding-library:update")),
):
    """Update one bidding library record."""
    item = update_bidding_library(db, bidding_library_id, payload, current_user)
    return success_response(serialize_bidding_library(item), get_request_id())


@router.get("/crm/contracts")
def list_contracts_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    contract_type: str | None = Query(default=None, alias="contractType"),
    sign_date: str | None = Query(default=None, alias="signDate"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    enterprise_id: int | None = Query(default=None, alias="enterpriseId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract")),
):
    """List contract records."""
    items, total, stats = list_contracts(
        db,
        current_user=current_user,
        keyword=keyword,
        status=status,
        contract_type=contract_type,
        sign_date=sign_date,
        owner_id=owner_id,
        enterprise_id=enterprise_id,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats},
        get_request_id(),
    )


@router.get("/crm/contract-entities")
def list_contract_entities_route(
    keyword: str | None = Query(default=None),
    entity_type: str | None = Query(default=None, alias="entityType"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("crm:contract", "crm:c-deal:invoice-apply", "crm:contract:invoice-apply")),
):
    """List signing entities for channel contracts."""
    items, total = list_contract_entities(
        db,
        current_user,
        keyword=keyword,
        entity_type=entity_type,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/crm/contract-entities")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:contract:entity:create", default_content="鏂板绛剧害瀹炰綋")
def create_contract_entity_route(
    payload: ContractEntityPayload,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract:create")),
):
    """Create one non-enterprise signing entity."""
    return success_response(create_contract_entity(db, payload, current_user), get_request_id(), status_code=201)


@router.post("/crm/contracts")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:contract:create", default_content="鏂板鍚堝悓")
def create_contract_route(
    payload: ContractCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract:create")),
):
    """Create one contract."""
    item = create_contract(db, payload, current_user)
    return success_response(get_contract_detail(db, item.id, current_user)["contract"], get_request_id(), status_code=201)


@router.get("/crm/contracts/{contract_id}")
def get_contract_detail_route(
    contract_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract")),
):
    """Fetch one contract detail."""
    return success_response(get_contract_detail(db, contract_id, current_user), get_request_id())


@router.get("/crm/contracts/{contract_id}/related-orders")
def list_contract_related_orders_route(
    contract_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract")),
):
    """List C-end orders related to one B-end contract channel."""
    items, total = list_contract_related_orders(
        db,
        contract_id,
        current_user,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/crm/contracts/{contract_id}/fund-ledger-allocations")
def list_contract_fund_allocations_route(
    contract_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract")),
):
    """Fetch B-end contract fund ledger allocation records."""
    return success_response(list_contract_fund_allocations(db, contract_id, current_user), get_request_id())


@router.get("/crm/contracts/{contract_id}/matchable-fund-ledgers")
def list_contract_matchable_fund_ledgers_route(
    contract_id: int,
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract:receive-payment")),
):
    """List income ledgers that can be allocated to one B-end contract."""
    detail = get_contract_detail(db, contract_id, current_user)
    channel = detail.get("channel")
    if not channel:
        raise AppError("CRM-CONTRACT-FUND-LEDGER-CHANNEL-001", "鍚堝悓鏆傛棤鍏宠仈娓犻亾锛屼笉鑳介€夋嫨鏀舵娴佹按", 400)
    items, total = list_channel_matchable_fund_ledgers(db, current_user, channel_id=channel["id"], keyword=keyword, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/crm/contracts/{contract_id}/fund-ledger-allocations/{ledger_id}")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="CREATE", action="crm:contract:receive-payment", default_content="鍚堝悓鍏宠仈娓犻亾娴佹按", is_sensitive=True)
def allocate_contract_fund_ledger_route(
    contract_id: int,
    ledger_id: int,
    payload: FinanceFundLedgerAllocationRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract:receive-payment")),
):
    """Bind one fund ledger to the B-end contract channel."""
    detail = get_contract_detail(db, contract_id, current_user)
    channel = detail.get("channel")
    if not channel:
        raise AppError("CRM-CONTRACT-FUND-ALLOC-001", "鍚堝悓鏆傛棤鍏宠仈娓犻亾锛屼笉鑳藉叧鑱旀敹娆炬祦姘?", 400)
    ledger = bind_fund_ledger_to_channel(
        db,
        ledger_id=ledger_id,
        channel_id=channel["id"],
        current_user=current_user,
        remark=payload.remark,
    )
    return success_response({"id": ledger.id}, get_request_id(), status_code=201)


@router.get("/crm/opportunities/{opportunity_id}/contract")
def get_opportunity_contract_route(
    opportunity_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract")),
):
    """Fetch the latest contract linked to one opportunity."""
    item = (
        db.query(Contract)
        .filter(
            Contract.opportunity_id == opportunity_id,
            Contract.is_deleted.is_(False),
        )
        .order_by(Contract.updated_at.desc(), Contract.id.desc())
        .first()
    )
    if item is None:
        return success_response(None, get_request_id())
    return success_response(get_contract_detail(db, item.id, current_user)["contract"], get_request_id())


@router.put("/crm/contracts/{contract_id}")
@audit_log(module="crm", module_name="CRM绠＄悊", operation_type="UPDATE", action="crm:contract:update", default_content="淇敼鍚堝悓")
def update_contract_route(
    contract_id: int,
    payload: ContractUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract:update")),
):
    """Update one contract."""
    item = update_contract(db, contract_id, payload, current_user)
    return success_response(get_contract_detail(db, item.id, current_user)["contract"], get_request_id())


@router.get("/crm/projects")
def list_projects_route(
    keyword: str | None = Query(default=None),
    project_stage: str | None = Query(default=None, alias="projectStage"),
    project_type: str | None = Query(default=None, alias="projectType"),
    created_date: str | None = Query(default=None, alias="createdDate"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    enterprise_id: int | None = Query(default=None, alias="enterpriseId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:project")),
):
    """List project records with stage summaries."""
    items, total, stats, stage_summary = list_projects(
        db,
        current_user=current_user,
        keyword=keyword,
        project_stage=project_stage,
        project_type=project_type,
        created_date=created_date,
        owner_id=owner_id,
        enterprise_id=enterprise_id,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {
            "items": items,
            "page": page,
            "pageSize": page_size,
            "total": total,
            "stats": stats,
            "stageSummary": stage_summary,
        },
        get_request_id(),
    )


@router.post("/crm/projects")
def create_project_route(
    payload: ProjectCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:project:create")),
):
    """Create one project."""
    item = create_project(db, payload, current_user)
    return success_response(serialize_project(item), get_request_id(), status_code=201)


@router.put("/crm/projects/{project_id}")
def update_project_route(
    project_id: int,
    payload: ProjectUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:project:update")),
):
    """Update one project."""
    item = update_project(db, project_id, payload, current_user)
    return success_response(serialize_project(item), get_request_id())


@router.get("/crm/projects/{project_id}")
def get_project_detail_route(
    project_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:project")),
):
    """Fetch one project detail payload."""
    return success_response(get_project_detail(db, project_id, current_user), get_request_id())


@router.post("/crm/projects/{project_id}/change-stage")
def change_project_stage_route(
    project_id: int,
    payload: ProjectStageChangeRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:project:change-stage")),
):
    """Change one project stage."""
    item = change_project_stage(db, project_id, payload, current_user)
    return success_response(serialize_project(item), get_request_id())


@router.post("/crm/projects/{project_id}/follow-records")
def create_project_follow_record_route(
    project_id: int,
    payload: FollowRecordCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:follow:create")),
):
    """Create one project follow record."""
    item = create_project_follow_record(db, project_id, payload, current_user)
    return success_response(serialize_follow_record(item), get_request_id(), status_code=201)
