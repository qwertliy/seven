from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.scheduled_job import ScheduledJob, ScheduledJobCheckpoint, ScheduledJobRun, ScheduledJobRunLog


DEFAULT_WORKER_INTERVAL_SECONDS = 5
DEFAULT_STATION_PASSWORD = "Gg123456*"
DEFAULT_SCHEDULE_TIMEZONE = ZoneInfo("Asia/Shanghai")

HANDLER_LABELS = {
    "ai_phone_message_sync": "AI消息同步",
    "ai_phone_employee_sync": "AI手机员工同步",
    "ai_phone_customer_sync": "AI客户同步",
    "fire_operator_station_sync": "鉴定站同步",
    "baiwang_invoice_compensation": "百望开票补偿",
}

CATEGORY_LABELS = {
    "AI_PHONE": "AI手机",
    "EDUCATION": "教务管理",
    "PAYMENT": "财务管理",
    "SYSTEM": "系统管理",
}


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _serialize_timestamp(value: datetime | None) -> str | None:
    """Serialize one datetime for JSON responses."""
    return value.isoformat() if value else None


def _parse_datetime(value: str | None) -> datetime | None:
    """Parse one datetime text into an aware datetime."""
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _normalize_job_code(value: Any) -> str:
    """Normalize one job code."""
    job_code = str(value or "").strip()
    if not job_code:
        raise AppError("SCHEDULED-JOB-CODE-INVALID", "任务编码不能为空", 400)
    return job_code


def _normalize_handler_key(value: Any) -> str:
    """Normalize one handler key."""
    handler_key = str(value or "").strip()
    if handler_key not in HANDLER_LABELS:
        raise AppError("SCHEDULED-JOB-HANDLER-INVALID", "任务处理器不正确", 400)
    return handler_key


def _normalize_category(value: Any) -> str:
    """Normalize one job category."""
    category = str(value or "").strip().upper()
    if category not in CATEGORY_LABELS:
        raise AppError("SCHEDULED-JOB-CATEGORY-INVALID", "任务分类不正确", 400)
    return category


def _default_next_run_at(interval_minutes: int) -> datetime:
    """Return default next run datetime."""
    return _now() + timedelta(minutes=max(1, interval_minutes))


def _parse_daily_run_at(settings: dict[str, Any] | None) -> tuple[int, int] | None:
    """Return daily run time from settings if available."""
    if not isinstance(settings, dict):
        return None
    run_at = str(settings.get("runAt") or "").strip()
    if not run_at or ":" not in run_at:
        return None
    hour_text, minute_text = run_at.split(":", 1)
    try:
        hour = max(0, min(23, int(hour_text)))
        minute = max(0, min(59, int(minute_text)))
    except ValueError:
        return None
    return hour, minute


def _daily_next_run_at(settings: dict[str, Any] | None) -> datetime | None:
    """Return next daily run datetime in UTC based on settings.runAt."""
    daily_run_at = _parse_daily_run_at(settings)
    if daily_run_at is None:
        return None
    return _daily_next_run_at_from_clock(*daily_run_at)


def _daily_next_run_at_from_clock(hour: int, minute: int) -> datetime:
    """Return next daily run datetime from a Beijing clock time."""
    now = datetime.now(DEFAULT_SCHEDULE_TIMEZONE)
    scheduled_today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if scheduled_today <= now:
        scheduled_today += timedelta(days=1)
    return scheduled_today.astimezone(UTC)


def serialize_scheduled_job(row: ScheduledJob) -> dict[str, Any]:
    """Serialize one scheduled job row."""
    return {
        "id": row.id,
        "jobCode": row.job_code,
        "jobName": row.job_name,
        "category": row.category,
        "categoryName": CATEGORY_LABELS.get(row.category, row.category),
        "handlerKey": row.handler_key,
        "handlerLabel": HANDLER_LABELS.get(row.handler_key, row.handler_key),
        "scheduleType": row.schedule_type,
        "intervalMinutes": row.interval_minutes,
        "lookbackMinutes": row.lookback_minutes,
        "enabled": row.enabled,
        "runningStatus": row.running_status,
        "lastRunAt": _serialize_timestamp(row.last_run_at),
        "nextRunAt": _serialize_timestamp(row.next_run_at),
        "lastSuccessAt": _serialize_timestamp(row.last_success_at),
        "lastError": row.last_error,
        "lastRunStatus": row.last_run_status,
        "lastRunSummary": row.last_run_summary or {},
        "maxConcurrency": row.max_concurrency,
        "batchSize": row.batch_size,
        "retryCount": row.retry_count,
        "timeoutSeconds": row.timeout_seconds,
        "settings": row.settings or {},
        "lastRunSnapshot": row.last_run_snapshot or {},
        "status": row.status,
        "createdAt": _serialize_timestamp(row.created_at),
        "updatedAt": _serialize_timestamp(row.updated_at),
        "remark": row.remark,
    }


def serialize_scheduled_job_run(row: ScheduledJobRun) -> dict[str, Any]:
    """Serialize one scheduled job run row."""
    return {
        "id": row.id,
        "jobId": row.job_id,
        "jobCode": row.job_code,
        "jobName": row.job_name,
        "handlerKey": row.handler_key,
        "triggerType": row.trigger_type,
        "operatorId": row.operator_id,
        "startedAt": _serialize_timestamp(row.started_at),
        "finishedAt": _serialize_timestamp(row.finished_at),
        "status": row.status,
        "durationMs": row.duration_ms,
        "scannedCount": row.scanned_count,
        "queuedCount": row.queued_count,
        "successCount": row.success_count,
        "failedCount": row.failed_count,
        "errorMessage": row.error_message,
        "requestPayload": row.request_payload or {},
        "responseSummary": row.response_summary or {},
        "responseSnapshot": row.response_snapshot or {},
        "createdAt": _serialize_timestamp(row.created_at),
        "updatedAt": _serialize_timestamp(row.updated_at),
    }


def serialize_scheduled_job_run_log(row: ScheduledJobRunLog) -> dict[str, Any]:
    """Serialize one scheduled job run log row."""
    return {
        "id": row.id,
        "runId": row.run_id,
        "jobId": row.job_id,
        "stage": row.stage,
        "level": row.level,
        "message": row.message,
        "detail": row.detail,
        "createdAt": _serialize_timestamp(row.created_at),
        "updatedAt": _serialize_timestamp(row.updated_at),
    }


def serialize_scheduled_job_checkpoint(row: ScheduledJobCheckpoint) -> dict[str, Any]:
    """Serialize one scheduled job checkpoint row."""
    return {
        "id": row.id,
        "jobCode": row.job_code,
        "syncType": row.sync_type,
        "cursorType": row.cursor_type,
        "cursorValue": row.cursor_value,
        "lastPageNo": row.last_page_no,
        "lastBusinessTime": _serialize_timestamp(row.last_business_time),
        "lastExternalId": row.last_external_id,
        "checkpointStatus": row.checkpoint_status,
        "lastSuccessAt": _serialize_timestamp(row.last_success_at),
        "lastError": row.last_error,
        "extraState": row.extra_state or {},
        "createdAt": _serialize_timestamp(row.created_at),
        "updatedAt": _serialize_timestamp(row.updated_at),
    }


def _normalize_run_status(value: str | None) -> str:
    """Normalize one scheduled job run status."""
    status = str(value or "RUNNING").strip().upper()
    if status not in {"RUNNING", "SUCCESS", "PARTIAL_SUCCESS", "FAILED", "CANCELED", "SKIPPED"}:
        raise AppError("SCHEDULED-JOB-RUN-STATUS-INVALID", "任务运行状态不正确", 400)
    return status


def create_scheduled_job_run(
    db: Session,
    *,
    job: ScheduledJob,
    trigger_type: str,
    operator_id: int | None,
    request_payload: dict[str, Any] | None = None,
) -> ScheduledJobRun:
    """Create one scheduled job run record."""
    run = ScheduledJobRun(
        job_id=job.id,
        job_code=job.job_code,
        job_name=job.job_name,
        handler_key=job.handler_key,
        trigger_type=str(trigger_type or "AUTO").strip().upper(),
        operator_id=operator_id,
        started_at=_now(),
        finished_at=None,
        status="RUNNING",
        duration_ms=None,
        scanned_count=0,
        queued_count=0,
        success_count=0,
        failed_count=0,
        error_message=None,
        request_payload=request_payload or {},
        response_summary={},
        response_snapshot={},
        created_by=operator_id,
        updated_by=operator_id,
        remark=None,
    )
    db.add(run)
    db.flush()
    return run


def append_scheduled_job_run_log(
    db: Session,
    *,
    run: ScheduledJobRun,
    job: ScheduledJob,
    stage: str,
    level: str,
    message: str,
    detail: dict[str, Any] | list[Any] | str | None = None,
    commit: bool = False,
) -> ScheduledJobRunLog:
    """Append one execution log entry for a scheduled job run."""
    log_row = ScheduledJobRunLog(
        run_id=run.id,
        job_id=job.id,
        stage=str(stage or "DEFAULT").strip()[:64],
        level=str(level or "INFO").strip().upper()[:16],
        message=str(message or "").strip()[:500] or " ",
        detail=detail,
    )
    db.add(log_row)
    db.flush()
    if commit:
        db.commit()
    return log_row


def get_scheduled_job_checkpoint(
    db: Session,
    *,
    job_code: str,
    sync_type: str,
    cursor_type: str = "PAGE",
) -> ScheduledJobCheckpoint:
    """Return or create one scheduled job checkpoint."""
    row = (
        db.query(ScheduledJobCheckpoint)
        .filter(
            ScheduledJobCheckpoint.job_code == job_code,
            ScheduledJobCheckpoint.sync_type == sync_type,
            ScheduledJobCheckpoint.cursor_type == cursor_type,
        )
        .first()
    )
    if row is None:
        row = ScheduledJobCheckpoint(
            job_code=job_code,
            sync_type=sync_type,
            cursor_type=cursor_type,
            cursor_value=None,
            last_page_no=0,
            checkpoint_status="ACTIVE",
            extra_state={},
        )
        db.add(row)
        db.flush()
    return row


def update_scheduled_job_checkpoint(
    db: Session,
    checkpoint: ScheduledJobCheckpoint,
    *,
    last_page_no: int | None = None,
    cursor_value: str | None = None,
    last_business_time: datetime | None = None,
    last_external_id: str | None = None,
    checkpoint_status: str | None = None,
    last_error: str | None = None,
    extra_state: dict[str, Any] | None = None,
) -> ScheduledJobCheckpoint:
    """Update one scheduled job checkpoint."""
    if last_page_no is not None:
        checkpoint.last_page_no = max(0, int(last_page_no))
    if cursor_value is not None:
        checkpoint.cursor_value = cursor_value
    if last_business_time is not None:
        checkpoint.last_business_time = last_business_time
    if last_external_id is not None:
        checkpoint.last_external_id = last_external_id
    if checkpoint_status is not None:
        checkpoint.checkpoint_status = checkpoint_status
    checkpoint.last_error = last_error
    if last_error is None:
        checkpoint.last_success_at = _now()
    if extra_state is not None:
        checkpoint.extra_state = extra_state
    db.add(checkpoint)
    db.flush()
    return checkpoint


def finalize_scheduled_job_run(
    db: Session,
    *,
    run: ScheduledJobRun,
    status: str,
    duration_ms: int | None = None,
    scanned_count: int = 0,
    queued_count: int = 0,
    success_count: int = 0,
    failed_count: int = 0,
    error_message: str | None = None,
    response_summary: dict[str, Any] | None = None,
    response_snapshot: dict[str, Any] | None = None,
) -> ScheduledJobRun:
    """Finalize one scheduled job run record."""
    run.status = _normalize_run_status(status)
    run.finished_at = _now()
    run.duration_ms = duration_ms
    run.scanned_count = scanned_count
    run.queued_count = queued_count
    run.success_count = success_count
    run.failed_count = failed_count
    run.error_message = error_message
    run.response_summary = response_summary or {}
    run.response_snapshot = response_snapshot or {}
    db.add(run)
    db.flush()
    return run


def list_scheduled_jobs(db: Session, *, category: str | None = None, keyword: str | None = None) -> list[dict[str, Any]]:
    """Return all scheduled jobs."""
    query = db.query(ScheduledJob)
    if category:
        query = query.filter(ScheduledJob.category == _normalize_category(category))
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(
            ScheduledJob.job_code.ilike(like) | ScheduledJob.job_name.ilike(like) | ScheduledJob.handler_key.ilike(like)
        )
    rows = query.order_by(ScheduledJob.id.desc()).all()
    return [serialize_scheduled_job(row) for row in rows]


def get_scheduled_job(db: Session, job_id: int) -> dict[str, Any]:
    """Return one scheduled job."""
    row = db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
    if row is None:
        raise AppError("SCHEDULED-JOB-NOT-FOUND", "定时任务不存在", 404)
    return serialize_scheduled_job(row)


def _audit_job(job: ScheduledJob, content: str, diff_data: dict[str, Any] | None = None) -> None:
    """Attach audit target and content for one scheduled job."""
    set_audit_target("scheduled_job", job.id, job.job_name)
    set_audit_content(content)
    if diff_data is not None:
        set_audit_diff(diff_data)


def _normalized_max_concurrency(handler_key: str, value: Any) -> int:
    """Return the max concurrency for one scheduled job handler."""
    if handler_key == "fire_operator_station_sync":
        return 5
    return max(1, int(value or 1))


def create_scheduled_job(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Create one global scheduled job."""
    settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else {}
    schedule_type = str(payload.get("scheduleType") or "INTERVAL").strip().upper()
    interval_minutes = int(payload.get("intervalMinutes") or 30)
    next_run_at = None
    if schedule_type == "DAILY":
        next_run_at = _daily_next_run_at(settings)
    if next_run_at is None:
        next_run_at = _parse_datetime(payload.get("nextRunAt")) or _default_next_run_at(interval_minutes)
    handler_key = _normalize_handler_key(payload.get("handlerKey"))
    job = ScheduledJob(
        job_code=_normalize_job_code(payload.get("jobCode")),
        job_name=str(payload.get("jobName") or "").strip(),
        category=_normalize_category(payload.get("category")),
        handler_key=handler_key,
        schedule_type=schedule_type,
        interval_minutes=interval_minutes,
        lookback_minutes=int(payload.get("lookbackMinutes") or 35),
        enabled=bool(payload.get("enabled", True)),
        running_status="IDLE",
        last_run_at=None,
        next_run_at=next_run_at,
        last_success_at=None,
        last_error=None,
        last_run_status=None,
        last_run_summary={},
        max_concurrency=_normalized_max_concurrency(handler_key, payload.get("maxConcurrency")),
        batch_size=max(1, int(payload.get("batchSize") or 20)),
        retry_count=max(0, int(payload.get("retryCount") or 3)),
        timeout_seconds=max(1, int(payload.get("timeoutSeconds") or 120)),
        settings=settings,
        last_run_snapshot=payload.get("lastRunSnapshot") if isinstance(payload.get("lastRunSnapshot"), dict) else {},
        status="ACTIVE",
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=str(payload.get("remark") or "").strip() or None,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    _audit_job(job, f"新增定时任务【{job.job_name}】", {"after": serialize_scheduled_job(job)})
    return serialize_scheduled_job(job)


def update_scheduled_job(db: Session, job_id: int, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Update one global scheduled job."""
    job = db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
    if job is None:
        raise AppError("SCHEDULED-JOB-NOT-FOUND", "定时任务不存在", 404)
    before = serialize_scheduled_job(job)
    if payload.get("jobName") is not None:
        job.job_name = str(payload.get("jobName") or "").strip()
    if payload.get("category") is not None:
        job.category = _normalize_category(payload.get("category"))
    if payload.get("handlerKey") is not None:
        job.handler_key = _normalize_handler_key(payload.get("handlerKey"))
    if payload.get("scheduleType") is not None:
        job.schedule_type = str(payload.get("scheduleType") or "INTERVAL").strip().upper()
    if payload.get("intervalMinutes") is not None:
        job.interval_minutes = max(1, int(payload.get("intervalMinutes") or 1))
    if payload.get("lookbackMinutes") is not None:
        job.lookback_minutes = max(1, int(payload.get("lookbackMinutes") or 1))
    if payload.get("enabled") is not None:
        job.enabled = bool(payload.get("enabled"))
    if payload.get("nextRunAt") is not None:
        job.next_run_at = _parse_datetime(payload.get("nextRunAt"))
    if payload.get("maxConcurrency") is not None:
        job.max_concurrency = _normalized_max_concurrency(job.handler_key, payload.get("maxConcurrency"))
    if payload.get("batchSize") is not None:
        job.batch_size = max(1, int(payload.get("batchSize") or 1))
    if payload.get("retryCount") is not None:
        job.retry_count = max(0, int(payload.get("retryCount") or 0))
    if payload.get("timeoutSeconds") is not None:
        job.timeout_seconds = max(1, int(payload.get("timeoutSeconds") or 1))
    if payload.get("settings") is not None and isinstance(payload.get("settings"), dict):
        job.settings = payload.get("settings")
    if job.schedule_type == "DAILY" and payload.get("nextRunAt") is None:
        job.next_run_at = _daily_next_run_at(job.settings)
    if payload.get("lastRunSnapshot") is not None and isinstance(payload.get("lastRunSnapshot"), dict):
        job.last_run_snapshot = payload.get("lastRunSnapshot")
    if payload.get("remark") is not None:
        job.remark = str(payload.get("remark") or "").strip() or None
    if job.handler_key == "fire_operator_station_sync":
        job.max_concurrency = 5
    job.updated_by = current_user.id
    db.add(job)
    db.commit()
    db.refresh(job)
    _audit_job(job, f"修改定时任务【{job.job_name}】", {"before": before, "after": serialize_scheduled_job(job)})
    return serialize_scheduled_job(job)


def toggle_scheduled_job(db: Session, job_id: int, enabled: bool, current_user: UnifiedUser) -> dict[str, Any]:
    """Enable or disable one global scheduled job."""
    job = db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
    if job is None:
        raise AppError("SCHEDULED-JOB-NOT-FOUND", "定时任务不存在", 404)
    before = serialize_scheduled_job(job)
    job.enabled = enabled
    job.updated_by = current_user.id
    db.add(job)
    db.commit()
    db.refresh(job)
    action = "启用" if enabled else "停用"
    _audit_job(job, f"{action}定时任务【{job.job_name}】", {"before": before, "after": serialize_scheduled_job(job)})
    return serialize_scheduled_job(job)


def update_scheduled_job_runtime(
    db: Session,
    job_id: int,
    *,
    last_run_at: datetime | None = None,
    last_success_at: datetime | None = None,
    next_run_at: datetime | None = None,
    last_error: str | None = None,
    last_run_status: str | None = None,
    last_run_summary: dict[str, Any] | None = None,
    last_run_snapshot: dict[str, Any] | None = None,
) -> None:
    """Update runtime snapshot for one scheduled job."""
    job = db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
    if job is None:
        raise AppError("SCHEDULED-JOB-NOT-FOUND", "定时任务不存在", 404)
    job.last_run_at = last_run_at
    job.last_success_at = last_success_at
    job.next_run_at = next_run_at
    job.last_error = last_error
    job.last_run_status = last_run_status
    job.last_run_summary = last_run_summary or {}
    job.last_run_snapshot = last_run_snapshot or {}
    job.running_status = "IDLE"
    db.add(job)


def list_scheduled_job_runs(db: Session, job_id: int, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    """List run records for one scheduled job."""
    query = db.query(ScheduledJobRun).filter(ScheduledJobRun.job_id == job_id)
    total = query.count()
    rows = (
        query.order_by(ScheduledJobRun.started_at.desc(), ScheduledJobRun.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {"items": [serialize_scheduled_job_run(row) for row in rows], "page": page, "pageSize": page_size, "total": total}


def list_scheduled_job_run_logs(db: Session, run_id: int) -> dict[str, Any]:
    """List logs for one scheduled job run."""
    rows = (
        db.query(ScheduledJobRunLog)
        .filter(ScheduledJobRunLog.run_id == run_id)
        .order_by(ScheduledJobRunLog.id.asc())
        .all()
    )
    return {"items": [serialize_scheduled_job_run_log(row) for row in rows]}


def list_scheduled_job_logs(db: Session, job_id: int, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    """Backward-compatible alias for listing scheduled job runs."""
    return list_scheduled_job_runs(db, job_id, page=page, page_size=page_size)
