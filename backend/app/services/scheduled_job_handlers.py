from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import time
from typing import Any, Protocol
from zoneinfo import ZoneInfo

from sqlalchemy import and_, exists, func, or_
from sqlalchemy.orm import Session

from app.models.auth import UnifiedUser
from app.models.business import COrder, FinanceInvoiceAdjustmentRecord, FinanceInvoiceApplication, Student
from app.models.education_lifecycle import EducationExamArrangement, EducationExamScore
from app.models.scheduled_job import ScheduledJob, ScheduledJobRun
from app.services.education_lifecycle import create_sync_task, run_station_sync_tasks_concurrently
from app.services.crm_c import _cancel_c_order_internal
from app.services.ai_phone import sync_ai_phone_employees
from app.services.ai_phone_customers import sync_ai_phone_customers
from app.services.ai_phone_messages import (
    sync_ai_phone_call_consistency,
    sync_ai_phone_call_records,
    sync_ai_phone_departments,
    sync_ai_phone_message_consistency,
    sync_ai_phone_message_records,
    sync_ai_phone_sms_records,
    sync_ai_phone_visit_records,
    sync_ai_phone_wechat_call_records,
)
from app.services.scheduled_jobs import DEFAULT_STATION_PASSWORD, append_scheduled_job_run_log

DEFAULT_SETTING_TIMEZONE = ZoneInfo("Asia/Shanghai")


def _now() -> datetime:
    """Return current UTC time."""
    return datetime.now(UTC)


def _serialize_datetime(value: datetime | None) -> str | None:
    """Serialize one datetime value."""
    return value.isoformat() if value else None


def _parse_datetime(value: Any) -> datetime | None:
    """Parse one datetime setting value."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=DEFAULT_SETTING_TIMEZONE).astimezone(UTC)
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        for pattern in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
            try:
                parsed = datetime.strptime(text, pattern)
                break
            except ValueError:
                parsed = None
        if parsed is None:
            return None
    return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=DEFAULT_SETTING_TIMEZONE).astimezone(UTC)


def _bool_setting(value: Any, default: bool = False) -> bool:
    """Return bool from common JSON setting values."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _int_setting(settings: dict[str, Any], key: str, default: int, *, minimum: int = 1, maximum: int | None = None) -> int:
    """Return normalized integer setting."""
    raw_value = settings.get(key)
    try:
        value = int(default if raw_value in (None, "") else raw_value)
    except (TypeError, ValueError):
        value = default
    value = max(minimum, value)
    return min(value, maximum) if maximum is not None else value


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


def _fire_operator_order_query(db: Session, job: ScheduledJob):
    """Return the scoped fire-operator order query for station sync targets."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    work_type = str(settings.get("workType") or "FIRE_OPERATOR").strip().upper()
    if work_type != "FIRE_OPERATOR":
        return None
    return (
        db.query(COrder, Student)
        .join(Student, COrder.student_id == Student.id)
        .filter(
            COrder.is_deleted.is_(False),
            Student.is_deleted.is_(False),
            or_(COrder.order_effect_status.is_(None), COrder.order_effect_status == "VALID"),
        )
    )


def _serialize_fire_operator_target(
    order: COrder,
    student: Student,
    arrangement: EducationExamArrangement | None,
) -> dict[str, Any]:
    """Serialize one fire-operator station sync target."""
    return {
        "arrangementId": arrangement.id if arrangement else None,
        "orderId": order.id,
        "studentId": student.id,
        "registrationStatus": arrangement.registration_status if arrangement else "SUBMITTED",
        "preselectedExamTime": _serialize_datetime(arrangement.preselected_exam_time) if arrangement else None,
        "admissionExamTime": _serialize_datetime(arrangement.admission_exam_time) if arrangement else None,
        "admissionTicketNo": arrangement.admission_ticket_no if arrangement else None,
        "timeMismatch": bool(arrangement.time_mismatch) if arrangement else False,
        "remark": arrangement.remark if arrangement else None,
    }


def _fire_operator_score_target_query(db: Session, job: ScheduledJob) -> list[dict[str, Any]]:
    """Return fire-operator score sync targets from lifecycle exam-time facts."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    work_type = str(settings.get("workType") or "FIRE_OPERATOR").strip().upper()
    if work_type != "FIRE_OPERATOR":
        return []
    now = _now()
    limit = max(1, int(job.batch_size or 20))
    exam_time_sql = func.coalesce(EducationExamArrangement.admission_exam_time, EducationExamArrangement.preselected_exam_time)
    has_effective_score_sql = exists().where(
        and_(
            EducationExamScore.order_id == COrder.id,
            EducationExamScore.exam_time.is_not(None),
            or_(EducationExamScore.pass_status != "UNKNOWN", EducationExamScore.score.is_not(None)),
        )
    )
    rows = (
        db.query(
            COrder,
            Student,
            EducationExamArrangement,
        )
        .join(Student, COrder.student_id == Student.id)
        .join(EducationExamArrangement, EducationExamArrangement.order_id == COrder.id)
        .filter(
            COrder.is_deleted.is_(False),
            Student.is_deleted.is_(False),
            or_(COrder.order_effect_status.is_(None), COrder.order_effect_status == "VALID"),
            or_(COrder.student_order_type.is_(None), COrder.student_order_type != "APPRAISAL_FEE_PAYMENT"),
            (EducationExamArrangement.preselected_exam_time.is_not(None)) | (EducationExamArrangement.admission_exam_time.is_not(None)),
            exam_time_sql <= now,
            ~has_effective_score_sql,
        )
        .order_by(
            exam_time_sql.asc().nullsfirst(),
            COrder.updated_at.desc().nullslast(),
            COrder.id.desc(),
            EducationExamArrangement.round_no.desc(),
            EducationExamArrangement.payment_no.desc(),
            EducationExamArrangement.attempt_no.desc(),
            EducationExamArrangement.updated_at.desc().nullslast(),
            EducationExamArrangement.id.desc(),
        )
        .limit(limit)
        .all()
    )
    target_rows: list[dict[str, Any]] = []
    seen_order_ids: set[int] = set()
    for order, student, arrangement in rows:
        if order.id in seen_order_ids:
            continue
        seen_order_ids.add(order.id)
        target_rows.append(_serialize_fire_operator_target(order, student, arrangement))
    return target_rows


def _staff_target_query(db: Session, job: ScheduledJob, task_type: str) -> list[dict[str, Any]]:
    """Return target arrangement rows for one sync task type."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    order_query = _fire_operator_order_query(db, job)
    if order_query is None:
        return []
    order_rows = (
        order_query.order_by(COrder.updated_at.desc().nullslast(), COrder.id.desc())
        .limit(max(1, int(job.batch_size or 20)))
        .all()
    )
    order_ids = [int(order.id) for order, _student in order_rows]
    if not order_ids:
        return []
    arrangements = (
        db.query(EducationExamArrangement)
        .filter(EducationExamArrangement.order_id.in_(order_ids))
        .order_by(
            EducationExamArrangement.order_id.asc(),
            EducationExamArrangement.round_no.desc(),
            EducationExamArrangement.payment_no.desc(),
            EducationExamArrangement.attempt_no.desc(),
            EducationExamArrangement.updated_at.desc().nullslast(),
            EducationExamArrangement.id.desc(),
        )
        .all()
    )
    latest_arrangement_by_order: dict[int, EducationExamArrangement] = {}
    for arrangement in arrangements:
        if arrangement.order_id is not None and arrangement.order_id not in latest_arrangement_by_order:
            latest_arrangement_by_order[arrangement.order_id] = arrangement
    if task_type == "SUBMITTED_ONLY":
        targets: list[dict[str, Any]] = []
        for order, student in order_rows:
            latest = latest_arrangement_by_order.get(order.id)
            if latest is not None:
                if (
                    latest.registration_status == "SUBMITTED"
                    and latest.preselected_exam_time is None
                    and latest.admission_exam_time is None
                    and latest.admission_ticket_no is None
                ):
                    targets.append(_serialize_fire_operator_target(order, student, latest))
                continue
            targets.append(_serialize_fire_operator_target(order, student, None))
        return targets
    if task_type == "EXAM_TIME_SELECTED":
        return [
            _serialize_fire_operator_target(order, student, latest)
            for order, student in order_rows
            if (latest := latest_arrangement_by_order.get(order.id)) is not None
            and latest.preselected_exam_time is None
            and latest.admission_exam_time is None
        ]
    if task_type == "ADMISSION_TICKET":
        return [
            _serialize_fire_operator_target(order, student, latest)
            for order, student in order_rows
            if (latest := latest_arrangement_by_order.get(order.id)) is not None
            and latest.preselected_exam_time is not None
            and latest.admission_exam_time is None
        ]
    if task_type == "SCORE_DUE":
        return _fire_operator_score_target_query(db, job)
    return []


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
        commit=True,
    )


def _run_ai_phone_message_sync(db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None) -> dict[str, Any]:
    """Run AI phone message synchronization."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    sync_type = str(settings.get("syncType") or "ALL").strip().upper()
    mode = str(settings.get("mode") or "INCREMENTAL").strip().upper()
    page_size = _int_setting(settings, "pageSize", 100, minimum=1, maximum=200)
    max_pages = _int_setting(settings, "maxPages", 200, minimum=1)
    retry_times = _int_setting(settings, "retryTimes", 3, minimum=1, maximum=10)
    retry_backoff_seconds = settings.get("retryBackoffSeconds")
    if not isinstance(retry_backoff_seconds, list):
        retry_backoff_seconds = None
    detail_sync_enabled = _bool_setting(settings.get("detailSyncEnabled"), True)
    detail_concurrency = _int_setting(settings, "detailConcurrency", 5, minimum=1, maximum=10)
    detail_limit = _int_setting(settings, "detailLimit", 200, minimum=0)
    lookback_minutes = _ai_phone_message_lookback_minutes(job, sync_type, settings)
    checkpoint_job_code = job.job_code if _ai_phone_message_should_checkpoint(sync_type, settings) else None
    window_end = _now()
    window_start = window_end - timedelta(minutes=max(1, lookback_minutes))
    consistency_mode = mode in {"CONSISTENCY", "FULL", "FULL_SYNC"}
    if mode == "BACKFILL":
        configured_start = _parse_datetime(settings.get("startTime"))
        configured_end = _parse_datetime(settings.get("endTime"))
        if configured_start and configured_end:
            window_start = configured_start
            window_end = configured_end
        else:
            lookback_days = _int_setting(settings, "lookbackDays", 30, minimum=1, maximum=3650)
            window_end = configured_end or _now()
            window_start = configured_start or (window_end - timedelta(days=lookback_days))
    results: list[dict[str, Any]] = []

    for current_sync_type in _ai_phone_message_sync_types(sync_type):
        if current_sync_type == "DEPARTMENT":
            result = sync_ai_phone_departments(db)
        elif current_sync_type == "CALL" and consistency_mode:
            result = sync_ai_phone_call_consistency(
                db,
                page_size=page_size,
                max_pages=max_pages,
                detail_sync_enabled=detail_sync_enabled,
                detail_concurrency=detail_concurrency,
                detail_limit=detail_limit,
            )
        elif current_sync_type == "CALL":
            result = sync_ai_phone_call_records(
                db,
                lookback_minutes=lookback_minutes,
                page_size=page_size,
                max_pages=max_pages,
                window_start=window_start,
                window_end=window_end,
                detail_sync_enabled=detail_sync_enabled,
                detail_concurrency=detail_concurrency,
                detail_limit=detail_limit,
            )
        elif current_sync_type == "SMS" and consistency_mode:
            result = sync_ai_phone_message_consistency(
                db,
                sync_type=current_sync_type,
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
        elif current_sync_type == "WECHAT_CALL" and consistency_mode:
            result = sync_ai_phone_message_consistency(
                db,
                sync_type=current_sync_type,
                page_size=page_size,
                max_pages=max_pages,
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
        elif current_sync_type == "VISIT" and consistency_mode:
            result = sync_ai_phone_message_consistency(
                db,
                sync_type=current_sync_type,
                page_size=page_size,
                max_pages=max_pages,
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
                commit=True,
            )
            continue
        results.append(result)

        append_scheduled_job_run_log(
            db,
            run=run,
            job=job,
            stage=current_sync_type,
            level="ERROR" if result.get("failedCount") else ("WARN" if result.get("hasMore") else "INFO"),
            message=(
                f"同步{result.get('label') or _ai_phone_sync_type_label(current_sync_type)}，拉取{result.get('fetchedCount', 0)}条，"
                f"处理{result.get('queuedCount', 0)}条，新增{result.get('createdCount', 0)}条，"
                f"更新{result.get('updatedCount', 0)}条，失败{result.get('failedCount', 0)}条"
            ),
            detail=result,
            commit=True,
        )
        if current_sync_type == "CALL":
            detail_snapshot = (result.get("snapshot") or {}).get("detail") if isinstance(result.get("snapshot"), dict) else {}
            append_scheduled_job_run_log(
                db,
                run=run,
                job=job,
                stage="DETAIL",
                level="ERROR" if result.get("detailFailedCount") else "INFO",
                message=(
                    f"补齐AI手机通话详情，目标{result.get('detailTargetCount', 0)}条，"
                    f"成功{result.get('detailBackfillSyncedCount', 0)}条，失败{result.get('detailFailedCount', 0)}条"
                ),
                detail=detail_snapshot,
                commit=True,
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
        "mode": mode,
        "windowStart": _serialize_datetime(window_start),
        "windowEnd": _serialize_datetime(window_end),
        "scannedCount": scanned_count,
        "queuedCount": queued_count,
        "successCount": success_count,
        "failedCount": failed_count,
        "pageFailedCount": page_failed_count,
        "fetchedCount": scanned_count,
        "createdCount": sum(int(item.get("createdCount") or 0) for item in results),
        "updatedCount": sum(int(item.get("updatedCount") or 0) for item in results),
        "autoCreatedLeadCount": sum(int(item.get("autoCreatedLeadCount") or 0) for item in results),
        "detailTargetCount": sum(int(item.get("detailTargetCount") or 0) for item in results),
        "detailSyncedCount": sum(int(item.get("detailSyncedCount") or 0) for item in results),
        "detailBackfillSyncedCount": sum(int(item.get("detailBackfillSyncedCount") or 0) for item in results),
        "detailFailedCount": sum(int(item.get("detailFailedCount") or 0) for item in results),
        "detailSkippedCount": sum(int(item.get("detailSkippedCount") or 0) for item in results),
        "thirdPartyTotal": sum(int(item.get("thirdPartyTotal") or 0) for item in results),
        "localTotalBefore": sum(int(item.get("localTotalBefore") or 0) for item in results),
        "localTotalAfter": sum(int(item.get("localTotalAfter") or 0) for item in results),
        "remainingDiffCount": sum(int(item.get("remainingDiffCount") or 0) for item in results),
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
        return max(job.lookback_minutes, _int_setting(settings, "verifyLookbackMinutes", 10080, minimum=1))
    return job.lookback_minutes


def _ai_phone_message_should_checkpoint(sync_type: str, settings: dict[str, Any]) -> bool:
    """Return whether this AI phone sync should use checkpoint pagination."""
    mode = str(settings.get("mode") or "").strip().upper()
    return sync_type == "VERIFY" or mode == "CONSISTENCY" or _bool_setting(settings.get("checkpointEnabled"), False)


def _ai_phone_sync_type_label(sync_type: str) -> str:
    """Return Chinese label for one AI phone sync type."""
    return {
        "DEPARTMENT": "AI手机组织架构",
        "CALL": "AI手机通话记录",
        "SMS": "AI手机短信记录",
        "WECHAT_CALL": "AI手机微信语音记录",
        "VISIT": "AI手机面谈拜访记录",
    }.get(sync_type, sync_type)


def _run_ai_phone_customer_sync(db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None) -> dict[str, Any]:
    """Run AI phone customer synchronization."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    mode = str(settings.get("mode") or "INCREMENTAL").strip().upper()
    page_size = _int_setting(settings, "pageSize", 100, minimum=1, maximum=200)
    max_pages = _int_setting(settings, "maxPages", 200, minimum=1)
    detail_concurrency = _int_setting(settings, "detailConcurrency", 5, minimum=1, maximum=10)
    basic_detail_limit = _int_setting(settings, "basicDetailLimit", 500, minimum=0)
    follow_concurrency = _int_setting(settings, "followConcurrency", detail_concurrency, minimum=1, maximum=10)
    follow_detail_limit = _int_setting(settings, "followDetailLimit", 500, minimum=0)
    detail_ttl_hours = _int_setting(settings, "detailTtlHours", 24, minimum=1, maximum=720)
    window_end = _now()
    window_start = window_end - timedelta(minutes=max(1, job.lookback_minutes))
    result = sync_ai_phone_customers(
        db,
        mode=mode,
        lookback_minutes=job.lookback_minutes,
        page_size=page_size,
        max_pages=max_pages,
        detail_concurrency=detail_concurrency,
        basic_detail_limit=basic_detail_limit,
        follow_concurrency=follow_concurrency,
        follow_detail_limit=follow_detail_limit,
        detail_ttl_hours=detail_ttl_hours,
        window_start=window_start,
        window_end=window_end,
    )
    append_scheduled_job_run_log(
        db,
        run=run,
        job=job,
        stage="CUSTOMER_LIST",
        level="WARN" if result.get("hasMore") else ("ERROR" if result.get("failedCount") else "INFO"),
        message=(
            f"同步AI客户列表，三方{result.get('thirdPartyTotal', 0)}条，"
            f"拉取{result.get('fetchedCount', 0)}条，处理{result.get('queuedCount', 0)}条，"
            f"新增{result.get('createdCount', 0)}条，更新{result.get('updatedCount', 0)}条"
        ),
        detail=result,
        commit=True,
    )
    append_scheduled_job_run_log(
        db,
        run=run,
        job=job,
        stage="BASIC_DETAIL",
        level="ERROR" if result.get("basicDetailFailedCount") else "INFO",
        message=(
            f"补齐AI客户基础详情，目标{result.get('basicDetailTargetCount', 0)}条，"
            f"成功{result.get('basicDetailSyncedCount', 0)}条，失败{result.get('basicDetailFailedCount', 0)}条"
        ),
        detail=(result.get("snapshot") or {}).get("basicDetail") if isinstance(result.get("snapshot"), dict) else {},
        commit=True,
    )
    append_scheduled_job_run_log(
        db,
        run=run,
        job=job,
        stage="FOLLOW_DETAIL",
        level="ERROR" if result.get("followDetailFailedCount") else "INFO",
        message=(
            f"补齐AI客户跟进详情，目标{result.get('followDetailTargetCount', 0)}条，"
            f"成功{result.get('followDetailSyncedCount', 0)}条，失败{result.get('followDetailFailedCount', 0)}条"
        ),
        detail=(result.get("snapshot") or {}).get("followDetail") if isinstance(result.get("snapshot"), dict) else {},
        commit=True,
    )
    summary = {
        "jobCode": job.job_code,
        "mode": mode,
        "windowStart": result.get("windowStart"),
        "windowEnd": result.get("windowEnd"),
        "scannedCount": result.get("scannedCount", 0),
        "queuedCount": result.get("queuedCount", 0),
        "successCount": result.get("successCount", 0),
        "failedCount": result.get("failedCount", 0),
        "thirdPartyTotal": result.get("thirdPartyTotal", 0),
        "localTotalBefore": result.get("localTotalBefore", 0),
        "localTotalAfter": result.get("localTotalAfter", 0),
        "remainingDiffCount": result.get("remainingDiffCount", 0),
        "hasMore": result.get("hasMore", False),
        "snapshot": result,
    }
    _write_station_log(
        db,
        job=job,
        run=run,
        operator_id=operator_id,
        stage="SUMMARY",
        level="WARN" if result.get("hasMore") else "INFO",
        content=f"执行AI客户同步任务【{job.job_name}】",
        snapshot=summary,
    )
    return summary


def _run_fire_operator_station_sync(db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None) -> dict[str, Any]:
    """Run station sync scan and create education sync tasks."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    sync_task_types = _sync_task_types(job) or ["SUBMITTED_ONLY", "EXAM_TIME_SELECTED", "SCORE_DUE"]
    max_concurrency = max(1, min(5, int(job.max_concurrency or 1)))
    started_monotonic = time.monotonic()
    timeout_seconds = max(1, int(job.timeout_seconds or 120))
    safety_seconds = _int_setting(settings, "timeoutSafetySeconds", 10, minimum=1, maximum=max(1, timeout_seconds))
    budget_seconds = max(1, timeout_seconds - safety_seconds)
    scanned = 0
    success_count = 0
    failed_count = 0
    skipped_count = 0
    results: list[dict[str, Any]] = []
    current_user = _system_operator(db, operator_id)
    for task_type in sync_task_types:
        rows = _staff_target_query(db, job, task_type)
        scanned += len(rows)
        business_task_type = _business_task_type(task_type)
        task_results: list[dict[str, Any]] = []
        index = 0
        while index < len(rows):
            elapsed_seconds = time.monotonic() - started_monotonic
            if elapsed_seconds >= budget_seconds:
                remaining_rows = rows[index:]
                skipped_count += len(remaining_rows)
                task_results.extend(
                    {
                        "orderId": row["orderId"],
                        "status": "SKIPPED",
                        "message": f"接近任务超时时间，停止本批剩余同步（已执行{int(elapsed_seconds)}秒）",
                    }
                    for row in remaining_rows
                )
                break
            chunk = rows[index : index + max_concurrency]
            try:
                if max_concurrency > 1:
                    chunk_results = run_station_sync_tasks_concurrently(
                        db,
                        current_user,
                        chunk,
                        business_task_type,
                        concurrency=max_concurrency,
                    )
                else:
                    chunk_results = []
                    for row in chunk:
                        result = create_sync_task(db, current_user, int(row["orderId"]), business_task_type)
                        chunk_results.append({"orderId": row["orderId"], "status": "SUCCESS", "taskId": result.get("id")})
                success_count += sum(1 for item in chunk_results if item.get("status") == "SUCCESS")
                failed_count += sum(1 for item in chunk_results if item.get("status") == "FAILED")
                skipped_count += sum(1 for item in chunk_results if item.get("status") == "SKIPPED")
                task_results.extend(chunk_results)
            except Exception as exc:
                failed_count += len(chunk)
                task_results.extend({"orderId": row["orderId"], "status": "FAILED", "message": str(exc)} for row in chunk)
            index += len(chunk)
        results.append({"taskType": task_type, "businessTaskType": business_task_type, "targets": rows, "taskResults": task_results})
        append_scheduled_job_run_log(
            db,
            run=run,
            job=job,
            stage=f"SCAN:{task_type}",
            level="ERROR" if failed_count else ("WARN" if skipped_count else "INFO"),
            message=f"扫描到{len(rows)}条待同步目标，成功{success_count}条，失败{failed_count}条，跳过{skipped_count}条",
            detail={"taskType": task_type, "businessTaskType": business_task_type, "targets": rows, "taskResults": task_results},
            commit=True,
        )
    snapshot = {
        "stationPassword": _station_password(job),
        "settings": _jsonable(settings),
        "results": results,
        "timeoutSeconds": timeout_seconds,
        "budgetSeconds": budget_seconds,
        "maxConcurrency": max_concurrency,
        "skippedCount": skipped_count,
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
        "skippedCount": skipped_count,
        "runStatus": "PARTIAL_SUCCESS" if skipped_count or (failed_count and success_count) else ("FAILED" if failed_count else None),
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
            "已接入开票结果查询，自动补偿执行策略待联调确认",
            "尚未取得PDF补拉和发票列表查询联调确认",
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
        message=f"扫描到{scanned_count}条开票补偿目标，补偿查询策略联调确认后启用自动处理",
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
            commit=True,
        )
        return snapshot


@dataclass
class AiPhoneCustomerSyncHandler:
    """AI phone customer sync handler."""

    key: str
    label: str
    category: str

    def run(self, db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None = None) -> dict[str, Any]:
        """Run the AI phone customer sync handler."""
        return _run_ai_phone_customer_sync(db, job, run, operator_id)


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
        """Scan invoice compensation targets."""
        return _run_baiwang_invoice_compensation(db, job, run, operator_id)


@dataclass
class COrderExpireCancelHandler:
    """C-end order expire-and-cancel handler."""

    key: str
    label: str
    category: str

    def run(self, db: Session, job: ScheduledJob, run: ScheduledJobRun, operator_id: int | None = None) -> dict[str, Any]:
        """Cancel overdue unpaid orders."""
        now = _now()
        expire_days = max(1, _int_setting(job.settings or {}, "expireDays", 7, minimum=1, maximum=3650))
        batch_size = max(1, job.batch_size or 50)
        candidate_query = (
            db.query(COrder)
            .filter(
                COrder.is_deleted.is_(False),
                COrder.product_id.is_not(None),
                COrder.expire_at.is_not(None),
                COrder.expire_at <= now,
                COrder.payment_status == "UNPAID",
                COrder.status.notin_(["CANCELLED", "CANCELED", "PAID", "PARTIAL_PAID", "PARTIAL", "FREE_SERVICE", "PENDING_EXTRA_PAYMENT"]),
            )
            .order_by(COrder.expire_at.asc().nullsfirst(), COrder.id.asc())
            .limit(batch_size)
        )
        orders = candidate_query.all()
        operator = _system_operator(db, operator_id)
        success_count = 0
        failed_count = 0
        failed_orders: list[dict[str, Any]] = []
        for order in orders:
            try:
                _cancel_c_order_internal(
                    db,
                    order.id,
                    f"在线支付订单超过{expire_days}天未支付，系统自动取消",
                    operator,
                    assert_access=False,
                )
                success_count += 1
            except Exception as exc:
                failed_count += 1
                failed_orders.append({"orderId": order.id, "orderNo": order.order_no, "error": str(exc)})
        snapshot = {
            "jobCode": job.job_code,
            "expireDays": expire_days,
            "scannedCount": len(orders),
            "successCount": success_count,
            "failedCount": failed_count,
            "failedOrders": failed_orders,
            "generatedAt": _serialize_datetime(now),
        }
        append_scheduled_job_run_log(
            db,
            run=run,
            job=job,
            stage="CANCEL",
            level="INFO" if success_count else "WARN",
            message=f"扫描到{len(orders)}个待过期订单，自动取消{success_count}个",
            detail=snapshot,
            commit=True,
        )
        return snapshot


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
    "ai_phone_customer_sync": AiPhoneCustomerSyncHandler(
        key="ai_phone_customer_sync",
        label="AI客户同步",
        category="AI_PHONE",
    ),
    "fire_operator_station_sync": FireOperatorStationSyncHandler(
        key="fire_operator_station_sync",
        label="鉴定站同步",
        category="EDUCATION",
    ),
    "baiwang_invoice_compensation": BaiwangInvoiceCompensationHandler(
        key="baiwang_invoice_compensation",
        label="开票补偿",
        category="PAYMENT",
    ),
    "c_order_expire_cancel": COrderExpireCancelHandler(
        key="c_order_expire_cancel",
        label="订单过期取消",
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
