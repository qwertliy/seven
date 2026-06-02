from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, Query

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.ai_phone import (
    execute_device_action,
    get_enterprise_device_detail,
    list_device_app_use_summary,
    list_device_app_use_timeline,
    list_device_apps,
    list_device_geo_positions,
    list_device_operation_logs,
    list_local_enterprise_users,
    list_enterprise_devices,
)
from sqlalchemy.orm import Session

router = APIRouter(prefix="/ai-phone")


class DeviceActionRequest(BaseModel):
    """AI phone device control request."""

    action: str = Field(..., min_length=1, max_length=32)
    deviceId: str | None = Field(None, max_length=128)
    employeeNo: str | None = Field(None, max_length=128)


@router.get("/employees")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:employee:list",
    default_content="查看AI手机员工列表",
    is_sensitive=True,
    record_query=True,
)
def list_ai_phone_employees_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, alias="pageSize", ge=1, le=100),
    keyword: str | None = Query(None, max_length=80),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:employee:list")),
):
    """List AI phone employees from local cache."""
    data = list_local_enterprise_users(db, page=page, page_size=page_size, keyword=keyword)
    return success_response(data, get_request_id())


@router.get("/devices")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:device:list",
    default_content="查看AI手机设备列表",
    is_sensitive=True,
    record_query=True,
)
def list_ai_phone_devices_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
    keyword: str | None = Query(None, max_length=80),
    department_ids: list[str] | None = Query(None, alias="departmentIds"),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:device:list")),
):
    """List AI phone managed devices."""
    data = list_enterprise_devices(
        page=page,
        page_size=page_size,
        keyword=keyword,
        department_ids=department_ids,
    )
    return success_response(data, get_request_id())


@router.get("/devices/{device_sn}")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:device:detail",
    default_content="查看AI手机设备详情",
    is_sensitive=True,
    record_query=True,
)
def get_ai_phone_device_detail_route(
    device_sn: str,
    current_user: UnifiedUser = Depends(require_permission("ai-phone:device:list")),
):
    """Get AI phone managed device detail."""
    data = get_enterprise_device_detail(device_sn)
    return success_response(data, get_request_id())


@router.get("/devices/{device_sn}/apps")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:device:list",
    default_content="查看AI手机设备已安装应用",
    is_sensitive=True,
    record_query=True,
)
def list_ai_phone_device_apps_route(
    device_sn: str,
    device_id: str | None = Query(None, alias="deviceId", max_length=128),
    keyword: str | None = Query(None, max_length=80),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:device:list")),
):
    """List installed apps for an AI phone device."""
    data = list_device_apps(device_sn=device_sn, device_id=device_id, keyword=keyword)
    return success_response(data, get_request_id())


@router.get("/devices/{device_sn}/usage-summary")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:device:list",
    default_content="查看AI手机设备应用使用统计",
    is_sensitive=True,
    record_query=True,
)
def list_ai_phone_device_usage_summary_route(
    device_sn: str,
    device_id: str | None = Query(None, alias="deviceId", max_length=128),
    begin_date: str | None = Query(None, alias="beginDate", max_length=20),
    end_date: str | None = Query(None, alias="endDate", max_length=20),
    package_name: str | None = Query(None, alias="packageName", max_length=255),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:device:list")),
):
    """List app usage summary for an AI phone device."""
    data = list_device_app_use_summary(
        device_sn=device_sn,
        device_id=device_id,
        begin_date=begin_date,
        end_date=end_date,
        package_name=package_name,
    )
    return success_response(data, get_request_id())


@router.get("/devices/{device_sn}/usage-timeline")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:device:list",
    default_content="查看AI手机设备使用时间轴",
    is_sensitive=True,
    record_query=True,
)
def list_ai_phone_device_usage_timeline_route(
    device_sn: str,
    device_id: str | None = Query(None, alias="deviceId", max_length=128),
    today: str | None = Query(None, max_length=20),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:device:list")),
):
    """List app usage timeline for an AI phone device."""
    data = list_device_app_use_timeline(device_sn=device_sn, device_id=device_id, today=today)
    return success_response(data, get_request_id())


@router.get("/devices/{device_sn}/operation-logs")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:device:list",
    default_content="查看AI手机设备操作日志",
    is_sensitive=True,
    record_query=True,
)
def list_ai_phone_device_operation_logs_route(
    device_sn: str,
    device_id: str | None = Query(None, alias="deviceId", max_length=128),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, alias="pageSize", ge=1, le=100),
    begin_date: str | None = Query(None, alias="beginDate", max_length=20),
    end_date: str | None = Query(None, alias="endDate", max_length=20),
    keyword: str | None = Query(None, max_length=80),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:device:list")),
):
    """List operation logs for an AI phone device."""
    data = list_device_operation_logs(
        device_sn=device_sn,
        device_id=device_id,
        page=page,
        page_size=page_size,
        begin_date=begin_date,
        end_date=end_date,
        keyword=keyword,
    )
    return success_response(data, get_request_id())


@router.get("/devices/{device_sn}/footprints")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="PRIVATE_ACCESS",
    action="ai-phone:device:list",
    default_content="查看AI手机设备足迹",
    is_sensitive=True,
    record_query=True,
)
def list_ai_phone_device_footprints_route(
    device_sn: str,
    begin_date: str | None = Query(None, alias="beginDate", max_length=20),
    end_date: str | None = Query(None, alias="endDate", max_length=20),
    current_user: UnifiedUser = Depends(require_permission("ai-phone:device:list")),
):
    """List geo position footprints for an AI phone device."""
    data = list_device_geo_positions(device_sn=device_sn, begin_date=begin_date, end_date=end_date)
    return success_response(data, get_request_id())


@router.post("/devices/{device_sn}/actions")
@audit_log(
    module="ai_phone",
    module_name="AI手机管理",
    operation_type="UPDATE",
    action="ai-phone:device:control",
    default_content="执行AI手机设备管控操作",
    is_sensitive=True,
)
def execute_ai_phone_device_action_route(
    device_sn: str,
    payload: DeviceActionRequest,
    current_user: UnifiedUser = Depends(require_permission("ai-phone:device:control")),
):
    """Execute an AI phone device control action."""
    data = execute_device_action(
        device_sn=device_sn,
        action=payload.action,
        device_id=payload.deviceId,
        employee_no=payload.employeeNo or current_user.username,
    )
    return success_response(data, get_request_id())
