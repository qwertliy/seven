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
    AiPhoneCustomerField,
    AiPhoneCustomerFollowRecord,
    AiPhoneCustomerLead,
    AiPhoneCustomerTag,
)
from app.models.auth import UnifiedUser
from app.services.ai_phone import AiPhoneClient, _normalize_mobile
from app.services.ai_phone_customers import _parse_datetime, _to_iso, serialize_ai_phone_customer
from app.services.ai_phone_customers import _fill_customer_row as fill_customer_row


VALID_VIEWS = {"pending", "assigned", "pool"}


def list_ai_phone_customer_leads(
    db: Session,
    *,
    view: str = "pending",
    keyword: str | None = None,
    department_external_id: str | None = None,
    customer_status: str | None = None,
    tag: str | None = None,
    tag_match_mode: str = "ANY",
    source: str | None = None,
    owner_keyword: str | None = None,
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
    query = db.query(AiPhoneCustomer, AiPhoneCustomerLead).outerjoin(
        AiPhoneCustomerLead,
        and_(
            AiPhoneCustomerLead.ai_customer_id == AiPhoneCustomer.id,
            AiPhoneCustomerLead.is_deleted.is_(False),
        ),
    ).filter(AiPhoneCustomer.is_deleted.is_(False))
    query = _apply_view_filter(query, normalized_view)
    query = _apply_common_filters(
        query,
        keyword=keyword,
        department_external_id=department_external_id,
        customer_status=customer_status,
        tag=tag,
        tag_match_mode=tag_match_mode,
        source=source,
        owner_keyword=owner_keyword,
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
        "stats": _lead_stats(db),
    }


def assign_ai_phone_customer_leads(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Assign AI phone customer leads to one backend user."""
    customer_ids = _payload_customer_ids(payload)
    owner_id = _int_value(payload.get("ownerId"))
    reason = str(payload.get("reason") or "").strip()
    if not owner_id:
        raise AppError("AI-PHONE-LEAD-ASSIGN-OWNER-001", "请选择负责人", 400)
    if not reason:
        raise AppError("AI-PHONE-LEAD-ASSIGN-REASON-001", "请输入分配原因", 400)
    owner = db.query(UnifiedUser).filter(UnifiedUser.id == owner_id, UnifiedUser.is_deleted.is_(False)).first()
    if owner is None:
        raise AppError("AI-PHONE-LEAD-ASSIGN-OWNER-404", "负责人不存在", 404)

    now = _now()
    assigned_count = 0
    for customer in _customers_by_ids(db, customer_ids):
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
    set_audit_target("ai_phone_customer_lead", None, "AI手机客户线索批量分配")
    set_audit_content(f"批量分配AI手机客户线索 {assigned_count} 条给【{owner.real_name or owner.username}】，原因：{reason}")
    set_audit_diff({"customerIds": customer_ids, "ownerId": owner.id, "assignedCount": assigned_count, "reason": reason})
    return {"assignedCount": assigned_count}


def recycle_ai_phone_customer_leads(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Recycle AI phone customer leads into public pool."""
    customer_ids = _payload_customer_ids(payload)
    reason = str(payload.get("reason") or "").strip()
    if not reason:
        raise AppError("AI-PHONE-LEAD-RECYCLE-REASON-001", "请输入回收原因", 400)
    now = _now()
    recycled_count = 0
    for customer in _customers_by_ids(db, customer_ids):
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
    set_audit_target("ai_phone_customer_lead", None, "AI手机客户线索批量回收")
    set_audit_content(f"批量回收AI手机客户线索 {recycled_count} 条至公海池，原因：{reason}")
    set_audit_diff({"customerIds": customer_ids, "recycledCount": recycled_count, "reason": reason})
    return {"recycledCount": recycled_count}


def claim_ai_phone_customer_leads(db: Session, payload: dict[str, Any], current_user: UnifiedUser) -> dict[str, Any]:
    """Claim public-pool AI phone customer leads with row-level conflict checks."""
    customer_ids = _payload_customer_ids(payload)
    now = _now()
    claimed_count = 0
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
    set_audit_target("ai_phone_customer_lead", None, "AI手机客户线索批量领取")
    set_audit_content(f"从AI手机客户公海批量领取：成功 {claimed_count} 条，失败 {len(failed_items)} 条")
    set_audit_diff({"customerIds": customer_ids, "claimedCount": claimed_count, "failedCount": len(failed_items), "failedItems": failed_items})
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
    lead = AiPhoneCustomerLead(
        ai_customer_id=customer.id,
        lead_status="PENDING" if not customer.local_user_id else "ASSIGNED",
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
    is_pool = not bool(owner_id)
    lead_status = lead.lead_status if lead and lead.lead_status else ("ASSIGNED" if owner_id else "PENDING")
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
        }
    )
    return data


def _apply_view_filter(query: Any, view: str) -> Any:
    """Apply list tab filtering."""
    if view == "assigned":
        return query.filter(
            or_(
                AiPhoneCustomerLead.owner_id.is_not(None),
                AiPhoneCustomer.local_user_id.is_not(None),
            )
        )
    if view == "pool":
        return query.filter(
            and_(
                AiPhoneCustomerLead.owner_id.is_(None),
                AiPhoneCustomer.local_user_id.is_(None),
                AiPhoneCustomerLead.recycled_at.is_not(None),
            )
        )
    return query.filter(
        or_(
            and_(
                AiPhoneCustomerLead.id.is_(None),
                AiPhoneCustomer.local_user_id.is_(None),
            ),
            and_(
                AiPhoneCustomerLead.owner_id.is_(None),
                AiPhoneCustomer.local_user_id.is_(None),
                AiPhoneCustomerLead.recycled_at.is_(None),
            ),
        )
    )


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
        terms = [item.strip() for item in tag.replace("，", ",").split(",") if item.strip()]
        conditions = []
        for term in terms:
            pattern = f"%{term}%"
            conditions.append(or_(AiPhoneCustomer.tags.cast(String).ilike(pattern), AiPhoneCustomer.interest_items.cast(String).ilike(pattern)))
        if conditions:
            query = query.filter(and_(*conditions) if str(filters.get("tag_match_mode") or "").upper() == "ALL" else or_(*conditions))
    if filters.get("source"):
        query = query.filter(AiPhoneCustomer.source == filters["source"])
    owner_keyword = (filters.get("owner_keyword") or "").strip()
    if owner_keyword:
        pattern = f"%{owner_keyword}%"
        query = query.filter(or_(AiPhoneCustomerLead.owner_name.ilike(pattern), AiPhoneCustomer.employee_name.ilike(pattern)))
    if filters.get("start_time"):
        query = query.filter(AiPhoneCustomer.third_created_at >= _parse_datetime(filters["start_time"]))
    if filters.get("end_time"):
        query = query.filter(AiPhoneCustomer.third_created_at <= _parse_datetime(filters["end_time"]))
    if filters.get("recycled_start_time"):
        query = query.filter(AiPhoneCustomerLead.recycled_at >= _parse_datetime(filters["recycled_start_time"]))
    if filters.get("recycled_end_time"):
        query = query.filter(AiPhoneCustomerLead.recycled_at <= _parse_datetime(filters["recycled_end_time"]))
    return query


def _lead_stats(db: Session) -> dict[str, int]:
    """Return tab counts for AI phone customer leads."""
    base_query = (
        db.query(AiPhoneCustomer, AiPhoneCustomerLead)
        .outerjoin(
            AiPhoneCustomerLead,
            and_(
                AiPhoneCustomerLead.ai_customer_id == AiPhoneCustomer.id,
                AiPhoneCustomerLead.is_deleted.is_(False),
            ),
        )
        .filter(AiPhoneCustomer.is_deleted.is_(False))
    )
    total = db.query(func.count(AiPhoneCustomer.id)).filter(AiPhoneCustomer.is_deleted.is_(False)).scalar() or 0
    assigned = base_query.filter(
        or_(
            AiPhoneCustomerLead.owner_id.is_not(None),
            AiPhoneCustomer.local_user_id.is_not(None),
        )
    ).count()
    pool = base_query.filter(
        and_(
            AiPhoneCustomerLead.owner_id.is_(None),
            AiPhoneCustomer.local_user_id.is_(None),
            AiPhoneCustomerLead.recycled_at.is_not(None),
        )
    ).count()
    pending = max(0, int(total) - int(assigned) - int(pool))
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
            str((item or {}).get("value") or (item or {}).get("label") or "").strip()
            for item in interest_field.options
            if isinstance(item, dict)
        }
        invalid_values = [item for item in normalized_interest_values if item not in option_values]
        if invalid_values:
            raise AppError("AI-PHONE-CUSTOMER-CREATE-INTEREST-002", f"意向项目不存在：{','.join(invalid_values)}", 400)
        request_payload["customFields"] = {interest_field.field_key or "interest": normalized_interest_values}
    return request_payload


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
