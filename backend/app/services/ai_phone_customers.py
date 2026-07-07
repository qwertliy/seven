from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import String, bindparam, exists, func, or_, text
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.session import SessionLocal
from app.models.ai_phone import (
    AiPhoneCallRecord,
    AiPhoneCustomer,
    AiPhoneCustomerBasicDetail,
    AiPhoneCustomerChannel,
    AiPhoneCustomerFollowRecord,
    AiPhoneCustomerLead,
    AiPhoneCustomerSyncLog,
    AiPhoneDepartment,
    AiPhoneEmployee,
)
from app.models.auth import UnifiedUser
from app.services.ai_phone import AiPhoneClient
from app.services.data_scope import resolve_operation_data_scope

AI_PHONE_CUSTOMER_DETAIL_TTL_HOURS = 24
AI_PHONE_CUSTOMER_TIMEZONE = ZoneInfo("Asia/Shanghai")
AI_PHONE_CUSTOMER_SCOPE_PERMISSION = "crm:ai-customer-lead:view"
AI_PHONE_CUSTOMER_SCOPE_FALLBACK_MODULE = "crm:ai-customer-lead:view"


def list_ai_phone_customer_departments(db: Session) -> list[dict[str, Any]]:
    """Return cached AI phone departments for customer filters."""
    rows = db.query(AiPhoneDepartment).order_by(AiPhoneDepartment.sort.asc(), AiPhoneDepartment.id.asc()).all()
    if rows:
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

    fallback_rows = (
        db.query(
            AiPhoneCustomer.department_external_id.label("external_id"),
            func.max(AiPhoneCustomer.department_name).label("department_name"),
        )
        .filter(
            AiPhoneCustomer.is_deleted.is_(False),
            AiPhoneCustomer.department_external_id.isnot(None),
            AiPhoneCustomer.department_external_id != "",
        )
        .group_by(AiPhoneCustomer.department_external_id)
        .order_by(func.max(AiPhoneCustomer.department_name).asc(), AiPhoneCustomer.department_external_id.asc())
        .all()
    )
    return [
        {
            "id": None,
            "externalId": row.external_id,
            "parentExternalId": None,
            "departmentName": row.department_name or row.external_id,
            "departmentPath": row.department_name or row.external_id,
            "sort": index + 1,
            "status": "ACTIVE",
        }
        for index, row in enumerate(fallback_rows)
    ]


def list_ai_phone_customers(
    db: Session,
    current_user: UnifiedUser | None = None,
    *,
    keyword: str | None = None,
    department_external_id: str | None = None,
    employee_name: str | None = None,
    owner_keyword: str | None = None,
    creator_keyword: str | None = None,
    customer_status: str | None = None,
    tag: str | None = None,
    interest_item: str | None = None,
    source: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    assigned_start_time: str | None = None,
    assigned_end_time: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    """List local AI phone customers with backend filters."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    query = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.is_deleted.is_(False))
    query = _apply_ai_phone_customer_scope(query, db, current_user)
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
        query = query.filter(_json_array_text_ilike("tags", tag, "tag_keyword"))
    if interest_item:
        query = query.filter(_json_array_text_ilike("interest_items", interest_item, "interest_keyword"))
    if source:
        source_pattern = f"%{source.strip()}%"
        query = query.filter(
            or_(
                AiPhoneCustomer.source == source.strip(),
                AiPhoneCustomer.source.ilike(source_pattern),
            )
        )
    if start_time:
        query = query.filter(AiPhoneCustomer.third_created_at >= _parse_datetime(start_time))
    if end_time:
        query = query.filter(AiPhoneCustomer.third_created_at <= _parse_datetime(end_time))
    if assigned_start_time:
        query = query.filter(AiPhoneCustomer.assigned_at >= _parse_datetime(assigned_start_time))
    if assigned_end_time:
        query = query.filter(AiPhoneCustomer.assigned_at <= _parse_datetime(assigned_end_time))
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
        "stats": _customer_stats(db, current_user),
    }


def get_ai_phone_customer_detail(
    db: Session,
    customer_id: int,
    *,
    lazy_sync: bool = True,
    current_user: UnifiedUser | None = None,
) -> dict[str, Any]:
    """Return one AI phone customer detail from local tables."""
    customer = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.id == customer_id, AiPhoneCustomer.is_deleted.is_(False)).first()
    if customer is not None:
        _assert_ai_phone_customer_scope(db, current_user, customer)
    if customer is None:
        raise AppError("AI-PHONE-CUSTOMER-404", "AI客户不存在", 404)
    lazy_sync_result: dict[str, Any] | None = None
    if lazy_sync and _customer_detail_needs_refresh(customer):
        lazy_sync_result = sync_one_ai_phone_customer_detail(customer_id)
        db.expire_all()
        customer = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.id == customer_id, AiPhoneCustomer.is_deleted.is_(False)).first()
        if customer is None:
            raise AppError("AI-PHONE-CUSTOMER-404", "AI客户不存在", 404)
        _assert_ai_phone_customer_scope(db, current_user, customer)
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
        "lazySync": lazy_sync_result,
    }


def _apply_ai_phone_customer_scope(query: Any, db: Session, current_user: UnifiedUser | None) -> Any:
    """Apply related-user data scope to AI phone customer queries."""
    if current_user is None:
        return query
    _, visible_user_ids = _get_ai_phone_customer_scope_user_ids(db, current_user)
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(AiPhoneCustomer.id.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    return query.filter(
        or_(
            AiPhoneCustomer.local_user_id.in_(sorted_ids),
            AiPhoneCustomer.creator_local_user_id.in_(sorted_ids),
            AiPhoneCustomer.created_by.in_(sorted_ids),
        )
    )


def _assert_ai_phone_customer_scope(db: Session, current_user: UnifiedUser | None, customer: AiPhoneCustomer) -> None:
    """Assert the current user can access one AI phone customer row."""
    if current_user is None:
        return
    _, visible_user_ids = _get_ai_phone_customer_scope_user_ids(db, current_user)
    if visible_user_ids is None:
        return
    candidate_ids = {
        user_id
        for user_id in [customer.local_user_id, customer.creator_local_user_id, customer.created_by]
        if user_id is not None
    }
    if candidate_ids & visible_user_ids:
        return
    raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)


def _get_ai_phone_customer_scope_user_ids(db: Session, current_user: UnifiedUser) -> tuple[dict[str, Any], set[int] | None]:
    """Resolve visible user ids for AI phone customer pages from the view permission scope."""
    scope = resolve_operation_data_scope(
        db,
        current_user,
        AI_PHONE_CUSTOMER_SCOPE_PERMISSION,
        AI_PHONE_CUSTOMER_SCOPE_FALLBACK_MODULE,
    )
    scope_type = scope.get("type")
    if scope_type == "ALL":
        return scope, None
    if scope_type == "NONE":
        return scope, set()
    if scope_type == "SELF":
        return scope, {current_user.id}

    dept_ids = scope.get("deptIds", [])
    if not dept_ids:
        return scope, set()
    user_ids = {
        row[0]
        for row in db.query(UnifiedUser.id)
        .filter(
            UnifiedUser.department_id.in_(dept_ids),
            UnifiedUser.is_deleted.is_(False),
            UnifiedUser.status == "ACTIVE",
        )
        .all()
    }
    return scope, user_ids


def _local_user_name_matches(user_id_column: Any, pattern: str) -> Any:
    """Build an EXISTS condition for filtering by bound local user name."""
    return exists().where(
        UnifiedUser.id == user_id_column,
        UnifiedUser.is_deleted.is_(False),
        or_(UnifiedUser.real_name.ilike(pattern), UnifiedUser.username.ilike(pattern), UnifiedUser.phone.ilike(pattern)),
    )


def _json_array_text_ilike(column_name: str, keyword: str, param_name: str) -> Any:
    """Build a JSON array text fuzzy match condition for local customer fields."""
    normalized = f"%{keyword.strip()}%"
    return text(
        f"""
        EXISTS (
            SELECT 1
            FROM jsonb_array_elements(COALESCE(ai_phone_customers.{column_name}::jsonb, '[]'::jsonb)) AS item(value)
            WHERE item.value #>> '{{}}' ILIKE :{param_name}
               OR item.value::text ILIKE :{param_name}
        )
        """
    ).bindparams(bindparam(param_name, normalized))


def sync_ai_phone_customers(
    db: Session,
    *,
    view: str = "pending",
    mode: str = "INCREMENTAL",
    lookback_minutes: int = 35,
    page_size: int = 100,
    max_pages: int = 200,
    page_concurrency: int = 5,
    detail_concurrency: int = 5,
    basic_detail_limit: int = 500,
    follow_concurrency: int | None = None,
    follow_detail_limit: int = 500,
    detail_ttl_hours: int = 24,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    deliver_to_crm: bool = False,
    operator_id: int | None = None,
) -> dict[str, Any]:
    """Synchronize AI phone customers and complete details."""
    normalized_view = _normalize_customer_view(view)
    normalized_mode = str(mode or "INCREMENTAL").upper()
    _ = deliver_to_crm
    normalized_page_size = min(max(1, int(page_size)), 200)
    normalized_max_pages = max(1, int(max_pages))
    window_end = window_end or _now()
    window_start = window_start or (window_end - timedelta(minutes=max(1, lookback_minutes)))
    consistency_mode = normalized_mode in {"CONSISTENCY", "FULL", "FULL_SYNC"}
    page_result = _fetch_customer_list_pages(
        view=normalized_view,
        page_size=normalized_page_size,
        max_pages=normalized_max_pages,
        page_concurrency=page_concurrency,
    )
    fetched_items = page_result["items"]
    total = int(page_result["total"] or 0)
    has_more = bool(page_result["hasMore"])
    page_fetch_failed_items = page_result["failedItems"]

    local_total_before = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.is_deleted.is_(False)).count()
    now = _now()
    # Lead-list manual sync must align local business state with the third-party list category,
    # so customer rows returned by the selected list should always be written back.
    queued_items = fetched_items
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
            _fill_customer_row(row, item, now, view=normalized_view)
            upserted_ids.append(row.id)
        except Exception as exc:
            failed_items.append({"message": str(exc), "raw": item})
    db.flush()
    _enrich_customer_employee_bindings(db, upserted_ids)
    _sync_customer_lead_states(db, upserted_ids, normalized_view, operator_id, now)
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
    local_total_after = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.is_deleted.is_(False)).count()
    return {
        "mode": normalized_mode,
        "view": normalized_view,
        "scannedCount": len(fetched_items),
        "queuedCount": len(queued_items),
        "successCount": len(queued_items) - len(failed_items),
        "failedCount": len(failed_items) + len(page_fetch_failed_items) + basic_result["failedCount"] + follow_result["failedCount"],
        "fetchedCount": len(fetched_items),
        "pageFetchSuccessCount": page_result["successPageCount"],
        "pageFetchFailedCount": len(page_fetch_failed_items),
        "pageFetchRequestedCount": page_result["requestedPageCount"],
        "createdCount": created_count,
        "updatedCount": updated_count,
        "thirdPartyTotal": total,
        "localTotalBefore": local_total_before,
        "localTotalAfter": local_total_after,
        "remainingDiffCount": max(0, total - local_total_after) if total else 0,
        "totalCheckPassed": bool(total and local_total_after >= total),
        "totalCheckMessage": _customer_total_check_message(local_total_after, total, page_fetch_failed_items),
        "hasMore": has_more,
        "basicDetailTargetCount": len(basic_targets),
        "basicDetailSyncedCount": basic_result["successCount"],
        "basicDetailFailedCount": basic_result["failedCount"],
        "followDetailTargetCount": len(follow_targets),
        "followDetailSyncedCount": follow_result["successCount"],
        "followDetailFailedCount": follow_result["failedCount"],
        "windowStart": _to_iso(window_start),
        "windowEnd": _to_iso(window_end),
        "snapshot": {
            "failedItems": failed_items[:20],
            "pageFetchFailedItems": page_fetch_failed_items[:20],
            "basicDetail": basic_result,
            "followDetail": follow_result,
        },
    }


def sync_ai_phone_customers_by_latest_created_time(
    db: Session,
    *,
    view: str = "pending",
    page_size: int = 100,
    max_pages: int = 200,
    page_concurrency: int = 5,
    detail_concurrency: int = 5,
    basic_detail_limit: int = 500,
    follow_concurrency: int | None = None,
    follow_detail_limit: int = 500,
    detail_ttl_hours: int = 24,
    deliver_to_crm: bool = False,
    operator_id: int | None = None,
) -> dict[str, Any]:
    """Synchronize customers created after the latest local third-party created time."""
    normalized_view = _normalize_customer_view(view)
    normalized_created_time_count = _normalize_local_customer_business_times(db)
    latest_created_at = (
        db.query(func.max(AiPhoneCustomer.third_created_at))
        .filter(AiPhoneCustomer.is_deleted.is_(False))
        .scalar()
    )
    window_end = _now()
    if latest_created_at is None:
        result = sync_ai_phone_customers(
            db,
            view=normalized_view,
            mode="CONSISTENCY",
            page_size=page_size,
            max_pages=max_pages,
            page_concurrency=page_concurrency,
            detail_concurrency=detail_concurrency,
            basic_detail_limit=basic_detail_limit,
            follow_concurrency=follow_concurrency,
            follow_detail_limit=follow_detail_limit,
            detail_ttl_hours=detail_ttl_hours,
            deliver_to_crm=deliver_to_crm,
            operator_id=operator_id,
        )
        result["latestLocalCreatedAt"] = None
        result["manualWindowMode"] = "INITIAL_CONSISTENCY"
        result["normalizedCreatedTimeCount"] = normalized_created_time_count
        return result

    window_start = latest_created_at.astimezone(UTC) if latest_created_at.tzinfo else latest_created_at.replace(tzinfo=UTC)
    result = sync_ai_phone_customers(
        db,
        view=normalized_view,
        mode="INCREMENTAL",
        page_size=page_size,
        max_pages=max_pages,
        page_concurrency=page_concurrency,
        detail_concurrency=detail_concurrency,
        basic_detail_limit=basic_detail_limit,
        follow_concurrency=follow_concurrency,
        follow_detail_limit=follow_detail_limit,
        detail_ttl_hours=detail_ttl_hours,
        window_start=window_start,
        window_end=window_end,
        deliver_to_crm=deliver_to_crm,
        operator_id=operator_id,
    )
    result["latestLocalCreatedAt"] = _to_iso(window_start)
    result["manualWindowMode"] = "LATEST_CREATED_AT"
    result["normalizedCreatedTimeCount"] = normalized_created_time_count
    return result


def run_ai_phone_customer_sync_with_log(
    db: Session,
    *,
    sync_type: str,
    payload: dict[str, Any],
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Run one manual AI phone customer sync and persist a detailed sync log."""
    started_at = _now()
    normalized_sync_type = str(sync_type or "INCREMENTAL").upper()
    request_payload = dict(payload)
    view = _normalize_customer_view(request_payload.get("view"))
    page_size = int(request_payload.get("pageSize") or 100)
    max_pages = int(request_payload.get("maxPages") or 200)
    page_concurrency = int(request_payload.get("pageConcurrency") or 5)
    detail_concurrency = int(request_payload.get("detailConcurrency") or 3)
    basic_detail_limit = int(request_payload.get("basicDetailLimit") or 0)
    follow_detail_limit = int(request_payload.get("followDetailLimit") or 0)
    try:
        if normalized_sync_type == "HISTORY_REPAIR":
            result = sync_ai_phone_customers(
                db,
                view=view,
                mode="CONSISTENCY",
                page_size=page_size,
                max_pages=max_pages,
                page_concurrency=page_concurrency,
                detail_concurrency=detail_concurrency,
                basic_detail_limit=basic_detail_limit,
                follow_detail_limit=follow_detail_limit,
                deliver_to_crm=False,
                operator_id=operator.id,
            )
            result["manualWindowMode"] = "HISTORY_REPAIR"
            result["latestLocalCreatedAt"] = None
        else:
            result = sync_ai_phone_customers_by_latest_created_time(
                db,
                view=view,
                page_size=page_size,
                max_pages=max_pages,
                page_concurrency=page_concurrency,
                detail_concurrency=detail_concurrency,
                basic_detail_limit=basic_detail_limit,
                follow_detail_limit=follow_detail_limit,
                deliver_to_crm=False,
                operator_id=operator.id,
            )
        _create_customer_sync_log(
            db,
            sync_type=normalized_sync_type,
            status="PARTIAL" if int(result.get("failedCount") or 0) else "SUCCESS",
            started_at=started_at,
            operator=operator,
            request_payload=request_payload,
            result=result,
            error_message=None,
        )
        return result
    except Exception as exc:
        _create_customer_sync_log(
            db,
            sync_type=normalized_sync_type,
            status="FAILED",
            started_at=started_at,
            operator=operator,
            request_payload=request_payload,
            result={},
            error_message=str(exc),
        )
        raise


def check_and_sync_ai_phone_customer_view_totals(
    db: Session,
    *,
    views: list[str] | None = None,
    page_size: int = 100,
    max_pages: int = 200,
    page_concurrency: int = 5,
    detail_concurrency: int = 3,
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Check third-party totals for customer lead views and sync mismatched views."""
    normalized_views = _normalize_customer_views(views)
    items: list[dict[str, Any]] = []
    synced_views: list[str] = []
    for view in normalized_views:
        third_party_total = _fetch_customer_view_total(view)
        local_total_before = _local_customer_view_total(db, view)
        needs_sync = third_party_total != local_total_before
        sync_result: dict[str, Any] | None = None
        local_total_after = local_total_before
        if needs_sync:
            sync_result = run_ai_phone_customer_sync_with_log(
                db,
                sync_type="CONSISTENCY_CHECK",
                payload={
                    "view": view,
                    "pageSize": page_size,
                    "maxPages": max_pages,
                    "pageConcurrency": page_concurrency,
                    "detailConcurrency": detail_concurrency,
                    "basicDetailLimit": 0,
                    "followDetailLimit": 0,
                },
                operator=operator,
            )
            local_total_after = _local_customer_view_total(db, view)
            synced_views.append(view)
        items.append(
            {
                "view": view,
                "thirdPartyTotal": third_party_total,
                "localTotalBefore": local_total_before,
                "localTotalAfter": local_total_after,
                "needsSync": needs_sync,
                "synced": sync_result is not None,
                "createdCount": int((sync_result or {}).get("createdCount") or 0),
                "updatedCount": int((sync_result or {}).get("updatedCount") or 0),
                "failedCount": int((sync_result or {}).get("failedCount") or 0),
                "remainingDiffCount": max(0, third_party_total - local_total_after),
                "totalCheckPassed": third_party_total == local_total_after,
                "totalCheckMessage": _customer_total_check_message(local_total_after, third_party_total, []),
            }
        )
    return {
        "items": items,
        "checkedCount": len(items),
        "syncedCount": len(synced_views),
        "syncedViews": synced_views,
        "totalCheckPassed": all(item["totalCheckPassed"] for item in items),
    }


def sync_one_ai_phone_customer_detail(customer_id: int) -> dict[str, Any]:
    """Synchronize basic and follow details for one AI phone customer."""
    basic_result = sync_customer_basic_detail_by_id(customer_id)
    follow_result = sync_customer_follow_detail_by_id(customer_id)
    return {
        "customerId": customer_id,
        "basicSynced": bool(basic_result.get("synced")),
        "basicFailed": bool(basic_result.get("failed")),
        "basicMessage": _text(basic_result.get("message")),
        "followSynced": bool(follow_result.get("synced")),
        "followFailed": bool(follow_result.get("failed")),
        "followMessage": _text(follow_result.get("message")),
        "followCreatedCount": int(follow_result.get("createdCount") or 0),
        "followUpdatedCount": int(follow_result.get("updatedCount") or 0),
    }


def run_ai_phone_customer_detail_repair_with_log(
    db: Session,
    *,
    payload: dict[str, Any],
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Batch repair missing AI phone customer details and persist a sync log."""
    started_at = _now()
    request_payload = dict(payload)
    limit = min(max(1, int(request_payload.get("limit") or 50)), 200)
    detail_concurrency = min(max(1, int(request_payload.get("detailConcurrency") or 3)), 10)
    detail_ttl_hours = max(1, int(request_payload.get("detailTtlHours") or 24))
    try:
        result = sync_ai_phone_customer_missing_details(
            db,
            limit=limit,
            detail_concurrency=detail_concurrency,
            detail_ttl_hours=detail_ttl_hours,
        )
        _create_customer_sync_log(
            db,
            sync_type="DETAIL_REPAIR",
            status="PARTIAL" if int(result.get("failedCount") or 0) else "SUCCESS",
            started_at=started_at,
            operator=operator,
            request_payload=request_payload,
            result=result,
            error_message=None,
        )
        return result
    except Exception as exc:
        _create_customer_sync_log(
            db,
            sync_type="DETAIL_REPAIR",
            status="FAILED",
            started_at=started_at,
            operator=operator,
            request_payload=request_payload,
            result={},
            error_message=str(exc),
        )
        raise


def sync_ai_phone_customer_missing_details(
    db: Session,
    *,
    limit: int = 50,
    detail_concurrency: int = 3,
    detail_ttl_hours: int = 24,
) -> dict[str, Any]:
    """Synchronize one batch of customers whose local details are missing or expired."""
    normalized_limit = min(max(1, limit), 200)
    basic_limit = max(1, normalized_limit // 2)
    follow_limit = max(1, normalized_limit - basic_limit)
    basic_targets = _detail_target_ids(
        db,
        AiPhoneCustomer.basic_detail_synced_at,
        AiPhoneCustomerBasicDetail.customer_id,
        [],
        basic_limit,
        detail_ttl_hours,
    )
    follow_targets = _detail_target_ids(
        db,
        AiPhoneCustomer.follow_detail_synced_at,
        AiPhoneCustomerFollowRecord.customer_id,
        [],
        follow_limit,
        detail_ttl_hours,
    )
    target_ids = list(dict.fromkeys(basic_targets + follow_targets))
    basic_result = sync_customer_basic_details(basic_targets, detail_concurrency)
    follow_result = sync_customer_follow_details(follow_targets, detail_concurrency)
    total_count = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.is_deleted.is_(False)).count()
    missing_counts = _customer_stats(db)
    failed_count = int(basic_result["failedCount"]) + int(follow_result["failedCount"])
    success_count = int(basic_result["successCount"]) + int(follow_result["successCount"])
    return {
        "mode": "DETAIL_REPAIR",
        "manualWindowMode": "DETAIL_REPAIR",
        "scannedCount": len(target_ids),
        "queuedCount": len(target_ids),
        "successCount": success_count,
        "failedCount": failed_count,
        "fetchedCount": len(target_ids),
        "createdCount": 0,
        "updatedCount": 0,
        "thirdPartyTotal": total_count,
        "localTotalBefore": total_count,
        "localTotalAfter": total_count,
        "remainingDiffCount": int(missing_counts["missingBasicDetailCount"]) + int(missing_counts["missingFollowDetailCount"]),
        "totalCheckPassed": failed_count == 0,
        "totalCheckMessage": (
            f"详情补齐完成，基础详情成功{basic_result['successCount']}条，跟进详情成功{follow_result['successCount']}条，"
            f"失败{failed_count}条，剩余缺失基础{missing_counts['missingBasicDetailCount']}条、跟进{missing_counts['missingFollowDetailCount']}条"
        ),
        "basicDetailTargetCount": len(basic_targets),
        "basicDetailSyncedCount": basic_result["successCount"],
        "basicDetailFailedCount": basic_result["failedCount"],
        "followDetailTargetCount": len(follow_targets),
        "followDetailSyncedCount": follow_result["successCount"],
        "followDetailFailedCount": follow_result["failedCount"],
        "hasMore": bool(missing_counts["missingBasicDetailCount"] or missing_counts["missingFollowDetailCount"]),
        "snapshot": {
            "basicDetail": basic_result,
            "followDetail": follow_result,
            "missingCounts": missing_counts,
        },
    }


def list_ai_phone_customer_sync_logs(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 10,
    sync_type: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    """List AI phone customer sync logs with pagination."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    query = db.query(AiPhoneCustomerSyncLog).filter(AiPhoneCustomerSyncLog.is_deleted.is_(False))
    if sync_type:
        query = query.filter(AiPhoneCustomerSyncLog.sync_type == sync_type)
    if status:
        query = query.filter(AiPhoneCustomerSyncLog.status == status)
    total = query.count()
    rows = (
        query.order_by(AiPhoneCustomerSyncLog.started_at.desc(), AiPhoneCustomerSyncLog.id.desc())
        .offset((normalized_page - 1) * normalized_page_size)
        .limit(normalized_page_size)
        .all()
    )
    return {
        "items": [_serialize_customer_sync_log(row) for row in rows],
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": total,
    }


def _create_customer_sync_log(
    db: Session,
    *,
    sync_type: str,
    status: str,
    started_at: datetime,
    operator: UnifiedUser,
    request_payload: dict[str, Any],
    result: dict[str, Any],
    error_message: str | None,
) -> AiPhoneCustomerSyncLog:
    """Create one AI phone customer sync log row."""
    finished_at = _now()
    summary_keys = (
        "mode",
        "manualWindowMode",
        "scannedCount",
        "queuedCount",
        "successCount",
        "failedCount",
        "fetchedCount",
        "createdCount",
        "updatedCount",
        "thirdPartyTotal",
        "localTotalBefore",
        "localTotalAfter",
        "remainingDiffCount",
        "totalCheckPassed",
        "totalCheckMessage",
        "pageFetchRequestedCount",
        "pageFetchSuccessCount",
        "pageFetchFailedCount",
        "hasMore",
    )
    row = AiPhoneCustomerSyncLog(
        sync_type=sync_type,
        trigger_type="MANUAL",
        status=status,
        operator_id=operator.id,
        operator_name=operator.real_name or operator.username,
        started_at=started_at,
        finished_at=finished_at,
        duration_ms=int((finished_at - started_at).total_seconds() * 1000),
        window_start=_to_datetime(result.get("windowStart")),
        window_end=_to_datetime(result.get("windowEnd")),
        latest_local_created_at=_to_datetime(result.get("latestLocalCreatedAt")),
        scanned_count=int(result.get("scannedCount") or 0),
        queued_count=int(result.get("queuedCount") or 0),
        success_count=int(result.get("successCount") or 0),
        failed_count=int(result.get("failedCount") or 0),
        fetched_count=int(result.get("fetchedCount") or 0),
        created_count=int(result.get("createdCount") or 0),
        updated_count=int(result.get("updatedCount") or 0),
        third_party_total=int(result.get("thirdPartyTotal") or 0),
        local_total_before=int(result.get("localTotalBefore") or 0),
        local_total_after=int(result.get("localTotalAfter") or 0),
        remaining_diff_count=int(result.get("remainingDiffCount") or 0),
        total_check_passed=bool(result.get("totalCheckPassed")),
        total_check_message=_text(result.get("totalCheckMessage")),
        page_fetch_requested_count=int(result.get("pageFetchRequestedCount") or 0),
        page_fetch_success_count=int(result.get("pageFetchSuccessCount") or 0),
        page_fetch_failed_count=int(result.get("pageFetchFailedCount") or 0),
        basic_detail_target_count=int(result.get("basicDetailTargetCount") or 0),
        basic_detail_synced_count=int(result.get("basicDetailSyncedCount") or 0),
        basic_detail_failed_count=int(result.get("basicDetailFailedCount") or 0),
        follow_detail_target_count=int(result.get("followDetailTargetCount") or 0),
        follow_detail_synced_count=int(result.get("followDetailSyncedCount") or 0),
        follow_detail_failed_count=int(result.get("followDetailFailedCount") or 0),
        has_more=bool(result.get("hasMore")),
        request_payload=request_payload,
        response_summary={key: result.get(key) for key in summary_keys if key in result},
        response_snapshot=result.get("snapshot") if isinstance(result.get("snapshot"), dict) else result,
        error_message=error_message,
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(row)
    db.flush()
    return row


def _serialize_customer_sync_log(row: AiPhoneCustomerSyncLog) -> dict[str, Any]:
    """Serialize one AI phone customer sync log row."""
    return {
        "id": row.id,
        "syncType": row.sync_type,
        "triggerType": row.trigger_type,
        "status": row.status,
        "operatorId": row.operator_id,
        "operatorName": row.operator_name,
        "startedAt": _to_iso(row.started_at),
        "finishedAt": _to_iso(row.finished_at),
        "durationMs": row.duration_ms,
        "windowStart": _to_iso(row.window_start),
        "windowEnd": _to_iso(row.window_end),
        "latestLocalCreatedAt": _to_iso(row.latest_local_created_at),
        "scannedCount": row.scanned_count,
        "queuedCount": row.queued_count,
        "successCount": row.success_count,
        "failedCount": row.failed_count,
        "fetchedCount": row.fetched_count,
        "createdCount": row.created_count,
        "updatedCount": row.updated_count,
        "thirdPartyTotal": row.third_party_total,
        "localTotalBefore": row.local_total_before,
        "localTotalAfter": row.local_total_after,
        "remainingDiffCount": row.remaining_diff_count,
        "totalCheckPassed": row.total_check_passed,
        "totalCheckMessage": row.total_check_message,
        "pageFetchRequestedCount": row.page_fetch_requested_count,
        "pageFetchSuccessCount": row.page_fetch_success_count,
        "pageFetchFailedCount": row.page_fetch_failed_count,
        "basicDetailTargetCount": row.basic_detail_target_count,
        "basicDetailSyncedCount": row.basic_detail_synced_count,
        "basicDetailFailedCount": row.basic_detail_failed_count,
        "followDetailTargetCount": row.follow_detail_target_count,
        "followDetailSyncedCount": row.follow_detail_synced_count,
        "followDetailFailedCount": row.follow_detail_failed_count,
        "hasMore": row.has_more,
        "requestPayload": row.request_payload,
        "responseSummary": row.response_summary,
        "responseSnapshot": row.response_snapshot,
        "errorMessage": row.error_message,
        "createdAt": _to_iso(row.created_at),
    }


def _fetch_customer_list_pages(*, view: str, page_size: int, max_pages: int, page_concurrency: int) -> dict[str, Any]:
    """Fetch AI phone customer list pages concurrently with per-page failure capture."""
    normalized_view = _normalize_customer_view(view)
    first_page = _fetch_customer_list_page(normalized_view, 1, page_size)
    first_items = first_page["items"]
    total = int(first_page.get("total") or 0)
    if max_pages <= 1:
        return {
            "items": first_items,
            "total": total,
            "requestedPageCount": 1,
            "successPageCount": 1,
            "failedItems": [],
            "hasMore": bool(total and len(first_items) < total),
        }

    if total > 0:
        total_pages = max(1, (total + page_size - 1) // page_size)
    else:
        total_pages = max_pages if len(first_items) >= page_size else 1
    last_page = min(max_pages, total_pages)
    page_numbers = list(range(2, last_page + 1))
    max_workers = min(max(1, int(page_concurrency)), 10, max(1, len(page_numbers)))
    page_results: dict[int, list[dict[str, Any]]] = {1: first_items}
    failed_items: list[dict[str, Any]] = []

    if page_numbers:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(_fetch_customer_list_page, normalized_view, page_no, page_size): page_no for page_no in page_numbers}
            for future in as_completed(futures):
                page_no = futures[future]
                try:
                    result = future.result()
                    page_results[page_no] = result["items"]
                    total = max(total, int(result.get("total") or 0))
                except Exception as exc:
                    failed_items.append({"pageNo": page_no, "message": str(exc)})

    items: list[dict[str, Any]] = []
    for page_no in sorted(page_results):
        items.extend(page_results[page_no])
    has_more = bool(failed_items)
    if total and len(items) < total and last_page >= max_pages:
        has_more = True
    if total and last_page < ((total + page_size - 1) // page_size):
        has_more = True
    return {
        "items": items,
        "total": total,
        "requestedPageCount": 1 + len(page_numbers),
        "successPageCount": len(page_results),
        "failedItems": failed_items,
        "hasMore": has_more,
    }


def _normalize_customer_views(values: list[str] | None) -> list[str]:
    """Normalize a list of customer lead views, preserving the default menu order."""
    default_views = ["pending", "assigned", "pool"]
    if not values:
        return default_views
    normalized = []
    for value in values:
        view = _normalize_customer_view(value)
        if view not in normalized:
            normalized.append(view)
    return normalized or default_views


def _fetch_customer_view_total(view: str) -> int:
    """Fetch only the first page of one third-party customer view to read total count."""
    result = _fetch_customer_list_page(_normalize_customer_view(view), 1, 1)
    return int(result.get("total") or len(result.get("items") or []))


def _local_customer_view_total(db: Session, view: str) -> int:
    """Return local customer count for one AI customer lead menu view."""
    normalized_view = _normalize_customer_view(view)
    query = (
        db.query(AiPhoneCustomerLead)
        .join(AiPhoneCustomer, AiPhoneCustomer.id == AiPhoneCustomerLead.ai_customer_id)
        .filter(AiPhoneCustomer.is_deleted.is_(False), AiPhoneCustomerLead.is_deleted.is_(False))
    )
    if normalized_view == "assigned":
        query = query.filter(AiPhoneCustomerLead.lead_status == "ASSIGNED")
    elif normalized_view == "pool":
        query = query.filter(AiPhoneCustomerLead.in_public_pool.is_(True))
    else:
        query = query.filter(AiPhoneCustomerLead.lead_status == "PENDING")
    return int(query.count())


def _fetch_customer_list_page(view: str, page_no: int, page_size: int) -> dict[str, Any]:
    """Fetch one AI phone customer list page for the specified lead view."""
    client = AiPhoneClient()
    normalized_view = _normalize_customer_view(view)
    if normalized_view == "assigned":
        return client.list_assigned_customers(page_no, page_size)
    if normalized_view == "pool":
        return client.list_public_customers(page_no, page_size)
    return client.list_pending_customers(page_no, page_size)


def _customer_total_check_message(local_total: int, third_party_total: int, page_failed_items: list[dict[str, Any]]) -> str:
    """Return a human-readable customer total check result."""
    if page_failed_items:
        return f"同步分页存在失败，本地客户{local_total}条，三方客户{third_party_total}条，请重试同步"
    if not third_party_total:
        return f"未获取到三方总数，本地客户{local_total}条"
    if local_total >= third_party_total:
        return f"校验通过，本地客户{local_total}条，三方客户{third_party_total}条"
    return f"校验未完全通过，本地客户{local_total}条，三方客户{third_party_total}条，差异{third_party_total - local_total}条"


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
    basic_info = basic_info if isinstance(basic_info, dict) else {}
    channel = basic_info.get("channel") if isinstance(basic_info, dict) and isinstance(basic_info.get("channel"), dict) else {}
    local_channel = _resolve_customer_channel(row, channel)
    groups = basic_info.get("groups") if isinstance(basic_info, dict) and isinstance(basic_info.get("groups"), list) else []
    tags = basic_info.get("tags") if isinstance(basic_info, dict) and isinstance(basic_info.get("tags"), list) else row.tags or []
    return {
        "customerName": _text(_first_value(basic_info, "name", "customerName")) or row.customer_name,
        "customerPhone": _text(_first_value(basic_info, "mobile", "phone", "customerPhone")) or row.customer_phone,
        "wechat": _text(_first_value(basic_info, "weixin", "wechat", "wechatNo")),
        "source": (local_channel.channel_name if local_channel else None) or _text(_first_value(channel, "channelName")) or row.source,
        "sourceCode": (local_channel.channel_code if local_channel else None) or _text(_first_value(channel, "channelCode")) or None,
        "channelType": _customer_channel_type_label(local_channel.channel_type if local_channel else _first_value(channel, "channelType")),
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
    stats = stats if isinstance(stats, list) else []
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


def _resolve_customer_channel(row: AiPhoneCustomer, channel: dict[str, Any]) -> AiPhoneCustomerChannel | None:
    """Resolve cached channel metadata for one AI phone customer."""
    raw_payload = row.raw_payload if isinstance(row.raw_payload, dict) else {}
    external_id = _text(_first_value(channel, "channelId", "channelCode", "autoId", "id")) or _text(
        _first_value(raw_payload, "channelId", "channelCode")
    )
    channel_name = _text(_first_value(channel, "channelName", "name")) or _text(_first_value(raw_payload, "channelName")) or row.source
    db = Session.object_session(row)
    if db is None:
        return None
    query = db.query(AiPhoneCustomerChannel).filter(AiPhoneCustomerChannel.is_deleted.is_(False))
    if external_id:
        matched = query.filter(AiPhoneCustomerChannel.external_id == external_id).first()
        if matched is not None:
            return matched
    if channel_name:
        return query.filter(AiPhoneCustomerChannel.channel_name == channel_name).first()
    return None


def _customer_channel_type_label(value: Any) -> str | None:
    """Return Chinese label for an AI phone customer channel type."""
    raw_value = _text(value)
    if not raw_value:
        return None
    mapping = {
        "0": "系统渠道",
        "1": "自定义渠道",
        "2": "导入渠道",
        "3": "外部渠道",
        "SYSTEM": "系统渠道",
        "CUSTOM": "自定义渠道",
        "IMPORT": "导入渠道",
        "EXTERNAL": "外部渠道",
    }
    return mapping.get(raw_value.upper(), raw_value)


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


def _fill_customer_row(row: AiPhoneCustomer, item: dict[str, Any], synced_at: datetime, *, view: str = "pending") -> None:
    """Fill one customer ORM row from third-party payload."""
    normalized_view = _normalize_customer_view(view)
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
    row.assigned_at = _to_customer_list_datetime(_first_value(item, "assignTime", "assignedAt", "distributionTime"))
    if normalized_view in {"pending", "pool"}:
        row.local_user_id = None
        row.employee_external_id = None
        row.employee_name = None
        row.assigned_at = None
    row.third_created_at = _customer_business_time(item)
    row.raw_payload = item
    row.last_synced_at = synced_at
    row.updated_by = 1


def _normalize_customer_view(value: Any) -> str:
    """Normalize customer lead view for three third-party list categories."""
    text = str(value or "pending").strip().lower()
    if text in {"assigned", "pool", "pending"}:
        return text
    return "pending"


def _sync_customer_lead_states(
    db: Session,
    customer_ids: list[int],
    view: str,
    operator_id: int | None,
    synced_at: datetime,
) -> None:
    """Align local lead business states with the authoritative third-party customer view."""
    normalized_view = _normalize_customer_view(view)
    rows = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.id.in_(customer_ids or [-1])).all()
    if not rows:
        return
    leads = {
        row.ai_customer_id: row
        for row in db.query(AiPhoneCustomerLead)
        .filter(
            AiPhoneCustomerLead.ai_customer_id.in_([item.id for item in rows]),
            AiPhoneCustomerLead.is_deleted.is_(False),
        )
        .all()
    }
    for customer in rows:
        lead = leads.get(customer.id)
        if lead is None:
            lead = AiPhoneCustomerLead(
                ai_customer_id=customer.id,
                created_by=operator_id,
                updated_by=operator_id,
            )
            db.add(lead)
            db.flush()
            lead.lead_no = lead.lead_no or f"AICL{lead.id:08d}"
            leads[customer.id] = lead
        lead.updated_by = operator_id
        if normalized_view == "assigned":
            lead.owner_id = customer.local_user_id
            lead.owner_name = customer.employee_name
            lead.assigned_at = customer.assigned_at or lead.assigned_at or synced_at
            lead.in_public_pool = False
            lead.lead_status = "ASSIGNED"
            lead.recycled_at = None
            lead.recycled_by = None
            lead.recycle_reason = None
        elif normalized_view == "pool":
            lead.owner_id = None
            lead.owner_name = None
            lead.assigned_at = None
            lead.in_public_pool = True
            lead.lead_status = "PUBLIC"
            lead.recycled_at = lead.recycled_at or synced_at
            lead.recycled_by = lead.recycled_by or operator_id
        else:
            lead.owner_id = None
            lead.owner_name = None
            lead.assigned_at = None
            lead.in_public_pool = False
            lead.lead_status = "PENDING"
            lead.recycled_at = None
            lead.recycled_by = None
            lead.recycle_reason = None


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


def _customer_stats(db: Session, current_user: UnifiedUser | None = None) -> dict[str, int]:
    """Return customer summary stats."""
    base_query = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.is_deleted.is_(False))
    base_query = _apply_ai_phone_customer_scope(base_query, db, current_user)
    total = base_query.count()
    missing_basic = base_query.filter(AiPhoneCustomer.basic_detail_synced_at.is_(None)).count()
    missing_follow = base_query.filter(AiPhoneCustomer.follow_detail_synced_at.is_(None)).count()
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
    return _customer_created_time(item)


def _customer_created_time(item: dict[str, Any]) -> datetime | None:
    """Return the third-party customer created timestamp."""
    return _to_customer_list_datetime(_first_value(item, "createTime", "createdAt", "createdTime", "createDate", "createdDate"))


def _normalize_local_customer_business_times(db: Session) -> int:
    """Backfill local customer business timestamps from cached third-party payloads."""
    rows = (
        db.query(AiPhoneCustomer)
        .filter(AiPhoneCustomer.is_deleted.is_(False), AiPhoneCustomer.raw_payload.is_not(None))
        .all()
    )
    lead_map = {
        row.ai_customer_id: row
        for row in db.query(AiPhoneCustomerLead)
        .filter(AiPhoneCustomerLead.is_deleted.is_(False))
        .all()
    }
    changed = 0
    for row in rows:
        payload = row.raw_payload if isinstance(row.raw_payload, dict) else {}
        created_at = _customer_created_time(payload)
        if created_at is not None and row.third_created_at != created_at:
            row.third_created_at = created_at
            changed += 1
        assigned_at = _to_customer_list_datetime(_first_value(payload, "assignTime", "assignedAt", "distributionTime"))
        if assigned_at is not None and row.assigned_at != assigned_at:
            row.assigned_at = assigned_at
            changed += 1
        lead = lead_map.get(row.id)
        if (
            assigned_at is not None
            and lead is not None
            and lead.lead_status == "ASSIGNED"
            and not lead.in_public_pool
            and lead.assigned_at != assigned_at
        ):
            lead.assigned_at = assigned_at
            changed += 1
    if changed:
        db.flush()
    return changed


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


def _to_customer_list_datetime(value: Any) -> datetime | None:
    """Parse AI customer list business time as China local time."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        text = value.replace(tzinfo=None).isoformat(sep=" ")
    else:
        text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        parsed = _to_datetime(int(text))
        return parsed.astimezone(AI_PHONE_CUSTOMER_TIMEZONE) if parsed else None
    normalized = text.replace("T", " ").strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1]
    if "+" in normalized[10:] or normalized[10:].rfind("-") > 0:
        normalized = normalized.replace("+00:00", "").replace("-00:00", "")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        for pattern in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
            try:
                parsed = datetime.strptime(normalized, pattern)
                break
            except ValueError:
                parsed = None
        if parsed is None:
            return None
    return parsed.replace(tzinfo=AI_PHONE_CUSTOMER_TIMEZONE)


def _to_iso(value: datetime | None) -> str | None:
    """Serialize datetime into ISO string."""
    return value.isoformat() if value else None


def _customer_detail_needs_refresh(customer: AiPhoneCustomer) -> bool:
    """Return whether customer details are missing or stale."""
    expired_before = _now() - timedelta(hours=AI_PHONE_CUSTOMER_DETAIL_TTL_HOURS)
    return _datetime_expired(customer.basic_detail_synced_at, expired_before) or _datetime_expired(
        customer.follow_detail_synced_at,
        expired_before,
    )


def _datetime_expired(value: datetime | None, expired_before: datetime) -> bool:
    """Return whether a datetime is missing or older than the expire boundary."""
    if value is None:
        return True
    normalized_value = value if value.tzinfo else value.replace(tzinfo=UTC)
    return normalized_value < expired_before


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)
