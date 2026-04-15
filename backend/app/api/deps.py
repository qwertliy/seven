from collections.abc import Generator

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.request_context import get_request_id
from app.db.session import get_db
from app.models.auth import UnifiedUser

bearer_scheme = HTTPBearer(auto_error=False)


def get_request_id_header(x_request_id: str | None = Header(default=None, alias="X-Request-Id")) -> str:
    return x_request_id or get_request_id()


def db_dependency() -> Generator[Session, None, None]:
    yield from get_db()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(db_dependency),
) -> UnifiedUser:
    if credentials is None:
        raise AppError("AUTH-UNAUTHORIZED-001", "登录已失效，请重新登录", 401)

    settings = get_settings()

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
    except JWTError as exc:
        raise AppError("AUTH-UNAUTHORIZED-001", "登录已失效，请重新登录", 401) from exc

    if payload.get("type") != "access":
        raise AppError("AUTH-UNAUTHORIZED-001", "登录已失效，请重新登录", 401)

    user = db.query(UnifiedUser).filter(UnifiedUser.id == int(payload["sub"]), UnifiedUser.is_deleted.is_(False)).first()
    if user is None or user.status != "ACTIVE":
        raise AppError("AUTH-UNAUTHORIZED-001", "登录已失效，请重新登录", 401)

    if user.token_version != int(payload.get("tokenVersion", -1)):
        raise AppError("AUTH-UNAUTHORIZED-001", "登录已失效，请重新登录", 401)

    return user
