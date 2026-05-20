from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Callable

from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.ai_phone import (
    AiPhoneCallRecord,
    AiPhoneCallRecordDetail,
    AiPhoneDepartment,
    AiPhoneSmsRecord,
    AiPhoneSyncJob,
    AiPhoneSyncRun,
    AiPhoneSyncRunLog,
    AiPhoneVisitRecord,
    AiPhoneWechatCallRecord,
)
from app.models.auth import UnifiedUser
from app.services.ai_phone import AiPhoneClient, _normalize_mobile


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


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _to_iso(value: datetime | None) -> str | None:
    """Serialize datetime into ISO string."""
    return value.isoformat() if value else None


def _parse_dt(value: str | None) -> datetime | None:
    """Parse common datetime text."""
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _ensure_datetime(value: Any) -> datetime | None:
    """Best effort to parse datetime-like values."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if value in (None, ""):
        return None
    try:
        return _parse_dt(str(value))
    except ValueError:
        return None


def _duration_to_seconds(value: Any) -> int:
    """Normalize upstream duration values to seconds."""
    try:
        duration = int(float(value or 0))
    except (TypeError, ValueError):
        return 0
    if duration > 10_000:
        return max(0, round(duration / 1000))
    return max(0, duration)


def _item_datetime(item: dict[str, Any], *keys: str) -> datetime | None:
    """Return the first datetime value found in item by key order."""
    for key in keys:
        parsed = _ensure_datetime(item.get(key))
        if parsed is not None:
            return parsed
    return None


def _in_window(value: datetime | None, window_start: datetime, window_end: datetime) -> bool:
    """Return whether a datetime belongs to the current sync window."""
    return value is not None and window_start <= value <= window_end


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


def _normalize_handler_key(value: Any | None) -> str:
    """Normalize handler key for storage and execution."""
    handler_key = str(value or "").strip()
    return handler_key or DEFAULT_SYNC_HANDLER_KEY


def _append_run_log(
    db: Session,
    run_id: int,
    *,
    stage: str,
    level: str,
    message: str,
    detail: dict[str, Any] | list[Any] | str | None = None,
    ) -> None:
    """Persist one AI message sync run log entry."""
    db.add(
        AiPhoneSyncRunLog(
            run_id=run_id,
            stage=stage,
            level=level,
            message=message[:255],
            detail=detail,
        )
    )


def _extract_page_items(response: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract page items from a paginated upstream response."""
    data = response.get("data")
    if not isinstance(data, dict):
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        return []
    for key in ("list", "items", "records"):
        items = data.get(key)
        if isinstance(items, list):
            return [item for item in items if isinstance(item, dict)]
    return []


def _extract_page_total(response: dict[str, Any], fallback: int) -> int:
    """Extract total count from a paginated upstream response."""
    data = response.get("data")
    if not isinstance(data, dict):
        return fallback
    for key in ("total", "totalCount", "count"):
        try:
            if data.get(key) is not None:
                return int(data[key])
        except (TypeError, ValueError):
            continue
    page = data.get("page") or data.get("pagination")
    if isinstance(page, dict):
        for key in ("total", "totalCount", "count"):
            try:
                if page.get(key) is not None:
                    return int(page[key])
            except (TypeError, ValueError):
                continue
    return fallback


def _sync_page_count(job: AiPhoneSyncJob) -> int:
    """Return the upstream page size for one sync job."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    try:
        value = int(settings.get("pageSize") or settings.get("page_size") or 100)
    except (TypeError, ValueError):
        value = 100
    return max(1, min(value, 200))


def _sync_max_pages(job: AiPhoneSyncJob) -> int:
    """Return the upstream max page count for one sync job."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    try:
        value = int(settings.get("maxPages") or settings.get("max_pages") or 200)
    except (TypeError, ValueError):
        value = 200
    return max(1, min(value, 200))


def _sync_full_enabled(job: AiPhoneSyncJob) -> bool:
    """Return whether a sync job should ignore the local time window."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    return bool(settings.get("fullSync") or settings.get("full_sync"))


def _sync_detail_limit(job: AiPhoneSyncJob) -> int:
    """Return max local call details to backfill per sync run."""
    settings = job.settings if isinstance(job.settings, dict) else {}
    try:
        value = int(
            settings.get("detailLimit")
            or settings.get("detail_limit")
            or (_sync_page_count(job) * _sync_max_pages(job) if _sync_full_enabled(job) else _sync_page_count(job))
        )
    except (TypeError, ValueError):
        value = _sync_page_count(job)
    return max(1, min(value, 5000))


def _fetch_upstream_pages(
    client: AiPhoneClient,
    path: str,
    payload_factory: Callable[[int, int], dict[str, Any]],
    *,
    page_size: int = 100,
    max_pages: int = 200,
) -> list[dict[str, Any]]:
    """Fetch all pages from one upstream paginated API."""
    items: list[dict[str, Any]] = []
    page = 1
    while page <= max_pages:
        response = client._post_with_auth_refresh(path, payload_factory(page, page_size))
        page_items = _extract_page_items(response)
        items.extend(page_items)
        total = _extract_page_total(response, len(items))
        if len(items) >= total or not page_items:
            break
        page += 1
    return items


def _fetch_windowed_upstream_pages(
    client: AiPhoneClient,
    path: str,
    payload_factory: Callable[[int, int], dict[str, Any]],
    item_datetime: Callable[[dict[str, Any]], datetime | None],
    window_start: datetime,
    window_end: datetime,
    *,
    page_size: int = 100,
    max_pages: int = 200,
) -> list[dict[str, Any]]:
    """Fetch upstream pages and keep rows within the local time window."""
    items: list[dict[str, Any]] = []
    page = 1
    while page <= max_pages:
        response = client._post_with_auth_refresh(path, payload_factory(page, page_size))
        page_items = _extract_page_items(response)
        if not page_items:
            break
        page_times = [item_datetime(item) for item in page_items]
        for item, item_time in zip(page_items, page_times):
            if _in_window(item_time, window_start, window_end):
                items.append(item)
        known_times = [value for value in page_times if value is not None]
        if known_times and max(known_times) < window_start:
            break
        total = _extract_page_total(response, len(items))
        if page * page_size >= total:
            break
        page += 1
    return items


def _count_by_window(
    db: Session,
    model: Any,
    datetime_attr: Any,
    window_start: datetime,
    window_end: datetime,
) -> int:
    """Count local rows of one model inside a datetime window."""
    return int(
        db.query(func.count(model.id))
        .filter(datetime_attr >= window_start, datetime_attr <= window_end)
        .scalar()
        or 0
    )


def _count_call_details_by_window(db: Session, window_start: datetime, window_end: datetime) -> dict[str, int]:
    """Count local call detail completeness inside a datetime window."""
    row = (
        db.query(
            func.count(AiPhoneCallRecord.id),
            func.count(AiPhoneCallRecordDetail.id),
            func.coalesce(func.sum(case((AiPhoneCallRecord.detail_synced.is_(True), 1), else_=0)), 0),
        )
        .outerjoin(AiPhoneCallRecordDetail, AiPhoneCallRecordDetail.call_record_id == AiPhoneCallRecord.id)
        .filter(AiPhoneCallRecord.started_at >= window_start, AiPhoneCallRecord.started_at <= window_end)
        .one()
    )
    total = int(row[0] or 0)
    detail_rows = int(row[1] or 0)
    detail_synced = int(row[2] or 0)
    return {
        "total": total,
        "detailRows": detail_rows,
        "detailSynced": detail_synced,
        "missingDetail": max(0, total - detail_rows),
    }


def _format_verify_window(window_start: datetime, window_end: datetime) -> str:
    """Format verify window for run log display."""
    start_text = window_start.astimezone().strftime("%Y-%m-%d %H:%M:%S")
    end_text = window_end.astimezone().strftime("%Y-%m-%d %H:%M:%S")
    return f"{start_text} 到 {end_text}"


def _format_verify_module_message(label: str, stats: dict[str, Any]) -> str:
    """Format one module integrity log message."""
    remote_count = int(stats.get("remoteCount") or 0)
    local_count = int(stats.get("localCount") or 0)
    if label == "通话":
        local = stats.get("local") if isinstance(stats.get("local"), dict) else {}
        detail = stats.get("detail") if isinstance(stats.get("detail"), dict) else {}
        total = int(local.get("total") or local_count or 0)
        detail_synced = int(local.get("detailSynced") or 0)
        missing_detail = int(local.get("missingDetail") or 0)
        detail_synced_now = int(detail.get("synced") or 0)
        return f"{label}：外部 {remote_count}，本地 {total}，详情 {detail_synced}/{total}，缺失 {missing_detail}，本次补齐 {detail_synced_now}"
    return f"{label}：外部 {remote_count}，本地 {local_count}，新增 {int(stats.get('created') or 0)}，更新 {int(stats.get('updated') or 0)}，失败 {int(stats.get('failed') or 0)}"


def _flatten_departments(nodes: Any) -> list[dict[str, Any]]:
    """Flatten upstream department tree nodes."""
    result: list[dict[str, Any]] = []
    if not isinstance(nodes, list):
        return result
    for node in nodes:
        if not isinstance(node, dict):
            continue
        result.append(node)
        result.extend(_flatten_departments(node.get("children")))
    return result


def _serialize_sync_run(row: AiPhoneSyncRun) -> dict[str, Any]:
    """Serialize one AI message sync run."""
    return {
        "id": row.id,
        "jobId": row.job_id,
        "syncType": row.sync_type,
        "windowStart": _to_iso(row.window_start),
        "windowEnd": _to_iso(row.window_end),
        "startedAt": _to_iso(row.started_at),
        "finishedAt": _to_iso(row.finished_at),
        "status": row.status,
        "fetchedCount": row.fetched_count,
        "createdCount": row.created_count,
        "updatedCount": row.updated_count,
        "failedCount": row.failed_count,
        "errorMessage": row.error_message,
        "requestPayload": row.request_payload or {},
        "responseSummary": row.response_summary or {},
    }


def _serialize_sync_run_log(row: AiPhoneSyncRunLog) -> dict[str, Any]:
    """Serialize one AI message sync run log entry."""
    return {
        "id": row.id,
        "runId": row.run_id,
        "stage": row.stage,
        "level": row.level,
        "message": row.message,
        "detail": row.detail,
        "createdAt": _to_iso(row.created_at),
    }


def _upsert_department(db: Session, item: dict[str, Any]) -> tuple[bool, bool]:
    """Upsert one department row."""
    external_id = str(item.get("autoId") or item.get("id") or item.get("deptId") or item.get("departmentId") or "").strip()
    if not external_id:
        return False, False
    row = db.query(AiPhoneDepartment).filter(AiPhoneDepartment.external_id == external_id).first()
    created = row is None
    if row is None:
        row = AiPhoneDepartment(external_id=external_id)
    row.parent_external_id = str(item.get("parentDepartmentId") or item.get("parentId") or item.get("parent_id") or "").strip() or None
    row.department_name = str(item.get("departmentName") or item.get("name") or item.get("label") or external_id)
    row.department_path = str(item.get("path") or item.get("departmentPath") or item.get("departmentDesc") or "").strip() or None
    row.sort = int(item.get("sort") or item.get("order") or 0)
    row.status = "ACTIVE" if item.get("status") in (None, 1, "1", "ACTIVE") else str(item.get("status"))
    row.raw_payload = item
    row.last_synced_at = _now()
    db.add(row)
    db.flush()
    return True, created


def _upsert_call_record(db: Session, item: dict[str, Any]) -> tuple[AiPhoneCallRecord | None, bool]:
    """Upsert one call record row."""
    external_id = str(
        item.get("autoId")
        or item.get("id")
        or item.get("callId")
        or item.get("recordId")
        or item.get("callRecordId")
        or ""
    ).strip()
    if not external_id:
        return None, False
    row = db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.external_id == external_id).first()
    created = row is None
    if row is None:
        row = AiPhoneCallRecord(external_id=external_id)
    row.employee_external_id = str(item.get("userId") or item.get("employeeId") or item.get("employee_id") or "").strip() or None
    row.employee_name = str(item.get("employeeName") or item.get("employee_name") or "").strip() or None
    row.department_external_id = str(item.get("departmentId") or item.get("department_id") or "").strip() or None
    row.department_name = str(item.get("departmentName") or item.get("department_name") or "").strip() or None
    row.local_user_id = item.get("localUserId") or None
    row.customer_name = str(item.get("customerName") or item.get("customer_name") or "").strip() or None
    row.self_number = str(item.get("myPhoneNumber") or item.get("selfNumber") or item.get("myNumber") or item.get("callerNumber") or "").strip() or None
    row.peer_number = str(item.get("otherPhoneNumber") or item.get("peerNumber") or item.get("otherNumber") or item.get("calleeNumber") or "").strip() or None
    row.call_type = str(item.get("callType") or item.get("direction") or item.get("type") or "").strip() or None
    row.duration_seconds = _duration_to_seconds(item.get("durationSeconds") or item.get("duration"))
    row.started_at = _item_datetime(item, "startAt", "startTime", "callTime", "startedAt")
    row.recording_url = str(item.get("voiceUrl") or item.get("mp3VoiceUrl") or item.get("recordingUrl") or item.get("recordUrl") or "").strip() or None
    if "detailSynced" in item:
        row.detail_synced = bool(item.get("detailSynced") or False)
    if "transcriptStatus" in item:
        row.transcript_status = str(item.get("transcriptStatus") or "").strip() or None
    if "insightStatus" in item:
        row.insight_status = str(item.get("insightStatus") or "").strip() or None
    row.raw_payload = item
    row.last_synced_at = _now()
    db.add(row)
    db.flush()
    return row, created


def _upsert_sms_record(db: Session, item: dict[str, Any]) -> tuple[bool, bool]:
    """Upsert one SMS row."""
    external_id = str(item.get("autoId") or item.get("id") or item.get("smsId") or item.get("recordId") or "").strip()
    if not external_id:
        return False, False
    row = db.query(AiPhoneSmsRecord).filter(AiPhoneSmsRecord.external_id == external_id).first()
    created = row is None
    if row is None:
        row = AiPhoneSmsRecord(external_id=external_id)
    row.employee_external_id = str(item.get("userId") or item.get("employeeId") or "").strip() or None
    row.employee_name = str(item.get("employeeName") or "").strip() or None
    row.department_external_id = str(item.get("departmentId") or "").strip() or None
    row.department_name = str(item.get("departmentName") or "").strip() or None
    row.local_user_id = item.get("localUserId") or None
    row.sender_number = str(item.get("sendPhoneNumber") or item.get("senderNumber") or item.get("from") or "").strip() or None
    row.receiver_number = str(item.get("recievePhoneNumber") or item.get("receivePhoneNumber") or item.get("receiverNumber") or item.get("to") or "").strip() or None
    row.content = str(item.get("body") or item.get("content") or item.get("smsContent") or "").strip() or None
    row.direction = str(item.get("direction") or item.get("sendType") or "").strip() or None
    row.sent_at = _item_datetime(item, "smsAt", "sentAt", "createTime", "createdAt")
    row.raw_payload = item
    row.last_synced_at = _now()
    db.add(row)
    db.flush()
    return True, created


def _upsert_wechat_call_record(db: Session, item: dict[str, Any]) -> tuple[bool, bool]:
    """Upsert one WeChat voice record row."""
    external_id = str(item.get("autoId") or item.get("id") or item.get("wxCallId") or item.get("recordId") or "").strip()
    if not external_id:
        return False, False
    row = db.query(AiPhoneWechatCallRecord).filter(AiPhoneWechatCallRecord.external_id == external_id).first()
    created = row is None
    if row is None:
        row = AiPhoneWechatCallRecord(external_id=external_id)
    row.employee_external_id = str(item.get("userId") or item.get("employeeId") or "").strip() or None
    row.employee_name = str(item.get("employeeName") or "").strip() or None
    row.department_external_id = str(item.get("departmentId") or "").strip() or None
    row.department_name = str(item.get("departmentName") or "").strip() or None
    row.local_user_id = item.get("localUserId") or None
    row.wechat_nickname = str(item.get("wechatNickname") or item.get("nickname") or "").strip() or None
    row.wechat_account = str(item.get("wechatAccount") or item.get("wechatId") or "").strip() or None
    row.duration_seconds = _duration_to_seconds(item.get("durationSeconds") or item.get("duration"))
    row.started_at = _item_datetime(item, "startAt", "startTime", "callTime", "startedAt")
    row.recording_url = str(item.get("voiceUrl") or item.get("recordingUrl") or item.get("recordUrl") or "").strip() or None
    row.raw_payload = item
    row.last_synced_at = _now()
    db.add(row)
    db.flush()
    return True, created


def _upsert_visit_record(db: Session, item: dict[str, Any]) -> tuple[AiPhoneVisitRecord | None, bool]:
    """Upsert one visit row."""
    external_id = str(item.get("autoId") or item.get("id") or item.get("visitId") or item.get("recordId") or "").strip()
    if not external_id:
        return None, False
    row = db.query(AiPhoneVisitRecord).filter(AiPhoneVisitRecord.external_id == external_id).first()
    created = row is None
    if row is None:
        row = AiPhoneVisitRecord(external_id=external_id)
    row.employee_external_id = str(item.get("userId") or item.get("employeeId") or "").strip() or None
    row.employee_name = str(item.get("employeeName") or "").strip() or None
    row.department_external_id = str(item.get("departmentId") or "").strip() or None
    row.department_name = str(item.get("departmentName") or "").strip() or None
    row.local_user_id = item.get("localUserId") or None
    row.customer_name = str(item.get("customerName") or "").strip() or None
    row.customer_phone = str(item.get("customerMobile") or item.get("customerPhone") or item.get("phone") or "").strip() or None
    row.checkin_status = str(item.get("statusText") or item.get("checkinStatus") or item.get("status") or "").strip() or None
    row.bind_status = str(item.get("bindStatusText") or item.get("bindStatus") or "").strip() or None
    row.started_at = _item_datetime(item, "startVisitTime", "startTime", "startedAt")
    row.start_location = str(item.get("startVisitLocation") or item.get("startLocation") or item.get("startAddress") or "").strip() or None
    row.ended_at = _item_datetime(item, "endVisitTime", "endTime", "endedAt")
    row.end_location = str(item.get("endVisitLocation") or item.get("endLocation") or item.get("endAddress") or "").strip() or None
    row.face_image_url = str(item.get("facePhoto") or item.get("faceImageUrl") or item.get("imageUrl") or "").strip() or None
    media = item.get("visitMedia")
    row.audio_items = media.get("audios") if isinstance(media, dict) and isinstance(media.get("audios"), list) else None
    row.raw_payload = item
    row.last_synced_at = _now()
    db.add(row)
    db.flush()
    return row, created


def list_ai_phone_departments(db: Session) -> list[dict[str, Any]]:
    """Return cached AI phone departments as a tree-friendly flat list."""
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
    """List local AI phone call records with pagination."""
    query = db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.id.is_not(None))
    if department_external_id:
        query = query.filter(AiPhoneCallRecord.department_external_id == department_external_id)
    if employee_name:
        pattern = f"%{employee_name}%"
        query = query.filter(AiPhoneCallRecord.employee_name.ilike(pattern))
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(
            or_(
                AiPhoneCallRecord.employee_name.ilike(pattern),
                AiPhoneCallRecord.customer_name.ilike(pattern),
                AiPhoneCallRecord.self_number.ilike(pattern),
                AiPhoneCallRecord.peer_number.ilike(pattern),
            )
        )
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
        "stats": {
            "totalCount": total,
            "totalDurationSeconds": total_duration,
            "averageDurationSeconds": round(total_duration / total) if total else 0,
        },
    }


def get_call_record_detail(db: Session, call_record_id: int) -> dict[str, Any]:
    """Return one call record detail from local storage only."""
    row = db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.id == call_record_id).first()
    if row is None:
        raise AppError("AI-PHONE-CALL-404", "通话记录不存在", 404)
    detail = db.query(AiPhoneCallRecordDetail).filter(AiPhoneCallRecordDetail.call_record_id == row.id).first()
    payload = serialize_call_record(row)
    payload["detail"] = serialize_call_record_detail(detail) if detail else None
    return payload


def _fetch_and_store_call_record_detail(db: Session, client: AiPhoneClient, row: AiPhoneCallRecord) -> AiPhoneCallRecordDetail:
    """Fetch one call detail from upstream and persist it without committing."""
    response = client._post_with_auth_refresh("/user/getCallRecordDetailForAdmin", {"callRecordAutoId": row.external_id})
    data = response.get("data") if isinstance(response, dict) else None
    detail = db.query(AiPhoneCallRecordDetail).filter(AiPhoneCallRecordDetail.call_record_id == row.id).first()
    if detail is None:
        detail = AiPhoneCallRecordDetail(call_record_id=row.id, external_id=row.external_id)
    segments = _extract_segments(data)
    detail.transcript_segments = segments
    detail.transcript_text = _extract_text(data) or "\n".join(
        str(segment.get("speakText") or "").strip()
        for segment in segments
        if str(segment.get("speakText") or "").strip()
    ) or None
    detail.ai_insight = _extract_insight_text(data)
    detail.ai_insight_json = data
    detail.generated_at = _ensure_datetime(data.get("generatedAt") if isinstance(data, dict) else None)
    detail.raw_payload = data if isinstance(data, dict) else response
    detail.last_synced_at = _now()
    row.detail_synced = True
    row.transcript_status = "SUCCESS" if detail.transcript_text or segments else "EMPTY"
    row.insight_status = "SUCCESS" if detail.ai_insight else "EMPTY"
    row.last_synced_at = _now()
    db.add(row)
    db.add(detail)
    db.flush()
    return detail


def sync_call_record_detail(db: Session, call_record_id: int) -> AiPhoneCallRecordDetail:
    """Fetch call record detail from upstream and persist it."""
    row = db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.id == call_record_id).first()
    if row is None:
        raise AppError("AI-PHONE-CALL-404", "通话记录不存在", 404)
    client = AiPhoneClient()
    detail = _fetch_and_store_call_record_detail(db, client, row)
    db.commit()
    db.refresh(detail)
    set_audit_target("ai_phone_call_record", row.id, row.external_id)
    set_audit_content(f"同步手机通话详情：{row.employee_name or '-'} {row.peer_number or '-'}")
    set_audit_diff(
        {
            "callRecordId": row.id,
            "externalId": row.external_id,
            "transcriptSegments": len(detail.transcript_segments or []),
            "hasTranscript": bool(detail.transcript_text),
            "hasAiInsight": bool(detail.ai_insight),
        }
    )
    return detail


def _sync_pending_call_details(
    db: Session,
    client: AiPhoneClient,
    run_id: int,
    *,
    window_start: datetime,
    window_end: datetime,
    limit: int,
) -> dict[str, int]:
    """Backfill missing local call details inside the sync window."""
    rows = (
        db.query(AiPhoneCallRecord)
        .outerjoin(AiPhoneCallRecordDetail, AiPhoneCallRecordDetail.call_record_id == AiPhoneCallRecord.id)
        .filter(
            AiPhoneCallRecord.started_at >= window_start,
            AiPhoneCallRecord.started_at <= window_end,
            or_(AiPhoneCallRecord.detail_synced.is_(False), AiPhoneCallRecordDetail.id.is_(None)),
        )
        .order_by(AiPhoneCallRecord.started_at.desc().nullslast(), AiPhoneCallRecord.id.desc())
        .limit(limit)
        .all()
    )
    stats = {"scanned": len(rows), "synced": 0, "failed": 0}
    for row in rows:
        try:
            _fetch_and_store_call_record_detail(db, client, row)
            stats["synced"] += 1
        except Exception as exc:
            stats["failed"] += 1
            row.detail_synced = False
            row.transcript_status = "FAILED"
            row.insight_status = "FAILED"
            db.add(row)
            _append_run_log(
                db,
                run_id,
                stage="CALL_DETAIL",
                level="ERROR",
                message="通话详情同步失败",
                detail={"callRecordId": row.id, "externalId": row.external_id, "error": str(exc)},
            )
    return stats


def _sync_window_call_records(
    db: Session,
    client: AiPhoneClient,
    run_id: int,
    *,
    window_start: datetime,
    window_end: datetime,
    page_size: int,
    max_pages: int,
    detail_limit: int,
) -> dict[str, Any]:
    """Synchronize and verify call records in one window."""
    items = _fetch_windowed_upstream_pages(
        client,
        "/user/getCallRecordList",
        lambda page, page_size_value: {
            "pageNo": page,
            "pageSize": page_size_value,
        },
        lambda item: _item_datetime(item, "startAt", "createdAt"),
        window_start,
        window_end,
        page_size=page_size,
        max_pages=max_pages,
    )
    stats = {"remoteCount": len(items), "created": 0, "updated": 0, "failed": 0}
    for item in items:
        row, created = _upsert_call_record(db, item)
        if row:
            stats["created" if created else "updated"] += 1
    detail_stats = _sync_pending_call_details(
        db,
        client,
        run_id,
        window_start=window_start,
        window_end=window_end,
        limit=detail_limit,
    )
    stats["failed"] += detail_stats["failed"]
    stats["detail"] = detail_stats
    stats["local"] = _count_call_details_by_window(db, window_start, window_end)
    return stats


def _sync_window_sms_records(
    db: Session,
    client: AiPhoneClient,
    *,
    window_start: datetime,
    window_end: datetime,
    page_size: int,
    max_pages: int,
) -> dict[str, Any]:
    """Synchronize and verify SMS records in one window."""
    items = _fetch_windowed_upstream_pages(
        client,
        "/user/getSmsList",
        lambda page, page_size_value: {
            "pageNo": page,
            "pageSize": page_size_value,
        },
        lambda item: _item_datetime(item, "smsAt", "createdAt"),
        window_start,
        window_end,
        page_size=page_size,
        max_pages=max_pages,
    )
    stats = {"remoteCount": len(items), "created": 0, "updated": 0, "failed": 0}
    for item in items:
        ok, created = _upsert_sms_record(db, item)
        if ok:
            stats["created" if created else "updated"] += 1
    stats["localCount"] = _count_by_window(db, AiPhoneSmsRecord, AiPhoneSmsRecord.sent_at, window_start, window_end)
    return stats


def _sync_window_wechat_call_records(
    db: Session,
    client: AiPhoneClient,
    *,
    window_start: datetime,
    window_end: datetime,
    page_size: int,
    max_pages: int,
) -> dict[str, Any]:
    """Synchronize and verify WeChat call records in one window."""
    items = _fetch_windowed_upstream_pages(
        client,
        "/wechat/getWxCallList",
        lambda page, page_size_value: {
            "pageNo": page,
            "pageSize": page_size_value,
        },
        lambda item: _item_datetime(item, "startAt", "createdAt"),
        window_start,
        window_end,
        page_size=page_size,
        max_pages=max_pages,
    )
    stats = {"remoteCount": len(items), "created": 0, "updated": 0, "failed": 0}
    for item in items:
        ok, created = _upsert_wechat_call_record(db, item)
        if ok:
            stats["created" if created else "updated"] += 1
    stats["localCount"] = _count_by_window(db, AiPhoneWechatCallRecord, AiPhoneWechatCallRecord.started_at, window_start, window_end)
    return stats


def _sync_window_visit_records(
    db: Session,
    client: AiPhoneClient,
    *,
    window_start: datetime,
    window_end: datetime,
    page_size: int,
    max_pages: int,
) -> dict[str, Any]:
    """Synchronize and verify visit records in one window."""
    items = _fetch_windowed_upstream_pages(
        client,
        "/user/getVisitRecordList",
        lambda page, page_size_value: {
            "pageNo": page,
            "pageSize": page_size_value,
        },
        lambda item: _item_datetime(item, "startVisitTime", "createdAt"),
        window_start,
        window_end,
        page_size=page_size,
        max_pages=max_pages,
    )
    stats = {"remoteCount": len(items), "created": 0, "updated": 0, "failed": 0}
    for item in items:
        row, created = _upsert_visit_record(db, item)
        if row:
            stats["created" if created else "updated"] += 1
    stats["localCount"] = _count_by_window(db, AiPhoneVisitRecord, AiPhoneVisitRecord.started_at, window_start, window_end)
    return stats


def _run_integrity_verify_sync(
    db: Session,
    client: AiPhoneClient,
    run_id: int,
    *,
    window_start: datetime,
    window_end: datetime,
    page_size: int,
    max_pages: int,
    detail_limit: int,
) -> dict[str, Any]:
    """Run two-day integrity verification and compensation sync."""
    summary: dict[str, Any] = {}
    call_stats = _sync_window_call_records(
        db,
        client,
        run_id,
        window_start=window_start,
        window_end=window_end,
        page_size=page_size,
        max_pages=max_pages,
        detail_limit=detail_limit,
    )
    summary["CALL"] = call_stats
    _append_run_log(db, run_id, stage="VERIFY_CALL", level="INFO", message=_format_verify_module_message("通话", call_stats), detail=call_stats)

    sms_stats = _sync_window_sms_records(db, client, window_start=window_start, window_end=window_end, page_size=page_size, max_pages=max_pages)
    summary["SMS"] = sms_stats
    _append_run_log(db, run_id, stage="VERIFY_SMS", level="INFO", message=_format_verify_module_message("短信", sms_stats), detail=sms_stats)

    wechat_stats = _sync_window_wechat_call_records(db, client, window_start=window_start, window_end=window_end, page_size=page_size, max_pages=max_pages)
    summary["WECHAT_CALL"] = wechat_stats
    _append_run_log(db, run_id, stage="VERIFY_WECHAT_CALL", level="INFO", message=_format_verify_module_message("微信语音", wechat_stats), detail=wechat_stats)

    visit_stats = _sync_window_visit_records(db, client, window_start=window_start, window_end=window_end, page_size=page_size, max_pages=max_pages)
    summary["VISIT"] = visit_stats
    _append_run_log(db, run_id, stage="VERIFY_VISIT", level="INFO", message=_format_verify_module_message("面谈拜访", visit_stats), detail=visit_stats)

    summary["failed"] = sum(int(summary[key].get("failed") or 0) for key in ("CALL", "SMS", "WECHAT_CALL", "VISIT"))
    return summary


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
    """List local SMS records with pagination."""
    query = db.query(AiPhoneSmsRecord).filter(AiPhoneSmsRecord.id.is_not(None))
    if department_external_id:
        query = query.filter(AiPhoneSmsRecord.department_external_id == department_external_id)
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(AiPhoneSmsRecord.sender_number.ilike(pattern), AiPhoneSmsRecord.receiver_number.ilike(pattern), AiPhoneSmsRecord.content.ilike(pattern)))
    if start_time:
        query = query.filter(AiPhoneSmsRecord.sent_at >= _parse_dt(start_time))
    if end_time:
        query = query.filter(AiPhoneSmsRecord.sent_at <= _parse_dt(end_time))
    total = query.count()
    receive_count = int(query.with_entities(func.coalesce(func.sum(case((_sms_receive_condition(), 1), else_=0)), 0)).scalar() or 0)
    send_count = int(query.with_entities(func.coalesce(func.sum(case((_sms_send_condition(), 1), else_=0)), 0)).scalar() or 0)
    rows = query.order_by(AiPhoneSmsRecord.sent_at.desc().nullslast(), AiPhoneSmsRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [serialize_sms_record(row) for row in rows],
        "page": page,
        "pageSize": page_size,
        "total": total,
        "stats": {
            "totalCount": total,
            "receiveCount": receive_count,
            "sendCount": send_count,
            "unknownCount": max(0, total - receive_count - send_count),
        },
    }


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
    """List local WeChat call records with pagination."""
    query = db.query(AiPhoneWechatCallRecord).filter(AiPhoneWechatCallRecord.id.is_not(None))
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
    return {
        "items": [serialize_wechat_call_record(row) for row in rows],
        "page": page,
        "pageSize": page_size,
        "total": total,
        "stats": {
            "totalCount": total,
            "totalDurationSeconds": total_duration,
            "averageDurationSeconds": round(total_duration / total) if total else 0,
        },
    }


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
    """List local visit records with pagination."""
    query = db.query(AiPhoneVisitRecord).filter(AiPhoneVisitRecord.id.is_not(None))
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
    return {
        "items": [serialize_visit_record(row) for row in rows],
        "page": page,
        "pageSize": page_size,
        "total": total,
        "stats": {
            "totalCount": total,
            "boundCount": bound_count,
            "unboundCount": unbound_count,
            "deletedCount": deleted_count,
        },
    }


def get_visit_record_detail(db: Session, visit_record_id: int) -> dict[str, Any]:
    """Return one local visit record detail."""
    row = db.query(AiPhoneVisitRecord).filter(AiPhoneVisitRecord.id == visit_record_id).first()
    if row is None:
        raise AppError("AI-PHONE-VISIT-404", "面谈拜访记录不存在", 404)
    return serialize_visit_record(row)


def list_sync_jobs(db: Session) -> list[dict[str, Any]]:
    """Return configured AI phone sync jobs."""
    rows = db.query(AiPhoneSyncJob).order_by(AiPhoneSyncJob.id.desc()).all()
    return [serialize_sync_job(row) for row in rows]


def get_sync_job(db: Session, job_id: int) -> dict[str, Any]:
    """Return one configured sync job."""
    row = db.query(AiPhoneSyncJob).filter(AiPhoneSyncJob.id == job_id).first()
    if row is None:
        raise AppError("AI-PHONE-SYNC-JOB-404", "同步任务不存在", 404)
    return serialize_sync_job(row)


def list_sync_runs(db: Session, job_id: int, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    """List sync run history for one job."""
    query = db.query(AiPhoneSyncRun).filter(AiPhoneSyncRun.job_id == job_id)
    total = query.count()
    rows = (
        query.order_by(AiPhoneSyncRun.started_at.desc(), AiPhoneSyncRun.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {"items": [_serialize_sync_run(row) for row in rows], "page": page, "pageSize": page_size, "total": total}


def list_sync_run_logs(db: Session, run_id: int) -> list[dict[str, Any]]:
    """List sync run logs."""
    rows = (
        db.query(AiPhoneSyncRunLog)
        .filter(AiPhoneSyncRunLog.run_id == run_id)
        .order_by(AiPhoneSyncRunLog.id.asc())
        .all()
    )
    return [_serialize_sync_run_log(row) for row in rows]


def create_sync_job(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Create one AI phone sync job."""
    job = AiPhoneSyncJob(
        job_code=str(payload["jobCode"]).strip(),
        job_name=str(payload["jobName"]).strip(),
        sync_type=str(payload["syncType"]).strip().upper(),
        handler_key=_normalize_handler_key(payload.get("handlerKey")),
        interval_minutes=int(payload.get("intervalMinutes") or 30),
        lookback_minutes=int(payload.get("lookbackMinutes") or 35),
        enabled=bool(payload.get("enabled", True)),
        next_run_at=_ensure_datetime(payload.get("nextRunAt")) or (_now() + timedelta(minutes=1)),
        settings=payload.get("settings") if isinstance(payload.get("settings"), dict) else {},
        status="ACTIVE",
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    set_audit_target("ai_phone_sync_job", job.id, job.job_name)
    set_audit_content(f"新增AI消息同步任务：{job.job_name}")
    set_audit_diff({"after": serialize_sync_job(job)})
    return serialize_sync_job(job)


def update_sync_job(db: Session, job_id: int, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Update one AI phone sync job."""
    job = db.query(AiPhoneSyncJob).filter(AiPhoneSyncJob.id == job_id).first()
    if job is None:
        raise AppError("AI-PHONE-SYNC-JOB-404", "同步任务不存在", 404)
    before = serialize_sync_job(job)
    job.job_name = str(payload.get("jobName") or job.job_name).strip()
    job.sync_type = str(payload.get("syncType") or job.sync_type).strip().upper()
    job.handler_key = _normalize_handler_key(payload.get("handlerKey") or job.handler_key)
    job.interval_minutes = int(payload.get("intervalMinutes") or job.interval_minutes)
    job.lookback_minutes = int(payload.get("lookbackMinutes") or job.lookback_minutes)
    job.enabled = bool(payload.get("enabled", job.enabled))
    job.next_run_at = _ensure_datetime(payload.get("nextRunAt")) or job.next_run_at
    job.settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else job.settings
    job.updated_by = current_user.id
    db.add(job)
    db.commit()
    db.refresh(job)
    after = serialize_sync_job(job)
    action = "停用" if before.get("enabled") and not after.get("enabled") else "启用" if not before.get("enabled") and after.get("enabled") else "修改"
    set_audit_target("ai_phone_sync_job", job.id, job.job_name)
    set_audit_content(f"{action}AI消息同步任务：{job.job_name}")
    set_audit_diff({"before": before, "after": after})
    return serialize_sync_job(job)


def run_sync_job(db: Session, job_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Run one AI phone sync job immediately."""
    job = db.query(AiPhoneSyncJob).filter(AiPhoneSyncJob.id == job_id).first()
    if job is None:
        raise AppError("AI-PHONE-SYNC-JOB-404", "同步任务不存在", 404)
    result = run_ai_phone_sync_job(db, job_id=job.id, operator_id=current_user.id)
    set_audit_target("ai_phone_sync_job", job.id, job.job_name)
    set_audit_content(f"手动执行AI消息同步任务：{job.job_name}")
    set_audit_diff({"result": result})
    return result


def dispatch_due_ai_phone_sync_jobs(db: Session, batch_size: int = 5) -> dict[str, Any]:
    """Dispatch due AI phone sync jobs."""
    now = _now()
    rows = (
        db.query(AiPhoneSyncJob)
        .filter(
            AiPhoneSyncJob.enabled.is_(True),
            AiPhoneSyncJob.status == "ACTIVE",
            or_(AiPhoneSyncJob.next_run_at.is_(None), AiPhoneSyncJob.next_run_at <= now),
        )
        .order_by(AiPhoneSyncJob.next_run_at.asc().nullsfirst(), AiPhoneSyncJob.id.asc())
        .with_for_update(skip_locked=True)
        .limit(batch_size)
        .all()
    )
    stats = {"scanned": len(rows), "sent": 0, "failed": 0}
    for job in rows:
        try:
            run_ai_phone_sync_job(db, job_id=job.id, operator_id=None)
            stats["sent"] += 1
        except Exception:
            stats["failed"] += 1
    return stats


def run_ai_phone_sync_job(db: Session, job_id: int, operator_id: int | None = None) -> dict[str, Any]:
    """Run one AI phone sync job and persist execution summary."""
    job = db.query(AiPhoneSyncJob).filter(AiPhoneSyncJob.id == job_id).first()
    if job is None:
        raise AppError("AI-PHONE-SYNC-JOB-404", "同步任务不存在", 404)
    if _normalize_handler_key(job.handler_key) != DEFAULT_SYNC_HANDLER_KEY:
        raise AppError("AI-PHONE-SYNC-JOB-UNSUPPORTED", "当前任务处理器不支持执行", 400)
    window_end = _now()
    window_start = window_end - timedelta(minutes=max(1, job.lookback_minutes))
    run = AiPhoneSyncRun(
        job_id=job.id,
        sync_type=job.sync_type,
        window_start=window_start,
        window_end=window_end,
        started_at=_now(),
        status="RUNNING",
        request_payload={
            "jobCode": job.job_code,
            "jobName": job.job_name,
            "syncType": job.sync_type,
            "handlerKey": job.handler_key,
            "intervalMinutes": job.interval_minutes,
            "lookbackMinutes": job.lookback_minutes,
            "operatorId": operator_id,
        },
    )
    db.add(run)
    db.flush()
    result = {"fetched": 0, "created": 0, "updated": 0, "failed": 0}
    _append_run_log(db, run.id, stage="START", level="INFO", message=f"开始执行任务【{job.job_name}】", detail={"jobCode": job.job_code, "syncType": job.sync_type, "handlerKey": job.handler_key})
    try:
        client = AiPhoneClient()
        upstream_page_size = _sync_page_count(job)
        upstream_max_pages = _sync_max_pages(job)
        full_sync = _sync_full_enabled(job)
        if job.sync_type == "VERIFY":
            _append_run_log(
                db,
                run.id,
                stage="VERIFY",
                level="INFO",
                message=f"校验窗口：{_format_verify_window(window_start, window_end)}",
                detail={"windowStart": _to_iso(window_start), "windowEnd": _to_iso(window_end)},
            )
            verify_summary = _run_integrity_verify_sync(
                db,
                client,
                run.id,
                window_start=window_start,
                window_end=window_end,
                page_size=upstream_page_size,
                max_pages=upstream_max_pages,
                detail_limit=_sync_detail_limit(job),
            )
            result["fetched"] = sum(int(verify_summary[key].get("remoteCount") or 0) for key in ("CALL", "SMS", "WECHAT_CALL", "VISIT"))
            result["created"] = sum(int(verify_summary[key].get("created") or 0) for key in ("CALL", "SMS", "WECHAT_CALL", "VISIT"))
            result["updated"] = sum(int(verify_summary[key].get("updated") or 0) for key in ("CALL", "SMS", "WECHAT_CALL", "VISIT"))
            result["failed"] = int(verify_summary.get("failed") or 0)
            result["integrity"] = verify_summary
            _append_run_log(
                db,
                run.id,
                stage="VERIFY_SUMMARY",
                level="INFO",
                message=f"总处理：fetched={result['fetched']}、updated={result['updated']}、failed={result['failed']}",
                detail=verify_summary,
            )
        if job.sync_type in {"DEPARTMENT", "ALL"}:
            _append_run_log(db, run.id, stage="DEPARTMENT", level="INFO", message="开始同步组织架构")
            data = client._post_with_auth_refresh("/enterprise/getAdminEnterpriseDepartmentTree", {})
            payload_data = data.get("data")
            nodes = payload_data.get("list") if isinstance(payload_data, dict) else payload_data
            departments = _flatten_departments(nodes)
            for item in departments:
                ok, created = _upsert_department(db, item)
                if ok:
                    result["fetched"] += 1
                    result["created" if created else "updated"] += 1
            _append_run_log(db, run.id, stage="DEPARTMENT", level="INFO", message="组织架构同步完成", detail={"count": len(departments)})
        if job.sync_type in {"CALL", "ALL"}:
            _append_run_log(db, run.id, stage="CALL", level="INFO", message="开始同步通话记录")
            if full_sync:
                items = _fetch_upstream_pages(
                    client,
                    "/user/getCallRecordList",
                    lambda page, page_size: {
                        "pageNo": page,
                        "pageSize": page_size,
                    },
                    page_size=upstream_page_size,
                    max_pages=upstream_max_pages,
                )
            else:
                items = _fetch_windowed_upstream_pages(
                    client,
                    "/user/getCallRecordList",
                    lambda page, page_size: {
                        "pageNo": page,
                        "pageSize": page_size,
                    },
                    lambda item: _item_datetime(item, "startAt", "createdAt"),
                    window_start,
                    window_end,
                    page_size=upstream_page_size,
                    max_pages=upstream_max_pages,
                )
            for item in items:
                row, created = _upsert_call_record(db, item)
                if row:
                    result["fetched"] += 1
                    result["created" if created else "updated"] += 1
            detail_stats = _sync_pending_call_details(
                db,
                client,
                run.id,
                window_start=datetime.min.replace(tzinfo=UTC) if full_sync else window_start,
                window_end=datetime.max.replace(tzinfo=UTC) if full_sync else window_end,
                limit=_sync_detail_limit(job),
            )
            result["failed"] += detail_stats["failed"]
            _append_run_log(db, run.id, stage="CALL", level="INFO", message="通话记录同步完成", detail={"count": len(items), "detail": detail_stats})
        if job.sync_type in {"SMS", "ALL"}:
            _append_run_log(db, run.id, stage="SMS", level="INFO", message="开始同步短信记录")
            if full_sync:
                items = _fetch_upstream_pages(
                    client,
                    "/user/getSmsList",
                    lambda page, page_size: {
                        "pageNo": page,
                        "pageSize": page_size,
                    },
                    page_size=upstream_page_size,
                    max_pages=upstream_max_pages,
                )
            else:
                items = _fetch_windowed_upstream_pages(
                    client,
                    "/user/getSmsList",
                    lambda page, page_size: {
                        "pageNo": page,
                        "pageSize": page_size,
                    },
                    lambda item: _item_datetime(item, "smsAt", "createdAt"),
                    window_start,
                    window_end,
                    page_size=upstream_page_size,
                    max_pages=upstream_max_pages,
                )
            for item in items:
                ok, created = _upsert_sms_record(db, item)
                if ok:
                    result["fetched"] += 1
                    result["created" if created else "updated"] += 1
            _append_run_log(db, run.id, stage="SMS", level="INFO", message="短信记录同步完成", detail={"count": len(items)})
        if job.sync_type in {"WECHAT_CALL", "ALL"}:
            _append_run_log(db, run.id, stage="WECHAT_CALL", level="INFO", message="开始同步微信语音记录")
            if full_sync:
                items = _fetch_upstream_pages(
                    client,
                    "/wechat/getWxCallList",
                    lambda page, page_size: {
                        "pageNo": page,
                        "pageSize": page_size,
                    },
                    page_size=upstream_page_size,
                    max_pages=upstream_max_pages,
                )
            else:
                items = _fetch_windowed_upstream_pages(
                    client,
                    "/wechat/getWxCallList",
                    lambda page, page_size: {
                        "pageNo": page,
                        "pageSize": page_size,
                    },
                    lambda item: _item_datetime(item, "startAt", "createdAt"),
                    window_start,
                    window_end,
                    page_size=upstream_page_size,
                    max_pages=upstream_max_pages,
                )
            for item in items:
                ok, created = _upsert_wechat_call_record(db, item)
                if ok:
                    result["fetched"] += 1
                    result["created" if created else "updated"] += 1
            _append_run_log(db, run.id, stage="WECHAT_CALL", level="INFO", message="微信语音记录同步完成", detail={"count": len(items)})
        if job.sync_type in {"VISIT", "ALL"}:
            _append_run_log(db, run.id, stage="VISIT", level="INFO", message="开始同步面谈拜访记录")
            if full_sync:
                items = _fetch_upstream_pages(
                    client,
                    "/user/getVisitRecordList",
                    lambda page, page_size: {
                        "pageNo": page,
                        "pageSize": page_size,
                    },
                    page_size=upstream_page_size,
                    max_pages=upstream_max_pages,
                )
            else:
                items = _fetch_windowed_upstream_pages(
                    client,
                    "/user/getVisitRecordList",
                    lambda page, page_size: {
                        "pageNo": page,
                        "pageSize": page_size,
                    },
                    lambda item: _item_datetime(item, "startVisitTime", "createdAt"),
                    window_start,
                    window_end,
                    page_size=upstream_page_size,
                    max_pages=upstream_max_pages,
                )
            for item in items:
                row, created = _upsert_visit_record(db, item)
                if row:
                    result["fetched"] += 1
                    result["created" if created else "updated"] += 1
            _append_run_log(db, run.id, stage="VISIT", level="INFO", message="面谈拜访记录同步完成", detail={"count": len(items)})
        job.last_run_at = _now()
        job.last_success_at = _now()
        job.next_run_at = _now() + timedelta(minutes=max(1, job.interval_minutes))
        job.last_error = None
        run.status = "SUCCESS"
        run.fetched_count = result["fetched"]
        run.created_count = result["created"]
        run.updated_count = result["updated"]
        run.failed_count = result["failed"]
        run.finished_at = _now()
        run.response_summary = result
        db.add(job)
        db.add(run)
        _append_run_log(db, run.id, stage="END", level="INFO", message="任务执行成功", detail=result)
        db.commit()
        return result
    except Exception as exc:
        job.last_run_at = _now()
        job.last_error = str(exc)
        job.next_run_at = _now() + timedelta(minutes=max(1, job.interval_minutes))
        run.status = "FAILED"
        run.error_message = str(exc)
        run.finished_at = _now()
        run.response_summary = result
        db.add(job)
        db.add(run)
        _append_run_log(db, run.id, stage="END", level="ERROR", message="任务执行失败", detail=str(exc))
        db.commit()
        raise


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


def serialize_sync_job(row: AiPhoneSyncJob) -> dict[str, Any]:
    """Serialize one sync job."""
    handler_key = row.handler_key or DEFAULT_SYNC_HANDLER_KEY
    return {
        "id": row.id,
        "jobCode": row.job_code,
        "jobName": row.job_name,
        "syncType": row.sync_type,
        "handlerKey": handler_key,
        "intervalMinutes": row.interval_minutes,
        "lookbackMinutes": row.lookback_minutes,
        "enabled": row.enabled,
        "lastRunAt": _to_iso(row.last_run_at),
        "nextRunAt": _to_iso(row.next_run_at),
        "lastSuccessAt": _to_iso(row.last_success_at),
        "lastError": row.last_error,
        "settings": row.settings or {},
        "status": row.status,
        "syncTypeLabel": SYNC_TYPE_LABELS.get(row.sync_type, row.sync_type),
        "handlerLabel": SYNC_HANDLER_LABELS.get(handler_key, handler_key),
    }


def _extract_segments(data: Any) -> list[dict[str, Any]]:
    """Extract transcript segments from upstream payload."""
    if isinstance(data, dict):
        asr = data.get("asr")
        if isinstance(asr, dict) and isinstance(asr.get("list"), list):
            return [item for item in asr["list"] if isinstance(item, dict)]
        for key in ("segments", "transcriptSegments", "list"):
            value = data.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def _extract_text(data: Any) -> str | None:
    """Extract transcript text from upstream payload."""
    if isinstance(data, dict):
        for key in ("transcriptText", "text", "content"):
            value = data.get(key)
            if value:
                return str(value)
        asr = data.get("asr")
        if isinstance(asr, dict) and isinstance(asr.get("list"), list):
            text = "\n".join(
                str(item.get("speakText") or "").strip()
                for item in asr["list"]
                if isinstance(item, dict) and str(item.get("speakText") or "").strip()
            )
            return text or None
    return None


def _extract_insight_text(data: Any) -> str | None:
    """Extract AI insight text from upstream payload."""
    if isinstance(data, dict):
        for key in ("aiInsight", "insight", "summary", "aiSummary", "analysisResult", "comments"):
            value = data.get(key)
            if value:
                return str(value)
        ai = data.get("ai")
        if isinstance(ai, dict):
            for key in ("aiInsight", "insight", "summary", "content", "text"):
                value = ai.get(key)
                if value:
                    return str(value)
    return None

