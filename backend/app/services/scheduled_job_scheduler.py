from __future__ import annotations

from datetime import UTC, datetime, timedelta
from multiprocessing import get_context
from multiprocessing.queues import Queue
from queue import Empty
import time
import traceback
from typing import Any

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


def _next_run_at(job: ScheduledJob, now: datetime) -> datetime:
    """Return next run datetime for one scheduled job."""
    if job.schedule_type == "DAILY":
        return _daily_next_run_at(job.settings) or (now + timedelta(minutes=max(1, job.interval_minutes)))
    return now + timedelta(minutes=max(1, job.interval_minutes))


def cleanup_stale_running_scheduled_jobs(db: Session, job_id: int | None = None) -> dict[str, int]:
    """Close scheduled job runs that exceeded their configured timeout."""
    now = _now()
    query = (
        db.query(ScheduledJobRun, ScheduledJob)
        .join(ScheduledJob, ScheduledJob.id == ScheduledJobRun.job_id)
        .filter(ScheduledJobRun.status == "RUNNING")
    )
    if job_id is not None:
        query = query.filter(ScheduledJobRun.job_id == job_id)
    rows = query.all()
    scanned = 0
    closed = 0
    for run, job in rows:
        scanned += 1
        started_at = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=UTC)
        timeout_seconds = max(1, int(job.timeout_seconds or 120))
        elapsed_seconds = max(0, int((now - started_at).total_seconds()))
        if elapsed_seconds < timeout_seconds:
            continue
        message = f"定时任务超过超时时间{timeout_seconds}秒未完成，系统自动结束"
        append_scheduled_job_run_log(
            db,
            run=run,
            job=job,
            stage="TIMEOUT",
            level="ERROR",
            message=message,
            detail={"timeoutSeconds": timeout_seconds, "elapsedSeconds": elapsed_seconds},
        )
        finalize_scheduled_job_run(
            db,
            run=run,
            status="FAILED",
            duration_ms=elapsed_seconds * 1000,
            failed_count=max(run.failed_count or 0, 1),
            error_message=message,
            response_summary={
                "timeoutSeconds": timeout_seconds,
                "elapsedSeconds": elapsed_seconds,
                "error": message,
                "autoClosed": True,
            },
            response_snapshot={},
        )
        job.running_status = "IDLE"
        job.last_run_at = now
        job.last_run_status = "FAILED"
        job.last_error = message
        job.last_run_summary = {
            "timeoutSeconds": timeout_seconds,
            "elapsedSeconds": elapsed_seconds,
            "error": message,
            "autoClosed": True,
        }
        job.next_run_at = _next_run_at(job, now)
        db.add(job)
        closed += 1
    stale_job_query = db.query(ScheduledJob).filter(ScheduledJob.running_status == "RUNNING")
    if job_id is not None:
        stale_job_query = stale_job_query.filter(ScheduledJob.id == job_id)
    stale_jobs = stale_job_query.all()
    for job in stale_jobs:
        running_run_exists = (
            db.query(ScheduledJobRun.id)
            .filter(ScheduledJobRun.job_id == job.id, ScheduledJobRun.status == "RUNNING")
            .first()
            is not None
        )
        if running_run_exists:
            continue
        job.running_status = "IDLE"
        if job.last_run_status is None:
            job.last_run_status = "FAILED"
            job.last_error = "任务运行状态残留，系统自动释放执行锁"
        db.add(job)
        closed += 1
    if closed:
        db.commit()
    return {"scanned": scanned, "closed": closed}


def dispatch_due_scheduled_jobs(db: Session, batch_size: int = 10) -> dict[str, int]:
    """Scan and dispatch due scheduled jobs."""
    cleanup_result = cleanup_stale_running_scheduled_jobs(db)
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
    job_ids = [int(job.id) for job in rows]
    # Release the SKIP LOCKED row locks before waiting for child processes.
    # The child runner locks the same scheduled_jobs row while it marks the job
    # RUNNING, so holding the scanner transaction here can self-block until the
    # parent timeout.
    db.commit()
    scanned = 0
    sent = 0
    failed = 0
    for job_id in job_ids:
        scanned += 1
        try:
            run_scheduled_job(db, job_id, trigger_type="AUTO", operator_id=None)
            sent += 1
        except Exception:
            db.rollback()
            failed += 1
    return {"scanned": scanned, "sent": sent, "failed": failed, "staleClosed": cleanup_result["closed"]}


def _run_scheduled_job_child(job_id: int, trigger_type: str, operator_id: int | None, result_queue: Queue) -> None:
    """Run one scheduled job in an isolated child process."""
    from app.db.session import engine
    from app.services.station_sync.runner import stop_station_sync_async_runner

    engine.dispose(close=False)
    stop_station_sync_async_runner()
    child_db = SessionLocal()
    try:
        set_request_id()
        result = _run_scheduled_job_inline(child_db, job_id, trigger_type=trigger_type, operator_id=operator_id)
        result_queue.put({"ok": True, "result": result})
    except Exception as exc:  # pragma: no cover - child process transport guard.
        result_queue.put({"ok": False, "error": str(exc), "traceback": traceback.format_exc()})
    finally:
        child_db.close()


def run_scheduled_job(db: Session, job_id: int, *, trigger_type: str = "MANUAL", operator_id: int | None = None) -> dict[str, int]:
    """Run one scheduled job immediately."""
    cleanup_stale_running_scheduled_jobs(db, job_id=job_id)
    job = db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
    if job is None:
        raise AppError("SCHEDULED-JOB-NOT-FOUND", "定时任务不存在", 404)
    timeout_seconds = max(1, int(job.timeout_seconds or 120))
    db.commit()
    process_context = get_context("spawn")
    result_queue: Queue = process_context.Queue(maxsize=1)
    process = process_context.Process(target=_run_scheduled_job_child, args=(job_id, trigger_type, operator_id, result_queue), daemon=True)
    process.start()
    process.join(timeout_seconds)
    if process.is_alive():
        process.terminate()
        process.join(5)
        if process.is_alive():
            process.kill()
            process.join(5)
        _mark_scheduled_job_timeout(job_id, trigger_type=trigger_type, operator_id=operator_id, timeout_seconds=timeout_seconds)
        raise AppError("SCHEDULED-JOB-TIMEOUT", f"定时任务执行超过{timeout_seconds}秒，已自动结束", 504)
    try:
        payload = result_queue.get_nowait()
    except Empty:
        raise AppError("SCHEDULED-JOB-FAILED", "定时任务执行进程未返回结果", 500)
    if payload.get("ok"):
        return payload.get("result") or {}
    raise AppError("SCHEDULED-JOB-FAILED", payload.get("error") or "定时任务执行失败", 500, {"traceback": payload.get("traceback")})


def _run_scheduled_job_inline(db: Session, job_id: int, *, trigger_type: str = "MANUAL", operator_id: int | None = None) -> dict[str, Any]:
    """Run one scheduled job inside the current process."""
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
        next_run_at = _next_run_at(job, now)
        snapshot = run_result.get("snapshot") if isinstance(run_result, dict) else {}
        summary = {key: value for key, value in run_result.items() if key != "snapshot"} if isinstance(run_result, dict) else {"result": run_result}
        run_status = _scheduled_job_result_status(summary)
        finalize_scheduled_job_run(
            db,
            run=run,
            status=run_status,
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
            last_success_at=now if run_status in {"SUCCESS", "PARTIAL_SUCCESS", "SKIPPED"} else None,
            next_run_at=next_run_at,
            last_error=None,
            last_run_status=run_status,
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
            result_message="执行成功" if run_status == "SUCCESS" else run_status,
        )
        db.commit()
        return run_result
    except Exception as exc:
        now = _now()
        next_run_at = _next_run_at(job, now)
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
            next_run_at=next_run_at,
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


def _mark_scheduled_job_timeout(
    job_id: int,
    *,
    trigger_type: str,
    operator_id: int | None,
    timeout_seconds: int,
) -> None:
    """Mark one timed-out scheduled job run as failed."""
    db = SessionLocal()
    now = _now()
    try:
        job = db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
        if job is None:
            return
        run = (
            db.query(ScheduledJobRun)
            .filter(ScheduledJobRun.job_id == job_id, ScheduledJobRun.status == "RUNNING")
            .order_by(ScheduledJobRun.started_at.desc(), ScheduledJobRun.id.desc())
            .first()
        )
        message = f"定时任务执行超过{timeout_seconds}秒，已自动结束"
        duration_ms = timeout_seconds * 1000
        if run is None:
            run = create_scheduled_job_run(
                db,
                job=job,
                trigger_type=trigger_type,
                operator_id=operator_id,
                request_payload={
                    "jobId": job.id,
                    "jobCode": job.job_code,
                    "triggerType": trigger_type,
                    "operatorId": operator_id,
                    "timeoutMarkedByParent": True,
                },
            )
        if run is not None:
            started_at = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=UTC)
            duration_ms = max(duration_ms, int((now - started_at).total_seconds() * 1000))
            append_scheduled_job_run_log(
                db,
                run=run,
                job=job,
                stage="TIMEOUT",
                level="ERROR",
                message=message,
                detail={"timeoutSeconds": timeout_seconds, "triggerType": trigger_type, "operatorId": operator_id},
            )
            finalize_scheduled_job_run(
                db,
                run=run,
                status="FAILED",
                duration_ms=duration_ms,
                failed_count=max(run.failed_count or 0, 1),
                error_message=message,
                response_summary={
                    "triggerType": trigger_type,
                    "operatorId": operator_id,
                    "durationMs": duration_ms,
                    "timeoutSeconds": timeout_seconds,
                    "error": message,
                },
                response_snapshot={},
            )
        job.running_status = "IDLE"
        job.last_run_at = now
        job.last_run_status = "FAILED"
        job.last_error = message
        job.last_run_summary = {
            "triggerType": trigger_type,
            "operatorId": operator_id,
            "durationMs": duration_ms,
            "timeoutSeconds": timeout_seconds,
            "error": message,
        }
        job.next_run_at = _next_run_at(job, now)
        db.add(job)
        _write_scheduled_job_log(
            db,
            job=job,
            trigger_type=trigger_type,
            operator_id=operator_id,
            success=False,
            duration_ms=duration_ms,
            result_message=message,
        )
        db.commit()
    finally:
        db.close()


def _scheduled_job_result_status(summary: dict[str, object]) -> str:
    """Return persisted run status from one handler summary."""
    explicit_status = str(summary.get("runStatus") or summary.get("status") or "").strip().upper()
    if explicit_status in {"SUCCESS", "PARTIAL_SUCCESS", "FAILED", "SKIPPED"}:
        return explicit_status
    failed_count = int(summary.get("failedCount") or 0)
    success_count = int(summary.get("successCount") or 0)
    queued_count = int(summary.get("queuedCount") or 0)
    if failed_count and success_count:
        return "PARTIAL_SUCCESS"
    if failed_count and not success_count:
        return "FAILED"
    if queued_count == 0 and success_count == 0:
        return "SKIPPED"
    return "SUCCESS"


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
