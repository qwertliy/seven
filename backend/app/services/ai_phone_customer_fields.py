from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.core.exceptions import AppError
from app.models.ai_phone import AiPhoneCustomerField
from app.services.ai_phone import AiPhoneClient

ALLOWED_INPUT_TYPES = {1, 2, 3, 4, 5, 6, 7, 8}
INPUT_TYPE_TEXTS = {
    1: "单行文本",
    2: "多行文本",
    3: "单选",
    4: "多选",
    5: "数值",
    6: "日期",
    7: "图片",
    8: "文件",
}


def list_ai_phone_customer_fields(
    db: Session,
    *,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    """Return cached AI phone customer field definitions."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    query = db.query(AiPhoneCustomerField).filter(AiPhoneCustomerField.is_deleted.is_(False))
    search_text = (keyword or "").strip()
    if search_text:
        pattern = f"%{search_text}%"
        query = query.filter(
            or_(
                AiPhoneCustomerField.field_name.ilike(pattern),
                AiPhoneCustomerField.field_key.ilike(pattern),
                AiPhoneCustomerField.field_type.ilike(pattern),
            )
        )
    total = query.count()
    rows = (
        query.order_by(AiPhoneCustomerField.sort.asc(), AiPhoneCustomerField.id.asc())
        .offset((normalized_page - 1) * normalized_page_size)
        .limit(normalized_page_size)
        .all()
    )
    set_audit_target("ai_phone_customer_field", None, "AI客户参数配置")
    set_audit_content(f"查看AI客户参数配置列表，共{total}条")
    return {
        "items": [_serialize_field(row) for row in rows],
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": total,
    }


def sync_ai_phone_customer_fields(db: Session, operator_id: int | None = None) -> dict[str, Any]:
    """Sync AI phone customer field definitions from the third-party API."""
    now = datetime.now(UTC)
    raw_items = AiPhoneClient().list_customer_custom_fields()
    external_ids = [_field_external_id(item, index) for index, item in enumerate(raw_items)]
    existing = {
        row.external_id: row
        for row in db.query(AiPhoneCustomerField)
        .filter(AiPhoneCustomerField.external_id.in_(external_ids))
        .all()
    }
    created_count = 0
    updated_count = 0
    for index, item in enumerate(raw_items):
        external_id = external_ids[index]
        row = existing.get(external_id)
        if row is None:
            row = AiPhoneCustomerField(external_id=external_id, created_by=operator_id)
            db.add(row)
            created_count += 1
        else:
            updated_count += 1
        _apply_field_payload(row, item, index=index, now=now, operator_id=operator_id)
    db.flush()
    set_audit_target("ai_phone_customer_field", None, "AI客户参数配置")
    set_audit_content(f"同步AI客户参数配置：拉取{len(raw_items)}个，新增{created_count}个，更新{updated_count}个")
    set_audit_diff(
        {
            "fetchedCount": len(raw_items),
            "createdCount": created_count,
            "updatedCount": updated_count,
        }
    )
    return {
        "fetchedCount": len(raw_items),
        "createdCount": created_count,
        "updatedCount": updated_count,
        "items": [_serialize_field(existing.get(external_id) or db.query(AiPhoneCustomerField).filter(AiPhoneCustomerField.external_id == external_id).first()) for external_id in external_ids[:20]],
    }


def get_ai_phone_customer_field_detail(db: Session, field_id: int, operator_id: int | None = None) -> dict[str, Any]:
    """Return one cached field and refresh it from the third-party field list when possible."""
    row = _get_field_or_404(db, field_id)
    remote = _find_remote_field(row)
    if remote is not None:
        _apply_field_payload(row, remote, index=row.sort or 0, now=datetime.now(UTC), operator_id=operator_id)
        db.flush()
    set_audit_target("ai_phone_customer_field", row.id, row.field_name or row.field_key or "AI客户字段")
    set_audit_content(f"查看AI客户参数字段【{row.field_name or row.field_key or row.external_id}】详情")
    return _serialize_field(row)


def update_ai_phone_customer_field(
    db: Session,
    field_id: int,
    payload: dict[str, Any],
    operator_id: int | None = None,
) -> dict[str, Any]:
    """Update one AI phone customer field through the third-party API and refresh local cache."""
    row = _get_field_or_404(db, field_id)
    if _is_fixed_field(row):
        raise AppError("AI-PHONE-CUSTOMER-FIELD-FIXED", "固定字段不可编辑", 400)
    previous = _serialize_field(row)
    request_payload = _build_update_payload(row, payload)
    AiPhoneClient().update_customer_custom_field(request_payload)
    remote = _find_remote_field(row, fallback_payload=request_payload) or request_payload
    _apply_field_payload(row, remote, index=row.sort or 0, now=datetime.now(UTC), operator_id=operator_id)
    db.flush()
    current = _serialize_field(row)
    set_audit_target("ai_phone_customer_field", row.id, row.field_name or row.field_key or "AI客户字段")
    set_audit_content(f"编辑AI客户参数字段【{row.field_name or row.field_key or row.external_id}】")
    set_audit_diff({"before": previous, "after": current})
    return current


def delete_ai_phone_customer_field(db: Session, field_id: int, operator_id: int | None = None) -> dict[str, Any]:
    """Delete one AI phone customer field through the third-party API and soft-delete local cache."""
    row = _get_field_or_404(db, field_id)
    if _is_fixed_field(row):
        raise AppError("AI-PHONE-CUSTOMER-FIELD-FIXED", "固定字段不可删除", 400)
    delete_payload = _build_delete_payload(row)
    AiPhoneClient().delete_customer_custom_field(delete_payload)
    row.is_deleted = True
    row.updated_by = operator_id
    db.flush()
    set_audit_target("ai_phone_customer_field", row.id, row.field_name or row.field_key or "AI客户字段")
    set_audit_content(f"删除AI客户参数字段【{row.field_name or row.field_key or row.external_id}】")
    set_audit_diff({"request": delete_payload})
    return {"deleted": True, "id": row.id}


def _apply_field_payload(
    row: AiPhoneCustomerField,
    item: dict[str, Any],
    *,
    index: int,
    now: datetime,
    operator_id: int | None,
) -> None:
    """Apply one third-party field payload to a local model row."""
    row.field_name = _first_text(item, "fieldName", "name", "label", "title", "columnName")
    row.field_key = _first_text(item, "fieldKey", "field", "key", "code", "identifier", "columnKey", "prop")
    row.field_type = _first_text(item, "inputTypeText", "fieldType", "type", "controlType", "dataType", "inputType")
    row.field_category = _resolve_field_category(item)
    row.is_required = _bool_value(_first_present(item, "required", "isRequired", "must", "necessary"), default=False)
    row.enabled = _bool_value(_first_present(item, "enabled", "enable", "status", "isEnable"), default=True)
    row.sort = _int_value(_first_present(item, "sort", "sortOrder", "order", "index"), index)
    row.options = _first_present(item, "itemEnums", "options", "optionList", "values", "items")
    row.third_updated_at = _parse_datetime(_first_present(item, "updatedAt", "updateTime", "modifiedAt", "gmtModified"))
    row.raw_payload = item
    row.last_synced_at = now
    row.updated_by = operator_id
    row.is_deleted = False


def _serialize_field(row: AiPhoneCustomerField | None) -> dict[str, Any]:
    """Serialize one cached AI phone customer field."""
    if row is None:
        return {}
    return {
        "id": row.id,
        "externalId": row.external_id,
        "fieldName": row.field_name,
        "fieldKey": row.field_key,
        "fieldType": row.field_type or _first_text(row.raw_payload or {}, "inputTypeText", "type"),
        "fieldCategory": row.field_category or _first_text(row.raw_payload or {}, "tagText"),
        "isRequired": row.is_required,
        "enabled": row.enabled,
        "sort": row.sort,
        "options": row.options,
        "thirdUpdatedAt": row.third_updated_at.isoformat() if row.third_updated_at else None,
        "lastSyncedAt": row.last_synced_at.isoformat() if row.last_synced_at else None,
        "rawPayload": row.raw_payload,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _get_field_or_404(db: Session, field_id: int) -> AiPhoneCustomerField:
    """Return one active cached customer field."""
    row = (
        db.query(AiPhoneCustomerField)
        .filter(AiPhoneCustomerField.id == field_id, AiPhoneCustomerField.is_deleted.is_(False))
        .first()
    )
    if row is None:
        raise AppError("AI-PHONE-CUSTOMER-FIELD-404", "AI客户参数字段不存在", 404)
    return row


def _find_remote_field(row: AiPhoneCustomerField, fallback_payload: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Find the third-party field matching one cached row."""
    raw = row.raw_payload or {}
    auto_id = str(raw.get("autoId") or (fallback_payload or {}).get("autoId") or "").strip()
    field_key = str(row.field_key or raw.get("fieldKey") or (fallback_payload or {}).get("fieldKey") or "").strip()
    for item in AiPhoneClient().list_customer_custom_fields():
        item_auto_id = str(item.get("autoId") or "").strip()
        item_field_key = str(item.get("fieldKey") or "").strip()
        if auto_id and item_auto_id == auto_id:
            return item
        if field_key and item_field_key == field_key:
            return item
    return None


def _build_update_payload(row: AiPhoneCustomerField, payload: dict[str, Any]) -> dict[str, Any]:
    """Build the third-party update payload while preserving hidden raw fields."""
    raw = dict(row.raw_payload or {})
    if not raw.get("autoId"):
        raise AppError("AI-PHONE-CUSTOMER-FIELD-UPDATE-002", "缺少第三方字段ID，无法更新", 400)
    field_name = str(payload.get("fieldName") or "").strip()
    if not field_name:
        raise AppError("AI-PHONE-CUSTOMER-FIELD-UPDATE-003", "请输入字段名称", 400)
    input_type = _int_value(payload.get("inputType"), _int_value(raw.get("inputType"), 1))
    if input_type not in ALLOWED_INPUT_TYPES:
        raise AppError("AI-PHONE-CUSTOMER-FIELD-UPDATE-004", "字段类型只能选择单行文本、多行文本、单选、多选、数值、日期、图片、文件", 400)
    raw["fieldName"] = field_name
    raw["inputType"] = input_type
    raw["inputTypeText"] = _input_type_text(input_type, str(payload.get("fieldType") or raw.get("inputTypeText") or ""))
    raw["required"] = 1 if _bool_value(payload.get("required"), default=_bool_value(raw.get("required"), default=False)) else 0
    raw["requiredText"] = "必填" if raw["required"] else "非必填"
    raw["enable"] = 1 if _bool_value(payload.get("enable"), default=_bool_value(raw.get("enable"), default=True)) else 0
    raw["enableText"] = "启用" if raw["enable"] else "停用"
    raw["remark"] = str(payload.get("remark") or "").strip()
    options = payload.get("itemEnums")
    if isinstance(options, list):
        raw["itemEnums"] = [
            {"label": str(item.get("label") or item.get("value") or "").strip(), "value": str(item.get("value") or item.get("label") or "").strip()}
            for item in options
            if isinstance(item, dict) and str(item.get("label") or item.get("value") or "").strip()
        ]
    return raw


def _build_delete_payload(row: AiPhoneCustomerField) -> dict[str, Any]:
    """Build the third-party delete payload."""
    raw = row.raw_payload or {}
    auto_id = str(raw.get("autoId") or "").strip()
    if not auto_id:
        raise AppError("AI-PHONE-CUSTOMER-FIELD-DELETE-002", "缺少第三方字段ID，无法删除", 400)
    return {"autoId": auto_id, "objectKey": raw.get("objectKey") or "customer", "fieldKey": raw.get("fieldKey") or row.field_key}


def _input_type_text(input_type: int, fallback: str) -> str:
    """Return a readable third-party input type text."""
    return INPUT_TYPE_TEXTS.get(input_type, fallback or "未知类型")


def _is_fixed_field(row: AiPhoneCustomerField) -> bool:
    """Return whether one cached field is a third-party fixed field."""
    raw = row.raw_payload or {}
    category = str(row.field_category or raw.get("tagText") or "").strip().upper()
    if category in {"FIXED", "固定字段"} or "固定" in category:
        return True
    tag = _first_present(raw, "tag", "fieldTag", "sourceTag")
    if tag is not None and str(tag).strip() in {"1", "FIXED", "fixed", "固定字段"}:
        return True
    return _bool_value(_first_present(raw, "fixed", "isFixed"), default=False)


def _field_external_id(item: dict[str, Any], index: int) -> str:
    """Return a stable external field id from one third-party payload."""
    value = _first_text(item, "id", "fieldId", "customFieldId", "fieldKey", "field", "key", "code", "identifier")
    return value or f"field_{index}"


def _resolve_field_category(item: dict[str, Any]) -> str | None:
    """Resolve field category label from third-party payload."""
    category = _first_text(item, "tagText", "fieldCategory", "category", "fieldClass", "sourceType")
    if category:
        return category
    system_flag = _first_present(item, "system", "isSystem", "fixed", "isFixed")
    if system_flag is not None:
        return "FIXED" if _bool_value(system_flag, default=False) else "CUSTOM"
    return None


def _first_present(item: dict[str, Any], *keys: str) -> Any:
    """Return the first present non-empty value from possible keys."""
    for key in keys:
        if key in item and item[key] not in (None, ""):
            return item[key]
    return None


def _first_text(item: dict[str, Any], *keys: str) -> str | None:
    """Return the first present value as stripped text."""
    value = _first_present(item, *keys)
    if value is None:
        return None
    return str(value).strip() or None


def _bool_value(value: Any, *, default: bool) -> bool:
    """Normalize third-party boolean-like values."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "active", "enabled", "enable", "启用", "是"}:
        return True
    if text in {"0", "false", "no", "n", "inactive", "disabled", "disable", "停用", "否"}:
        return False
    return default


def _int_value(value: Any, default: int) -> int:
    """Normalize one integer-like value."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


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
