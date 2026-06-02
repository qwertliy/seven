from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import and_, exists, func, or_
from sqlalchemy.orm import Session

from app.models.auth import UnifiedUser
from app.models.business import FinanceInvoiceAdjustmentRecord, FinanceInvoiceApplication
from app.models.education_lifecycle import EducationExamArrangement, EducationExamScore
from app.models.scheduled_job import ScheduledJob, ScheduledJobRun
from app.services.education_lifecycle import create_sync_task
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
    """Run compatibility sync for legacy AI phone job."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    snapshot = {
        "jobCode": job.job_code,
        "stationPassword": _station_password(job),
        "syncTaskTypes": _sync_task_types(job),
        "source": "LEGACY_AI_PHONE_SYNC",
        "settings": _jsonable(settings),
    }
    _write_station_log(
        db,
        job=job,
        run=run,
        operator_id=operator_id,
        stage="LEGACY",
        level="INFO",
        content=f"兼容执行AI消息同步任务【{job.job_name}】",
        snapshot=snapshot,
    )
    return {"scannedCount": 0, "queuedCount": 0, "successCount": 0, "failedCount": 0, "snapshot": snapshot}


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


def _run_baiwang_invoice_compensation(db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None) -> dict[str, Any]:
    """Scan Baiwang compensation targets without guessing undocumented upstream APIs."""
    limit = max(1, int(job.batch_size or 20))
    issue_rows = (
        db.query(FinanceInvoiceApplication)
        .filter(
            FinanceInvoiceApplication.external_status.in_(["SUBMITTING", "PROCESSING"]),
            FinanceInvoiceApplication.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApplication.updated_at.asc(), FinanceInvoiceApplication.id.asc())
        .limit(limit)
        .all()
    )
    pdf_rows = (
        db.query(FinanceInvoiceApplication)
        .filter(
            FinanceInvoiceApplication.status.in_(["ISSUED", "PARTIAL_RED_FLUSHED", "RED_FLUSHED"]),
            FinanceInvoiceApplication.pdf_status == "PDF_PENDING",
            FinanceInvoiceApplication.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceApplication.updated_at.asc(), FinanceInvoiceApplication.id.asc())
        .limit(limit)
        .all()
    )
    red_rows = (
        db.query(FinanceInvoiceAdjustmentRecord)
        .filter(
            FinanceInvoiceAdjustmentRecord.adjustment_type == "RED_FLUSH",
            FinanceInvoiceAdjustmentRecord.status == "PENDING",
            FinanceInvoiceAdjustmentRecord.external_status.in_(["SUBMITTING", "PROCESSING"]),
            FinanceInvoiceAdjustmentRecord.is_deleted.is_(False),
        )
        .order_by(FinanceInvoiceAdjustmentRecord.updated_at.asc(), FinanceInvoiceAdjustmentRecord.id.asc())
        .limit(limit)
        .all()
    )
    snapshot = {
        "issueResultApplicationIds": [row.id for row in issue_rows],
        "pdfApplicationIds": [row.id for row in pdf_rows],
        "redConfirmAdjustmentIds": [row.id for row in red_rows],
        "blockedReasons": [
            "已接入百望开票结果查询，自动补偿执行策略待联调确认",
            "尚未取得百望PDF补拉和发票列表查询联调确认",
        ],
        "generatedAt": _serialize_datetime(_now()),
    }
    scanned_count = len(issue_rows) + len(pdf_rows) + len(red_rows)
    append_scheduled_job_run_log(
        db,
        run=run,
        job=job,
        stage="SCAN",
        level="WARN" if scanned_count else "INFO",
        message=f"扫描到{scanned_count}条百望开票补偿目标，补偿查询策略联调确认后启用自动处理",
        detail=snapshot,
    )
    return {
        "jobCode": job.job_code,
        "jobName": job.job_name,
        "handlerKey": job.handler_key,
        "scannedCount": scanned_count,
        "queuedCount": 0,
        "successCount": 0,
        "failedCount": 0,
        "blockedCount": scanned_count,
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
class FireOperatorStationSyncHandler:
    """Station sync handler."""

    key: str
    label: str
    category: str

    def run(self, db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None = None) -> dict[str, Any]:
        """Run the station sync handler."""
        return _run_fire_operator_station_sync(db, job, run, operator_id)


@dataclass
class BaiwangInvoiceCompensationHandler:
    """Baiwang invoice compensation scan handler."""

    key: str
    label: str
    category: str

    def run(self, db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None = None) -> dict[str, Any]:
        """Scan Baiwang invoice compensation targets."""
        return _run_baiwang_invoice_compensation(db, job, run, operator_id)


_HANDLERS: dict[str, ScheduledJobHandler] = {
    "ai_phone_message_sync": AiPhoneMessageSyncHandler(
        key="ai_phone_message_sync",
        label="AI消息同步",
        category="AI_PHONE",
    ),
    "fire_operator_station_sync": FireOperatorStationSyncHandler(
        key="fire_operator_station_sync",
        label="鉴定站同步",
        category="EDUCATION",
    ),
    "baiwang_invoice_compensation": BaiwangInvoiceCompensationHandler(
        key="baiwang_invoice_compensation",
        label="百望开票补偿",
        category="PAYMENT",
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
