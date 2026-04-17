from datetime import UTC, datetime

from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import create_token, verify_password
from app.models.auth import UnifiedPermission, UnifiedRole, UnifiedRolePermission, UnifiedUser, UnifiedUserRole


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
    if role_ids:
        role_codes = [item.code for item in db.query(UnifiedRole).filter(UnifiedRole.id.in_(role_ids)).all()]

    return {
        "id": user.id,
        "username": user.username,
        "realName": user.real_name,
        "avatar": user.avatar,
        "status": user.status,
        "roleCodes": sorted(role_codes),
        "permissionCodes": permission_codes,
    }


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
