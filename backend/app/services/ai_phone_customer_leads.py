from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import String, and_, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.ai_phone import (
    AiPhoneCustomer,
    AiPhoneCustomerChannel,
    AiPhoneEmployee,
    AiPhoneCustomerField,
    AiPhoneCustomerFollowRecord,
    AiPhoneCustomerLead,
    AiPhoneCustomerLifecycleGroup,
    AiPhoneCustomerTag,
)
from app.models.auth import UnifiedUser
from app.services.ai_phone import AiPhoneClient, _normalize_mobile
from app.services.ai_phone_customers import get_ai_phone_customer_detail, _json_array_text_ilike, _parse_datetime, _to_iso, serialize_ai_phone_customer, sync_ai_phone_customers
from app.services.ai_phone_customers import _fill_customer_row as fill_customer_row
from app.services.data_scope import resolve_operation_data_scope


AI_PHONE_CUSTOMER_LEAD_SCOPE_PERMISSION = "crm:ai-customer-lead:view"
AI_PHONE_CUSTOMER_LEAD_SCOPE_FALLBACK_MODULE = "crm:ai-customer-lead:view"


VALID_VIEWS = {"pending", "assigned", "pool"}


def list_ai_phone_customer_lead_owner_options(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 100,
    keyword: str | None = None,
) -> dict[str, Any]:
    """Return owner filter options from cached employees or customer snapshots."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    search_keyword = (keyword or "").strip()
    has_employee_cache = (
        db.query(AiPhoneEmployee.id)
        .filter(AiPhoneEmployee.is_deleted.is_(False))
        .first()
        is not None
    )
    if has_employee_cache:
        from app.services.ai_phone import list_local_enterprise_users

        return list_local_enterprise_users(
            db,
            page=normalized_page,
            page_size=normalized_page_size,
            keyword=search_keyword or None,
        )

    query = (
        db.query(
            AiPhoneCustomer.employee_external_id.label("employee_id"),
            func.max(AiPhoneCustomer.employee_name).label("employee_name"),
            func.max(AiPhoneCustomer.department_name).label("department_name"),
        )
        .filter(
            AiPhoneCustomer.is_deleted.is_(False),
            AiPhoneCustomer.employee_external_id.isnot(None),
            AiPhoneCustomer.employee_external_id != "",
        )
        .group_by(AiPhoneCustomer.employee_external_id)
    )
    if search_keyword:
        pattern = f"%{search_keyword}%"
        query = query.having(
            or_(
                AiPhoneCustomer.employee_external_id.ilike(pattern),
                func.max(AiPhoneCustomer.employee_name).ilike(pattern),
                func.max(AiPhoneCustomer.department_name).ilike(pattern),
            )
        )

    total = query.count()
    rows = (
        query.order_by(func.max(AiPhoneCustomer.employee_name).asc(), AiPhoneCustomer.employee_external_id.asc())
        .offset((normalized_page - 1) * normalized_page_size)
        .limit(normalized_page_size)
        .all()
    )
    return {
        "items": [
            {
                "externalId": row.employee_id,
                "employeeId": row.employee_id,
                "employeeName": row.employee_name or row.employee_id,
                "appAccount": None,
                "appNickName": None,
                "mobile": None,
                "department": row.department_name,
                "position": None,
                "status": "ACTIVE",
                "statusText": "正常",
                "localUser": None,
                "bindStatus": "UNBOUND",
                "bindReason": "来源于AI手机客户快照",
                "lastSyncedAt": None,
            }
            for row in rows
        ],
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": total,
    }


def get_ai_phone_customer_lead_detail_by_phone(
    db: Session,
    phone: str | None,
    current_user: UnifiedUser | None = None,
) -> dict[str, Any]:
    """Match one AI phone customer lead by phone and return its detail."""
    normalized_phone = _normalize_mobile(phone)
    if not normalized_phone:
        return {"matched": False, "matchedCount": 0, "detail": None, "lead": None}
    query = (
        db.query(AiPhoneCustomer, AiPhoneCustomerLead)
        .join(
            AiPhoneCustomerLead,
            and_(
                AiPhoneCustomerLead.ai_customer_id == AiPhoneCustomer.id,
                AiPhoneCustomerLead.is_deleted.is_(False),
            ),
        )
        .filter(
            AiPhoneCustomer.is_deleted.is_(False),
            AiPhoneCustomer.normalized_phone == normalized_phone,
        )
    )
    query = _apply_ai_phone_customer_lead_scope(query, db, current_user=current_user)
    matched_count = query.count()
    row = (
        query.order_by(
            AiPhoneCustomer.third_created_at.desc().nullslast(),
            AiPhoneCustomer.last_synced_at.desc().nullslast(),
            AiPhoneCustomer.id.desc(),
        )
        .first()
    )
    if row is None:
        return {"matched": False, "matchedCount": 0, "detail": None, "lead": None}
    customer, lead = row
    return {
        "matched": True,
        "matchedCount": matched_count,
        "detail": get_ai_phone_customer_detail(db, customer.id),
        "lead": serialize_ai_phone_customer_lead(db, customer, lead),
    }


def list_ai_phone_customer_leads(
    db: Session,
    current_user: UnifiedUser,
    *,
    view: str = "pending",
    keyword: str | None = None,
    department_external_id: str | None = None,
    customer_status: str | None = None,
    tag: str | None = None,
    interest_item: str | None = None,
    source: str | None = None,
    sources: list[str] | None = None,
    owner_employee_id: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    recycled_start_time: str | None = None,
    recycled_end_time: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    """List AI phone customer leads from local cache and business state table."""
    normalized_view = view if view in VALID_VIEWS else "pending"
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    query = (
        db.query(AiPhoneCustomer, AiPhoneCustomerLead)
        .join(
            AiPhoneCustomerLead,
            and_(
                AiPhoneCustomerLead.ai_customer_id == AiPhoneCustomer.id,
                AiPhoneCustomerLead.is_deleted.is_(False),
            ),
        )
        .filter(AiPhoneCustomer.is_deleted.is_(False))
    )
    query = _apply_ai_phone_customer_lead_scope(query, db, current_user=current_user)
    query = _apply_view_filter(query, normalized_view)
    query = _apply_common_filters(
        query,
        keyword=keyword,
        department_external_id=department_external_id,
        customer_status=customer_status,
        tag=tag,
        interest_item=interest_item,
        source=source,
        sources=sources,
        owner_employee_id=owner_employee_id,
        start_time=start_time,
        end_time=end_time,
        recycled_start_time=recycled_start_time,
        recycled_end_time=recycled_end_time,
    )
    total = query.count()
    rows = (
        query.order_by(
            AiPhoneCustomerLead.recycled_at.desc().nullslast()
            if normalized_view == "pool"
            else AiPhoneCustomer.third_created_at.desc().nullslast(),
            AiPhoneCustomer.id.desc(),
        )
        .offset((normalized_page - 1) * normalized_page_size)
        .limit(normalized_page_size)
        .all()
    )
    return {
        "items": [serialize_ai_phone_customer_lead(db, customer, lead) for customer, lead in rows],
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": total,
        "stats": _lead_stats(db, current_user),
    }


def _apply_ai_phone_customer_lead_scope(query: Any, db: Session, current_user: UnifiedUser | None) -> Any:
    """Apply related-user data scope to AI phone customer lead queries."""
    if current_user is None:
        return query
    _, visible_user_ids = _get_ai_phone_customer_lead_scope_user_ids(db, current_user)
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
            AiPhoneCustomerLead.owner_id.in_(sorted_ids),
            AiPhoneCustomerLead.assigned_by.in_(sorted_ids),
            AiPhoneCustomerLead.claimed_by.in_(sorted_ids),
            AiPhoneCustomerLead.recycled_by.in_(sorted_ids),
            AiPhoneCustomerLead.created_by.in_(sorted_ids),
        )
    )


def _get_ai_phone_customer_lead_scope_user_ids(db: Session, current_user: UnifiedUser) -> tuple[dict[str, Any], set[int] | None]:
    """Resolve visible user ids for AI phone customer lead pages from the view permission scope."""
    scope = resolve_operation_data_scope(
        db,
        current_user,
        AI_PHONE_CUSTOMER_LEAD_SCOPE_PERMISSION,
        AI_PHONE_CUSTOMER_LEAD_SCOPE_FALLBACK_MODULE,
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


def assign_ai_phone_customer_leads(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Assign AI phone customer leads to one backend user."""
    customer_ids = _payload_customer_ids(payload)
    view = _payload_view(payload)
    owner_id = _int_value(payload.get("ownerId"))
    reason = str(payload.get("reason") or "").strip() or "手动分配"
    if not owner_id:
        raise AppError("AI-PHONE-LEAD-ASSIGN-OWNER-001", "请选择负责人", 400)
    owner = db.query(UnifiedUser).filter(UnifiedUser.id == owner_id, UnifiedUser.is_deleted.is_(False)).first()
    if owner is None:
        raise AppError("AI-PHONE-LEAD-ASSIGN-OWNER-404", "负责人不存在", 404)
    follow_user_id = _third_party_follow_user_id(db, owner.id)
    customers = _customers_by_ids(db, customer_ids)
    external_customer_ids = _external_customer_ids(customers)
    client = AiPhoneClient()
    if view == "assigned":
        remote_response = client.reassign_assigned_customers_to_user(external_customer_ids, follow_user_id)
    elif view == "pool":
        remote_response = client.reassign_public_customers_to_user(external_customer_ids, follow_user_id)
    else:
        remote_response = client.assign_pending_customers_to_user(external_customer_ids, follow_user_id)

    now = _now()
    assigned_count = 0
    for customer in customers:
        lead = ensure_ai_phone_customer_lead(db, customer, current_user.id)
        previous_owner_id = lead.owner_id
        lead.owner_id = owner.id
        lead.owner_name = owner.real_name or owner.username
        lead.assigned_at = now
        lead.assigned_by = current_user.id
        lead.in_public_pool = False
        lead.lead_status = "ASSIGNED"
        lead.updated_by = current_user.id
        lead.remark = reason
        assigned_count += 1
        _touch_customer_assignment(customer, owner, now)
        db.flush()
        _ensure_lead_no(lead)
        _record_business_change(
            "分配",
            customer,
            {
                "fromOwnerId": previous_owner_id,
                "toOwnerId": owner.id,
                "reason": reason,
            },
        )
    _sync_customer_view_after_write(db, "assigned", current_user.id)
    set_audit_target("ai_phone_customer_lead", None, "AI手机客户线索批量分配")
    set_audit_content(f"批量分配AI手机客户线索 {assigned_count} 条给【{owner.real_name or owner.username}】")
    set_audit_diff({"customerIds": customer_ids, "thirdPartyCustomerIds": external_customer_ids, "view": view, "ownerId": owner.id, "followUserId": follow_user_id, "assignedCount": assigned_count, "reason": reason, "remoteResponse": _compact_remote_response(remote_response)})
    return {"assignedCount": assigned_count}


def recycle_ai_phone_customer_leads(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Recycle AI phone customer leads into public pool."""
    customer_ids = _payload_customer_ids(payload)
    view = _payload_view(payload)
    reason = str(payload.get("reason") or "").strip() or "手动回收至公海"
    if view == "pool":
        raise AppError("AI-PHONE-LEAD-RECYCLE-VIEW-001", "公海池客户无需回收", 400)
    customers = _customers_by_ids(db, customer_ids)
    external_customer_ids = _external_customer_ids(customers)
    client = AiPhoneClient()
    remote_response = (
        client.recycle_assigned_customers_to_public(external_customer_ids, reason)
        if view == "assigned"
        else client.recycle_pending_customers_to_public(external_customer_ids, reason)
    )
    now = _now()
    recycled_count = 0
    for customer in customers:
        lead = ensure_ai_phone_customer_lead(db, customer, current_user.id)
        previous_owner_id = lead.owner_id
        lead.owner_id = None
        lead.owner_name = None
        lead.in_public_pool = True
        lead.lead_status = "PUBLIC"
        lead.recycled_at = now
        lead.recycled_by = current_user.id
        lead.recycle_reason = reason
        lead.updated_by = current_user.id
        customer.local_user_id = None
        customer.employee_name = None
        customer.assigned_at = None
        db.flush()
        _ensure_lead_no(lead)
        recycled_count += 1
        _record_business_change(
            "回收至公海",
            customer,
            {"fromOwnerId": previous_owner_id, "reason": reason},
        )
    _sync_customer_view_after_write(db, "pool", current_user.id)
    set_audit_target("ai_phone_customer_lead", None, "AI手机客户线索批量回收")
    set_audit_content(f"批量回收AI手机客户线索 {recycled_count} 条至公海池")
    set_audit_diff({"customerIds": customer_ids, "thirdPartyCustomerIds": external_customer_ids, "view": view, "recycledCount": recycled_count, "reason": reason, "remoteResponse": _compact_remote_response(remote_response)})
    return {"recycledCount": recycled_count}


def claim_ai_phone_customer_leads(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Claim public-pool AI phone customer leads with row-level conflict checks."""
    customer_ids = _payload_customer_ids(payload)
    follow_user_id = _third_party_follow_user_id(db, current_user.id)
    now = _now()
    eligible_items: list[tuple[AiPhoneCustomer, AiPhoneCustomerLead]] = []
    failed_items: list[dict[str, Any]] = []
    customers = {customer.id: customer for customer in _customers_by_ids(db, customer_ids)}
    for customer_id in customer_ids:
        customer = (
            db.query(AiPhoneCustomer)
            .filter(AiPhoneCustomer.id == customer_id, AiPhoneCustomer.is_deleted.is_(False))
            .with_for_update()
            .first()
        ) or customers.get(customer_id)
        if customer is None:
            failed_items.append({"customerId": customer_id, "reason": "AI客户不存在"})
            continue
        lead = (
            db.query(AiPhoneCustomerLead)
            .filter(
                AiPhoneCustomerLead.ai_customer_id == customer_id,
                AiPhoneCustomerLead.is_deleted.is_(False),
            )
            .with_for_update()
            .first()
        )
        if lead is None:
            lead = ensure_ai_phone_customer_lead(db, customer, current_user.id)
        if lead.owner_id or customer.local_user_id:
            failed_items.append({"customerId": customer_id, "customerName": customer.customer_name, "reason": "客户线索已被其他成员领取或已不在公海池"})
            continue
        eligible_items.append((customer, lead))
    if not eligible_items:
        set_audit_target("ai_phone_customer_lead", None, "AI手机客户线索批量领取")
        set_audit_content(f"从AI手机客户公海批量领取：成功 0 条，失败 {len(failed_items)} 条")
        set_audit_diff({"customerIds": customer_ids, "claimedCount": 0, "failedCount": len(failed_items), "failedItems": failed_items})
        return {"claimedCount": 0, "failedCount": len(failed_items), "failedItems": failed_items}
    eligible_customers = [item[0] for item in eligible_items]
    external_customer_ids = _external_customer_ids(eligible_customers)
    remote_response = AiPhoneClient().reassign_public_customers_to_user(external_customer_ids, follow_user_id)
    claimed_count = 0
    for customer, lead in eligible_items:
        lead.owner_id = current_user.id
        lead.owner_name = current_user.real_name or current_user.username
        lead.assigned_at = now
        lead.assigned_by = current_user.id
        lead.claimed_at = now
        lead.claimed_by = current_user.id
        lead.claim_count = (lead.claim_count or 0) + 1
        lead.in_public_pool = False
        lead.lead_status = "ASSIGNED"
        lead.updated_by = current_user.id
        _touch_customer_assignment(customer, current_user, now)
        claimed_count += 1
        _record_business_change("领取", customer, {"toOwnerId": current_user.id})
    _sync_customer_view_after_write(db, "assigned", current_user.id)
    set_audit_target("ai_phone_customer_lead", None, "AI手机客户线索批量领取")
    set_audit_content(f"从AI手机客户公海批量领取：成功 {claimed_count} 条，失败 {len(failed_items)} 条")
    set_audit_diff({"customerIds": customer_ids, "thirdPartyCustomerIds": external_customer_ids, "followUserId": follow_user_id, "claimedCount": claimed_count, "failedCount": len(failed_items), "failedItems": failed_items, "remoteResponse": _compact_remote_response(remote_response)})
    return {"claimedCount": claimed_count, "failedCount": len(failed_items), "failedItems": failed_items}


def create_ai_phone_pending_customer(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Create one pending AI phone customer remotely and sync it into local cache."""
    request_payload = _build_remote_create_payload(db, payload)
    response = AiPhoneClient().create_customer(request_payload)
    sync_result = _refresh_pending_customers_by_mobile(db, [request_payload["mobile"]], operator_id=current_user.id)
    created_customer = sync_result["items"][0] if sync_result["items"] else None
    result = {
        "remoteResponse": response.get("data") if isinstance(response.get("data"), dict) else response.get("data"),
        "createdCustomer": created_customer,
        "localSyncedCount": sync_result["syncedCount"],
    }
    set_audit_target("ai_phone_customer_lead", created_customer.get("id") if isinstance(created_customer, dict) else None, "AI手机待分配客户")
    set_audit_content(f"单个创建AI手机待分配客户【{request_payload['name']} - {request_payload['mobile']}】")
    set_audit_diff({"request": request_payload, "result": result})
    return result


def import_ai_phone_pending_customers(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Submit one remote import task for pending AI phone customers."""
    file_url = str(payload.get("fileUrl") or "").strip()
    if not file_url:
        raise AppError("AI-PHONE-CUSTOMER-IMPORT-FILE-001", "请先上传导入文件", 400)
    response = AiPhoneClient().import_customers_from_excel(file_url)
    data = response.get("data") if isinstance(response.get("data"), dict) else {}
    result = {
        "submitted": bool(data or response.get("success")),
        "fileUrl": file_url,
        "importTaskId": data.get("importTaskId") if isinstance(data, dict) else None,
        "message": "客资导入任务已提交，请查看导入历史记录",
    }
    set_audit_target("ai_phone_customer_import", None, "AI手机待分配客户批量导入")
    set_audit_content("提交AI手机待分配客户批量导入任务")
    set_audit_diff({"fileUrl": file_url, "response": data or response})
    return result


def update_ai_phone_customer_lead(db: Session, customer_id: int, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Update one AI phone customer through the third-party API and refresh local cache."""
    view = _payload_view(payload)
    customer = _customer_by_id(db, customer_id)
    external_customer_id = _external_customer_ids([customer])[0]
    request_payload = _build_customer_basic_update_payload(db, customer, payload)
    remote_response = AiPhoneClient().update_assigned_customer_basic_info(request_payload)
    _sync_customer_view_after_write(db, view, current_user.id)
    set_audit_target("ai_phone_customer_lead", customer.id, customer.customer_name or "AI手机客户线索")
    set_audit_content(f"编辑AI手机客户线索【{customer.customer_name or customer.external_id}】")
    set_audit_diff(
        {
            "customerId": customer.id,
            "thirdPartyCustomerId": external_customer_id,
            "view": view,
            "request": request_payload,
            "remoteResponse": _compact_remote_response(remote_response),
        }
    )
    return {"updated": True, "customerId": customer.id}


def delete_ai_phone_customer_leads(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Delete pending or public-pool AI phone customers remotely and mark local cache rows deleted."""
    view = _payload_view(payload)
    if view == "assigned":
        raise AppError("AI-PHONE-LEAD-DELETE-VIEW-001", "已分配客户暂不支持删除，请先回收至公海或在AI后台处理", 400)
    customer_ids = _payload_customer_ids(payload)
    customers = _customers_by_ids(db, customer_ids)
    external_customer_ids = _external_customer_ids(customers)
    remote_response = AiPhoneClient().delete_pending_or_public_customers(external_customer_ids)
    now = _now()
    for customer in customers:
        customer.is_deleted = True
        customer.updated_by = current_user.id
        lead = (
            db.query(AiPhoneCustomerLead)
            .filter(AiPhoneCustomerLead.ai_customer_id == customer.id, AiPhoneCustomerLead.is_deleted.is_(False))
            .first()
        )
        if lead is not None:
            lead.is_deleted = True
            lead.updated_by = current_user.id
            lead.remark = f"删除于{now.isoformat()}"
    db.flush()
    set_audit_target("ai_phone_customer_lead", None, "AI手机客户线索删除")
    set_audit_content(f"删除AI手机{('公海池' if view == 'pool' else '待分配')}客户 {len(customers)} 条")
    set_audit_diff(
        {
            "customerIds": customer_ids,
            "thirdPartyCustomerIds": external_customer_ids,
            "view": view,
            "deletedCount": len(customers),
            "remoteResponse": _compact_remote_response(remote_response),
        }
    )
    return {"deletedCount": len(customers)}


def list_ai_phone_pending_customer_import_histories(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 10,
    detail_page: int = 1,
    detail_page_size: int = 10,
    import_task_id: str | None = None,
) -> dict[str, Any]:
    """Return remote import histories for AI phone pending customers."""
    del db
    client = AiPhoneClient()
    history_result = client.list_customer_import_tasks(page=page, page_size=page_size)
    items = [_serialize_import_task(item) for item in history_result["items"]]
    detail = None
    if import_task_id:
        detail_result = client.list_customer_import_task_records(
            import_task_id=import_task_id,
            page=detail_page,
            page_size=detail_page_size,
            is_success=0,
        )
        detail = {
            "items": [_serialize_import_record(item) for item in detail_result["items"]],
            "page": detail_page,
            "pageSize": detail_page_size,
            "total": detail_result["total"],
            "importTaskId": str(import_task_id),
        }
    set_audit_target("ai_phone_customer_import", None, "AI手机待分配客户导入历史")
    set_audit_content(f"查看AI手机待分配客户导入历史，共{history_result['total']}条")
    return {
        "items": items,
        "page": page,
        "pageSize": page_size,
        "total": history_result["total"],
        "detail": detail,
    }


def list_ai_phone_pending_customer_form_options(db: Session) -> dict[str, Any]:
    """Return cached options used by pending-customer create and import forms."""
    channels = (
        db.query(AiPhoneCustomerChannel)
        .filter(AiPhoneCustomerChannel.is_deleted.is_(False))
        .order_by(AiPhoneCustomerChannel.channel_name.asc().nullslast(), AiPhoneCustomerChannel.id.asc())
        .all()
    )
    tags = (
        db.query(AiPhoneCustomerTag)
        .filter(AiPhoneCustomerTag.is_deleted.is_(False))
        .order_by(AiPhoneCustomerTag.tag_name.asc().nullslast(), AiPhoneCustomerTag.id.asc())
        .limit(200)
        .all()
    )
    lifecycle_groups = (
        db.query(AiPhoneCustomerLifecycleGroup)
        .filter(AiPhoneCustomerLifecycleGroup.is_deleted.is_(False))
        .order_by(AiPhoneCustomerLifecycleGroup.id.asc())
        .all()
    )
    custom_fields = (
        db.query(AiPhoneCustomerField)
        .filter(AiPhoneCustomerField.is_deleted.is_(False), AiPhoneCustomerField.enabled.is_(True))
        .order_by(AiPhoneCustomerField.sort.asc(), AiPhoneCustomerField.id.asc())
        .all()
    )
    interest_fields = [
        field
        for field in custom_fields
        if (field.field_key or "").strip() == "interest" or "意向" in str(field.field_name or "")
    ]
    set_audit_target("ai_phone_customer_lead", None, "AI手机待分配客户表单选项")
    set_audit_content("查看AI手机待分配客户表单选项")
    return {
        "channels": [
            {
                "id": row.id,
                "externalId": row.external_id,
                "channelName": row.channel_name,
                "channelCode": row.channel_code,
            }
            for row in channels
        ],
        "tags": [
            {
                "id": row.id,
                "externalId": row.external_id,
                "tagName": row.tag_name,
            }
            for row in tags
        ],
        "followStatuses": [
            {
                "id": int(status.get("id")) if str(status.get("id") or "").isdigit() else status.get("id"),
                "name": status.get("name"),
                "groupId": row.external_id,
                "groupName": row.group_name,
            }
            for row in lifecycle_groups
            for status in (row.statuses if isinstance(row.statuses, list) else [])
            if isinstance(status, dict) and status.get("id")
        ],
        "interestFields": [
            {
                "id": row.id,
                "externalId": row.external_id,
                "fieldName": row.field_name,
                "fieldKey": row.field_key,
                "options": row.options if isinstance(row.options, list) else [],
                "isRequired": row.is_required,
            }
            for row in interest_fields
        ],
    }


def ensure_ai_phone_customer_lead(db: Session, customer: AiPhoneCustomer, operator_id: int | None = None) -> AiPhoneCustomerLead:
    """Return or create the business state row for one AI phone customer."""
    lead = (
        db.query(AiPhoneCustomerLead)
        .filter(AiPhoneCustomerLead.ai_customer_id == customer.id, AiPhoneCustomerLead.is_deleted.is_(False))
        .first()
    )
    if lead is not None:
        return lead
    inferred_assigned = bool(customer.assigned_at or customer.employee_name or customer.employee_external_id)
    lead = AiPhoneCustomerLead(
        ai_customer_id=customer.id,
        lead_status="ASSIGNED" if inferred_assigned else "PENDING",
        owner_id=customer.local_user_id,
        owner_name=customer.employee_name,
        assigned_at=customer.assigned_at,
        in_public_pool=False,
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(lead)
    db.flush()
    _ensure_lead_no(lead)
    return lead


def serialize_ai_phone_customer_lead(db: Session, customer: AiPhoneCustomer, lead: AiPhoneCustomerLead | None) -> dict[str, Any]:
    """Serialize an AI phone customer with lead business state."""
    data = serialize_ai_phone_customer(customer)
    owner_id = lead.owner_id if lead and lead.owner_id else customer.local_user_id
    owner_name = lead.owner_name if lead and lead.owner_name else customer.employee_name
    assigned_at = lead.assigned_at if lead and lead.assigned_at else customer.assigned_at
    inferred_assigned = bool(owner_id or owner_name or assigned_at or customer.employee_external_id)
    is_pool = bool(lead.in_public_pool) if lead else False
    lead_status = lead.lead_status if lead and lead.lead_status else ("ASSIGNED" if inferred_assigned else "PENDING")
    latest_follow = (
        db.query(AiPhoneCustomerFollowRecord)
        .filter(AiPhoneCustomerFollowRecord.customer_id == customer.id)
        .order_by(AiPhoneCustomerFollowRecord.follow_at.desc().nullslast(), AiPhoneCustomerFollowRecord.id.desc())
        .first()
    )
    data.update(
        {
            "leadId": lead.id if lead else None,
            "leadNo": lead.lead_no if lead else None,
            "leadStatus": lead_status,
            "ownerId": owner_id,
            "ownerName": owner_name,
            "businessAssignedAt": _to_iso(assigned_at),
            "inPublicPool": is_pool,
            "recycledAt": _to_iso(lead.recycled_at) if lead else None,
            "recycleReason": lead.recycle_reason if lead else None,
            "claimedAt": _to_iso(lead.claimed_at) if lead else None,
            "claimCount": lead.claim_count if lead else 0,
            "lastFollowUserName": latest_follow.follow_user_name if latest_follow else None,
            "lastFollowAt": _to_iso(latest_follow.follow_at) if latest_follow else None,
            "channelId": _local_channel_id(db, customer),
            "followStatusId": _raw_int(customer.raw_payload if isinstance(customer.raw_payload, dict) else {}, "followStatusId"),
            "tagIds": _local_tag_ids(db, customer),
            "remark": (customer.raw_payload or {}).get("remark") if isinstance(customer.raw_payload, dict) else customer.remark,
        }
    )
    return data


def _apply_view_filter(query: Any, view: str) -> Any:
    """Apply list tab filtering."""
    if view == "assigned":
        return query.filter(AiPhoneCustomerLead.lead_status == "ASSIGNED")
    if view == "pool":
        return query.filter(AiPhoneCustomerLead.in_public_pool.is_(True))
    return query.filter(AiPhoneCustomerLead.lead_status == "PENDING")


def _apply_common_filters(query: Any, **filters: Any) -> Any:
    """Apply backend filters shared by all list tabs."""
    keyword = (filters.get("keyword") or "").strip()
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(
            or_(
                AiPhoneCustomer.customer_name.ilike(pattern),
                AiPhoneCustomer.customer_phone.ilike(pattern),
                AiPhoneCustomer.normalized_phone.ilike(pattern),
                AiPhoneCustomer.employee_name.ilike(pattern),
                AiPhoneCustomer.creator_name.ilike(pattern),
                AiPhoneCustomer.department_name.ilike(pattern),
                AiPhoneCustomerLead.owner_name.ilike(pattern),
            )
        )
    if filters.get("department_external_id"):
        query = query.filter(AiPhoneCustomer.department_external_id == filters["department_external_id"])
    if filters.get("customer_status"):
        query = query.filter(AiPhoneCustomer.customer_status == filters["customer_status"])
    tag = (filters.get("tag") or "").strip()
    if tag:
        query = query.filter(_json_array_text_ilike("tags", tag, "lead_tag_keyword"))
    interest_item = (filters.get("interest_item") or "").strip()
    if interest_item:
        query = query.filter(_json_array_text_ilike("interest_items", interest_item, "lead_interest_keyword"))
    sources = [str(item).strip() for item in filters.get("sources") or [] if str(item).strip()]
    if sources:
        query = query.filter(AiPhoneCustomer.source.in_(sources))
    elif filters.get("source"):
        query = query.filter(AiPhoneCustomer.source == filters["source"])
    owner_employee_id = (filters.get("owner_employee_id") or "").strip()
    if owner_employee_id:
        query = query.filter(AiPhoneCustomer.employee_external_id == owner_employee_id)
    if filters.get("start_time"):
        query = query.filter(AiPhoneCustomer.third_created_at >= _parse_datetime(filters["start_time"]))
    if filters.get("end_time"):
        query = query.filter(AiPhoneCustomer.third_created_at <= _parse_datetime(filters["end_time"]))
    if filters.get("recycled_start_time"):
        query = query.filter(AiPhoneCustomerLead.recycled_at >= _parse_datetime(filters["recycled_start_time"]))
    if filters.get("recycled_end_time"):
        query = query.filter(AiPhoneCustomerLead.recycled_at <= _parse_datetime(filters["recycled_end_time"]))
    return query


def _lead_stats(db: Session, current_user: UnifiedUser | None = None) -> dict[str, int]:
    """Return tab counts for AI phone customer leads."""
    base_query = (
        db.query(AiPhoneCustomerLead)
        .join(
            AiPhoneCustomer,
            and_(
                AiPhoneCustomer.id == AiPhoneCustomerLead.ai_customer_id,
                AiPhoneCustomer.is_deleted.is_(False),
            ),
        )
        .filter(AiPhoneCustomerLead.is_deleted.is_(False))
    )
    base_query = _apply_ai_phone_customer_lead_scope(base_query, db, current_user=current_user)
    total = base_query.count()
    assigned = base_query.filter(AiPhoneCustomerLead.lead_status == "ASSIGNED").count()
    pool = base_query.filter(AiPhoneCustomerLead.in_public_pool.is_(True)).count()
    pending = base_query.filter(AiPhoneCustomerLead.lead_status == "PENDING").count()
    return {
        "total": int(total),
        "assigned": int(assigned),
        "pending": int(pending),
        "pool": int(pool),
    }


def _payload_customer_ids(payload: dict[str, Any]) -> list[int]:
    """Normalize customer id list from request payload."""
    raw_ids = payload.get("customerIds")
    if not isinstance(raw_ids, list):
        raise AppError("AI-PHONE-LEAD-CUSTOMER-IDS-001", "请选择客户线索", 400)
    ids = sorted({int(item) for item in raw_ids if str(item).strip()})
    if not ids:
        raise AppError("AI-PHONE-LEAD-CUSTOMER-IDS-002", "请选择客户线索", 400)
    return ids


def _payload_view(payload: dict[str, Any]) -> str:
    """Normalize operation source view from request payload."""
    view = str(payload.get("view") or "pending").strip().lower()
    if view not in VALID_VIEWS:
        raise AppError("AI-PHONE-LEAD-VIEW-001", "客户列表类型不正确", 400)
    return view


def _customer_by_id(db: Session, customer_id: int) -> AiPhoneCustomer:
    """Load one active AI phone customer by id."""
    row = (
        db.query(AiPhoneCustomer)
        .filter(AiPhoneCustomer.id == customer_id, AiPhoneCustomer.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("AI-PHONE-CUSTOMER-404", "AI客户不存在", 404)
    return row


def _customers_by_ids(db: Session, customer_ids: list[int]) -> list[AiPhoneCustomer]:
    """Load active AI phone customers by ids."""
    rows = (
        db.query(AiPhoneCustomer)
        .filter(AiPhoneCustomer.id.in_(customer_ids), AiPhoneCustomer.is_deleted.is_(False))
        .order_by(AiPhoneCustomer.id.asc())
        .all()
    )
    if not rows:
        raise AppError("AI-PHONE-CUSTOMER-404", "AI客户不存在", 404)
    return rows


def _external_customer_ids(customers: list[AiPhoneCustomer]) -> list[int]:
    """Return numeric third-party customer ids for write APIs."""
    ids: list[int] = []
    missing: list[int] = []
    for customer in customers:
        try:
            ids.append(int(str(customer.external_id or "").strip()))
        except ValueError:
            missing.append(customer.id)
    if missing or len(ids) != len(customers):
        raise AppError("AI-PHONE-CUSTOMER-EXTERNAL-ID-001", f"客户缺少有效三方ID：{','.join(map(str, missing))}", 400)
    return ids


def _third_party_follow_user_id(db: Session, local_user_id: int) -> str:
    """Map one local backend user to the bound AI phone third-party user id."""
    employee = (
        db.query(AiPhoneEmployee)
        .filter(
            AiPhoneEmployee.local_user_id == local_user_id,
            AiPhoneEmployee.is_deleted.is_(False),
            AiPhoneEmployee.external_id.is_not(None),
        )
        .first()
    )
    if employee is None:
        raise AppError("AI-PHONE-LEAD-FOLLOW-USER-001", "负责人未绑定AI手机员工，请先在AI手机员工管理中完成绑定", 400)
    raw_payload = employee.raw_payload if isinstance(employee.raw_payload, dict) else {}
    for value in (
        raw_payload.get("userId"),
        raw_payload.get("followUserId"),
        raw_payload.get("employeeId"),
        employee.external_id,
    ):
        if value in (None, ""):
            continue
        text = str(value).strip()
        if text:
            return text
    raise AppError("AI-PHONE-LEAD-FOLLOW-USER-002", "负责人AI手机员工缺少三方用户ID，请先重新同步AI手机员工", 400)


def _build_pending_public_update_payload(db: Session, external_customer_ids: list[int], payload: dict[str, Any]) -> dict[str, Any]:
    """Build third-party update payload for pending and public-pool customers."""
    request_payload: dict[str, Any] = {"customerIds": external_customer_ids}
    channel_id = _int_value(payload.get("channelId"))
    if channel_id:
        channel = (
            db.query(AiPhoneCustomerChannel)
            .filter(AiPhoneCustomerChannel.id == channel_id, AiPhoneCustomerChannel.is_deleted.is_(False))
            .first()
        )
        if channel is None or not channel.external_id:
            raise AppError("AI-PHONE-LEAD-UPDATE-CHANNEL-001", "来源渠道不存在或未同步三方ID", 400)
        request_payload["channelCode"] = int(channel.external_id) if str(channel.external_id).isdigit() else channel.external_id
    interests = _normalize_text_list(payload.get("interestValues"))
    if interests:
        request_payload["interests"] = interests
    if len(request_payload) == 1:
        raise AppError("AI-PHONE-LEAD-UPDATE-FIELDS-001", "请至少修改来源渠道或意向项目", 400)
    return request_payload


def _build_customer_basic_update_payload(db: Session, customer: AiPhoneCustomer, payload: dict[str, Any]) -> dict[str, Any]:
    """Build third-party update payload for customer basic info."""
    request_payload: dict[str, Any] = {"customerId": int(customer.external_id)}
    customer_name = str(payload.get("customerName") or customer.customer_name or "").strip()
    if not customer_name:
        raise AppError("AI-PHONE-LEAD-UPDATE-NAME-001", "请输入客户姓名", 400)
    request_payload["name"] = customer_name
    channel_id = _int_value(payload.get("channelId"))
    if not channel_id:
        raise AppError("AI-PHONE-LEAD-UPDATE-CHANNEL-003", "请选择来源渠道", 400)
    channel = (
        db.query(AiPhoneCustomerChannel)
        .filter(AiPhoneCustomerChannel.id == channel_id, AiPhoneCustomerChannel.is_deleted.is_(False))
        .first()
    )
    if channel is None or not channel.external_id:
        raise AppError("AI-PHONE-LEAD-UPDATE-CHANNEL-002", "来源渠道不存在或未同步三方ID", 400)
    request_payload["channelId"] = int(channel.external_id) if str(channel.external_id).isdigit() else channel.external_id
    raw_tag_ids = payload.get("tagIds")
    if isinstance(raw_tag_ids, list):
        tag_ids = _normalize_id_list(raw_tag_ids)
        tags = (
            db.query(AiPhoneCustomerTag)
            .filter(AiPhoneCustomerTag.id.in_(tag_ids or [-1]), AiPhoneCustomerTag.is_deleted.is_(False))
            .all()
        )
        if len(tags) != len(tag_ids):
            raise AppError("AI-PHONE-LEAD-UPDATE-TAG-001", "客户标签不存在", 400)
        request_payload["tagIds"] = [int(tag.external_id) if str(tag.external_id).isdigit() else tag.external_id for tag in tags if tag.external_id]
    if isinstance(payload.get("interestValues"), list):
        request_payload["interests"] = _normalize_text_list(payload.get("interestValues"))
    follow_status_id = _int_value(payload.get("followStatusId"))
    raw_payload = customer.raw_payload if isinstance(customer.raw_payload, dict) else {}
    fallback_status = _raw_int(raw_payload, "followStatusId", "followStatusAutoId", "statusId")
    resolved_follow_status_id = follow_status_id or fallback_status
    if not resolved_follow_status_id:
        raise AppError("AI-PHONE-LEAD-UPDATE-FOLLOW-STATUS-001", "请选择跟进状态", 400)
    request_payload["followStatusId"] = resolved_follow_status_id
    if "remark" in payload:
        request_payload["remark"] = str(payload.get("remark") or "").strip()
    return request_payload


def _local_channel_id(db: Session, customer: AiPhoneCustomer) -> int | None:
    """Resolve local channel id from one customer raw payload."""
    raw_payload = customer.raw_payload if isinstance(customer.raw_payload, dict) else {}
    channel_external = raw_payload.get("channelCode") or raw_payload.get("channelId")
    channel_name = raw_payload.get("channelName") or customer.source
    query = db.query(AiPhoneCustomerChannel).filter(AiPhoneCustomerChannel.is_deleted.is_(False))
    if channel_external not in (None, ""):
        channel = query.filter(AiPhoneCustomerChannel.external_id == str(channel_external)).first()
        if channel is not None:
            return channel.id
    if channel_name:
        channel = query.filter(AiPhoneCustomerChannel.channel_name == str(channel_name)).first()
        if channel is not None:
            return channel.id
    return None


def _local_tag_ids(db: Session, customer: AiPhoneCustomer) -> list[int]:
    """Resolve local tag ids from one customer raw payload."""
    raw_payload = customer.raw_payload if isinstance(customer.raw_payload, dict) else {}
    raw_tags = raw_payload.get("tags") if isinstance(raw_payload.get("tags"), list) else []
    external_ids = {str(item.get("tagId") or item.get("id") or item.get("autoId")) for item in raw_tags if isinstance(item, dict)}
    names = set(customer.tags or [])
    rows = (
        db.query(AiPhoneCustomerTag)
        .filter(
            AiPhoneCustomerTag.is_deleted.is_(False),
            or_(AiPhoneCustomerTag.external_id.in_(external_ids or {"__none__"}), AiPhoneCustomerTag.tag_name.in_(names or {"__none__"})),
        )
        .all()
    )
    return [row.id for row in rows]


def _raw_int(payload: dict[str, Any], *keys: str) -> int | None:
    """Read one integer field from a raw third-party payload."""
    for key in keys:
        value = payload.get(key)
        if value in (None, ""):
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None


def _sync_customer_view_after_write(db: Session, view: str, operator_id: int | None) -> None:
    """Lightly refresh one third-party customer view after a local write operation."""
    sync_ai_phone_customers(
        db,
        view=view,
        mode="CONSISTENCY",
        page_size=100,
        max_pages=20,
        page_concurrency=3,
        basic_detail_limit=0,
        follow_detail_limit=0,
        deliver_to_crm=False,
        operator_id=operator_id,
    )


def _compact_remote_response(response: dict[str, Any]) -> dict[str, Any]:
    """Keep a compact remote response snapshot for audit logs."""
    data = response.get("data")
    return {
        "success": response.get("success"),
        "err": response.get("err"),
        "message": _remote_message(response),
        "data": data if isinstance(data, (dict, list, str, int, float, bool)) else None,
        "streamEventCount": len(response.get("streamEvents") or []) if isinstance(response.get("streamEvents"), list) else None,
    }


def _remote_message(response: dict[str, Any]) -> str | None:
    """Extract one human-readable message from a third-party response."""
    for key in ("msg", "message", "errorMessage"):
        value = response.get(key)
        if value:
            return str(value)
    data = response.get("data")
    if isinstance(data, dict):
        for key in ("msg", "message", "errorMessage"):
            value = data.get(key)
            if value:
                return str(value)
    return None


def _touch_customer_assignment(customer: AiPhoneCustomer, owner: UnifiedUser, assigned_at: datetime) -> None:
    """Keep the customer cache assignment snapshot aligned with lead business state."""
    customer.local_user_id = owner.id
    customer.employee_name = owner.real_name or owner.username
    customer.assigned_at = assigned_at


def _ensure_lead_no(lead: AiPhoneCustomerLead) -> None:
    """Generate a readable AI phone lead number after the primary key exists."""
    if not lead.lead_no and lead.id:
        lead.lead_no = f"AICL{lead.id:08d}"


def _record_business_change(action: str, customer: AiPhoneCustomer, detail: dict[str, Any]) -> None:
    """Keep a compact business change summary for request audit logs."""
    set_audit_diff({"action": action, "customer": {"id": customer.id, "name": customer.customer_name}, **detail})


def _int_value(value: Any) -> int | None:
    """Return an integer value when possible."""
    if value in (None, ""):
        return None
    return int(value)


def _now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(UTC)


def _build_remote_create_payload(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Validate local create payload and map it to the third-party request body."""
    name = str(payload.get("customerName") or "").strip()
    mobile = _normalize_mobile(payload.get("customerPhone"))
    channel_id = _int_value(payload.get("channelId"))
    interest_values = payload.get("interestValues")
    tag_ids = payload.get("tagIds")
    if not name:
        raise AppError("AI-PHONE-CUSTOMER-CREATE-NAME-001", "请输入客户姓名", 400)
    if len(name) > 50:
        raise AppError("AI-PHONE-CUSTOMER-CREATE-NAME-002", "客户姓名不能超过50个字符", 400)
    if len(mobile) != 11 or not mobile.startswith("1"):
        raise AppError("AI-PHONE-CUSTOMER-CREATE-MOBILE-001", "请输入正确的11位手机号", 400)
    if not channel_id:
        raise AppError("AI-PHONE-CUSTOMER-CREATE-CHANNEL-001", "请选择来源渠道", 400)
    channel = (
        db.query(AiPhoneCustomerChannel)
        .filter(AiPhoneCustomerChannel.id == channel_id, AiPhoneCustomerChannel.is_deleted.is_(False))
        .first()
    )
    if channel is None:
        raise AppError("AI-PHONE-CUSTOMER-CREATE-CHANNEL-404", "来源渠道不存在", 404)
    request_payload: dict[str, Any] = {
        "name": name,
        "mobile": mobile,
        "channelId": channel.external_id,
    }
    normalized_tag_ids = _normalize_id_list(tag_ids)
    if normalized_tag_ids:
        tags = (
            db.query(AiPhoneCustomerTag)
            .filter(AiPhoneCustomerTag.id.in_(normalized_tag_ids), AiPhoneCustomerTag.is_deleted.is_(False))
            .all()
        )
        if len(tags) != len(normalized_tag_ids):
            raise AppError("AI-PHONE-CUSTOMER-CREATE-TAG-404", "客户标签不存在", 404)
        request_payload["tagIds"] = [tag.external_id for tag in tags if tag.external_id]
    normalized_interest_values = _normalize_text_list(interest_values)
    if normalized_interest_values:
        interest_field = (
            db.query(AiPhoneCustomerField)
            .filter(
                AiPhoneCustomerField.is_deleted.is_(False),
                AiPhoneCustomerField.enabled.is_(True),
                or_(
                    AiPhoneCustomerField.field_key == "interest",
                    AiPhoneCustomerField.field_name.ilike("%意向%"),
                ),
            )
            .order_by(AiPhoneCustomerField.sort.asc(), AiPhoneCustomerField.id.asc())
            .first()
        )
        if interest_field is None or not isinstance(interest_field.options, list):
            raise AppError("AI-PHONE-CUSTOMER-CREATE-INTEREST-001", "意向项目配置不存在，请先同步客户字段", 400)
        option_values = {
            value
            for item in interest_field.options
            for value in _customer_field_option_values(item)
        }
        invalid_values = [item for item in normalized_interest_values if item not in option_values]
        if invalid_values:
            raise AppError("AI-PHONE-CUSTOMER-CREATE-INTEREST-002", f"意向项目不存在：{','.join(invalid_values)}", 400)
        request_payload["customFields"] = {interest_field.field_key or "interest": normalized_interest_values}
    return request_payload


def _customer_field_option_values(item: Any) -> set[str]:
    """Return acceptable submitted values for one third-party customer field option."""
    if isinstance(item, (str, int, float)):
        value = str(item).strip()
        return {value} if value else set()
    if not isinstance(item, dict):
        return set()
    values: set[str] = set()
    for key in ("value", "id", "autoId", "optionValue", "code", "key", "optionName", "name", "label"):
        value = str(item.get(key) or "").strip()
        if value:
            values.add(value)
    return values


def _refresh_pending_customers_by_mobile(db: Session, mobiles: list[str], operator_id: int | None = None) -> dict[str, Any]:
    """Pull pending customers from the third-party list and upsert local cache rows matched by mobile."""
    normalized_mobiles = {_normalize_mobile(item) for item in mobiles if _normalize_mobile(item)}
    synced_at = _now()
    synced_ids: list[int] = []
    matched_items: list[dict[str, Any]] = []
    found_mobiles: set[str] = set()
    if not normalized_mobiles:
        return {"syncedCount": 0, "items": []}
    existing_rows = {
        row.external_id: row
        for row in db.query(AiPhoneCustomer)
        .filter(AiPhoneCustomer.is_deleted.is_(False))
        .all()
        if row.external_id
    }
    client = AiPhoneClient()
    for page_no in range(1, 11):
        result = client.list_pending_customers(page_no, 100)
        page_items = result["items"]
        if not page_items:
            break
        for item in page_items:
            phone = _normalize_mobile(item.get("customerPhone") or item.get("phone") or item.get("mobile"))
            if phone not in normalized_mobiles:
                continue
            external_id = str(item.get("customerId") or item.get("customerAutoId") or item.get("autoId") or item.get("id") or "").strip()
            if not external_id:
                continue
            row = existing_rows.get(external_id)
            if row is None:
                row = AiPhoneCustomer(external_id=external_id, created_by=operator_id)
                db.add(row)
                existing_rows[external_id] = row
            fill_customer_row(row, item, synced_at)
            row.created_by = row.created_by or operator_id
            row.updated_by = operator_id
            row.is_deleted = False
            db.flush()
            found_mobiles.add(phone)
            synced_ids.append(row.id)
            matched_items.append(serialize_ai_phone_customer_lead(db, row, ensure_ai_phone_customer_lead(db, row, operator_id)))
        if normalized_mobiles.issubset(found_mobiles):
            break
        if len(page_items) < 100:
            break
    return {"syncedCount": len(synced_ids), "items": matched_items}


def _serialize_import_task(item: dict[str, Any]) -> dict[str, Any]:
    """Serialize one remote import task item for frontend usage."""
    return {
        "importTaskId": item.get("importTaskId") or item.get("taskId") or item.get("autoId"),
        "startAt": item.get("startAt") or item.get("createdAt"),
        "typeText": item.get("typeText"),
        "status": item.get("status"),
        "statusText": item.get("statusText"),
        "successNum": _int_value(item.get("successNum")) or 0,
        "failNum": _int_value(item.get("failNum")) or 0,
        "fileUrl": item.get("fileUrl"),
        "remark": item.get("remark"),
    }


def _serialize_import_record(item: dict[str, Any]) -> dict[str, Any]:
    """Serialize one remote failed import record."""
    return {
        "autoId": item.get("autoId") or item.get("id"),
        "rowNum": item.get("rowNum"),
        "failReason": item.get("failReason"),
        "createdAt": item.get("createdAt"),
        "importData": item.get("importData") if isinstance(item.get("importData"), dict) else {},
    }


def _normalize_id_list(value: Any) -> list[int]:
    """Normalize a list of integer ids from a payload."""
    if not isinstance(value, list):
        return []
    return sorted({int(item) for item in value if str(item).strip()})


def _normalize_text_list(value: Any) -> list[str]:
    """Normalize a list of non-empty strings from a payload."""
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]
