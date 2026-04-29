from datetime import UTC, date, datetime, timedelta
import json

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auth import UnifiedUser
from app.models.business import (
    CrmLeadRule,
    Customer,
    FieldDefinition,
    FieldOption,
    FollowRecord,
    Lead,
    LeadAssignmentRecord,
)
from app.schemas.crm import (
    CCustomerCreateRequest,
    CCustomerUpdateRequest,
    CLeadAssignRequest,
    CLeadBatchAssignRequest,
    CLeadCreateRequest,
    CLeadReleaseRequest,
    CLeadUpdateRequest,
    CrmLeadRuleUpdateRequest,
    FieldDefinitionCreateRequest,
    FieldDefinitionUpdateRequest,
    FieldOptionCreateRequest,
    FieldOptionUpdateRequest,
    FollowRecordCreateRequest,
)
from app.services.crm import _get_scope_user_ids, _get_user_profile_map, serialize_follow_record


CRM_C_SCOPE_MODULES = {
    "lead": "crm:c-lead:list",
    "lead_pool": "crm:c-lead:pool",
    "customer": "crm:c-customer:list",
}

CODE_FIXED_OPTIONS = {
    "SEX": [
        {"value": "0", "label": "未知"},
        {"value": "1", "label": "男"},
        {"value": "2", "label": "女"},
    ],
    "CLIENT_TYPE": [
        {"value": "B", "label": "个人"},
        {"value": "C", "label": "企业"},
    ],
}


def _now_iso() -> str:
    """Return the current UTC timestamp as an ISO string."""
    return datetime.now(UTC).isoformat()


def _serialize_timestamp(value: object | None) -> str | None:
    """Serialize database timestamps into strings."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _normalize_phone(value: str | None) -> str | None:
    """Normalize a phone value for duplicate checks."""
    if value is None:
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    return digits or value.strip() or None


def _serialize_jsonish(value: object | None) -> object | None:
    """Decode JSON strings while preserving non-JSON values."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _option_label_map(db: Session) -> dict[str, dict[str, str]]:
    """Return field option labels keyed by field code and value."""
    rows = (
        db.query(FieldDefinition.field_code, FieldOption.option_value, FieldOption.option_label)
        .join(FieldOption, FieldOption.field_definition_id == FieldDefinition.id)
        .filter(FieldDefinition.is_deleted.is_(False), FieldOption.is_deleted.is_(False))
        .all()
    )
    mapping: dict[str, dict[str, str]] = {}
    for field_code, option_value, option_label in rows:
        mapping.setdefault(field_code, {})[str(option_value)] = option_label
    for field_code, options in CODE_FIXED_OPTIONS.items():
        mapping.setdefault(field_code, {})
        mapping[field_code].update({item["value"]: item["label"] for item in options})
    return mapping


def _label(labels: dict[str, dict[str, str]], field_code: str, value: str | None) -> str | None:
    """Return one localized option label."""
    if value is None:
        return None
    return labels.get(field_code, {}).get(str(value), value)


def _apply_related_scope(query, owner_column, created_by_column, visible_user_ids: set[int] | None):
    """Apply related-user data permission to a query."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(owner_column.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    return query.filter(or_(owner_column.in_(sorted_ids), created_by_column.in_(sorted_ids)))


def _assert_related_access(
    *,
    db: Session,
    current_user: UnifiedUser,
    module: str,
    owner_id: int | None,
    created_by: int | None,
) -> None:
    """Ensure the current user can access one related CRM record."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, module)
    if visible_user_ids is None:
        return
    if {candidate for candidate in [owner_id, created_by] if candidate is not None} & visible_user_ids:
        return
    raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)


def _get_lead_or_404(db: Session, lead_id: int) -> Lead:
    """Return one active lead or raise an error."""
    item = db.query(Lead).filter(Lead.id == lead_id, Lead.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("CRM-C-LEAD-NOT_FOUND-001", "线索不存在", 404)
    return item


def _get_customer_or_404(db: Session, customer_id: int) -> Customer:
    """Return one active customer or raise an error."""
    item = db.query(Customer).filter(Customer.id == customer_id, Customer.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("CRM-C-CUSTOMER-NOT_FOUND-001", "客户不存在", 404)
    return item


def _get_or_create_rule(db: Session) -> CrmLeadRule:
    """Return the global lead rule row, creating it if missing."""
    item = db.query(CrmLeadRule).filter(CrmLeadRule.rule_key == "GLOBAL").first()
    if item is not None:
        return item
    item = CrmLeadRule(
        rule_key="GLOBAL",
        auto_assign_enabled=False,
        auto_assign_strategy="ROUND_ROBIN",
        recycle_enabled=True,
        no_follow_recycle_days=7,
        no_follow_recycle_reason="超期未跟进自动回收",
        max_claim_per_day=20,
        max_owned_leads=200,
        claim_cooldown_minutes=0,
        notify_enabled=True,
        notify_before_minutes=30,
        status="ACTIVE",
        created_by=1,
        updated_by=1,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def _list_owner_options_for_module(db: Session, current_user: UnifiedUser, module: str) -> tuple[dict, list[dict]]:
    """Return selectable owner users for one C-end CRM module."""
    scope, visible_user_ids = _get_scope_user_ids(db, current_user, module)
    query = db.query(UnifiedUser.id, UnifiedUser.real_name).filter(
        UnifiedUser.is_deleted.is_(False),
        UnifiedUser.status == "ACTIVE",
    )
    if visible_user_ids is not None:
        query = query.filter(UnifiedUser.id.in_(sorted(visible_user_ids or {current_user.id})))
    users = query.order_by(UnifiedUser.real_name.asc(), UnifiedUser.id.asc()).all()
    return scope, [{"id": item[0], "name": item[1]} for item in users]


def list_c_crm_meta_options(db: Session, current_user: UnifiedUser) -> dict:
    """Return C-end CRM owner options and current data-scope hints."""
    lead_scope, lead_users = _list_owner_options_for_module(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    customer_scope, customer_users = _list_owner_options_for_module(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    return {
        "currentUser": {"id": current_user.id, "name": current_user.real_name},
        "leadOwnerScopeType": lead_scope["type"],
        "customerOwnerScopeType": customer_scope["type"],
        "leadUsers": lead_users,
        "customerUsers": customer_users,
    }


def _assert_owner_selectable(visible_user_ids: set[int] | None, owner_id: int | None) -> None:
    """Ensure a selected owner belongs to the current user's visible owner set."""
    if owner_id is None or visible_user_ids is None:
        return
    if owner_id not in visible_user_ids:
        raise AppError("CRM-C-OWNER-FORBIDDEN-001", "负责人不在当前可管理范围内", 403)


def _resolve_lead_owner_for_payload(
    db: Session,
    current_user: UnifiedUser,
    requested_owner_id: int | None,
) -> tuple[int | None, dict]:
    """Resolve C-end lead owner from payload and data scope."""
    scope, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    owner_id = current_user.id if requested_owner_id is None and scope["type"] == "SELF" else requested_owner_id
    _assert_owner_selectable(visible_user_ids, owner_id)
    return owner_id, scope


def _resolve_customer_owner_for_payload(
    db: Session,
    current_user: UnifiedUser,
    requested_owner_id: int | None,
) -> int:
    """Resolve C-end customer owner from payload and data scope."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    owner_id = requested_owner_id or current_user.id
    _assert_owner_selectable(visible_user_ids, owner_id)
    return owner_id


def serialize_c_lead(
    item: Lead,
    labels: dict[str, dict[str, str]] | None = None,
    owner_name: str | None = None,
) -> dict:
    """Serialize one C-end lead for API responses."""
    labels = labels or {}
    return {
        "id": item.id,
        "legacyId": item.legacy_id,
        "leadName": item.lead_name,
        "phone": item.phone,
        "sex": item.sex,
        "age": item.age,
        "education": item.education,
        "wechat": item.wechat,
        "customerType": item.customer_type,
        "city": item.city,
        "phoneLocation": item.phone_location,
        "address": item.address,
        "qq": item.qq,
        "email": item.email,
        "companyName": item.company_name,
        "profession": item.profession,
        "clueLevel": item.clue_level,
        "sourceCode": item.source_code,
        "channel": item.channel,
        "channelDetail": item.channel_detail,
        "stage": item.stage,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "assignStatus": item.assign_status,
        "assignCount": item.assign_count,
        "assignTime": item.assign_time,
        "intentionLevel": item.intention_level,
        "inPublicPool": item.in_public_pool,
        "poolMethod": item.pool_method,
        "lastPoolTime": item.last_pool_time,
        "returnReason": item.return_reason,
        "receiveCount": item.receive_count,
        "recycleCount": item.recycle_count,
        "conversionStatus": item.conversion_status,
        "status": item.status,
        "followStatus": item.follow_status,
        "followCount": item.follow_count,
        "mediaSource": item.media_source,
        "tags": item.tags or [],
        "adInfo": item.ad_info or {},
        "lastFollowTime": item.last_follow_time,
        "nextFollowTime": item.next_follow_time,
        "convertedCustomerId": item.converted_customer_id,
        "convertedAt": item.converted_at,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_c_customer(
    item: Customer,
    labels: dict[str, dict[str, str]] | None = None,
    owner_name: str | None = None,
) -> dict:
    """Serialize one C-end customer for API responses."""
    labels = labels or {}
    return {
        "id": item.id,
        "legacyId": item.legacy_id,
        "customerName": item.customer_name,
        "customerType": item.customer_type,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "phone": item.phone,
        "sex": item.sex,
        "age": item.age,
        "wechat": item.wechat,
        "city": item.city,
        "phoneLocation": item.phone_location,
        "address": item.address,
        "qq": item.qq,
        "email": item.email,
        "companyName": item.company_name,
        "education": item.education,
        "lifecycleStage": item.lifecycle_stage,
        "tags": item.tags or [],
        "lastFollowTime": item.last_follow_time,
        "nextFollowTime": item.next_follow_time,
        "status": item.status,
        "sourceCode": item.source_code,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_assignment_record(item: LeadAssignmentRecord, lead: Lead | None = None) -> dict:
    """Serialize one lead assignment operation record."""
    return {
        "id": item.id,
        "legacyId": item.legacy_id,
        "leadId": item.lead_id,
        "leadName": lead.lead_name if lead else None,
        "actionType": item.action_type,
        "fromOwnerId": item.from_owner_id,
        "toOwnerId": item.to_owner_id,
        "reason": item.reason,
        "content": item.content,
        "operatorId": item.operator_id,
        "operatorName": item.operator_name,
        "createdAt": _serialize_timestamp(item.created_at),
    }


def list_c_leads(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    channel: str | None = None,
    stage: str | None = None,
    follow_status: str | None = None,
    owner_id: int | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    in_public_pool: bool | None = False,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List C-end leads with backend filters and pagination."""
    query = db.query(Lead).filter(Lead.is_deleted.is_(False))
    summary_query = db.query(Lead).filter(Lead.is_deleted.is_(False))
    total_stats_query = db.query(Lead).filter(Lead.is_deleted.is_(False))
    if in_public_pool is not None:
        query = query.filter(Lead.in_public_pool.is_(in_public_pool))
        summary_query = summary_query.filter(Lead.in_public_pool.is_(in_public_pool))
        total_stats_query = total_stats_query.filter(Lead.in_public_pool.is_(in_public_pool))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    if not in_public_pool:
        query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
        summary_query = _apply_related_scope(summary_query, Lead.owner_id, Lead.created_by, visible_user_ids)
        total_stats_query = _apply_related_scope(total_stats_query, Lead.owner_id, Lead.created_by, visible_user_ids)
    channel_stats_query = total_stats_query.enable_assertions(False)
    if channel:
        channel_stats_query = channel_stats_query.filter(Lead.channel == channel)
    query, summary_query = _apply_lead_filters(
        query,
        summary_query,
        keyword,
        channel,
        stage,
        follow_status,
        owner_id,
        created_from,
        created_to,
    )
    total = query.count()
    rows = query.order_by(Lead.created_at.desc(), Lead.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    labels = _option_label_map(db)
    owner_map = _get_user_profile_map(db, {item.owner_id for item in rows if item.owner_id})
    stats = _build_lead_stats(db, total_stats_query, channel_stats_query, channel, labels)
    return [serialize_c_lead(row, labels, owner_map.get(row.owner_id, {}).get("name")) for row in rows], total, stats


def create_c_lead(db: Session, payload: CLeadCreateRequest, current_user: UnifiedUser) -> Lead:
    """Create one C-end lead."""
    data = payload.model_dump(by_alias=False)
    owner_id, _ = _resolve_lead_owner_for_payload(db, current_user, data.get("owner_id"))
    in_public_pool = owner_id is None
    now_text = _now_iso()
    item = Lead(
        lead_name=data["lead_name"],
        phone=_normalize_phone(data.get("phone")),
        sex=data.get("sex"),
        age=data.get("age"),
        education=data.get("education"),
        wechat=data.get("wechat"),
        customer_type=data.get("customer_type"),
        city=data.get("city"),
        address=data.get("address"),
        source_code=data.get("source_code"),
        channel=data.get("channel"),
        channel_detail=data.get("channel_detail"),
        stage=data.get("stage") or "new_clue",
        owner_id=owner_id,
        clue_level=data.get("clue_level"),
        media_source=data.get("media_source"),
        profession=data.get("profession"),
        assign_status="pooled" if in_public_pool else "assigned",
        in_public_pool=in_public_pool,
        pool_method="manual_import" if in_public_pool else None,
        last_pool_time=now_text if in_public_pool else None,
        follow_status="pending",
        status="ACTIVE",
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=data.get("remark"),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_c_lead(db: Session, lead_id: int, payload: CLeadUpdateRequest, current_user: UnifiedUser) -> Lead:
    """Update one C-end lead."""
    item = _get_lead_or_404(db, lead_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["lead"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    data = payload.model_dump(by_alias=False)
    owner_id, _ = _resolve_lead_owner_for_payload(db, current_user, data.get("owner_id"))
    for field in [
        "lead_name",
        "sex",
        "age",
        "education",
        "wechat",
        "customer_type",
        "city",
        "address",
        "source_code",
        "channel",
        "channel_detail",
        "stage",
        "clue_level",
        "media_source",
        "profession",
        "remark",
    ]:
        setattr(item, field, data.get(field))
    item.owner_id = owner_id
    if owner_id is None:
        item.in_public_pool = True
        item.assign_status = "pooled"
        item.pool_method = item.pool_method or "manual_import"
        item.last_pool_time = item.last_pool_time or _now_iso()
    else:
        item.in_public_pool = False
        item.assign_status = item.assign_status if item.assign_status in {"assigned", "claimed"} else "assigned"
    item.phone = _normalize_phone(data.get("phone"))
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def get_c_lead_detail(db: Session, lead_id: int, current_user: UnifiedUser) -> dict:
    """Return C-end lead detail with follow and operation records."""
    item = _get_lead_or_404(db, lead_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["lead"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    labels = _option_label_map(db)
    owner_map = _get_user_profile_map(db, {item.owner_id, item.created_by} - {None})
    follow_rows = _recent_follow_records(db, "lead", lead_id)
    creator_map = _get_user_profile_map(db, {row.created_by for row in follow_rows})
    operation_rows = (
        db.query(LeadAssignmentRecord)
        .filter(LeadAssignmentRecord.lead_id == lead_id)
        .order_by(LeadAssignmentRecord.created_at.desc(), LeadAssignmentRecord.id.desc())
        .limit(20)
        .all()
    )
    return {
        "lead": serialize_c_lead(item, labels, owner_map.get(item.owner_id, {}).get("name")),
        "followRecords": [
            serialize_follow_record(
                row,
                creator_map.get(row.created_by, {}).get("name"),
                creator_map.get(row.created_by, {}).get("avatar"),
            )
            for row in follow_rows
        ],
        "assignmentRecords": [serialize_assignment_record(row, item) for row in operation_rows],
        "confirmDealEnabled": False,
    }


def assign_c_lead(db: Session, lead_id: int, payload: CLeadAssignRequest, current_user: UnifiedUser) -> Lead:
    """Assign one lead to a user."""
    item = _get_lead_or_404(db, lead_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["lead"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    _assert_owner_selectable(visible_user_ids, payload.owner_id)
    previous_owner_id = item.owner_id
    item.owner_id = payload.owner_id
    item.latest_owner_id = previous_owner_id
    item.assign_status = "assigned"
    item.assign_count = (item.assign_count or 0) + 1
    item.assign_time = _now_iso()
    item.in_public_pool = False
    item.updated_by = current_user.id
    db.add(_build_assignment_record(item, "assign", previous_owner_id, payload.owner_id, payload.reason, current_user))
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def batch_assign_c_leads(db: Session, payload: CLeadBatchAssignRequest, current_user: UnifiedUser) -> dict:
    """Batch assign visible C-end leads to one owner."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    _assert_owner_selectable(visible_user_ids, payload.owner_id)
    unique_ids = list(dict.fromkeys(payload.lead_ids))
    assigned_count = 0
    for lead_id in unique_ids:
        item = _get_lead_or_404(db, lead_id)
        _assert_related_access(
            db=db,
            current_user=current_user,
            module=CRM_C_SCOPE_MODULES["lead"],
            owner_id=item.owner_id,
            created_by=item.created_by,
        )
        previous_owner_id = item.owner_id
        item.owner_id = payload.owner_id
        item.latest_owner_id = previous_owner_id
        item.assign_status = "assigned"
        item.assign_count = (item.assign_count or 0) + 1
        item.assign_time = _now_iso()
        item.in_public_pool = False
        item.updated_by = current_user.id
        db.add(_build_assignment_record(item, "assign", previous_owner_id, payload.owner_id, payload.reason, current_user))
        db.add(item)
        assigned_count += 1
    db.commit()
    return {"assignedCount": assigned_count}


def claim_c_lead(db: Session, lead_id: int, current_user: UnifiedUser) -> Lead:
    """Claim one lead from public pool."""
    _assert_claim_limits(db, current_user)
    item = db.query(Lead).filter(Lead.id == lead_id, Lead.is_deleted.is_(False)).with_for_update().first()
    if item is None:
        raise AppError("CRM-C-LEAD-NOT_FOUND-001", "线索不存在", 404)
    if not item.in_public_pool:
        raise AppError("CRM-C-LEAD-CLAIM-003", "线索已不在公海池", 409)
    previous_owner_id = item.owner_id
    item.owner_id = current_user.id
    item.in_public_pool = False
    item.assign_status = "claimed"
    item.receive_count = (item.receive_count or 0) + 1
    item.updated_by = current_user.id
    db.add(_build_assignment_record(item, "claim", previous_owner_id, current_user.id, None, current_user))
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def release_c_lead(db: Session, lead_id: int, payload: CLeadReleaseRequest, current_user: UnifiedUser) -> Lead:
    """Release one lead back to public pool."""
    item = _get_lead_or_404(db, lead_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["lead"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    previous_owner_id = item.owner_id
    item.latest_owner_id = previous_owner_id
    item.owner_id = None
    item.in_public_pool = True
    item.pool_method = payload.pool_method or "returned"
    item.last_pool_time = _now_iso()
    item.return_reason = payload.reason
    item.recycle_count = (item.recycle_count or 0) + 1
    item.assign_status = "pooled"
    item.updated_by = current_user.id
    db.add(_build_assignment_record(item, "release", previous_owner_id, None, payload.reason, current_user))
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def list_lead_assignment_records(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    action_type: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """List lead assignment operation records."""
    query = db.query(LeadAssignmentRecord, Lead).join(Lead, Lead.id == LeadAssignmentRecord.lead_id)
    query = query.filter(Lead.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(Lead.lead_name.ilike(pattern), Lead.phone.ilike(pattern)))
    if action_type:
        query = query.filter(LeadAssignmentRecord.action_type == action_type)
    total = query.count()
    rows = query.order_by(LeadAssignmentRecord.created_at.desc(), LeadAssignmentRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return [serialize_assignment_record(record, lead) for record, lead in rows], total


def create_lead_follow_record(
    db: Session,
    lead_id: int,
    payload: FollowRecordCreateRequest,
    current_user: UnifiedUser,
) -> FollowRecord:
    """Create one follow record for a lead and update lead follow snapshots."""
    lead = _get_lead_or_404(db, lead_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["lead"],
        owner_id=lead.owner_id,
        created_by=lead.created_by,
    )
    record = _build_follow_record("lead", lead.id, lead.stage, payload, current_user)
    lead.last_follow_time = _now_iso()
    lead.next_follow_time = payload.next_follow_time
    lead.follow_count = (lead.follow_count or 0) + 1
    lead.follow_status = "in_progress"
    lead.updated_by = current_user.id
    db.add(record)
    db.add(lead)
    db.commit()
    db.refresh(record)
    return record


def list_c_customers(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    owner_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List C-end customers with backend filters and pagination."""
    query = db.query(Customer).filter(Customer.is_deleted.is_(False))
    summary_query = db.query(Customer).filter(Customer.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    query = _apply_related_scope(query, Customer.owner_id, Customer.created_by, visible_user_ids)
    summary_query = _apply_related_scope(summary_query, Customer.owner_id, Customer.created_by, visible_user_ids)
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(Customer.customer_name.ilike(pattern), Customer.phone.ilike(pattern)))
        summary_query = summary_query.filter(or_(Customer.customer_name.ilike(pattern), Customer.phone.ilike(pattern)))
    if status:
        query = query.filter(Customer.status == status)
        summary_query = summary_query.filter(Customer.status == status)
    if owner_id:
        query = query.filter(Customer.owner_id == owner_id)
        summary_query = summary_query.filter(Customer.owner_id == owner_id)
    total = query.count()
    rows = query.order_by(Customer.created_at.desc(), Customer.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    labels = _option_label_map(db)
    owner_map = _get_user_profile_map(db, {item.owner_id for item in rows if item.owner_id})
    stats = {
        "total": summary_query.count(),
        "activeCount": summary_query.filter(Customer.status == "ACTIVE").count(),
        "pendingFollow": summary_query.filter(Customer.next_follow_time.is_not(None)).count(),
    }
    return [serialize_c_customer(row, labels, owner_map.get(row.owner_id, {}).get("name")) for row in rows], total, stats


def create_c_customer(db: Session, payload: CCustomerCreateRequest, current_user: UnifiedUser) -> Customer:
    """Create one C-end customer with phone duplicate protection."""
    phone = _normalize_phone(payload.phone)
    if phone and db.query(Customer.id).filter(Customer.phone == phone, Customer.is_deleted.is_(False)).first():
        raise AppError("CRM-C-CUSTOMER-CONFLICT-001", "手机号已存在客户", 409)
    data = payload.model_dump(by_alias=False)
    owner_id = _resolve_customer_owner_for_payload(db, current_user, data.get("owner_id"))
    item = Customer(
        customer_name=data["customer_name"],
        phone=phone,
        customer_type=data.get("customer_type"),
        owner_id=owner_id,
        sex=data.get("sex"),
        age=data.get("age"),
        wechat=data.get("wechat"),
        city=data.get("city"),
        address=data.get("address"),
        email=data.get("email"),
        company_name=data.get("company_name"),
        education=data.get("education"),
        lifecycle_stage=data.get("lifecycle_stage"),
        source_code=data.get("source_code"),
        status=data.get("status") or "ACTIVE",
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=data.get("remark"),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_c_customer(db: Session, customer_id: int, payload: CCustomerUpdateRequest, current_user: UnifiedUser) -> Customer:
    """Update one C-end customer with phone duplicate protection."""
    item = _get_customer_or_404(db, customer_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["customer"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    phone = _normalize_phone(payload.phone)
    if phone:
        exists = db.query(Customer.id).filter(
            Customer.phone == phone,
            Customer.id != item.id,
            Customer.is_deleted.is_(False),
        ).first()
        if exists:
            raise AppError("CRM-C-CUSTOMER-CONFLICT-001", "手机号已存在客户", 409)
    data = payload.model_dump(by_alias=False)
    owner_id = _resolve_customer_owner_for_payload(db, current_user, data.get("owner_id"))
    for field in [
        "customer_name",
        "customer_type",
        "sex",
        "age",
        "wechat",
        "city",
        "address",
        "email",
        "company_name",
        "education",
        "lifecycle_stage",
        "source_code",
        "status",
        "remark",
    ]:
        setattr(item, field, data.get(field))
    item.owner_id = owner_id
    item.phone = phone
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def get_c_customer_detail(db: Session, customer_id: int, current_user: UnifiedUser) -> dict:
    """Return C-end customer detail with follow records."""
    item = _get_customer_or_404(db, customer_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["customer"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    labels = _option_label_map(db)
    owner_map = _get_user_profile_map(db, {item.owner_id, item.created_by} - {None})
    follow_rows = _recent_follow_records(db, "customer", customer_id)
    creator_map = _get_user_profile_map(db, {row.created_by for row in follow_rows})
    related_leads = _related_customer_leads(db, item, current_user, labels)
    return {
        "customer": serialize_c_customer(item, labels, owner_map.get(item.owner_id, {}).get("name")),
        "followRecords": [
            serialize_follow_record(
                row,
                creator_map.get(row.created_by, {}).get("name"),
                creator_map.get(row.created_by, {}).get("avatar"),
            )
            for row in follow_rows
        ],
        "relatedLeads": related_leads,
        "confirmDealEnabled": False,
    }


def create_customer_follow_record(
    db: Session,
    customer_id: int,
    payload: FollowRecordCreateRequest,
    current_user: UnifiedUser,
) -> FollowRecord:
    """Create one follow record for a customer and update customer follow snapshots."""
    customer = _get_customer_or_404(db, customer_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["customer"],
        owner_id=customer.owner_id,
        created_by=customer.created_by,
    )
    record = _build_follow_record("customer", customer.id, None, payload, current_user)
    customer.last_follow_time = _now_iso()
    customer.next_follow_time = payload.next_follow_time
    customer.updated_by = current_user.id
    db.add(record)
    db.add(customer)
    db.commit()
    db.refresh(record)
    return record


def list_c_follow_records(
    db: Session,
    current_user: UnifiedUser,
    biz_type: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """List C-end lead and customer follow records."""
    visible_lead_ids = _visible_lead_ids(db, current_user)
    visible_customer_ids = _visible_customer_ids(db, current_user)
    query = db.query(FollowRecord).filter(FollowRecord.biz_type.in_(["lead", "customer"]))
    query = query.filter(
        or_(
            (FollowRecord.biz_type == "lead") & FollowRecord.biz_id.in_(visible_lead_ids or [-1]),
            (FollowRecord.biz_type == "customer") & FollowRecord.biz_id.in_(visible_customer_ids or [-1]),
        )
    )
    if biz_type:
        query = query.filter(FollowRecord.biz_type == biz_type)
    if keyword:
        pattern = f"%{keyword}%"
        lead_ids = [
            row[0]
            for row in db.query(Lead.id)
            .filter(Lead.id.in_(visible_lead_ids or [-1]), Lead.lead_name.ilike(pattern))
            .all()
        ]
        customer_ids = [
            row[0]
            for row in db.query(Customer.id)
            .filter(Customer.id.in_(visible_customer_ids or [-1]), Customer.customer_name.ilike(pattern))
            .all()
        ]
        query = query.filter(
            or_(
                FollowRecord.content.ilike(pattern),
                (FollowRecord.biz_type == "lead") & FollowRecord.biz_id.in_(lead_ids or [-1]),
                (FollowRecord.biz_type == "customer") & FollowRecord.biz_id.in_(customer_ids or [-1]),
            )
        )
    total = query.count()
    rows = query.order_by(FollowRecord.created_at.desc(), FollowRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return _serialize_follow_rows(db, rows), total


def list_c_follow_reminders(
    db: Session,
    current_user: UnifiedUser,
    reminder_type: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List reminders from lead and customer next follow times."""
    rows = _lead_reminder_rows(db, current_user) + _customer_reminder_rows(db, current_user)
    now_text = _now_iso()
    today_text = date.today().isoformat()
    for row in rows:
        _fill_reminder_type(row, now_text, today_text)
    if reminder_type:
        rows = [row for row in rows if row["reminderType"] == reminder_type]
    rows.sort(key=lambda row: row["nextFollowTime"] or "")
    total = len(rows)
    owner_map = _get_user_profile_map(db, {row["ownerId"] for row in rows if row["ownerId"]})
    for row in rows:
        row["ownerName"] = owner_map.get(row["ownerId"], {}).get("name")
    stats = {
        "total": total,
        "overdue": sum(1 for row in rows if row["reminderType"] == "overdue"),
        "today": sum(1 for row in rows if row["reminderType"] == "today"),
        "future": sum(1 for row in rows if row["reminderType"] == "future"),
    }
    return rows[(page - 1) * page_size : page * page_size], total, stats


def serialize_crm_lead_rule(item: CrmLeadRule) -> dict:
    """Serialize global CRM lead rule settings."""
    return {
        "id": item.id,
        "ruleKey": item.rule_key,
        "autoAssignEnabled": item.auto_assign_enabled,
        "autoAssignStrategy": item.auto_assign_strategy,
        "recycleEnabled": item.recycle_enabled,
        "noFollowRecycleDays": item.no_follow_recycle_days,
        "noFollowRecycleReason": item.no_follow_recycle_reason,
        "maxClaimPerDay": item.max_claim_per_day,
        "maxOwnedLeads": item.max_owned_leads,
        "claimCooldownMinutes": item.claim_cooldown_minutes,
        "notifyEnabled": item.notify_enabled,
        "notifyBeforeMinutes": item.notify_before_minutes,
        "settings": item.settings or {},
        "status": item.status,
        "remark": item.remark,
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def get_crm_lead_rule(db: Session) -> dict:
    """Return global CRM lead rule settings."""
    return serialize_crm_lead_rule(_get_or_create_rule(db))


def update_crm_lead_rule(db: Session, payload: CrmLeadRuleUpdateRequest, current_user: UnifiedUser) -> dict:
    """Update global CRM lead rule settings."""
    item = _get_or_create_rule(db)
    item.auto_assign_enabled = payload.auto_assign_enabled
    item.auto_assign_strategy = payload.auto_assign_strategy
    item.recycle_enabled = payload.recycle_enabled
    item.no_follow_recycle_days = payload.no_follow_recycle_days
    item.no_follow_recycle_reason = payload.no_follow_recycle_reason
    item.max_claim_per_day = payload.max_claim_per_day
    item.max_owned_leads = payload.max_owned_leads
    item.claim_cooldown_minutes = payload.claim_cooldown_minutes
    item.notify_enabled = payload.notify_enabled
    item.notify_before_minutes = payload.notify_before_minutes
    item.settings = payload.settings
    item.remark = payload.remark
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_crm_lead_rule(item)


def serialize_field_option(item: FieldOption) -> dict:
    """Serialize one field option."""
    return {
        "id": item.id,
        "fieldDefinitionId": item.field_definition_id,
        "legacyId": item.legacy_id,
        "optionValue": item.option_value,
        "optionLabel": item.option_label,
        "color": item.color,
        "extra": _serialize_jsonish(item.extra) or {},
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_field_definition(item: FieldDefinition, options: list[FieldOption] | None = None) -> dict:
    """Serialize one field definition."""
    return {
        "id": item.id,
        "fieldCode": item.field_code,
        "fieldName": item.field_name,
        "bizType": item.biz_type,
        "sourceType": item.source_type,
        "isSystem": item.is_system,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
        "updatedAt": _serialize_timestamp(item.updated_at),
        "options": [serialize_field_option(option) for option in options] if options is not None else [],
    }


def list_field_definitions(
    db: Session,
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """List field definitions with options."""
    query = db.query(FieldDefinition).filter(FieldDefinition.is_deleted.is_(False))
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(FieldDefinition.field_code.ilike(pattern), FieldDefinition.field_name.ilike(pattern)))
    if status:
        query = query.filter(FieldDefinition.status == status)
    total = query.count()
    rows = query.order_by(FieldDefinition.sort.asc(), FieldDefinition.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    option_map = _option_map_for_definitions(db, [item.id for item in rows])
    return [serialize_field_definition(item, option_map.get(item.id, [])) for item in rows], total


def list_field_option_groups(db: Session) -> dict:
    """Return active field options grouped by field code."""
    definitions = db.query(FieldDefinition).filter(FieldDefinition.is_deleted.is_(False)).all()
    options = db.query(FieldOption).filter(FieldOption.is_deleted.is_(False)).order_by(FieldOption.sort.asc(), FieldOption.id.asc()).all()
    definition_map = {item.id: item for item in definitions}
    grouped: dict[str, list[dict]] = {
        field_code: [{"value": option["value"], "label": option["label"]} for option in rows]
        for field_code, rows in CODE_FIXED_OPTIONS.items()
    }
    for option in options:
        definition = definition_map.get(option.field_definition_id)
        if definition is None:
            continue
        grouped.setdefault(definition.field_code, []).append(
            {
                "value": option.option_value,
                "label": option.option_label,
                "color": option.color,
                "status": option.status,
            }
        )
    return grouped


def create_field_definition(db: Session, payload: FieldDefinitionCreateRequest, current_user: UnifiedUser) -> dict:
    """Create one configurable field definition."""
    exists = db.query(FieldDefinition.id).filter(
        FieldDefinition.field_code == payload.field_code,
        FieldDefinition.is_deleted.is_(False),
    ).first()
    if exists:
        raise AppError("CRM-FIELD-CONFLICT-001", "字段编码已存在", 409)
    item = FieldDefinition(
        field_code=payload.field_code,
        field_name=payload.field_name,
        biz_type=payload.biz_type,
        source_type=payload.source_type,
        is_system=payload.is_system,
        sort=payload.sort,
        status=payload.status,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=payload.remark,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_field_definition(item, [])


def update_field_definition(
    db: Session,
    field_id: int,
    payload: FieldDefinitionUpdateRequest,
    current_user: UnifiedUser,
) -> dict:
    """Update one configurable field definition."""
    item = _get_field_definition_or_404(db, field_id)
    item.field_name = payload.field_name
    item.biz_type = payload.biz_type
    item.source_type = payload.source_type
    item.is_system = payload.is_system
    item.sort = payload.sort
    item.status = payload.status
    item.remark = payload.remark
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_field_definition(item, _option_map_for_definitions(db, [item.id]).get(item.id, []))


def create_field_option(
    db: Session,
    field_id: int,
    payload: FieldOptionCreateRequest,
    current_user: UnifiedUser,
) -> dict:
    """Create one field option."""
    _get_field_definition_or_404(db, field_id)
    _ensure_option_value_unique(db, field_id, payload.option_value)
    item = FieldOption(
        field_definition_id=field_id,
        option_value=payload.option_value,
        option_label=payload.option_label,
        color=payload.color,
        extra=payload.extra,
        sort=payload.sort,
        status=payload.status,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=payload.remark,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_field_option(item)


def update_field_option(
    db: Session,
    option_id: int,
    payload: FieldOptionUpdateRequest,
    current_user: UnifiedUser,
) -> dict:
    """Update one field option."""
    item = db.query(FieldOption).filter(FieldOption.id == option_id, FieldOption.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("CRM-FIELD-OPTION-NOT_FOUND-001", "字段选项不存在", 404)
    _ensure_option_value_unique(db, item.field_definition_id, payload.option_value, option_id)
    item.option_value = payload.option_value
    item.option_label = payload.option_label
    item.color = payload.color
    item.extra = payload.extra
    item.sort = payload.sort
    item.status = payload.status
    item.remark = payload.remark
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_field_option(item)


def _apply_lead_filters(query, summary_query, keyword, channel, stage, follow_status, owner_id, created_from, created_to):
    """Apply shared lead filters to list and summary queries."""
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(Lead.lead_name.ilike(pattern), Lead.phone.ilike(pattern)))
        summary_query = summary_query.filter(or_(Lead.lead_name.ilike(pattern), Lead.phone.ilike(pattern)))
    for column, value in [(Lead.channel, channel), (Lead.stage, stage), (Lead.follow_status, follow_status), (Lead.owner_id, owner_id)]:
        if value:
            query = query.filter(column == value)
            summary_query = summary_query.filter(column == value)
    if created_from:
        query = query.filter(Lead.created_at >= created_from)
        summary_query = summary_query.filter(Lead.created_at >= created_from)
    if created_to:
        query = query.filter(Lead.created_at <= created_to)
        summary_query = summary_query.filter(Lead.created_at <= created_to)
    return query, summary_query


def _build_lead_stats(db: Session, total_stats_query, channel_stats_query, selected_channel: str | None, labels: dict[str, dict[str, str]]) -> dict:
    """Build KPI stats for lead list pages."""
    today_start = datetime.combine(date.today(), datetime.min.time())
    week_start = today_start - timedelta(days=today_start.weekday())
    channel_summary = _build_channel_summary(total_stats_query, labels)
    channel_stats = _build_channel_stats(channel_stats_query, today_start, week_start) if selected_channel else None
    return {
        "total": total_stats_query.count(),
        "todayNew": total_stats_query.filter(Lead.created_at >= today_start).count(),
        "pendingFollow": total_stats_query.filter(_pending_follow_condition()).count(),
        "poolCount": total_stats_query.filter(Lead.in_public_pool.is_(True)).count(),
        "channelSummary": channel_summary,
        "channelStats": channel_stats,
    }


def _build_channel_stats(query, today_start: datetime, week_start: datetime) -> dict:
    """Build KPI stats for the selected channel tab only."""
    return {
        "todayNew": query.filter(Lead.created_at >= today_start).count(),
        "weekNew": query.filter(Lead.created_at >= week_start).count(),
        "pending": query.filter(Lead.assign_status.in_(["unassigned", "pooled"])).count(),
        "assigned": query.filter(Lead.owner_id.is_not(None), Lead.in_public_pool.is_(False)).count(),
        "conversionRate": _lead_conversion_rate(query),
    }


def _build_channel_summary(query, labels: dict[str, dict[str, str]]) -> list[dict]:
    """Build source channel tab counts for the lead list."""
    rows = (
        query.filter(_pending_follow_condition())
        .with_entities(Lead.channel, func.count(Lead.id))
        .group_by(Lead.channel)
        .order_by(func.count(Lead.id).desc())
        .all()
    )
    return [
        {
            "channel": channel,
            "count": count,
        }
        for channel, count in rows
        if channel
    ]


def _pending_follow_condition():
    """Return the shared condition for pending C-end lead follow status."""
    return Lead.follow_status == "pending"


def _lead_conversion_rate(query) -> float:
    """Calculate a lightweight conversion rate for visible leads."""
    total = query.count()
    if total == 0:
        return 0.0
    converted = query.filter(
        or_(
            Lead.conversion_status == "converted",
            Lead.follow_status == "converted",
            Lead.converted_customer_id.is_not(None),
        )
    ).count()
    return round(converted * 100 / total, 1)


def _related_customer_leads(
    db: Session,
    customer: Customer,
    current_user: UnifiedUser,
    labels: dict[str, dict[str, str]],
) -> list[dict]:
    """Return visible leads associated with a customer by phone."""
    phone = _normalize_phone(customer.phone)
    if not phone:
        return []
    query = db.query(Lead).filter(Lead.is_deleted.is_(False), Lead.phone == phone)
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
    rows = query.order_by(Lead.created_at.desc(), Lead.id.desc()).limit(20).all()
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [serialize_c_lead(row, labels, owner_map.get(row.owner_id, {}).get("name")) for row in rows]


def _build_assignment_record(lead: Lead, action_type: str, from_owner_id: int | None, to_owner_id: int | None, reason: str | None, current_user: UnifiedUser) -> LeadAssignmentRecord:
    """Build one lead assignment operation record."""
    return LeadAssignmentRecord(
        lead_id=lead.id,
        action_type=action_type,
        from_owner_id=from_owner_id,
        to_owner_id=to_owner_id,
        reason=reason,
        operator_id=current_user.id,
        operator_name=current_user.real_name,
        created_by=current_user.id,
        updated_by=current_user.id,
    )


def _assert_claim_limits(db: Session, current_user: UnifiedUser) -> None:
    """Validate daily and total claim limits for one user."""
    rule = _get_or_create_rule(db)
    today_start = datetime.combine(date.today(), datetime.min.time())
    claimed_today = db.query(LeadAssignmentRecord).filter(
        LeadAssignmentRecord.action_type == "claim",
        LeadAssignmentRecord.to_owner_id == current_user.id,
        LeadAssignmentRecord.created_at >= today_start,
    ).count()
    if rule.max_claim_per_day and claimed_today >= rule.max_claim_per_day:
        raise AppError("CRM-C-LEAD-CLAIM-001", "今日领取数量已达上限", 400)
    owned_count = db.query(Lead).filter(
        Lead.owner_id == current_user.id,
        Lead.in_public_pool.is_(False),
        Lead.is_deleted.is_(False),
    ).count()
    if rule.max_owned_leads and owned_count >= rule.max_owned_leads:
        raise AppError("CRM-C-LEAD-CLAIM-002", "当前负责线索数量已达上限", 400)


def _build_follow_record(
    biz_type: str,
    biz_id: int,
    stage_code: str | None,
    payload: FollowRecordCreateRequest,
    current_user: UnifiedUser,
) -> FollowRecord:
    """Build a follow record for lead or customer."""
    return FollowRecord(
        biz_type=biz_type,
        biz_id=biz_id,
        stage_code=stage_code,
        record_type="normal",
        follow_way=payload.follow_way,
        content=payload.content,
        next_action=payload.next_action,
        next_follow_time=payload.next_follow_time,
        attachments=payload.attachments,
        created_by=current_user.id,
    )


def _recent_follow_records(db: Session, biz_type: str, biz_id: int) -> list[FollowRecord]:
    """Return recent follow records for one C-end object."""
    return db.query(FollowRecord).filter(
        FollowRecord.biz_type == biz_type,
        FollowRecord.biz_id == biz_id,
    ).order_by(FollowRecord.created_at.desc(), FollowRecord.id.desc()).limit(20).all()


def _serialize_follow_rows(db: Session, rows: list[FollowRecord]) -> list[dict]:
    """Attach creator and business names to follow record rows."""
    creator_map = _get_user_profile_map(db, {row.created_by for row in rows})
    lead_map = {
        row.id: row.lead_name
        for row in db.query(Lead).filter(Lead.id.in_([item.biz_id for item in rows if item.biz_type == "lead"] or [-1])).all()
    }
    customer_map = {
        row.id: row.customer_name
        for row in db.query(Customer).filter(Customer.id.in_([item.biz_id for item in rows if item.biz_type == "customer"] or [-1])).all()
    }
    items = []
    for row in rows:
        payload = serialize_follow_record(
            row,
            creator_map.get(row.created_by, {}).get("name"),
            creator_map.get(row.created_by, {}).get("avatar"),
        )
        payload["bizName"] = lead_map.get(row.biz_id) if row.biz_type == "lead" else customer_map.get(row.biz_id)
        items.append(payload)
    return items


def _lead_reminder_rows(db: Session, current_user: UnifiedUser) -> list[dict]:
    """Build reminder rows from lead next follow time."""
    query = db.query(Lead).filter(Lead.is_deleted.is_(False), Lead.next_follow_time.is_not(None))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
    return [
        {
            "bizType": "lead",
            "bizId": item.id,
            "bizName": item.lead_name,
            "phone": item.phone,
            "ownerId": item.owner_id,
            "nextFollowTime": item.next_follow_time,
        }
        for item in query.all()
    ]


def _visible_lead_ids(db: Session, current_user: UnifiedUser) -> list[int]:
    """Return lead ids visible to the current user by lead data scope."""
    query = db.query(Lead.id).filter(Lead.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
    return [row[0] for row in query.all()]


def _visible_customer_ids(db: Session, current_user: UnifiedUser) -> list[int]:
    """Return customer ids visible to the current user by customer data scope."""
    query = db.query(Customer.id).filter(Customer.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    query = _apply_related_scope(query, Customer.owner_id, Customer.created_by, visible_user_ids)
    return [row[0] for row in query.all()]


def _customer_reminder_rows(db: Session, current_user: UnifiedUser) -> list[dict]:
    """Build reminder rows from customer next follow time."""
    query = db.query(Customer).filter(Customer.is_deleted.is_(False), Customer.next_follow_time.is_not(None))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    query = _apply_related_scope(query, Customer.owner_id, Customer.created_by, visible_user_ids)
    return [
        {
            "bizType": "customer",
            "bizId": item.id,
            "bizName": item.customer_name,
            "phone": item.phone,
            "ownerId": item.owner_id,
            "nextFollowTime": item.next_follow_time,
        }
        for item in query.all()
    ]


def _fill_reminder_type(row: dict, now_text: str, today_text: str) -> None:
    """Fill reminder type fields based on next follow time."""
    next_time = row["nextFollowTime"] or ""
    if next_time < now_text:
        row["reminderType"] = "overdue"
    elif next_time.startswith(today_text):
        row["reminderType"] = "today"
    else:
        row["reminderType"] = "future"


def _get_field_definition_or_404(db: Session, field_id: int) -> FieldDefinition:
    """Return one field definition or raise an error."""
    item = db.query(FieldDefinition).filter(FieldDefinition.id == field_id, FieldDefinition.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("CRM-FIELD-NOT_FOUND-001", "字段不存在", 404)
    return item


def _ensure_option_value_unique(db: Session, field_id: int, option_value: str, current_id: int | None = None) -> None:
    """Ensure one option value is unique inside a field definition."""
    query = db.query(FieldOption.id).filter(
        FieldOption.field_definition_id == field_id,
        FieldOption.option_value == option_value,
        FieldOption.is_deleted.is_(False),
    )
    if current_id is not None:
        query = query.filter(FieldOption.id != current_id)
    if query.first():
        raise AppError("CRM-FIELD-OPTION-CONFLICT-001", "字段选项值已存在", 409)


def _option_map_for_definitions(db: Session, definition_ids: list[int]) -> dict[int, list[FieldOption]]:
    """Return field options keyed by definition id."""
    option_rows = db.query(FieldOption).filter(
        FieldOption.field_definition_id.in_(definition_ids or [-1]),
        FieldOption.is_deleted.is_(False),
    ).order_by(FieldOption.sort.asc(), FieldOption.id.asc()).all()
    option_map: dict[int, list[FieldOption]] = {}
    for option in option_rows:
        option_map.setdefault(option.field_definition_id, []).append(option)
    return option_map
