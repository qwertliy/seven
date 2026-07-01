from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from collections.abc import Mapping
from types import SimpleNamespace
from urllib import error, request

from app.core.exceptions import AppError


CHINAUMS_DEFAULTS = {
    "chinaums_env": "test",
    "chinaums_api_base": "https://test-api-open.chinaums.com",
    "chinaums_app_id": None,
    "chinaums_app_key": None,
    "chinaums_mid": None,
    "chinaums_tid": None,
    "chinaums_inst_mid": "QRPAYDEFAULT",
    "chinaums_msg_src_id": None,
    "chinaums_comm_key": None,
    "chinaums_notify_url": None,
    "chinaums_return_url": None,
    "chinaums_request_timeout_seconds": 15,
    "chinaums_order_payment_test_amount_cent": None,
}


def _canonical_json(value: dict | list | str | int | float | bool | None) -> str:
    """Return one stable JSON string for signing and storage."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _sorted_query_string(payload: Mapping[str, object]) -> str:
    """Return one canonical query string for signature calculation."""
    items: list[str] = []
    for key in sorted(payload.keys()):
        value = payload[key]
        if value is None or key == "sign":
            continue
        if isinstance(value, (dict, list)):
            normalized = _canonical_json(value)
        else:
            normalized = str(value)
        items.append(f"{key}={normalized}")
    return "&".join(items)


class ChinaumsPayClient:
    """Minimal HTTP client for Chinaums bill payment APIs."""

    def __init__(self, overrides: dict[str, object] | None = None) -> None:
        values = dict(CHINAUMS_DEFAULTS)
        values.update({key: value for key, value in (overrides or {}).items() if value is not None and value != ""})
        self._settings = SimpleNamespace(**values)
        self._base_url = str(self._settings.chinaums_api_base).rstrip("/")
        self._timeout = max(5, int(self._settings.chinaums_request_timeout_seconds or 15))

    def _require_settings(self) -> None:
        """Ensure required payment credentials are configured."""
        if not self._settings.chinaums_mid or not self._settings.chinaums_tid:
            raise AppError("CHINAUMS-CONFIG-001", "银联商务商户配置不完整", 500)
        if not self._settings.chinaums_app_id or not self._settings.chinaums_app_key:
            raise AppError("CHINAUMS-CONFIG-003", "银联商务开放平台应用配置不完整", 500)
        if not self._settings.chinaums_comm_key:
            raise AppError("CHINAUMS-CONFIG-002", "银联商务通讯密钥未配置", 500)

    def _signature(self, body: bytes, timestamp: str, nonce: str) -> str:
        """Create one request signature for body-sig authentication."""
        self._require_settings()
        body_digest = hashlib.sha256(body).hexdigest()
        plaintext = f"{self._settings.chinaums_app_id or ''}{timestamp}{nonce}{body_digest}"
        digest = hmac.new(
            self._settings.chinaums_app_key.encode("utf-8"),
            plaintext.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        return base64.b64encode(digest).decode("utf-8")

    def _headers(self, body: bytes) -> dict[str, str]:
        """Build request headers for Chinaums APIs."""
        self._require_settings()
        timestamp = time.strftime("%Y%m%d%H%M%S", time.localtime())
        nonce = uuid.uuid4().hex
        app_id = self._settings.chinaums_app_id or ""
        signature = self._signature(body, timestamp, nonce)
        auth = f'OPEN-BODY-SIG AppId="{app_id}",Timestamp="{timestamp}",Nonce="{nonce}",Signature="{signature}"'
        return {
            "Content-Type": "application/json",
            "Authorization": auth,
        }

    def post(self, path: str, payload: dict[str, object]) -> dict:
        """Send one POST request to Chinaums and parse JSON response."""
        self._require_settings()
        body = _canonical_json(payload).encode("utf-8")
        req = request.Request(
            url=f"{self._base_url}{path}",
            data=body,
            headers=self._headers(body),
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self._timeout) as resp:
                text = resp.read().decode("utf-8")
                return json.loads(text)
        except error.HTTPError as exc:  # pragma: no cover - network/runtime guard
            response_text = ""
            try:
                response_text = exc.read().decode("utf-8", errors="replace")
            except Exception:
                response_text = ""
            detail = f"HTTP Error {exc.code}: {response_text}" if response_text else f"HTTP Error {exc.code}:"
            raise AppError("CHINAUMS-HTTP-001", f"银联商务接口调用失败：{detail}", 502) from exc
        except Exception as exc:  # pragma: no cover - network/runtime guard
            raise AppError("CHINAUMS-HTTP-001", f"银联商务接口调用失败：{exc}", 502) from exc

    def sign_notify(self, payload: dict[str, object]) -> str:
        """Create one notification signature for verification support."""
        self._require_settings()
        canonical = _sorted_query_string(payload)
        return hashlib.sha256(f"{canonical}{self._settings.chinaums_comm_key}".encode("utf-8")).hexdigest().upper()

    def verify_notify_sign(self, payload: dict[str, object]) -> bool:
        """Verify one notification payload signature."""
        sign = str(payload.get("sign") or "").strip()
        if not sign:
            return False
        cloned = dict(payload)
        cloned.pop("sign", None)
        expected = self.sign_notify(cloned)
        return sign.upper() == expected.upper()
