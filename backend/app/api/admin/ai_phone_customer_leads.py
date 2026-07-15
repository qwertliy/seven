from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log, set_audit_content, set_audit_diff, set_audit_target
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.ai_phone_customer_leads import (
    assign_ai_phone_customer_leads,
    claim_ai_phone_customer_leads,
    create_ai_phone_pending_customer,
    delete_ai_phone_customer_leads,
    get_ai_phone_customer_lead_detail_by_phone,
    list_ai_phone_customer_lead_owner_options,
    list_ai_phone_customer_leads,
    list_ai_phone_pending_customer_form_options,
    list_ai_phone_pending_customer_import_histories,
    recycle_ai_phone_customer_leads,
    import_ai_phone_pending_customers,
    update_ai_phone_customer_lead,
)
from app.services.ai_phone_customers import (
    check_and_sync_ai_phone_customer_view_totals,
    get_ai_phone_customer_detail,
    list_ai_phone_customer_departments,
    list_ai_phone_customer_sync_logs,
    list_ai_phone_customers,
    run_ai_phone_customer_detail_repair_with_log,
    run_ai_phone_customer_sync_with_log,
    sync_one_ai_phone_customer_detail,
)


router = APIRouter(prefix="/ai-phone/customer-leads")


@router.get("/departments")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="PRIVATE_ACCESS",
    action="crm:ai-customer-lead:list",
    default_content="查看AI手机客户线索组织架构",
    is_sensitive=True,
    record_query=True,
)
def list_customer_lead_departments_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:list")),
):
    """Return cached AI phone departments for lead filters."""
    return success_response({"items": list_ai_phone_customer_departments(db)}, get_request_id())


@router.get("/owner-options")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="PRIVATE_ACCESS",
    action="crm:ai-customer-lead:list",
    default_content="查看AI手机客户线索负责人选项",
    is_sensitive=True,
    record_query=True,
)
def list_customer_lead_owner_options_route(
    keyword: str | None = Query(None, max_length=80),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:list")),
):
    """Return locally cached AI phone employees for customer lead owner filters."""
    data = list_ai_phone_customer_lead_owner_options(db, page=page, page_size=page_size, keyword=keyword)
    return success_response(data, get_request_id())


@router.get("/all-customers")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="PRIVATE_ACCESS",
    action="crm:ai-customer-lead:list",
    default_content="查看AI手机全部客户列表",
    is_sensitive=True,
    record_query=True,
)
def list_all_ai_phone_customers_route(
    keyword: str | None = Query(None, max_length=80),
    department_external_id: str | None = Query(None, alias="departmentExternalId", max_length=128),
    employee_name: str | None = Query(None, alias="employeeName", max_length=128),
    tag: str | None = Query(None, max_length=128),
    interest_item: str | None = Query(None, alias="interestItem", max_length=128),
    source: str | None = Query(None, max_length=128),
    assigned_start_time: str | None = Query(None, alias="assignedStartTime", max_length=32),
    assigned_end_time: str | None = Query(None, alias="assignedEndTime", max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:list")),
):
    """List all local AI phone customers with minimal filters."""
    data = list_ai_phone_customers(
        db,
        current_user=current_user,
        keyword=keyword,
        department_external_id=department_external_id,
        employee_name=employee_name,
        tag=tag,
        interest_item=interest_item,
        source=source,
        assigned_start_time=assigned_start_time,
        assigned_end_time=assigned_end_time,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())


@router.get("/match-detail")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="PRIVATE_ACCESS",
    action="crm:ai-customer-lead:detail",
    default_content="按手机号匹配AI手机客户线索详情",
    is_sensitive=True,
    record_query=True,
)
def match_customer_lead_detail_route(
    phone: str | None = Query(None, max_length=32),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:detail")),
):
    """Match AI phone customer lead detail by customer phone."""
    return success_response(
        get_ai_phone_customer_lead_detail_by_phone(db, phone, current_user=current_user),
        get_request_id(),
    )


@router.post("/sync")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="SYNC",
    action="crm:ai-customer-lead:sync",
    default_content="同步AI手机全部客户",
    is_sensitive=True,
)
def sync_all_ai_phone_customers_route(
    payload: dict[str, object] | None = Body(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:sync")),
):
    """Synchronize AI phone customers into local cache only."""
    raw_payload = payload or {}
    page_size = int(raw_payload.get("pageSize") or 100)
    max_pages = int(raw_payload.get("maxPages") or 200)
    page_concurrency = int(raw_payload.get("pageConcurrency") or 5)
    detail_concurrency = int(raw_payload.get("detailConcurrency") or 3)
    basic_detail_limit = int(raw_payload.get("basicDetailLimit") or 0)
    follow_detail_limit = int(raw_payload.get("followDetailLimit") or 0)
    result = run_ai_phone_customer_sync_with_log(
        db,
        sync_type="INCREMENTAL",
        payload={
            "view": str(raw_payload.get("view") or "pending"),
            "pageSize": page_size,
            "maxPages": max_pages,
            "pageConcurrency": page_concurrency,
            "detailConcurrency": detail_concurrency,
            "basicDetailLimit": basic_detail_limit,
            "followDetailLimit": follow_detail_limit,
        },
        operator=current_user,
    )
    db.commit()
    set_audit_target("ai_phone_customer_sync", None, "AI手机客户增量同步")
    set_audit_content(
        f"同步AI手机客户：三方{result.get('thirdPartyTotal', 0)}条，本地{result.get('localTotalAfter', 0)}条，"
        f"新增{result.get('createdCount', 0)}条，更新{result.get('updatedCount', 0)}条，失败{result.get('failedCount', 0)}条"
    )
    set_audit_diff(result)
    return success_response(result, get_request_id())


@router.post("/sync/consistency-check")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="SYNC",
    action="crm:ai-customer-lead:sync",
    default_content="校验AI手机客户菜单数量并自动同步",
    is_sensitive=True,
)
def check_customer_lead_view_totals_route(
    payload: dict[str, object] | None = Body(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:sync")),
):
    """Check each customer lead menu count and sync mismatched views immediately."""
    raw_payload = payload or {}
    raw_views = raw_payload.get("views")
    views = [str(item) for item in raw_views] if isinstance(raw_views, list) else None
    result = check_and_sync_ai_phone_customer_view_totals(
        db,
        views=views,
        page_size=int(raw_payload.get("pageSize") or 100),
        max_pages=int(raw_payload.get("maxPages") or 200),
        page_concurrency=int(raw_payload.get("pageConcurrency") or 5),
        detail_concurrency=int(raw_payload.get("detailConcurrency") or 3),
        operator=current_user,
    )
    db.commit()
    synced_views = "、".join(result.get("syncedViews") or []) or "无"
    set_audit_target("ai_phone_customer_sync", None, "AI手机客户菜单数量校验")
    set_audit_content(
        f"校验AI手机客户菜单数量：校验{result.get('checkedCount', 0)}个菜单，"
        f"自动同步{result.get('syncedCount', 0)}个，视图：{synced_views}"
    )
    set_audit_diff(result)
    return success_response(result, get_request_id())


@router.post("/sync/full-repair")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="SYNC",
    action="crm:ai-customer-lead:sync-repair",
    default_content="历史全量补齐AI手机客户",
    is_sensitive=True,
)
def sync_full_repair_ai_phone_customers_route(
    payload: dict[str, object] | None = Body(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:sync-repair")),
):
    """Run a full repair sync for historical AI phone customers."""
    raw_payload = payload or {}
    request_payload = {
        "view": str(raw_payload.get("view") or "pending"),
        "pageSize": int(raw_payload.get("pageSize") or 100),
        "maxPages": int(raw_payload.get("maxPages") or 200),
        "pageConcurrency": int(raw_payload.get("pageConcurrency") or 5),
        "detailConcurrency": int(raw_payload.get("detailConcurrency") or 3),
        "basicDetailLimit": int(raw_payload.get("basicDetailLimit") or 0),
        "followDetailLimit": int(raw_payload.get("followDetailLimit") or 0),
    }
    result = run_ai_phone_customer_sync_with_log(
        db,
        sync_type="HISTORY_REPAIR",
        payload=request_payload,
        operator=current_user,
    )
    db.commit()
    set_audit_target("ai_phone_customer_sync", None, "AI手机客户历史全量补齐")
    set_audit_content(
        f"历史补齐AI手机客户：三方{result.get('thirdPartyTotal', 0)}条，本地{result.get('localTotalAfter', 0)}条，"
        f"新增{result.get('createdCount', 0)}条，更新{result.get('updatedCount', 0)}条，失败{result.get('failedCount', 0)}条"
    )
    set_audit_diff(result)
    return success_response(result, get_request_id())


@router.post("/sync/details")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="SYNC",
    action="crm:ai-customer-lead:sync-detail",
    default_content="详情补齐AI手机客户",
    is_sensitive=True,
)
def sync_ai_phone_customer_details_route(
    payload: dict[str, object] | None = Body(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:sync-detail")),
):
    """Repair one batch of missing AI phone customer details."""
    raw_payload = payload or {}
    request_payload = {
        "limit": int(raw_payload.get("limit") or 50),
        "detailConcurrency": int(raw_payload.get("detailConcurrency") or 3),
        "detailTtlHours": int(raw_payload.get("detailTtlHours") or 24),
    }
    result = run_ai_phone_customer_detail_repair_with_log(db, payload=request_payload, operator=current_user)
    db.commit()
    set_audit_target("ai_phone_customer_sync", None, "AI手机客户详情补齐")
    set_audit_content(
        f"详情补齐AI手机客户：基础详情成功{result.get('basicDetailSyncedCount', 0)}条，"
        f"跟进详情成功{result.get('followDetailSyncedCount', 0)}条，失败{result.get('failedCount', 0)}条"
    )
    set_audit_diff(result)
    return success_response(result, get_request_id())


@router.get("/sync-logs")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="PRIVATE_ACCESS",
    action="crm:ai-customer-lead:sync-log",
    default_content="查看AI手机客户同步日志",
    is_sensitive=True,
    record_query=True,
)
def list_ai_phone_customer_sync_logs_route(
    sync_type: str | None = Query(None, alias="syncType", max_length=32),
    status: str | None = Query(None, max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:sync-log")),
):
    """List AI phone customer sync logs."""
    data = list_ai_phone_customer_sync_logs(db, sync_type=sync_type, status=status, page=page, page_size=page_size)
    return success_response(data, get_request_id())


@router.get("")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="PRIVATE_ACCESS",
    action="crm:ai-customer-lead:list",
    default_content="查看AI手机客户线索列表",
    is_sensitive=True,
    record_query=True,
)
def list_customer_leads_route(
    view: str = Query("pending", max_length=32),
    keyword: str | None = Query(None, max_length=80),
    department_external_id: str | None = Query(None, alias="departmentExternalId", max_length=128),
    customer_status: str | None = Query(None, alias="customerStatus", max_length=64),
    tag: str | None = Query(None, max_length=128),
    interest_item: str | None = Query(None, alias="interestItem", max_length=128),
    source: str | None = Query(None, max_length=128),
    sources: list[str] | None = Query(default=None, max_length=128),
    owner_employee_id: str | None = Query(None, alias="ownerEmployeeId", max_length=128),
    start_time: str | None = Query(None, alias="startTime", max_length=32),
    end_time: str | None = Query(None, alias="endTime", max_length=32),
    recycled_start_time: str | None = Query(None, alias="recycledStartTime", max_length=32),
    recycled_end_time: str | None = Query(None, alias="recycledEndTime", max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:list")),
):
    """List AI phone customer leads."""
    data = list_ai_phone_customer_leads(
        db,
        current_user=current_user,
        view=view,
        keyword=keyword,
        department_external_id=department_external_id,
        customer_status=customer_status,
        tag=tag,
        interest_item=interest_item,
        source=source,
        sources=sources,
        owner_employee_id=owner_employee_id,
        start_time=start_time,
        end_time=end_time,
        recycled_start_time=recycled_start_time,
        recycled_end_time=recycled_end_time,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())


@router.get("/form-options")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="PRIVATE_ACCESS",
    action="crm:ai-customer-lead:create",
    default_content="查看AI手机待分配客户表单选项",
    is_sensitive=True,
    record_query=True,
)
def list_pending_customer_form_options_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:create")),
):
    """Return create/import form options for pending AI phone customers."""
    return success_response(list_ai_phone_pending_customer_form_options(db), get_request_id())


@router.post("/create")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="CREATE",
    action="crm:ai-customer-lead:create",
    default_content="单个创建AI手机待分配客户",
    is_sensitive=True,
)
def create_pending_customer_route(
    payload: dict[str, object] = Body(...),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:create")),
):
    """Create one pending AI phone customer."""
    result = create_ai_phone_pending_customer(db, payload, current_user)
    db.commit()
    return success_response(result, get_request_id(), status_code=201)


@router.post("/import")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="IMPORT",
    action="crm:ai-customer-lead:import",
    default_content="批量导入AI手机待分配客户",
    is_sensitive=True,
)
def import_pending_customers_route(
    payload: dict[str, object] = Body(...),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:import")),
):
    """Submit one pending AI phone customer import task."""
    result = import_ai_phone_pending_customers(db, payload, current_user)
    db.commit()
    return success_response(result, get_request_id())


@router.get("/import-histories")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="PRIVATE_ACCESS",
    action="crm:ai-customer-lead:import-history",
    default_content="查看AI手机待分配客户导入历史",
    is_sensitive=True,
    record_query=True,
)
def list_pending_customer_import_histories_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, alias="pageSize", ge=1, le=100),
    detail_page: int = Query(1, alias="detailPage", ge=1),
    detail_page_size: int = Query(10, alias="detailPageSize", ge=1, le=100),
    import_task_id: str | None = Query(None, alias="importTaskId", max_length=128),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:import-history")),
):
    """List pending AI phone customer import histories."""
    data = list_ai_phone_pending_customer_import_histories(
        db,
        page=page,
        page_size=page_size,
        detail_page=detail_page,
        detail_page_size=detail_page_size,
        import_task_id=import_task_id,
    )
    return success_response(data, get_request_id())


@router.post("/assign")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="BATCH_ASSIGN",
    action="crm:ai-customer-lead:assign",
    default_content="批量分配AI手机客户线索",
    is_sensitive=True,
)
def assign_customer_leads_route(
    payload: dict[str, object] = Body(...),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:assign")),
):
    """Assign AI phone customer leads."""
    result = assign_ai_phone_customer_leads(db, payload, current_user)
    db.commit()
    return success_response(result, get_request_id())


@router.post("/recycle")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="BATCH_RELEASE",
    action="crm:ai-customer-lead:recycle",
    default_content="批量回收AI手机客户线索至公海池",
    is_sensitive=True,
)
def recycle_customer_leads_route(
    payload: dict[str, object] = Body(...),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:recycle")),
):
    """Recycle AI phone customer leads into public pool."""
    result = recycle_ai_phone_customer_leads(db, payload, current_user)
    db.commit()
    return success_response(result, get_request_id())


@router.post("/claim")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="BATCH_CLAIM",
    action="crm:ai-customer-lead:claim",
    default_content="批量领取AI手机客户线索",
    is_sensitive=True,
)
def claim_customer_leads_route(
    payload: dict[str, object] = Body(...),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:claim")),
):
    """Claim AI phone customer leads from public pool."""
    result = claim_ai_phone_customer_leads(db, payload, current_user)
    db.commit()
    return success_response(result, get_request_id())


@router.post("/delete")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="DELETE",
    action="crm:ai-customer-lead:delete",
    default_content="删除AI手机客户线索",
    is_sensitive=True,
)
def delete_customer_leads_route(
    payload: dict[str, object] = Body(...),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:delete")),
):
    """Delete pending or public-pool AI phone customers."""
    result = delete_ai_phone_customer_leads(db, payload, current_user)
    db.commit()
    return success_response(result, get_request_id())


@router.put("/{customer_id}")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="UPDATE",
    action="crm:ai-customer-lead:update",
    default_content="编辑AI手机客户线索",
    is_sensitive=True,
)
def update_customer_lead_route(
    customer_id: int,
    payload: dict[str, object] = Body(...),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:update")),
):
    """Update one AI phone customer lead."""
    result = update_ai_phone_customer_lead(db, customer_id, payload, current_user)
    db.commit()
    return success_response(result, get_request_id())


@router.post("/{customer_id}/sync-detail")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="SYNC",
    action="crm:ai-customer-lead:sync-detail",
    default_content="同步AI手机单个客户详情和跟进记录",
    is_sensitive=True,
)
def sync_customer_lead_detail_route(
    customer_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:sync-detail")),
):
    """Synchronize latest details and follow records for one AI phone customer."""
    result = sync_one_ai_phone_customer_detail(customer_id)
    if result.get("basicFailed") and result.get("followFailed"):
        set_audit_content(f"同步AI手机客户详情失败：客户ID {customer_id}")
    else:
        set_audit_content(
            f"同步AI手机客户详情：客户ID {customer_id}，"
            f"基础资料{'成功' if result.get('basicSynced') else '失败'}，"
            f"跟进记录{'成功' if result.get('followSynced') else '失败'}，"
            f"新增跟进{result.get('followCreatedCount', 0)}条，更新跟进{result.get('followUpdatedCount', 0)}条"
        )
    set_audit_target("ai_phone_customer", customer_id, f"AI手机客户 {customer_id}")
    set_audit_diff(result)
    return success_response(result, get_request_id())


@router.get("/{customer_id}")
@audit_log(
    module="crm",
    module_name="CRM管理",
    operation_type="PRIVATE_ACCESS",
    action="crm:ai-customer-lead:detail",
    default_content="查看AI手机客户线索详情",
    is_sensitive=True,
    record_query=True,
)
def get_customer_lead_detail_route(
    customer_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:ai-customer-lead:detail")),
):
    """Return AI phone customer lead detail."""
    return success_response(get_ai_phone_customer_detail(db, customer_id, current_user=current_user), get_request_id())
