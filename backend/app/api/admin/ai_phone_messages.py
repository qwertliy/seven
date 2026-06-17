from __future__ import annotations

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.ai_phone_messages import (
    create_sync_job,
    dispatch_due_ai_phone_sync_jobs,
    get_call_record_detail,
    get_sync_job,
    get_visit_record_detail,
    list_ai_phone_departments,
    list_call_records,
    list_sms_records,
    list_sync_jobs,
    list_sync_run_logs,
    list_sync_runs,
    list_visit_records,
    list_wechat_call_records,
    run_sync_job,
    sync_call_record_detail,
    update_sync_job,
)

router = APIRouter(prefix="/ai-phone/messages")


class SyncJobRequest(BaseModel):
    """AI phone sync job request payload."""

    jobCode: str = Field(..., min_length=1, max_length=64)
    jobName: str = Field(..., min_length=1, max_length=128)
    syncType: str = Field(..., min_length=1, max_length=32)
    handlerKey: str | None = Field(default=None, max_length=64)
    intervalMinutes: int = Field(default=30, ge=1, le=1440)
    lookbackMinutes: int = Field(default=35, ge=1, le=10080)
    enabled: bool = True
    nextRunAt: str | None = Field(default=None, max_length=32)
    settings: dict | None = None


class SyncJobUpdateRequest(BaseModel):
    """AI phone sync job update payload."""

    jobName: str | None = Field(default=None, max_length=128)
    syncType: str | None = Field(default=None, max_length=32)
    handlerKey: str | None = Field(default=None, max_length=64)
    intervalMinutes: int | None = Field(default=None, ge=1, le=1440)
    lookbackMinutes: int | None = Field(default=None, ge=1, le=10080)
    enabled: bool | None = None
    nextRunAt: str | None = Field(default=None, max_length=32)
    settings: dict | None = None


@router.get("/departments")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:view",
    default_content="查看AI手机组织架构",
    is_sensitive=True,
    record_query=True,
)
def list_departments_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:view")),
):
    """Return cached AI phone departments."""
    return success_response({"items": list_ai_phone_departments(db)}, get_request_id())


@router.get("/calls")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:call:list",
    default_content="查看手机通话记录",
    is_sensitive=True,
    record_query=True,
)
def list_calls_route(
    keyword: str | None = Query(None, max_length=80),
    department_external_id: str | None = Query(None, alias="departmentExternalId", max_length=128),
    employee_name: str | None = Query(None, alias="employeeName", max_length=128),
    start_time: str | None = Query(None, alias="startTime", max_length=32),
    end_time: str | None = Query(None, alias="endTime", max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:call:list")),
):
    """List local call records."""
    data = list_call_records(
        db,
        keyword=keyword,
        department_external_id=department_external_id,
        employee_name=employee_name,
        start_time=start_time,
        end_time=end_time,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())


@router.get("/calls/{call_record_id}")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:call:detail",
    default_content="查看手机通话详情",
    is_sensitive=True,
    record_query=True,
)
def get_call_detail_route(
    call_record_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:call:detail")),
):
    """Return one call record detail."""
    data = get_call_record_detail(db, call_record_id)
    return success_response(data, get_request_id())


@router.post("/calls/{call_record_id}/sync-detail")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="UPDATE",
    action="ai-phone:message:call:detail",
    default_content="同步手机通话详情",
    is_sensitive=True,
)
def sync_call_detail_route(
    call_record_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:call:detail")),
):
    """Synchronize one call detail on demand."""
    detail = sync_call_record_detail(db, call_record_id)
    return success_response({"detail": detail.id}, get_request_id())


@router.get("/sms")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:sms:list",
    default_content="查看手机短信记录",
    is_sensitive=True,
    record_query=True,
)
def list_sms_route(
    keyword: str | None = Query(None, max_length=80),
    department_external_id: str | None = Query(None, alias="departmentExternalId", max_length=128),
    start_time: str | None = Query(None, alias="startTime", max_length=32),
    end_time: str | None = Query(None, alias="endTime", max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:sms:list")),
):
    """List local SMS records."""
    data = list_sms_records(
        db,
        keyword=keyword,
        department_external_id=department_external_id,
        start_time=start_time,
        end_time=end_time,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())


@router.get("/wechat-calls")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:wechat-call:list",
    default_content="查看微信语音记录",
    is_sensitive=True,
    record_query=True,
)
def list_wechat_calls_route(
    keyword: str | None = Query(None, max_length=80),
    department_external_id: str | None = Query(None, alias="departmentExternalId", max_length=128),
    start_time: str | None = Query(None, alias="startTime", max_length=32),
    end_time: str | None = Query(None, alias="endTime", max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:wechat-call:list")),
):
    """List local WeChat call records."""
    data = list_wechat_call_records(
        db,
        keyword=keyword,
        department_external_id=department_external_id,
        start_time=start_time,
        end_time=end_time,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())


@router.get("/visits")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:visit:list",
    default_content="查看面谈拜访记录",
    is_sensitive=True,
    record_query=True,
)
def list_visits_route(
    keyword: str | None = Query(None, max_length=80),
    department_external_id: str | None = Query(None, alias="departmentExternalId", max_length=128),
    start_time: str | None = Query(None, alias="startTime", max_length=32),
    end_time: str | None = Query(None, alias="endTime", max_length=32),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:visit:list")),
):
    """List local visit records."""
    data = list_visit_records(
        db,
        keyword=keyword,
        department_external_id=department_external_id,
        start_time=start_time,
        end_time=end_time,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())


@router.get("/visits/{visit_record_id}")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:visit:detail",
    default_content="查看面谈拜访详情",
    is_sensitive=True,
    record_query=True,
)
def get_visit_detail_route(
    visit_record_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:visit:detail")),
):
    """Return one visit record detail."""
    data = get_visit_record_detail(db, visit_record_id)
    return success_response(data, get_request_id())


@router.get("/sync-jobs")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:sync-job:list",
    default_content="查看AI消息同步任务",
    is_sensitive=True,
    record_query=True,
)
def list_sync_jobs_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:sync-job:list")),
):
    """List sync jobs."""
    return success_response({"items": list_sync_jobs(db)}, get_request_id())


@router.get("/sync-jobs/{job_id}")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:sync-job:detail",
    default_content="查看AI消息同步任务详情",
    is_sensitive=True,
    record_query=True,
)
def get_sync_job_route(
    job_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:sync-job:detail")),
):
    """Return one sync job."""
    return success_response(get_sync_job(db, job_id), get_request_id())


@router.get("/sync-jobs/{job_id}/runs")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:sync-job:run-log:list",
    default_content="查看AI消息同步执行记录",
    is_sensitive=True,
    record_query=True,
)
def list_sync_job_runs_route(
    job_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:sync-job:run-log:list")),
):
    """List run history for one sync job."""
    return success_response(list_sync_runs(db, job_id, page=page, page_size=page_size), get_request_id())


@router.get("/sync-runs/{run_id}/logs")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:message:sync-job:run-log:list",
    default_content="查看AI消息同步执行日志",
    is_sensitive=True,
    record_query=True,
)
def list_sync_run_logs_route(
    run_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:sync-job:run-log:list")),
):
    """List logs for one sync run."""
    return success_response({"items": list_sync_run_logs(db, run_id)}, get_request_id())


@router.post("/sync-jobs")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="CREATE",
    action="ai-phone:message:sync-job:create",
    default_content="新增AI消息同步任务",
    is_sensitive=True,
)
def create_sync_job_route(
    payload: SyncJobRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:sync-job:create")),
):
    """Create one sync job."""
    return success_response(create_sync_job(db, payload.model_dump(), current_user), get_request_id(), status_code=201)


@router.put("/sync-jobs/{job_id}")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="UPDATE",
    action="ai-phone:message:sync-job:update",
    default_content="修改AI消息同步任务",
    is_sensitive=True,
)
def update_sync_job_route(
    job_id: int,
    payload: SyncJobUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:sync-job:update")),
):
    """Update one sync job."""
    return success_response(update_sync_job(db, job_id, payload.model_dump(exclude_unset=True), current_user), get_request_id())


@router.post("/sync-jobs/{job_id}/run")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="UPDATE",
    action="ai-phone:message:sync-job:run",
    default_content="手动执行AI消息同步任务",
    is_sensitive=True,
)
def run_sync_job_route(
    job_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:sync-job:run")),
):
    """Run one sync job immediately."""
    return success_response(run_sync_job(db, job_id, current_user), get_request_id())


@router.post("/sync-jobs/dispatch-due")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="UPDATE",
    action="ai-phone:message:sync-job:run",
    default_content="扫描并执行到期AI消息同步任务",
    is_sensitive=True,
)
def dispatch_due_sync_jobs_route(
    batch_size: int = Query(5, alias="batchSize", ge=1, le=50),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:message:sync-job:run")),
):
    """Dispatch due sync jobs."""
    return success_response(dispatch_due_ai_phone_sync_jobs(db, batch_size=batch_size), get_request_id())
