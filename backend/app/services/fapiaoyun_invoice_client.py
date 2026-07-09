from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from threading import Lock
from typing import Any
from urllib import parse, request

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.services.invoice_platform import InvoicePlatformAdapter


FAPIAOYUN_OPEN_API_PATH = "/kapi/app/sim/openApi"
FAPIAOYUN_GET_APP_TOKEN_PATH = "/api/getAppToken.do"
FAPIAOYUN_LOGIN_PATH = "/api/login.do"
FAPIAOYUN_BLUE_ISSUE_CODE = "ALLE.INVOICE.OPEN"
FAPIAOYUN_BLUE_QUERY_CODE = "ALLE.INVOICE.QUERY"
FAPIAOYUN_RED_FLUSH_CODE = "ALLE.INVOICE.RED"
FAPIAOYUN_WITHDRAW_CODE = "BILL.WITHDRAW"
FAPIAOYUN_VOID_CODE = "BILL.INVOICE.CANCEL"


def _canonical_json(value: dict[str, Any]) -> str:
    """Return one stable JSON string."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _aes_gcm_encrypt(text: str, key: str) -> str:
    """Encrypt one JSON text with AES/GCM and return base64 output."""
    nonce = os.urandom(12)
    aesgcm = AESGCM(hashlib.sha256(key.encode("utf-8")).digest())
    encrypted = aesgcm.encrypt(nonce, text.encode("utf-8"), None)
    return base64.b64encode(nonce + encrypted).decode("utf-8")


def _aes_gcm_decrypt(value: str, key: str) -> str:
    """Decrypt one AES/GCM base64 text."""
    raw = base64.b64decode(value.encode("utf-8"))
    if len(raw) < 28:
        raise AppError("FAPIAOYUN-DECRYPT-001", "发票云密文长度不合法", 500)
    nonce, payload = raw[:12], raw[12:]
    aesgcm = AESGCM(hashlib.sha256(key.encode("utf-8")).digest())
    return aesgcm.decrypt(nonce, payload, None).decode("utf-8")


def _decode_base64_text(value: str) -> Any:
    """Decode one plain base64 text and parse JSON when possible."""
    text = base64.b64decode(value.encode("utf-8")).decode("utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _response_error(response: dict[str, Any]) -> tuple[str | None, str | None]:
    """Extract one Fapiaoyun error code and message from common response shapes."""
    data = response.get("data") if isinstance(response.get("data"), dict) else {}
    code = str(
        data.get("errorCode")
        or data.get("code")
        or response.get("errorCode")
        or response.get("code")
        or response.get("state")
        or ""
    ).strip()
    message = str(
        data.get("error_desc")
        or data.get("errorMsg")
        or data.get("message")
        or data.get("errorMessage")
        or response.get("error_desc")
        or response.get("errorMsg")
        or response.get("message")
        or response.get("errorMessage")
        or response.get("statusMessage")
        or ""
    ).strip()
    return code or None, message or None


class FapiaoyunInvoiceClient(InvoicePlatformAdapter):
    """Minimal HTTP client for Fapiaoyun invoice APIs."""

    _cached_access_token: str | None = None
    _cached_access_token_expires_at: float = 0
    _token_lock = Lock()

    def __init__(self) -> None:
        """Initialize client configuration."""
        self._settings = get_settings()
        self._base_url = self._settings.fapiaoyun_api_base.rstrip("/")
        self._timeout = max(5, self._settings.invoice_request_timeout_seconds)

    def _require_config(self) -> None:
        """Ensure required Fapiaoyun credentials exist."""
        missing = [
            key
            for key, value in {
                "FAPIAOYUN_APP_ID": self._settings.fapiaoyun_app_id,
                "FAPIAOYUN_APP_SECRET": self._settings.fapiaoyun_app_secret,
                "FAPIAOYUN_ACCOUNT_ID": self._settings.fapiaoyun_account_id,
                "FAPIAOYUN_USER": self._settings.fapiaoyun_user,
                "FAPIAOYUN_TENANT_ID": self._settings.fapiaoyun_tenant_id,
            }.items()
            if not value
        ]
        if missing:
            raise AppError("FAPIAOYUN-CONFIG-001", f"发票云配置缺失：{', '.join(missing)}", 500)

    def _request_json(self, url: str, body: str) -> dict[str, Any]:
        """POST one JSON document and return a parsed response."""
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
        except Exception as exc:  # pragma: no cover - runtime/network guard
            raise AppError("FAPIAOYUN-HTTP-001", f"发票云接口调用失败：{exc}", 502) from exc

    def _request_token(self) -> str:
        """Request one app_token then cache it."""
        self._require_config()
        body = _canonical_json(
            {
                "appId": self._settings.fapiaoyun_app_id,
                "appSecret": self._settings.fapiaoyun_app_secret,
                "tenantid": self._settings.fapiaoyun_tenant_id,
                "accountId": self._settings.fapiaoyun_account_id,
            }
        )
        response = self._request_json(f"{self._base_url}{FAPIAOYUN_GET_APP_TOKEN_PATH}", body)
        data = response.get("data") if isinstance(response.get("data"), dict) else {}
        token = str(data.get("app_token") or "").strip()
        if not token:
            code, message = _response_error(response)
            suffix = f"（{code}）" if code else ""
            raise AppError("FAPIAOYUN-TOKEN-001", f"{message or '发票云 app_token 获取失败'}{suffix}", 502)
        return token

    def _access_token(self) -> str:
        """Return one cached access_token."""
        now = time.time()
        if self._cached_access_token and self._cached_access_token_expires_at > now + 60:
            return self._cached_access_token
        with self._token_lock:
            now = time.time()
            if self._cached_access_token and self._cached_access_token_expires_at > now + 60:
                return self._cached_access_token
            app_token = self._request_token()
            body = _canonical_json(
                {
                    "user": self._settings.fapiaoyun_user,
                    "apptoken": app_token,
                    "tenantid": self._settings.fapiaoyun_tenant_id,
                    "accountId": self._settings.fapiaoyun_account_id,
                    "usertype": self._settings.fapiaoyun_user_type,
                }
            )
            response = self._request_json(f"{self._base_url}{FAPIAOYUN_LOGIN_PATH}", body)
            data = response.get("data") if isinstance(response.get("data"), dict) else {}
            token = str(data.get("access_token") or "").strip()
            if not token:
                code, message = _response_error(response)
                suffix = f"（{code}）" if code else ""
                raise AppError("FAPIAOYUN-TOKEN-002", f"{message or '发票云 access_token 获取失败'}{suffix}", 502)
            expires_at = float(data.get("expire_time") or 0) / 1000.0
            type(self)._cached_access_token = token
            type(self)._cached_access_token_expires_at = expires_at
            return token

    def _encode_payload(self, payload: Any) -> str:
        """Encode one payload according to configured transport mode."""
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)
        aes_key = (self._settings.fapiaoyun_aes_key or "").strip()
        if aes_key:
            return _aes_gcm_encrypt(text, aes_key)
        return base64.b64encode(text.encode("utf-8")).decode("utf-8")

    def _decode_payload(self, value: str) -> Any:
        """Decode one payload according to configured transport mode."""
        aes_key = (self._settings.fapiaoyun_aes_key or "").strip()
        if aes_key:
            try:
                text = _aes_gcm_decrypt(value, aes_key)
            except Exception:
                return _decode_base64_text(value)
        else:
            return _decode_base64_text(value)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def _post_open_api(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Post one business payload to the openApi entry."""
        self._require_config()
        access_token = self._access_token()
        query = parse.urlencode({"access_token": access_token})
        headers = {
            "Content-Type": "application/json;charset=UTF-8",
            "access_token": access_token,
        }
        body = _canonical_json(
            {
                "requestId": str(payload.get("requestId") or ""),
                "businessSystemCode": self._settings.fapiaoyun_business_system_code,
                "interfaceCode": payload.get("interfaceCode"),
                "data": self._encode_payload(payload.get("data") or {}),
            }
        )
        req = request.Request(
            url=f"{self._base_url}{FAPIAOYUN_OPEN_API_PATH}?{query}",
            data=body.encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self._timeout) as response:
                text = response.read().decode("utf-8")
                response = json.loads(text)
                response = response if isinstance(response, dict) else {"response": response}
        except AppError:
            raise
        except Exception as exc:  # pragma: no cover - runtime/network guard
            raise AppError("FAPIAOYUN-HTTP-001", f"发票云接口调用失败：{exc}", 502) from exc
        if isinstance(response.get("data"), str):
            try:
                response["decodedData"] = self._decode_payload(response["data"])
                if isinstance(response["decodedData"], str):
                    response["decodedData"] = {"serialNo": response["decodedData"].strip()}
            except Exception:
                pass
        return response

    def issue_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Submit one blue invoice request."""
        return self._post_open_api({"requestId": request_id or "", "interfaceCode": FAPIAOYUN_BLUE_ISSUE_CODE, "data": payload})

    def query_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Query one invoice request result."""
        return self._post_open_api({"requestId": request_id or "", "interfaceCode": FAPIAOYUN_BLUE_QUERY_CODE, "data": payload})

    def query_invoice_page(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Query one invoice page-like result."""
        return self.query_invoice(payload, request_id=request_id)

    def red_flush_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Submit one red-flush request."""
        return self._post_open_api({"requestId": request_id or "", "interfaceCode": FAPIAOYUN_RED_FLUSH_CODE, "data": payload})

    def void_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Submit one void request."""
        return self._post_open_api({"requestId": request_id or "", "interfaceCode": FAPIAOYUN_VOID_CODE, "data": payload})

    def withdraw_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Withdraw one submitted invoice request."""
        return self._post_open_api({"requestId": request_id or "", "interfaceCode": FAPIAOYUN_WITHDRAW_CODE, "data": payload})

    def handle_callback(self, payload: dict[str, Any], verify_token: str | None = None) -> dict[str, Any]:
        """Handle one callback payload."""
        expected = (self._settings.fapiaoyun_callback_verify_token or "").strip()
        if expected:
            provided = (verify_token or str(payload.get("verifyToken") or "")).strip()
            if not provided or provided != expected:
                raise AppError("FAPIAOYUN-CALLBACK-SIGN-001", "发票云回调校验失败", 403)
        data = payload.get("data")
        if isinstance(data, str):
            try:
                decoded = self._decode_payload(data)
                if isinstance(decoded, dict):
                    return decoded
                return {"serialNo": str(decoded or "").strip()}
            except Exception:
                pass
        if isinstance(data, dict):
            return data
        return payload
