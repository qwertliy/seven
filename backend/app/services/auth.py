from datetime import UTC, datetime

from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.core.security import create_token, hash_password, verify_password
from app.models.approval import UserFeishuBinding
from app.models.auth import (
    UnifiedCompany,
    UnifiedDepartment,
    UnifiedPermission,
    UnifiedPost,
    UnifiedRole,
    UnifiedRolePermission,
    UnifiedUser,
    UnifiedUserRole,
    UnifiedUserWechatProfile,
)
from app.schemas.auth import PasswordChangeRequest, ProfileUpdateRequest


def _normalize_text(value: str | None) -> str | None:
    """Return stripped text or None for blank optional fields."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def build_login_payload(db: Session, user: UnifiedUser) -> dict:
    role_rows = (
        db.query(UnifiedUserRole, UnifiedRolePermission, UnifiedPermission)
        .join(UnifiedRolePermission, UnifiedUserRole.role_id == UnifiedRolePermission.role_id)
        .join(UnifiedPermission, UnifiedRolePermission.permission_id == UnifiedPermission.id)
        .filter(UnifiedUserRole.user_id == user.id)
        .all()
    )
    permission_codes = sorted({row[2].code for row in role_rows})
    role_ids = {row[0].role_id for row in role_rows}
    role_codes = []
    role_names = []
    if role_ids:
        roles = db.query(UnifiedRole).filter(UnifiedRole.id.in_(role_ids)).all()
        role_codes = [item.code for item in roles]
        role_names = [item.name for item in roles]

    if "SUPER_ADMIN" in role_codes:
        active_permission_rows = (
            db.query(UnifiedPermission.code)
            .filter(UnifiedPermission.is_deleted.is_(False), UnifiedPermission.status == "ACTIVE")
            .all()
        )
        permission_codes = sorted(set(permission_codes) | {row[0] for row in active_permission_rows})

    department = None
    company = None
    if user.department_id:
        department = (
            db.query(UnifiedDepartment)
            .filter(UnifiedDepartment.id == user.department_id, UnifiedDepartment.is_deleted.is_(False))
            .first()
        )
        if department:
            company = (
                db.query(UnifiedCompany)
                .filter(UnifiedCompany.id == department.company_id, UnifiedCompany.is_deleted.is_(False))
                .first()
            )

    post = None
    if user.post_id:
        post = db.query(UnifiedPost).filter(UnifiedPost.id == user.post_id, UnifiedPost.is_deleted.is_(False)).first()

    wechat_profile = (
        db.query(UnifiedUserWechatProfile)
        .filter(UnifiedUserWechatProfile.user_id == user.id)
        .first()
    )
    binding = (
        db.query(UserFeishuBinding)
        .filter(
            UserFeishuBinding.user_id == user.id,
            UserFeishuBinding.tenant_key == get_settings().feishu_tenant_key,
            UserFeishuBinding.is_deleted.is_(False),
        )
        .first()
    )

    return {
        "id": user.id,
        "username": user.username,
        "realName": user.real_name,
        "avatar": user.avatar,
        "phone": user.phone,
        "email": user.email,
        "wechat": wechat_profile.wechat if wechat_profile else None,
        "wechatQrCodeUrl": wechat_profile.wechat_qr_code_url if wechat_profile else None,
        "companyId": company.id if company else None,
        "companyName": company.name if company else None,
        "departmentId": department.id if department else None,
        "departmentName": department.name if department else None,
        "postId": post.id if post else None,
        "postName": post.name if post else None,
        "status": user.status,
        "lastLoginAt": user.last_login_at,
        "roleCodes": sorted(role_codes),
        "roleNames": sorted(role_names),
        "permissionCodes": permission_codes,
        "feishuBindingStatus": binding.status if binding else "UNBOUND",
        "feishuLastSyncedAt": binding.last_synced_at if binding else None,
    }


def _upsert_wechat_profile(db: Session, user_id: int, wechat: str | None, qr_code_url: str | None) -> None:
    """Create or update the current user's WeChat profile."""
    profile = (
        db.query(UnifiedUserWechatProfile)
        .filter(UnifiedUserWechatProfile.user_id == user_id)
        .first()
    )
    if profile is None:
        profile = UnifiedUserWechatProfile(user_id=user_id, created_by=user_id)
    profile.wechat = _normalize_text(wechat)
    profile.wechat_qr_code_url = _normalize_text(qr_code_url)
    profile.updated_by = user_id
    db.add(profile)


def _profile_diff(before: dict, after: dict) -> list[dict[str, str | None]]:
    """Build a Chinese field diff for profile updates."""
    labels = {
        "email": "邮箱",
        "wechat": "微信号",
        "wechatQrCodeUrl": "微信二维码",
    }
    changes = []
    for key, label in labels.items():
        if before.get(key) != after.get(key):
            changes.append({"字段": label, "修改前": before.get(key), "修改后": after.get(key)})
    return changes


def update_current_user_profile(db: Session, user: UnifiedUser, payload: ProfileUpdateRequest) -> dict:
    """Update the current user's editable profile fields."""
    current_profile = (
        db.query(UnifiedUserWechatProfile)
        .filter(UnifiedUserWechatProfile.user_id == user.id)
        .first()
    )
    before = {
        "email": user.email,
        "wechat": current_profile.wechat if current_profile else None,
        "wechatQrCodeUrl": current_profile.wechat_qr_code_url if current_profile else None,
    }

    user.email = _normalize_text(payload.email)
    user.updated_by = user.id
    db.add(user)
    _upsert_wechat_profile(db, user.id, payload.wechat, payload.wechat_qr_code_url)
    db.commit()
    db.refresh(user)

    after = {
        "email": user.email,
        "wechat": _normalize_text(payload.wechat),
        "wechatQrCodeUrl": _normalize_text(payload.wechat_qr_code_url),
    }
    changes = _profile_diff(before, after)
    set_audit_target("auth_user", user.id, user.real_name)
    set_audit_content(f"用户【{user.real_name}】修改个人资料")
    set_audit_diff(changes)
    return build_login_payload(db, user)


def change_current_user_password(db: Session, user: UnifiedUser, payload: PasswordChangeRequest) -> None:
    """Change the current user's password after verifying the old password."""
    if not verify_password(payload.old_password, user.password_hash):
        raise AppError("AUTH-PASSWORD-OLD-INVALID-001", "原密码不正确", 400)
    if verify_password(payload.new_password, user.password_hash):
        raise AppError("AUTH-PASSWORD-SAME-001", "新密码不能与原密码相同", 400)

    before_version = user.token_version
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    user.updated_by = user.id
    db.add(user)
    db.commit()
    set_audit_target("auth_user", user.id, user.real_name)
    set_audit_content(f"用户【{user.real_name}】修改个人密码")
    set_audit_diff({"修改前Token版本": before_version, "修改后Token版本": user.token_version})


def build_token_payload(user: UnifiedUser) -> dict:
    settings = get_settings()
    return {
        "accessToken": create_token(str(user.id), "access", user.token_version, settings.jwt_access_token_expire_minutes),
        "refreshToken": create_token(str(user.id), "refresh", user.token_version, settings.jwt_refresh_token_expire_minutes),
        "tokenType": "Bearer",
        "expiresIn": settings.jwt_access_token_expire_minutes * 60,
        "refreshExpiresIn": settings.jwt_refresh_token_expire_minutes * 60,
    }


def login(db: Session, username: str, password: str) -> dict:
    user = db.query(UnifiedUser).filter(UnifiedUser.username == username, UnifiedUser.is_deleted.is_(False)).first()
    if user is None or not verify_password(password, user.password_hash):
        raise AppError("AUTH-UNAUTHORIZED-002", "用户名或密码错误", 401)
    if user.status != "ACTIVE":
        raise AppError("AUTH-FORBIDDEN-001", "当前账号已禁用", 403)

    user.last_login_at = datetime.now(UTC).isoformat()
    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "token": build_token_payload(user),
        "user": build_login_payload(db, user),
    }


def refresh_login(db: Session, refresh_token: str) -> dict:
    settings = get_settings()
    try:
        decoded = jwt.decode(
            refresh_token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
    except JWTError as exc:
        raise AppError("AUTH-UNAUTHORIZED-001", "登录已失效，请重新登录", 401) from exc

    if decoded.get("type") != "refresh":
        raise AppError("AUTH-UNAUTHORIZED-001", "登录已失效，请重新登录", 401)

    user = db.query(UnifiedUser).filter(UnifiedUser.id == int(decoded["sub"]), UnifiedUser.is_deleted.is_(False)).first()
    if user is None or user.token_version != int(decoded.get("tokenVersion", -1)):
        raise AppError("AUTH-UNAUTHORIZED-001", "登录已失效，请重新登录", 401)
    if user.status != "ACTIVE":
        raise AppError("AUTH-FORBIDDEN-001", "当前账号已禁用", 403)

    return {
        "token": build_token_payload(user),
        "user": build_login_payload(db, user),
    }
