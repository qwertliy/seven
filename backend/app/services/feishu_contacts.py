from __future__ import annotations

import re
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from pypinyin import lazy_pinyin
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import hash_password
from app.models.approval import UserFeishuBinding
from app.models.auth import UnifiedUser
from app.services.feishu_approval import ensure_feishu_response_success, get_feishu_client, require_feishu_enabled
from lark_oapi.api.contact.v3.model.children_department_request import ChildrenDepartmentRequest
from lark_oapi.api.contact.v3.model.find_by_department_user_request import FindByDepartmentUserRequest


def _now_iso() -> str:
    """Return the current UTC timestamp string."""
    return datetime.now(UTC).isoformat()


def _normalize_text(value: Any) -> str | None:
    """Normalize arbitrary text input into a trimmed string."""
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def _is_empty_value(value: Any) -> bool:
    """Return whether one SDK field value should be treated as empty."""
    return value is None or value == "" or value == [] or value == {}


def _normalize_phone(value: Any) -> str | None:
    """Normalize phone numbers into comparable mainland-China-friendly digits."""
    raw = _normalize_text(value)
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return None
    if digits.startswith("86") and len(digits) > 11:
        digits = digits[2:]
    return digits or None


def _truncate_text(value: str | None, max_length: int) -> str | None:
    """Truncate one optional string to fit database column constraints."""
    if value is None:
        return None
    return value[:max_length]


def _normalize_avatar_url(value: Any) -> str | None:
    """Extract one usable avatar URL from Feishu user payloads."""
    if value is None:
        return None
    if isinstance(value, str):
        return _truncate_text(_normalize_text(value), 255)
    if isinstance(value, dict):
        for key in ("avatar_origin", "avatar_240", "avatar_72", "avatar_640", "avatar_big", "avatar_middle", "avatar_thumb"):
            url = _normalize_text(value.get(key))
            if url:
                return _truncate_text(url, 255)
    return None


def _get_default_password() -> str:
    """Return the default password used for auto-created synced users."""
    settings = get_settings()
    if settings.admin_init_password and settings.admin_init_password != "CHANGE_ME":
        return settings.admin_init_password
    return "Admin@123456"


def _build_username_base(real_name: str, remote_identity: str) -> str:
    """Build one username base from Chinese full pinyin with safe fallback."""
    parts = [segment.lower() for segment in lazy_pinyin(real_name, errors="ignore") if segment]
    base = "".join(parts)
    if not base:
        base = re.sub(r"[^a-z0-9]+", "", real_name.lower())
    if not base:
        suffix = re.sub(r"[^a-z0-9]+", "", remote_identity.lower())
        base = f"feishu{suffix[-8:]}" if suffix else "feishuuser"
    return base[:64]


def _generate_unique_username(db: Session, real_name: str, remote_identity: str) -> str:
    """Generate one unique local username for a synced Feishu user."""
    base = _build_username_base(real_name, remote_identity)
    candidate = base
    suffix = 2
    while (
        db.query(UnifiedUser.id)
        .filter(UnifiedUser.username == candidate)
        .first()
        is not None
    ):
        suffix_text = str(suffix)
        candidate = f"{base[: max(1, 64 - len(suffix_text))]}{suffix_text}"
        suffix += 1
    return candidate


def _serialize_sdk_model(value: Any) -> dict[str, Any]:
    """Serialize one Feishu SDK model into a plain dict."""
    result: dict[str, Any] = {}
    for key, raw_value in vars(value).items():
        if key.startswith("_") or raw_value is None:
            continue
        if hasattr(raw_value, "__dict__"):
            result[key] = _serialize_sdk_model(raw_value)
            continue
        if isinstance(raw_value, list):
            result[key] = [
                _serialize_sdk_model(item) if hasattr(item, "__dict__") else item
                for item in raw_value
            ]
            continue
        result[key] = raw_value
    return result


def _paginate_department_children(department_id: str) -> list[dict[str, Any]]:
    """Load all child departments for one department by SDK pagination."""
    items: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        request_builder = (
            ChildrenDepartmentRequest.builder()
            .department_id(department_id)
            .department_id_type("open_department_id")
            .page_size(50)
        )
        if page_token:
            request_builder.page_token(page_token)
        try:
            response = get_feishu_client().contact.v3.department.children(request_builder.build())
        except Exception as exc:  # pragma: no cover - depends on remote SDK/runtime failures.
            raise AppError("FEISHU-APPROVAL-003", "飞书接口请求失败", 502, {"message": str(exc)}) from exc
        ensure_feishu_response_success(response)
        page_items = getattr(response.data, "items", None) or []
        items.extend([_serialize_sdk_model(item) for item in page_items])
        if not getattr(response.data, "has_more", False):
            break
        page_token = _normalize_text(getattr(response.data, "page_token", None))
        if not page_token:
            break
    return items


def _paginate_department_users(department_id: str) -> list[dict[str, Any]]:
    """Load all users under one department by SDK pagination."""
    items: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        request_builder = (
            FindByDepartmentUserRequest.builder()
            .department_id(department_id)
            .department_id_type("open_department_id")
            .user_id_type("open_id")
            .page_size(50)
        )
        if page_token:
            request_builder.page_token(page_token)
        try:
            response = get_feishu_client().contact.v3.user.find_by_department(request_builder.build())
        except Exception as exc:  # pragma: no cover - depends on remote SDK/runtime failures.
            raise AppError("FEISHU-APPROVAL-003", "飞书接口请求失败", 502, {"message": str(exc)}) from exc
        ensure_feishu_response_success(response)
        page_items = getattr(response.data, "items", None) or []
        items.extend([_serialize_sdk_model(item) for item in page_items])
        if not getattr(response.data, "has_more", False):
            break
        page_token = _normalize_text(getattr(response.data, "page_token", None))
        if not page_token:
            break
    return items


def _collect_department_ids() -> list[str]:
    """Collect all accessible Feishu open department ids from the tenant root."""
    queue = ["0"]
    seen = {"0"}
    ordered = ["0"]
    while queue:
        department_id = queue.pop(0)
        children = _paginate_department_children(department_id)
        for child in children:
            child_id = _normalize_text(child.get("open_department_id") or child.get("department_id"))
            if not child_id or child_id in seen:
                continue
            seen.add(child_id)
            ordered.append(child_id)
            queue.append(child_id)
    return ordered


def _collect_feishu_users() -> list[dict[str, Any]]:
    """Collect all accessible Feishu users and deduplicate them by identity."""
    users_by_identity: dict[str, dict[str, Any]] = {}
    for department_id in _collect_department_ids():
        rows = _paginate_department_users(department_id)
        for row in rows:
            open_id = _normalize_text(row.get("open_id"))
            user_id = _normalize_text(row.get("user_id"))
            identity = open_id or user_id
            if not identity:
                continue
            existing = users_by_identity.get(identity)
            if existing is None:
                users_by_identity[identity] = row
                continue
            # Merge sparse department rows into one richer user record.
            for key, value in row.items():
                if _is_empty_value(existing.get(key)) and not _is_empty_value(value):
                    existing[key] = value
    return list(users_by_identity.values())


def _match_local_user(
    *,
    remote_open_id: str | None,
    remote_user_id: str | None,
    remote_name: str | None,
    remote_mobile: str | None,
    binding_by_identity: dict[str, UserFeishuBinding],
    local_users_by_id: dict[int, UnifiedUser],
    users_by_phone: dict[str, list[UnifiedUser]],
    users_by_name: dict[str, list[UnifiedUser]],
) -> tuple[UnifiedUser | None, str]:
    """Find the best local user candidate for one Feishu account."""
    for identity in [remote_open_id, remote_user_id]:
        if not identity:
            continue
        binding = binding_by_identity.get(identity)
        if binding is None:
            continue
        user = local_users_by_id.get(binding.user_id)
        if user is not None:
            return user, "binding"

    if remote_mobile:
        candidates = users_by_phone.get(remote_mobile, [])
        if len(candidates) == 1:
            return candidates[0], "phone"

    if remote_name:
        candidates = users_by_name.get(remote_name, [])
        if len(candidates) == 1:
            return candidates[0], "name"

    return None, "new"


def sync_feishu_users_to_local(db: Session, *, operator_id: int) -> dict[str, Any]:
    """Sync accessible Feishu users into local users and binding records."""
    require_feishu_enabled()
    settings = get_settings()
    remote_users = _collect_feishu_users()

    local_users = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.is_deleted.is_(False))
        .all()
    )
    local_users_by_id = {item.id: item for item in local_users}

    users_by_phone: dict[str, list[UnifiedUser]] = defaultdict(list)
    users_by_name: dict[str, list[UnifiedUser]] = defaultdict(list)
    for user in local_users:
        normalized_phone = _normalize_phone(user.phone)
        if normalized_phone:
            users_by_phone[normalized_phone].append(user)
        normalized_name = _normalize_text(user.real_name)
        if normalized_name:
            users_by_name[normalized_name].append(user)

    bindings = (
        db.query(UserFeishuBinding)
        .filter(
            UserFeishuBinding.tenant_key == settings.feishu_tenant_key,
            UserFeishuBinding.is_deleted.is_(False),
        )
        .all()
    )
    binding_by_user_id = {item.user_id: item for item in bindings}
    binding_by_identity: dict[str, UserFeishuBinding] = {}
    for binding in bindings:
        for identity in [binding.feishu_open_id, binding.feishu_user_id]:
            normalized_identity = _normalize_text(identity)
            if normalized_identity:
                binding_by_identity[normalized_identity] = binding

    created_users = 0
    updated_users = 0
    created_bindings = 0
    updated_bindings = 0
    matched_by_phone = 0
    matched_by_name = 0
    matched_by_binding = 0
    skipped_users = 0
    samples: list[dict[str, Any]] = []
    now_iso = _now_iso()
    default_password = _get_default_password()

    for remote_user in remote_users:
        remote_open_id = _normalize_text(remote_user.get("open_id"))
        remote_user_id = _normalize_text(remote_user.get("user_id"))
        remote_name = _truncate_text(_normalize_text(remote_user.get("name")), 64)
        remote_mobile = _truncate_text(_normalize_phone(remote_user.get("mobile")), 32)
        remote_email = _truncate_text(_normalize_text(remote_user.get("email")), 128)
        remote_avatar = _normalize_avatar_url(
            remote_user.get("avatar") or remote_user.get("avatar_url") or remote_user.get("avatar_thumb")
        )
        remote_identity = remote_open_id or remote_user_id
        if not remote_identity or not remote_name:
            skipped_users += 1
            continue

        local_user, match_type = _match_local_user(
            remote_open_id=remote_open_id,
            remote_user_id=remote_user_id,
            remote_name=remote_name,
            remote_mobile=remote_mobile,
            binding_by_identity=binding_by_identity,
            local_users_by_id=local_users_by_id,
            users_by_phone=users_by_phone,
            users_by_name=users_by_name,
        )

        if local_user is None:
            username = _generate_unique_username(db, remote_name, remote_identity)
            local_user = UnifiedUser(
                username=username,
                password_hash=hash_password(default_password),
                real_name=remote_name,
                avatar=remote_avatar,
                phone=remote_mobile,
                email=remote_email,
                status="ACTIVE",
                created_by=operator_id,
                updated_by=operator_id,
            )
            db.add(local_user)
            db.flush()
            local_users_by_id[local_user.id] = local_user
            users_by_name[remote_name].append(local_user)
            if remote_mobile:
                users_by_phone[remote_mobile].append(local_user)
            created_users += 1
        else:
            changed = False
            if match_type == "binding":
                matched_by_binding += 1
            elif match_type == "phone":
                matched_by_phone += 1
            elif match_type == "name":
                matched_by_name += 1
            if not _normalize_phone(local_user.phone) and remote_mobile:
                local_user.phone = remote_mobile
                users_by_phone[remote_mobile].append(local_user)
                changed = True
            if not _normalize_text(local_user.email) and remote_email:
                local_user.email = remote_email
                changed = True
            if remote_avatar and _normalize_text(local_user.avatar) != remote_avatar:
                local_user.avatar = remote_avatar
                changed = True
            if changed:
                local_user.updated_by = operator_id
                db.add(local_user)
                updated_users += 1

        binding = binding_by_user_id.get(local_user.id)
        created_binding = False
        if binding is None:
            binding = UserFeishuBinding(
                user_id=local_user.id,
                tenant_key=settings.feishu_tenant_key,
                created_by=operator_id,
            )
            created_binding = True

        previous_open_id = _normalize_text(binding.feishu_open_id)
        previous_user_id = _normalize_text(binding.feishu_user_id)
        binding.feishu_open_id = remote_open_id
        binding.feishu_user_id = remote_user_id or binding.feishu_user_id
        binding.status = "ACTIVE"
        binding.last_synced_at = now_iso
        binding.is_deleted = False
        binding.updated_by = operator_id
        db.add(binding)
        db.flush()

        binding_by_user_id[local_user.id] = binding
        for identity in [binding.feishu_open_id, binding.feishu_user_id]:
            normalized_identity = _normalize_text(identity)
            if normalized_identity:
                binding_by_identity[normalized_identity] = binding

        if created_binding:
            created_bindings += 1
        elif previous_open_id != binding.feishu_open_id or previous_user_id != binding.feishu_user_id:
            updated_bindings += 1

        if len(samples) < 20:
            samples.append(
                {
                    "userId": local_user.id,
                    "username": local_user.username,
                    "realName": local_user.real_name,
                    "matchType": match_type,
                    "feishuOpenId": binding.feishu_open_id,
                    "feishuUserId": binding.feishu_user_id,
                }
            )

    db.commit()
    return {
        "total": len(remote_users),
        "createdUsers": created_users,
        "updatedUsers": updated_users,
        "createdBindings": created_bindings,
        "updatedBindings": updated_bindings,
        "matchedByBinding": matched_by_binding,
        "matchedByPhone": matched_by_phone,
        "matchedByName": matched_by_name,
        "skippedUsers": skipped_users,
        "items": samples,
    }
