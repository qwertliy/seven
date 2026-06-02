from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import String, exists, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.session import SessionLocal
from app.models.ai_phone import (
    AiPhoneCallRecord,
    AiPhoneCustomer,
    AiPhoneCustomerBasicDetail,
    AiPhoneCustomerFollowRecord,
    AiPhoneDepartment,
    AiPhoneEmployee,
)
from app.models.auth import UnifiedUser
from app.services.ai_phone import AiPhoneClient
from app.services.ai_phone_customer_crm_delivery import deliver_ai_phone_customers_to_crm


def list_ai_phone_customer_departments(db: Session) -> list[dict[str, Any]]:
    """Return cached AI phone departments for customer filters."""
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
        }
        for row in rows
    ]


def list_ai_phone_customers(
    db: Session,
    *,
    keyword: str | None = None,
    department_external_id: str | None = None,
    employee_name: str | None = None,
    owner_keyword: str | None = None,
    creator_keyword: str | None = None,
    customer_status: str | None = None,
    tag: str | None = None,
    source: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    """List local AI phone customers with backend filters."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    query = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.is_deleted.is_(False))
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                AiPhoneCustomer.customer_name.ilike(pattern),
                AiPhoneCustomer.customer_phone.ilike(pattern),
                AiPhoneCustomer.employee_name.ilike(pattern),
                AiPhoneCustomer.creator_name.ilike(pattern),
                AiPhoneCustomer.department_name.ilike(pattern),
            )
        )
    if department_external_id:
        query = query.filter(AiPhoneCustomer.department_external_id == department_external_id)
    if employee_name:
        pattern = f"%{employee_name.strip()}%"
        query = query.filter(or_(AiPhoneCustomer.employee_name.ilike(pattern), _local_user_name_matches(AiPhoneCustomer.local_user_id, pattern)))
    if owner_keyword:
        pattern = f"%{owner_keyword.strip()}%"
        query = query.filter(or_(AiPhoneCustomer.employee_name.ilike(pattern), _local_user_name_matches(AiPhoneCustomer.local_user_id, pattern)))
    if creator_keyword:
        pattern = f"%{creator_keyword.strip()}%"
        query = query.filter(or_(AiPhoneCustomer.creator_name.ilike(pattern), _local_user_name_matches(AiPhoneCustomer.creator_local_user_id, pattern)))
    if customer_status:
        query = query.filter(AiPhoneCustomer.customer_status == customer_status)
    if tag:
        tag_pattern = f"%{tag.strip()}%"
        query = query.filter(
            or_(
                AiPhoneCustomer.tags.cast(String).ilike(tag_pattern),
                AiPhoneCustomer.interest_items.cast(String).ilike(tag_pattern),
            )
        )
    if source:
        query = query.filter(AiPhoneCustomer.source == source)
    if start_time:
        query = query.filter(AiPhoneCustomer.third_created_at >= _parse_datetime(start_time))
    if end_time:
        query = query.filter(AiPhoneCustomer.third_created_at <= _parse_datetime(end_time))
    total = query.count()
    rows = (
        query.order_by(AiPhoneCustomer.third_created_at.desc().nullslast(), AiPhoneCustomer.id.desc())
        .offset((normalized_page - 1) * normalized_page_size)
        .limit(normalized_page_size)
        .all()
    )
    return {
        "items": [serialize_ai_phone_customer(row) for row in rows],
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": total,
        "stats": _customer_stats(db),
    }


def get_ai_phone_customer_detail(db: Session, customer_id: int) -> dict[str, Any]:
    """Return one AI phone customer detail from local tables."""
    customer = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.id == customer_id, AiPhoneCustomer.is_deleted.is_(False)).first()
    if customer is None:
        raise AppError("AI-PHONE-CUSTOMER-404", "AI客户不存在", 404)
    basic = db.query(AiPhoneCustomerBasicDetail).filter(AiPhoneCustomerBasicDetail.customer_id == customer.id).first()
    follows = (
        db.query(AiPhoneCustomerFollowRecord)
        .filter(AiPhoneCustomerFollowRecord.customer_id == customer.id)
        .order_by(AiPhoneCustomerFollowRecord.follow_at.desc().nullslast(), AiPhoneCustomerFollowRecord.id.desc())
        .limit(200)
        .all()
    )
    phone = _normalize_phone(customer.customer_phone)
    call_query = db.query(AiPhoneCallRecord)
    if phone:
        call_query = call_query.filter(AiPhoneCallRecord.peer_normalized_phone == phone)
    else:
        call_query = call_query.filter(AiPhoneCallRecord.id == -1)
    total_calls = call_query.count()
    total_duration = int(call_query.with_entities(func.coalesce(func.sum(AiPhoneCallRecord.duration_seconds), 0)).scalar() or 0)
    latest_call = call_query.order_by(AiPhoneCallRecord.started_at.desc().nullslast(), AiPhoneCallRecord.id.desc()).first()
    fallback_interaction = {
        "callCount": total_calls,
        "callDurationSeconds": total_duration,
        "latestCallAt": _to_iso(latest_call.started_at) if latest_call else None,
        "followCount": len(follows),
        "lastFollowAt": _to_iso(follows[0].follow_at) if follows else None,
    }
    return {
        "customer": serialize_ai_phone_customer(customer),
        "basicDetail": serialize_basic_detail(basic),
        "profile": serialize_customer_basic_info(customer, basic),
        "followRecords": [serialize_follow_record(row) for row in follows],
        "interaction": serialize_customer_interaction(basic, fallback_interaction),
    }


def _local_user_name_matches(user_id_column: Any, pattern: str) -> Any:
    """Build an EXISTS condition for filtering by bound local user name."""
    return exists().where(
        UnifiedUser.id == user_id_column,
        UnifiedUser.is_deleted.is_(False),
        or_(UnifiedUser.real_name.ilike(pattern), UnifiedUser.username.ilike(pattern), UnifiedUser.phone.ilike(pattern)),
    )


def sync_ai_phone_customers(
    db: Session,
    *,
    mode: str = "INCREMENTAL",
    lookback_minutes: int = 35,
    page_size: int = 100,
    max_pages: int = 200,
    detail_concurrency: int = 5,
    basic_detail_limit: int = 500,
    follow_concurrency: int | None = None,
    follow_detail_limit: int = 500,
    detail_ttl_hours: int = 24,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    deliver_to_crm: bool = True,
    operator_id: int | None = None,
) -> dict[str, Any]:
    """Synchronize AI phone customers and complete details."""
    normalized_mode = str(mode or "INCREMENTAL").upper()
    normalized_page_size = min(max(1, int(page_size)), 200)
    normalized_max_pages = max(1, int(max_pages))
    window_end = window_end or _now()
    window_start = window_start or (window_end - timedelta(minutes=max(1, lookback_minutes)))
    consistency_mode = normalized_mode in {"CONSISTENCY", "FULL", "FULL_SYNC"}
    client = AiPhoneClient()
    fetched_items: list[dict[str, Any]] = []
    total = 0
    has_more = False
    for page_no in range(1, normalized_max_pages + 1):
        result = client.list_assigned_customers(page_no, normalized_page_size)
        page_items = result["items"]
        fetched_items.extend(page_items)
        total = max(total, int(result.get("total") or 0))
        if len(fetched_items) >= total or len(page_items) < normalized_page_size:
            break
    if total and len(fetched_items) < total and len(fetched_items) >= normalized_max_pages * normalized_page_size:
        has_more = True

    local_total_before = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.is_deleted.is_(False)).count()
    now = _now()
    queued_items = fetched_items if consistency_mode else [item for item in fetched_items if _in_window(_customer_business_time(item), window_start, window_end)]
    created_count = 0
    updated_count = 0
    failed_items: list[dict[str, Any]] = []
    upserted_ids: list[int] = []
    external_ids = [_customer_external_id(item) for item in queued_items]
    existing = {
        row.external_id: row
        for row in db.query(AiPhoneCustomer).filter(AiPhoneCustomer.external_id.in_([item for item in external_ids if item])).all()
    }
    for item in queued_items:
        try:
            external_id = _customer_external_id(item)
            if not external_id:
                failed_items.append({"message": "缺少客户ID", "raw": item})
                continue
            row = existing.get(external_id)
            if row is None:
                row = AiPhoneCustomer(external_id=external_id, created_by=1)
                db.add(row)
                db.flush()
                existing[external_id] = row
                created_count += 1
            else:
                updated_count += 1
            _fill_customer_row(row, item, now)
            upserted_ids.append(row.id)
        except Exception as exc:
            failed_items.append({"message": str(exc), "raw": item})
    db.flush()
    _enrich_customer_employee_bindings(db, upserted_ids)
    db.flush()

    detail_scope_ids = [] if consistency_mode else upserted_ids
    basic_targets = _detail_target_ids(
        db,
        AiPhoneCustomer.basic_detail_synced_at,
        AiPhoneCustomerBasicDetail.customer_id,
        detail_scope_ids,
        basic_detail_limit,
        detail_ttl_hours,
        include_fallback=consistency_mode,
    )
    follow_targets = _detail_target_ids(
        db,
        AiPhoneCustomer.follow_detail_synced_at,
        AiPhoneCustomerFollowRecord.customer_id,
        detail_scope_ids,
        follow_detail_limit,
        detail_ttl_hours,
        include_fallback=consistency_mode,
    )
    basic_result = sync_customer_basic_details(basic_targets, detail_concurrency)
    follow_result = sync_customer_follow_details(follow_targets, follow_concurrency or detail_concurrency)
    crm_delivery_result = (
        deliver_ai_phone_customers_to_crm(db, customer_ids=upserted_ids, operator_id=operator_id)
        if deliver_to_crm and upserted_ids
        else {
            "targetCount": 0,
            "customerCreatedCount": 0,
            "customerMatchedCount": 0,
            "customerFilledCount": 0,
            "customerFailedCount": 0,
            "followCreatedCount": 0,
            "followSkippedCount": 0,
            "followFailedCount": 0,
            "failedItems": [],
        }
    )
    local_total_after = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.is_deleted.is_(False)).count()
    return {
        "mode": normalized_mode,
        "scannedCount": len(fetched_items),
        "queuedCount": len(queued_items),
        "successCount": len(queued_items) - len(failed_items),
        "failedCount": len(failed_items) + basic_result["failedCount"] + follow_result["failedCount"] + crm_delivery_result["customerFailedCount"] + crm_delivery_result["followFailedCount"],
        "fetchedCount": len(fetched_items),
        "createdCount": created_count,
        "updatedCount": updated_count,
        "thirdPartyTotal": total,
        "localTotalBefore": local_total_before,
        "localTotalAfter": local_total_after,
        "remainingDiffCount": max(0, total - local_total_after) if total else 0,
        "hasMore": has_more,
        "basicDetailTargetCount": len(basic_targets),
        "basicDetailSyncedCount": basic_result["successCount"],
        "basicDetailFailedCount": basic_result["failedCount"],
        "followDetailTargetCount": len(follow_targets),
        "followDetailSyncedCount": follow_result["successCount"],
        "followDetailFailedCount": follow_result["failedCount"],
        "crmDeliveryTargetCount": crm_delivery_result["targetCount"],
        "crmCustomerCreatedCount": crm_delivery_result["customerCreatedCount"],
        "crmCustomerMatchedCount": crm_delivery_result["customerMatchedCount"],
        "crmCustomerFilledCount": crm_delivery_result["customerFilledCount"],
        "crmCustomerFailedCount": crm_delivery_result["customerFailedCount"],
        "crmFollowCreatedCount": crm_delivery_result["followCreatedCount"],
        "crmFollowSkippedCount": crm_delivery_result["followSkippedCount"],
        "crmFollowFailedCount": crm_delivery_result["followFailedCount"],
        "windowStart": _to_iso(window_start),
        "windowEnd": _to_iso(window_end),
        "snapshot": {
            "failedItems": failed_items[:20],
            "basicDetail": basic_result,
            "followDetail": follow_result,
            "crmDelivery": crm_delivery_result,
        },
    }


def sync_customer_basic_details(customer_ids: list[int], concurrency: int) -> dict[str, Any]:
    """Synchronize customer basic details in isolated worker sessions."""
    return _run_detail_workers(customer_ids, concurrency, sync_customer_basic_detail_by_id)


def sync_customer_follow_details(customer_ids: list[int], concurrency: int) -> dict[str, Any]:
    """Synchronize customer follow details in isolated worker sessions."""
    return _run_detail_workers(customer_ids, concurrency, sync_customer_follow_detail_by_id)


def sync_customer_basic_detail_by_id(customer_id: int) -> dict[str, Any]:
    """Synchronize one customer basic detail in an isolated database session."""
    db = SessionLocal()
    try:
        customer = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.id == customer_id, AiPhoneCustomer.is_deleted.is_(False)).first()
        if customer is None:
            return {"customerId": customer_id, "synced": False, "failed": True, "message": "AI客户不存在"}
        response = AiPhoneClient().get_customer_basic_detail(customer.external_id)
        payload = _extract_detail_payload(response)
        detail = db.query(AiPhoneCustomerBasicDetail).filter(AiPhoneCustomerBasicDetail.customer_id == customer.id).first()
        if detail is None:
            detail = AiPhoneCustomerBasicDetail(customer_id=customer.id, external_customer_id=customer.external_id)
            db.add(detail)
        detail.external_customer_id = customer.external_id
        detail.profile_payload = payload
        detail.summary = _detail_summary(payload)
        detail.last_synced_at = _now()
        customer.basic_detail_synced_at = detail.last_synced_at
        customer.last_synced_at = detail.last_synced_at
        db.commit()
        return {"customerId": customer_id, "synced": True, "failed": False}
    except Exception as exc:
        db.rollback()
        return {"customerId": customer_id, "synced": False, "failed": True, "message": str(exc)}
    finally:
        db.close()


def sync_customer_follow_detail_by_id(customer_id: int) -> dict[str, Any]:
    """Synchronize one customer follow detail in an isolated database session."""
    db = SessionLocal()
    try:
        customer = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.id == customer_id, AiPhoneCustomer.is_deleted.is_(False)).first()
        if customer is None:
            return {"customerId": customer_id, "synced": False, "failed": True, "message": "AI客户不存在"}
        client = AiPhoneClient()
        payload = _fetch_all_customer_follow_payload(client, customer.external_id)
        items = _extract_follow_items(payload)
        now = _now()
        existing = {
            row.external_id: row
            for row in db.query(AiPhoneCustomerFollowRecord)
            .filter(AiPhoneCustomerFollowRecord.customer_id == customer.id)
            .all()
        }
        created = 0
        updated = 0
        for item in items:
            external_id = _follow_external_id(item)
            row = existing.get(external_id)
            if row is None:
                row = AiPhoneCustomerFollowRecord(
                    external_id=external_id,
                    customer_id=customer.id,
                    external_customer_id=customer.external_id,
                )
                db.add(row)
                existing[external_id] = row
                created += 1
            else:
                updated += 1
            row.external_customer_id = customer.external_id
            follow_data = item.get("data") if isinstance(item.get("data"), dict) else {}
            row.follow_type = _follow_type_label(item)
            row.follow_content = _text(
                _first_value(follow_data, "content")
                or _first_value(item, "followContent", "content", "remark", "memo", "desc")
                or _first_value(follow_data, "title")
            )
            row.follow_user_name = _text(_first_value(item, "followUserName", "operatorName", "createUserName", "userName"))
            row.follow_at = _to_datetime(
                _first_value(follow_data, "time")
                or _first_value(item, "followTime", "followAt", "createTime", "createdAt", "time")
            )
            row.raw_payload = item
            row.last_synced_at = now
        customer.follow_detail_synced_at = now
        customer.last_synced_at = now
        db.commit()
        return {"customerId": customer_id, "synced": True, "failed": False, "createdCount": created, "updatedCount": updated}
    except Exception as exc:
        db.rollback()
        return {"customerId": customer_id, "synced": False, "failed": True, "message": str(exc)}
    finally:
        db.close()


def serialize_ai_phone_customer(row: AiPhoneCustomer) -> dict[str, Any]:
    """Serialize one AI phone customer row."""
    return {
        "id": row.id,
        "externalId": row.external_id,
        "customerName": row.customer_name,
        "customerPhone": row.customer_phone,
        "customerStatus": row.customer_status,
        "source": row.source,
        "tags": row.tags or [],
        "interestItems": row.interest_items or [],
        "creatorExternalId": row.creator_external_id,
        "creatorName": row.creator_name,
        "creatorLocalUserId": row.creator_local_user_id,
        "employeeExternalId": row.employee_external_id,
        "employeeName": row.employee_name,
        "localUserId": row.local_user_id,
        "departmentExternalId": row.department_external_id,
        "departmentName": row.department_name,
        "assignedAt": _to_iso(row.assigned_at),
        "thirdCreatedAt": _to_iso(row.third_created_at),
        "basicDetailSyncedAt": _to_iso(row.basic_detail_synced_at),
        "followDetailSyncedAt": _to_iso(row.follow_detail_synced_at),
        "lastSyncedAt": _to_iso(row.last_synced_at),
    }


def serialize_basic_detail(row: AiPhoneCustomerBasicDetail | None) -> dict[str, Any] | None:
    """Serialize one customer basic detail."""
    if row is None:
        return None
    profile = row.profile_payload or {}
    basic_info = profile.get("basicInfo") if isinstance(profile, dict) else {}
    interaction_stats = profile.get("salesInteractionStats") if isinstance(profile, dict) else []
    return {
        "id": row.id,
        "externalCustomerId": row.external_customer_id,
        "summary": row.summary,
        "profile": profile,
        "basicInfo": basic_info if isinstance(basic_info, dict) else {},
        "salesInteractionStats": interaction_stats if isinstance(interaction_stats, list) else [],
        "lastSyncedAt": _to_iso(row.last_synced_at),
    }


def serialize_follow_record(row: AiPhoneCustomerFollowRecord) -> dict[str, Any]:
    """Serialize one customer follow record."""
    raw = row.raw_payload or {}
    data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
    detail = raw.get("detail") if isinstance(raw.get("detail"), dict) else {}
    return {
        "id": row.id,
        "externalId": row.external_id,
        "followTypeCode": _text(_first_value(raw, "followType")),
        "followType": row.follow_type,
        "followContent": row.follow_content,
        "followUserName": row.follow_user_name,
        "followDepartmentName": _text(_first_value(raw, "followDepartmentName")),
        "title": _text(_first_value(data, "title")) or row.follow_type,
        "images": _list_value(data.get("img_url")),
        "videos": _list_value(data.get("video_url")),
        "addedTags": _normalize_tags(data.get("added_tags")),
        "removedTags": _normalize_tags(data.get("removed_tags")),
        "rawData": data,
        "rawDetail": detail,
        "followAt": _to_iso(row.follow_at),
        "lastSyncedAt": _to_iso(row.last_synced_at),
    }


def serialize_customer_basic_info(row: AiPhoneCustomer, basic: AiPhoneCustomerBasicDetail | None) -> dict[str, Any]:
    """Serialize customer basic fields for the detail layout."""
    profile = basic.profile_payload if basic else {}
    basic_info = profile.get("basicInfo") if isinstance(profile, dict) else {}
    channel = basic_info.get("channel") if isinstance(basic_info, dict) and isinstance(basic_info.get("channel"), dict) else {}
    groups = basic_info.get("groups") if isinstance(basic_info, dict) and isinstance(basic_info.get("groups"), list) else []
    tags = basic_info.get("tags") if isinstance(basic_info, dict) and isinstance(basic_info.get("tags"), list) else row.tags or []
    return {
        "customerName": _text(_first_value(basic_info, "name", "customerName")) or row.customer_name,
        "customerPhone": _text(_first_value(basic_info, "mobile", "phone", "customerPhone")) or row.customer_phone,
        "wechat": _text(_first_value(basic_info, "weixin", "wechat", "wechatNo")),
        "source": _text(_first_value(channel, "channelName")) or row.source,
        "sourceCode": _text(_first_value(channel, "channelCode")) or None,
        "channelType": _text(_first_value(channel, "channelType")) or None,
        "createType": _text(_first_value(basic_info, "createTypeName")) or _create_type_label(_first_value(basic_info, "createType")),
        "customerStatus": _basic_status_label(basic_info, row.customer_status),
        "remark": _text(_first_value(basic_info, "remark")) or row.remark,
        "createdAt": _to_iso(_to_datetime(_first_value(basic_info, "createdAt"))) or _to_iso(row.third_created_at),
        "groups": _normalize_tags(groups),
        "tags": _normalize_tags(tags),
        "interestItems": row.interest_items or [],
        "wechatCustomer": basic_info.get("wechatCustomer") if isinstance(basic_info, dict) else None,
    }


def serialize_customer_interaction(basic: AiPhoneCustomerBasicDetail | None, fallback: dict[str, Any]) -> dict[str, Any]:
    """Serialize third-party customer interaction statistics."""
    profile = basic.profile_payload if basic else {}
    stats = profile.get("salesInteractionStats") if isinstance(profile, dict) else []
    primary = next((item for item in stats if isinstance(item, dict) and item.get("employeeType") == 1), None)
    if primary is None:
        primary = next((item for item in stats if isinstance(item, dict)), None)
    call_stats = primary.get("callStats") if isinstance(primary, dict) and isinstance(primary.get("callStats"), dict) else {}
    return {
        **fallback,
        "primaryUser": {
            "userId": _text(_first_value(primary or {}, "userId")),
            "userName": _text(_first_value(primary or {}, "userName")),
            "userMobile": _text(_first_value(primary or {}, "userMobile")),
            "employeeTypeName": _text(_first_value(primary or {}, "employeeTypeName")),
        } if primary else None,
        "callStats": {
            "totalCalls": _int_value(_first_value(call_stats, "totalCalls"), fallback.get("callCount", 0)),
            "totalDuration": _int_value(_first_value(call_stats, "totalDuration"), fallback.get("callDurationSeconds", 0)),
            "connectedCalls": _int_value(_first_value(call_stats, "connectedCalls"), 0),
            "unconnectedCalls": _int_value(_first_value(call_stats, "unconnectedCalls"), 0),
            "outgoingCalls": _int_value(_first_value(call_stats, "outgoingCalls"), 0),
            "incomingCalls": _int_value(_first_value(call_stats, "incomingCalls"), 0),
            "effectiveCalls": _int_value(_first_value(call_stats, "effectiveCalls"), 0),
            "averageDuration": _int_value(_first_value(call_stats, "averageDuration"), 0),
        },
    }


def _run_detail_workers(customer_ids: list[int], concurrency: int, worker: Any) -> dict[str, Any]:
    """Run detail workers with bounded concurrency."""
    normalized_ids = list(dict.fromkeys(customer_ids))
    if not normalized_ids:
        return {"successCount": 0, "failedCount": 0, "items": []}
    max_workers = min(max(1, int(concurrency)), 10)
    items: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(worker, customer_id) for customer_id in normalized_ids]
        for future in as_completed(futures):
            items.append(future.result())
    return {
        "successCount": sum(1 for item in items if item.get("synced")),
        "failedCount": sum(1 for item in items if item.get("failed")),
        "items": items[:50],
    }


def _detail_target_ids(
    db: Session,
    synced_column: Any,
    detail_customer_column: Any,
    priority_ids: list[int],
    limit: int,
    ttl_hours: int,
    *,
    include_fallback: bool = True,
) -> list[int]:
    """Return customer ids requiring detail completion."""
    if limit <= 0:
        return []
    expired_before = _now() - timedelta(hours=max(1, ttl_hours))
    base_query = db.query(AiPhoneCustomer.id).filter(
        AiPhoneCustomer.is_deleted.is_(False),
        or_(
            synced_column.is_(None),
            synced_column < expired_before,
            ~exists().where(detail_customer_column == AiPhoneCustomer.id),
        ),
    )
    if priority_ids:
        priority = [row[0] for row in base_query.filter(AiPhoneCustomer.id.in_(priority_ids)).limit(limit).all()]
        if len(priority) >= limit or not include_fallback:
            return priority
        rest = [row[0] for row in base_query.filter(~AiPhoneCustomer.id.in_(priority)).limit(limit - len(priority)).all()]
        return priority + rest
    if not include_fallback:
        return []
    return [row[0] for row in base_query.limit(limit).all()]


def _fetch_all_customer_follow_payload(client: AiPhoneClient, external_id: str) -> dict[str, Any]:
    """Fetch all pages of customer follow details from the third-party API."""
    page_size = 100
    merged_items: list[dict[str, Any]] = []
    pagination: dict[str, Any] = {}
    for page_no in range(1, 101):
        response = client.get_customer_follow_detail(external_id, page_no, page_size)
        payload = _extract_detail_payload(response)
        if isinstance(payload, dict):
            items = _extract_follow_items(payload)
            merged_items.extend(items)
            raw_pagination = payload.get("pagination")
            pagination = raw_pagination if isinstance(raw_pagination, dict) else {}
            if pagination.get("hasNextPage") is False:
                break
            total = _int_value(pagination.get("total"), len(merged_items))
            if total and len(merged_items) >= total:
                break
            if len(items) < page_size:
                break
        elif isinstance(payload, list):
            merged_items.extend([item for item in payload if isinstance(item, dict)])
            break
        else:
            break
    return {"list": merged_items, "pagination": pagination}


def _fill_customer_row(row: AiPhoneCustomer, item: dict[str, Any], synced_at: datetime) -> None:
    """Fill one customer ORM row from third-party payload."""
    row.customer_name = _text(_first_value(item, "customerName", "name", "realName", "nickName"))
    row.customer_phone = _text(_first_value(item, "customerPhone", "phone", "mobile", "tel"))
    row.normalized_phone = _normalize_phone(row.customer_phone) or None
    row.customer_status = _text(_first_value(item, "customerStatus", "status", "state", "followStatus", "followStatusName")) or "未跟进"
    row.source = _text(_first_value(item, "source", "customerSource", "sourceName", "channelName", "sourceChannel", "sourceChannelCode"))
    row.tags = _normalize_tags(_first_value(item, "tags", "tagList", "labelList", "labels"))
    row.interest_items = _normalize_tags(_first_value(item, "interest", "interestList", "intentionProject", "intentionProjects"))
    row.creator_external_id = _text(_first_value(item, "createUserId", "creatorId", "createdUserId"))
    row.creator_name = _text(_first_value(item, "createUserName", "creatorName", "createdUserName"))
    row.employee_external_id = _text(_first_value(item, "employeeId", "userId", "saleId", "ownerId", "assignedUserId", "assignUserId"))
    row.employee_name = _text(_first_value(item, "employeeName", "userName", "saleName", "ownerName", "assignedUser", "assignUserName"))
    department = _extract_customer_department(item)
    row.department_external_id = department.get("externalId") or _text(_first_value(item, "departmentId", "deptId", "orgId"))
    row.department_name = department.get("name") or _text(_first_value(item, "departmentName", "deptName", "orgName", "assignedUserDepartment"))
    row.assigned_at = _to_datetime(_first_value(item, "assignTime", "assignedAt", "distributionTime"))
    row.third_created_at = _customer_business_time(item)
    row.raw_payload = item
    row.last_synced_at = synced_at
    row.updated_by = 1


def _enrich_customer_employee_bindings(db: Session, customer_ids: list[int]) -> None:
    """Fill customer employee and local user fields from cached AI phone employees."""
    rows = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.id.in_(customer_ids or [-1])).all()
    external_ids = {value for row in rows for value in (row.employee_external_id, row.creator_external_id) if value}
    employee_names = {value for row in rows for value in (row.employee_name, row.creator_name) if value}
    employees = (
        db.query(AiPhoneEmployee)
        .filter(
            or_(
                AiPhoneEmployee.external_id.in_(external_ids or {"__none__"}),
                AiPhoneEmployee.employee_name.in_(employee_names or {"__none__"}),
                AiPhoneEmployee.app_nick_name.in_(employee_names or {"__none__"}),
            ),
            AiPhoneEmployee.is_deleted.is_(False),
        )
        .all()
    )
    by_external_id = {employee.external_id: employee for employee in employees if employee.external_id}
    by_name = {
        name: employee
        for employee in employees
        for name in (employee.employee_name, employee.app_nick_name)
        if name
    }
    user_ids = {employee.local_user_id for employee in employees if employee.local_user_id}
    user_map = {user.id: user for user in db.query(UnifiedUser).filter(UnifiedUser.id.in_(user_ids or {-1})).all()}
    for row in rows:
        employee = by_external_id.get(row.employee_external_id or "") or by_name.get(row.employee_name or "")
        if employee is None:
            employee = None
        if employee is not None:
            row.employee_external_id = row.employee_external_id or employee.external_id
            row.employee_name = row.employee_name or employee.employee_name or employee.app_nick_name
            row.local_user_id = employee.local_user_id
            row.department_name = row.department_name or employee.department
            local_user = user_map.get(employee.local_user_id)
            if local_user and not row.employee_name:
                row.employee_name = local_user.real_name
        creator = by_external_id.get(row.creator_external_id or "") or by_name.get(row.creator_name or "")
        if creator is not None:
            row.creator_external_id = row.creator_external_id or creator.external_id
            row.creator_name = row.creator_name or creator.employee_name or creator.app_nick_name
            row.creator_local_user_id = creator.local_user_id
        db.add(row)


def _customer_stats(db: Session) -> dict[str, int]:
    """Return customer summary stats."""
    total = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.is_deleted.is_(False)).count()
    missing_basic = (
        db.query(AiPhoneCustomer)
        .filter(AiPhoneCustomer.is_deleted.is_(False), AiPhoneCustomer.basic_detail_synced_at.is_(None))
        .count()
    )
    missing_follow = (
        db.query(AiPhoneCustomer)
        .filter(AiPhoneCustomer.is_deleted.is_(False), AiPhoneCustomer.follow_detail_synced_at.is_(None))
        .count()
    )
    return {"totalCount": total, "missingBasicDetailCount": missing_basic, "missingFollowDetailCount": missing_follow}


def _customer_external_id(item: dict[str, Any]) -> str:
    """Return stable third-party customer id."""
    return _text(_first_value(item, "customerId", "customerAutoId", "autoId", "id")) or ""


def _follow_external_id(item: dict[str, Any]) -> str:
    """Return stable third-party follow record id."""
    raw = _text(_first_value(item, "followId", "followRecordId", "autoId", "id"))
    if raw:
        return raw
    digest = hashlib.sha1(json.dumps(item, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    return f"follow_{digest}"


def _customer_business_time(item: dict[str, Any]) -> datetime | None:
    """Return customer business timestamp for local window filtering."""
    return _to_datetime(_first_value(item, "updateTime", "updatedAt", "assignTime", "assignedAt", "createTime", "createdAt"))


def _extract_detail_payload(response: dict[str, Any]) -> Any:
    """Extract detail data from common third-party response shapes."""
    data = response.get("data")
    return data if data is not None else response


def _extract_follow_items(payload: Any) -> list[dict[str, Any]]:
    """Extract follow record list from detail response payload."""
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("list", "items", "records", "followList", "followRecords", "details"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        return [payload]
    return []


def _follow_type_label(item: dict[str, Any]) -> str | None:
    """Return a Chinese follow type label from third-party payload."""
    data = item.get("data") if isinstance(item.get("data"), dict) else {}
    title = _text(_first_value(data, "title"))
    if title:
        return title
    raw = _first_value(item, "followType", "type", "actionType", "recordType")
    mapping = {
        "1": "电话沟通",
        "4": "生命周期变化",
        "20": "设置客户分组",
        "21": "设置客户标签",
        "22": "添加跟进记录",
        "24": "编辑客户资料",
        "29": "客户分配",
        "42": "绑定电话客户",
    }
    text = _text(raw)
    return mapping.get(text or "", text)


def _basic_status_label(basic_info: Any, fallback: str | None) -> str | None:
    """Map customer status fields from basic detail to Chinese text."""
    if not isinstance(basic_info, dict):
        return fallback
    detail = basic_info.get("followStatusDetail")
    if isinstance(detail, dict):
        label = _text(_first_value(detail, "name", "statusName", "label"))
        if label:
            return label
    info = basic_info.get("followStatusInfo")
    if isinstance(info, list):
        labels = _normalize_tags(info)
        if labels:
            return "、".join(labels)
    raw = _text(_first_value(basic_info, "followStatus"))
    mapping = {"0": "已分配", "1": "已跟进", "2": "已加微信", "3": "已成交"}
    return mapping.get(raw or "", fallback)


def _create_type_label(value: Any) -> str | None:
    """Map third-party create type code to Chinese text."""
    mapping = {"1": "企业创建", "2": "员工创建", "3": "导入创建"}
    text = _text(value)
    return mapping.get(text or "", text)


def _list_value(value: Any) -> list[Any]:
    """Return a list value safely."""
    return value if isinstance(value, list) else []


def _int_value(value: Any, fallback: int = 0) -> int:
    """Convert a third-party number to int."""
    try:
        if value in (None, ""):
            return fallback
        return int(float(value))
    except (TypeError, ValueError):
        return fallback


def _detail_summary(payload: Any) -> str | None:
    """Build a short summary from basic detail payload."""
    if not isinstance(payload, dict):
        return None
    values = [
        _text(_first_value(payload, "customerName", "name")),
        _text(_first_value(payload, "phone", "mobile", "customerPhone")),
        _text(_first_value(payload, "source", "customerSource", "sourceName")),
    ]
    return " / ".join([item for item in values if item]) or None


def _normalize_tags(value: Any) -> list[str]:
    """Normalize third-party tags into a string list."""
    if isinstance(value, list):
        tags: list[str] = []
        for item in value:
            if isinstance(item, dict):
                text = _text(_first_value(item, "name", "tagName", "labelName", "value"))
            else:
                text = _text(item)
            if text:
                tags.append(text)
        return tags
    text = _text(value)
    if not text:
        return []
    return [part.strip() for part in text.replace("，", ",").split(",") if part.strip()]


def _extract_customer_department(item: dict[str, Any]) -> dict[str, str | None]:
    """Extract assigned department from customer list payload."""
    departments = item.get("assignedUserDepartments")
    if isinstance(departments, list):
        primary = None
        first = None
        for department in departments:
            if not isinstance(department, dict):
                continue
            first = first or department
            if department.get("isPrimary"):
                primary = department
                break
        selected = primary or first
        if selected:
            return {
                "externalId": _text(_first_value(selected, "departmentId", "deptId", "id")),
                "name": _text(_first_value(selected, "departmentName", "deptName", "name")),
            }
    return {"externalId": None, "name": _text(_first_value(item, "assignedUserDepartment"))}


def _first_value(item: dict[str, Any], *keys: str) -> Any:
    """Return the first non-empty value by common third-party keys."""
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def _text(value: Any) -> str | None:
    """Normalize a value into non-empty text."""
    if value in (None, ""):
        return None
    return str(value).strip() or None


def _normalize_phone(value: Any) -> str:
    """Normalize a phone number into digits."""
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _in_window(value: datetime | None, window_start: datetime, window_end: datetime) -> bool:
    """Return whether a timestamp falls in the sync window."""
    if value is None:
        return False
    normalized = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    return window_start <= normalized <= window_end


def _parse_datetime(value: str | None) -> datetime | None:
    """Parse common datetime text."""
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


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


def _to_iso(value: datetime | None) -> str | None:
    """Serialize datetime into ISO string."""
    return value.isoformat() if value else None


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)
