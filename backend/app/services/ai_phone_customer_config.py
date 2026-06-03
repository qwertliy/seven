from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.ai_phone import (
    AiPhoneCustomerChannel,
    AiPhoneCustomerGroup,
    AiPhoneCustomerLifecycleGroup,
    AiPhoneCustomerTag,
)
from app.services.ai_phone import AiPhoneClient


def list_ai_phone_customer_lifecycle_groups(db: Session) -> dict[str, Any]:
    """Return cached AI phone customer lifecycle groups."""
    rows = (
        db.query(AiPhoneCustomerLifecycleGroup)
        .filter(AiPhoneCustomerLifecycleGroup.is_deleted.is_(False))
        .order_by(AiPhoneCustomerLifecycleGroup.id.asc())
        .all()
    )
    set_audit_target("ai_phone_customer_lifecycle", None, "AI客户生命周期管理")
    set_audit_content(f"查看AI客户生命周期管理，共{len(rows)}个分组")
    return {"items": [_serialize_lifecycle_row(row) for row in rows], "total": len(rows)}


def sync_ai_phone_customer_lifecycle_groups(db: Session, operator_id: int | None = None) -> dict[str, Any]:
    """Sync AI phone customer lifecycle groups into local cache."""
    raw_items = AiPhoneClient().list_customer_follow_status_groups()
    result = _sync_rows(
        db,
        model=AiPhoneCustomerLifecycleGroup,
        raw_items=raw_items,
        external_id_getter=lambda item, index: _text(item.get("autoId") or item.get("id") or f"lifecycle_{index}"),
        apply_payload=lambda row, item, now: _apply_lifecycle_payload(row, item, now, operator_id),
    )
    set_audit_target("ai_phone_customer_lifecycle", None, "AI客户生命周期管理")
    set_audit_content(
        f"同步AI客户生命周期：拉取{result['fetchedCount']}个，新增{result['createdCount']}个，更新{result['updatedCount']}个"
    )
    set_audit_diff(result)
    return list_ai_phone_customer_lifecycle_groups(db)


def list_ai_phone_customer_groups(db: Session, *, page: int = 1, page_size: int = 10) -> dict[str, Any]:
    """Return cached AI phone customer intention groups."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    query = db.query(AiPhoneCustomerGroup).filter(AiPhoneCustomerGroup.is_deleted.is_(False))
    total = query.count()
    rows = (
        query.order_by(AiPhoneCustomerGroup.group_level.asc(), AiPhoneCustomerGroup.id.asc())
        .offset((normalized_page - 1) * normalized_page_size)
        .limit(normalized_page_size)
        .all()
    )
    set_audit_target("ai_phone_customer_group", None, "AI客户分组管理")
    set_audit_content(f"查看AI客户分组管理，共{total}条")
    return {
        "items": [_serialize_group_row(row) for row in rows],
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": total,
    }


def sync_ai_phone_customer_groups(db: Session, *, page: int = 1, page_size: int = 10, operator_id: int | None = None) -> dict[str, Any]:
    """Sync AI phone customer groups into local cache."""
    result = AiPhoneClient().list_customer_groups(page=1, page_size=100)
    sync_result = _sync_rows(
        db,
        model=AiPhoneCustomerGroup,
        raw_items=result["items"],
        external_id_getter=lambda item, index: _text(item.get("groupId") or item.get("autoId") or item.get("id") or f"group_{index}"),
        apply_payload=lambda row, item, now: _apply_group_payload(row, item, now, operator_id),
    )
    set_audit_target("ai_phone_customer_group", None, "AI客户分组管理")
    set_audit_content(
        f"同步AI客户分组：拉取{sync_result['fetchedCount']}条，新增{sync_result['createdCount']}条，更新{sync_result['updatedCount']}条"
    )
    set_audit_diff(sync_result)
    return list_ai_phone_customer_groups(db, page=page, page_size=page_size)


def list_ai_phone_customer_channels(db: Session, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    """Return cached AI phone customer source channels."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    query = db.query(AiPhoneCustomerChannel).filter(AiPhoneCustomerChannel.is_deleted.is_(False))
    total = query.count()
    rows = (
        query.order_by(AiPhoneCustomerChannel.channel_code.asc().nullslast(), AiPhoneCustomerChannel.id.asc())
        .offset((normalized_page - 1) * normalized_page_size)
        .limit(normalized_page_size)
        .all()
    )
    set_audit_target("ai_phone_customer_channel", None, "AI客户渠道管理")
    set_audit_content(f"查看AI客户渠道管理，共{total}条")
    return {
        "items": [_serialize_channel_row(row) for row in rows],
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": total,
    }


def sync_ai_phone_customer_channels(db: Session, *, page: int = 1, page_size: int = 20, operator_id: int | None = None) -> dict[str, Any]:
    """Sync AI phone customer channels into local cache."""
    result = AiPhoneClient().list_customer_channels(page=1, page_size=100)
    sync_result = _sync_rows(
        db,
        model=AiPhoneCustomerChannel,
        raw_items=result["items"],
        external_id_getter=lambda item, index: _text(item.get("autoId") or item.get("id") or item.get("channelCode") or f"channel_{index}"),
        apply_payload=lambda row, item, now: _apply_channel_payload(row, item, now, operator_id),
    )
    set_audit_target("ai_phone_customer_channel", None, "AI客户渠道管理")
    set_audit_content(
        f"同步AI客户渠道：拉取{sync_result['fetchedCount']}条，新增{sync_result['createdCount']}条，更新{sync_result['updatedCount']}条"
    )
    set_audit_diff(sync_result)
    return list_ai_phone_customer_channels(db, page=page, page_size=page_size)


def list_ai_phone_customer_tags(db: Session, *, page: int = 1, page_size: int = 50) -> dict[str, Any]:
    """Return cached AI phone customer tags."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    query = db.query(AiPhoneCustomerTag).filter(AiPhoneCustomerTag.is_deleted.is_(False))
    total = query.count()
    rows = (
        query.order_by(AiPhoneCustomerTag.tag_type.asc(), AiPhoneCustomerTag.id.desc())
        .offset((normalized_page - 1) * normalized_page_size)
        .limit(normalized_page_size)
        .all()
    )
    statistics_rows = (
        db.query(AiPhoneCustomerTag.tag_type, func.count(AiPhoneCustomerTag.id))
        .filter(AiPhoneCustomerTag.is_deleted.is_(False))
        .group_by(AiPhoneCustomerTag.tag_type)
        .all()
    )
    statistics = {
        "systemTagsCount": sum(count for tag_type, count in statistics_rows if tag_type == 0),
        "departmentTagsCount": sum(count for tag_type, count in statistics_rows if tag_type == 1),
        "personalTagsCount": sum(count for tag_type, count in statistics_rows if tag_type == 2),
    }
    set_audit_target("ai_phone_customer_tag", None, "AI客户标签管理")
    set_audit_content(f"查看AI客户标签管理，共{total}条")
    return {
        "items": [_serialize_tag_row(row) for row in rows],
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": total,
        "statistics": statistics,
    }


def sync_ai_phone_customer_tags(db: Session, *, page: int = 1, page_size: int = 50, operator_id: int | None = None) -> dict[str, Any]:
    """Sync AI phone customer tags into local cache."""
    result = AiPhoneClient().list_customer_tags(page=1, page_size=100)
    sync_result = _sync_rows(
        db,
        model=AiPhoneCustomerTag,
        raw_items=result["items"],
        external_id_getter=lambda item, index: _text(item.get("tagId") or item.get("autoId") or item.get("id") or f"tag_{index}"),
        apply_payload=lambda row, item, now: _apply_tag_payload(row, item, now, operator_id),
    )
    set_audit_target("ai_phone_customer_tag", None, "AI客户标签管理")
    set_audit_content(
        f"同步AI客户标签：拉取{sync_result['fetchedCount']}条，新增{sync_result['createdCount']}条，更新{sync_result['updatedCount']}条"
    )
    set_audit_diff(sync_result)
    return list_ai_phone_customer_tags(db, page=page, page_size=page_size)


def _sync_rows(
    db: Session,
    *,
    model: type,
    raw_items: list[dict[str, Any]],
    external_id_getter,
    apply_payload,
) -> dict[str, int]:
    """Upsert external rows and soft-delete missing local rows."""
    now = datetime.now(UTC)
    external_ids = [external_id_getter(item, index) for index, item in enumerate(raw_items)]
    existing = {
        row.external_id: row
        for row in db.query(model).filter(model.external_id.in_(external_ids)).all()
    } if external_ids else {}
    created_count = 0
    updated_count = 0
    for index, item in enumerate(raw_items):
        external_id = external_ids[index]
        row = existing.get(external_id)
        if row is None:
            row = model(external_id=external_id)
            db.add(row)
            created_count += 1
        else:
            updated_count += 1
        apply_payload(row, item, now)
        row.is_deleted = False
    deleted_count = 0
    if external_ids:
        deleted_count = (
            db.query(model)
            .filter(model.is_deleted.is_(False), model.external_id.notin_(external_ids))
            .update({"is_deleted": True}, synchronize_session=False)
        )
    db.flush()
    return {
        "fetchedCount": len(raw_items),
        "createdCount": created_count,
        "updatedCount": updated_count,
        "deletedCount": deleted_count,
    }


def _apply_lifecycle_payload(row: AiPhoneCustomerLifecycleGroup, item: dict[str, Any], now: datetime, operator_id: int | None) -> None:
    """Apply one lifecycle group payload to cache row."""
    row.group_name = _text(item.get("name"))
    row.is_default = _bool_number(item.get("isDefault"))
    row.departments = [_serialize_department(rel) for rel in item.get("FollowStatusGroupDeptRel", []) if isinstance(rel, dict)]
    row.statuses = [_serialize_lifecycle_status(status) for status in item.get("FollowStatus", []) if isinstance(status, dict)]
    row.third_created_at = _parse_datetime(item.get("createdAt"))
    row.third_updated_at = _parse_datetime(item.get("updatedAt"))
    row.raw_payload = item
    row.last_synced_at = now
    row.updated_by = operator_id
    row.remark = _text(item.get("remark"))


def _apply_group_payload(row: AiPhoneCustomerGroup, item: dict[str, Any], now: datetime, operator_id: int | None) -> None:
    """Apply one customer group payload to cache row."""
    row.group_name = _text(item.get("groupName") or item.get("name"))
    row.group_level = _int_value(item.get("groupLevel"))
    row.group_type = _int_value(item.get("groupType"))
    row.customer_count = _int_value(item.get("customerCount"))
    row.description = _text(item.get("groupDesc") or item.get("description"))
    row.third_created_at = _parse_datetime(item.get("createdAt"))
    row.third_updated_at = _parse_datetime(item.get("updatedAt"))
    row.raw_payload = item
    row.last_synced_at = now
    row.updated_by = operator_id


def _apply_channel_payload(row: AiPhoneCustomerChannel, item: dict[str, Any], now: datetime, operator_id: int | None) -> None:
    """Apply one customer channel payload to cache row."""
    row.channel_name = _text(item.get("channelName") or item.get("name"))
    row.channel_code = _text(item.get("channelCode"))
    row.channel_type = _int_value(item.get("channelType"))
    row.customer_count = _int_value(item.get("customerCount"))
    row.can_delete = _bool_number(item.get("canDelete"))
    row.status = _int_value(item.get("status"))
    row.third_created_at = _parse_datetime(item.get("createdAt"))
    row.third_updated_at = _parse_datetime(item.get("updatedAt"))
    row.raw_payload = item
    row.last_synced_at = now
    row.updated_by = operator_id


def _apply_tag_payload(row: AiPhoneCustomerTag, item: dict[str, Any], now: datetime, operator_id: int | None) -> None:
    """Apply one customer tag payload to cache row."""
    row.tag_name = _text(item.get("tagName") or item.get("name"))
    row.tag_type = _int_value(item.get("tagType"))
    row.tag_type_text = _text(item.get("tagTypeDesc")) or _tag_type_text(row.tag_type)
    row.object_type = _int_value(item.get("tagObjType"))
    row.customer_count = _int_value(item.get("customerCount"))
    row.description = _text(item.get("tagDes") or item.get("remark"))
    row.departments = [
        {"id": _text(department.get("departmentId")), "name": _text(department.get("departmentName"))}
        for department in item.get("applyDepartmentIds", [])
        if isinstance(department, dict)
    ]
    row.creator_external_id = _text(item.get("createBy"))
    row.creator_name = _text(item.get("createByName"))
    row.third_created_at = _parse_datetime(item.get("createdAt"))
    row.third_updated_at = _parse_datetime(item.get("updatedAt"))
    row.raw_payload = item
    row.last_synced_at = now
    row.updated_by = operator_id
    row.remark = _text(item.get("remark"))


def _serialize_lifecycle_row(row: AiPhoneCustomerLifecycleGroup) -> dict[str, Any]:
    """Serialize one cached lifecycle group row."""
    return {
        "id": row.external_id,
        "name": row.group_name or "",
        "remark": row.remark or "",
        "isDefault": row.is_default,
        "createdBy": _text((row.raw_payload or {}).get("createBy")),
        "createdAt": row.third_created_at.isoformat() if row.third_created_at else None,
        "updatedAt": row.third_updated_at.isoformat() if row.third_updated_at else None,
        "departments": row.departments or [],
        "statuses": row.statuses or [],
        "rawPayload": row.raw_payload,
    }


def _serialize_lifecycle_status(item: dict[str, Any]) -> dict[str, Any]:
    """Serialize one lifecycle status payload."""
    return {
        "id": _text(item.get("autoId") or item.get("id")),
        "name": _text(item.get("name")),
        "sort": _int_value(item.get("sort")),
        "timeFlag": _bool_number(item.get("timeFlag")),
        "amountFlag": _bool_number(item.get("amountFlag")),
        "isDealed": _bool_number(item.get("isDealed")),
        "createdAt": _text(item.get("createdAt")),
        "updatedAt": _text(item.get("updatedAt")),
        "rawPayload": item,
    }


def _serialize_department(item: dict[str, Any]) -> dict[str, Any]:
    """Serialize one lifecycle department relation payload."""
    department = item.get("Department") if isinstance(item.get("Department"), dict) else {}
    return {
        "id": _text(item.get("departmentId") or department.get("autoId")),
        "name": _text(department.get("departmentName") or item.get("departmentName")),
    }


def _serialize_group_row(row: AiPhoneCustomerGroup) -> dict[str, Any]:
    """Serialize one cached customer group row."""
    return {
        "id": row.external_id,
        "name": row.group_name or "",
        "level": row.group_level,
        "levelText": _group_level_text(row.group_level),
        "type": row.group_type,
        "typeText": "系统分组" if row.group_type == 0 else "自定义分组",
        "customerCount": row.customer_count,
        "description": row.description or "",
        "createdAt": row.third_created_at.isoformat() if row.third_created_at else None,
        "updatedAt": row.third_updated_at.isoformat() if row.third_updated_at else None,
        "rawPayload": row.raw_payload,
    }


def _serialize_channel_row(row: AiPhoneCustomerChannel) -> dict[str, Any]:
    """Serialize one cached customer channel row."""
    return {
        "id": row.external_id,
        "name": row.channel_name or "",
        "code": row.channel_code or "",
        "type": row.channel_type,
        "customerCount": row.customer_count,
        "canDelete": row.can_delete,
        "status": row.status,
        "statusText": "可管理" if row.can_delete else "系统内置",
        "createdAt": row.third_created_at.isoformat() if row.third_created_at else None,
        "updatedAt": row.third_updated_at.isoformat() if row.third_updated_at else None,
        "rawPayload": row.raw_payload,
    }


def _serialize_tag_row(row: AiPhoneCustomerTag) -> dict[str, Any]:
    """Serialize one cached customer tag row."""
    return {
        "id": row.external_id,
        "name": row.tag_name or "",
        "description": row.description or "",
        "type": row.tag_type,
        "typeText": row.tag_type_text or _tag_type_text(row.tag_type),
        "objectType": row.object_type,
        "customerCount": row.customer_count,
        "createdBy": row.creator_name or row.creator_external_id or "",
        "createdAt": row.third_created_at.isoformat() if row.third_created_at else None,
        "updatedAt": row.third_updated_at.isoformat() if row.third_updated_at else None,
        "departments": row.departments or [],
        "rawPayload": row.raw_payload,
    }


def _tag_type_text(value: int) -> str:
    """Return readable customer tag type text."""
    return {0: "系统标签", 1: "部门标签", 2: "个人标签"}.get(value, "-")


def _group_level_text(value: int) -> str:
    """Return readable customer group level text."""
    return {
        1: "级别1（最高价值）",
        2: "级别2（高价值）",
        3: "级别3（中等价值）",
        4: "级别4（低价值）",
    }.get(value, f"级别{value}" if value else "-")


def _text(value: Any) -> str:
    """Return a display-safe text value."""
    return "" if value is None else str(value).strip()


def _int_value(value: Any) -> int:
    """Return an integer value with zero fallback."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _bool_number(value: Any) -> bool:
    """Return whether a third-party numeric flag is enabled."""
    if isinstance(value, bool):
        return value
    try:
        return int(value) == 1
    except (TypeError, ValueError):
        return str(value).strip().lower() in {"true", "yes", "启用", "是"}


def _parse_datetime(value: Any) -> datetime | None:
    """Parse common third-party datetime values."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        timestamp = float(value)
        if timestamp > 10_000_000_000:
            timestamp = timestamp / 1000
        return datetime.fromtimestamp(timestamp, tz=UTC)
    text = str(value).strip()
    if not text:
        return None
    try:
        normalized = text.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except ValueError:
        return None
