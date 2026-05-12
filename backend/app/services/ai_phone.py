import base64
import hashlib
import json
import os
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import redis
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser

SCRM_PREFIX = "/api-scrm/scrm"
LOGIN_PATH = "/enterprise/adminUnifiedLogin"
USER_LIST_PATH = "/enterprise/getEnterpriseUserList"
LEGACY_USER_LIST_PATH = "/scrm/enterprise/getEnterpriseUserList"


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


class AiPhoneClient:
    """Client for the Gankao AI phone SCRM admin API."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.base_url = self.settings.ai_phone_base_url.rstrip("/")

    def find_user_by_mobile(self, mobile: str) -> dict[str, Any] | None:
        """Fetch AI phone employees and return the one matching the given mobile."""
        auth = self._get_auth()
        payload = {"pageNo": 1, "pageSize": 100, "searchKeyword": mobile}
        response = self._post(USER_LIST_PATH, payload, auth=auth)
        if _is_auth_error(response):
            self._clear_cached_auth()
            auth = self._login()
            response = self._post(USER_LIST_PATH, payload, auth=auth)

        items = _extract_list_items(response)
        if items is None:
            try:
                legacy_response = self._post(LEGACY_USER_LIST_PATH, payload, auth=auth)
            except AppError as exc:
                if exc.code != "AI-PHONE-HTTP-001":
                    raise
            else:
                items = _extract_list_items(legacy_response)

        if not isinstance(items, list):
            return None

        for item in items:
            if _extract_mobile(item) == mobile:
                return item
        return None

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
            raise AppError("AI-PHONE-HTTP-001", f"AI 手机接口请求失败：HTTP {exc.code}", 502) from exc
        except URLError as exc:
            raise AppError("AI-PHONE-HTTP-002", f"AI 手机接口连接失败：{exc.reason}", 502) from exc

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise AppError("AI-PHONE-HTTP-003", "AI 手机接口返回格式异常", 502) from exc
        if not isinstance(parsed, dict):
            raise AppError("AI-PHONE-HTTP-003", "AI 手机接口返回格式异常", 502)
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


def _normalize_mobile(value: Any) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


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
        items = data.get("list") or data.get("items") or data.get("records")
        return items if isinstance(items, list) else None
    return data if isinstance(data, list) else None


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


def _status_text(value: Any) -> str:
    return {1: "正常", 2: "停用", 3: "冻结"}.get(value, "未知")
