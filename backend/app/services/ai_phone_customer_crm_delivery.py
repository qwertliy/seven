from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.ai_phone import AiPhoneCustomer, AiPhoneCustomerBasicDetail, AiPhoneCustomerFollowRecord
from app.models.auth import UnifiedUser
from app.models.business import Customer, FollowRecord

AI_PHONE_EXTERNAL_SOURCE = "AI_PHONE"
CRM_AI_PHONE_SOURCE_CODE = "ai_phone"


def deliver_ai_phone_customers_to_crm(
    db: Session,
    *,
    customer_ids: list[int] | None = None,
    operator_id: int | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """Deliver local AI phone customers and follow records to CRM C-end tables."""
    normalized_ids = list(dict.fromkeys(int(item) for item in customer_ids or [] if item))
    query = db.query(AiPhoneCustomer).filter(AiPhoneCustomer.is_deleted.is_(False))
    if normalized_ids:
        query = query.filter(AiPhoneCustomer.id.in_(normalized_ids))
    query = query.order_by(AiPhoneCustomer.third_created_at.desc().nullslast(), AiPhoneCustomer.id.desc())
    if limit and limit > 0:
        query = query.limit(limit)
    customers = query.all()
    fallback_user_id = _fallback_user_id(db, operator_id)
    summary: dict[str, Any] = {
        "targetCount": len(customers),
        "customerCreatedCount": 0,
        "customerMatchedCount": 0,
        "customerFilledCount": 0,
        "customerFailedCount": 0,
        "followCreatedCount": 0,
        "followSkippedCount": 0,
        "followFailedCount": 0,
        "failedItems": [],
    }
    for ai_customer in customers:
        try:
            crm_customer, created, filled = _upsert_crm_customer(db, ai_customer, operator_id, fallback_user_id)
            if created:
                summary["customerCreatedCount"] += 1
            else:
                summary["customerMatchedCount"] += 1
            if filled:
                summary["customerFilledCount"] += 1
            follow_result = _deliver_follow_records(db, ai_customer, crm_customer, operator_id, fallback_user_id)
            summary["followCreatedCount"] += follow_result["createdCount"]
            summary["followSkippedCount"] += follow_result["skippedCount"]
            summary["followFailedCount"] += follow_result["failedCount"]
            if follow_result["failedItems"]:
                summary["failedItems"].extend(follow_result["failedItems"])
        except Exception as exc:
            summary["customerFailedCount"] += 1
            summary["failedItems"].append(
                {"customerId": ai_customer.id, "externalId": ai_customer.external_id, "message": str(exc)}
            )
    summary["failedItems"] = summary["failedItems"][:50]
    db.flush()
    return summary


def _upsert_crm_customer(
    db: Session,
    ai_customer: AiPhoneCustomer,
    operator_id: int | None,
    fallback_user_id: int,
) -> tuple[Customer, bool, bool]:
    """Create or fill a CRM customer from one AI phone customer."""
    external_id = ai_customer.external_id
    crm_customer = (
        db.query(Customer)
        .filter(
            Customer.external_source == AI_PHONE_EXTERNAL_SOURCE,
            Customer.external_id == external_id,
            Customer.is_deleted.is_(False),
        )
        .first()
    )
    normalized_phone = _normalize_phone(ai_customer.customer_phone)
    if crm_customer is None and normalized_phone:
        crm_customer = (
            db.query(Customer)
            .filter(
                Customer.is_deleted.is_(False),
                func.regexp_replace(Customer.phone, r"\D", "", "g") == normalized_phone,
            )
            .order_by(Customer.id.asc())
            .first()
        )

    owner_id = ai_customer.local_user_id or ai_customer.creator_local_user_id or operator_id or fallback_user_id
    profile = _profile_payload(db, ai_customer.id)
    created = crm_customer is None
    filled = False
    if created:
        crm_customer = Customer(
            customer_name=_customer_name(ai_customer, profile),
            phone=normalized_phone or _text(ai_customer.customer_phone),
            wechat=_wechat(profile),
            owner_id=owner_id,
            source_code=CRM_AI_PHONE_SOURCE_CODE,
            status="ACTIVE",
            tags=_merged_tags(ai_customer, profile) or None,
            remark=_remark(ai_customer, profile),
            external_source=AI_PHONE_EXTERNAL_SOURCE,
            external_id=external_id,
            created_by=operator_id or fallback_user_id,
            updated_by=operator_id or fallback_user_id,
        )
        db.add(crm_customer)
        db.flush()
        return crm_customer, True, True

    for attr, value in (
        ("external_source", AI_PHONE_EXTERNAL_SOURCE),
        ("external_id", external_id),
        ("customer_name", _customer_name(ai_customer, profile)),
        ("phone", normalized_phone or _text(ai_customer.customer_phone)),
        ("wechat", _wechat(profile)),
        ("owner_id", owner_id),
        ("source_code", CRM_AI_PHONE_SOURCE_CODE),
        ("tags", _merged_tags(ai_customer, profile) or None),
        ("remark", _remark(ai_customer, profile)),
    ):
        if _is_empty(getattr(crm_customer, attr, None)) and not _is_empty(value):
            setattr(crm_customer, attr, value)
            filled = True
    if filled:
        crm_customer.updated_by = operator_id or fallback_user_id
        db.add(crm_customer)
        db.flush()
    return crm_customer, False, filled


def _deliver_follow_records(
    db: Session,
    ai_customer: AiPhoneCustomer,
    crm_customer: Customer,
    operator_id: int | None,
    fallback_user_id: int,
) -> dict[str, Any]:
    """Append missing AI phone follow records to CRM follow_records."""
    rows = (
        db.query(AiPhoneCustomerFollowRecord)
        .filter(AiPhoneCustomerFollowRecord.customer_id == ai_customer.id)
        .order_by(AiPhoneCustomerFollowRecord.follow_at.asc().nullsfirst(), AiPhoneCustomerFollowRecord.id.asc())
        .all()
    )
    external_ids = [_crm_follow_external_id(row) for row in rows]
    existing = {
        row.external_id
        for row in db.query(FollowRecord.external_id)
        .filter(
            FollowRecord.external_source == AI_PHONE_EXTERNAL_SOURCE,
            FollowRecord.external_id.in_(external_ids or ["__none__"]),
        )
        .all()
    }
    result = {"createdCount": 0, "skippedCount": 0, "failedCount": 0, "failedItems": []}
    latest_follow_time = _parse_time(crm_customer.last_follow_time)
    for row in rows:
        external_id = _crm_follow_external_id(row)
        if external_id in existing:
            result["skippedCount"] += 1
            continue
        try:
            created_by = ai_customer.local_user_id or ai_customer.creator_local_user_id or operator_id or fallback_user_id
            record = FollowRecord(
                biz_type="customer",
                biz_id=crm_customer.id,
                record_type="ai_phone",
                follow_way=_follow_way(row),
                content=_follow_content(row),
                attachments=_follow_attachments(row) or None,
                external_source=AI_PHONE_EXTERNAL_SOURCE,
                external_id=external_id,
                external_payload=_follow_external_payload(row, ai_customer),
                created_by=created_by,
            )
            if row.follow_at:
                record.created_at = row.follow_at
            db.add(record)
            existing.add(external_id)
            result["createdCount"] += 1
            if row.follow_at and (latest_follow_time is None or row.follow_at > latest_follow_time):
                latest_follow_time = row.follow_at
        except Exception as exc:
            result["failedCount"] += 1
            result["failedItems"].append({"followId": row.id, "externalId": row.external_id, "message": str(exc)})
    if latest_follow_time:
        crm_customer.last_follow_time = latest_follow_time.isoformat()
        crm_customer.updated_by = operator_id or fallback_user_id
        db.add(crm_customer)
    return result


def _profile_payload(db: Session, customer_id: int) -> dict[str, Any]:
    """Return local AI customer basic detail payload."""
    detail = db.query(AiPhoneCustomerBasicDetail).filter(AiPhoneCustomerBasicDetail.customer_id == customer_id).first()
    return detail.profile_payload if detail and isinstance(detail.profile_payload, dict) else {}


def _customer_name(ai_customer: AiPhoneCustomer, profile: dict[str, Any]) -> str:
    """Return CRM customer name from AI phone fields."""
    basic = profile.get("basicInfo") if isinstance(profile.get("basicInfo"), dict) else {}
    return (
        _text(_first_value(basic, "name", "customerName"))
        or _text(ai_customer.customer_name)
        or _text(ai_customer.customer_phone)
        or f"AI客户{ai_customer.external_id}"
    )


def _wechat(profile: dict[str, Any]) -> str | None:
    """Return customer wechat value from profile payload."""
    basic = profile.get("basicInfo") if isinstance(profile.get("basicInfo"), dict) else {}
    return _text(_first_value(basic, "weixin", "wechat", "wechatNo"))


def _merged_tags(ai_customer: AiPhoneCustomer, profile: dict[str, Any]) -> list[str]:
    """Merge AI tags and interest items into CRM tags."""
    basic = profile.get("basicInfo") if isinstance(profile.get("basicInfo"), dict) else {}
    return list(dict.fromkeys(_normalize_tags(ai_customer.tags) + _normalize_tags(basic.get("tags")) + _normalize_tags(ai_customer.interest_items)))


def _remark(ai_customer: AiPhoneCustomer, profile: dict[str, Any]) -> str | None:
    """Build CRM remark from AI customer basic detail."""
    basic = profile.get("basicInfo") if isinstance(profile.get("basicInfo"), dict) else {}
    return _text(_first_value(basic, "remark")) or _text(ai_customer.remark)


def _follow_way(row: AiPhoneCustomerFollowRecord) -> str | None:
    """Map AI follow type to CRM follow way."""
    raw = row.raw_payload or {}
    follow_type = _text(_first_value(raw, "followType"))
    if follow_type == "1":
        return "phone"
    if follow_type == "42":
        return "wechat"
    if follow_type == "22":
        return "online"
    return None


def _follow_content(row: AiPhoneCustomerFollowRecord) -> str:
    """Build readable CRM follow content."""
    raw = row.raw_payload or {}
    data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
    detail = raw.get("detail") if isinstance(raw.get("detail"), dict) else {}
    parts = [
        _text(row.follow_type),
        _text(row.follow_content),
        _text(_first_value(data, "title", "content")),
    ]
    if detail:
        call_parts = []
        for key, label in (("my_phone", "本机"), ("other_phone", "对方"), ("duration", "时长")):
            value = detail.get(key)
            if value not in (None, ""):
                call_parts.append(f"{label}：{value}")
        if call_parts:
            parts.append("，".join(call_parts))
    return "；".join(list(dict.fromkeys(item for item in parts if item))) or "AI手机客户跟进"


def _follow_attachments(row: AiPhoneCustomerFollowRecord) -> list[dict[str, Any]]:
    """Build CRM follow attachments from AI follow detail."""
    raw = row.raw_payload or {}
    detail = raw.get("detail") if isinstance(raw.get("detail"), dict) else {}
    data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
    attachments: list[dict[str, Any]] = []
    voice_url = _text(_first_value(detail, "voice_url", "recordUrl", "audioUrl"))
    if voice_url:
        attachments.append({"name": "AI手机通话录音", "url": voice_url, "type": "audio"})
    for key, file_type in (("img_url", "image"), ("video_url", "video")):
        for index, url in enumerate(_normalize_tags(data.get(key)), start=1):
            attachments.append({"name": f"AI手机{file_type}{index}", "url": url, "type": file_type})
    return attachments


def _follow_external_payload(row: AiPhoneCustomerFollowRecord, ai_customer: AiPhoneCustomer) -> dict[str, Any]:
    """Build external payload stored on CRM follow record."""
    return {
        "aiCustomerId": ai_customer.id,
        "aiCustomerExternalId": ai_customer.external_id,
        "aiFollowId": row.id,
        "aiFollowExternalId": row.external_id,
        "followType": row.follow_type,
        "followUserName": row.follow_user_name,
        "followAt": row.follow_at.isoformat() if row.follow_at else None,
        "rawPayload": row.raw_payload,
    }


def _crm_follow_external_id(row: AiPhoneCustomerFollowRecord) -> str:
    """Return a stable CRM follow external id."""
    if row.external_id:
        return row.external_id
    digest = hashlib.sha1(json.dumps(row.raw_payload or {}, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    return f"follow_{digest}"


def _fallback_user_id(db: Session, operator_id: int | None) -> int:
    """Return a valid fallback user id for system-created CRM rows."""
    if operator_id:
        return operator_id
    user_id = (
        db.query(UnifiedUser.id)
        .filter(UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
        .order_by(UnifiedUser.id.asc())
        .scalar()
    )
    return int(user_id or 1)


def _normalize_tags(value: Any) -> list[str]:
    """Normalize tags from strings, lists or dict lists."""
    if isinstance(value, list):
        values: list[str] = []
        for item in value:
            if isinstance(item, dict):
                text = _text(_first_value(item, "name", "tagName", "labelName", "value", "url"))
            else:
                text = _text(item)
            if text:
                values.append(text)
        return values
    text = _text(value)
    if not text:
        return []
    return [part.strip() for part in text.replace("，", ",").split(",") if part.strip()]


def _normalize_phone(value: Any) -> str | None:
    """Normalize a phone value into digits."""
    text = "".join(ch for ch in str(value or "") if ch.isdigit())
    return text or None


def _parse_time(value: str | None) -> datetime | None:
    """Parse stored CRM follow time."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _is_empty(value: Any) -> bool:
    """Return whether a CRM field should be considered fillable."""
    return value is None or value == "" or value == []


def _first_value(item: dict[str, Any], *keys: str) -> Any:
    """Return the first non-empty value from a dict."""
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def _text(value: Any) -> str | None:
    """Normalize one value into text."""
    if value in (None, ""):
        return None
    return str(value).strip() or None
