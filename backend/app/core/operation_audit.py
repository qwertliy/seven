from __future__ import annotations

import json
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from functools import wraps
from typing import Any

from fastapi import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.request_context import get_request_id
from app.db.session import SessionLocal
from app.models.auth import SystemLog, UnifiedUser


SENSITIVE_KEYS = {
    "access_token",
    "accesskey",
    "authorization",
    "password",
    "qiniu_secret_key",
    "refresh_token",
    "secret",
    "secret_key",
    "token",
}


@dataclass
class AuditMeta:
    """Describe route-level operation audit metadata."""

    module: str
    module_name: str
    operation_type: str
    action: str
    default_content: str
    is_sensitive: bool = False
    record_query: bool = False
    source: str = "WEB_ADMIN"


@dataclass
class AuditContext:
    """Store per-request operation audit context."""

    meta: AuditMeta | None = None
    operator_id: int | None = None
    operator_name: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    target_name: str | None = None
    content: str | None = None
    diff_data: dict[str, Any] | list[Any] | str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


_audit_context: ContextVar[AuditContext | None] = ContextVar("audit_context", default=None)


def reset_audit_context(meta: AuditMeta | None = None) -> None:
    """Reset current request audit context."""
    _audit_context.set(AuditContext(meta=meta))


def get_audit_context() -> AuditContext:
    """Return current audit context, creating it when missing."""
    context = _audit_context.get()
    if context is None:
        context = AuditContext()
        _audit_context.set(context)
    return context


def audit_log(
    *,
    module: str,
    module_name: str,
    operation_type: str,
    action: str,
    default_content: str,
    is_sensitive: bool = False,
    record_query: bool = False,
    source: str = "WEB_ADMIN",
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Attach operation audit metadata to one route handler."""

    meta = AuditMeta(
        module=module,
        module_name=module_name,
        operation_type=operation_type,
        action=action,
        default_content=default_content,
        is_sensitive=is_sensitive,
        record_query=record_query,
        source=source,
    )

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        setattr(func, "_audit_meta", meta)

        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            get_audit_context().meta = meta
            return func(*args, **kwargs)

        setattr(wrapper, "_audit_meta", meta)
        return wrapper

    return decorator


def set_audit_operator(user: UnifiedUser | None) -> None:
    """Set current request operator for operation audit."""
    if user is None:
        return
    context = get_audit_context()
    context.operator_id = user.id
    context.operator_name = user.real_name or user.username


def set_audit_target(target_type: str, target_id: str | int, target_name: str | None = None) -> None:
    """Set current request target object for operation audit."""
    context = get_audit_context()
    context.target_type = target_type
    context.target_id = str(target_id)
    context.target_name = target_name


def set_audit_content(content: str) -> None:
    """Set current request human-readable operation content."""
    get_audit_context().content = content


def set_audit_diff(diff_data: dict[str, Any] | list[Any] | str | None) -> None:
    """Set current request operation diff summary."""
    get_audit_context().diff_data = diff_data


def set_audit_extra(**extra: Any) -> None:
    """Merge extra values into current request audit context."""
    get_audit_context().extra.update(extra)


def mask_sensitive(value: Any) -> Any:
    """Mask sensitive values inside nested structures."""
    if isinstance(value, dict):
        masked: dict[str, Any] = {}
        for key, item in value.items():
            normalized = str(key).lower().replace("-", "_")
            if any(sensitive_key in normalized for sensitive_key in SENSITIVE_KEYS):
                masked[key] = "***"
            else:
                masked[key] = mask_sensitive(item)
        return masked
    if isinstance(value, list):
        return [mask_sensitive(item) for item in value]
    return value


def json_dumps(value: Any) -> str | None:
    """Serialize one value as compact JSON text."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(mask_sensitive(value), ensure_ascii=False, default=str)


def _truncate(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    return value if len(value) <= limit else value[: limit - 3] + "..."


def _request_ip(request: Request) -> str | None:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",", 1)[0].strip()
    return request.client.host if request.client else None


def _default_meta_for_request(request: Request) -> AuditMeta | None:
    path = request.url.path
    method = request.method.upper()
    if path == "/api/auth/login":
        return AuditMeta("auth", "系统管理", "LOGIN", "auth:login", "用户登录系统", True, False, "WEB_ADMIN")
    if path == "/api/auth/logout":
        return AuditMeta("auth", "系统管理", "LOGOUT", "auth:logout", "用户退出系统", False, False, "WEB_ADMIN")
    if path.startswith("/api/public/approval/feishu/action"):
        return AuditMeta("approval", "审批中心", "APPROVE", "approval:feishu-action", "飞书审批动作", True, False, "FEISHU")
    if path.startswith("/api/public/invoices/callback") or path.startswith("/api/public/invoices/baiwang/callback"):
        return AuditMeta("finance", "财务管理", "CALLBACK", "finance:invoice:callback", "接收发票云开票回调", True, False, "PUBLIC")
    if path.startswith("/api/public/contracts/signing") and method != "GET":
        return AuditMeta("crm", "CRM管理", "SIGN", "crm:c-contract:public-sign", "公开合同签署动作", True, False, "PUBLIC")
    if path.startswith("/api/public/education/schedules/") and path.endswith("/signing/submit"):
        return AuditMeta("education", "教务管理", "SIGN", "education:teaching-plan:public-sign", "学员扫码签到", True, False, "PUBLIC")
    if path.startswith("/api/admin/") and method in {"POST", "PUT", "PATCH", "DELETE"}:
        operation_type = {
            "POST": "CREATE",
            "PUT": "UPDATE",
            "PATCH": "UPDATE",
            "DELETE": "DELETE",
        }[method]
        return AuditMeta("system", "系统管理", operation_type, f"{method} {path}", f"{method} {path}")
    return None


def _route_meta(request: Request) -> AuditMeta | None:
    endpoint = request.scope.get("endpoint")
    meta = getattr(endpoint, "_audit_meta", None)
    if isinstance(meta, AuditMeta):
        return meta
    return _default_meta_for_request(request)


def _should_record(request: Request, meta: AuditMeta | None) -> bool:
    if meta is None:
        return False
    if request.method.upper() == "OPTIONS":
        return False
    if request.method.upper() == "GET" and not meta.record_query:
        return False
    return True


async def _request_payload(request: Request) -> dict[str, Any]:
    payload: dict[str, Any] = {"query": dict(request.query_params)}
    return payload


def _decode_request_body(body: bytes, content_type: str | None) -> Any:
    """Decode one request body for audit storage."""
    if not body:
        return None
    text = body.decode("utf-8", errors="replace")
    lowered = (content_type or "").lower()
    if "application/json" in lowered:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text
    return text


def write_operation_log(
    *,
    meta: AuditMeta,
    context: AuditContext,
    request: Request,
    status_code: int | None,
    success: bool,
    duration_ms: int,
    result_code: str | None = None,
    result_message: str | None = None,
    request_params: dict[str, Any] | None = None,
) -> None:
    """Persist one operation log row."""
    db = SessionLocal()
    try:
        item = SystemLog(
            request_id=get_request_id(),
            module=meta.module,
            module_name=meta.module_name,
            action=meta.action,
            operation_type=meta.operation_type,
            content=_truncate(context.content or meta.default_content, 512),
            operator_id=context.operator_id,
            operator_name=_truncate(context.operator_name, 64),
            target_type=context.target_type,
            target_id=context.target_id,
            target_name=_truncate(context.target_name, 128),
            request_method=request.method.upper(),
            request_path=_truncate(request.url.path, 255),
            request_params=json_dumps(request_params),
            diff_data=json_dumps(context.diff_data),
            success=success,
            status_code=status_code,
            result_code=result_code,
            result_message=_truncate(result_message, 255),
            ip=_request_ip(request),
            user_agent=_truncate(request.headers.get("user-agent"), 255),
            duration_ms=duration_ms,
            is_sensitive=meta.is_sensitive,
            source=meta.source,
        )
        db.add(item)
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


class OperationAuditMiddleware:
    """Record operation logs for auditable requests."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = time.perf_counter()
        request = Request(scope, receive)
        meta = _route_meta(request)
        reset_audit_context(meta)
        request_params: dict[str, Any] | None = None
        body_bytes = b""
        content_type = request.headers.get("content-type")
        if _should_record(request, meta):
            payload = await request.body()
            body_bytes = payload
            request_params = await _request_payload(request)
            body = _decode_request_body(payload, content_type)
            if body is not None:
                request_params["body"] = body
        else:
            body_bytes = await request.body()
        status_code: int | None = None
        result_code: str | None = None
        result_message: str | None = None

        body_sent = False

        async def receive_wrapper() -> Message:
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": body_bytes, "more_body": False}
            return {"type": "http.disconnect"}

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive_wrapper, send_wrapper)
        except Exception as exc:
            status_code = getattr(exc, "status_code", 500)
            result_code = getattr(exc, "code", None) or exc.__class__.__name__
            result_message = getattr(exc, "message", None) or str(exc)
            raise
        finally:
            duration_ms = int((time.perf_counter() - start) * 1000)
            context = get_audit_context()
            meta = context.meta or meta
            if meta is not None and _should_record(request, meta):
                success = status_code is not None and status_code < 400
                if result_code is None and not success:
                    result_code = f"HTTP-{status_code}"
                if result_message is None and not success:
                    result_message = "请求处理失败"
                write_operation_log(
                    meta=meta,
                    context=context,
                    request=request,
                    status_code=status_code,
                    success=success,
                    duration_ms=duration_ms,
                    result_code=result_code,
                    result_message=result_message,
                    request_params=request_params,
                )


def audit_context_as_dict() -> dict[str, Any]:
    """Return current audit context as a dict for diagnostics."""
    context = get_audit_context()
    return asdict(context)
