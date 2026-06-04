from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import String, and_, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.ai_phone import AiPhoneCustomer, AiPhoneCustomerFollowRecord, AiPhoneCustomerLead
from app.models.auth import UnifiedUser
from app.services.ai_phone_customers import _parse_datetime, _to_iso, serialize_ai_phone_customer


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
        lead_status="PUBLIC" if not customer.local_user_id else "ASSIGNED",
        owner_id=customer.local_user_id,
        owner_name=customer.employee_name,
        assigned_at=customer.assigned_at,
        in_public_pool=not bool(customer.local_user_id),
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
    lead_status = lead.lead_status if lead and lead.lead_status else ("ASSIGNED" if owner_id else "PUBLIC")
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
