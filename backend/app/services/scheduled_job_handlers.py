from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import and_, exists, func, or_
from sqlalchemy.orm import Session

from app.models.auth import UnifiedUser
from app.models.education_lifecycle import EducationExamArrangement, EducationExamScore
from app.models.scheduled_job import ScheduledJob, ScheduledJobRun
from app.services.education_lifecycle import create_sync_task
from app.services.ai_phone import sync_ai_phone_employees
from app.services.ai_phone_messages import (
    sync_ai_phone_call_records,
    sync_ai_phone_departments,
    sync_ai_phone_sms_records,
    sync_ai_phone_visit_records,
    sync_ai_phone_wechat_call_records,
)
from app.services.scheduled_jobs import DEFAULT_STATION_PASSWORD, append_scheduled_job_run_log


def _now() -> datetime:
    """Return current UTC time."""
    return datetime.now(UTC)


def _serialize_datetime(value: datetime | None) -> str | None:
    """Serialize one datetime value."""
    return value.isoformat() if value else None


def _jsonable(value: Any) -> Any:
    """Convert a value into JSON-safe structure."""
    if isinstance(value, datetime):
        return _serialize_datetime(value)
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    return value


def _station_password(job: ScheduledJob) -> str:
    """Return configured station password with default fallback."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    return str(settings.get("defaultStationPassword") or settings.get("stationPassword") or DEFAULT_STATION_PASSWORD)


def _sync_task_types(job: ScheduledJob) -> list[str]:
    """Return enabled station sync task types for one job."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    values = settings.get("syncTaskTypes")
    if isinstance(values, list) and values:
        return [str(item) for item in values if str(item).strip()]
    return []


def _business_task_type(scan_task_type: str) -> str:
    """Map station scan task type to lifecycle sync task type."""
    return {
        "SUBMITTED_ONLY": "AUDIT_STATUS_SYNC",
        "EXAM_TIME_SELECTED": "EXAM_TIME_SYNC",
        "ADMISSION_TICKET": "ADMISSION_TICKET_SYNC",
        "SCORE_DUE": "SCORE_SYNC",
    }.get(scan_task_type, scan_task_type)


def _system_operator(db: Session, operator_id: int | None) -> UnifiedUser:
    """Return operator user for automatic station sync."""
    user = None
    if operator_id is not None:
        user = db.query(UnifiedUser).filter(UnifiedUser.id == operator_id).first()
    if user is None:
        user = db.query(UnifiedUser).filter(UnifiedUser.username == "system").first()
    if user is None:
        user = db.query(UnifiedUser).order_by(UnifiedUser.id.asc()).first()
    if user is None:
        user = UnifiedUser(id=operator_id or 1, username="system", real_name="系统")
    return user


def _save_full_snapshot(job: ScheduledJob) -> bool:
    """Return whether to keep full upstream response snapshots."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    return bool(settings.get("saveFullSnapshot", True))


def _staff_target_query(db: Session, job: ScheduledJob, task_type: str) -> list[dict[str, Any]]:
    """Return target arrangement rows for one sync task type."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    base_query = db.query(EducationExamArrangement)
    if task_type == "SUBMITTED_ONLY":
        base_query = base_query.filter(
            EducationExamArrangement.registration_status == "SUBMITTED",
            EducationExamArrangement.preselected_exam_time.is_(None),
            EducationExamArrangement.admission_exam_time.is_(None),
        )
    elif task_type == "EXAM_TIME_SELECTED":
        base_query = base_query.filter(
            EducationExamArrangement.preselected_exam_time.is_(None),
            EducationExamArrangement.admission_exam_time.is_(None),
        )
    elif task_type == "ADMISSION_TICKET":
        base_query = base_query.filter(
            EducationExamArrangement.preselected_exam_time.is_not(None),
            EducationExamArrangement.admission_exam_time.is_(None),
        )
    elif task_type == "SCORE_DUE":
        delay_days = max(0, int(settings.get("examResultDelayDays") or 1))
        due_before = _now() - timedelta(days=delay_days)
        base_query = base_query.filter(
            EducationExamArrangement.admission_exam_time.is_not(None),
            EducationExamArrangement.admission_exam_time <= due_before,
            ~exists().where(
                and_(
                    EducationExamScore.order_id == EducationExamArrangement.order_id,
                    EducationExamScore.exam_time.is_not(None),
                )
            ),
        )
    else:
        return []
    rows = (
        base_query.order_by(EducationExamArrangement.updated_at.desc().nullslast(), EducationExamArrangement.id.desc())
        .limit(max(1, int((job.batch_size or 20))))
        .all()
    )
    return [
        {
            "arrangementId": row.id,
            "orderId": row.order_id,
            "studentId": row.student_id,
            "registrationStatus": row.registration_status,
            "preselectedExamTime": _serialize_datetime(row.preselected_exam_time),
            "admissionExamTime": _serialize_datetime(row.admission_exam_time),
            "admissionTicketNo": row.admission_ticket_no,
            "timeMismatch": bool(row.time_mismatch),
            "remark": row.remark,
        }
        for row in rows
    ]


def _write_station_log(
    db: Session,
    *,
    job: ScheduledJob,
    run: ScheduledJobRun,
    operator_id: int | None,
    stage: str,
    level: str,
    content: str,
    snapshot: dict[str, Any],
) -> None:
    """Persist one scheduled-job run log."""
    append_scheduled_job_run_log(
        db,
        run=run,
        job=job,
        stage=stage,
        level=level,
        message=content,
        detail=snapshot,
    )


def _run_ai_phone_message_sync(db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None) -> dict[str, Any]:
    """Run AI phone message synchronization."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    sync_type = str(settings.get("syncType") or "ALL").strip().upper()
    page_size = int(settings.get("pageSize") or 100)
    max_pages = int(settings.get("maxPages") or 200)
    retry_times = max(1, int(settings.get("retryTimes") or 3))
    retry_backoff_seconds = settings.get("retryBackoffSeconds")
    if not isinstance(retry_backoff_seconds, list):
        retry_backoff_seconds = None
    results: list[dict[str, Any]] = []
    message_sync_types = _ai_phone_message_sync_types(sync_type)
    lookback_minutes = _ai_phone_message_lookback_minutes(job, sync_type, settings)
    checkpoint_job_code = job.job_code if _ai_phone_message_should_checkpoint(sync_type, settings) else None

    for current_sync_type in message_sync_types:
        if current_sync_type == "DEPARTMENT":
            result = sync_ai_phone_departments(db)
        elif current_sync_type == "CALL":
            result = sync_ai_phone_call_records(
                db,
                lookback_minutes=lookback_minutes,
                page_size=page_size,
                max_pages=max_pages,
            )
        elif current_sync_type == "SMS":
            result = sync_ai_phone_sms_records(
                db,
                lookback_minutes=lookback_minutes,
                page_size=page_size,
                max_pages=max_pages,
                checkpoint_job_code=checkpoint_job_code,
                retry_times=retry_times,
                retry_backoff_seconds=retry_backoff_seconds,
            )
        elif current_sync_type == "WECHAT_CALL":
            result = sync_ai_phone_wechat_call_records(
                db,
                lookback_minutes=lookback_minutes,
                page_size=page_size,
                max_pages=max_pages,
                checkpoint_job_code=checkpoint_job_code,
                retry_times=retry_times,
                retry_backoff_seconds=retry_backoff_seconds,
            )
        elif current_sync_type == "VISIT":
            result = sync_ai_phone_visit_records(
                db,
                lookback_minutes=lookback_minutes,
                page_size=page_size,
                max_pages=max_pages,
                checkpoint_job_code=checkpoint_job_code,
                retry_times=retry_times,
                retry_backoff_seconds=retry_backoff_seconds,
            )
        else:
            append_scheduled_job_run_log(
                db,
                run=run,
                job=job,
                stage=current_sync_type,
                level="WARN",
                message=f"当前处理器暂不支持{current_sync_type}同步",
                detail={"syncType": current_sync_type, "settings": _jsonable(settings)},
            )
            continue
        results.append(result)
        append_scheduled_job_run_log(
            db,
            run=run,
            job=job,
            stage=current_sync_type,
            level="ERROR" if result.get("failedCount") else "INFO",
            message=(
                f"同步{_ai_phone_sync_type_label(current_sync_type)}，拉取{result.get('fetchedCount', 0)}条，"
                f"新增{result.get('createdCount', 0)}条，更新{result.get('updatedCount', 0)}条，"
                f"失败{result.get('failedCount', 0)}条"
            ),
            detail=result,
        )
    scanned_count = sum(int(item.get("scannedCount") or 0) for item in results)
    queued_count = sum(int(item.get("queuedCount") or 0) for item in results)
    success_count = sum(int(item.get("successCount") or 0) for item in results)
    failed_count = sum(int(item.get("failedCount") or 0) for item in results)
    page_failed_count = sum(int(item.get("pageFailedCount") or 0) for item in results)
    run_status = "PARTIAL_SUCCESS" if page_failed_count and success_count else ("FAILED" if page_failed_count else None)
    summary = {
        "jobCode": job.job_code,
        "syncType": sync_type,
        "scannedCount": scanned_count,
        "queuedCount": queued_count,
        "successCount": success_count,
        "failedCount": failed_count,
        "pageFailedCount": page_failed_count,
        "fetchedCount": scanned_count,
        "createdCount": sum(int(item.get("createdCount") or 0) for item in results),
        "updatedCount": sum(int(item.get("updatedCount") or 0) for item in results),
        "autoCreatedLeadCount": sum(int(item.get("autoCreatedLeadCount") or 0) for item in results),
        "runStatus": run_status,
        "snapshot": {"settings": _jsonable(settings), "lookbackMinutes": lookback_minutes, "results": results},
    }
    _write_station_log(
        db,
        job=job,
        run=run,
        operator_id=operator_id,
        stage="SUMMARY",
        level="INFO",
        content=f"执行AI消息同步任务【{job.job_name}】",
        snapshot=summary,
    )
    return summary


def _ai_phone_message_sync_types(sync_type: str) -> list[str]:
    """Return concrete AI phone message sync types for one task setting."""
    if sync_type in {"ALL", "VERIFY"}:
        return ["DEPARTMENT", "CALL", "SMS", "WECHAT_CALL", "VISIT"]
    return [sync_type]


def _ai_phone_message_lookback_minutes(job: ScheduledJob, sync_type: str, settings: dict[str, Any]) -> int:
    """Return lookback minutes for normal sync or integrity verification."""
    if sync_type == "VERIFY":
        return max(job.lookback_minutes, int(settings.get("verifyLookbackMinutes") or settings.get("lookbackMinutes") or 10080))
    return job.lookback_minutes


def _ai_phone_message_should_checkpoint(sync_type: str, settings: dict[str, Any]) -> bool:
    """Return whether this AI phone sync should use checkpoint pagination."""
    mode = str(settings.get("mode") or "").strip().upper()
    return sync_type == "VERIFY" or mode == "CONSISTENCY" or bool(settings.get("checkpointEnabled"))


def _ai_phone_sync_type_label(sync_type: str) -> str:
    """Return Chinese label for one AI phone sync type."""
    return {
        "DEPARTMENT": "AI手机组织架构",
        "CALL": "AI手机通话记录",
        "SMS": "AI手机短信记录",
        "WECHAT_CALL": "AI手机微信语音记录",
        "VISIT": "AI手机面谈拜访记录",
    }.get(sync_type, sync_type)


def _run_fire_operator_station_sync(db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None) -> dict[str, Any]:
    """Run station sync scan and create education sync tasks."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    sync_task_types = _sync_task_types(job) or ["SUBMITTED_ONLY", "EXAM_TIME_SELECTED", "SCORE_DUE"]
    scanned = 0
    success_count = 0
    failed_count = 0
    results: list[dict[str, Any]] = []
    current_user = _system_operator(db, operator_id)
    for task_type in sync_task_types:
        rows = _staff_target_query(db, job, task_type)
        scanned += len(rows)
        business_task_type = _business_task_type(task_type)
        task_results: list[dict[str, Any]] = []
        for row in rows:
            try:
                result = create_sync_task(db, current_user, int(row["orderId"]), business_task_type)
                success_count += 1
                task_results.append({"orderId": row["orderId"], "status": "SUCCESS", "taskId": result.get("id")})
            except Exception as exc:
                failed_count += 1
                task_results.append({"orderId": row["orderId"], "status": "FAILED", "message": str(exc)})
        results.append({"taskType": task_type, "businessTaskType": business_task_type, "targets": rows, "taskResults": task_results})
        append_scheduled_job_run_log(
            db,
            run=run,
            job=job,
            stage=f"SCAN:{task_type}",
            level="ERROR" if failed_count else "INFO",
            message=f"扫描到{len(rows)}条待同步目标，成功{success_count}条，失败{failed_count}条",
            detail={"taskType": task_type, "businessTaskType": business_task_type, "targets": rows, "taskResults": task_results},
        )
    snapshot = {
        "stationPassword": _station_password(job),
        "settings": _jsonable(settings),
        "results": results,
        "generatedAt": _serialize_datetime(_now()),
    }
    _write_station_log(
        db,
        job=job,
        run=run,
        operator_id=operator_id,
        stage="SUMMARY",
        level="INFO",
        content=f"执行鉴定站同步任务【{job.job_name}】",
        snapshot=snapshot,
    )
    return {
        "jobCode": job.job_code,
        "jobName": job.job_name,
        "handlerKey": job.handler_key,
        "scannedCount": scanned,
        "queuedCount": scanned,
        "successCount": success_count,
        "failedCount": failed_count,
        "snapshot": snapshot,
    }


class ScheduledJobHandler(Protocol):
    """Scheduled job handler contract."""

    key: str
    label: str
    category: str

    def run(self, db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None = None) -> dict[str, Any]:
        """Run one scheduled job."""


@dataclass
class BasicScheduledJobHandler:
    """Fallback scheduled job handler."""

    key: str
    label: str
    category: str

    def run(self, db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None = None) -> dict[str, Any]:
        """Run one no-op scheduled job."""
        return {"jobCode": job.job_code, "jobName": job.job_name, "handlerKey": job.handler_key, "triggeredBy": operator_id}


@dataclass
class AiPhoneMessageSyncHandler:
    """Legacy AI phone sync handler."""

    key: str
    label: str
    category: str

    def run(self, db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None = None) -> dict[str, Any]:
        """Run the legacy AI phone sync handler."""
        return _run_ai_phone_message_sync(db, job, run, operator_id)


@dataclass
class AiPhoneEmployeeSyncHandler:
    """AI phone employee sync handler."""

    key: str
    label: str
    category: str

    def run(self, db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None = None) -> dict[str, Any]:
        """Run the AI phone employee sync handler."""
        settings = job.settings if isinstance(job.settings, dict) else {}
        page_size = int(settings.get("pageSize") or 100)
        max_pages = int(settings.get("maxPages") or 200)
        snapshot = sync_ai_phone_employees(db, page_size=page_size, max_pages=max_pages)
        append_scheduled_job_run_log(
            db,
            run=run,
            job=job,
            stage="SYNC",
            level="INFO",
            message=f"同步AI手机员工信息，新增{snapshot.get('createdCount', 0)}条，更新{snapshot.get('updatedCount', 0)}条，未绑定{snapshot.get('unboundCount', 0)}条",
            detail=snapshot,
        )
        return snapshot


@dataclass
class FireOperatorStationSyncHandler:
    """Station sync handler."""

    key: str
    label: str
    category: str

    def run(self, db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None = None) -> dict[str, Any]:
        """Run the station sync handler."""
        return _run_fire_operator_station_sync(db, job, run, operator_id)


_HANDLERS: dict[str, ScheduledJobHandler] = {
    "ai_phone_message_sync": AiPhoneMessageSyncHandler(
        key="ai_phone_message_sync",
        label="AI消息同步",
        category="AI_PHONE",
    ),
    "ai_phone_employee_sync": AiPhoneEmployeeSyncHandler(
        key="ai_phone_employee_sync",
        label="AI手机员工同步",
        category="AI_PHONE",
    ),
    "fire_operator_station_sync": FireOperatorStationSyncHandler(
        key="fire_operator_station_sync",
        label="鉴定站同步",
        category="EDUCATION",
    ),
}


def get_scheduled_job_handler(handler_key: str) -> ScheduledJobHandler | None:
    """Return one scheduled job handler by key."""
    return _HANDLERS.get(handler_key)


def list_scheduled_job_handlers() -> list[dict[str, str]]:
    """Return all known scheduled job handlers."""
    return [
        {"handlerKey": handler.key, "handlerLabel": handler.label, "category": handler.category}
        for handler in _HANDLERS.values()
    ]
