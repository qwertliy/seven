from __future__ import annotations

import json
from datetime import datetime, time
from typing import Any

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auth import SystemLog, UnifiedUser


def _system_info_from_user_agent(user_agent: str | None) -> str | None:
    """Return concise system information from one user-agent string."""
    if not user_agent:
        return None
    text = user_agent
    if "Mac OS X" in text or "Macintosh" in text:
        match = text.split("Mac OS X", 1)[1].split(")", 1)[0].strip() if "Mac OS X" in text else ""
        version = match.replace("_", ".").split(";")[0].strip()
        return f"Mac OS {version}" if version else "Mac OS"
    if "Windows NT" in text:
        version = text.split("Windows NT", 1)[1].split(";", 1)[0].split(")", 1)[0].strip()
        return f"Windows {version}" if version else "Windows"
    if "Android" in text:
        version = text.split("Android", 1)[1].split(";", 1)[0].split(")", 1)[0].strip()
        return f"Android {version}" if version else "Android"
    if "iPhone" in text or "iPad" in text:
        return "iOS"
    if "Linux" in text:
        return "Linux"
    return "未知系统"


def _browser_info_from_user_agent(user_agent: str | None) -> str | None:
    """Return concise browser name and version from one user-agent string."""
    if not user_agent:
        return None
    patterns = [
        ("Edge", r"Edg/([0-9.]+)"),
        ("Chrome", r"Chrome/([0-9.]+)"),
        ("Firefox", r"Firefox/([0-9.]+)"),
        ("Safari", r"Version/([0-9.]+).+Safari/"),
        ("Opera", r"OPR/([0-9.]+)"),
    ]
    import re

    for browser_name, pattern in patterns:
      match = re.search(pattern, user_agent)
      if match:
          version = match.group(1).split(".", 1)[0]
          return f"{browser_name} {version}"
    return "未知浏览器"


def _target_link(target_type: str | None, target_id: str | None) -> str | None:
    """Return frontend detail link for supported target objects."""
    if not target_type or not target_id:
        return None
    first_id = str(target_id).split(",", 1)[0]
    mapping = {
        "crm_c_lead": f"/crm/leads/{first_id}",
        "crm_c_customer": f"/crm/customers/{first_id}",
        "crm_enterprise": f"/crm/enterprises/{first_id}",
        "crm_opportunity": f"/crm/opportunities/{first_id}",
        "crm_project": f"/crm/projects/{first_id}",
        "crm_contract": f"/crm/contracts/{first_id}",
        "crm_c_deal": f"/crm/deals?keyword={first_id}",
        "education_student": f"/education/students/{first_id}",
        "education_course_product": f"/education/course-products/{first_id}",
        "education_course_sku": "/education/product-skus",
        "education_certificate": "/education/certificates",
        "education_work_type": "/education/certificate-basic-config",
        "education_work_level": "/education/certificate-basic-config",
        "education_work_direction": "/education/certificate-basic-config",
        "approval_instance": f"/approval/instances?keyword={first_id}",
        "auth_user": "/auth/users",
        "auth_role": "/auth/permissions",
        "auth_permission": "/auth/permissions",
    }
    return mapping.get(target_type)


def _parse_date_boundary(value: str | None, *, end: bool = False) -> datetime | None:
    """Parse one ISO date or datetime boundary."""
    if not value:
        return None
    normalized = value.strip()
    try:
        if len(normalized) <= 10:
            parsed_date = datetime.fromisoformat(normalized).date()
            return datetime.combine(parsed_date, time.max if end else time.min)
        return datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError("OPERATION-LOG-QUERY-001", "操作时间格式不正确", 400) from exc


def _json_loads(value: str | None) -> Any:
    """Parse JSON text safely for API responses."""
    if not value:
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def serialize_operation_log(item: SystemLog, *, include_detail: bool = False, include_sensitive: bool = False) -> dict:
    """Serialize one operation log row for API responses."""
    data = {
        "id": item.id,
        "requestId": item.request_id,
        "module": item.module,
        "moduleName": item.module_name,
        "action": item.action,
        "operationType": item.operation_type,
        "content": item.content,
        "operatorId": item.operator_id,
        "operatorName": item.operator_name,
        "targetType": item.target_type,
        "targetId": item.target_id,
        "targetName": item.target_name,
        "targetLink": _target_link(item.target_type, item.target_id),
        "targetDisplay": item.target_name or item.target_id,
        "requestMethod": item.request_method,
        "requestPath": item.request_path,
        "success": item.success,
        "statusCode": item.status_code,
        "resultCode": item.result_code,
        "resultMessage": item.result_message,
        "ip": item.ip,
        "browserInfo": _browser_info_from_user_agent(item.user_agent),
        "systemInfo": _system_info_from_user_agent(item.user_agent),
        "durationMs": item.duration_ms,
        "isSensitive": item.is_sensitive,
        "source": item.source,
        "createdAt": item.created_at,
        "updatedAt": item.updated_at,
    }
    if include_detail:
        data["requestParams"] = _json_loads(item.request_params) if include_sensitive else None
        data["diffData"] = _json_loads(item.diff_data) if include_sensitive else None
        data["userAgent"] = item.user_agent
        data["sensitiveHidden"] = item.is_sensitive and not include_sensitive
    return data


def list_operation_logs(
    db: Session,
    *,
    keyword: str | None = None,
    operation_type: str | None = None,
    module: str | None = None,
    operator_id: int | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    success: bool | None = None,
    is_sensitive: bool | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """List operation logs with backend pagination."""
    query = db.query(SystemLog)
    filters = []
    if keyword:
        like = f"%{keyword.strip()}%"
        filters.append(
            or_(
                SystemLog.operator_name.ilike(like),
                SystemLog.content.ilike(like),
                SystemLog.target_name.ilike(like),
                SystemLog.request_id.ilike(like),
            )
        )
    if operation_type:
        filters.append(SystemLog.operation_type == operation_type)
    if module:
        filters.append(SystemLog.module == module)
    if operator_id is not None:
        filters.append(SystemLog.operator_id == operator_id)
    if target_type:
        filters.append(SystemLog.target_type == target_type)
    if target_id:
        filters.append(SystemLog.target_id == str(target_id))
    if success is not None:
        filters.append(SystemLog.success.is_(success))
    if is_sensitive is not None:
        filters.append(SystemLog.is_sensitive.is_(is_sensitive))
    created_from_dt = _parse_date_boundary(created_from)
    created_to_dt = _parse_date_boundary(created_to, end=True)
    if created_from_dt is not None:
        filters.append(SystemLog.created_at >= created_from_dt)
    if created_to_dt is not None:
        filters.append(SystemLog.created_at <= created_to_dt)
    if filters:
        query = query.filter(and_(*filters))
    total = query.count()
    rows = (
        query.order_by(SystemLog.created_at.desc(), SystemLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return [serialize_operation_log(row) for row in rows], total


def get_operation_log_detail(db: Session, log_id: int, *, include_sensitive: bool = False) -> dict:
    """Return one operation log detail."""
    item = db.query(SystemLog).filter(SystemLog.id == log_id).first()
    if item is None:
        raise AppError("OPERATION-LOG-NOT-FOUND-001", "操作日志不存在", 404)
    return serialize_operation_log(item, include_detail=True, include_sensitive=include_sensitive)


def get_operation_log_stats(db: Session) -> dict:
    """Return operation log summary statistics for today."""
    today_start = datetime.combine(datetime.now().date(), time.min)
    today_filter = SystemLog.created_at >= today_start
    return {
        "todayOperationCount": db.query(func.count(SystemLog.id)).filter(today_filter).scalar() or 0,
        "loginCount": db.query(func.count(SystemLog.id)).filter(today_filter, SystemLog.operation_type == "LOGIN").scalar() or 0,
        "sensitiveOperationCount": db.query(func.count(SystemLog.id)).filter(today_filter, SystemLog.is_sensitive.is_(True)).scalar() or 0,
        "failedOperationCount": db.query(func.count(SystemLog.id)).filter(today_filter, SystemLog.success.is_(False)).scalar() or 0,
    }


def can_view_sensitive_log(db: Session, current_user: UnifiedUser) -> bool:
    """Return whether current user has sensitive operation log permission."""
    from app.api.deps import _get_user_permission_codes

    return "system:operation-log:sensitive" in _get_user_permission_codes(db, current_user)
