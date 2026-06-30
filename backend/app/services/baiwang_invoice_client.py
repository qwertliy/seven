from __future__ import annotations

import hashlib
import json
from threading import Lock
import time
import uuid
from typing import Any
from urllib import parse, request

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.services.invoice_platform import InvoicePlatformAdapter


BAIWANG_INVOICE_ISSUE_METHOD = "baiwang.s.outputinvoice.invoice"
BAIWANG_INVOICE_FAST_RED_METHOD = "baiwang.s.outputinvoice.fastRed"
BAIWANG_INVOICE_QUERY_METHOD = "baiwang.s.outputinvoice.query"
BAIWANG_INVOICE_QUERY_PAGE_METHOD = "baiwang.s.outputinvoice.queryPage"
BAIWANG_API_VERSION = "7.0"
BAIWANG_FAST_RED_API_VERSION = "6.0"
BAIWANG_TOKEN_METHOD = "baiwang.oauth.token"


def _canonical_json(value: dict[str, Any]) -> str:
    """Return one stable JSON request body."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


class BaiwangInvoiceClient(InvoicePlatformAdapter):
    """Minimal HTTP client for Baiwang output invoice APIs."""

    _cached_token: str | None = None
    _cached_token_expires_at: float = 0
    _token_lock = Lock()

    def __init__(self) -> None:
        """Initialize Baiwang API configuration."""
        self._settings = get_settings()
        self._base_url = self._settings.baiwang_api_base.rstrip("/")
        self._timeout = max(5, self._settings.baiwang_request_timeout_seconds)

    def _require_app_credentials(self) -> None:
        """Ensure the Baiwang application credentials are configured."""
        if not self._settings.baiwang_app_key or not self._settings.baiwang_app_secret:
            raise AppError("BAIWANG-CONFIG-001", "百望开放平台 appKey 或 appSecret 未配置", 500)

    def _request_json(self, url: str, body: str) -> dict[str, Any]:
        """POST one JSON document and return a dictionary response."""
        req = request.Request(
            url=url,
            data=body.encode("utf-8"),
            headers={"Content-Type": "application/json;charset=UTF-8"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self._timeout) as response:
                text = response.read().decode("utf-8")
                parsed = json.loads(text)
                return parsed if isinstance(parsed, dict) else {"response": parsed}
        except AppError:
            raise
        except Exception as exc:  # pragma: no cover - network/runtime guard
            raise AppError("BAIWANG-HTTP-001", f"百望开票接口调用失败：{exc}", 502) from exc

    def _access_token(self) -> str:
        """Return a configured token or obtain one using the documented password grant."""
        static_token = (self._settings.baiwang_token or "").strip()
        if static_token:
            return static_token
        self._require_app_credentials()
        if not all(
            [
                self._settings.baiwang_username,
                self._settings.baiwang_password,
                self._settings.baiwang_user_salt,
            ]
        ):
            raise AppError(
                "BAIWANG-CONFIG-002",
                "百望开放平台 token 未配置，且用户名、密码或用户盐值不完整",
                500,
            )
        now = time.time()
        if self._cached_token and self._cached_token_expires_at > now + 60:
            return self._cached_token
        with self._token_lock:
            now = time.time()
            if self._cached_token and self._cached_token_expires_at > now + 60:
                return self._cached_token
            password_md5 = hashlib.md5(
                f"{self._settings.baiwang_password}{self._settings.baiwang_user_salt}".encode("utf-8")
            ).hexdigest()
            encrypted_password = hashlib.sha1(password_md5.encode("utf-8")).hexdigest()
            params = {
                "timestamp": str(int(now * 1000)),
                "method": BAIWANG_TOKEN_METHOD,
                "grant_type": "password",
                "version": self._settings.baiwang_oauth_version,
                "client_id": self._settings.baiwang_app_key or "",
            }
            response = self._request_json(
                f"{self._base_url}?{parse.urlencode(params)}",
                _canonical_json(
                    {
                        "client_secret": self._settings.baiwang_app_secret,
                        "username": self._settings.baiwang_username,
                        "password": encrypted_password,
                    }
                ),
            )
            content = response.get("response") if isinstance(response.get("response"), dict) else {}
            token = str(content.get("access_token") or "").strip()
            if not token:
                error = response.get("errorResponse") if isinstance(response.get("errorResponse"), dict) else response
                message = error.get("subMessage") or error.get("message") or "百望 token 获取失败"
                raise AppError("BAIWANG-TOKEN-001", str(message), 502)
            expires_in = max(int(content.get("expires_in") or 0), 60)
            type(self)._cached_token = token
            type(self)._cached_token_expires_at = now + expires_in
            return token

    def _public_params(self, method: str, request_id: str, *, version: str | None = None) -> dict[str, str]:
        """Build Baiwang common request parameters."""
        self._require_app_credentials()
        return {
            "method": method,
            "appKey": self._settings.baiwang_app_key or "",
            "token": self._access_token(),
            "timestamp": str(int(time.time() * 1000)),
            "format": "json",
            "version": version or BAIWANG_API_VERSION,
            "type": "sync",
            "requestId": request_id,
            "signType": self._settings.baiwang_sign_type,
            "encryptType": self._settings.baiwang_encrypt_type,
            "encryptScope": self._settings.baiwang_encrypt_scope,
        }

    def _sign(self, params: dict[str, str], body: str) -> str:
        """Create the configured Baiwang request signature."""
        secret = self._settings.baiwang_app_secret or ""
        normalized = "".join(f"{key}{params[key]}" for key in sorted(params))
        sign_type = (self._settings.baiwang_sign_type or "MD5").strip().upper()
        if sign_type not in {"MD5", "SHA256", "SM3"}:
            raise AppError("BAIWANG-SIGN-001", f"暂不支持百望签名类型：{sign_type}", 500)
        try:
            digest = hashlib.new(sign_type.lower())
        except ValueError as exc:
            raise AppError("BAIWANG-SIGN-002", f"当前运行环境不支持百望签名类型：{sign_type}", 500) from exc
        digest.update(f"{secret}{normalized}{body}{secret}".encode("utf-8"))
        return digest.hexdigest().upper()

    def post(self, method: str, payload: dict[str, Any], request_id: str | None = None, *, version: str | None = None) -> dict[str, Any]:
        """Send one Baiwang API request and return the parsed JSON body."""
        external_request_id = request_id or uuid.uuid4().hex
        body = _canonical_json(payload)
        if self._settings.baiwang_encrypt_type.upper() != "NONE" or self._settings.baiwang_encrypt_scope != "00":
            raise AppError("BAIWANG-ENCRYPT-001", "当前尚未接入百望报文加密，请使用 NONE / 00 或补充加密协议后再启用", 500)
        params = self._public_params(method, external_request_id, version=version)
        params["sign"] = self._sign(params, body)
        return self._request_json(f"{self._base_url}?{parse.urlencode(params)}", body)

    def issue_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Issue one positive output invoice through Baiwang."""
        return self.post(BAIWANG_INVOICE_ISSUE_METHOD, payload, request_id=request_id)

    def fast_red_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Submit one quick red-flush request through Baiwang."""
        return self.post(BAIWANG_INVOICE_FAST_RED_METHOD, payload, request_id=request_id, version=BAIWANG_FAST_RED_API_VERSION)

    def query_invoice_result(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Query one output invoice issue result through Baiwang."""
        return self.post(BAIWANG_INVOICE_QUERY_METHOD, payload, request_id=request_id)

    def query_invoice_page(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Query output invoice page data through Baiwang."""
        return self.post(BAIWANG_INVOICE_QUERY_PAGE_METHOD, payload, request_id=request_id)

    def withdraw_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Withdraw one invoice request through Baiwang."""
        return self.post("baiwang.s.outputinvoice.withdraw", payload, request_id=request_id)

    def red_flush_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Submit one red-flush request through Baiwang."""
        return self.fast_red_invoice(payload, request_id=request_id)

    def query_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Query one invoice request result through Baiwang."""
        return self.query_invoice_result(payload, request_id=request_id)

    def void_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Submit one void request through Baiwang."""
        return self.post("baiwang.s.outputinvoice.void", payload, request_id=request_id)

    def handle_callback(self, payload: dict[str, Any], verify_token: str | None = None) -> dict[str, Any]:
        """Handle one callback payload through Baiwang."""
        _ = verify_token
        return payload

    def verify_callback(self, payload: dict[str, Any], verify_token: str | None) -> bool:
        """Verify the optional local callback token until SM2 public-key verification is configured."""
        expected = (self._settings.baiwang_callback_verify_token or "").strip()
        if not expected:
            return True
        provided = (verify_token or str(payload.get("verifyToken") or "")).strip()
        return bool(provided and provided == expected)
