from collections.abc import Generator
from functools import partial

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_operator
from app.core.request_context import get_request_id
from app.db.session import get_db
from app.models.auth import UnifiedPermission, UnifiedRolePermission, UnifiedUser, UnifiedUserRole
from app.models.business import Student
from app.services.data_scope import resolve_operation_data_scope

bearer_scheme = HTTPBearer(auto_error=False)

CLASS_ASSIGNMENT_VIEW_PERMISSIONS = {
    "PENDING": "education:class-assignment:pending:view",
    "PENDING_CONFIRM": "education:class-assignment:pending-confirm:view",
    "ASSIGNED": "education:class-assignment:assigned:view",
}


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

    set_audit_operator(user)
    return user


def get_current_student(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(db_dependency),
) -> Student:
    """Return the current logged-in student from a student portal token."""
    if credentials is None:
        raise AppError("STUDENT-PORTAL-UNAUTHORIZED", "登录已失效，请重新登录", 401)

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
        raise AppError("STUDENT-PORTAL-UNAUTHORIZED", "登录已失效，请重新登录", 401) from exc

    if payload.get("type") != "student_access":
        raise AppError("STUDENT-PORTAL-UNAUTHORIZED", "登录已失效，请重新登录", 401)

    if int(payload.get("tokenVersion", -1)) != 0:
        raise AppError("STUDENT-PORTAL-UNAUTHORIZED", "登录已失效，请重新登录", 401)

    try:
        student_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("STUDENT-PORTAL-UNAUTHORIZED", "登录已失效，请重新登录", 401) from exc

    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if student is None or student.student_status != "ACTIVE":
        raise AppError("STUDENT-PORTAL-UNAUTHORIZED", "登录已失效，请重新登录", 401)

    return student


def _get_user_permission_codes(db: Session, user: UnifiedUser) -> set[str]:
    rows = (
        db.query(UnifiedRolePermission, UnifiedPermission)
        .join(UnifiedUserRole, UnifiedUserRole.role_id == UnifiedRolePermission.role_id)
        .join(UnifiedPermission, UnifiedRolePermission.permission_id == UnifiedPermission.id)
        .filter(UnifiedUserRole.user_id == user.id)
        .all()
    )
    return {row[1].code for row in rows}


def class_assignment_view_permission(assignment_scope: str | None) -> str:
    """Return the permission code required for one class-assignment view."""
    permission_code = CLASS_ASSIGNMENT_VIEW_PERMISSIONS.get(assignment_scope or "")
    if permission_code is None:
        raise AppError("EDU-CLASS-ASSIGNMENT-SCOPE-INVALID-001", "分班视图参数无效", 400)
    return permission_code


def require_class_assignment_view(db: Session, user: UnifiedUser, assignment_scope: str | None) -> str:
    """Require access to one class-assignment view and return its permission code."""
    permission_code = class_assignment_view_permission(assignment_scope)
    if permission_code not in _get_user_permission_codes(db, user):
        raise AppError("AUTH-FORBIDDEN-002", f"缺少权限：{permission_code}", 403)
    return permission_code


def class_assignment_accessible_scopes(db: Session, user: UnifiedUser) -> set[str]:
    """Return the class-assignment views the current user may access."""
    permission_codes = _get_user_permission_codes(db, user)
    return {scope for scope, code in CLASS_ASSIGNMENT_VIEW_PERMISSIONS.items() if code in permission_codes}


class _RequirePermission:
    def __init__(self, permission_code: str) -> None:
        self._permission_code = permission_code

    def __call__(
        self,
        current_user: UnifiedUser = Depends(get_current_user),
        db: Session = Depends(db_dependency),
    ) -> UnifiedUser:
        codes = _get_user_permission_codes(db, current_user)
        if self._permission_code not in codes:
            raise AppError("AUTH-FORBIDDEN-002", f"缺少权限：{self._permission_code}", 403)
        return current_user


def require_permission(permission_code: str) -> _RequirePermission:
    """Build a dependency that requires one permission code."""
    return _RequirePermission(permission_code)


class _RequireAnyPermission:
    """Dependency callable that accepts any one of several permission codes."""

    def __init__(self, permission_codes: tuple[str, ...]) -> None:
        self._permission_codes = permission_codes

    def __call__(
        self,
        current_user: UnifiedUser = Depends(get_current_user),
        db: Session = Depends(db_dependency),
    ) -> UnifiedUser:
        codes = _get_user_permission_codes(db, current_user)
        if not any(permission_code in codes for permission_code in self._permission_codes):
            raise AppError("AUTH-FORBIDDEN-002", f"缺少权限：{' / '.join(self._permission_codes)}", 403)
        return current_user


def require_any_permission(*permission_codes: str) -> _RequireAnyPermission:
    """Build a dependency that requires at least one permission code."""
    return _RequireAnyPermission(tuple(permission_codes))


class _RequireOperationDataScope:
    """Dependency callable that resolves one action permission's data scope."""

    def __init__(self, permission_code: str, fallback_module: str | None = None) -> None:
        self._permission_code = permission_code
        self._fallback_module = fallback_module

    def __call__(
        self,
        current_user: UnifiedUser = Depends(get_current_user),
        db: Session = Depends(db_dependency),
    ) -> dict:
        codes = _get_user_permission_codes(db, current_user)
        if self._permission_code not in codes:
            raise AppError("AUTH-FORBIDDEN-002", f"缺少权限：{self._permission_code}", 403)
        return resolve_operation_data_scope(db, current_user, self._permission_code, self._fallback_module)


def require_operation_data_scope(permission_code: str, fallback_module: str | None = None) -> _RequireOperationDataScope:
    """Build a dependency that requires an action permission and returns its data scope."""
    return _RequireOperationDataScope(permission_code, fallback_module)
