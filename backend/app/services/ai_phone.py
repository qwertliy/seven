import base64
import hashlib
import json
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import redis
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.ai_phone import AiPhoneEmployee
from app.models.auth import UnifiedCompany, UnifiedDepartment, UnifiedPost, UnifiedUser

SCRM_PREFIX = "/api-scrm/scrm"
LOGIN_PATH = "/enterprise/adminUnifiedLogin"
USER_LIST_PATH = "/enterprise/getEnterpriseUserList"
LEGACY_USER_LIST_PATH = "/scrm/enterprise/getEnterpriseUserList"
DEPARTMENT_TREE_PATH = "/enterprise/getAdminEnterpriseDepartmentTree"
CALL_RECORD_LIST_PATH = "/user/getCallRecordList"
CALL_RECORD_DETAIL_PATH = "/user/getCallRecordDetailForAdmin"
SMS_LIST_PATH = "/user/getSmsList"
WECHAT_CALL_LIST_PATH = "/wechat/getWxCallList"
VISIT_RECORD_LIST_PATH = "/user/getVisitRecordList"
PENDING_CUSTOMER_LIST_PATH = "/enterprise/getAdminPendingCustomerList"
ASSIGNED_CUSTOMER_LIST_PATH = "/enterprise/getAdminAssignedCustomerList"
PUBLIC_CUSTOMER_LIST_PATH = "/enterprise/getAdminPublicCustomerList"
CUSTOMER_BASIC_DETAIL_PATH = "/enterprise/getAdminCallCustomerBasicInfo"
CUSTOMER_FOLLOW_DETAIL_PATH = "/enterprise/getAdminCallCustomerFollowDetail"
CUSTOMER_CUSTOM_FIELDS_PATH = "/enterprise/getEnterpriseCustomFields"
CUSTOMER_CUSTOM_FIELD_UPDATE_PATH = "/enterprise/updateEnterpriseCustomField"
CUSTOMER_CUSTOM_FIELD_DELETE_PATH = "/enterprise/deleteEnterpriseCustomField"
CUSTOMER_FOLLOW_STATUS_PATH = "/follow/getEnterpriseAllFollowStatus"
CUSTOMER_GROUP_LIST_PATH = "/group/getAdminCustomerGroupList"
CUSTOMER_CHANNEL_LIST_PATH = "/channel/getChannelList"
CUSTOMER_TAG_LIST_PATH = "/tag/getAllTags"
CUSTOMER_CREATE_PATH = "/enterprise/adminCreateCustomer"
CUSTOMER_IMPORT_EXCEL_PATH = "/enterprise/importCustomersFromExcel"
CUSTOMER_IMPORT_TASK_LIST_PATH = "/enterprise/getUserImportTasks"
CUSTOMER_IMPORT_TASK_RECORD_LIST_PATH = "/enterprise/getUserImportTaskRecords"
CUSTOMER_PENDING_PUBLIC_UPDATE_PATH = "/enterprise/batchUpdatePendingCustomerInterestAndChannel"
CUSTOMER_ASSIGNED_UPDATE_PATH = "/enterprise/updateAdminCallCustomerBasicInfo"
CUSTOMER_PENDING_PUBLIC_DELETE_PATH = "/enterprise/deletePendingOrPublicCustomers"
CUSTOMER_ASSIGN_PENDING_TO_USER_PATH = "/enterprise/batchAssignCustomerToUser"
CUSTOMER_REASSIGN_ASSIGNED_TO_USER_PATH = "/enterprise/reassignAssignedCustomerToUser"
CUSTOMER_REASSIGN_PUBLIC_TO_USER_PATH = "/enterprise/reassignWatersCustomerToUser"
CUSTOMER_RECYCLE_PENDING_TO_PUBLIC_PATH = "/enterprise/batchAssignCustomerToWaters"
CUSTOMER_RECYCLE_ASSIGNED_TO_PUBLIC_PATH = "/enterprise/recycleAssignedCustomerToWaters"
DEVICE_SN_LIST_PATH = "/device/getEnterpriseBoundSnList"
DEVICE_DETAIL_PATH = "/device/loadDeviceDetail"
DEVICE_APP_LIST_PATH = "/device/loadDeviceAppList"
DEVICE_APP_USE_SUMMARY_PATH = "/device/loadDeviceAppUseSummaryData"
DEVICE_APP_USE_TIMELINE_PATH = "/device/loadDeviceAppUseTimeLineData"
SIGNALING_ACTION_PATH = "/signaling/executeAction"
LOCK_SCREEN_PATH = "/device/lockScreen"
UNLOCK_SCREEN_PATH = "/device/unlockScreen"
MDM_OPERATION_LOG_PATH = "/AiPhone/loadOperationLogList"
MDM_GEO_POSITION_PATH = "/AiPhone/loadDeviceGeoPositionList"
APP_ICON_BASE_URL = "https://mdm.qiaoxuesi.com"


def datetime_from_timestamp(value: int) -> datetime:
    """Return UTC datetime from unix timestamp seconds."""
    return datetime.fromtimestamp(value, tz=UTC)


@dataclass(frozen=True)
class AiPhoneAuth:
    token: str
    enterprise_id: str
    user_id: str | None
    expires_at: int


def get_bound_user_detail(db: Session, user_id: int) -> dict[str, Any]:
    """Return the AI phone employee record bound by local user phone."""
    user = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False))
        .first()
    )
    if user is None:
        raise AppError("AI-PHONE-USER-404", "用户不存在", 404)

    mobile = _normalize_mobile(user.phone)
    if not mobile:
        _audit_ai_phone_access(user, False, "本系统用户未配置手机号")
        return _empty_detail(user, "本系统用户未配置手机号，无法绑定 AI 手机员工")

    client = AiPhoneClient()
    result = client.find_user_by_mobile(mobile)
    if result is None:
        _audit_ai_phone_access(user, False, "未匹配到 AI 手机员工")
        return _empty_detail(user, "未在 AI 手机后台找到手机号一致的员工")

    ai_user = _build_ai_user_payload(result)
    _audit_ai_phone_access(user, True, "已匹配到 AI 手机员工", ai_user)
    return {
        "bound": True,
        "matchedMobile": mobile,
        "localUser": {
            "id": user.id,
            "realName": user.real_name,
            "phone": user.phone,
        },
        "aiUser": ai_user,
        "message": "已匹配到 AI 手机员工",
    }


def list_enterprise_users(page: int, page_size: int, keyword: str | None = None) -> dict[str, Any]:
    """Return AI phone enterprise employees from the Gankao SCRM employee list."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    search_keyword = (keyword or "").strip()
    client = AiPhoneClient()
    result = client.list_users(
        page=normalized_page,
        page_size=normalized_page_size,
        keyword=search_keyword,
    )
    items = [_build_ai_user_payload(item) for item in result["items"]]
    _audit_ai_phone_employee_list(normalized_page, normalized_page_size, search_keyword, result["total"])
    return {
        "items": items,
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": result["total"],
    }


def list_bound_enterprise_users(
    db: Session,
    page: int,
    page_size: int,
    keyword: str | None = None,
) -> dict[str, Any]:
    """Return locally cached AI phone employees with matched local users."""
    return list_local_enterprise_users(db, page=page, page_size=page_size, keyword=keyword)


def list_local_enterprise_users(
    db: Session,
    page: int,
    page_size: int,
    keyword: str | None = None,
) -> dict[str, Any]:
    """Return locally cached AI phone employees."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    search_keyword = (keyword or "").strip()
    query = db.query(AiPhoneEmployee).filter(AiPhoneEmployee.is_deleted.is_(False))
    if search_keyword:
        pattern = f"%{search_keyword}%"
        query = query.filter(
            or_(
                AiPhoneEmployee.employee_name.ilike(pattern),
                AiPhoneEmployee.mobile.ilike(pattern),
                AiPhoneEmployee.app_account.ilike(pattern),
                AiPhoneEmployee.app_nick_name.ilike(pattern),
                AiPhoneEmployee.department.ilike(pattern),
            )
        )
    total = query.count()
    rows = (
        query.order_by(AiPhoneEmployee.created_at.desc(), AiPhoneEmployee.id.desc())
        .offset((normalized_page - 1) * normalized_page_size)
        .limit(normalized_page_size)
        .all()
    )
    user_ids = sorted({row.local_user_id for row in rows if row.local_user_id})
    users = _local_user_map_by_id(db, user_ids)
    return {
        "items": [_build_local_ai_employee_payload(row, users.get(row.local_user_id)) for row in rows],
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": total,
    }


def count_unbound_ai_phone_employees(db: Session) -> int:
    """Return unbound locally cached AI phone employee count."""
    return (
        db.query(AiPhoneEmployee)
        .filter(AiPhoneEmployee.is_deleted.is_(False), AiPhoneEmployee.bind_status == "UNBOUND")
        .count()
    )


def sync_ai_phone_employees(db: Session, *, page_size: int = 100, max_pages: int = 200) -> dict[str, Any]:
    """Synchronize all AI phone employees from Gankao SCRM into local cache."""
    normalized_page_size = min(max(1, page_size), 100)
    normalized_max_pages = max(1, max_pages)
    client = AiPhoneClient()
    fetched_items: list[dict[str, Any]] = []
    total = 0
    for page in range(1, normalized_max_pages + 1):
        result = client.list_users(page=page, page_size=normalized_page_size)
        page_items = result["items"]
        fetched_items.extend(page_items)
        total = max(total, int(result.get("total") or 0))
        if len(fetched_items) >= total or len(page_items) < normalized_page_size:
            break

    now = int(time.time())
    synced_at = datetime_from_timestamp(now)
    payload_items = [_build_ai_user_payload(item) for item in fetched_items]
    mobiles = [_normalize_mobile(item.get("mobile")) for item in payload_items]
    mobile_user_map = _local_user_map_by_mobile(db, mobiles)
    existing_rows = {
        row.external_id: row
        for row in db.query(AiPhoneEmployee)
        .filter(AiPhoneEmployee.external_id.in_([_employee_external_id(item) for item in payload_items]))
        .all()
    }
    seen_external_ids: set[str] = set()
    created_count = 0
    updated_count = 0
    bound_count = 0
    unbound_count = 0
    mismatch_items: list[dict[str, Any]] = []
    for raw_item, payload in zip(fetched_items, payload_items, strict=False):
        external_id = _employee_external_id(payload)
        seen_external_ids.add(external_id)
        normalized_mobile = _normalize_mobile(payload.get("mobile"))
        local_user = mobile_user_map.get(normalized_mobile)
        bind_status = "BOUND" if local_user else "UNBOUND"
        bind_reason = "手机号匹配本地用户" if local_user else _ai_employee_unbound_reason(payload, normalized_mobile)
        row = existing_rows.get(external_id)
        if row is None:
            row = AiPhoneEmployee(external_id=external_id, created_by=1)
            db.add(row)
            created_count += 1
        else:
            updated_count += 1
        row.employee_name = payload.get("employeeName")
        row.app_account = payload.get("appAccount")
        row.app_nick_name = payload.get("appNickName")
        row.mobile = payload.get("mobile")
        row.normalized_mobile = normalized_mobile or None
        row.department = payload.get("department")
        row.position = payload.get("position")
        row.employee_status = str(payload.get("status")) if payload.get("status") is not None else None
        row.employee_status_text = payload.get("statusText")
        row.local_user_id = local_user.id if local_user else None
        row.bind_status = bind_status
        row.bind_reason = bind_reason
        row.raw_payload = raw_item
        row.last_synced_at = synced_at
        row.updated_by = 1
        if local_user:
            bound_count += 1
        else:
            unbound_count += 1
            mismatch_items.append(
                {
                    "employeeName": payload.get("employeeName"),
                    "employeeId": payload.get("employeeId"),
                    "mobile": payload.get("mobile"),
                    "department": payload.get("department"),
                    "reason": bind_reason,
                }
            )
    db.flush()
    return {
        "scannedCount": len(fetched_items),
        "queuedCount": len(fetched_items),
        "successCount": bound_count,
        "failedCount": unbound_count,
        "createdCount": created_count,
        "updatedCount": updated_count,
        "boundCount": bound_count,
        "unboundCount": unbound_count,
        "snapshot": {
            "total": total,
            "pageSize": normalized_page_size,
            "maxPages": normalized_max_pages,
            "mismatchItems": mismatch_items[:100],
        },
    }


def list_enterprise_devices(
    page: int,
    page_size: int,
    keyword: str | None = None,
    department_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Return one page of AI phone enterprise devices."""
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    search_keyword = (keyword or "").strip()
    client = AiPhoneClient()
    result = client.list_devices(keyword=search_keyword, department_ids=department_ids)
    items = [_build_device_payload(item) for item in result["items"]]
    total = len(items)
    start = (normalized_page - 1) * normalized_page_size
    paged_items = items[start : start + normalized_page_size]
    _audit_ai_phone_device_list(normalized_page, normalized_page_size, search_keyword, total)
    return {
        "items": paged_items,
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": total,
    }


def get_enterprise_device_detail(device_sn: str) -> dict[str, Any]:
    """Return AI phone device detail by device serial number."""
    normalized_sn = str(device_sn or "").strip()
    if not normalized_sn:
        raise AppError("AI-PHONE-DEVICE-001", "设备编号不能为空", 400)
    client = AiPhoneClient()
    item = client.get_device_detail(normalized_sn)
    if item is None:
        raise AppError("AI-PHONE-DEVICE-404", "设备不存在", 404)
    payload = _build_device_payload(item)
    _audit_ai_phone_device_detail(payload)
    return payload


def list_device_apps(
    device_sn: str,
    device_id: str | None = None,
    keyword: str | None = None,
) -> dict[str, Any]:
    """Return installed apps for an AI phone device."""
    normalized_sn = _normalize_required_device_sn(device_sn)
    normalized_device_id = _normalize_device_id(device_id, normalized_sn)
    search_keyword = (keyword or "").strip()
    client = AiPhoneClient()
    items = client.list_device_apps(normalized_sn, normalized_device_id, search_keyword)
    payload_items = [_build_device_app_payload(item) for item in items]
    _audit_ai_phone_device_private_view("已安装应用", normalized_sn, normalized_device_id, len(payload_items))
    return {"items": payload_items, "total": len(payload_items)}


def list_device_app_use_summary(
    device_sn: str,
    device_id: str | None = None,
    begin_date: str | None = None,
    end_date: str | None = None,
    package_name: str | None = None,
) -> dict[str, Any]:
    """Return app usage summary for an AI phone device."""
    normalized_sn = _normalize_required_device_sn(device_sn)
    normalized_device_id = _normalize_device_id(device_id, normalized_sn)
    client = AiPhoneClient()
    items = client.list_device_app_use_summary(
        device_sn=normalized_sn,
        device_id=normalized_device_id,
        begin_date=(begin_date or "").strip(),
        end_date=(end_date or "").strip(),
        package_name=(package_name or "").strip(),
    )
    payload_items = [_build_app_use_summary_payload(item) for item in items]
    total_ms = sum(int(item.get("millisecond") or 0) for item in payload_items)
    _audit_ai_phone_device_private_view("应用使用统计", normalized_sn, normalized_device_id, len(payload_items))
    return {
        "items": payload_items,
        "total": len(payload_items),
        "totalUseTime": _format_duration(total_ms),
        "totalMillisecond": total_ms,
    }


def list_device_app_use_timeline(
    device_sn: str,
    device_id: str | None = None,
    today: str | None = None,
) -> dict[str, Any]:
    """Return app usage timeline for an AI phone device."""
    normalized_sn = _normalize_required_device_sn(device_sn)
    normalized_device_id = _normalize_device_id(device_id, normalized_sn)
    client = AiPhoneClient()
    items = client.list_device_app_use_timeline(
        device_sn=normalized_sn,
        device_id=normalized_device_id,
        today=(today or "").strip(),
    )
    payload_items = [_build_app_use_timeline_payload(item) for item in items]
    total_ms = sum(int(item.get("millisecond") or 0) for item in payload_items)
    _audit_ai_phone_device_private_view("使用时间轴", normalized_sn, normalized_device_id, len(payload_items))
    return {
        "items": payload_items,
        "total": len(payload_items),
        "totalUseTime": _format_duration(total_ms),
        "totalMillisecond": total_ms,
    }


def list_device_operation_logs(
    device_sn: str,
    device_id: str | None = None,
    page: int = 1,
    page_size: int = 10,
    begin_date: str | None = None,
    end_date: str | None = None,
    keyword: str | None = None,
) -> dict[str, Any]:
    """Return operation logs for an AI phone device."""
    normalized_sn = _normalize_required_device_sn(device_sn)
    normalized_device_id = _normalize_device_id(device_id, normalized_sn)
    normalized_page = max(1, page)
    normalized_page_size = min(max(1, page_size), 100)
    client = AiPhoneClient()
    result = client.list_device_operation_logs(
        device_sn=normalized_sn,
        device_id=normalized_device_id,
        page=normalized_page,
        page_size=normalized_page_size,
        begin_date=(begin_date or "").strip(),
        end_date=(end_date or "").strip(),
        keyword=(keyword or "").strip(),
    )
    payload_items = [_build_operation_log_payload(item) for item in result["items"]]
    _audit_ai_phone_device_private_view("设备操作日志", normalized_sn, normalized_device_id, result["total"])
    return {
        "items": payload_items,
        "page": normalized_page,
        "pageSize": normalized_page_size,
        "total": result["total"],
    }


def list_device_geo_positions(
    device_sn: str,
    begin_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Return geo position footprints for an AI phone device."""
    normalized_sn = _normalize_required_device_sn(device_sn)
    client = AiPhoneClient()
    items = client.list_device_geo_positions(normalized_sn)
    payload_items = [_build_geo_position_payload(item) for item in items]
    payload_items = _filter_positions_by_date(payload_items, begin_date, end_date)
    payload_items.sort(key=lambda item: str(item.get("date") or ""), reverse=True)
    _audit_ai_phone_device_private_view("TA的足迹", normalized_sn, None, len(payload_items))
    return {"items": payload_items, "total": len(payload_items)}


def execute_device_action(
    device_sn: str,
    action: str,
    device_id: str | None = None,
    employee_no: str | None = None,
) -> dict[str, Any]:
    """Execute an AI phone device control action."""
    normalized_sn = str(device_sn or "").strip()
    normalized_action = str(action or "").strip().upper()
    if not normalized_sn:
        raise AppError("AI-PHONE-DEVICE-001", "设备编号不能为空", 400)
    client = AiPhoneClient()
    if normalized_action in {"WECHAT_SYNC_ALL", "WECHAT_SYNC_DIFF", "SHUTDOWN", "REBOOT"}:
        client.execute_signaling_action(normalized_action, [normalized_sn])
    elif normalized_action in {"LOCK_SCREEN", "UNLOCK_SCREEN"}:
        normalized_device_id = str(device_id or "").strip()
        if not normalized_device_id:
            raise AppError("AI-PHONE-DEVICE-002", "设备ID不能为空", 400)
        client.execute_screen_action(
            lock=normalized_action == "LOCK_SCREEN",
            device_id=normalized_device_id,
            device_sn=normalized_sn,
            employee_no=employee_no,
        )
    else:
        raise AppError("AI-PHONE-DEVICE-003", "不支持的设备操作", 400)
    _audit_ai_phone_device_action(normalized_sn, normalized_action)
    return {"submitted": True, "deviceSn": normalized_sn, "action": normalized_action}


class AiPhoneClient:
    """Client for the Gankao AI phone SCRM admin API."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.base_url = self.settings.ai_phone_base_url.rstrip("/")
        self.mdm_base_url = self.settings.ai_phone_mdm_base_url.rstrip("/")

    def find_user_by_mobile(self, mobile: str) -> dict[str, Any] | None:
        """Fetch AI phone employees and return the one matching the given mobile."""
        payload = {"pageNo": 1, "pageSize": 100, "searchKeyword": mobile}
        response = self._post_user_list(payload)
        items = _extract_list_items(response)

        if not isinstance(items, list):
            return None

        for item in items:
            if _extract_mobile(item) == mobile:
                return item
        return None

    def list_users(self, page: int, page_size: int, keyword: str | None = None) -> dict[str, Any]:
        """Fetch one page of AI phone enterprise employees."""
        payload = {
            "pageNo": page,
            "pageSize": page_size,
            "searchKeyword": (keyword or "").strip(),
        }
        response = self._post_user_list(payload)
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-LIST-001", "AI 手机员工列表返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_call_records(self, page: int, page_size: int) -> dict[str, Any]:
        """Fetch one page of AI phone call records."""
        response = self._post_with_auth_refresh(CALL_RECORD_LIST_PATH, {"pageNo": page, "pageSize": page_size})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-CALL-LIST-001", "AI 手机通话记录返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_departments(self) -> list[dict[str, Any]]:
        """Fetch AI phone enterprise departments."""
        response = self._post_with_auth_refresh(DEPARTMENT_TREE_PATH, {})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-DEPARTMENT-LIST-001", "AI 手机组织架构返回格式异常", 502)
        return [item for item in items if isinstance(item, dict)]

    def list_sms_records(self, page: int, page_size: int) -> dict[str, Any]:
        """Fetch one page of AI phone SMS records."""
        response = self._post_with_auth_refresh(SMS_LIST_PATH, {"pageNo": page, "pageSize": page_size})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-SMS-LIST-001", "AI 手机短信记录返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_wechat_call_records(self, page: int, page_size: int) -> dict[str, Any]:
        """Fetch one page of AI phone WeChat call records."""
        response = self._post_with_auth_refresh(WECHAT_CALL_LIST_PATH, {"pageNo": page, "pageSize": page_size})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-WECHAT-CALL-LIST-001", "AI 手机微信语音记录返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_visit_records(self, page: int, page_size: int) -> dict[str, Any]:
        """Fetch one page of AI phone visit records."""
        response = self._post_with_auth_refresh(VISIT_RECORD_LIST_PATH, {"pageNo": page, "pageSize": page_size})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-VISIT-LIST-001", "AI 手机面谈拜访记录返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def get_call_record_detail(self, external_id: str) -> dict[str, Any]:
        """Fetch one AI phone call detail by third-party call record id."""
        external_id = str(external_id or "").strip()
        if not external_id:
            raise AppError("AI-PHONE-CALL-DETAIL-001", "AI 手机通话详情缺少第三方通话ID", 400)
        return self._post_with_auth_refresh(CALL_RECORD_DETAIL_PATH, {"callRecordAutoId": external_id})

    def list_sms_records(self, page: int, page_size: int) -> dict[str, Any]:
        """Fetch one page of AI phone SMS records."""
        response = self._post_with_auth_refresh(SMS_LIST_PATH, {"pageNo": page, "pageSize": page_size})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-SMS-LIST-001", "AI 手机短信记录返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_wechat_call_records(self, page: int, page_size: int) -> dict[str, Any]:
        """Fetch one page of AI phone WeChat call records."""
        response = self._post_with_auth_refresh(WECHAT_CALL_LIST_PATH, {"pageNo": page, "pageSize": page_size})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-WECHAT-CALL-LIST-001", "AI 手机微信语音记录返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_visit_records(self, page: int, page_size: int) -> dict[str, Any]:
        """Fetch one page of AI phone visit records."""
        response = self._post_with_auth_refresh(VISIT_RECORD_LIST_PATH, {"pageNo": page, "pageSize": page_size})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-VISIT-LIST-001", "AI 手机面谈拜访记录返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_pending_customers(self, page: int, page_size: int) -> dict[str, Any]:
        """Fetch one page of pending AI phone customers."""
        response = self._post_with_auth_refresh(PENDING_CUSTOMER_LIST_PATH, {"pageNo": page, "pageSize": page_size})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-PENDING-CUSTOMER-LIST-001", "AI 手机待分配客户列表返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_assigned_customers(self, page: int, page_size: int) -> dict[str, Any]:
        """Fetch one page of assigned AI phone customers."""
        response = self._post_with_auth_refresh(ASSIGNED_CUSTOMER_LIST_PATH, {"pageNo": page, "pageSize": page_size})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-ASSIGNED-CUSTOMER-LIST-001", "AI 手机已分配客户列表返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_public_customers(self, page: int, page_size: int) -> dict[str, Any]:
        """Fetch one page of public-pool AI phone customers."""
        response = self._post_with_auth_refresh(PUBLIC_CUSTOMER_LIST_PATH, {"pageNo": page, "pageSize": page_size})
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-PUBLIC-CUSTOMER-LIST-001", "AI 手机公海客户列表返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def get_customer_basic_detail(self, external_id: str) -> dict[str, Any]:
        """Fetch one AI phone customer basic detail by third-party customer id."""
        payload = _customer_detail_payload(external_id)
        return self._post_with_auth_refresh(CUSTOMER_BASIC_DETAIL_PATH, payload)

    def get_customer_follow_detail(self, external_id: str, page: int = 1, page_size: int = 100) -> dict[str, Any]:
        """Fetch one AI phone customer follow detail by third-party customer id."""
        payload = _customer_detail_payload(external_id)
        payload.update({"pageNo": page, "pageSize": page_size})
        return self._post_with_auth_refresh(CUSTOMER_FOLLOW_DETAIL_PATH, payload)

    def list_customer_custom_fields(self) -> list[dict[str, Any]]:
        """Fetch AI phone customer custom field definitions."""
        response = self._post_with_auth_refresh(CUSTOMER_CUSTOM_FIELDS_PATH, {})
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-FIELD-LIST-002", _response_error_message(response) or "AI 手机客户字段接口调用失败", 502)
        items = _extract_list_items(response)
        data = response.get("data")
        if items is None and isinstance(data, dict):
            for key in ("fields", "fieldList", "customFields", "customFieldList", "customerFields"):
                candidate = data.get(key)
                if isinstance(candidate, list):
                    items = candidate
                    break
        if not isinstance(items, list):
            raise AppError("AI-PHONE-CUSTOMER-FIELD-LIST-001", "AI 手机客户字段返回格式异常", 502)
        return [item for item in items if isinstance(item, dict)]

    def update_customer_custom_field(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Update one AI phone customer custom field definition."""
        response = self._post_with_auth_refresh(CUSTOMER_CUSTOM_FIELD_UPDATE_PATH, payload)
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-FIELD-UPDATE-001", _response_error_message(response) or "AI 手机客户字段更新失败", 502)
        return response

    def delete_customer_custom_field(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Delete one AI phone customer custom field definition."""
        response = self._post_with_auth_refresh(CUSTOMER_CUSTOM_FIELD_DELETE_PATH, payload)
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-FIELD-DELETE-001", _response_error_message(response) or "AI 手机客户字段删除失败", 502)
        return response

    def list_customer_follow_status_groups(self) -> list[dict[str, Any]]:
        """Fetch AI phone customer lifecycle follow status groups."""
        response = self._post_with_auth_refresh(CUSTOMER_FOLLOW_STATUS_PATH, {})
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-LIFECYCLE-002", _response_error_message(response) or "AI 手机客户生命周期接口调用失败", 502)
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-CUSTOMER-LIFECYCLE-001", "AI 手机客户生命周期返回格式异常", 502)
        return [item for item in items if isinstance(item, dict)]

    def list_customer_groups(self, page: int = 1, page_size: int = 10) -> dict[str, Any]:
        """Fetch AI phone customer intention groups."""
        normalized_page = max(1, page)
        normalized_page_size = min(max(1, page_size), 100)
        response = self._post_with_auth_refresh(
            CUSTOMER_GROUP_LIST_PATH,
            {"pageNo": normalized_page, "pageSize": normalized_page_size},
        )
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-GROUP-002", _response_error_message(response) or "AI 手机客户分组接口调用失败", 502)
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-CUSTOMER-GROUP-001", "AI 手机客户分组返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_customer_channels(self, page: int = 1, page_size: int = 20) -> dict[str, Any]:
        """Fetch AI phone customer source channels."""
        normalized_page = max(1, page)
        normalized_page_size = min(max(1, page_size), 100)
        response = self._post_with_auth_refresh(
            CUSTOMER_CHANNEL_LIST_PATH,
            {"pageNo": normalized_page, "pageSize": normalized_page_size},
        )
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-CHANNEL-002", _response_error_message(response) or "AI 手机客户渠道接口调用失败", 502)
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-CUSTOMER-CHANNEL-001", "AI 手机客户渠道返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_customer_tags(self, page: int = 1, page_size: int = 50) -> dict[str, Any]:
        """Fetch AI phone customer tags."""
        normalized_page = max(1, page)
        normalized_page_size = min(max(1, page_size), 100)
        response = self._post_with_auth_refresh(
            CUSTOMER_TAG_LIST_PATH,
            {"pageNo": normalized_page, "pageSize": normalized_page_size},
        )
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-TAG-002", _response_error_message(response) or "AI 手机客户标签接口调用失败", 502)
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-CUSTOMER-TAG-001", "AI 手机客户标签返回格式异常", 502)
        data = response.get("data") if isinstance(response.get("data"), dict) else {}
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
            "statistics": data.get("tagTypeStatistics") if isinstance(data, dict) else {},
        }

    def create_customer(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create one AI phone customer in the third-party system."""
        response = self._post_with_auth_refresh(CUSTOMER_CREATE_PATH, payload)
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-CREATE-001", _response_error_message(response) or "AI 手机客户创建失败", 502)
        return response

    def import_customers_from_excel(self, file_url: str) -> dict[str, Any]:
        """Submit one AI phone customer import task."""
        response = self._post_with_auth_refresh(CUSTOMER_IMPORT_EXCEL_PATH, {"fileUrl": file_url})
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-IMPORT-001", _response_error_message(response) or "AI 手机客户导入失败", 502)
        return response

    def assign_pending_customers_to_user(self, customer_ids: list[int], follow_user_id: str) -> dict[str, Any]:
        """Assign pending AI phone customers to one third-party user."""
        return self._post_customer_write(
            CUSTOMER_ASSIGN_PENDING_TO_USER_PATH,
            {"customerIds": customer_ids, "followUserId": follow_user_id},
            "AI-PHONE-CUSTOMER-ASSIGN-001",
            "AI 手机待分配客户分配失败",
        )

    def reassign_assigned_customers_to_user(self, customer_ids: list[int], follow_user_id: str) -> dict[str, Any]:
        """Reassign assigned AI phone customers to one third-party user."""
        return self._post_customer_write(
            CUSTOMER_REASSIGN_ASSIGNED_TO_USER_PATH,
            {"customerIds": customer_ids, "followUserId": follow_user_id},
            "AI-PHONE-CUSTOMER-REASSIGN-001",
            "AI 手机已分配客户改派失败",
        )

    def reassign_public_customers_to_user(self, customer_ids: list[int], follow_user_id: str) -> dict[str, Any]:
        """Assign public-pool AI phone customers to one third-party user."""
        return self._post_customer_write(
            CUSTOMER_REASSIGN_PUBLIC_TO_USER_PATH,
            {"customerIds": customer_ids, "followUserId": follow_user_id},
            "AI-PHONE-CUSTOMER-PUBLIC-ASSIGN-001",
            "AI 手机公海客户分配失败",
        )

    def recycle_pending_customers_to_public(self, customer_ids: list[int], reason: str) -> dict[str, Any]:
        """Move pending AI phone customers into the third-party public pool."""
        return self._post_customer_write(
            CUSTOMER_RECYCLE_PENDING_TO_PUBLIC_PATH,
            {"customerIds": customer_ids, "visualType": 1, "watersReason": reason},
            "AI-PHONE-CUSTOMER-PENDING-RECYCLE-001",
            "AI 手机待分配客户回收失败",
        )

    def recycle_assigned_customers_to_public(self, customer_ids: list[int], reason: str) -> dict[str, Any]:
        """Move assigned AI phone customers into the third-party public pool."""
        return self._post_customer_write(
            CUSTOMER_RECYCLE_ASSIGNED_TO_PUBLIC_PATH,
            {"customerIds": customer_ids, "visualType": 1, "watersReason": reason},
            "AI-PHONE-CUSTOMER-ASSIGNED-RECYCLE-001",
            "AI 手机已分配客户回收失败",
        )

    def update_pending_or_public_customers(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Update editable fields for pending or public-pool AI phone customers."""
        return self._post_customer_write(
            CUSTOMER_PENDING_PUBLIC_UPDATE_PATH,
            payload,
            "AI-PHONE-CUSTOMER-PENDING-PUBLIC-UPDATE-001",
            "AI 手机待分配/公海客户编辑失败",
        )

    def update_assigned_customer_basic_info(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Update editable basic fields for one assigned AI phone customer."""
        return self._post_customer_write(
            CUSTOMER_ASSIGNED_UPDATE_PATH,
            payload,
            "AI-PHONE-CUSTOMER-ASSIGNED-UPDATE-001",
            "AI 手机已分配客户编辑失败",
        )

    def delete_pending_or_public_customers(self, customer_ids: list[int]) -> dict[str, Any]:
        """Delete pending or public-pool AI phone customers in the third-party system."""
        return self._post_customer_write(
            CUSTOMER_PENDING_PUBLIC_DELETE_PATH,
            {"customerIds": customer_ids},
            "AI-PHONE-CUSTOMER-DELETE-001",
            "AI 手机待分配/公海客户删除失败",
        )

    def list_customer_import_tasks(self, page: int = 1, page_size: int = 10) -> dict[str, Any]:
        """Fetch AI phone customer import task histories."""
        normalized_page = max(1, page)
        normalized_page_size = min(max(1, page_size), 100)
        response = self._post_with_auth_refresh(
            CUSTOMER_IMPORT_TASK_LIST_PATH,
            {"pageNo": normalized_page, "pageSize": normalized_page_size},
        )
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-IMPORT-HISTORY-001", _response_error_message(response) or "AI 手机导入历史获取失败", 502)
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-CUSTOMER-IMPORT-HISTORY-002", "AI 手机导入历史返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_customer_import_task_records(
        self,
        import_task_id: str | int,
        page: int = 1,
        page_size: int = 10,
        is_success: int = 0,
    ) -> dict[str, Any]:
        """Fetch one AI phone customer import task's row-level records."""
        normalized_page = max(1, page)
        normalized_page_size = min(max(1, page_size), 100)
        response = self._post_with_auth_refresh(
            CUSTOMER_IMPORT_TASK_RECORD_LIST_PATH,
            {
                "importTaskId": import_task_id,
                "pageNo": normalized_page,
                "pageSize": normalized_page_size,
                "isSuccess": is_success,
            },
        )
        if response.get("err"):
            raise AppError("AI-PHONE-CUSTOMER-IMPORT-RECORD-001", _response_error_message(response) or "AI 手机导入记录获取失败", 502)
        items = _extract_list_items(response)
        if not isinstance(items, list):
            raise AppError("AI-PHONE-CUSTOMER-IMPORT-RECORD-002", "AI 手机导入记录返回格式异常", 502)
        return {
            "items": [item for item in items if isinstance(item, dict)],
            "total": _extract_total(response, len(items)),
        }

    def list_devices(
        self,
        keyword: str | None = None,
        department_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """Fetch AI phone enterprise devices by SN list and detail batch API."""
        payload: dict[str, Any] = {}
        if keyword:
            payload["searchKeyword"] = keyword
        if department_ids:
            payload["departmentIds"] = department_ids
        response = self._post_with_auth_refresh(DEVICE_SN_LIST_PATH, payload)
        data = response.get("data")
        sn_list = data.get("sn_list") if isinstance(data, dict) else None
        if not isinstance(sn_list, list):
            raise AppError("AI-PHONE-DEVICE-LIST-001", "AI 手机设备列表返回格式异常", 502)
        details = self._load_device_details([str(sn) for sn in sn_list if sn])
        return {"items": details}

    def get_device_detail(self, device_sn: str) -> dict[str, Any] | None:
        """Fetch AI phone device detail by SN."""
        details = self._load_device_details([device_sn])
        return details[0] if details else None

    def execute_signaling_action(self, action: str, sn_list: list[str]) -> None:
        """Submit a signaling action to AI phone devices."""
        self._post_with_auth_refresh(SIGNALING_ACTION_PATH, {"action": action, "snList": sn_list})

    def execute_screen_action(
        self,
        lock: bool,
        device_id: str,
        device_sn: str,
        employee_no: str | None = None,
    ) -> None:
        """Submit a lock or unlock action to an AI phone device."""
        payload = {"device_id": device_id, "device_sn": device_sn}
        if employee_no:
            payload["employee_no"] = employee_no
        self._post_with_auth_refresh(LOCK_SCREEN_PATH if lock else UNLOCK_SCREEN_PATH, payload)

    def list_device_apps(
        self,
        device_sn: str,
        device_id: str,
        keyword: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch installed apps for one device."""
        response = self._post_with_auth_refresh(
            DEVICE_APP_LIST_PATH,
            {
                "device_id": device_id,
                "device_sn": device_sn,
                "searchText": (keyword or "").strip(),
            },
        )
        return _extract_required_data_list(response, "AI-PHONE-DEVICE-APP-001", "已安装应用返回格式异常")

    def list_device_app_use_summary(
        self,
        device_sn: str,
        device_id: str,
        begin_date: str = "",
        end_date: str = "",
        package_name: str = "",
    ) -> list[dict[str, Any]]:
        """Fetch app usage summary rows for one device."""
        response = self._post_with_auth_refresh(
            DEVICE_APP_USE_SUMMARY_PATH,
            {
                "device_id": device_id,
                "device_sn": device_sn,
                "begin_date": begin_date,
                "end_date": end_date,
                "package_name": package_name,
            },
        )
        return _extract_required_data_list(response, "AI-PHONE-DEVICE-USE-001", "应用使用统计返回格式异常")

    def list_device_app_use_timeline(
        self,
        device_sn: str,
        device_id: str,
        today: str = "",
    ) -> list[dict[str, Any]]:
        """Fetch app usage timeline rows for one device."""
        response = self._post_with_auth_refresh(
            DEVICE_APP_USE_TIMELINE_PATH,
            {
                "device_id": device_id,
                "device_sn": device_sn,
                "today": today,
            },
        )
        return _extract_required_data_list(response, "AI-PHONE-DEVICE-TIMELINE-001", "使用时间轴返回格式异常")

    def list_device_operation_logs(
        self,
        device_sn: str,
        device_id: str,
        page: int,
        page_size: int,
        begin_date: str = "",
        end_date: str = "",
        keyword: str = "",
    ) -> dict[str, Any]:
        """Fetch MDM operation logs for one device."""
        response = self._post_mdm_with_auth_refresh(
            MDM_OPERATION_LOG_PATH,
            {
                "page": page,
                "limit": page_size,
                "begin_date": begin_date,
                "end_date": end_date,
                "searchText": keyword,
            },
            extra_headers={"device_id": device_id, "device_sn": device_sn},
        )
        result = response.get("result")
        data = result.get("data") if isinstance(result, dict) else None
        rows = data.get("rows") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            raise AppError("AI-PHONE-DEVICE-LOG-001", "设备操作日志返回格式异常", 502)
        return {
            "items": [item for item in rows if isinstance(item, dict)],
            "total": _extract_count(data, len(rows)) if isinstance(data, dict) else len(rows),
        }

    def list_device_geo_positions(self, device_sn: str) -> list[dict[str, Any]]:
        """Fetch MDM geo positions for one device."""
        response = self._post_mdm_with_auth_refresh(MDM_GEO_POSITION_PATH, {"sn": device_sn})
        result = response.get("result")
        data = result.get("data") if isinstance(result, dict) else None
        if not isinstance(data, list):
            raise AppError("AI-PHONE-DEVICE-GEO-001", "设备足迹返回格式异常", 502)
        return [item for item in data if isinstance(item, dict)]

    def _load_device_details(self, sn_list: list[str]) -> list[dict[str, Any]]:
        """Fetch device details in one batch."""
        normalized_sn_list = [str(sn).strip() for sn in sn_list if str(sn or "").strip()]
        if not normalized_sn_list:
            return []
        response = self._post_with_auth_refresh(DEVICE_DETAIL_PATH, {"sn_list": normalized_sn_list})
        data = response.get("data")
        items = data.get("list") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise AppError("AI-PHONE-DEVICE-DETAIL-001", "AI 手机设备详情返回格式异常", 502)
        return [item for item in items if isinstance(item, dict)]

    def _post_with_auth_refresh(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Post to an authenticated AI phone API, refreshing the token on auth errors."""
        auth = self._get_auth()
        response = self._post(path, payload, auth=auth)
        if _is_auth_error(response):
            self._clear_cached_auth()
            auth = self._login()
            response = self._post(path, payload, auth=auth)
        return response

    def _post_customer_write(self, path: str, payload: dict[str, Any], code: str, fallback_message: str) -> dict[str, Any]:
        """Post one customer write request and raise a business error on third-party failure."""
        response = self._post_with_auth_refresh(path, payload)
        if response.get("err"):
            raise AppError(code, _response_error_message(response) or fallback_message, 502)
        return response

    def _post_stream_with_auth_refresh(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Post to an authenticated streaming AI phone API and collect JSON line events."""
        auth = self._get_auth()
        response = self._post_stream(path, payload, auth=auth)
        if _is_auth_error(response):
            self._clear_cached_auth()
            auth = self._login()
            response = self._post_stream(path, payload, auth=auth)
        return response

    def _post_mdm_with_auth_refresh(
        self,
        path: str,
        payload: dict[str, Any],
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Post to an authenticated AI phone MDM API, refreshing the token on auth errors."""
        auth = self._get_auth()
        response = self._post_mdm(path, payload, auth=auth, extra_headers=extra_headers)
        if _is_auth_error(response):
            self._clear_cached_auth()
            auth = self._login()
            response = self._post_mdm(path, payload, auth=auth, extra_headers=extra_headers)
        return response

    def _post_user_list(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Request the AI phone employee list with token refresh and legacy path fallback."""
        auth = self._get_auth()
        response = self._post(USER_LIST_PATH, payload, auth=auth)
        if _is_auth_error(response):
            self._clear_cached_auth()
            auth = self._login()
            response = self._post(USER_LIST_PATH, payload, auth=auth)

        if _extract_list_items(response) is not None:
            return response

        try:
            legacy_response = self._post(LEGACY_USER_LIST_PATH, payload, auth=auth)
        except AppError as exc:
            if exc.code != "AI-PHONE-HTTP-001":
                raise
            return response
        return legacy_response

    def _get_auth(self) -> AiPhoneAuth:
        cached = self._read_cached_auth()
        if cached and cached.expires_at - int(time.time() * 1000) > 60_000:
            return cached
        return self._login()

    def _login(self) -> AiPhoneAuth:
        enterprise_name = self.settings.ai_phone_enterprise_name
        username = self.settings.ai_phone_username
        password = self.settings.ai_phone_password
        if not enterprise_name or not username or not password:
            raise AppError("AI-PHONE-CONFIG-001", "AI 手机登录配置不完整", 500)

        encrypted = _encrypt_password(password, enterprise_name, username)
        payload = {
            "enterpriseName": enterprise_name,
            "username": username,
            **encrypted,
        }
        response = self._post(LOGIN_PATH, payload, auth=None)
        data = response.get("data")
        if not isinstance(data, dict) or not data.get("token") or not data.get("enterpriseId"):
            message = _response_error_message(response) or "AI 手机后台登录失败"
            raise AppError("AI-PHONE-LOGIN-001", message, 502)

        expires_at = _parse_expires_at(data.get("expiresAt"))
        auth = AiPhoneAuth(
            token=str(data["token"]),
            enterprise_id=str(data["enterpriseId"]),
            user_id=str(data.get("userId")) if data.get("userId") is not None else None,
            expires_at=expires_at,
        )
        self._write_cached_auth(auth)
        return auth

    def _post(
        self,
        path: str,
        payload: dict[str, Any],
        auth: AiPhoneAuth | None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{SCRM_PREFIX}{path}"
        headers = {
            "Content-Type": "application/json",
            "app-version": "1.0.0",
            "platform": "web",
            "device-id": f"web-{int(time.time() * 1000)}",
        }
        if auth is not None:
            headers["authorization"] = auth.token
            headers["enterprise-id"] = auth.enterprise_id
            if auth.user_id:
                headers["user-id"] = auth.user_id

        request = Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read().decode("utf-8")
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            message = _http_error_message(raw) or f"HTTP {exc.code}"
            raise AppError("AI-PHONE-HTTP-001", f"AI 手机接口请求失败：{message}", 502) from exc
        except URLError as exc:
            raise AppError("AI-PHONE-HTTP-002", f"AI 手机接口连接失败：{exc.reason}", 502) from exc

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise AppError("AI-PHONE-HTTP-003", "AI 手机接口返回格式异常", 502) from exc
        if not isinstance(parsed, dict):
            raise AppError("AI-PHONE-HTTP-003", "AI 手机接口返回格式异常", 502)
        return parsed

    def _post_stream(
        self,
        path: str,
        payload: dict[str, Any],
        auth: AiPhoneAuth | None,
    ) -> dict[str, Any]:
        """Post to a streaming SCRM endpoint and return collected response events."""
        url = f"{self.base_url}{SCRM_PREFIX}{path}"
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream, application/json, text/plain, */*",
            "app-version": "1.0.0",
            "platform": "web",
            "device-id": f"web-{int(time.time() * 1000)}",
        }
        if auth is not None:
            headers["authorization"] = auth.token
            headers["enterprise-id"] = auth.enterprise_id
            if auth.user_id:
                headers["user-id"] = auth.user_id

        request = Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=120) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            message = _http_error_message(raw) or f"HTTP {exc.code}"
            raise AppError("AI-PHONE-STREAM-HTTP-001", f"AI 手机流式接口请求失败：{message}", 502) from exc
        except URLError as exc:
            raise AppError("AI-PHONE-STREAM-HTTP-002", f"AI 手机流式接口连接失败：{exc.reason}", 502) from exc

        events: list[Any] = []
        parsed_response: dict[str, Any] | None = None
        for line in raw.splitlines():
            text = line.strip()
            if not text:
                continue
            if text.startswith("data:"):
                text = text[5:].strip()
            if text in {"[DONE]", "DONE"}:
                continue
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                events.append({"message": text})
                continue
            if isinstance(parsed, dict):
                parsed_response = parsed
                events.append(parsed)
            else:
                events.append(parsed)
        if parsed_response is not None:
            return {**parsed_response, "streamEvents": events}
        return {"success": True, "data": {"events": events}, "streamEvents": events}

    def _post_mdm(
        self,
        path: str,
        payload: dict[str, Any],
        auth: AiPhoneAuth | None,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.mdm_base_url}/api-mdm{path}"
        headers = {
            "Content-Type": "application/json",
            "app-version": "1.0.0",
            "platform": "web",
            "device-id": f"web-{int(time.time() * 1000)}",
        }
        if auth is not None:
            headers["authorization"] = auth.token
            headers["enterprise-id"] = auth.enterprise_id
            if auth.user_id:
                headers["user-id"] = auth.user_id
        if extra_headers:
            headers.update({key: str(value) for key, value in extra_headers.items() if value is not None})

        request = Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read().decode("utf-8")
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            message = _http_error_message(raw) or f"HTTP {exc.code}"
            raise AppError("AI-PHONE-MDM-HTTP-001", f"AI 手机MDM接口请求失败：{message}", 502) from exc
        except URLError as exc:
            raise AppError("AI-PHONE-MDM-HTTP-002", f"AI 手机MDM接口连接失败：{exc.reason}", 502) from exc

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise AppError("AI-PHONE-MDM-HTTP-003", "AI 手机MDM接口返回格式异常", 502) from exc
        if not isinstance(parsed, dict):
            raise AppError("AI-PHONE-MDM-HTTP-003", "AI 手机MDM接口返回格式异常", 502)
        return parsed

    def _redis(self) -> redis.Redis:
        url = self.settings.ai_phone_redis_url or self.settings.redis_url
        return redis.Redis.from_url(url, decode_responses=True)

    def _read_cached_auth(self) -> AiPhoneAuth | None:
        try:
            raw = self._redis().get(self.settings.ai_phone_token_cache_key)
        except redis.RedisError:
            return None
        if not raw:
            return None
        try:
            data = json.loads(raw)
            return AiPhoneAuth(
                token=str(data["token"]),
                enterprise_id=str(data["enterpriseId"]),
                user_id=str(data["userId"]) if data.get("userId") is not None else None,
                expires_at=int(data["expiresAt"]),
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None

    def _write_cached_auth(self, auth: AiPhoneAuth) -> None:
        ttl = max(60, int((auth.expires_at - int(time.time() * 1000)) / 1000))
        data = {
            "token": auth.token,
            "enterpriseId": auth.enterprise_id,
            "userId": auth.user_id,
            "expiresAt": auth.expires_at,
        }
        try:
            self._redis().setex(
                self.settings.ai_phone_token_cache_key,
                ttl,
                json.dumps(data, ensure_ascii=False),
            )
        except redis.RedisError:
            return

    def _clear_cached_auth(self) -> None:
        try:
            self._redis().delete(self.settings.ai_phone_token_cache_key)
        except redis.RedisError:
            return


def _encrypt_password(password: str, enterprise_name: str, username: str) -> dict[str, str | int]:
    """Build the encrypted password payload expected by CryptoJS-based login."""
    timestamp = int(time.time() * 1000)
    nonce = os.urandom(16).hex()
    plaintext = f"{password}|{timestamp}|{nonce}"
    passphrase = hashlib.md5(f"{enterprise_name}:{username}:gankao666".encode("utf-8")).hexdigest()
    encrypted = _cryptojs_aes_encrypt(plaintext, passphrase)
    signature = hashlib.md5(
        f"{encrypted}:{timestamp}:{nonce}:{enterprise_name}:{username}".encode("utf-8")
    ).hexdigest()
    return {
        "encrypted": encrypted,
        "timestamp": timestamp,
        "nonce": nonce,
        "signature": signature,
    }


def _cryptojs_aes_encrypt(plaintext: str, passphrase: str) -> str:
    salt = os.urandom(8)
    key_iv = _evp_bytes_to_key(passphrase.encode("utf-8"), salt, 48)
    key = key_iv[:32]
    iv = key_iv[32:48]
    padder = PKCS7(128).padder()
    padded = padder.update(plaintext.encode("utf-8")) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(b"Salted__" + salt + ciphertext).decode("ascii")


def _evp_bytes_to_key(passphrase: bytes, salt: bytes, key_length: int) -> bytes:
    result = b""
    block = b""
    while len(result) < key_length:
        block = hashlib.md5(block + passphrase + salt).digest()
        result += block
    return result[:key_length]


def _build_ai_user_payload(item: dict[str, Any]) -> dict[str, Any]:
    app_user = _first_dict(item.get("appUsers")) or {}
    position_names = _extract_position_names(item)
    return {
        "externalId": str(item.get("userId") or item.get("id") or "").strip(),
        "employeeName": item.get("name"),
        "employeeId": item.get("userId"),
        "appAccount": app_user.get("userName"),
        "appNickName": app_user.get("nickName"),
        "mobile": app_user.get("mobile"),
        "position": "、".join(position_names) if position_names else item.get("position"),
        "status": item.get("status"),
        "statusText": _status_text(item.get("status")),
        "department": _extract_department_names(item),
    }


def _build_device_payload(item: dict[str, Any]) -> dict[str, Any]:
    bind_user = _extract_bind_user(item)
    activation_code = item.get("activation_code") if isinstance(item.get("activation_code"), dict) else {}
    area = activation_code.get("area") if isinstance(activation_code.get("area"), dict) else {}
    device_sn = item.get("serial_number") or item.get("device_sn") or item.get("sn")
    used_space = _safe_number(item.get("used_space") or item.get("usedSpace"))
    total_space = _safe_number(item.get("total_space") or item.get("totalSpace"))
    actual_space = _actual_space(total_space, used_space)
    battery = _safe_number(item.get("electrical_val") or item.get("battery"))
    online_status = item.get("online_status") if item.get("online_status") is not None else item.get("networkStatus")
    is_locked = bool(item.get("is_locked") or item.get("isLocked"))
    sim_mobiles = bind_user.get("currentSimMobiles") if isinstance(bind_user, dict) else None
    return {
        "deviceId": item.get("device_id") or item.get("deviceId"),
        "deviceSn": device_sn,
        "deviceName": item.get("device_nickname") or item.get("deviceName"),
        "employeeName": bind_user.get("userName") if isinstance(bind_user, dict) else None,
        "employeeId": bind_user.get("userId") if isinstance(bind_user, dict) else None,
        "departmentName": bind_user.get("departmentName") if isinstance(bind_user, dict) else None,
        "areaName": area.get("name") or item.get("areaName"),
        "status": online_status,
        "statusText": _device_status_text(online_status),
        "isLocked": is_locked,
        "brand": item.get("brand"),
        "model": item.get("model"),
        "battery": battery,
        "usedSpace": used_space,
        "actualSpace": actual_space,
        "totalSpace": total_space,
        "storagePercent": _percentage(actual_space, total_space),
        "currentSimMobile": _first_string(sim_mobiles),
        "currentSimMobiles": sim_mobiles if isinstance(sim_mobiles, list) else [],
        "dpcVersion": item.get("dpc_version") or item.get("mcVersion"),
        "romVersion": item.get("ota_version") or item.get("romVersion"),
        "androidVersion": item.get("android_version"),
        "systemVersion": item.get("android_version") or item.get("systemVersion"),
        "harmonyVersion": item.get("hm_os_version"),
        "screenStatus": item.get("screen_status"),
        "activeAt": activation_code.get("active_date") or item.get("activeAt"),
        "createdAt": item.get("created_at") or item.get("createdAt"),
        "updatedAt": item.get("updated_at") or item.get("updatedAt"),
    }


def _build_device_app_payload(item: dict[str, Any]) -> dict[str, Any]:
    status = item.get("status")
    app_type = item.get("type")
    version_name = item.get("version_name")
    version_code = item.get("version_code")
    return {
        "deviceAppId": item.get("device_app_id"),
        "appIcon": _normalize_app_icon_url(item.get("app_icon")),
        "appName": item.get("app_name"),
        "packageName": item.get("package_name"),
        "versionName": version_name,
        "versionCode": version_code,
        "versionText": f"{version_name or '-'}({version_code or '-'})",
        "status": status,
        "statusText": _app_status_text(status),
        "type": app_type,
        "typeText": _app_type_text(app_type),
        "preloadApp": bool(item.get("preload_app")),
        "notControllableApp": bool(item.get("not_controllable_app")),
        "notDeleteApp": bool(item.get("not_delete_app")),
        "isRunning": bool(item.get("is_running")),
        "controlStatusText": "不可管控" if item.get("not_controllable_app") else "可管控",
        "firstInstallTime": item.get("first_install_time"),
        "lastUpdateTime": item.get("last_update_time"),
        "createdAt": item.get("created_at"),
    }


def _build_app_use_summary_payload(item: dict[str, Any]) -> dict[str, Any]:
    days = item.get("days")
    if isinstance(days, list):
        days_text = ", ".join(str(day) for day in days if day)
    else:
        days_text = str(days) if days else ""
    millisecond = int(_safe_number(item.get("millisecond")) or 0)
    return {
        "deviceAppId": item.get("device_app_id"),
        "appIcon": _normalize_app_icon_url(item.get("app_icon")),
        "appName": item.get("app_name"),
        "packageName": item.get("package_name"),
        "appType": item.get("app_type"),
        "useTime": item.get("displayUseTime") or _format_duration(millisecond),
        "launchCount": int(_safe_number(item.get("launch_count")) or 0),
        "millisecond": millisecond,
        "tm": item.get("tm"),
        "days": days_text,
    }


def _build_app_use_timeline_payload(item: dict[str, Any]) -> dict[str, Any]:
    package_list = item.get("package_list") if isinstance(item.get("package_list"), list) else []
    apps = [
        {
            "appIcon": _normalize_app_icon_url(app.get("app_icon")),
            "appName": app.get("app_name"),
            "millisecond": int(_safe_number(app.get("millisecond")) or 0),
            "useTime": app.get("use_time") or _format_duration(_safe_number(app.get("millisecond")) or 0),
        }
        for app in package_list
        if isinstance(app, dict)
    ]
    millisecond = int(_safe_number(item.get("millisecond")) or 0)
    return {
        "time": item.get("time"),
        "code": item.get("code"),
        "codeText": item.get("display_code"),
        "millisecond": millisecond,
        "useTime": item.get("use_time") or _format_duration(millisecond),
        "apps": apps,
    }


def _build_operation_log_payload(item: dict[str, Any]) -> dict[str, Any]:
    action_detail = item.get("action_detail") if isinstance(item.get("action_detail"), dict) else {}
    return {
        "logId": item.get("log_id"),
        "operation": item.get("remark") or action_detail.get("name") or "未知操作",
        "content": item.get("content"),
        "createUser": item.get("create_user"),
        "createdAt": item.get("created_at"),
        "deviceId": item.get("device_id"),
        "ip": item.get("ip"),
        "logDate": item.get("log_date"),
        "messageType": item.get("message_type"),
        "remark": item.get("remark"),
        "updatedAt": item.get("updated_at"),
    }


def _build_geo_position_payload(item: dict[str, Any]) -> dict[str, Any]:
    province = item.get("province") or ""
    city = item.get("city") or ""
    county = item.get("county") or ""
    location = _join_location_parts(province, city, county)
    feature_name = item.get("featureName") or ""
    detail_address = f"{location}{feature_name}".strip()
    return {
        "date": item.get("date"),
        "country": item.get("country"),
        "province": province,
        "city": city,
        "county": county,
        "location": location,
        "address": feature_name or "未知地点",
        "detailAddress": detail_address or "未知地点",
    }


def _empty_detail(user: UnifiedUser, message: str) -> dict[str, Any]:
    return {
        "bound": False,
        "matchedMobile": _normalize_mobile(user.phone),
        "localUser": {
            "id": user.id,
            "realName": user.real_name,
            "phone": user.phone,
        },
        "aiUser": None,
        "message": message,
    }


def _audit_ai_phone_access(
    user: UnifiedUser,
    bound: bool,
    result: str,
    ai_user: dict[str, Any] | None = None,
) -> None:
    set_audit_target("auth_user", user.id, user.real_name)
    set_audit_content(f"查看用户【{user.real_name}】AI手机信息：{result}")
    set_audit_diff(
        {
            "localUserId": user.id,
            "localUserName": user.real_name,
            "matchedMobile": _normalize_mobile(user.phone),
            "bound": bound,
            "aiEmployeeId": ai_user.get("employeeId") if ai_user else None,
            "aiEmployeeName": ai_user.get("employeeName") if ai_user else None,
        }
    )


def _audit_ai_phone_employee_list(page: int, page_size: int, keyword: str, total: int) -> None:
    set_audit_target("ai_phone_employee", None, "AI手机员工")
    set_audit_content("查看AI手机员工列表")
    set_audit_diff(
        {
            "page": page,
            "pageSize": page_size,
            "keyword": keyword or None,
            "total": total,
        }
    )


def _audit_ai_phone_device_list(page: int, page_size: int, keyword: str, total: int) -> None:
    set_audit_target("ai_phone_device", None, "手机管控")
    set_audit_content("查看AI手机设备列表")
    set_audit_diff(
        {
            "page": page,
            "pageSize": page_size,
            "keyword": keyword or None,
            "total": total,
        }
    )


def _audit_ai_phone_device_detail(device: dict[str, Any]) -> None:
    set_audit_target("ai_phone_device", device.get("deviceSn"), device.get("deviceSn"))
    set_audit_content(f"查看AI手机设备【{device.get('deviceSn') or '-'}】详情")
    set_audit_diff(
        {
            "deviceSn": device.get("deviceSn"),
            "deviceId": device.get("deviceId"),
            "employeeName": device.get("employeeName"),
        }
    )


def _audit_ai_phone_device_action(device_sn: str, action: str) -> None:
    action_labels = {
        "WECHAT_SYNC_ALL": "微信数据全量同步",
        "WECHAT_SYNC_DIFF": "微信数据增量同步",
        "SHUTDOWN": "关机",
        "REBOOT": "重启",
        "LOCK_SCREEN": "锁屏",
        "UNLOCK_SCREEN": "解锁",
    }
    set_audit_target("ai_phone_device", device_sn, device_sn)
    set_audit_content(f"对AI手机设备【{device_sn}】执行{action_labels.get(action, action)}操作")
    set_audit_diff({"deviceSn": device_sn, "action": action})


def _audit_ai_phone_device_private_view(
    content_name: str,
    device_sn: str,
    device_id: str | None,
    total: int,
) -> None:
    set_audit_target("ai_phone_device", device_sn, device_sn)
    set_audit_content(f"查看AI手机设备【{device_sn}】{content_name}")
    set_audit_diff({"deviceSn": device_sn, "deviceId": device_id, "contentName": content_name, "total": total})


def _local_user_map_by_mobile(db: Session, mobiles: list[str]) -> dict[str, UnifiedUser]:
    normalized_mobiles = sorted({mobile for mobile in mobiles if mobile})
    if not normalized_mobiles:
        return {}

    users = (
        db.query(UnifiedUser)
        .filter(
            UnifiedUser.phone.in_(normalized_mobiles),
            UnifiedUser.is_deleted.is_(False),
        )
        .all()
    )
    department_ids = sorted({user.department_id for user in users if user.department_id})
    post_ids = sorted({user.post_id for user in users if user.post_id})
    departments = (
        db.query(UnifiedDepartment)
        .filter(
            UnifiedDepartment.id.in_(department_ids),
            UnifiedDepartment.is_deleted.is_(False),
        )
        .all()
        if department_ids
        else []
    )
    posts = (
        db.query(UnifiedPost)
        .filter(UnifiedPost.id.in_(post_ids), UnifiedPost.is_deleted.is_(False))
        .all()
        if post_ids
        else []
    )
    company_ids = sorted({department.company_id for department in departments})
    companies = (
        db.query(UnifiedCompany)
        .filter(
            UnifiedCompany.id.in_(company_ids),
            UnifiedCompany.is_deleted.is_(False),
        )
        .all()
        if company_ids
        else []
    )
    department_map = {department.id: department for department in departments}
    post_map = {post.id: post for post in posts}
    company_map = {company.id: company for company in companies}
    for user in users:
        department = department_map.get(user.department_id)
        setattr(user, "_ai_phone_department", department)
        setattr(user, "_ai_phone_post", post_map.get(user.post_id))
        setattr(
            user,
            "_ai_phone_company",
            company_map.get(department.company_id) if department else None,
        )
    return {_normalize_mobile(user.phone): user for user in users if _normalize_mobile(user.phone)}


def _local_user_map_by_id(db: Session, user_ids: list[int]) -> dict[int, UnifiedUser]:
    normalized_ids = sorted({int(user_id) for user_id in user_ids if user_id})
    if not normalized_ids:
        return {}
    users = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.id.in_(normalized_ids), UnifiedUser.is_deleted.is_(False))
        .all()
    )
    return {user.id: user for user in users}


def _employee_external_id(item: dict[str, Any]) -> str:
    """Return a stable external id for one AI phone employee."""
    external_id = str(item.get("externalId") or item.get("employeeId") or item.get("userId") or item.get("id") or "").strip()
    if not external_id:
        raise AppError("AI-PHONE-EMPLOYEE-001", "AI手机员工缺少第三方ID", 502)
    return external_id


def _ai_employee_unbound_reason(item: dict[str, Any], normalized_mobile: str) -> str:
    """Return a readable reason why an AI phone employee was not bound locally."""
    if not normalized_mobile:
        return "AI手机员工未配置手机号"
    return "本地未找到手机号一致的用户"


def _build_local_ai_employee_payload(row: AiPhoneEmployee, local_user: UnifiedUser | None) -> dict[str, Any]:
    """Return the local AI phone employee payload for frontend pages."""
    return {
        "externalId": row.external_id,
        "employeeName": row.employee_name,
        "employeeId": row.external_id,
        "appAccount": row.app_account,
        "appNickName": row.app_nick_name,
        "mobile": row.mobile,
        "department": row.department,
        "position": row.position,
        "status": row.employee_status,
        "statusText": row.employee_status_text,
        "localUser": _build_local_user_payload(local_user) if local_user else None,
        "bindStatus": row.bind_status,
        "bindReason": row.bind_reason,
        "lastSyncedAt": row.last_synced_at,
    }


def _build_local_user_payload(user: UnifiedUser) -> dict[str, Any]:
    department = getattr(user, "_ai_phone_department", None)
    company = getattr(user, "_ai_phone_company", None)
    post = getattr(user, "_ai_phone_post", None)
    return {
        "id": user.id,
        "username": user.username,
        "realName": user.real_name,
        "avatar": user.avatar,
        "phone": user.phone,
        "email": user.email,
        "companyId": company.id if company else None,
        "companyName": company.name if company else None,
        "departmentId": user.department_id,
        "departmentName": department.name if department else None,
        "postId": user.post_id,
        "postName": post.name if post else None,
        "status": user.status,
        "tokenVersion": user.token_version,
        "lastLoginAt": user.last_login_at,
    }


def _normalize_mobile(value: Any) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _safe_number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _percentage(value: float | None, total: float | None) -> int | None:
    if value is None or total is None or total <= 0:
        return None
    return round(value / total * 100)


def _actual_space(total: float | None, used: float | None) -> float | None:
    if total is None or used is None:
        return None
    return max(0, total - used)


def _format_duration(milliseconds: float | int | None) -> str:
    total_seconds = max(0, int((milliseconds or 0) / 1000))
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60
    return f"{hours}时{minutes}分{seconds}秒"


def _first_string(value: Any) -> str | None:
    if isinstance(value, list):
        for item in value:
            if item:
                return str(item)
    if value:
        return str(value)
    return None


def _normalize_app_icon_url(value: Any) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    if raw.startswith(("http://", "https://", "/")):
        return raw
    return f"{APP_ICON_BASE_URL}/{raw.lstrip('/')}"


def _join_location_parts(*parts: Any) -> str:
    values: list[str] = []
    for part in parts:
        text = str(part or "").strip()
        if text and text not in values:
            values.append(text)
    return "".join(values)


def _extract_bind_user(item: dict[str, Any]) -> dict[str, Any]:
    bind_user = item.get("bindUser")
    if isinstance(bind_user, dict):
        return bind_user
    return {}


def _first_dict(value: Any) -> dict[str, Any] | None:
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return value[0]
    return None


def _extract_mobile(item: dict[str, Any]) -> str:
    app_user = _first_dict(item.get("appUsers")) or {}
    return _normalize_mobile(app_user.get("mobile") or item.get("mobile"))


def _extract_list_items(response: dict[str, Any]) -> list[Any] | None:
    data = response.get("data")
    if isinstance(data, dict):
        for key in ("list", "items", "records"):
            if key in data:
                items = data.get(key)
                return items if isinstance(items, list) else None
        return None
    return data if isinstance(data, list) else None


def _extract_total(response: dict[str, Any], fallback: int) -> int:
    data = response.get("data")
    if not isinstance(data, dict):
        return fallback

    for key in ("total", "totalCount", "count"):
        try:
            if data.get(key) is not None:
                return int(data[key])
        except (TypeError, ValueError):
            continue

    pagination = data.get("pagination") or data.get("page")
    if isinstance(pagination, dict):
        for key in ("total", "totalCount", "count"):
            try:
                if pagination.get(key) is not None:
                    return int(pagination[key])
            except (TypeError, ValueError):
                continue
    return fallback


def _customer_detail_payload(external_id: str) -> dict[str, Any]:
    """Build third-party customer detail request payload."""
    normalized = str(external_id or "").strip()
    if not normalized:
        raise AppError("AI-PHONE-CUSTOMER-DETAIL-001", "AI 手机客户详情缺少第三方客户ID", 400)
    return {"customerId": normalized}


def _extract_count(data: dict[str, Any], fallback: int) -> int:
    for key in ("count", "total", "totalCount"):
        try:
            if data.get(key) is not None:
                return int(data[key])
        except (TypeError, ValueError):
            continue
    return fallback


def _extract_required_data_list(response: dict[str, Any], code: str, message: str) -> list[dict[str, Any]]:
    data = response.get("data")
    items = data.get("list") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise AppError(code, f"AI 手机{message}", 502)
    return [item for item in items if isinstance(item, dict)]


def _extract_position_names(item: dict[str, Any]) -> list[str]:
    values: list[str] = []
    admin_users = item.get("adminUsers")
    if isinstance(admin_users, list):
        for admin_user in admin_users:
            if isinstance(admin_user, dict):
                values.extend(
                    str(admin_user.get(key))
                    for key in ("roleName", "roleId")
                    if admin_user.get(key)
                )
    admin_user = item.get("adminUser")
    if isinstance(admin_user, dict):
        role_ids = admin_user.get("roleIds")
        if isinstance(role_ids, list):
            values.extend(str(role_id) for role_id in role_ids if role_id)
        elif admin_user.get("roleId"):
            values.append(str(admin_user["roleId"]))
    role_ids = item.get("roleIds")
    if isinstance(role_ids, list):
        values.extend(str(role_id) for role_id in role_ids if role_id)
    elif item.get("roleId"):
        values.append(str(item["roleId"]))
    return list(dict.fromkeys(values))


def _extract_department_names(item: dict[str, Any]) -> str | None:
    departments = item.get("departments")
    if isinstance(departments, list) and departments:
        names = [
            str(department.get("departmentName"))
            for department in departments
            if isinstance(department, dict) and department.get("departmentName")
        ]
        return "、".join(names) if names else None
    department = item.get("department")
    if isinstance(department, dict):
        return department.get("departmentName") or department.get("name")
    return item.get("departmentName") or (str(department) if department else None)


def _parse_expires_at(value: Any) -> int:
    try:
        expires_at = int(value)
    except (TypeError, ValueError):
        expires_at = int(time.time() * 1000) + 86_400_000
    return expires_at


def _response_error_message(response: dict[str, Any]) -> str | None:
    error = response.get("err")
    if isinstance(error, dict):
        message = error.get("message")
        return str(message) if message else None
    return None


def _is_auth_error(response: dict[str, Any]) -> bool:
    message = _response_error_message(response) or ""
    return any(keyword in message for keyword in ("token已过期", "token无效", "未授权", "请重新登录"))


def _http_error_message(raw: str) -> str | None:
    """Extract a readable error message from a non-2xx third-party response body."""
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return text[:300]
    if isinstance(parsed, dict):
        message = _response_error_message(parsed)
        if message:
            return message
        data = parsed.get("data")
        if isinstance(data, dict):
            for key in ("message", "msg", "err", "error", "errorMessage"):
                value = data.get(key)
                if value:
                    return str(value)
        return json.dumps(parsed, ensure_ascii=False)[:300]
    return text[:300]


def _status_text(value: Any) -> str:
    return {1: "正常", 2: "停用", 3: "冻结"}.get(value, "未知")


def _device_status_text(value: Any) -> str:
    if value in (1, "1", True):
        return "在线"
    if value in (0, "0", False):
        return "离线"
    return "未知"


def _app_status_text(value: Any) -> str:
    return {0: "禁止使用", 1: "自由使用", 2: "限时使用", 3: "后台禁用", 4: "待删除"}.get(
        _int_or_none(value),
        "未知",
    )


def _app_type_text(value: Any) -> str:
    return {0: "三方应用", 1: "系统应用", 2: "预装应用", 3: "不可卸载应用"}.get(
        _int_or_none(value),
        "未知",
    )


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalize_required_device_sn(device_sn: str) -> str:
    normalized_sn = str(device_sn or "").strip()
    if not normalized_sn:
        raise AppError("AI-PHONE-DEVICE-001", "设备编号不能为空", 400)
    return normalized_sn


def _normalize_device_id(device_id: str | None, device_sn: str) -> str:
    normalized_device_id = str(device_id or "").strip()
    if normalized_device_id:
        return normalized_device_id
    client = AiPhoneClient()
    item = client.get_device_detail(device_sn)
    if not item:
        raise AppError("AI-PHONE-DEVICE-404", "设备不存在", 404)
    resolved = item.get("device_id") or item.get("deviceId")
    if not resolved:
        raise AppError("AI-PHONE-DEVICE-002", "设备ID不能为空", 400)
    return str(resolved)


def _filter_positions_by_date(
    items: list[dict[str, Any]],
    begin_date: str | None,
    end_date: str | None,
) -> list[dict[str, Any]]:
    begin = str(begin_date or "").strip()
    end = str(end_date or "").strip()
    if not begin and not end:
        return items
    filtered = []
    for item in items:
        value = str(item.get("date") or "")
        if begin and value[:10] < begin:
            continue
        if end and value[:10] > end:
            continue
        filtered.append(item)
    return filtered
