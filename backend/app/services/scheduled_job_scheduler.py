from __future__ import annotations

from datetime import UTC, datetime, timedelta
import time

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.request_context import set_request_id
from app.db.session import SessionLocal
from app.models.auth import SystemLog
from app.models.scheduled_job import ScheduledJob, ScheduledJobRun
from app.services.scheduled_jobs import (
    append_scheduled_job_run_log,
    _daily_next_run_at,
    create_scheduled_job_run,
    finalize_scheduled_job_run,
    update_scheduled_job_runtime,
)


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _scheduled_job_path(handler_key: str) -> str:
    """Return handler path label for operation logs."""
    return f"scheduled-job:{handler_key}"


def dispatch_due_scheduled_jobs(db: Session, batch_size: int = 10) -> dict[str, int]:
    """Scan and dispatch due scheduled jobs."""
    now = _now()
    rows = (
        db.query(ScheduledJob)
        .filter(
            ScheduledJob.enabled.is_(True),
            ScheduledJob.status == "ACTIVE",
            ScheduledJob.running_status != "RUNNING",
            or_(ScheduledJob.next_run_at.is_(None), ScheduledJob.next_run_at <= now),
        )
        .order_by(ScheduledJob.next_run_at.asc().nullsfirst(), ScheduledJob.id.asc())
        .with_for_update(skip_locked=True)
        .limit(batch_size)
        .all()
    )
    scanned = 0
    sent = 0
    failed = 0
    for job in rows:
        scanned += 1
        try:
            run_scheduled_job(db, job.id, trigger_type="AUTO", operator_id=None)
            sent += 1
        except Exception:
            failed += 1
    return {"scanned": scanned, "sent": sent, "failed": failed}


def run_scheduled_job(db: Session, job_id: int, *, trigger_type: str = "MANUAL", operator_id: int | None = None) -> dict[str, int]:
    """Run one scheduled job immediately."""
    from app.services.scheduled_job_handlers import get_scheduled_job_handler

    job = db.query(ScheduledJob).filter(ScheduledJob.id == job_id).with_for_update().first()
    if job is None:
        raise AppError("SCHEDULED-JOB-NOT-FOUND", "定时任务不存在", 404)
    running_run = (
        db.query(ScheduledJobRun.id)
        .filter(ScheduledJobRun.job_id == job.id, ScheduledJobRun.status == "RUNNING")
        .first()
    )
    if job.running_status == "RUNNING" or running_run is not None:
        raise AppError("SCHEDULED-JOB-RUNNING", "定时任务正在执行中，请勿重复执行", 409)
    handler = get_scheduled_job_handler(job.handler_key)
    if handler is None:
        raise AppError("SCHEDULED-JOB-HANDLER-INVALID", f"不支持的任务处理器：{job.handler_key}", 400)
    job.running_status = "RUNNING"
    db.add(job)
    db.flush()
    started = time.monotonic()
    run = create_scheduled_job_run(
        db,
        job=job,
        trigger_type=trigger_type,
        operator_id=operator_id,
        request_payload={"jobId": job.id, "jobCode": job.job_code, "triggerType": trigger_type, "operatorId": operator_id},
    )
    append_scheduled_job_run_log(
        db,
        run=run,
        job=job,
        stage="START",
        level="INFO",
        message=f"开始执行定时任务【{job.job_name}】",
        detail={"jobCode": job.job_code, "handlerKey": job.handler_key, "triggerType": trigger_type},
    )
    db.commit()
    try:
        run_result = handler.run(db, job, run, operator_id=operator_id)
        now = _now()
        next_run_at = now + timedelta(minutes=max(1, job.interval_minutes))
        snapshot = run_result.get("snapshot") if isinstance(run_result, dict) else {}
        summary = {key: value for key, value in run_result.items() if key != "snapshot"} if isinstance(run_result, dict) else {"result": run_result}
        finalize_scheduled_job_run(
            db,
            run=run,
            status="SUCCESS",
            duration_ms=int((time.monotonic() - started) * 1000),
            scanned_count=int(summary.get("scannedCount") or 0),
            queued_count=int(summary.get("queuedCount") or 0),
            success_count=int(summary.get("successCount") or 0),
            failed_count=int(summary.get("failedCount") or 0),
            response_summary=summary,
            response_snapshot=snapshot if isinstance(snapshot, dict) else {},
        )
        update_scheduled_job_runtime(
            db,
            job.id,
            last_run_at=now,
            last_success_at=now,
            next_run_at=_daily_next_run_at(job.settings) if job.schedule_type == "DAILY" else next_run_at,
            last_error=None,
            last_run_status="SUCCESS",
            last_run_summary={
                "triggerType": trigger_type,
                "operatorId": operator_id,
                "durationMs": int((time.monotonic() - started) * 1000),
                "result": summary,
            },
            last_run_snapshot=snapshot if isinstance(snapshot, dict) else {},
        )
        _write_scheduled_job_log(
            db,
            job=job,
            trigger_type=trigger_type,
            operator_id=operator_id,
            success=True,
            duration_ms=int((time.monotonic() - started) * 1000),
            result_message="执行成功",
        )
        db.commit()
        return run_result
    except Exception as exc:
        now = _now()
        next_run_at = now + timedelta(minutes=max(1, job.interval_minutes))
        append_scheduled_job_run_log(
            db,
            run=run,
            job=job,
            stage="ERROR",
            level="ERROR",
            message=f"执行定时任务失败：{exc}",
            detail={"error": str(exc)},
        )
        finalize_scheduled_job_run(
            db,
            run=run,
            status="FAILED",
            duration_ms=int((time.monotonic() - started) * 1000),
            failed_count=1,
            error_message=str(exc),
            response_summary={
                "triggerType": trigger_type,
                "operatorId": operator_id,
                "durationMs": int((time.monotonic() - started) * 1000),
                "error": str(exc),
            },
            response_snapshot={},
        )
        update_scheduled_job_runtime(
            db,
            job.id,
            last_run_at=now,
            last_success_at=None,
            next_run_at=_daily_next_run_at(job.settings) if job.schedule_type == "DAILY" else next_run_at,
            last_error=str(exc),
            last_run_status="FAILED",
            last_run_summary={
                "triggerType": trigger_type,
                "operatorId": operator_id,
                "durationMs": int((time.monotonic() - started) * 1000),
                "error": str(exc),
            },
            last_run_snapshot={},
        )
        _write_scheduled_job_log(
            db,
            job=job,
            trigger_type=trigger_type,
            operator_id=operator_id,
            success=False,
            duration_ms=int((time.monotonic() - started) * 1000),
            result_message=str(exc),
        )
        db.commit()
        raise


def _write_scheduled_job_log(
    db: Session,
    *,
    job: ScheduledJob,
    trigger_type: str,
    operator_id: int | None,
    success: bool,
    duration_ms: int,
    result_message: str,
) -> None:
    """Persist one global scheduled-job execution log."""
    db.add(
        SystemLog(
            request_id=f"scheduled-job-{job.id}-{int(_now().timestamp())}",
            module="system",
            module_name="系统管理",
            action="system:scheduled-job:run",
            operation_type="EXECUTE",
            content=f"{'自动' if trigger_type == 'AUTO' else '手动'}执行定时任务【{job.job_name}】",
            operator_id=operator_id,
            operator_name=None,
            target_type="scheduled_job",
            target_id=str(job.id),
            target_name=job.job_name,
            request_method="POST",
            request_path="/api/admin/system/scheduled-jobs/run",
            request_params=None,
            diff_data=None,
            success=success,
            status_code=200 if success else 500,
            result_code="SUCCESS" if success else "FAILED",
            result_message=result_message[:255],
            ip=None,
            user_agent=None,
            duration_ms=duration_ms,
            is_sensitive=False,
            source="SYSTEM_JOB",
        )
    )


def dispatch_due_scheduled_jobs_with_new_session(batch_size: int = 10) -> dict[str, int]:
    """Run scheduled job dispatcher in a short-lived session."""
    db = SessionLocal()
    try:
        set_request_id()
        return dispatch_due_scheduled_jobs(db, batch_size=batch_size)
    finally:
        db.close()
