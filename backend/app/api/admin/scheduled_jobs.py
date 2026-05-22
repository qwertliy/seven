from __future__ import annotations

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.scheduled_jobs import (
    create_scheduled_job,
    get_scheduled_job,
    list_scheduled_job_run_logs,
    list_scheduled_job_runs,
    list_scheduled_jobs,
    toggle_scheduled_job,
    update_scheduled_job,
)
from app.services.scheduled_job_scheduler import run_scheduled_job


router = APIRouter()


class ScheduledJobRequest(BaseModel):
    """Scheduled job request payload."""

    jobCode: str = Field(..., min_length=1, max_length=64)
    jobName: str = Field(..., min_length=1, max_length=128)
    category: str = Field(..., min_length=1, max_length=32)
    handlerKey: str = Field(..., min_length=1, max_length=64)
    scheduleType: str = Field(default="INTERVAL", max_length=32)
    intervalMinutes: int = Field(default=30, ge=1, le=1440)
    lookbackMinutes: int = Field(default=35, ge=1, le=10080)
    enabled: bool = True
    nextRunAt: str | None = Field(default=None, max_length=32)
    maxConcurrency: int = Field(default=1, ge=1, le=20)
    batchSize: int = Field(default=20, ge=1, le=500)
    retryCount: int = Field(default=3, ge=0, le=20)
    timeoutSeconds: int = Field(default=120, ge=1, le=7200)
    settings: dict | None = None
    remark: str | None = Field(default=None, max_length=500)


class ScheduledJobUpdateRequest(BaseModel):
    """Scheduled job update payload."""

    jobName: str | None = Field(default=None, max_length=128)
    category: str | None = Field(default=None, max_length=32)
    handlerKey: str | None = Field(default=None, max_length=64)
    scheduleType: str | None = Field(default=None, max_length=32)
    intervalMinutes: int | None = Field(default=None, ge=1, le=1440)
    lookbackMinutes: int | None = Field(default=None, ge=1, le=10080)
    enabled: bool | None = None
    nextRunAt: str | None = Field(default=None, max_length=32)
    maxConcurrency: int | None = Field(default=None, ge=1, le=20)
    batchSize: int | None = Field(default=None, ge=1, le=500)
    retryCount: int | None = Field(default=None, ge=0, le=20)
    timeoutSeconds: int | None = Field(default=None, ge=1, le=7200)
    settings: dict | None = None
    remark: str | None = Field(default=None, max_length=500)


@router.get("/system/scheduled-jobs")
def list_scheduled_jobs_route(
    category: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:scheduled-job")),
):
    """List global scheduled jobs."""
    return success_response({"items": list_scheduled_jobs(db, category=category, keyword=keyword)}, get_request_id())


@router.get("/system/scheduled-jobs/{job_id}")
def get_scheduled_job_route(
    job_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:scheduled-job:detail")),
):
    """Return one scheduled job."""
    return success_response(get_scheduled_job(db, job_id), get_request_id())


@router.get("/system/scheduled-jobs/{job_id}/runs")
def list_scheduled_job_runs_route(
    job_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:scheduled-job:log")),
):
    """List run records for one scheduled job."""
    return success_response(list_scheduled_job_runs(db, job_id, page=page, page_size=page_size), get_request_id())


@router.get("/system/scheduled-job-runs/{run_id}/logs")
def get_scheduled_job_run_logs_route(
    run_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:scheduled-job:log")),
):
    """List logs for one scheduled job run."""
    return success_response(list_scheduled_job_run_logs(db, run_id), get_request_id())


@router.post("/system/scheduled-jobs")
@audit_log(
    module="system",
    module_name="系统管理",
    operation_type="CREATE",
    action="system:scheduled-job:create",
    default_content="新增定时任务",
)
def create_scheduled_job_route(
    payload: ScheduledJobRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:scheduled-job:create")),
):
    """Create one scheduled job."""
    return success_response(create_scheduled_job(db, payload.model_dump(), current_user), get_request_id(), status_code=201)


@router.put("/system/scheduled-jobs/{job_id}")
@audit_log(
    module="system",
    module_name="系统管理",
    operation_type="UPDATE",
    action="system:scheduled-job:update",
    default_content="修改定时任务",
)
def update_scheduled_job_route(
    job_id: int,
    payload: ScheduledJobUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:scheduled-job:update")),
):
    """Update one scheduled job."""
    return success_response(update_scheduled_job(db, job_id, payload.model_dump(exclude_unset=True), current_user), get_request_id())


@router.post("/system/scheduled-jobs/{job_id}/enable")
@audit_log(
    module="system",
    module_name="系统管理",
    operation_type="UPDATE",
    action="system:scheduled-job:update",
    default_content="启用定时任务",
)
def enable_scheduled_job_route(
    job_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:scheduled-job:update")),
):
    """Enable one scheduled job."""
    return success_response(toggle_scheduled_job(db, job_id, True, current_user), get_request_id())


@router.post("/system/scheduled-jobs/{job_id}/disable")
@audit_log(
    module="system",
    module_name="系统管理",
    operation_type="UPDATE",
    action="system:scheduled-job:update",
    default_content="停用定时任务",
)
def disable_scheduled_job_route(
    job_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:scheduled-job:update")),
):
    """Disable one scheduled job."""
    return success_response(toggle_scheduled_job(db, job_id, False, current_user), get_request_id())


@router.post("/system/scheduled-jobs/{job_id}/run")
@audit_log(
    module="system",
    module_name="系统管理",
    operation_type="EXECUTE",
    action="system:scheduled-job:run",
    default_content="执行定时任务",
)
def run_scheduled_job_route(
    job_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:scheduled-job:run")),
):
    """Run one scheduled job immediately."""
    return success_response(run_scheduled_job(db, job_id, trigger_type="MANUAL", operator_id=current_user.id), get_request_id())
