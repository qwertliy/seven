from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.ai_phone import (
    AiPhoneCallRecord,
    AiPhoneCallRecordDetail,
    AiPhoneDepartment,
    AiPhoneSmsRecord,
    AiPhoneVisitRecord,
    AiPhoneWechatCallRecord,
)
from app.models.auth import UnifiedUser
from app.models.scheduled_job import ScheduledJob
from app.services.scheduled_job_scheduler import dispatch_due_scheduled_jobs, run_scheduled_job
from app.services.scheduled_jobs import (
    create_scheduled_job,
    get_scheduled_job,
    list_scheduled_job_run_logs,
    list_scheduled_job_runs,
    list_scheduled_jobs,
    serialize_scheduled_job,
    update_scheduled_job,
)


DEFAULT_SYNC_HANDLER_KEY = "ai_phone_message_sync"
SYNC_HANDLER_LABELS = {DEFAULT_SYNC_HANDLER_KEY: "AI消息同步"}
SYNC_TYPE_LABELS = {
    "DEPARTMENT": "组织架构同步",
    "CALL": "手机通话记录同步",
    "SMS": "手机短信记录同步",
    "WECHAT_CALL": "微信语音记录同步",
    "VISIT": "面谈拜访记录同步",
    "ALL": "AI消息全量同步",
    "VERIFY": "AI消息完整性校验",
}


def _to_iso(value: datetime | None) -> str | None:
    """Serialize datetime into ISO string."""
    return value.isoformat() if value else None


def _parse_dt(value: str | None) -> datetime | None:
    """Parse common datetime text."""
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _normalize_handler_key(value: Any | None) -> str:
    """Normalize handler key for storage and execution."""
    handler_key = str(value or "").strip()
    return handler_key or DEFAULT_SYNC_HANDLER_KEY


def _sms_receive_condition() -> Any:
    """Return SQL condition for inbound SMS direction codes."""
    return AiPhoneSmsRecord.direction.in_(["1", "IN", "in", "RECEIVE", "receive", "RECEIVED", "received", "INBOUND", "inbound", "收信", "接收"])


def _sms_send_condition() -> Any:
    """Return SQL condition for outbound SMS direction codes."""
    return AiPhoneSmsRecord.direction.in_(["0", "2", "OUT", "out", "SEND", "send", "SENT", "sent", "OUTBOUND", "outbound", "发信", "发送"])


def _visit_bound_condition() -> Any:
    """Return SQL condition for bound visit records."""
    return AiPhoneVisitRecord.bind_status.in_(["1", "BOUND", "bound", "BINDED", "binded", "已绑定"])


def _visit_unbound_condition() -> Any:
    """Return SQL condition for unbound visit records."""
    return or_(
        AiPhoneVisitRecord.bind_status.is_(None),
        AiPhoneVisitRecord.bind_status == "",
        AiPhoneVisitRecord.bind_status.in_(["0", "UNBOUND", "unbound", "UNBINDED", "unbinded", "未绑定"]),
    )


def _visit_deleted_condition() -> Any:
    """Return SQL condition for deleted visit records."""
    return AiPhoneVisitRecord.checkin_status.in_(["DELETED", "deleted", "DELETE", "delete", "已删除", "删除"])


def _scheduled_job_to_ai_sync_job(row: dict[str, Any]) -> dict[str, Any]:
    """Convert one global scheduled job into legacy AI sync-job response shape."""
    settings = row.get("settings") if isinstance(row.get("settings"), dict) else {}
    sync_type = str(settings.get("syncType") or settings.get("sync_type") or "ALL").upper()
    return {
        "id": row["id"],
        "jobCode": row.get("jobCode"),
        "jobName": row.get("jobName"),
        "syncType": sync_type,
        "handlerKey": row.get("handlerKey") or DEFAULT_SYNC_HANDLER_KEY,
        "intervalMinutes": row.get("intervalMinutes"),
        "lookbackMinutes": row.get("lookbackMinutes"),
        "enabled": row.get("enabled"),
        "lastRunAt": row.get("lastRunAt"),
        "nextRunAt": row.get("nextRunAt"),
        "lastSuccessAt": row.get("lastSuccessAt"),
        "lastError": row.get("lastError"),
        "settings": settings,
        "status": row.get("status"),
        "syncTypeLabel": SYNC_TYPE_LABELS.get(sync_type, sync_type),
        "handlerLabel": SYNC_HANDLER_LABELS.get(row.get("handlerKey") or DEFAULT_SYNC_HANDLER_KEY, row.get("handlerKey") or DEFAULT_SYNC_HANDLER_KEY),
    }


def _legacy_sync_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Convert legacy AI sync-job payload into global scheduled-job payload."""
    settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else {}
    sync_type = str(payload.get("syncType") or settings.get("syncType") or "ALL").upper()
    next_settings = {**settings, "syncType": sync_type}
    return {
        "jobCode": payload.get("jobCode"),
        "jobName": payload.get("jobName"),
        "category": "AI_PHONE",
        "handlerKey": _normalize_handler_key(payload.get("handlerKey")),
        "scheduleType": "INTERVAL",
        "intervalMinutes": payload.get("intervalMinutes") or 30,
        "lookbackMinutes": payload.get("lookbackMinutes") or 35,
        "enabled": payload.get("enabled", True),
        "nextRunAt": payload.get("nextRunAt"),
        "maxConcurrency": payload.get("maxConcurrency") or 1,
        "batchSize": payload.get("batchSize") or 20,
        "retryCount": payload.get("retryCount") or 3,
        "timeoutSeconds": payload.get("timeoutSeconds") or 120,
        "settings": next_settings,
    }


def list_ai_phone_departments(db: Session) -> list[dict[str, Any]]:
    """Return cached AI phone departments."""
    rows = db.query(AiPhoneDepartment).order_by(AiPhoneDepartment.sort.asc(), AiPhoneDepartment.id.asc()).all()
    return [
        {
            "id": row.id,
            "externalId": row.external_id,
            "parentExternalId": row.parent_external_id,
            "departmentName": row.department_name,
            "departmentPath": row.department_path,
            "sort": row.sort,
            "status": row.status,
            "lastSyncedAt": _to_iso(row.last_synced_at),
        }
        for row in rows
    ]


def list_call_records(
    db: Session,
    *,
    keyword: str | None = None,
    department_external_id: str | None = None,
    employee_name: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """List local call records."""
    query = db.query(AiPhoneCallRecord)
    if department_external_id:
        query = query.filter(AiPhoneCallRecord.department_external_id == department_external_id)
    if employee_name:
        query = query.filter(AiPhoneCallRecord.employee_name.ilike(f"%{employee_name}%"))
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(AiPhoneCallRecord.employee_name.ilike(pattern), AiPhoneCallRecord.customer_name.ilike(pattern), AiPhoneCallRecord.peer_number.ilike(pattern)))
    if start_time:
        query = query.filter(AiPhoneCallRecord.started_at >= _parse_dt(start_time))
    if end_time:
        query = query.filter(AiPhoneCallRecord.started_at <= _parse_dt(end_time))
    total = query.count()
    total_duration = int(query.with_entities(func.coalesce(func.sum(AiPhoneCallRecord.duration_seconds), 0)).scalar() or 0)
    rows = query.order_by(AiPhoneCallRecord.started_at.desc().nullslast(), AiPhoneCallRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [serialize_call_record(row) for row in rows],
        "page": page,
        "pageSize": page_size,
        "total": total,
        "stats": {"totalCount": total, "totalDurationSeconds": total_duration, "averageDurationSeconds": round(total_duration / total) if total else 0},
    }


def get_call_record_detail(db: Session, call_record_id: int) -> dict[str, Any]:
    """Return one local call record with detail."""
    row = db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.id == call_record_id).first()
    if row is None:
        raise AppError("AI-PHONE-CALL-404", "通话记录不存在", 404)
    detail = db.query(AiPhoneCallRecordDetail).filter(AiPhoneCallRecordDetail.call_record_id == row.id).first()
    result = serialize_call_record(row)
    result["detail"] = serialize_call_record_detail(detail)
    return result


def sync_call_record_detail(db: Session, call_record_id: int) -> AiPhoneCallRecordDetail:
    """Return existing call detail for compatibility."""
    detail = db.query(AiPhoneCallRecordDetail).filter(AiPhoneCallRecordDetail.call_record_id == call_record_id).first()
    if detail is None:
        raise AppError("AI-PHONE-CALL-DETAIL-404", "通话详情不存在，请通过全局定时任务同步", 404)
    return detail


def list_sms_records(
    db: Session,
    *,
    keyword: str | None = None,
    department_external_id: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """List local SMS records."""
    query = db.query(AiPhoneSmsRecord)
    if department_external_id:
        query = query.filter(AiPhoneSmsRecord.department_external_id == department_external_id)
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(AiPhoneSmsRecord.employee_name.ilike(pattern), AiPhoneSmsRecord.content.ilike(pattern), AiPhoneSmsRecord.sender_number.ilike(pattern), AiPhoneSmsRecord.receiver_number.ilike(pattern)))
    if start_time:
        query = query.filter(AiPhoneSmsRecord.sent_at >= _parse_dt(start_time))
    if end_time:
        query = query.filter(AiPhoneSmsRecord.sent_at <= _parse_dt(end_time))
    total = query.count()
    receive_count = int(query.with_entities(func.coalesce(func.sum(case((_sms_receive_condition(), 1), else_=0)), 0)).scalar() or 0)
    send_count = int(query.with_entities(func.coalesce(func.sum(case((_sms_send_condition(), 1), else_=0)), 0)).scalar() or 0)
    rows = query.order_by(AiPhoneSmsRecord.sent_at.desc().nullslast(), AiPhoneSmsRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [serialize_sms_record(row) for row in rows], "page": page, "pageSize": page_size, "total": total, "stats": {"totalCount": total, "receiveCount": receive_count, "sendCount": send_count, "unknownCount": max(0, total - receive_count - send_count)}}


def list_wechat_call_records(
    db: Session,
    *,
    keyword: str | None = None,
    department_external_id: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """List local WeChat call records."""
    query = db.query(AiPhoneWechatCallRecord)
    if department_external_id:
        query = query.filter(AiPhoneWechatCallRecord.department_external_id == department_external_id)
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(AiPhoneWechatCallRecord.employee_name.ilike(pattern), AiPhoneWechatCallRecord.wechat_nickname.ilike(pattern), AiPhoneWechatCallRecord.wechat_account.ilike(pattern)))
    if start_time:
        query = query.filter(AiPhoneWechatCallRecord.started_at >= _parse_dt(start_time))
    if end_time:
        query = query.filter(AiPhoneWechatCallRecord.started_at <= _parse_dt(end_time))
    total = query.count()
    total_duration = int(query.with_entities(func.coalesce(func.sum(AiPhoneWechatCallRecord.duration_seconds), 0)).scalar() or 0)
    rows = query.order_by(AiPhoneWechatCallRecord.started_at.desc().nullslast(), AiPhoneWechatCallRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [serialize_wechat_call_record(row) for row in rows], "page": page, "pageSize": page_size, "total": total, "stats": {"totalCount": total, "totalDurationSeconds": total_duration, "averageDurationSeconds": round(total_duration / total) if total else 0}}


def list_visit_records(
    db: Session,
    *,
    keyword: str | None = None,
    department_external_id: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """List local visit records."""
    query = db.query(AiPhoneVisitRecord)
    if department_external_id:
        query = query.filter(AiPhoneVisitRecord.department_external_id == department_external_id)
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(AiPhoneVisitRecord.employee_name.ilike(pattern), AiPhoneVisitRecord.customer_name.ilike(pattern), AiPhoneVisitRecord.customer_phone.ilike(pattern)))
    if start_time:
        query = query.filter(AiPhoneVisitRecord.started_at >= _parse_dt(start_time))
    if end_time:
        query = query.filter(AiPhoneVisitRecord.started_at <= _parse_dt(end_time))
    total = query.count()
    bound_count = int(query.with_entities(func.coalesce(func.sum(case((_visit_bound_condition(), 1), else_=0)), 0)).scalar() or 0)
    deleted_count = int(query.with_entities(func.coalesce(func.sum(case((_visit_deleted_condition(), 1), else_=0)), 0)).scalar() or 0)
    unbound_count = int(query.with_entities(func.coalesce(func.sum(case((_visit_unbound_condition(), 1), else_=0)), 0)).scalar() or 0)
    rows = query.order_by(AiPhoneVisitRecord.started_at.desc().nullslast(), AiPhoneVisitRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [serialize_visit_record(row) for row in rows], "page": page, "pageSize": page_size, "total": total, "stats": {"totalCount": total, "boundCount": bound_count, "unboundCount": unbound_count, "deletedCount": deleted_count}}


def get_visit_record_detail(db: Session, visit_record_id: int) -> dict[str, Any]:
    """Return one local visit record detail."""
    row = db.query(AiPhoneVisitRecord).filter(AiPhoneVisitRecord.id == visit_record_id).first()
    if row is None:
        raise AppError("AI-PHONE-VISIT-404", "面谈拜访记录不存在", 404)
    return serialize_visit_record(row)


def list_sync_jobs(db: Session) -> list[dict[str, Any]]:
    """Return configured AI phone sync jobs from global scheduled jobs."""
    return [_scheduled_job_to_ai_sync_job(item) for item in list_scheduled_jobs(db, category="AI_PHONE")]


def get_sync_job(db: Session, job_id: int) -> dict[str, Any]:
    """Return one configured AI sync job from global scheduled jobs."""
    return _scheduled_job_to_ai_sync_job(get_scheduled_job(db, job_id))


def list_sync_runs(db: Session, job_id: int, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    """List sync run history for one job from the global run table."""
    logs = list_scheduled_job_runs(db, job_id, page=page, page_size=page_size)
    return {
        "items": [
            {
                "id": item["id"],
                "jobId": job_id,
                "syncType": (item.get("responseSummary") or {}).get("syncType", "ALL"),
                "windowStart": None,
                "windowEnd": None,
                "startedAt": item.get("startedAt"),
                "finishedAt": item.get("finishedAt"),
                "status": item.get("status"),
                "fetchedCount": item.get("scannedCount", 0),
                "createdCount": item.get("queuedCount", 0),
                "updatedCount": item.get("successCount", 0),
                "failedCount": item.get("failedCount", 0),
                "errorMessage": item.get("errorMessage"),
                "requestPayload": {},
                "responseSummary": item.get("responseSummary") or {},
            }
            for item in logs["items"]
        ],
        "page": page,
        "pageSize": page_size,
        "total": logs["total"],
    }


def list_sync_run_logs(db: Session, run_id: int) -> list[dict[str, Any]]:
    """List sync run logs from the global run-log table."""
    logs = list_scheduled_job_run_logs(db, run_id)
    return [
        {
            "id": item["id"],
            "runId": item["runId"],
            "stage": item["stage"],
            "level": item["level"],
            "message": item["message"],
            "detail": item.get("detail"),
            "createdAt": item.get("createdAt"),
        }
        for item in logs["items"]
    ]


def create_sync_job(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Create one AI phone sync job in the global scheduled-job table."""
    result = create_scheduled_job(db, _legacy_sync_payload(payload), current_user)
    set_audit_target("scheduled_job", result["id"], result["jobName"])
    set_audit_content(f"新增AI消息同步任务：{result['jobName']}")
    set_audit_diff({"after": result})
    return _scheduled_job_to_ai_sync_job(result)


def update_sync_job(db: Session, job_id: int, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Update one AI phone sync job in the global scheduled-job table."""
    before = get_scheduled_job(db, job_id)
    next_payload = _legacy_sync_payload({**before, **payload, "jobCode": before.get("jobCode"), "jobName": payload.get("jobName") or before.get("jobName")})
    result = update_scheduled_job(db, job_id, next_payload, current_user)
    set_audit_target("scheduled_job", result["id"], result["jobName"])
    set_audit_content(f"修改AI消息同步任务：{result['jobName']}")
    set_audit_diff({"before": before, "after": result})
    return _scheduled_job_to_ai_sync_job(result)


def run_sync_job(db: Session, job_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Run one AI phone sync job immediately through the global scheduler."""
    job = db.query(ScheduledJob).filter(ScheduledJob.id == job_id).first()
    if job is None:
        raise AppError("AI-PHONE-SYNC-JOB-404", "同步任务不存在", 404)
    result = run_scheduled_job(db, job_id=job.id, trigger_type="MANUAL", operator_id=current_user.id)
    set_audit_target("scheduled_job", job.id, job.job_name)
    set_audit_content(f"手动执行AI消息同步任务：{job.job_name}")
    set_audit_diff({"result": result})
    return result


def dispatch_due_ai_phone_sync_jobs(db: Session, batch_size: int = 5) -> dict[str, Any]:
    """Dispatch due global scheduled jobs for legacy compatibility."""
    return dispatch_due_scheduled_jobs(db, batch_size=batch_size)


def serialize_call_record(row: AiPhoneCallRecord) -> dict[str, Any]:
    """Serialize one call record."""
    return {
        "id": row.id,
        "externalId": row.external_id,
        "employeeExternalId": row.employee_external_id,
        "employeeName": row.employee_name,
        "departmentExternalId": row.department_external_id,
        "departmentName": row.department_name,
        "localUserId": row.local_user_id,
        "customerName": row.customer_name,
        "selfNumber": row.self_number,
        "peerNumber": row.peer_number,
        "callType": row.call_type,
        "durationSeconds": row.duration_seconds,
        "startedAt": _to_iso(row.started_at),
        "recordingUrl": row.recording_url,
        "detailSynced": row.detail_synced,
        "transcriptStatus": row.transcript_status,
        "insightStatus": row.insight_status,
        "lastSyncedAt": _to_iso(row.last_synced_at),
    }


def serialize_call_record_detail(row: AiPhoneCallRecordDetail | None) -> dict[str, Any] | None:
    """Serialize one call record detail."""
    if row is None:
        return None
    return {
        "id": row.id,
        "callRecordId": row.call_record_id,
        "externalId": row.external_id,
        "transcriptSegments": row.transcript_segments or [],
        "transcriptText": row.transcript_text,
        "aiInsight": row.ai_insight,
        "aiInsightJson": row.ai_insight_json,
        "generatedAt": _to_iso(row.generated_at),
        "lastSyncedAt": _to_iso(row.last_synced_at),
    }


def serialize_sms_record(row: AiPhoneSmsRecord) -> dict[str, Any]:
    """Serialize one SMS record."""
    return {
        "id": row.id,
        "externalId": row.external_id,
        "employeeName": row.employee_name,
        "departmentName": row.department_name,
        "senderNumber": row.sender_number,
        "receiverNumber": row.receiver_number,
        "content": row.content,
        "direction": row.direction,
        "sentAt": _to_iso(row.sent_at),
        "lastSyncedAt": _to_iso(row.last_synced_at),
    }


def serialize_wechat_call_record(row: AiPhoneWechatCallRecord) -> dict[str, Any]:
    """Serialize one WeChat call record."""
    return {
        "id": row.id,
        "externalId": row.external_id,
        "employeeName": row.employee_name,
        "departmentName": row.department_name,
        "wechatNickname": row.wechat_nickname,
        "wechatAccount": row.wechat_account,
        "durationSeconds": row.duration_seconds,
        "startedAt": _to_iso(row.started_at),
        "recordingUrl": row.recording_url,
        "lastSyncedAt": _to_iso(row.last_synced_at),
    }


def serialize_visit_record(row: AiPhoneVisitRecord) -> dict[str, Any]:
    """Serialize one visit record."""
    return {
        "id": row.id,
        "externalId": row.external_id,
        "employeeName": row.employee_name,
        "departmentName": row.department_name,
        "customerName": row.customer_name,
        "customerPhone": row.customer_phone,
        "checkinStatus": row.checkin_status,
        "bindStatus": row.bind_status,
        "startedAt": _to_iso(row.started_at),
        "startLocation": row.start_location,
        "endedAt": _to_iso(row.ended_at),
        "endLocation": row.end_location,
        "faceImageUrl": row.face_image_url,
        "audioItems": row.audio_items or [],
        "lastSyncedAt": _to_iso(row.last_synced_at),
    }
