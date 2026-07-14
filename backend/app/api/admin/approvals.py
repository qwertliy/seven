from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.core.operation_audit import audit_log
from app.models.auth import UnifiedUser
from app.schemas.approval import (
    ApprovalBizSubmitRequest,
    ApprovalDefinitionCreateRequest,
    ApprovalDefinitionPublishRequest,
    ApprovalDefinitionUpdateRequest,
    ApprovalDefinitionVersionCreateRequest,
    ApprovalDefinitionVersionSaveRequest,
    ApprovalFeishuCallbackRequest,
    ApprovalInstanceCancelRequest,
    ApprovalTaskBatchApproveRequest,
    ApprovalTaskBatchRejectRequest,
    ApprovalTaskCommentRequest,
    ApprovalTaskTransferRequest,
    ApprovalTriggerCreateRequest,
    ApprovalTriggerUpdateRequest,
)
from app.services.badge_counts import get_admin_badge_counts
from app.services.approval_engine import (
    batch_approve_tasks,
    batch_reject_tasks,
    approve_task,
    cancel_approval_instance,
    count_my_pending_approval_tasks,
    create_approval_definition,
    create_approval_definition_version,
    create_approval_trigger,
    delete_approval_trigger,
    get_approval_definition_detail,
    get_approval_instance_stats,
    get_approval_instance_detail,
    list_biz_approval_history,
    get_biz_approval_summary,
    get_biz_approval_timeline,
    handle_feishu_approval_callback,
    list_approval_definition_versions,
    list_approval_definitions,
    list_approval_instances,
    list_approval_triggers,
    list_cc_records,
    list_my_approval_tasks,
    mark_all_cc_records_read,
    mark_cc_record_read,
    publish_approval_definition_draft,
    publish_approval_definition_version,
    reject_task,
    save_approval_definition_draft,
    save_approval_definition_version,
    serialize_approval_definition,
    serialize_approval_definition_version,
    serialize_approval_instance,
    serialize_approval_task,
    submit_c_contract_for_approval,
    submit_contract_for_approval,
    transfer_task,
    trigger_contract_auto_submit,
    update_approval_definition,
    update_approval_trigger,
    disable_approval_definition_version,
)

router = APIRouter()


@router.get("/approval/definitions")
def list_approval_definitions_route(
    keyword: str | None = Query(default=None),
    biz_type: str | None = Query(default=None, alias="bizType"),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition")),
):
    """List approval definitions."""
    items, total = list_approval_definitions(
        db,
        keyword=keyword,
        biz_type=biz_type,
        status=status,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total},
        get_request_id(),
    )


@router.post("/approval/definitions")
def create_approval_definition_route(
    payload: ApprovalDefinitionCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:create")),
):
    """Create one approval definition."""
    item = create_approval_definition(
        db,
        code=payload.code,
        name=payload.name,
        biz_type=payload.biz_type,
        category=payload.category,
        description=payload.description,
        operator=current_user,
    )
    detail = get_approval_definition_detail(db, item.id)
    return success_response(detail, get_request_id(), status_code=201)


@router.put("/approval/definitions/{definition_id}")
def update_approval_definition_route(
    definition_id: int,
    payload: ApprovalDefinitionUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:update")),
):
    """Update one approval definition."""
    item = update_approval_definition(
        db,
        definition_id,
        name=payload.name,
        category=payload.category,
        status=payload.status,
        description=payload.description,
        operator=current_user,
    )
    detail = get_approval_definition_detail(db, item.id)
    return success_response(detail, get_request_id())


@router.get("/approval/definitions/{definition_id}")
def get_approval_definition_detail_route(
    definition_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition")),
):
    """Get one approval definition detail."""
    return success_response(get_approval_definition_detail(db, definition_id), get_request_id())


@router.get("/approval/definitions/{definition_id}/versions")
def list_approval_definition_versions_route(
    definition_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition")),
):
    """List approval definition versions."""
    return success_response(list_approval_definition_versions(db, definition_id), get_request_id())


@router.post("/approval/definitions/{definition_id}/versions")
def create_approval_definition_version_route(
    definition_id: int,
    payload: ApprovalDefinitionVersionCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:update")),
):
    """Create one draft version."""
    item = create_approval_definition_version(
        db,
        definition_id,
        remark=payload.remark,
        operator=current_user,
    )
    return success_response(serialize_approval_definition_version(item), get_request_id(), status_code=201)


@router.put("/approval/definitions/{definition_id}/versions/{version_id}/dsl")
def save_approval_definition_version_route(
    definition_id: int,
    version_id: int,
    payload: ApprovalDefinitionVersionSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:update")),
):
    """Save one draft DSL payload."""
    item = save_approval_definition_version(
        db,
        version_id,
        dsl_json=payload.dsl_json,
        variables_schema=payload.variables_schema,
        remark=payload.remark,
        operator=current_user,
    )
    return success_response(serialize_approval_definition_version(item), get_request_id())


@router.put("/approval/definitions/{definition_id}/draft")
def save_approval_definition_draft_route(
    definition_id: int,
    payload: ApprovalDefinitionVersionSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:update")),
):
    """Save one approval definition draft."""
    item = save_approval_definition_draft(
        db,
        definition_id,
        dsl_json=payload.dsl_json,
        variables_schema=payload.variables_schema,
        remark=payload.remark,
        operator=current_user,
    )
    return success_response(serialize_approval_definition_version(item), get_request_id())


@router.post("/approval/definitions/{definition_id}/versions/{version_id}/publish")
def publish_approval_definition_version_route(
    definition_id: int,
    version_id: int,
    payload: ApprovalDefinitionPublishRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:publish")),
):
    """Publish one approval version."""
    item = publish_approval_definition_version(
        db,
        version_id,
        remark=payload.remark,
        operator=current_user,
    )
    return success_response(serialize_approval_definition_version(item), get_request_id())


@router.post("/approval/definitions/{definition_id}/draft/publish")
def publish_approval_definition_draft_route(
    definition_id: int,
    payload: ApprovalDefinitionPublishRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:publish")),
):
    """Publish one approval definition draft."""
    item = publish_approval_definition_draft(
        db,
        definition_id,
        remark=payload.remark,
        operator=current_user,
    )
    return success_response(serialize_approval_definition_version(item), get_request_id())


@router.post("/approval/definitions/{definition_id}/versions/{version_id}/disable")
def disable_approval_definition_version_route(
    definition_id: int,
    version_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:publish")),
):
    """Disable one approval version."""
    item = disable_approval_definition_version(db, version_id, operator=current_user)
    return success_response(serialize_approval_definition_version(item), get_request_id())


@router.get("/approval/definitions/{definition_id}/triggers")
def list_approval_triggers_route(
    definition_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition")),
):
    """List approval triggers."""
    return success_response(list_approval_triggers(db, definition_id), get_request_id())


@router.post("/approval/definitions/{definition_id}/triggers")
def create_approval_trigger_route(
    definition_id: int,
    payload: ApprovalTriggerCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:update")),
):
    """Create one approval trigger."""
    item = create_approval_trigger(
        db,
        definition_id,
        trigger_type=payload.trigger_type,
        trigger_action=payload.trigger_action,
        trigger_status_from=payload.trigger_status_from,
        trigger_status_to=payload.trigger_status_to,
        condition_group=payload.condition_group,
        enabled=payload.enabled,
        sort=payload.sort,
        remark=payload.remark,
        operator=current_user,
    )
    return success_response(item and {
        "id": item.id,
        "definitionId": item.definition_id,
        "triggerType": item.trigger_type,
        "triggerAction": item.trigger_action,
        "triggerStatusFrom": item.trigger_status_from,
        "triggerStatusTo": item.trigger_status_to,
        "conditionGroup": item.condition_group,
        "enabled": item.enabled,
        "sort": item.sort,
        "remark": item.remark,
    }, get_request_id(), status_code=201)


@router.put("/approval/triggers/{trigger_id}")
def update_approval_trigger_route(
    trigger_id: int,
    payload: ApprovalTriggerUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:update")),
):
    """Update one approval trigger."""
    item = update_approval_trigger(
        db,
        trigger_id,
        trigger_type=payload.trigger_type,
        trigger_action=payload.trigger_action,
        trigger_status_from=payload.trigger_status_from,
        trigger_status_to=payload.trigger_status_to,
        condition_group=payload.condition_group,
        enabled=payload.enabled,
        sort=payload.sort,
        remark=payload.remark,
        operator=current_user,
    )
    return success_response({
        "id": item.id,
        "definitionId": item.definition_id,
        "triggerType": item.trigger_type,
        "triggerAction": item.trigger_action,
        "triggerStatusFrom": item.trigger_status_from,
        "triggerStatusTo": item.trigger_status_to,
        "conditionGroup": item.condition_group,
        "enabled": item.enabled,
        "sort": item.sort,
        "remark": item.remark,
    }, get_request_id())


@router.delete("/approval/triggers/{trigger_id}")
def delete_approval_trigger_route(
    trigger_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:definition:update")),
):
    """Delete one approval trigger."""
    delete_approval_trigger(db, trigger_id, operator=current_user)
    return success_response({"deleted": True}, get_request_id())


@router.get("/approval/instances")
def list_approval_instances_route(
    biz_type: str | None = Query(default=None, alias="bizType"),
    status: str | None = Query(default=None),
    applicant_id: int | None = Query(default=None, alias="applicantId"),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:instance:view")),
):
    """List approval instances."""
    items, total = list_approval_instances(
        db,
        biz_type=biz_type,
        status=status,
        applicant_id=applicant_id,
        keyword=keyword,
        page=page,
        page_size=page_size,
        current_user=current_user,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total},
        get_request_id(),
    )


@router.get("/approval/instances/stats")
def get_approval_instance_stats_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:instance:view")),
):
    """Get approval instance status stats."""
    return success_response(get_approval_instance_stats(db, current_user), get_request_id())


@router.get("/approval/instances/{instance_id}")
def get_approval_instance_detail_route(
    instance_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Get one approval instance detail."""
    return success_response(get_approval_instance_detail(db, instance_id, current_user), get_request_id())


@router.post("/approval/instances/{instance_id}/cancel")
@audit_log(module="approval", module_name="审批管理", operation_type="CANCEL", action="approval:instance:cancel", default_content="撤回审批")
def cancel_approval_instance_route(
    instance_id: int,
    payload: ApprovalInstanceCancelRequest,
    force: bool = Query(default=False),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:instance:cancel")),
):
    """Cancel one approval instance."""
    item = cancel_approval_instance(
        db,
        instance_id=instance_id,
        comment=payload.comment,
        operator=current_user,
        force=force,
    )
    return success_response(serialize_approval_instance(item), get_request_id())


@router.get("/approval/tasks/todo")
def list_my_todo_tasks_route(
    biz_type: str | None = Query(default=None, alias="bizType"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:task")),
):
    """List current user's todo tasks."""
    items, total, biz_type_stats = list_my_approval_tasks(
        db,
        current_user=current_user,
        status="TODO",
        biz_type=biz_type,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "total": total, "page": page, "pageSize": page_size, "bizTypeStats": biz_type_stats},
        get_request_id(),
    )


@router.get("/approval/tasks/todo-count")
def get_my_todo_task_count_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:task")),
):
    """Get current user's todo task count."""
    badge_counts = get_admin_badge_counts(db, current_user)
    return success_response({"count": badge_counts["approvalTodoCount"]}, get_request_id())


@router.get("/approval/tasks/done")
def list_my_done_tasks_route(
    biz_type: str | None = Query(default=None, alias="bizType"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:task")),
):
    """List current user's processed tasks."""
    items, total, biz_type_stats = list_my_approval_tasks(
        db,
        current_user=current_user,
        status="DONE",
        biz_type=biz_type,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "total": total, "page": page, "pageSize": page_size, "bizTypeStats": biz_type_stats},
        get_request_id(),
    )


@router.get("/approval/tasks/cc")
def list_my_cc_tasks_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:cc")),
):
    """List cc records for current user."""
    return success_response(list_cc_records(db, current_user=current_user), get_request_id())


@router.post("/approval/tasks/cc/{cc_record_id}/read")
@audit_log(module="approval", module_name="审批管理", operation_type="READ", action="approval:cc:read", default_content="标记抄送已读")
def mark_cc_record_read_route(
    cc_record_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:cc:read")),
):
    """Mark one cc record as read."""
    item = mark_cc_record_read(db, cc_record_id=cc_record_id, current_user=current_user)
    return success_response(
        {"id": item.id, "status": item.status, "readAt": item.read_at},
        get_request_id(),
    )


@router.post("/approval/tasks/cc/read-all")
@audit_log(module="approval", module_name="审批管理", operation_type="READ_ALL", action="approval:cc:read", default_content="全部抄送已读")
def mark_all_cc_records_read_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:cc:read")),
):
    """Mark all cc records as read."""
    return success_response(
        {"updatedCount": mark_all_cc_records_read(db, current_user=current_user)},
        get_request_id(),
    )


@router.post("/approval/tasks/{task_id}/approve")
def approve_task_route(
    task_id: int,
    payload: ApprovalTaskCommentRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:task:approve")),
):
    """Approve one task."""
    item = approve_task(db, task_id=task_id, comment=payload.comment, operator=current_user)
    return success_response(serialize_approval_task(item, current_user.real_name), get_request_id())


@router.post("/approval/tasks/batch-approve")
@audit_log(module="approval", module_name="审批管理", operation_type="BATCH_APPROVE", action="approval:task:approve", default_content="批量审批通过")
def batch_approve_tasks_route(
    payload: ApprovalTaskBatchApproveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:task:approve")),
):
    """Approve multiple pending tasks."""
    return success_response(
        batch_approve_tasks(db, task_ids=payload.task_ids, comment=payload.comment, operator=current_user),
        get_request_id(),
    )


@router.post("/approval/tasks/batch-reject")
@audit_log(module="approval", module_name="审批管理", operation_type="BATCH_REJECT", action="approval:task:reject", default_content="批量驳回")
def batch_reject_tasks_route(
    payload: ApprovalTaskBatchRejectRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:task:reject")),
):
    """Reject multiple pending tasks."""
    return success_response(
        batch_reject_tasks(db, task_ids=payload.task_ids, comment=payload.comment, operator=current_user),
        get_request_id(),
    )


@router.post("/approval/tasks/{task_id}/reject")
def reject_task_route(
    task_id: int,
    payload: ApprovalTaskCommentRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:task:reject")),
):
    """Reject one task."""
    item = reject_task(db, task_id=task_id, comment=payload.comment, operator=current_user)
    return success_response(serialize_approval_task(item, current_user.real_name), get_request_id())


@router.post("/approval/tasks/{task_id}/transfer")
def transfer_task_route(
    task_id: int,
    payload: ApprovalTaskTransferRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:task:transfer")),
):
    """Transfer one task."""
    item = transfer_task(
        db,
        task_id=task_id,
        target_user_id=payload.target_user_id,
        comment=payload.comment,
        operator=current_user,
    )
    return success_response(serialize_approval_task(item), get_request_id())


@router.post("/approval/biz/{biz_type}/{biz_id}/submit")
def submit_biz_approval_route(
    biz_type: str,
    biz_id: int,
    payload: ApprovalBizSubmitRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("approval:task")),
):
    """Submit one business record for approval."""
    if biz_type == "crm_contract":
        item = submit_contract_for_approval(
            db,
            contract_id=biz_id,
            operator=current_user,
            submit_source="MANUAL",
            comment=payload.comment,
        )
        return success_response(serialize_approval_instance(item, current_user.real_name), get_request_id(), status_code=201)
    if biz_type == "crm_c_contract":
        item = submit_c_contract_for_approval(
            db,
            contract_id=biz_id,
            operator=current_user,
            submit_source="MANUAL",
            comment=payload.comment,
        )
        return success_response(serialize_approval_instance(item, current_user.real_name), get_request_id(), status_code=201)
    return success_response({"unsupported": True}, get_request_id(), message="当前业务尚未接入审批")


@router.get("/approval/biz/{biz_type}/{biz_id}/summary")
def get_biz_approval_summary_route(
    biz_type: str,
    biz_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Get one business approval summary."""
    return success_response(get_biz_approval_summary(db, biz_type=biz_type, biz_id=biz_id, current_user=current_user), get_request_id())


@router.get("/approval/biz/{biz_type}/{biz_id}/timeline")
def get_biz_approval_timeline_route(
    biz_type: str,
    biz_id: int,
    instance_id: int | None = Query(default=None, alias="instanceId"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Get one business approval timeline."""
    return success_response(
        get_biz_approval_timeline(db, biz_type=biz_type, biz_id=biz_id, instance_id=instance_id, current_user=current_user),
        get_request_id(),
    )


@router.get("/approval/biz/{biz_type}/{biz_id}/history")
def get_biz_approval_history_route(
    biz_type: str,
    biz_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Get one business approval history list."""
    return success_response(list_biz_approval_history(db, biz_type=biz_type, biz_id=biz_id, current_user=current_user), get_request_id())


@router.post("/approval/biz/crm-contract/{biz_id}/auto-submit")
def auto_submit_contract_approval_route(
    biz_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract:update")),
):
    """Provide one helper endpoint for contract auto-submit testing."""
    item = trigger_contract_auto_submit(db, contract_id=biz_id, operator=current_user)
    return success_response(serialize_approval_instance(item) if item else {"triggered": False}, get_request_id())


@router.post("/approval/integrations/feishu/callback")
async def handle_feishu_approval_callback_route(
    request: Request,
    db: Session = Depends(db_dependency),
):
    """Handle one normalized Feishu approval callback."""
    raw_payload = await request.json()
    if not isinstance(raw_payload, dict):
        raw_payload = {}
    challenge = raw_payload.get("challenge")
    if challenge:
        return JSONResponse({"challenge": challenge})

    payload = ApprovalFeishuCallbackRequest.model_validate(raw_payload)
    data = handle_feishu_approval_callback(
        db,
        event_id=payload.event_id,
        event_type=payload.event_type,
        instance_code=payload.instance_code,
        action=payload.action,
        operator_user_id=payload.operator_user_id,
        comment=payload.comment,
        payload=raw_payload,
    )
    if isinstance(data, dict) and data.get("challenge"):
        return JSONResponse({"challenge": data["challenge"]})
    return success_response(data, get_request_id())
