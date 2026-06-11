from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
import time
from typing import Any

from sqlalchemy import case, exists, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.db.session import SessionLocal
from app.models.ai_phone import (
    AiPhoneCallRecord,
    AiPhoneCallRecordDetail,
    AiPhoneCallRecordMatch,
    AiPhoneDepartment,
    AiPhoneEmployee,
    AiPhoneSmsRecord,
    AiPhoneVisitRecord,
    AiPhoneWechatCallRecord,
)
from app.models.auth import UnifiedUser
from app.models.business import Customer, FollowRecord, Lead
from app.models.scheduled_job import ScheduledJob
from app.services.ai_phone import AiPhoneClient
from app.services.scheduled_job_scheduler import dispatch_due_scheduled_jobs, run_scheduled_job
from app.services.scheduled_jobs import (
    create_scheduled_job,
    get_scheduled_job,
    get_scheduled_job_checkpoint,
    list_scheduled_job_run_logs,
    list_scheduled_job_runs,
    list_scheduled_jobs,
    serialize_scheduled_job,
    update_scheduled_job_checkpoint,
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
    "ALL": "手机通话记录同步",
    "VERIFY": "AI手机通话一致性补全",
}

CALL_BIND_STATUS_LABELS = {
    "UNMATCHED": "未匹配",
    "CUSTOMER_MATCHED": "已绑定客户",
    "LEAD_MATCHED": "已绑定线索",
    "MULTI_MATCH": "多匹配待确认",
    "AUTO_CREATED_LEAD": "已自动创建线索",
    "EMPLOYEE_UNBOUND": "员工未绑定无法建线索",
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


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _normalize_phone(value: Any) -> str:
    """Normalize a phone number into digits."""
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _first_dict(value: Any) -> dict[str, Any] | None:
    """Return the first dictionary from a list-like value."""
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                return item
    return value if isinstance(value, dict) else None


def _first_value(item: dict[str, Any], *keys: str) -> Any:
    """Return the first non-empty value by common third-party keys."""
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def _to_datetime(value: Any) -> datetime | None:
    """Parse a third-party timestamp into datetime."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, (int, float)):
        seconds = float(value)
        if seconds > 10_000_000_000:
            seconds = seconds / 1000
        return datetime.fromtimestamp(seconds, tz=UTC)
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        return _to_datetime(int(text))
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
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _to_int(value: Any, default: int = 0) -> int:
    """Convert a value into int with fallback."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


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
    sync_type = str(settings.get("syncType") or settings.get("sync_type") or "CALL").upper()
    if sync_type == "ALL":
        sync_type = "CALL"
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
    sync_type = str(payload.get("syncType") or settings.get("syncType") or "CALL").upper()
    if sync_type == "ALL":
        sync_type = "CALL"
    next_settings = {**settings, "syncType": sync_type, "mode": str(settings.get("mode") or "INCREMENTAL").upper()}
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
    result["matches"] = _serialize_call_matches(db, row.id)
    return result


def sync_call_record_detail(db: Session, call_record_id: int) -> AiPhoneCallRecordDetail:
    """Synchronize one call detail from AI phone and persist it locally."""
    row = db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.id == call_record_id).first()
    if row is None:
        raise AppError("AI-PHONE-CALL-404", "通话记录不存在", 404)
    detail = _sync_call_record_detail(db, row, AiPhoneClient())
    db.commit()
    db.refresh(detail)
    return detail


def sync_call_record_detail_by_id(call_record_id: int) -> dict[str, Any]:
    """Synchronize one call detail in an isolated database session."""
    db = SessionLocal()
    try:
        row = db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.id == call_record_id).first()
        if row is None:
            return {"callRecordId": call_record_id, "synced": False, "failed": True, "message": "通话记录不存在"}
        _sync_call_record_detail(db, row, AiPhoneClient())
        db.commit()
        return {"callRecordId": call_record_id, "synced": True, "failed": False}
    except Exception as exc:
        db.rollback()
        try:
            row = db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.id == call_record_id).first()
            if row is not None:
                row.insight_status = "FAILED"
                row.transcript_status = "FAILED"
                row.bind_reason = f"{row.bind_reason or '已同步通话记录'}；同步通话详情失败：{exc}"
                db.add(row)
                db.commit()
        except Exception:
            db.rollback()
        return {"callRecordId": call_record_id, "synced": False, "failed": True, "message": str(exc)}
    finally:
        db.close()


def sync_ai_phone_call_records(
    db: Session,
    *,
    lookback_minutes: int = 35,
    page_size: int = 100,
    max_pages: int = 200,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    detail_sync_enabled: bool = True,
    detail_concurrency: int = 5,
    detail_limit: int = 200,
) -> dict[str, Any]:
    """Synchronize AI phone call records and bind them to local CRM data."""
    normalized_page_size = min(max(1, page_size), 200)
    normalized_max_pages = max(1, max_pages)
    resolved_window_end = window_end or _now()
    resolved_window_start = window_start or (resolved_window_end - timedelta(minutes=max(1, lookback_minutes)))
    if resolved_window_start > resolved_window_end:
        raise AppError("AI-PHONE-CALL-WINDOW-INVALID", "通话同步时间范围不正确", 400)
    client = AiPhoneClient()
    fetched_items: list[dict[str, Any]] = []
    total = 0
    for page in range(1, normalized_max_pages + 1):
        result = client.list_call_records(page=page, page_size=normalized_page_size)
        page_items = result["items"]
        fetched_items.extend(page_items)
        total = max(total, int(result.get("total") or 0))
        if len(page_items) < normalized_page_size or (total and len(fetched_items) >= total):
            break

    payload_items = [_build_call_sync_payload(item) for item in fetched_items]
    window_items = [
        (raw_item, payload)
        for raw_item, payload in zip(fetched_items, payload_items, strict=False)
        if payload["startedAt"] is None or resolved_window_start <= payload["startedAt"] <= resolved_window_end
    ]
    external_ids = [_call_external_id(payload) for _, payload in window_items]
    existing_rows = {
        row.external_id: row
        for row in db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.external_id.in_(external_ids)).all()
    } if external_ids else {}
    employees_by_external_id = _ai_employee_map_by_external_id(db, [payload["employeeExternalId"] for _, payload in window_items])
    employees_by_name = _ai_employee_map_by_name(db, [payload["employeeName"] for _, payload in window_items])

    created_count = 0
    updated_count = 0
    auto_created_count = 0
    follow_record_count = 0
    detail_synced_count = 0
    failed_items: list[dict[str, Any]] = []
    for raw_item, payload in window_items:
        external_id = _call_external_id(payload)
        row = existing_rows.get(external_id)
        if row is None:
            row = AiPhoneCallRecord(external_id=external_id)
            db.add(row)
            created_count += 1
        else:
            updated_count += 1

        employee = _resolve_ai_employee(payload, employees_by_external_id, employees_by_name)
        row.employee_external_id = payload["employeeExternalId"]
        row.employee_name = payload["employeeName"]
        row.department_external_id = payload["departmentExternalId"]
        row.department_name = payload["departmentName"]
        row.local_user_id = employee.local_user_id if employee and employee.local_user_id else None
        row.customer_name = payload["customerName"]
        row.self_number = payload["selfNumber"]
        row.peer_number = payload["peerNumber"]
        row.peer_normalized_phone = payload["peerNormalizedPhone"] or None
        row.call_type = payload["callType"]
        row.duration_seconds = payload["durationSeconds"]
        row.started_at = payload["startedAt"]
        row.recording_url = payload["recordingUrl"]
        row.raw_payload = raw_item
        row.last_synced_at = resolved_window_end
        db.flush()

        try:
            binding_result = _refresh_call_record_binding(db, row, client)
            auto_created_count += int(binding_result.get("autoCreatedLeadCount") or 0)
            follow_record_count += int(binding_result.get("followRecordCount") or 0)
            detail_synced_count += int(binding_result.get("detailSyncedCount") or 0)
        except Exception as exc:
            row.bind_status = "UNMATCHED"
            row.bind_reason = f"绑定客户线索失败：{exc}"
            failed_items.append({"externalId": external_id, "message": str(exc)})
    db.flush()
    db.commit()
    detail_result = sync_ai_phone_call_record_details(
        db,
        window_start=resolved_window_start,
        window_end=resolved_window_end,
        limit=detail_limit,
        concurrency=detail_concurrency,
        enabled=detail_sync_enabled,
    )
    return {
        "syncType": "CALL",
        "scannedCount": len(fetched_items),
        "queuedCount": len(window_items),
        "successCount": len(window_items) - len(failed_items),
        "failedCount": len(failed_items),
        "fetchedCount": len(fetched_items),
        "createdCount": created_count,
        "updatedCount": updated_count,
        "autoCreatedLeadCount": auto_created_count,
        "followRecordCount": follow_record_count,
        "detailSyncedCount": detail_synced_count,
        "detailTargetCount": detail_result["targetCount"],
        "detailBackfillSyncedCount": detail_result["syncedCount"],
        "detailFailedCount": detail_result["failedCount"],
        "detailSkippedCount": detail_result["skippedCount"],
        "snapshot": {
            "total": total,
            "windowStart": _to_iso(resolved_window_start),
            "windowEnd": _to_iso(resolved_window_end),
            "pageSize": normalized_page_size,
            "maxPages": normalized_max_pages,
            "failedItems": failed_items[:100],
            "detail": detail_result,
        },
    }


def sync_ai_phone_call_consistency(
    db: Session,
    *,
    page_size: int = 100,
    max_pages: int = 500,
    detail_sync_enabled: bool = True,
    detail_concurrency: int = 5,
    detail_limit: int = 5000,
) -> dict[str, Any]:
    """Compare third-party call total with local data and backfill missing call records."""
    normalized_page_size = min(max(1, page_size), 200)
    normalized_max_pages = max(1, max_pages)
    local_total_before = db.query(func.count(AiPhoneCallRecord.id)).scalar() or 0
    client = AiPhoneClient()
    fetched_items: list[dict[str, Any]] = []
    third_party_total = 0
    for page in range(1, normalized_max_pages + 1):
        result = client.list_call_records(page=page, page_size=normalized_page_size)
        page_items = result["items"]
        fetched_items.extend(page_items)
        third_party_total = max(third_party_total, int(result.get("total") or 0))
        if len(page_items) < normalized_page_size or (third_party_total and len(fetched_items) >= third_party_total):
            break

    payload_items = [_build_call_sync_payload(item) for item in fetched_items]
    external_ids = [_call_external_id(payload) for payload in payload_items]
    existing_rows = {
        row.external_id: row
        for row in db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.external_id.in_(external_ids)).all()
    } if external_ids else {}
    employees_by_external_id = _ai_employee_map_by_external_id(db, [payload["employeeExternalId"] for payload in payload_items])
    employees_by_name = _ai_employee_map_by_name(db, [payload["employeeName"] for payload in payload_items])

    sync_mark_at = _now()
    created_count = 0
    updated_count = 0
    auto_created_count = 0
    follow_record_count = 0
    detail_synced_count = 0
    failed_items: list[dict[str, Any]] = []
    upserted_record_ids: list[int] = []
    for raw_item, payload in zip(fetched_items, payload_items, strict=False):
        external_id = _call_external_id(payload)
        row = existing_rows.get(external_id)
        if row is None:
            row = AiPhoneCallRecord(external_id=external_id)
            db.add(row)
            created_count += 1
        else:
            updated_count += 1

        employee = _resolve_ai_employee(payload, employees_by_external_id, employees_by_name)
        row.employee_external_id = payload["employeeExternalId"]
        row.employee_name = payload["employeeName"]
        row.department_external_id = payload["departmentExternalId"]
        row.department_name = payload["departmentName"]
        row.local_user_id = employee.local_user_id if employee and employee.local_user_id else None
        row.customer_name = payload["customerName"]
        row.self_number = payload["selfNumber"]
        row.peer_number = payload["peerNumber"]
        row.peer_normalized_phone = payload["peerNormalizedPhone"] or None
        row.call_type = payload["callType"]
        row.duration_seconds = payload["durationSeconds"]
        row.started_at = payload["startedAt"]
        row.recording_url = payload["recordingUrl"]
        row.raw_payload = raw_item
        row.last_synced_at = sync_mark_at
        db.flush()
        upserted_record_ids.append(row.id)

        try:
            binding_result = _refresh_call_record_binding(db, row, client)
            auto_created_count += int(binding_result.get("autoCreatedLeadCount") or 0)
            follow_record_count += int(binding_result.get("followRecordCount") or 0)
            detail_synced_count += int(binding_result.get("detailSyncedCount") or 0)
        except Exception as exc:
            row.bind_status = "UNMATCHED"
            row.bind_reason = f"绑定客户线索失败：{exc}"
            failed_items.append({"externalId": external_id, "message": str(exc)})
    db.flush()
    db.commit()
    detail_result = sync_ai_phone_call_record_details(
        db,
        limit=detail_limit,
        concurrency=detail_concurrency,
        enabled=detail_sync_enabled,
        record_ids=upserted_record_ids,
    )
    local_total_after = db.query(func.count(AiPhoneCallRecord.id)).scalar() or 0
    return {
        "syncType": "VERIFY",
        "scannedCount": len(fetched_items),
        "queuedCount": len(fetched_items),
        "successCount": max(0, len(fetched_items) - len(failed_items)),
        "failedCount": len(failed_items),
        "fetchedCount": len(fetched_items),
        "createdCount": created_count,
        "updatedCount": updated_count,
        "autoCreatedLeadCount": auto_created_count,
        "followRecordCount": follow_record_count,
        "detailSyncedCount": detail_synced_count,
        "detailTargetCount": detail_result["targetCount"],
        "detailBackfillSyncedCount": detail_result["syncedCount"],
        "detailFailedCount": detail_result["failedCount"],
        "detailSkippedCount": detail_result["skippedCount"],
        "thirdPartyTotal": third_party_total,
        "localTotalBefore": int(local_total_before),
        "localTotalAfter": int(local_total_after),
        "missingBeforeCount": max(0, int(third_party_total) - int(local_total_before)),
        "remainingDiffCount": max(0, int(third_party_total) - int(local_total_after)),
        "hasMore": bool(third_party_total and len(fetched_items) < third_party_total),
        "snapshot": {
            "thirdPartyTotal": third_party_total,
            "localTotalBefore": int(local_total_before),
            "localTotalAfter": int(local_total_after),
            "pageSize": normalized_page_size,
            "maxPages": normalized_max_pages,
            "failedItems": failed_items[:100],
            "detail": detail_result,
        },
    }


def sync_ai_phone_call_record_details(
    db: Session,
    *,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    limit: int = 200,
    concurrency: int = 5,
    enabled: bool = True,
    record_ids: list[int] | None = None,
) -> dict[str, Any]:
    """Backfill missing AI phone call details for local call records in one window."""
    normalized_limit = max(0, int(limit or 0))
    normalized_concurrency = min(max(1, int(concurrency or 1)), 10)
    if not enabled or normalized_limit <= 0:
        return {
            "enabled": bool(enabled),
            "targetCount": 0,
            "syncedCount": 0,
            "failedCount": 0,
            "skippedCount": 0,
            "concurrency": normalized_concurrency,
            "failedItems": [],
        }
    detail_exists = exists().where(AiPhoneCallRecordDetail.call_record_id == AiPhoneCallRecord.id)
    query = db.query(AiPhoneCallRecord.id)
    if record_ids is not None:
        normalized_record_ids = sorted({int(item) for item in record_ids if item})
        if not normalized_record_ids:
            return {
                "enabled": True,
                "targetCount": 0,
                "syncedCount": 0,
                "failedCount": 0,
                "skippedCount": 0,
                "concurrency": normalized_concurrency,
                "failedItems": [],
            }
        query = query.filter(AiPhoneCallRecord.id.in_(normalized_record_ids))
    else:
        if window_start is None or window_end is None:
            raise AppError("AI-PHONE-CALL-DETAIL-WINDOW-INVALID", "通话详情补全缺少时间范围", 400)
        query = query.filter(AiPhoneCallRecord.started_at >= window_start, AiPhoneCallRecord.started_at <= window_end)
    rows = (
        query.filter(
            or_(
                AiPhoneCallRecord.detail_synced.is_(False),
                AiPhoneCallRecord.transcript_status.is_(None),
                AiPhoneCallRecord.insight_status.is_(None),
                ~detail_exists,
            )
        )
        .order_by(AiPhoneCallRecord.started_at.desc().nullslast(), AiPhoneCallRecord.id.desc())
        .limit(normalized_limit)
        .all()
    )
    record_ids = [int(row.id) for row in rows]
    if not record_ids:
        return {
            "enabled": True,
            "targetCount": 0,
            "syncedCount": 0,
            "failedCount": 0,
            "skippedCount": 0,
            "concurrency": normalized_concurrency,
            "failedItems": [],
        }
    synced_count = 0
    failed_items: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=normalized_concurrency) as executor:
        futures = {executor.submit(sync_call_record_detail_by_id, record_id): record_id for record_id in record_ids}
        for future in as_completed(futures):
            record_id = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                failed_items.append({"callRecordId": record_id, "message": str(exc)})
                continue
            if result.get("synced"):
                synced_count += 1
            elif result.get("failed"):
                failed_items.append({"callRecordId": record_id, "message": result.get("message") or "同步失败"})
    failed_count = len(failed_items)
    return {
        "enabled": True,
        "targetCount": len(record_ids),
        "syncedCount": synced_count,
        "failedCount": failed_count,
        "skippedCount": max(0, len(record_ids) - synced_count - failed_count),
        "concurrency": normalized_concurrency,
        "failedItems": failed_items[:100],
    }


MESSAGE_SYNC_CONFIGS: dict[str, dict[str, Any]] = {
    "SMS": {
        "label": "AI手机短信记录",
        "model": AiPhoneSmsRecord,
        "client_method": "list_sms_records",
        "time_field": "sentAt",
        "local_time_column": AiPhoneSmsRecord.sent_at,
    },
    "WECHAT_CALL": {
        "label": "AI微信语音记录",
        "model": AiPhoneWechatCallRecord,
        "client_method": "list_wechat_call_records",
        "time_field": "startedAt",
        "local_time_column": AiPhoneWechatCallRecord.started_at,
    },
    "VISIT": {
        "label": "AI面谈拜访记录",
        "model": AiPhoneVisitRecord,
        "client_method": "list_visit_records",
        "time_field": "startedAt",
        "local_time_column": AiPhoneVisitRecord.started_at,
    },
}


def sync_ai_phone_message_records(
    db: Session,
    *,
    sync_type: str,
    lookback_minutes: int = 35,
    page_size: int = 100,
    max_pages: int = 200,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
) -> dict[str, Any]:
    """Synchronize one non-call AI phone message type by local time window."""
    normalized_sync_type = str(sync_type or "").strip().upper()
    config = MESSAGE_SYNC_CONFIGS.get(normalized_sync_type)
    if config is None:
        raise AppError("AI-PHONE-MESSAGE-SYNC-TYPE-INVALID", "AI手机消息同步类型不支持", 400)
    resolved_window_end = window_end or _now()
    resolved_window_start = window_start or (resolved_window_end - timedelta(minutes=max(1, lookback_minutes)))
    if resolved_window_start > resolved_window_end:
        raise AppError("AI-PHONE-MESSAGE-WINDOW-INVALID", "AI手机消息同步时间范围不正确", 400)
    result = _sync_ai_phone_message_records_by_window(
        db,
        sync_type=normalized_sync_type,
        page_size=page_size,
        max_pages=max_pages,
        window_start=resolved_window_start,
        window_end=resolved_window_end,
        consistency=False,
    )
    result["mode"] = "INCREMENTAL"
    return result


def sync_ai_phone_message_consistency(
    db: Session,
    *,
    sync_type: str,
    page_size: int = 100,
    max_pages: int = 500,
) -> dict[str, Any]:
    """Compare one third-party message total with local data and backfill all fetched records."""
    normalized_sync_type = str(sync_type or "").strip().upper()
    if normalized_sync_type not in MESSAGE_SYNC_CONFIGS:
        raise AppError("AI-PHONE-MESSAGE-CONSISTENCY-TYPE-INVALID", "AI手机消息补全类型不支持", 400)
    result = _sync_ai_phone_message_records_by_window(
        db,
        sync_type=normalized_sync_type,
        page_size=page_size,
        max_pages=max_pages,
        window_start=None,
        window_end=None,
        consistency=True,
    )
    result["mode"] = "CONSISTENCY"
    return result


def _sync_ai_phone_message_records_by_window(
    db: Session,
    *,
    sync_type: str,
    page_size: int,
    max_pages: int,
    window_start: datetime | None,
    window_end: datetime | None,
    consistency: bool,
) -> dict[str, Any]:
    """Fetch, filter, and upsert one AI phone message type."""
    config = MESSAGE_SYNC_CONFIGS[sync_type]
    model = config["model"]
    normalized_page_size = min(max(1, page_size), 200)
    normalized_max_pages = max(1, max_pages)
    local_total_before = db.query(func.count(model.id)).scalar() or 0
    client = AiPhoneClient()
    list_method = getattr(client, str(config["client_method"]))
    fetched_items: list[dict[str, Any]] = []
    third_party_total = 0
    for page in range(1, normalized_max_pages + 1):
        result = list_method(page=page, page_size=normalized_page_size)
        page_items = result["items"]
        fetched_items.extend(page_items)
        third_party_total = max(third_party_total, int(result.get("total") or 0))
        if len(page_items) < normalized_page_size or (third_party_total and len(fetched_items) >= third_party_total):
            break

    payload_items = [_build_message_sync_payload(sync_type, item) for item in fetched_items]
    if consistency:
        selected_items = list(zip(fetched_items, payload_items, strict=False))
    else:
        time_field = str(config["time_field"])
        selected_items = [
            (raw_item, payload)
            for raw_item, payload in zip(fetched_items, payload_items, strict=False)
            if payload[time_field] is None or (window_start is not None and window_end is not None and window_start <= payload[time_field] <= window_end)
        ]
    external_ids = [_message_external_id(sync_type, payload) for _, payload in selected_items]
    existing_rows = {
        row.external_id: row
        for row in db.query(model).filter(model.external_id.in_(external_ids)).all()
    } if external_ids else {}
    employees_by_external_id = _ai_employee_map_by_external_id(db, [payload["employeeExternalId"] for _, payload in selected_items])
    employees_by_name = _ai_employee_map_by_name(db, [payload["employeeName"] for _, payload in selected_items])
    sync_mark_at = _now()
    created_count = 0
    updated_count = 0
    failed_items: list[dict[str, Any]] = []
    for raw_item, payload in selected_items:
        try:
            external_id = _message_external_id(sync_type, payload)
            row = existing_rows.get(external_id)
            if row is None:
                row = model(external_id=external_id)
                db.add(row)
                created_count += 1
            else:
                updated_count += 1
            employee = _resolve_ai_employee(payload, employees_by_external_id, employees_by_name)
            _apply_message_payload(sync_type, row, payload, raw_item, employee, sync_mark_at)
        except Exception as exc:
            failed_items.append({"externalId": payload.get("externalId"), "message": str(exc)})
    db.flush()
    db.commit()
    local_total_after = db.query(func.count(model.id)).scalar() or 0
    return {
        "syncType": sync_type,
        "label": config["label"],
        "scannedCount": len(fetched_items),
        "queuedCount": len(selected_items),
        "successCount": max(0, len(selected_items) - len(failed_items)),
        "failedCount": len(failed_items),
        "fetchedCount": len(fetched_items),
        "createdCount": created_count,
        "updatedCount": updated_count,
        "autoCreatedLeadCount": 0,
        "thirdPartyTotal": third_party_total if consistency else 0,
        "localTotalBefore": int(local_total_before) if consistency else 0,
        "localTotalAfter": int(local_total_after) if consistency else 0,
        "missingBeforeCount": max(0, int(third_party_total) - int(local_total_before)) if consistency else 0,
        "remainingDiffCount": max(0, int(third_party_total) - int(local_total_after)) if consistency else 0,
        "hasMore": bool(third_party_total and len(fetched_items) < third_party_total),
        "snapshot": {
            "thirdPartyTotal": third_party_total,
            "localTotalBefore": int(local_total_before),
            "localTotalAfter": int(local_total_after),
            "windowStart": _to_iso(window_start),
            "windowEnd": _to_iso(window_end),
            "pageSize": normalized_page_size,
            "maxPages": normalized_max_pages,
            "failedItems": failed_items[:100],
        },
    }


def sync_ai_phone_departments(db: Session) -> dict[str, Any]:
    """Synchronize AI phone department tree into the local cache."""
    client = AiPhoneClient()
    fetched_items = client.list_departments()
    now = _now()
    flat_items: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for item in fetched_items:
        _collect_department_items(item, None, [], flat_items)

    external_ids = [_department_external_id(payload) for _, payload in flat_items]
    existing_rows = {
        row.external_id: row
        for row in db.query(AiPhoneDepartment).filter(AiPhoneDepartment.external_id.in_(external_ids)).all()
    } if external_ids else {}

    created_count = 0
    updated_count = 0
    failed_items: list[dict[str, Any]] = []
    for raw_item, payload in flat_items:
        try:
            external_id = _department_external_id(payload)
            row = existing_rows.get(external_id)
            if row is None:
                row = AiPhoneDepartment(external_id=external_id, created_by=1)
                db.add(row)
                created_count += 1
            else:
                updated_count += 1
            row.parent_external_id = payload["parentExternalId"]
            row.department_name = payload["departmentName"]
            row.department_path = payload["departmentPath"]
            row.sort = payload["sort"]
            row.status = payload["status"]
            row.raw_payload = raw_item
            row.last_synced_at = now
            row.updated_by = 1
        except Exception as exc:
            failed_items.append({"item": raw_item, "message": str(exc)})
    db.flush()
    return {
        "syncType": "DEPARTMENT",
        "scannedCount": len(flat_items),
        "queuedCount": len(flat_items),
        "successCount": len(flat_items) - len(failed_items),
        "failedCount": len(failed_items),
        "fetchedCount": len(flat_items),
        "createdCount": created_count,
        "updatedCount": updated_count,
        "snapshot": {"failedItems": failed_items[:100]},
    }


def sync_ai_phone_sms_records(
    db: Session,
    *,
    lookback_minutes: int = 35,
    page_size: int = 100,
    max_pages: int = 200,
    checkpoint_job_code: str | None = None,
    retry_times: int = 3,
    retry_backoff_seconds: list[int] | None = None,
) -> dict[str, Any]:
    """Synchronize AI phone SMS records into the local cache."""
    return _sync_ai_phone_message_records(
        db,
        sync_type="SMS",
        list_func=lambda client, page, size: client.list_sms_records(page=page, page_size=size),
        build_payload=_build_sms_sync_payload,
        external_id_func=_sms_external_id,
        row_model=AiPhoneSmsRecord,
        apply_payload=_apply_sms_payload,
        time_key="sentAt",
        lookback_minutes=lookback_minutes,
        page_size=page_size,
        max_pages=max_pages,
        checkpoint_job_code=checkpoint_job_code,
        retry_times=retry_times,
        retry_backoff_seconds=retry_backoff_seconds,
    )


def sync_ai_phone_wechat_call_records(
    db: Session,
    *,
    lookback_minutes: int = 35,
    page_size: int = 100,
    max_pages: int = 200,
    checkpoint_job_code: str | None = None,
    retry_times: int = 3,
    retry_backoff_seconds: list[int] | None = None,
) -> dict[str, Any]:
    """Synchronize AI phone WeChat call records into the local cache."""
    return _sync_ai_phone_message_records(
        db,
        sync_type="WECHAT_CALL",
        list_func=lambda client, page, size: client.list_wechat_call_records(page=page, page_size=size),
        build_payload=_build_wechat_call_sync_payload,
        external_id_func=_wechat_call_external_id,
        row_model=AiPhoneWechatCallRecord,
        apply_payload=_apply_wechat_call_payload,
        time_key="startedAt",
        lookback_minutes=lookback_minutes,
        page_size=page_size,
        max_pages=max_pages,
        checkpoint_job_code=checkpoint_job_code,
        retry_times=retry_times,
        retry_backoff_seconds=retry_backoff_seconds,
    )


def sync_ai_phone_visit_records(
    db: Session,
    *,
    lookback_minutes: int = 35,
    page_size: int = 100,
    max_pages: int = 200,
    checkpoint_job_code: str | None = None,
    retry_times: int = 3,
    retry_backoff_seconds: list[int] | None = None,
) -> dict[str, Any]:
    """Synchronize AI phone visit records into the local cache."""
    return _sync_ai_phone_message_records(
        db,
        sync_type="VISIT",
        list_func=lambda client, page, size: client.list_visit_records(page=page, page_size=size),
        build_payload=_build_visit_sync_payload,
        external_id_func=_visit_external_id,
        row_model=AiPhoneVisitRecord,
        apply_payload=_apply_visit_payload,
        time_key="startedAt",
        lookback_minutes=lookback_minutes,
        page_size=page_size,
        max_pages=max_pages,
        checkpoint_job_code=checkpoint_job_code,
        retry_times=retry_times,
        retry_backoff_seconds=retry_backoff_seconds,
    )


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


def _build_call_sync_payload(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize one third-party call record for local persistence."""
    user = _first_dict(_first_value(item, "user", "employee", "adminUser", "bindUser")) or {}
    department = _first_dict(_first_value(item, "department", "dept")) or {}
    peer_number = _first_value(
        item,
        "peerNumber",
        "peer_number",
        "customerPhone",
        "customer_phone",
        "otherMobile",
        "other_mobile",
        "otherPhoneNumber",
        "other_phone_number",
        "phone",
        "mobile",
    )
    started_at = _to_datetime(_first_value(item, "startedAt", "started_at", "callTime", "call_time", "startAt", "start_at", "startTime", "start_time", "createTime", "created_at"))
    duration = _to_int(_first_value(item, "durationSeconds", "duration_seconds", "duration", "callDuration"))
    if duration > 10_000:
        duration = round(duration / 1000)
    return {
        "externalId": str(_first_value(item, "externalId", "callRecordAutoId", "autoId", "id", "callRecordId") or "").strip(),
        "employeeExternalId": str(_first_value(item, "employeeExternalId", "employeeId", "userId", "user_id") or user.get("userId") or user.get("id") or "").strip() or None,
        "employeeName": _first_value(item, "employeeName", "userName", "staffName") or user.get("name") or user.get("userName"),
        "departmentExternalId": str(_first_value(item, "departmentExternalId", "departmentId", "deptId") or department.get("id") or "").strip() or None,
        "departmentName": _first_value(item, "departmentName", "deptName") or department.get("departmentName") or department.get("name"),
        "customerName": _first_value(item, "customerName", "customer_name", "peerName", "name"),
        "selfNumber": _first_value(item, "selfNumber", "self_number", "myPhoneNumber", "my_phone_number", "mobile", "caller", "callerNumber"),
        "peerNumber": str(peer_number or "").strip() or None,
        "peerNormalizedPhone": _normalize_phone(peer_number),
        "callType": str(_first_value(item, "callType", "call_type", "type", "direction") or "").strip() or None,
        "durationSeconds": duration,
        "startedAt": started_at,
        "recordingUrl": _first_value(item, "recordingUrl", "recording_url", "recordUrl", "record_url", "voiceUrl", "mp3VoiceUrl", "audioUrl"),
    }


def _collect_department_items(
    item: dict[str, Any],
    parent_external_id: str | None,
    parent_names: list[str],
    result: list[tuple[dict[str, Any], dict[str, Any]]],
) -> None:
    """Flatten one department tree node and its children."""
    external_id = str(_first_value(item, "externalId", "departmentId", "deptId", "id") or "").strip()
    name = str(_first_value(item, "departmentName", "deptName", "name", "label") or "").strip()
    if external_id or name:
        names = [*parent_names, name] if name else parent_names
        result.append(
            (
                item,
                {
                    "externalId": external_id,
                    "parentExternalId": parent_external_id,
                    "departmentName": name,
                    "departmentPath": "/".join(names) if names else None,
                    "sort": _to_int(_first_value(item, "sort", "order", "rank"), 0),
                    "status": str(_first_value(item, "status", "state") or "ACTIVE"),
                },
            )
        )
    next_parent_id = external_id or parent_external_id
    next_parent_names = [*parent_names, name] if name else parent_names
    children = _first_value(item, "children", "childList", "list", "items")
    if isinstance(children, list):
        for child in children:
            if isinstance(child, dict):
                _collect_department_items(child, next_parent_id, next_parent_names, result)


def _department_external_id(payload: dict[str, Any]) -> str:
    """Return a stable external id for one department payload."""
    external_id = str(payload.get("externalId") or "").strip()
    if external_id:
        return external_id
    name = str(payload.get("departmentPath") or payload.get("departmentName") or "").strip()
    if not name:
        raise AppError("AI-PHONE-DEPARTMENT-001", "AI手机组织架构缺少第三方ID和部门名称", 502)
    return name


def _sync_ai_phone_message_records(
    db: Session,
    *,
    sync_type: str,
    list_func: Any,
    build_payload: Any,
    external_id_func: Any,
    row_model: Any,
    apply_payload: Any,
    time_key: str,
    lookback_minutes: int,
    page_size: int,
    max_pages: int,
    checkpoint_job_code: str | None = None,
    retry_times: int = 3,
    retry_backoff_seconds: list[int] | None = None,
) -> dict[str, Any]:
    """Synchronize one paginated AI phone message record type."""
    normalized_page_size = min(max(1, page_size), 200)
    normalized_max_pages = max(1, max_pages)
    window_end = _now()
    window_start = window_end - timedelta(minutes=max(1, lookback_minutes))
    client = AiPhoneClient()
    fetched_items: list[dict[str, Any]] = []
    total = 0
    checkpoint = None
    start_page = 1
    last_processed_page = 0
    failed_pages: list[dict[str, Any]] = []
    if checkpoint_job_code:
        checkpoint = get_scheduled_job_checkpoint(db, job_code=checkpoint_job_code, sync_type=sync_type)
        start_page = max(1, int(checkpoint.last_page_no or 0) + 1)
    end_page = start_page + normalized_max_pages - 1
    for page in range(start_page, end_page + 1):
        try:
            result = _call_list_page_with_retry(
                list_func,
                client,
                page,
                normalized_page_size,
                retry_times=retry_times,
                retry_backoff_seconds=retry_backoff_seconds,
            )
        except Exception as exc:
            failed_pages.append({"pageNo": page, "message": str(exc)})
            if checkpoint is not None:
                update_scheduled_job_checkpoint(
                    db,
                    checkpoint,
                    last_page_no=max(start_page - 1, page - 1),
                    checkpoint_status="FAILED",
                    last_error=str(exc),
                    extra_state={"failedPageNo": page, "failedPages": failed_pages[:20]},
                )
            break
        page_items = result["items"]
        fetched_items.extend(page_items)
        last_processed_page = page
        total = max(total, int(result.get("total") or 0))
        if len(page_items) < normalized_page_size or (total and len(fetched_items) >= total):
            if checkpoint is not None:
                update_scheduled_job_checkpoint(
                    db,
                    checkpoint,
                    last_page_no=0,
                    cursor_value=None,
                    checkpoint_status="ACTIVE",
                    last_error=None,
                    extra_state={"cycleCompletedAt": _to_iso(window_end), "total": total},
                )
            break

    payload_items = [build_payload(item) for item in fetched_items]
    window_items = [
        (raw_item, payload)
        for raw_item, payload in zip(fetched_items, payload_items, strict=False)
        if payload[time_key] is None or window_start <= payload[time_key] <= window_end
    ]
    external_ids = [external_id_func(payload) for _, payload in window_items]
    existing_rows = {
        row.external_id: row
        for row in db.query(row_model).filter(row_model.external_id.in_(external_ids)).all()
    } if external_ids else {}
    employees_by_external_id = _ai_employee_map_by_external_id(db, [payload["employeeExternalId"] for _, payload in window_items])
    employees_by_name = _ai_employee_map_by_name(db, [payload["employeeName"] for _, payload in window_items])

    created_count = 0
    updated_count = 0
    failed_items: list[dict[str, Any]] = []
    for raw_item, payload in window_items:
        try:
            external_id = external_id_func(payload)
            row = existing_rows.get(external_id)
            if row is None:
                row = row_model(external_id=external_id)
                db.add(row)
                created_count += 1
            else:
                updated_count += 1
            employee = _resolve_ai_employee(payload, employees_by_external_id, employees_by_name)
            apply_payload(row, payload, raw_item, employee, window_end)
        except Exception as exc:
            failed_items.append({"externalId": payload.get("externalId"), "message": str(exc)})
    if checkpoint is not None and not failed_pages:
        update_scheduled_job_checkpoint(
            db,
            checkpoint,
            last_page_no=last_processed_page if last_processed_page >= start_page else checkpoint.last_page_no,
            checkpoint_status="ACTIVE",
            last_error=None,
            extra_state={
                "startPage": start_page,
                "endPage": end_page,
                "lastProcessedPage": last_processed_page,
                "total": total,
                "windowStart": _to_iso(window_start),
                "windowEnd": _to_iso(window_end),
            },
        )
    db.flush()
    return {
        "syncType": sync_type,
        "scannedCount": len(fetched_items),
        "queuedCount": len(window_items),
        "successCount": len(window_items) - len(failed_items),
        "failedCount": len(failed_items),
        "pageFailedCount": len(failed_pages),
        "fetchedCount": len(fetched_items),
        "createdCount": created_count,
        "updatedCount": updated_count,
        "runStatus": "PARTIAL_SUCCESS" if failed_pages and fetched_items else ("FAILED" if failed_pages else None),
        "snapshot": {
            "total": total,
            "windowStart": _to_iso(window_start),
            "windowEnd": _to_iso(window_end),
            "pageSize": normalized_page_size,
            "maxPages": normalized_max_pages,
            "startPage": start_page,
            "endPage": end_page,
            "lastProcessedPage": last_processed_page,
            "failedItems": failed_items[:100],
            "failedPages": failed_pages[:20],
        },
    }


def _call_list_page_with_retry(
    list_func: Any,
    client: AiPhoneClient,
    page: int,
    page_size: int,
    *,
    retry_times: int,
    retry_backoff_seconds: list[int] | None,
) -> dict[str, Any]:
    """Call one third-party list page with retry and backoff."""
    backoff = retry_backoff_seconds or [1, 3, 8]
    attempts = max(1, retry_times)
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return list_func(client, page, page_size)
        except Exception as exc:
            last_error = exc
            if attempt >= attempts or not _is_retryable_ai_phone_error(exc):
                raise
            time.sleep(backoff[min(attempt - 1, len(backoff) - 1)])
    if last_error is not None:
        raise last_error
    raise AppError("AI-PHONE-SYNC-RETRY-001", "AI手机分页同步失败", 502)


def _is_retryable_ai_phone_error(exc: Exception) -> bool:
    """Return whether an AI phone page error should be retried."""
    message = str(exc).lower()
    return any(
        pattern in message
        for pattern in (
            "remote end closed connection",
            "read operation timed out",
            "timed out",
            "connection reset",
            "temporarily unavailable",
        )
    )


def _common_employee_payload(item: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return nested user and department objects from one third-party record."""
    user = _first_dict(_first_value(item, "user", "employee", "adminUser", "bindUser")) or {}
    department = _first_dict(_first_value(item, "department", "dept")) or {}
    return user, department


def _common_message_payload(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize common employee and department fields for message records."""
    user, department = _common_employee_payload(item)
    return {
        "employeeExternalId": str(_first_value(item, "employeeExternalId", "employeeId", "userId", "user_id") or user.get("userId") or user.get("id") or "").strip() or None,
        "employeeName": _first_value(item, "employeeName", "userName", "staffName") or user.get("name") or user.get("userName"),
        "departmentExternalId": str(_first_value(item, "departmentExternalId", "departmentId", "deptId") or department.get("id") or "").strip() or None,
        "departmentName": _first_value(item, "departmentName", "deptName") or department.get("departmentName") or department.get("name"),
    }


def _build_sms_sync_payload(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize one third-party SMS record for local persistence."""
    payload = _common_message_payload(item)
    sent_at = _to_datetime(_first_value(item, "sentAt", "sent_at", "smsTime", "sms_time", "sendTime", "send_time", "createTime", "created_at"))
    payload.update(
        {
            "externalId": str(_first_value(item, "externalId", "smsAutoId", "autoId", "id", "smsId") or "").strip(),
            "senderNumber": str(_first_value(item, "senderNumber", "sender_number", "sendMobile", "from", "mobile") or "").strip() or None,
            "receiverNumber": str(_first_value(item, "receiverNumber", "receiver_number", "receiveMobile", "to", "phone") or "").strip() or None,
            "content": _first_value(item, "content", "smsContent", "message", "text"),
            "direction": str(_first_value(item, "direction", "smsType", "type", "sendType") or "").strip() or None,
            "sentAt": sent_at,
        }
    )
    return payload


def _build_wechat_call_sync_payload(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize one third-party WeChat call record for local persistence."""
    payload = _common_message_payload(item)
    started_at = _to_datetime(_first_value(item, "startedAt", "started_at", "callTime", "call_time", "startTime", "start_time", "createTime", "created_at"))
    duration = _to_int(_first_value(item, "durationSeconds", "duration_seconds", "duration", "callDuration"))
    if duration > 10_000:
        duration = round(duration / 1000)
    payload.update(
        {
            "externalId": str(_first_value(item, "externalId", "wxCallAutoId", "autoId", "id", "callId") or "").strip(),
            "wechatNickname": _first_value(item, "wechatNickname", "wechat_nickname", "nickName", "nickname", "customerName"),
            "wechatAccount": _first_value(item, "wechatAccount", "wechat_account", "wxAccount", "wechatId"),
            "durationSeconds": duration,
            "startedAt": started_at,
            "recordingUrl": _first_value(item, "recordingUrl", "recording_url", "recordUrl", "voiceUrl", "mp3VoiceUrl", "audioUrl"),
        }
    )
    return payload


def _build_visit_sync_payload(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize one third-party visit record for local persistence."""
    payload = _common_message_payload(item)
    started_at = _to_datetime(_first_value(item, "startedAt", "started_at", "visitTime", "visit_time", "startTime", "start_time", "checkinTime", "createTime", "created_at"))
    ended_at = _to_datetime(_first_value(item, "endedAt", "ended_at", "endTime", "end_time", "checkoutTime"))
    payload.update(
        {
            "externalId": str(_first_value(item, "externalId", "visitAutoId", "autoId", "id", "visitId") or "").strip(),
            "customerName": _first_value(item, "customerName", "customer_name", "name", "peerName"),
            "customerPhone": str(_first_value(item, "customerPhone", "customer_phone", "phone", "mobile") or "").strip() or None,
            "checkinStatus": str(_first_value(item, "checkinStatus", "checkin_status", "status", "state") or "").strip() or None,
            "bindStatus": str(_first_value(item, "bindStatus", "bind_status", "isBind", "binded") or "").strip() or None,
            "startedAt": started_at,
            "startLocation": _first_value(item, "startLocation", "start_location", "location", "address", "checkinAddress"),
            "endedAt": ended_at,
            "endLocation": _first_value(item, "endLocation", "end_location", "checkoutAddress"),
            "faceImageUrl": _first_value(item, "faceImageUrl", "face_image_url", "imageUrl", "photoUrl", "pictureUrl"),
            "audioItems": _first_value(item, "audioItems", "audio_items", "audios", "audioList", "voiceList"),
        }
    )
    return payload


def _sms_external_id(payload: dict[str, Any]) -> str:
    """Return a stable external id for one SMS payload."""
    return _required_message_external_id(payload, "AI-PHONE-SMS-001", "AI手机短信记录缺少第三方ID")


def _wechat_call_external_id(payload: dict[str, Any]) -> str:
    """Return a stable external id for one WeChat call payload."""
    return _required_message_external_id(payload, "AI-PHONE-WECHAT-CALL-001", "AI手机微信语音记录缺少第三方ID")


def _visit_external_id(payload: dict[str, Any]) -> str:
    """Return a stable external id for one visit payload."""
    return _required_message_external_id(payload, "AI-PHONE-VISIT-001", "AI手机面谈拜访记录缺少第三方ID")


def _required_message_external_id(payload: dict[str, Any], code: str, message: str) -> str:
    """Return one required message external id."""
    external_id = str(payload.get("externalId") or "").strip()
    if not external_id:
        raise AppError(code, message, 502)
    return external_id


def _apply_sms_payload(
    row: AiPhoneSmsRecord,
    payload: dict[str, Any],
    raw_item: dict[str, Any],
    employee: AiPhoneEmployee | None,
    synced_at: datetime,
) -> None:
    """Apply normalized SMS payload to a local row."""
    row.employee_external_id = payload["employeeExternalId"]
    row.employee_name = payload["employeeName"]
    row.department_external_id = payload["departmentExternalId"]
    row.department_name = payload["departmentName"]
    row.local_user_id = employee.local_user_id if employee and employee.local_user_id else None
    row.sender_number = payload["senderNumber"]
    row.receiver_number = payload["receiverNumber"]
    row.content = payload["content"]
    row.direction = payload["direction"]
    row.sent_at = payload["sentAt"]
    row.raw_payload = raw_item
    row.last_synced_at = synced_at


def _apply_wechat_call_payload(
    row: AiPhoneWechatCallRecord,
    payload: dict[str, Any],
    raw_item: dict[str, Any],
    employee: AiPhoneEmployee | None,
    synced_at: datetime,
) -> None:
    """Apply normalized WeChat call payload to a local row."""
    row.employee_external_id = payload["employeeExternalId"]
    row.employee_name = payload["employeeName"]
    row.department_external_id = payload["departmentExternalId"]
    row.department_name = payload["departmentName"]
    row.local_user_id = employee.local_user_id if employee and employee.local_user_id else None
    row.wechat_nickname = payload["wechatNickname"]
    row.wechat_account = payload["wechatAccount"]
    row.duration_seconds = payload["durationSeconds"]
    row.started_at = payload["startedAt"]
    row.recording_url = payload["recordingUrl"]
    row.raw_payload = raw_item
    row.last_synced_at = synced_at


def _apply_visit_payload(
    row: AiPhoneVisitRecord,
    payload: dict[str, Any],
    raw_item: dict[str, Any],
    employee: AiPhoneEmployee | None,
    synced_at: datetime,
) -> None:
    """Apply normalized visit payload to a local row."""
    row.employee_external_id = payload["employeeExternalId"]
    row.employee_name = payload["employeeName"]
    row.department_external_id = payload["departmentExternalId"]
    row.department_name = payload["departmentName"]
    row.local_user_id = employee.local_user_id if employee and employee.local_user_id else None
    row.customer_name = payload["customerName"]
    row.customer_phone = payload["customerPhone"]
    row.checkin_status = payload["checkinStatus"]
    row.bind_status = payload["bindStatus"]
    row.started_at = payload["startedAt"]
    row.start_location = payload["startLocation"]
    row.ended_at = payload["endedAt"]
    row.end_location = payload["endLocation"]
    row.face_image_url = payload["faceImageUrl"]
    row.audio_items = payload["audioItems"] if isinstance(payload["audioItems"], list) else []
    row.raw_payload = raw_item
    row.last_synced_at = synced_at


def _call_external_id(payload: dict[str, Any]) -> str:
    """Return a stable external id for one call payload."""
    external_id = str(payload.get("externalId") or "").strip()
    if not external_id:
        raise AppError("AI-PHONE-CALL-001", "AI手机通话记录缺少第三方ID", 502)
    return external_id


def _build_message_sync_payload(sync_type: str, item: dict[str, Any]) -> dict[str, Any]:
    """Normalize one third-party non-call message record for local persistence."""
    user = _first_dict(_first_value(item, "user", "employee", "adminUser", "bindUser")) or {}
    department = _first_dict(_first_value(item, "department", "dept")) or {}
    base = {
        "externalId": str(_first_value(item, "externalId", "autoId", "id", "recordId", "messageId") or "").strip(),
        "employeeExternalId": str(_first_value(item, "employeeExternalId", "employeeId", "userId", "user_id") or user.get("userId") or user.get("id") or "").strip() or None,
        "employeeName": _first_value(item, "employeeName", "userName", "staffName") or user.get("name") or user.get("userName"),
        "departmentExternalId": str(_first_value(item, "departmentExternalId", "departmentId", "deptId") or department.get("id") or "").strip() or None,
        "departmentName": _first_value(item, "departmentName", "deptName") or department.get("departmentName") or department.get("name"),
    }
    if sync_type == "SMS":
        return {
            **base,
            "externalId": base["externalId"] or str(_first_value(item, "smsAutoId", "smsId") or "").strip(),
            "senderNumber": str(_first_value(item, "senderNumber", "sendPhoneNumber", "sendPhone", "fromPhone", "fromMobile", "selfNumber", "mobile") or "").strip() or None,
            "receiverNumber": str(_first_value(item, "receiverNumber", "recievePhoneNumber", "receivePhoneNumber", "receivePhone", "toPhone", "toMobile", "peerNumber", "phone") or "").strip() or None,
            "content": _first_value(item, "content", "body", "smsContent", "message", "text"),
            "direction": _text_value(_first_value(item, "direction", "smsType", "type", "sendReceiveType")),
            "sentAt": _to_datetime(_first_value(item, "sentAt", "smsAt", "smsTime", "sendTime", "createTime", "created_at")),
        }
    if sync_type == "WECHAT_CALL":
        duration = _to_int(_first_value(item, "durationSeconds", "duration_seconds", "duration", "callDuration"))
        if duration > 10_000:
            duration = round(duration / 1000)
        return {
            **base,
            "externalId": base["externalId"] or str(_first_value(item, "wxCallAutoId", "wechatCallId", "callRecordId") or "").strip(),
            "wechatNickname": _first_value(item, "wechatNickname", "wxNickname", "nickName", "nickname", "customerName"),
            "wechatAccount": _first_value(item, "wechatAccount", "wxAccount", "wechatId", "wxId", "account"),
            "durationSeconds": duration,
            "startedAt": _to_datetime(_first_value(item, "startedAt", "startAt", "startTime", "callTime", "createTime", "created_at")),
            "recordingUrl": _first_value(item, "recordingUrl", "recordUrl", "voiceUrl", "mp3VoiceUrl", "audioUrl"),
        }
    if sync_type == "VISIT":
        return {
            **base,
            "externalId": base["externalId"] or str(_first_value(item, "visitAutoId", "visitId") or "").strip(),
            "customerName": _first_value(item, "customerName", "customer_name", "clientName", "name"),
            "customerPhone": str(_first_value(item, "customerPhone", "customerMobile", "customer_phone", "phone", "mobile") or "").strip() or None,
            "checkinStatus": _text_value(_first_value(item, "checkinStatus", "checkStatus", "status", "visitStatus")),
            "bindStatus": _text_value(_first_value(item, "bindStatus", "bind_status")),
            "startedAt": _to_datetime(_first_value(item, "startedAt", "startVisitTime", "startTime", "checkinTime", "createTime", "created_at")),
            "startLocation": _first_value(item, "startLocation", "startVisitLocation", "startAddress", "checkinAddress", "address"),
            "endedAt": _to_datetime(_first_value(item, "endedAt", "endVisitTime", "endTime", "checkoutTime")),
            "endLocation": _first_value(item, "endLocation", "endVisitLocation", "endAddress", "checkoutAddress"),
            "faceImageUrl": _first_value(item, "faceImageUrl", "facePhoto", "faceUrl", "imageUrl", "photoUrl"),
            "audioItems": _extract_visit_audio_items(item),
        }
    raise AppError("AI-PHONE-MESSAGE-PAYLOAD-TYPE-INVALID", "AI手机消息类型不支持", 400)


def _message_external_id(sync_type: str, payload: dict[str, Any]) -> str:
    """Return a stable external id for one non-call message payload."""
    external_id = str(payload.get("externalId") or "").strip()
    if not external_id:
        raise AppError("AI-PHONE-MESSAGE-EXTERNAL-ID-EMPTY", f"{SYNC_TYPE_LABELS.get(sync_type, sync_type)}缺少第三方ID", 502)
    return external_id


def _apply_message_payload(
    sync_type: str,
    row: AiPhoneSmsRecord | AiPhoneWechatCallRecord | AiPhoneVisitRecord,
    payload: dict[str, Any],
    raw_item: dict[str, Any],
    employee: AiPhoneEmployee | None,
    sync_mark_at: datetime,
) -> None:
    """Apply one normalized non-call message payload to its local row."""
    row.employee_external_id = payload["employeeExternalId"]
    row.employee_name = payload["employeeName"]
    row.department_external_id = payload["departmentExternalId"]
    row.department_name = payload["departmentName"]
    row.local_user_id = employee.local_user_id if employee and employee.local_user_id else None
    row.raw_payload = raw_item
    row.last_synced_at = sync_mark_at
    if sync_type == "SMS" and isinstance(row, AiPhoneSmsRecord):
        row.sender_number = payload["senderNumber"]
        row.receiver_number = payload["receiverNumber"]
        row.content = payload["content"]
        row.direction = payload["direction"]
        row.sent_at = payload["sentAt"]
    elif sync_type == "WECHAT_CALL" and isinstance(row, AiPhoneWechatCallRecord):
        row.wechat_nickname = payload["wechatNickname"]
        row.wechat_account = payload["wechatAccount"]
        row.duration_seconds = payload["durationSeconds"]
        row.started_at = payload["startedAt"]
        row.recording_url = payload["recordingUrl"]
    elif sync_type == "VISIT" and isinstance(row, AiPhoneVisitRecord):
        row.customer_name = payload["customerName"]
        row.customer_phone = payload["customerPhone"]
        row.checkin_status = payload["checkinStatus"]
        row.bind_status = payload["bindStatus"]
        row.started_at = payload["startedAt"]
        row.start_location = payload["startLocation"]
        row.ended_at = payload["endedAt"]
        row.end_location = payload["endLocation"]
        row.face_image_url = payload["faceImageUrl"]
        row.audio_items = payload["audioItems"]


def _extract_visit_audio_items(item: dict[str, Any]) -> list[dict] | None:
    """Extract visit audio attachment rows from common third-party fields."""
    value = _first_value(item, "audioItems", "audioList", "voiceList", "audios", "attachments")
    if value is None:
        visit_media = item.get("visitMedia")
        if isinstance(visit_media, dict):
            value = _first_value(visit_media, "audios", "audioItems", "audioList", "voiceList", "attachments")
    if isinstance(value, list):
        return [audio for audio in value if isinstance(audio, dict)]
    audio_url = _first_value(item, "audioUrl", "voiceUrl", "recordingUrl")
    return [{"url": audio_url}] if audio_url else None


def _text_value(value: Any) -> str | None:
    """Return a stripped text value while preserving numeric zero."""
    if value in (None, ""):
        return None
    text = str(value).strip()
    return text or None


def _ai_employee_map_by_external_id(db: Session, external_ids: list[str | None]) -> dict[str, AiPhoneEmployee]:
    """Return AI employees keyed by external id."""
    normalized_ids = sorted({str(item).strip() for item in external_ids if str(item or "").strip()})
    if not normalized_ids:
        return {}
    rows = (
        db.query(AiPhoneEmployee)
        .filter(AiPhoneEmployee.external_id.in_(normalized_ids), AiPhoneEmployee.is_deleted.is_(False))
        .all()
    )
    return {row.external_id: row for row in rows}


def _ai_employee_map_by_name(db: Session, names: list[str | None]) -> dict[str, AiPhoneEmployee | None]:
    """Return unique AI employees keyed by employee name."""
    normalized_names = sorted({str(item).strip() for item in names if str(item or "").strip()})
    if not normalized_names:
        return {}
    rows = (
        db.query(AiPhoneEmployee)
        .filter(AiPhoneEmployee.employee_name.in_(normalized_names), AiPhoneEmployee.is_deleted.is_(False))
        .all()
    )
    result: dict[str, AiPhoneEmployee | None] = {}
    for row in rows:
        if row.employee_name in result:
            result[row.employee_name] = None
        else:
            result[row.employee_name] = row
    return result


def _resolve_ai_employee(
    payload: dict[str, Any],
    employees_by_external_id: dict[str, AiPhoneEmployee],
    employees_by_name: dict[str, AiPhoneEmployee | None],
) -> AiPhoneEmployee | None:
    """Resolve the AI employee for one call payload."""
    employee_external_id = str(payload.get("employeeExternalId") or "").strip()
    if employee_external_id:
        return employees_by_external_id.get(employee_external_id)
    employee_name = str(payload.get("employeeName") or "").strip()
    if not employee_name:
        return None
    return employees_by_name.get(employee_name)


def _refresh_call_record_binding(db: Session, row: AiPhoneCallRecord, client: AiPhoneClient | None = None) -> dict[str, int]:
    """Refresh CRM matches for one call record and auto-create a lead if needed."""
    db.query(AiPhoneCallRecordMatch).filter(AiPhoneCallRecordMatch.call_record_id == row.id).delete()
    phone = row.peer_normalized_phone or _normalize_phone(row.peer_number)
    row.peer_normalized_phone = phone or None
    if not phone:
        row.bind_status = "UNMATCHED"
        row.bind_reason = "通话记录缺少客户电话"
        row.matched_customer_count = 0
        row.matched_lead_count = 0
        row.auto_created_lead_id = None
        return {"autoCreatedLeadCount": 0, "followRecordCount": 0, "detailSyncedCount": 0}

    customers = db.query(Customer).filter(Customer.phone == phone, Customer.is_deleted.is_(False)).all()
    leads = db.query(Lead).filter(Lead.phone == phone, Lead.is_deleted.is_(False)).all()
    row.matched_customer_count = len(customers)
    row.matched_lead_count = len(leads)
    for customer in customers:
        db.add(_build_call_match(row, "CUSTOMER", customer.id, customer.customer_name, customer.phone, customer.owner_id, len(customers) + len(leads) == 1))
    for lead in leads:
        db.add(_build_call_match(row, "LEAD", lead.id, lead.lead_name, lead.phone, lead.owner_id, len(customers) + len(leads) == 1))

    total_matches = len(customers) + len(leads)
    if total_matches > 1:
        row.bind_status = "MULTI_MATCH"
        row.bind_reason = "客户或线索存在多个手机号匹配项，待人工确认"
        row.auto_created_lead_id = None
        return {"autoCreatedLeadCount": 0, "followRecordCount": 0, "detailSyncedCount": 0}
    if customers:
        row.bind_status = "CUSTOMER_MATCHED"
        row.bind_reason = "手机号匹配本地客户"
        row.auto_created_lead_id = None
        follow_result = _create_call_follow_record(db, row, "customer", customers[0], client)
        return {"autoCreatedLeadCount": 0, **follow_result}
    if leads:
        row.bind_status = "LEAD_MATCHED"
        row.bind_reason = "手机号匹配本地线索"
        row.auto_created_lead_id = None
        follow_result = _create_call_follow_record(db, row, "lead", leads[0], client)
        return {"autoCreatedLeadCount": 0, **follow_result}
    if not row.local_user_id:
        row.bind_status = "EMPLOYEE_UNBOUND"
        row.bind_reason = "AI手机员工未绑定本地用户，无法自动创建线索"
        row.auto_created_lead_id = None
        return {"autoCreatedLeadCount": 0, "followRecordCount": 0, "detailSyncedCount": 0}

    lead = _create_lead_from_call(db, row, phone)
    row.bind_status = "AUTO_CREATED_LEAD"
    row.bind_reason = "手机号未匹配客户或线索，已自动创建线索"
    row.auto_created_lead_id = lead.id
    row.matched_lead_count = 1
    db.add(_build_call_match(row, "LEAD", lead.id, lead.lead_name, lead.phone, lead.owner_id, True))
    follow_result = _create_call_follow_record(db, row, "lead", lead, client)
    return {"autoCreatedLeadCount": 1, **follow_result}


def _build_call_match(
    row: AiPhoneCallRecord,
    target_type: str,
    target_id: int,
    target_name: str | None,
    target_phone: str | None,
    owner_id: int | None,
    is_selected: bool,
) -> AiPhoneCallRecordMatch:
    """Build one call record match row."""
    return AiPhoneCallRecordMatch(
        call_record_id=row.id,
        target_type=target_type,
        target_id=target_id,
        target_name=target_name,
        target_phone=target_phone,
        owner_id=owner_id,
        match_type="PHONE",
        is_selected=is_selected,
        raw_snapshot={
            "callRecordId": row.id,
            "externalId": row.external_id,
            "peerNumber": row.peer_number,
            "peerNormalizedPhone": row.peer_normalized_phone,
        },
    )


def _create_lead_from_call(db: Session, row: AiPhoneCallRecord, phone: str) -> Lead:
    """Create one C-end lead from an unmatched AI phone call."""
    lead_name = str(row.customer_name or "").strip() or phone
    now_text = _now().isoformat()
    lead = Lead(
        lead_name=lead_name[:128],
        phone=phone,
        source_code="ai_phone",
        channel="ai_phone_call",
        channel_detail="AI手机通话自动创建",
        stage="new_clue",
        owner_id=row.local_user_id,
        assign_status="assigned",
        in_public_pool=False,
        follow_status="pending",
        status="ACTIVE",
        created_by=row.local_user_id,
        updated_by=row.local_user_id,
        last_follow_time=None,
        next_follow_time=None,
        remark=f"AI手机通话自动创建，通话记录ID：{row.id}，第三方ID：{row.external_id}",
    )
    db.add(lead)
    db.flush()
    lead.assign_time = now_text
    return lead


def _create_call_follow_record(
    db: Session,
    row: AiPhoneCallRecord,
    biz_type: str,
    target: Lead | Customer,
    client: AiPhoneClient | None = None,
) -> dict[str, int]:
    """Create one idempotent follow record for a bound AI phone call."""
    marker = _call_follow_marker(row)
    existing = (
        db.query(FollowRecord)
        .filter(
            FollowRecord.biz_type == biz_type,
            FollowRecord.biz_id == target.id,
            FollowRecord.content.ilike(f"%{marker}%"),
        )
        .first()
    )
    if existing:
        return {"followRecordCount": 0, "detailSyncedCount": 0}

    detail = _get_or_sync_call_record_detail(db, row, client)
    content = _build_call_follow_content(row, detail)
    operator_id = row.local_user_id or getattr(target, "owner_id", None) or getattr(target, "created_by", None)
    if not operator_id:
        return {"followRecordCount": 0, "detailSyncedCount": 0}

    record = FollowRecord(
        biz_type=biz_type,
        biz_id=target.id,
        stage_code=getattr(target, "stage", None) if biz_type == "lead" else None,
        record_type="normal",
        follow_way="phone",
        content=content,
        attachments=[],
        created_by=operator_id,
    )
    now_text = _now().isoformat()
    target.last_follow_time = now_text
    target.updated_by = operator_id
    if isinstance(target, Lead):
        target.follow_count = (target.follow_count or 0) + 1
        target.follow_status = "in_progress"
    db.add(record)
    db.add(target)
    return {"followRecordCount": 1, "detailSyncedCount": 1 if detail and row.detail_synced else 0}


def _get_or_sync_call_record_detail(
    db: Session,
    row: AiPhoneCallRecord,
    client: AiPhoneClient | None = None,
) -> AiPhoneCallRecordDetail | None:
    """Return local call detail and best-effort fetch it from AI phone when missing."""
    detail = db.query(AiPhoneCallRecordDetail).filter(AiPhoneCallRecordDetail.call_record_id == row.id).first()
    if detail and (detail.ai_insight or detail.transcript_text or detail.transcript_segments):
        return detail
    if client is None:
        return detail
    try:
        return _sync_call_record_detail(db, row, client)
    except Exception as exc:
        row.insight_status = "FAILED"
        row.transcript_status = "FAILED"
        row.bind_reason = f"{row.bind_reason or '已绑定'}；同步通话详情失败：{exc}"
        return detail


def _sync_call_record_detail(
    db: Session,
    row: AiPhoneCallRecord,
    client: AiPhoneClient,
) -> AiPhoneCallRecordDetail:
    """Fetch and upsert one AI phone call detail."""
    response = client.get_call_record_detail(row.external_id)
    detail_payload = _extract_call_detail_payload(response)
    detail = db.query(AiPhoneCallRecordDetail).filter(AiPhoneCallRecordDetail.call_record_id == row.id).first()
    if detail is None:
        detail = AiPhoneCallRecordDetail(call_record_id=row.id, external_id=row.external_id)
        db.add(detail)
    transcript_segments = _extract_transcript_segments(detail_payload)
    transcript_text = _extract_transcript_text(detail_payload, transcript_segments)
    ai_insight = _extract_ai_insight(detail_payload)
    detail.external_id = row.external_id
    detail.transcript_segments = transcript_segments
    detail.transcript_text = transcript_text
    detail.ai_insight = ai_insight
    detail.ai_insight_json = _extract_ai_insight_json(detail_payload)
    detail.generated_at = _to_datetime(_first_value(detail_payload, "generatedAt", "generated_at", "analysisAt", "updatedAt", "updateTime", "createdAt", "createTime"))
    detail.raw_payload = response
    detail.last_synced_at = _now()
    row.detail_synced = True
    row.transcript_status = "SYNCED" if transcript_text or transcript_segments else "EMPTY"
    row.insight_status = "SYNCED" if ai_insight or detail.ai_insight_json else "EMPTY"
    return detail


def _extract_call_detail_payload(response: dict[str, Any]) -> dict[str, Any]:
    """Return the nested detail dictionary from a third-party detail response."""
    data = response.get("data")
    if isinstance(data, dict):
        for key in ("detail", "record", "item", "callRecord", "callRecordDetail"):
            value = data.get(key)
            if isinstance(value, dict):
                return value
        return data
    return {}


def _extract_transcript_segments(payload: dict[str, Any]) -> list[dict]:
    """Extract normalized transcript segments from a call detail payload."""
    value = _first_value(payload, "transcriptSegments", "sentenceList", "segments", "dialogue", "dialogues", "records")
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _extract_transcript_text(payload: dict[str, Any], segments: list[dict]) -> str | None:
    """Extract transcript plain text from detail fields or segment text."""
    direct = _first_value(payload, "transcriptText", "transcript", "asrText", "text", "content")
    if direct:
        return str(direct)
    lines = []
    for segment in segments:
        speaker = _first_value(segment, "speaker", "role", "userName", "name")
        text = _first_value(segment, "text", "content", "sentence", "speakText")
        if text:
            lines.append(f"{speaker}：{text}" if speaker else str(text))
    return "\n".join(lines) if lines else None


def _extract_ai_insight(payload: dict[str, Any]) -> str | None:
    """Extract AI analysis text from common third-party detail fields."""
    structured = _extract_ai_insight_json(payload)
    markdown = _ai_insight_markdown(structured)
    if markdown:
        return markdown
    value = _first_value(
        payload,
        "aiInsight",
        "aiAnalysis",
        "analysis",
        "summary",
        "callSummary",
        "llmMarkdownContent",
        "llmContent",
        "insight",
    )
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, (dict, list)):
        return _ai_insight_markdown(value)
    return str(value).strip() if value not in (None, "") else None


def _extract_ai_insight_json(payload: dict[str, Any]) -> dict | list | None:
    """Extract structured AI analysis payload when present."""
    value = _first_value(payload, "aiInsightJson", "aiAnalysisJson", "aiInsight", "analysisResult", "analysis", "insight")
    return value if isinstance(value, (dict, list)) else None


def _ai_insight_markdown(value: Any) -> str | None:
    """Build display markdown from the concrete AI analysis content only."""
    concrete = _extract_concrete_ai_content(value)
    if concrete in (None, "", [], {}):
        return None
    return _markdown_from_value(concrete).strip() or None


def _extract_concrete_ai_content(value: Any) -> Any:
    """Return only useful AI analysis fields, dropping task and timing metadata."""
    if isinstance(value, dict):
        if isinstance(value.get("llmContent"), (dict, list, str)):
            return _extract_concrete_ai_content(value["llmContent"])
        if isinstance(value.get("result"), dict):
            result = value["result"]
            if isinstance(result.get("llmContent"), (dict, list, str)):
                return _extract_concrete_ai_content(result["llmContent"])
            if isinstance(result.get("llmMarkdownContent"), str) and result["llmMarkdownContent"].strip():
                return result["llmMarkdownContent"].strip()
        if isinstance(value.get("aiInsight"), dict):
            return _extract_concrete_ai_content(value["aiInsight"])

        metadata_keys = {
            "task",
            "autoId",
            "enterpriseId",
            "userId",
            "callRecordId",
            "otherPhoneNumber",
            "llmMarkdownContent",
            "totalTokens",
            "startTime",
            "endTime",
            "createdAt",
            "updatedAt",
            "deletedAt",
        }
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            if key in metadata_keys:
                continue
            next_item = _extract_concrete_ai_content(item)
            if next_item not in (None, "", [], {}):
                cleaned[key] = next_item
        return cleaned
    if isinstance(value, list):
        return [
            item
            for item in (_extract_concrete_ai_content(item) for item in value)
            if item not in (None, "", [], {})
        ]
    return value


def _markdown_from_value(value: Any, level: int = 0) -> str:
    """Render nested analysis JSON as compact markdown."""
    if value in (None, ""):
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        lines = []
        for item in value:
            text = _markdown_from_value(item, level + 1).strip()
            if text:
                lines.append(f"- {text.replace(chr(10), chr(10) + '  ')}")
        return "\n".join(lines)
    if isinstance(value, dict):
        blocks = []
        for key, item in value.items():
            text = _markdown_from_value(item, level + 1).strip()
            if not text:
                continue
            if isinstance(item, (dict, list)):
                heading_level = min(level + 2, 4)
                blocks.append(f"{'#' * heading_level} {key}\n\n{text}")
            else:
                blocks.append(f"- {key}：{text}")
        return "\n\n".join(blocks)
    return str(value)


def _compact_json_text(value: dict | list) -> str:
    """Serialize a JSON-like value into readable compact text."""
    import json

    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _build_call_follow_content(row: AiPhoneCallRecord, detail: AiPhoneCallRecordDetail | None) -> str:
    """Build follow content from AI call detail analysis."""
    ai_content = _ai_insight_markdown(detail.ai_insight_json if detail else None)
    if not ai_content and detail and detail.ai_insight:
        parsed_insight = _try_parse_json(detail.ai_insight)
        ai_content = _ai_insight_markdown(parsed_insight)
        if not ai_content and isinstance(parsed_insight, str):
            ai_content = parsed_insight.strip() or None
    ai_content = ai_content or "通话详情暂未返回AI分析内容"
    parts = [
        "## AI手机通话分析",
        _call_follow_marker(row),
        ai_content,
    ]
    return "\n".join(parts)


def _try_parse_json(value: Any) -> Any:
    """Parse JSON text when possible, otherwise return the original value."""
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text or text[0] not in "[{":
        return value
    try:
        import json

        return json.loads(text)
    except Exception:
        return value


def _call_follow_marker(row: AiPhoneCallRecord) -> str:
    """Return the stable marker used to prevent duplicate follow records."""
    return f"AI手机通话第三方ID：{row.external_id}"


def _serialize_call_matches(db: Session, call_record_id: int) -> list[dict[str, Any]]:
    """Serialize all CRM matches for one call record."""
    rows = (
        db.query(AiPhoneCallRecordMatch)
        .filter(AiPhoneCallRecordMatch.call_record_id == call_record_id)
        .order_by(AiPhoneCallRecordMatch.is_selected.desc(), AiPhoneCallRecordMatch.id.asc())
        .all()
    )
    return [
        {
            "id": item.id,
            "targetType": item.target_type,
            "targetId": item.target_id,
            "targetName": item.target_name,
            "targetPhone": item.target_phone,
            "ownerId": item.owner_id,
            "matchType": item.match_type,
            "isSelected": item.is_selected,
        }
        for item in rows
    ]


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
        "peerNormalizedPhone": row.peer_normalized_phone,
        "callType": row.call_type,
        "durationSeconds": row.duration_seconds,
        "startedAt": _to_iso(row.started_at),
        "recordingUrl": row.recording_url,
        "detailSynced": row.detail_synced,
        "transcriptStatus": row.transcript_status,
        "insightStatus": row.insight_status,
        "bindStatus": row.bind_status,
        "bindStatusLabel": CALL_BIND_STATUS_LABELS.get(row.bind_status or "", row.bind_status),
        "bindReason": row.bind_reason,
        "matchedCustomerCount": row.matched_customer_count,
        "matchedLeadCount": row.matched_lead_count,
        "autoCreatedLeadId": row.auto_created_lead_id,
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
