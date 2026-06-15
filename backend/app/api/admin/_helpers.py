from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.auth import UnifiedRolePermission, UnifiedUserRole


def user_role_map(db: Session) -> dict[int, list[int]]:
    """Return all user-role mappings keyed by user id."""
    mapping: dict[int, list[int]] = {}
    rows = db.query(UnifiedUserRole).all()
    for row in rows:
        mapping.setdefault(row.user_id, []).append(row.role_id)
    return mapping


def user_role_map_for_users(db: Session, user_ids: list[int]) -> dict[int, list[int]]:
    """Return user-role mappings for the given user ids."""
    if not user_ids:
        return {}
    mapping: dict[int, list[int]] = {}
    rows = db.query(UnifiedUserRole).filter(UnifiedUserRole.user_id.in_(user_ids)).all()
    for row in rows:
        mapping.setdefault(row.user_id, []).append(row.role_id)
    return mapping


def role_user_count_map(db: Session) -> dict[int, int]:
    """Return role-user counts keyed by role id."""
    rows = (
        db.query(UnifiedUserRole.role_id, func.count(UnifiedUserRole.user_id).label("cnt"))
        .group_by(UnifiedUserRole.role_id)
        .all()
    )
    return {row.role_id: row.cnt for row in rows}


def role_permission_map(db: Session) -> dict[int, list[int]]:
    """Return role-permission mappings keyed by role id."""
    mapping: dict[int, list[int]] = {}
    rows = db.query(UnifiedRolePermission).all()
    for row in rows:
        mapping.setdefault(row.role_id, []).append(row.permission_id)
    return mapping
