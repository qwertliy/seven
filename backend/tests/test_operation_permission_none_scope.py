from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.deps import require_permission
from app.core.exceptions import AppError
from app.db.base import Base
from app.models.auth import (
    OperationPermissionRule,
    UnifiedPermission,
    UnifiedRole,
    UnifiedRolePermission,
    UnifiedUser,
    UnifiedUserRole,
)
from app.services.data_scope import resolve_operation_data_scope


def _make_session():
    """Create an isolated in-memory database session for operation scope tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _seed_user_with_conflicting_operation_scopes(db):
    """Seed one user whose roles grant the same operation with conflicting scopes."""
    user = UnifiedUser(
        id=1,
        username="operator",
        password_hash="x",
        real_name="操作员",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    blocked_role = UnifiedRole(id=1, code="BLOCKED", name="禁用角色", data_scope="ALL", status="ACTIVE", is_deleted=False)
    broad_role = UnifiedRole(id=2, code="BROAD", name="放大角色", data_scope="ALL", status="ACTIVE", is_deleted=False)
    permission = UnifiedPermission(
        id=1,
        code="crm:c-deal:cancel",
        name="取消成交订单",
        type="BUTTON",
        status="ACTIVE",
        is_deleted=False,
    )
    db.add_all(
        [
            user,
            blocked_role,
            broad_role,
            permission,
            UnifiedUserRole(user_id=1, role_id=1),
            UnifiedUserRole(user_id=1, role_id=2),
            UnifiedRolePermission(role_id=1, permission_id=1),
            UnifiedRolePermission(role_id=2, permission_id=1),
            OperationPermissionRule(
                role_id=1,
                permission_id=1,
                scope_type="NONE",
                status="ACTIVE",
            ),
        ]
    )
    db.commit()
    return user


def test_explicit_none_operation_scope_overrides_broader_role_scope() -> None:
    """Explicit operation-level NONE must not be widened by another role's data scope."""
    db = _make_session()
    try:
        user = _seed_user_with_conflicting_operation_scopes(db)

        scope = resolve_operation_data_scope(db, user, "crm:c-deal:cancel", "crm:c-deal:list")

        assert scope["type"] == "NONE"
    finally:
        db.close()


def test_require_permission_rejects_explicit_none_operation_scope() -> None:
    """Plain permission checks should reject operation permissions configured as NONE."""
    db = _make_session()
    try:
        user = _seed_user_with_conflicting_operation_scopes(db)
        checker = require_permission("crm:c-deal:cancel")

        with pytest.raises(AppError) as exc_info:
            checker(current_user=user, db=db)

        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "AUTH-FORBIDDEN-003"
    finally:
        db.close()
