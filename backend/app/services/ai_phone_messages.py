from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_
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
    AiPhoneVisitRecord,
    AiPhoneWechatCallRecord,
)
from app.models.auth import UnifiedUser
from app.services.ai_phone import AiPhoneClient, _normalize_mobile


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


def _upsert_department(db: Session, item: dict[str, Any]) -> tuple[bool, bool]:
    """Upsert one department row."""
    external_id = str(item.get("id") or item.get("deptId") or item.get("departmentId") or "").strip()
    if not external_id:
        return False, False
    row = db.query(AiPhoneDepartment).filter(AiPhoneDepartment.external_id == external_id).first()
    created = row is None
    if row is None:
        row = AiPhoneDepartment(external_id=external_id)
    row.parent_external_id = str(item.get("parentId") or item.get("parent_id") or "").strip() or None
    row.department_name = str(item.get("name") or item.get("departmentName") or item.get("label") or external_id)
    row.department_path = str(item.get("path") or item.get("departmentPath") or "").strip() or None
    row.sort = int(item.get("sort") or item.get("order") or 0)
    row.status = str(item.get("status") or "ACTIVE")
    row.raw_payload = item
    row.last_synced_at = _now()
    db.add(row)
    db.flush()
    return True, created


def _upsert_call_record(db: Session, item: dict[str, Any]) -> tuple[AiPhoneCallRecord | None, bool]:
    """Upsert one call record row."""
    external_id = str(
        item.get("id")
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
    row.employee_external_id = str(item.get("employeeId") or item.get("employee_id") or "").strip() or None
    row.employee_name = str(item.get("employeeName") or item.get("employee_name") or "").strip() or None
    row.department_external_id = str(item.get("departmentId") or item.get("department_id") or "").strip() or None
    row.department_name = str(item.get("departmentName") or item.get("department_name") or "").strip() or None
    row.local_user_id = item.get("localUserId") or None
    row.customer_name = str(item.get("customerName") or item.get("customer_name") or "").strip() or None
    row.self_number = str(item.get("selfNumber") or item.get("myNumber") or item.get("callerNumber") or "").strip() or None
    row.peer_number = str(item.get("peerNumber") or item.get("otherNumber") or item.get("calleeNumber") or "").strip() or None
    row.call_type = str(item.get("callType") or item.get("type") or "").strip() or None
    row.duration_seconds = int(item.get("durationSeconds") or item.get("duration") or 0)
    row.started_at = _ensure_datetime(item.get("startTime") or item.get("callTime") or item.get("startedAt"))
    row.recording_url = str(item.get("recordingUrl") or item.get("recordUrl") or "").strip() or None
    row.detail_synced = bool(item.get("detailSynced") or False)
    row.transcript_status = str(item.get("transcriptStatus") or "").strip() or None
    row.insight_status = str(item.get("insightStatus") or "").strip() or None
    row.raw_payload = item
    row.last_synced_at = _now()
    db.add(row)
    db.flush()
    return row, created


def _upsert_sms_record(db: Session, item: dict[str, Any]) -> bool:
    """Upsert one SMS row."""
    external_id = str(item.get("id") or item.get("smsId") or item.get("recordId") or "").strip()
    if not external_id:
        return False
    row = db.query(AiPhoneSmsRecord).filter(AiPhoneSmsRecord.external_id == external_id).first()
    if row is None:
        row = AiPhoneSmsRecord(external_id=external_id)
    row.employee_external_id = str(item.get("employeeId") or "").strip() or None
    row.employee_name = str(item.get("employeeName") or "").strip() or None
    row.department_external_id = str(item.get("departmentId") or "").strip() or None
    row.department_name = str(item.get("departmentName") or "").strip() or None
    row.local_user_id = item.get("localUserId") or None
    row.sender_number = str(item.get("senderNumber") or item.get("from") or "").strip() or None
    row.receiver_number = str(item.get("receiverNumber") or item.get("to") or "").strip() or None
    row.content = str(item.get("content") or item.get("smsContent") or "").strip() or None
    row.direction = str(item.get("direction") or item.get("sendType") or "").strip() or None
    row.sent_at = _ensure_datetime(item.get("sentAt") or item.get("createTime"))
    row.raw_payload = item
    row.last_synced_at = _now()
    db.add(row)
    db.flush()
    return True


def _upsert_wechat_call_record(db: Session, item: dict[str, Any]) -> bool:
    """Upsert one WeChat voice record row."""
    external_id = str(item.get("id") or item.get("wxCallId") or item.get("recordId") or "").strip()
    if not external_id:
        return False
    row = db.query(AiPhoneWechatCallRecord).filter(AiPhoneWechatCallRecord.external_id == external_id).first()
    if row is None:
        row = AiPhoneWechatCallRecord(external_id=external_id)
    row.employee_external_id = str(item.get("employeeId") or "").strip() or None
    row.employee_name = str(item.get("employeeName") or "").strip() or None
    row.department_external_id = str(item.get("departmentId") or "").strip() or None
    row.department_name = str(item.get("departmentName") or "").strip() or None
    row.local_user_id = item.get("localUserId") or None
    row.wechat_nickname = str(item.get("wechatNickname") or item.get("nickname") or "").strip() or None
    row.wechat_account = str(item.get("wechatAccount") or item.get("wechatId") or "").strip() or None
    row.duration_seconds = int(item.get("durationSeconds") or item.get("duration") or 0)
    row.started_at = _ensure_datetime(item.get("startTime") or item.get("callTime") or item.get("startedAt"))
    row.recording_url = str(item.get("recordingUrl") or item.get("recordUrl") or "").strip() or None
    row.raw_payload = item
    row.last_synced_at = _now()
    db.add(row)
    db.flush()
    return True


def _upsert_visit_record(db: Session, item: dict[str, Any]) -> tuple[AiPhoneVisitRecord | None, bool]:
    """Upsert one visit row."""
    external_id = str(item.get("id") or item.get("visitId") or item.get("recordId") or "").strip()
    if not external_id:
        return None, False
    row = db.query(AiPhoneVisitRecord).filter(AiPhoneVisitRecord.external_id == external_id).first()
    created = row is None
    if row is None:
        row = AiPhoneVisitRecord(external_id=external_id)
    row.employee_external_id = str(item.get("employeeId") or "").strip() or None
    row.employee_name = str(item.get("employeeName") or "").strip() or None
    row.department_external_id = str(item.get("departmentId") or "").strip() or None
    row.department_name = str(item.get("departmentName") or "").strip() or None
    row.local_user_id = item.get("localUserId") or None
    row.customer_name = str(item.get("customerName") or "").strip() or None
    row.customer_phone = str(item.get("customerPhone") or item.get("phone") or "").strip() or None
    row.checkin_status = str(item.get("checkinStatus") or item.get("status") or "").strip() or None
    row.bind_status = str(item.get("bindStatus") or "").strip() or None
    row.started_at = _ensure_datetime(item.get("startTime") or item.get("startedAt"))
    row.start_location = str(item.get("startLocation") or item.get("startAddress") or "").strip() or None
    row.ended_at = _ensure_datetime(item.get("endTime") or item.get("endedAt"))
    row.end_location = str(item.get("endLocation") or item.get("endAddress") or "").strip() or None
    row.face_image_url = str(item.get("faceImageUrl") or item.get("imageUrl") or "").strip() or None
    row.audio_items = item.get("audioItems") if isinstance(item.get("audioItems"), list) else None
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
    rows = query.order_by(AiPhoneCallRecord.started_at.desc().nullslast(), AiPhoneCallRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [serialize_call_record(row) for row in rows],
        "page": page,
        "pageSize": page_size,
        "total": total,
    }


def get_call_record_detail(db: Session, call_record_id: int) -> dict[str, Any]:
    """Return one call record detail and sync it on demand when missing."""
    row = db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.id == call_record_id).first()
    if row is None:
        raise AppError("AI-PHONE-CALL-404", "通话记录不存在", 404)
    detail = db.query(AiPhoneCallRecordDetail).filter(AiPhoneCallRecordDetail.call_record_id == row.id).first()
    if detail is None or not detail.transcript_text or not detail.ai_insight:
        detail = sync_call_record_detail(db, row.id)
    payload = serialize_call_record(row)
    payload["detail"] = serialize_call_record_detail(detail) if detail else None
    return payload


def sync_call_record_detail(db: Session, call_record_id: int) -> AiPhoneCallRecordDetail:
    """Fetch call record detail from upstream and persist it."""
    row = db.query(AiPhoneCallRecord).filter(AiPhoneCallRecord.id == call_record_id).first()
    if row is None:
        raise AppError("AI-PHONE-CALL-404", "通话记录不存在", 404)
    client = AiPhoneClient()
    response = client._post_with_auth_refresh("/user/getCallRecordDetailForAdmin", {"id": row.external_id})
    data = response.get("data") if isinstance(response, dict) else None
    detail = db.query(AiPhoneCallRecordDetail).filter(AiPhoneCallRecordDetail.call_record_id == row.id).first()
    if detail is None:
        detail = AiPhoneCallRecordDetail(call_record_id=row.id, external_id=row.external_id)
    detail.transcript_segments = _extract_segments(data)
    detail.transcript_text = _extract_text(data)
    detail.ai_insight = _extract_insight_text(data)
    detail.ai_insight_json = data
    detail.generated_at = _ensure_datetime(data.get("generatedAt") if isinstance(data, dict) else None)
    detail.raw_payload = data if isinstance(data, dict) else response
    detail.last_synced_at = _now()
    row.detail_synced = True
    row.transcript_status = "SUCCESS"
    row.insight_status = "SUCCESS"
    row.last_synced_at = _now()
    db.add(row)
    db.add(detail)
    db.flush()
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
    rows = query.order_by(AiPhoneSmsRecord.sent_at.desc().nullslast(), AiPhoneSmsRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [serialize_sms_record(row) for row in rows], "page": page, "pageSize": page_size, "total": total}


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
    rows = query.order_by(AiPhoneWechatCallRecord.started_at.desc().nullslast(), AiPhoneWechatCallRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [serialize_wechat_call_record(row) for row in rows], "page": page, "pageSize": page_size, "total": total}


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
    rows = query.order_by(AiPhoneVisitRecord.started_at.desc().nullslast(), AiPhoneVisitRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [serialize_visit_record(row) for row in rows], "page": page, "pageSize": page_size, "total": total}


def list_sync_jobs(db: Session) -> list[dict[str, Any]]:
    """Return configured AI phone sync jobs."""
    rows = db.query(AiPhoneSyncJob).order_by(AiPhoneSyncJob.id.desc()).all()
    return [serialize_sync_job(row) for row in rows]


def create_sync_job(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Create one AI phone sync job."""
    job = AiPhoneSyncJob(
        job_code=str(payload["jobCode"]).strip(),
        job_name=str(payload["jobName"]).strip(),
        sync_type=str(payload["syncType"]).strip().upper(),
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
    return serialize_sync_job(job)


def update_sync_job(db: Session, job_id: int, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Update one AI phone sync job."""
    job = db.query(AiPhoneSyncJob).filter(AiPhoneSyncJob.id == job_id).first()
    if job is None:
        raise AppError("AI-PHONE-SYNC-JOB-404", "同步任务不存在", 404)
    job.job_name = str(payload.get("jobName") or job.job_name).strip()
    job.sync_type = str(payload.get("syncType") or job.sync_type).strip().upper()
    job.interval_minutes = int(payload.get("intervalMinutes") or job.interval_minutes)
    job.lookback_minutes = int(payload.get("lookbackMinutes") or job.lookback_minutes)
    job.enabled = bool(payload.get("enabled", job.enabled))
    job.next_run_at = _ensure_datetime(payload.get("nextRunAt")) or job.next_run_at
    job.settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else job.settings
    job.updated_by = current_user.id
    db.add(job)
    db.commit()
    db.refresh(job)
    return serialize_sync_job(job)


def run_sync_job(db: Session, job_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Run one AI phone sync job immediately."""
    job = db.query(AiPhoneSyncJob).filter(AiPhoneSyncJob.id == job_id).first()
    if job is None:
        raise AppError("AI-PHONE-SYNC-JOB-404", "同步任务不存在", 404)
    result = run_ai_phone_sync_job(db, job_id=job.id, operator_id=current_user.id)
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
            "intervalMinutes": job.interval_minutes,
            "lookbackMinutes": job.lookback_minutes,
            "operatorId": operator_id,
        },
    )
    db.add(run)
    db.flush()
    result = {"fetched": 0, "created": 0, "updated": 0, "failed": 0}
    try:
        client = AiPhoneClient()
        if job.sync_type in {"DEPARTMENT", "ALL"}:
            data = client._post_with_auth_refresh("/enterprise/getAdminEnterpriseDepartmentTree", {})
            nodes = data.get("data") if isinstance(data.get("data"), list) else data.get("data", [])
            if isinstance(nodes, list):
                for item in nodes:
                    if isinstance(item, dict):
                        ok, created = _upsert_department(db, item)
                        if ok:
                            result["fetched"] += 1
                            result["created" if created else "updated"] += 1
        if job.sync_type in {"CALL", "ALL"}:
            payload = {"pageNo": 1, "pageSize": 100, "startTime": _to_iso(window_start), "endTime": _to_iso(window_end)}
            response = client._post_with_auth_refresh("/user/getCallRecordList", payload)
            items = response.get("data", {}).get("list", []) if isinstance(response.get("data"), dict) else []
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        row, created = _upsert_call_record(db, item)
                        if row:
                            result["fetched"] += 1
                            result["created" if created else "updated"] += 1
        if job.sync_type in {"SMS", "ALL"}:
            response = client._post_with_auth_refresh("/user/getSmsList", {"pageNo": 1, "pageSize": 100, "startTime": _to_iso(window_start), "endTime": _to_iso(window_end)})
            items = response.get("data", {}).get("list", []) if isinstance(response.get("data"), dict) else []
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict) and _upsert_sms_record(db, item):
                        result["fetched"] += 1
                        result["created"] += 1
        if job.sync_type in {"WECHAT_CALL", "ALL"}:
            response = client._post_with_auth_refresh("/wechat/getWxCallList", {"pageNo": 1, "pageSize": 100, "startTime": _to_iso(window_start), "endTime": _to_iso(window_end)})
            items = response.get("data", {}).get("list", []) if isinstance(response.get("data"), dict) else []
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict) and _upsert_wechat_call_record(db, item):
                        result["fetched"] += 1
                        result["created"] += 1
        if job.sync_type in {"VISIT", "ALL"}:
            response = client._post_with_auth_refresh("/user/getVisitRecordList", {"pageNo": 1, "pageSize": 100, "startTime": _to_iso(window_start), "endTime": _to_iso(window_end)})
            items = response.get("data", {}).get("list", []) if isinstance(response.get("data"), dict) else []
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        row, created = _upsert_visit_record(db, item)
                        if row:
                            result["fetched"] += 1
                            result["created" if created else "updated"] += 1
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
    return {
        "id": row.id,
        "jobCode": row.job_code,
        "jobName": row.job_name,
        "syncType": row.sync_type,
        "intervalMinutes": row.interval_minutes,
        "lookbackMinutes": row.lookback_minutes,
        "enabled": row.enabled,
        "lastRunAt": _to_iso(row.last_run_at),
        "nextRunAt": _to_iso(row.next_run_at),
        "lastSuccessAt": _to_iso(row.last_success_at),
        "lastError": row.last_error,
        "settings": row.settings or {},
        "status": row.status,
    }


def _extract_segments(data: Any) -> list[dict[str, Any]]:
    """Extract transcript segments from upstream payload."""
    if isinstance(data, dict):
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
    return None


def _extract_insight_text(data: Any) -> str | None:
    """Extract AI insight text from upstream payload."""
    if isinstance(data, dict):
        for key in ("aiInsight", "insight", "summary"):
            value = data.get(key)
            if value:
                return str(value)
    return None
