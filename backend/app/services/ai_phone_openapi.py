import hashlib
import hmac
import json
import os
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.core.config import get_settings
from app.core.exceptions import AppError

OPENAPI_PREFIX = "/api-scrm/openapi"
TOKEN_PATH = "/openapi/auth/token"
TOKEN_URL_PATH = "/auth/token"
CLUE_IMPORT_URL_PATH = "/clue/import"
DEPARTMENT_TREE_URL_PATH = "/org/departmentTree"
DEFAULT_ENTERPRISE_ID = "aidgck502775"


class AiPhoneOpenApiClient:
    """Client for AI phone SCRM OpenAPI clue import."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.base_url = self.settings.ai_phone_base_url.rstrip("/")
        self.app_id = self.settings.ai_phone_openapi_app_id or "app_68ed4653f083a386"
        self.app_secret = self.settings.ai_phone_openapi_app_secret
        self.enterprise_id = self.settings.ai_phone_openapi_enterprise_id or DEFAULT_ENTERPRISE_ID
        if not self.app_secret:
            raise AppError("AI-PHONE-OPENAPI-CONFIG-001", "AI手机OpenAPI密钥未配置", 500)

    def import_clues(self, clues: list[dict[str, Any]], request_id: str) -> dict[str, Any]:
        """Import clues into AI phone SCRM via OpenAPI."""
        if not clues:
            return {
                "total": 0,
                "created": 0,
                "updated": 0,
                "failed": 0,
                "assigned": 0,
                "results": [],
            }
        token = self._access_token()
        response = self._post_openapi(
            CLUE_IMPORT_URL_PATH,
            {"clues": clues, "requestId": request_id},
            {"Authorization": f"Bearer {token}"},
        )
        if response.get("err"):
            raise AppError("AI-PHONE-OPENAPI-IMPORT-001", _error_message(response), 502)
        data = response.get("data")
        if not isinstance(data, dict):
            raise AppError("AI-PHONE-OPENAPI-IMPORT-002", "AI手机线索导入返回格式异常", 502)
        return data

    def list_department_tree(self, with_users: bool = True) -> list[dict[str, Any]]:
        """Return AI phone department tree from OpenAPI."""
        token = self._access_token()
        response = self._post_openapi(
            DEPARTMENT_TREE_URL_PATH,
            {"withUsers": with_users},
            {"Authorization": f"Bearer {token}"},
        )
        if response.get("err"):
            raise AppError("AI-PHONE-OPENAPI-ORG-001", _error_message(response), 502)
        data = response.get("data")
        items = data.get("list") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise AppError("AI-PHONE-OPENAPI-ORG-002", "AI手机组织架构返回格式异常", 502)
        return [item for item in items if isinstance(item, dict)]

    def _access_token(self) -> str:
        body = {"grantType": "client_credentials", "enterpriseId": self.enterprise_id}
        timestamp = str(int(time.time()))
        nonce = os.urandom(12).hex()
        body_hash = hashlib.sha256(_stable_json(body).encode("utf-8")).hexdigest()
        canonical = f"POST\n{TOKEN_PATH}\n{timestamp}\n{nonce}\n{body_hash}"
        signature = hmac.new(
            str(self.app_secret).encode("utf-8"),
            canonical.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        response = self._post_openapi(
            TOKEN_URL_PATH,
            body,
            {
                "X-App-Id": self.app_id,
                "X-Timestamp": timestamp,
                "X-Nonce": nonce,
                "X-Signature": signature,
            },
        )
        data = response.get("data")
        token = data.get("accessToken") if isinstance(data, dict) else None
        if not token:
            raise AppError("AI-PHONE-OPENAPI-TOKEN-001", _error_message(response), 502)
        return str(token)

    def _post_openapi(
        self,
        path: str,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{OPENAPI_PREFIX}{path}"
        request = Request(
            url,
            data=_stable_json(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **(headers or {})},
            method="POST",
        )
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read().decode("utf-8")
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            raise AppError("AI-PHONE-OPENAPI-HTTP-001", f"AI手机OpenAPI请求失败：HTTP {exc.code}", 502) from exc
        except URLError as exc:
            raise AppError("AI-PHONE-OPENAPI-HTTP-002", f"AI手机OpenAPI连接失败：{exc.reason}", 502) from exc
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise AppError("AI-PHONE-OPENAPI-HTTP-003", "AI手机OpenAPI返回格式异常", 502) from exc
        if not isinstance(parsed, dict):
            raise AppError("AI-PHONE-OPENAPI-HTTP-003", "AI手机OpenAPI返回格式异常", 502)
        return parsed


def _stable_json(value: Any) -> str:
    """Return compact JSON with sorted object keys."""
    return json.dumps(_sort_deep(value), ensure_ascii=False, separators=(",", ":"))


def _sort_deep(value: Any) -> Any:
    """Sort dictionary keys recursively for OpenAPI signing."""
    if isinstance(value, list):
        return [_sort_deep(item) for item in value]
    if isinstance(value, dict):
        return {key: _sort_deep(value[key]) for key in sorted(value) if value[key] is not None}
    return value


def _error_message(response: dict[str, Any]) -> str:
    """Return a readable error message from an OpenAPI response."""
    err = response.get("err")
    if isinstance(err, dict):
        return str(err.get("message") or err)
    if err:
        return str(err)
    return "AI手机OpenAPI调用失败"
