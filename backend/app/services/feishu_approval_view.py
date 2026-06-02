from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from jose import JWTError, jwt

from app.core.config import get_settings
from app.core.exceptions import AppError


DETAIL_TOKEN_AUDIENCE = "jh-edu-feishu-approval-detail"
DETAIL_TOKEN_TYPE = "feishu_approval_detail"
DETAIL_TOKEN_EXPIRE_DAYS = 180
DETAIL_TASK_TOKEN_AUDIENCE = "jh-edu-feishu-approval-task-action"
DETAIL_TASK_TOKEN_TYPE = "feishu_approval_task_action"
DETAIL_TASK_TOKEN_EXPIRE_HOURS = 12


def resolve_feishu_detail_base_url() -> str | None:
    """Resolve the externally reachable frontend Feishu approval detail page URL."""
    settings = get_settings()
    base_url = (settings.approval_detail_base_url or "").strip()
    if base_url and urlparse(base_url).path.rstrip("/") == "/public/approval/feishu/detail":
        return base_url
    public_frontend_base_url = (settings.public_frontend_base_url or "").strip().rstrip("/")
    if public_frontend_base_url:
        return f"{public_frontend_base_url}/public/approval/feishu/detail"
    if base_url:
        parsed = urlparse(base_url)
        return urlunparse((parsed.scheme, parsed.netloc, "/public/approval/feishu/detail", "", parsed.query, ""))
    return None


def create_feishu_detail_token(instance_id: int, *, feishu_user_id: str | None = None) -> str:
    """Create one signed access token for the Feishu public approval detail page."""
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(days=DETAIL_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": str(instance_id),
        "type": DETAIL_TOKEN_TYPE,
        "iss": settings.jwt_issuer,
        "aud": DETAIL_TOKEN_AUDIENCE,
        "exp": expires_at,
    }
    if feishu_user_id:
        payload["feishuUserId"] = feishu_user_id
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_feishu_detail_token(token: str) -> dict[str, Any]:
    """Decode and validate one Feishu approval detail access token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=DETAIL_TOKEN_AUDIENCE,
            issuer=settings.jwt_issuer,
        )
    except JWTError as exc:
        raise AppError("FEISHU-APPROVAL-010", "飞书审批详情访问链接已失效", 401) from exc
    if payload.get("type") != DETAIL_TOKEN_TYPE:
        raise AppError("FEISHU-APPROVAL-010", "飞书审批详情访问链接已失效", 401)
    instance_id = str(payload.get("sub") or "").strip()
    if not instance_id.isdigit():
        raise AppError("FEISHU-APPROVAL-010", "飞书审批详情访问链接已失效", 401)
    return {
        "instanceId": int(instance_id),
        "feishuUserId": str(payload.get("feishuUserId") or "").strip() or None,
    }


def create_feishu_task_action_token(*, instance_id: int, task_id: int, feishu_user_id: str) -> str:
    """Create one short-lived token that allows approving one specific task from the public detail page."""
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(hours=DETAIL_TASK_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": str(task_id),
        "instanceId": str(instance_id),
        "feishuUserId": feishu_user_id,
        "type": DETAIL_TASK_TOKEN_TYPE,
        "iss": settings.jwt_issuer,
        "aud": DETAIL_TASK_TOKEN_AUDIENCE,
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_feishu_task_action_token(token: str) -> dict[str, Any]:
    """Decode one public Feishu task action token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=DETAIL_TASK_TOKEN_AUDIENCE,
            issuer=settings.jwt_issuer,
        )
    except JWTError as exc:
        raise AppError("FEISHU-APPROVAL-011", "审批操作凭证已失效，请返回飞书重新打开", 401) from exc
    if payload.get("type") != DETAIL_TASK_TOKEN_TYPE:
        raise AppError("FEISHU-APPROVAL-011", "审批操作凭证已失效，请返回飞书重新打开", 401)
    instance_id = str(payload.get("instanceId") or "").strip()
    task_id = str(payload.get("sub") or "").strip()
    feishu_user_id = str(payload.get("feishuUserId") or "").strip()
    if not instance_id.isdigit() or not task_id.isdigit() or not feishu_user_id:
        raise AppError("FEISHU-APPROVAL-011", "审批操作凭证已失效，请返回飞书重新打开", 401)
    return {
        "instanceId": int(instance_id),
        "taskId": int(task_id),
        "feishuUserId": feishu_user_id,
    }


def build_feishu_detail_url(instance_id: int, *, feishu_user_id: str | None = None) -> str:
    """Build one public approval detail URL suitable for Feishu mobile webview."""
    base_url = resolve_feishu_detail_base_url()
    if not base_url:
        raise AppError("FEISHU-APPROVAL-009", "缺少审批详情访问地址，请先配置 APPROVAL_DETAIL_BASE_URL 或 PUBLIC_FRONTEND_BASE_URL", 400)
    token = create_feishu_detail_token(instance_id, feishu_user_id=feishu_user_id)
    parsed = urlparse(base_url)
    query_items = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query_items["token"] = token
    query_items["approvalInstanceId"] = str(instance_id)
    query_items["source"] = "feishu"
    return urlunparse(parsed._replace(query=urlencode(query_items)))
