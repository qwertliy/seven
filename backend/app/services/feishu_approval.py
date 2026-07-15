from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from functools import lru_cache
import json
from typing import Any
from uuid import uuid4

import lark_oapi as lark
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.approval import ApprovalCcRecord, ApprovalDefinition, ApprovalInstance, ApprovalSyncLog, ApprovalTask, UserFeishuBinding
from app.models.auth import UnifiedUser
from app.services.approval_presenter import build_snapshot_display_items
from app.services.feishu_approval_view import build_feishu_detail_url, resolve_feishu_detail_base_url
from lark_oapi.api.approval.v4.model.action_config import ActionConfig
from lark_oapi.api.approval.v4.model.approval_create_external import ApprovalCreateExternal
from lark_oapi.api.approval.v4.model.approval_create_viewers import ApprovalCreateViewers
from lark_oapi.api.approval.v4.model.cc_node import CcNode
from lark_oapi.api.approval.v4.model.create_external_approval_request import CreateExternalApprovalRequest
from lark_oapi.api.approval.v4.model.create_external_instance_request import CreateExternalInstanceRequest
from lark_oapi.api.approval.v4.model.external_approval import ExternalApproval as FeishuExternalApproval
from lark_oapi.api.approval.v4.model.external_instance import ExternalInstance as FeishuExternalInstance
from lark_oapi.api.approval.v4.model.external_instance_form import ExternalInstanceForm
from lark_oapi.api.approval.v4.model.external_instance_link import ExternalInstanceLink
from lark_oapi.api.approval.v4.model.external_instance_task_node import ExternalInstanceTaskNode
from lark_oapi.api.approval.v4.model.get_external_approval_request import GetExternalApprovalRequest
from lark_oapi.api.approval.v4.model.i18n_resource import I18nResource
from lark_oapi.api.approval.v4.model.i18n_resource_text import I18nResourceText
from lark_oapi.api.im.v1.model.create_message_request import CreateMessageRequest
from lark_oapi.api.im.v1.model.create_message_request_body import CreateMessageRequestBody
from lark_oapi.core import JSON as LarkJSON
from lark_oapi.core.enum import LogLevel
from lark_oapi.core.model.base_response import BaseResponse
from lark_oapi.core.token.manager import TokenManager


FEISHU_APPROVAL_GROUP_CODE = "system_custom_approval"
FEISHU_APPROVAL_GROUP_NAME = "系统自定义审批"


def is_feishu_approval_enabled() -> bool:
    """Return whether Feishu approval integration is configured."""
    settings = get_settings()
    return bool(settings.feishu_app_id and settings.feishu_app_secret)


def is_feishu_approval_sync_enabled() -> bool:
    """Return whether local approval definitions and instances may sync to Feishu."""
    settings = get_settings()
    return settings.app_env.strip().lower() == "prod" and is_feishu_approval_enabled()


def require_feishu_enabled() -> None:
    """Ensure Feishu approval integration is configured before remote sync."""
    if not is_feishu_approval_enabled():
        raise AppError("FEISHU-APPROVAL-001", "飞书审批未配置，请先完善 FEISHU_APP_ID 和 FEISHU_APP_SECRET", 400)


@lru_cache
def get_feishu_client() -> lark.Client:
    """Build and cache one official Feishu SDK client."""
    require_feishu_enabled()
    settings = get_settings()
    return (
        lark.Client.builder()
        .app_id(settings.feishu_app_id or "")
        .app_secret(settings.feishu_app_secret or "")
        .domain(settings.feishu_base_url)
        .timeout(20.0)
        .log_level(LogLevel.WARNING)
        .build()
    )


def _normalize_payload_text(value: Any) -> str:
    """Convert arbitrary payload values into safe string output."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value
    return str(value)


def _serialize_lark_model(value: Any) -> Any:
    """Convert one SDK model object into plain Python data."""
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool, list, dict)):
        return value
    payload = LarkJSON.marshal(value)
    if not payload:
        return None
    return json.loads(payload)


def _serialize_lark_response(response: BaseResponse) -> dict[str, Any]:
    """Convert one SDK response into serializable diagnostics."""
    return {
        "code": response.code,
        "msg": response.msg,
        "data": _serialize_lark_model(getattr(response, "data", None)),
        "error": _serialize_lark_model(response.error),
        "log_id": response.get_log_id(),
        "status_code": getattr(response.raw, "status_code", None),
    }


def resolve_feishu_approval_group(_definition: ApprovalDefinition) -> tuple[str, str]:
    """Resolve the shared Feishu approval group code and Chinese name."""
    return FEISHU_APPROVAL_GROUP_CODE, FEISHU_APPROVAL_GROUP_NAME


def ensure_feishu_response_success(
    response: BaseResponse,
    *,
    http_error_code: str = "FEISHU-APPROVAL-003",
    business_error_code: str = "FEISHU-APPROVAL-004",
    http_error_message: str = "飞书接口请求失败",
    business_error_message: str = "飞书接口返回失败",
) -> None:
    """Raise one normalized AppError when the SDK response indicates failure."""
    if response.success():
        return
    status_code = getattr(response.raw, "status_code", None)
    payload = {"response": _serialize_lark_response(response)}
    if status_code is not None and status_code >= 400:
        raise AppError(http_error_code, f"{http_error_message}，HTTP {status_code}", 502, payload)
    raise AppError(business_error_code, response.msg or business_error_message, 502, payload)


def _looks_like_feishu_not_found(response: BaseResponse) -> bool:
    """Best-effort detect whether one Feishu response means the remote object is missing."""
    status_code = getattr(response.raw, "status_code", None)
    if status_code == 404:
        return True
    if response.code == 65001:
        return True
    message_parts = [
        str(getattr(response, "msg", "") or ""),
        str(getattr(getattr(response, "error", None), "message", "") or ""),
    ]
    message = " ".join(message_parts).lower()
    return any(
        token in message
        for token in [
            "not found",
            "not exist",
            "approval not",
            "definition not",
            "record not",
            "不存在",
            "已删除",
        ]
    )


def _check_feishu_external_approval_exists(approval_code: str) -> bool:
    """Return whether one Feishu third-party approval definition still exists remotely."""
    request = (
        GetExternalApprovalRequest.builder()
        .approval_code(approval_code)
        .user_id_type("open_id")
        .build()
    )
    try:
        response = get_feishu_client().approval.v4.external_approval.get(request)
    except Exception as exc:  # pragma: no cover - depends on remote SDK/runtime failures.
        raise AppError("FEISHU-APPROVAL-003", "飞书接口请求失败", 502, {"message": str(exc)}) from exc
    if response.success():
        return True
    if _looks_like_feishu_not_found(response):
        return False
    ensure_feishu_response_success(response)
    return False


def get_feishu_tenant_access_token() -> str:
    """Fetch one Feishu tenant access token via the official SDK token manager."""
    require_feishu_enabled()
    try:
        token = TokenManager.get_self_tenant_token(get_feishu_client()._config)
    except Exception as exc:  # pragma: no cover - depends on remote SDK/runtime failures.
        raise AppError("FEISHU-APPROVAL-005", "飞书租户访问令牌获取失败", 502, {"message": str(exc)}) from exc
    if not token:
        raise AppError("FEISHU-APPROVAL-005", "飞书租户访问令牌缺失", 502)
    return str(token)


def get_feishu_user_binding(db: Session, user_id: int) -> UserFeishuBinding | None:
    """Return one active Feishu binding row for the given system user."""
    settings = get_settings()
    return (
        db.query(UserFeishuBinding)
        .filter(
            UserFeishuBinding.user_id == user_id,
            UserFeishuBinding.tenant_key == settings.feishu_tenant_key,
            UserFeishuBinding.status == "ACTIVE",
            UserFeishuBinding.is_deleted.is_(False),
        )
        .first()
    )


def find_feishu_user_identity(db: Session, user_id: int) -> str | None:
    """Return the preferred Feishu identity for one system user."""
    binding = get_feishu_user_binding(db, user_id)
    if binding is None:
        return None
    return binding.feishu_open_id or binding.feishu_user_id


def find_feishu_user_id(db: Session, user_id: int) -> str | None:
    """Backward-compatible alias that returns the preferred Feishu identity."""
    return find_feishu_user_identity(db, user_id)


def find_local_user_by_feishu_identity(db: Session, remote_user_id: str) -> UnifiedUser | None:
    """Resolve one local active user from a Feishu open_id or user_id."""
    settings = get_settings()
    normalized = (remote_user_id or "").strip()
    if not normalized:
        return None
    return (
        db.query(UnifiedUser)
        .join(
            UserFeishuBinding,
            UserFeishuBinding.user_id == UnifiedUser.id,
        )
        .filter(
            or_(
                UserFeishuBinding.feishu_open_id == normalized,
                UserFeishuBinding.feishu_user_id == normalized,
            ),
            UserFeishuBinding.tenant_key == settings.feishu_tenant_key,
            UserFeishuBinding.status == "ACTIVE",
            UserFeishuBinding.is_deleted.is_(False),
            UnifiedUser.is_deleted.is_(False),
            UnifiedUser.status == "ACTIVE",
        )
        .first()
    )


def _collect_feishu_approver_ids(db: Session, tasks: Iterable[ApprovalTask]) -> list[str]:
    """Resolve deduplicated Feishu approver ids from pending approval tasks."""
    approver_ids: list[str] = []
    seen: set[str] = set()
    for task in tasks:
        if task.assignee_id is None:
            continue
        feishu_user_identity = find_feishu_user_identity(db, task.assignee_id)
        if not feishu_user_identity or feishu_user_identity in seen:
            continue
        seen.add(feishu_user_identity)
        approver_ids.append(feishu_user_identity)
    return approver_ids


def _build_mobile_url(instance: ApprovalInstance, *, feishu_user_id: str | None = None) -> str | None:
    """Build one mobile detail link for Feishu approval center cards."""
    try:
        return build_feishu_detail_url(instance.id, feishu_user_id=feishu_user_id)
    except AppError:
        return None


def _build_pc_url(instance: ApprovalInstance, *, feishu_user_id: str | None = None) -> str | None:
    """Build one pc detail link for Feishu approval center cards."""
    return _build_mobile_url(instance, feishu_user_id=feishu_user_id)


def _create_sync_log(
    db: Session,
    *,
    instance_id: int | None,
    event_type: str,
    request_payload: dict[str, Any] | None,
    external_request_id: str | None = None,
) -> ApprovalSyncLog:
    """Persist one outbound Feishu sync log."""
    item = ApprovalSyncLog(
        instance_id=instance_id,
        direction="OUTBOUND",
        event_type=event_type,
        request_payload=request_payload,
        response_payload=None,
        status="PENDING",
        external_request_id=external_request_id,
        created_by=1,
        updated_by=1,
    )
    db.add(item)
    db.flush()
    return item


def _to_unix_millis(value: Any) -> int:
    """Convert audit timestamps into Unix milliseconds."""
    if value in {None, "", 0, "0"}:
        return 0
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value)
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return 0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return int(parsed.timestamp() * 1000)


def _map_instance_status(status: str) -> str:
    """Map local instance status into Feishu third-party instance status."""
    if status == "APPROVED":
        return "APPROVED"
    if status == "REJECTED":
        return "REJECTED"
    if status == "CANCELED":
        return "CANCELED"
    if status == "TERMINATED":
        return "DELETED"
    return "PENDING"


def _map_task_status(status: str) -> str:
    """Map local task status into Feishu third-party task status."""
    if status == "APPROVED":
        return "APPROVED"
    if status == "REJECTED":
        return "REJECTED"
    if status in {"CANCELED", "SKIPPED", "TRANSFERRED"}:
        return "CANCELED"
    return "PENDING"


def _build_i18n_resources(texts: list[tuple[str, str]]) -> list[I18nResource]:
    """Build one zh-CN i18n resource list for Feishu SDK models."""
    return [
        I18nResource.builder()
        .locale("zh-CN")
        .is_default(True)
        .texts(
            [
                I18nResourceText.builder().key(key).value(value).build()
                for key, value in texts
            ]
        )
        .build()
    ]


def _build_instance_i18n_resources(instance: ApprovalInstance) -> list[I18nResource]:
    """Build minimal zh-CN i18n resources for one instance payload."""
    texts: list[tuple[str, str]] = [("@i18n@instance_title", instance.title)]
    for item in build_snapshot_display_items(instance.snapshot_json):
        key = item["key"]
        texts.append((f"@i18n@field_name_{key}", item["label"]))
        texts.append((f"@i18n@field_value_{key}", item["value"]))
    return _build_i18n_resources(texts)


def _build_instance_form(instance: ApprovalInstance) -> list[ExternalInstanceForm]:
    """Build Feishu form display entries from one business snapshot."""
    return [
        ExternalInstanceForm.builder()
        .name(f"@i18n@field_name_{item['key']}")
        .value(f"@i18n@field_value_{item['key']}")
        .build()
        for item in build_snapshot_display_items(instance.snapshot_json)
    ]


def _build_instance_payload(
    db: Session,
    *,
    instance: ApprovalInstance,
    applicant: UnifiedUser,
) -> FeishuExternalInstance:
    """Build one Feishu third-party approval instance synchronization payload."""
    task_rows = (
        db.query(ApprovalTask)
        .filter(ApprovalTask.instance_id == instance.id, ApprovalTask.is_deleted.is_(False))
        .order_by(ApprovalTask.sequence_no.asc(), ApprovalTask.id.asc())
        .all()
    )
    cc_rows = (
        db.query(ApprovalCcRecord)
        .filter(ApprovalCcRecord.instance_id == instance.id, ApprovalCcRecord.is_deleted.is_(False))
        .order_by(ApprovalCcRecord.id.asc())
        .all()
    )
    applicant_feishu_open_id = find_feishu_user_identity(db, applicant.id)
    pc_link = _build_pc_url(instance, feishu_user_id=applicant_feishu_open_id)
    mobile_link = _build_mobile_url(instance, feishu_user_id=applicant_feishu_open_id)
    if not pc_link and not mobile_link:
        raise AppError(
            "FEISHU-APPROVAL-009",
            "缺少审批详情访问地址，请先配置 APPROVAL_DETAIL_BASE_URL 或 PUBLIC_FRONTEND_BASE_URL",
            400,
        )
    links = ExternalInstanceLink.builder().pc_link(pc_link or "").mobile_link(mobile_link or "").build()

    task_list: list[ExternalInstanceTaskNode] = []
    for task in task_rows:
        assignee_feishu_open_id = find_feishu_user_identity(db, task.assignee_id) if task.assignee_id else None
        if not assignee_feishu_open_id:
            continue
        task_list.append(
            ExternalInstanceTaskNode.builder()
            .task_id(str(task.id))
            .open_id(assignee_feishu_open_id)
            .links(
                ExternalInstanceLink.builder()
                .pc_link(_build_pc_url(instance, feishu_user_id=assignee_feishu_open_id) or "")
                .mobile_link(_build_mobile_url(instance, feishu_user_id=assignee_feishu_open_id) or "")
                .build()
            )
            .status(_map_task_status(task.status))
            .title(task.node_name)
            .create_time(_to_unix_millis(task.created_at))
            .update_time(_to_unix_millis(task.updated_at))
            .end_time(_to_unix_millis(task.acted_at))
            .action_context(str(task.id))
            .action_configs(
                [
                    ActionConfig.builder()
                    .action_type("APPROVE")
                    .action_name("@i18n@approve")
                    .is_need_reason(True)
                    .is_reason_required(False)
                    .is_need_attachment(False)
                    .build(),
                    ActionConfig.builder()
                    .action_type("REJECT")
                    .action_name("@i18n@reject")
                    .is_need_reason(True)
                    .is_reason_required(False)
                    .is_need_attachment(False)
                    .build(),
                ]
                if task.status == "PENDING"
                else []
            )
            .build()
        )

    cc_list: list[CcNode] = []
    for cc in cc_rows:
        cc_feishu_open_id = find_feishu_user_identity(db, cc.user_id)
        if not cc_feishu_open_id:
            continue
        cc_list.append(
            CcNode.builder()
            .cc_id(str(cc.id))
            .open_id(cc_feishu_open_id)
            .links(
                ExternalInstanceLink.builder()
                .pc_link(_build_pc_url(instance, feishu_user_id=cc_feishu_open_id) or "")
                .mobile_link(_build_mobile_url(instance, feishu_user_id=cc_feishu_open_id) or "")
                .build()
            )
            .read_status("READ" if cc.status == "READ" else "UNREAD")
            .title(instance.title)
            .create_time(_to_unix_millis(cc.created_at))
            .update_time(_to_unix_millis(cc.updated_at))
            .build()
        )

    if not applicant_feishu_open_id:
        raise AppError("FEISHU-APPROVAL-007", f"发起人 {applicant.real_name} 缺少飞书账号绑定", 400)

    texts: list[tuple[str, str]] = [
        ("@i18n@instance_title", instance.title),
        ("@i18n@approve", "同意"),
        ("@i18n@reject", "拒绝"),
    ]
    for item in build_snapshot_display_items(instance.snapshot_json):
        texts.append((f"@i18n@field_name_{item['key']}", item["label"]))
        texts.append((f"@i18n@field_value_{item['key']}", item["value"]))

    extra = json.dumps(
        {"business_key": instance.biz_code or str(instance.biz_id), "instance_no": instance.instance_no},
        ensure_ascii=False,
    )
    return (
        FeishuExternalInstance.builder()
        .approval_code(instance.feishu_approval_code or "")
        .instance_id(str(instance.id))
        .status(_map_instance_status(instance.status))
        .links(links)
        .title("@i18n@instance_title")
        .form(_build_instance_form(instance))
        .open_id(applicant_feishu_open_id)
        .user_name(applicant.real_name)
        .start_time(_to_unix_millis(instance.submitted_at or instance.created_at))
        .update_time(_to_unix_millis(instance.updated_at))
        .end_time(_to_unix_millis(instance.finished_at))
        .update_mode("REPLACE")
        .task_list(task_list)
        .cc_list(cc_list)
        .i18n_resources(_build_i18n_resources(texts))
        .extra(extra)
        .build()
    )


def _build_task_notification_card(
    db: Session,
    instance: ApprovalInstance,
    *,
    applicant_name: str,
    task: ApprovalTask,
) -> str:
    """Build one Feishu interactive card payload for a pending approval task."""
    display_items = build_snapshot_display_items(instance.snapshot_json)[:6]
    detail_url = _build_mobile_url(
        instance,
        feishu_user_id=find_feishu_user_identity(db, task.assignee_id) if task.assignee_id else None,
    )
    markdown_lines = [
        f"**发起人**：{applicant_name or '-'}",
        f"**当前节点**：{task.node_name or '-'}",
        f"**审批编号**：{instance.instance_no}",
    ]
    markdown_lines.extend([f"**{item['label']}**：{item['value']}" for item in display_items])
    actions: list[dict[str, Any]] = []
    if detail_url:
        actions.append(
            {
                "tag": "button",
                "text": {"tag": "plain_text", "content": "查看审批"},
                "type": "primary",
                "url": detail_url,
            }
        )
    card = {
        "config": {"wide_screen_mode": True, "enable_forward": True},
        "header": {
            "template": "blue",
            "title": {"tag": "plain_text", "content": f"待处理审批 · {instance.title}"},
        },
        "elements": [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": "\n".join(markdown_lines),
                },
            }
        ],
    }
    if actions:
        card["elements"].append({"tag": "action", "actions": actions})
    return json.dumps(card, ensure_ascii=False)


def _has_sent_task_notification(db: Session, task_id: int) -> bool:
    """Return whether the current approval task card has already been sent."""
    return (
        db.query(ApprovalSyncLog.id)
        .filter(
            ApprovalSyncLog.direction == "OUTBOUND",
            ApprovalSyncLog.event_type == "FEISHU_TASK_CARD_NOTIFY",
            ApprovalSyncLog.external_request_id == f"task:{task_id}",
            ApprovalSyncLog.status == "SUCCESS",
            ApprovalSyncLog.is_deleted.is_(False),
        )
        .first()
        is not None
    )


def _send_feishu_message(
    *,
    receive_open_id: str,
    content: str,
    uuid: str,
) -> dict[str, Any]:
    """Send one interactive card message to a Feishu user."""
    request = (
        CreateMessageRequest.builder()
        .receive_id_type("open_id")
        .request_body(
            CreateMessageRequestBody.builder()
            .receive_id(receive_open_id)
            .msg_type("interactive")
            .content(content)
            .uuid(uuid)
            .build()
        )
        .build()
    )
    try:
        response = get_feishu_client().im.v1.message.create(request)
    except Exception as exc:  # pragma: no cover - depends on remote SDK/runtime failures.
        raise AppError("FEISHU-MESSAGE-003", "飞书消息发送失败", 502, {"message": str(exc)}) from exc
    ensure_feishu_response_success(
        response,
        http_error_code="FEISHU-MESSAGE-003",
        business_error_code="FEISHU-MESSAGE-004",
        http_error_message="飞书消息发送失败",
        business_error_message="飞书消息发送失败",
    )
    return _serialize_lark_model(response.data) or {}


def notify_feishu_pending_tasks(
    db: Session,
    *,
    instance: ApprovalInstance,
    applicant: UnifiedUser,
) -> list[dict[str, Any]]:
    """Send Feishu reminder cards for pending approval tasks that have not been notified yet."""
    pending_tasks = (
        db.query(ApprovalTask)
        .filter(
            ApprovalTask.instance_id == instance.id,
            ApprovalTask.status == "PENDING",
            ApprovalTask.is_deleted.is_(False),
        )
        .order_by(ApprovalTask.sequence_no.asc(), ApprovalTask.id.asc())
        .all()
    )
    results: list[dict[str, Any]] = []
    for task in pending_tasks:
        if task.assignee_id is None or _has_sent_task_notification(db, task.id):
            continue
        assignee_open_id = find_feishu_user_identity(db, task.assignee_id)
        if not assignee_open_id:
            continue
        sync_log = _create_sync_log(
            db,
            instance_id=instance.id,
            event_type="FEISHU_TASK_CARD_NOTIFY",
            request_payload={"taskId": task.id, "assigneeOpenId": assignee_open_id},
            external_request_id=f"task:{task.id}",
        )
        try:
            result = _send_feishu_message(
                receive_open_id=assignee_open_id,
                content=_build_task_notification_card(
                    db,
                    instance,
                    applicant_name=applicant.real_name,
                    task=task,
                ),
                uuid=f"approval-task-{task.id}-{uuid4().hex}",
            )
            sync_log.response_payload = result
            sync_log.status = "SUCCESS"
            results.append({"taskId": task.id, "sent": True, "response": result})
        except Exception as exc:
            sync_log.response_payload = {"message": str(exc)}
            sync_log.status = "FAILED"
            results.append({"taskId": task.id, "sent": False, "message": str(exc)})
        db.add(sync_log)
        db.flush()
    return results


def sync_feishu_approval_definition(
    db: Session,
    *,
    definition: ApprovalDefinition,
    process_name: str,
    form_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Create or update one Feishu third-party approval definition."""
    if not is_feishu_approval_sync_enabled():
        return {
            "skipped": True,
            "reason": "APP_ENV 非 prod，跳过飞书审批定义同步",
        }
    require_feishu_enabled()
    settings = get_settings()
    detail_base_url = resolve_feishu_detail_base_url()
    external_definition_code = (definition.code or "").strip()
    if not external_definition_code:
        raise AppError("FEISHU-APPROVAL-010", "审批定义缺少稳定业务编码，无法同步到飞书", 400)
    remote_approval_code = external_definition_code
    group_code, group_name = resolve_feishu_approval_group(definition)
    current_remote_code = (definition.feishu_approval_code or "").strip()
    if current_remote_code:
        if _check_feishu_external_approval_exists(current_remote_code):
            return {
                "approval_code": current_remote_code,
                "reused": True,
                "message": "飞书审批定义已存在，本次发布复用已有定义",
            }
        else:
            definition.feishu_approval_code = None
            db.add(definition)
            db.flush()
    external_builder = (
        ApprovalCreateExternal.builder()
        .create_link_pc(detail_base_url or "")
        .create_link_mobile(detail_base_url or "")
        .support_pc(True)
        .support_mobile(True)
        .enable_quick_operate(True)
        .allow_batch_operate(True)
        .support_batch_read(True)
        .enable_mark_readed(True)
    )
    if settings.feishu_approval_callback_url:
        external_builder.action_callback_url(settings.feishu_approval_callback_url)
    if settings.feishu_callback_verify_token:
        external_builder.action_callback_token(settings.feishu_callback_verify_token)
    if settings.feishu_callback_encrypt_key:
        external_builder.action_callback_key(settings.feishu_callback_encrypt_key)

    request = (
        CreateExternalApprovalRequest.builder()
        .user_id_type("open_id")
        .department_id_type("open_department_id")
        .request_body(
            FeishuExternalApproval.builder()
            .approval_name("@i18n@approval_name")
            .approval_code(remote_approval_code)
            .group_code(group_code)
            .group_name("@i18n@group_name")
            .external(external_builder.build())
            .viewers([ApprovalCreateViewers.builder().viewer_type("TENANT").build()])
            .i18n_resources(
                _build_i18n_resources(
                    [
                        ("@i18n@approval_name", process_name),
                        ("@i18n@group_name", group_name),
                    ]
                )
            )
            .build()
        )
        .build()
    )
    try:
        response = get_feishu_client().approval.v4.external_approval.create(request)
    except Exception as exc:  # pragma: no cover - depends on remote SDK/runtime failures.
        raise AppError("FEISHU-APPROVAL-003", "飞书接口请求失败", 502, {"message": str(exc)}) from exc
    ensure_feishu_response_success(response)
    result = _serialize_lark_model(response.data) or {}
    approval_code = getattr(response.data, "approval_code", None) or remote_approval_code or external_definition_code
    definition.feishu_approval_code = str(approval_code)
    db.add(definition)
    db.flush()
    return result


def sync_feishu_approval_instance(
    db: Session,
    *,
    instance: ApprovalInstance,
    applicant: UnifiedUser,
    tasks: list[ApprovalTask] | None = None,
) -> dict[str, Any] | None:
    """Sync one local approval instance into Feishu third-party approval center."""
    if not is_feishu_approval_sync_enabled():
        return None

    if not instance.feishu_approval_code:
        raise AppError("FEISHU-APPROVAL-008", "当前审批定义尚未同步到飞书，请先发布审批定义", 400)

    payload = _build_instance_payload(db, instance=instance, applicant=applicant)
    request = CreateExternalInstanceRequest.builder().request_body(payload).build()
    try:
        response = get_feishu_client().approval.v4.external_instance.create(request)
    except Exception as exc:  # pragma: no cover - depends on remote SDK/runtime failures.
        raise AppError("FEISHU-APPROVAL-003", "飞书接口请求失败", 502, {"message": str(exc)}) from exc
    ensure_feishu_response_success(response)
    result = _serialize_lark_model(response.data) or {}
    instance.feishu_instance_code = str(instance.id)
    instance.feishu_instance_link = _build_mobile_url(instance)
    db.add(instance)
    db.flush()
    notifications = notify_feishu_pending_tasks(db, instance=instance, applicant=applicant)
    if notifications:
        result["taskNotifications"] = notifications
    return result


def sync_feishu_approval_instance_after_commit(
    db: Session,
    *,
    instance_id: int | None,
    source: str,
    raise_on_error: bool = False,
    include_deleted_instance: bool = False,
) -> dict[str, Any] | None:
    """Sync one already-committed local approval instance to Feishu and persist diagnostics."""
    if not instance_id or not is_feishu_approval_sync_enabled():
        return None
    query = db.query(ApprovalInstance).filter(ApprovalInstance.id == instance_id)
    if not include_deleted_instance:
        query = query.filter(ApprovalInstance.is_deleted.is_(False))
    instance = query.first()
    if instance is None:
        return None
    sync_log = _create_sync_log(
        db,
        instance_id=instance.id,
        event_type="FEISHU_INSTANCE_CREATE",
        request_payload={"instanceId": instance.id, "source": source},
    )
    try:
        applicant = db.query(UnifiedUser).filter(UnifiedUser.id == instance.applicant_id).first()
        if applicant is None:
            raise AppError("FEISHU-APPROVAL-006", "审批发起人不存在，无法同步飞书", 400)
        result = sync_feishu_approval_instance(db, instance=instance, applicant=applicant)
        sync_log.response_payload = result
        sync_log.status = "SUCCESS"
        db.add(sync_log)
        db.commit()
        return result
    except Exception as exc:
        sync_log.response_payload = {
            "message": str(exc),
            "details": exc.details if isinstance(exc, AppError) else None,
        }
        sync_log.status = "FAILED"
        db.add(sync_log)
        db.commit()
        if raise_on_error:
            raise
        return {"synced": False, "message": str(exc)}


def update_feishu_approval_instance_status(
    db: Session,
    *,
    instance: ApprovalInstance,
    status: str,
    comment: str | None = None,
) -> dict[str, Any] | None:
    """Resync one local final status change back to Feishu."""
    if not is_feishu_approval_sync_enabled():
        return None
    applicant = db.query(UnifiedUser).filter(UnifiedUser.id == instance.applicant_id).first()
    if applicant is None:
        return None
    return sync_feishu_approval_instance(db, instance=instance, applicant=applicant)


def sync_feishu_approval_task_action(
    db: Session,
    *,
    instance: ApprovalInstance,
    task: ApprovalTask,
    action_type: str,
    operator_user_id: int,
    comment: str | None = None,
) -> dict[str, Any] | None:
    """Resync one local approval task change to Feishu task center."""
    if not is_feishu_approval_sync_enabled():
        return None
    applicant = db.query(UnifiedUser).filter(UnifiedUser.id == instance.applicant_id).first()
    if applicant is None:
        return None
    return sync_feishu_approval_instance(db, instance=instance, applicant=applicant)


def record_feishu_sync_result(
    db: Session,
    *,
    sync_log: ApprovalSyncLog,
    response_payload: dict[str, Any] | None,
    status: str,
) -> None:
    """Update one sync log row after a Feishu API interaction finishes."""
    sync_log.response_payload = response_payload
    sync_log.status = status
    db.add(sync_log)
    db.flush()
