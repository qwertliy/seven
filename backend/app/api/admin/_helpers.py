from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.approval import UserFeishuBinding
from app.models.auth import (
    UnifiedCompany,
    UnifiedDepartment,
    UnifiedPost,
    UnifiedRolePermission,
    UnifiedUser,
    UnifiedUserRole,
    UnifiedUserWechatProfile,
)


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


def build_user_payloads(db: Session, users: list[UnifiedUser]) -> list[dict]:
    """Build frontend user payloads for user list and detail responses."""
    settings = get_settings()
    user_ids = [item.id for item in users]
    role_mapping = user_role_map_for_users(db, user_ids)
    departments = (
        db.query(UnifiedDepartment.id, UnifiedDepartment.company_id, UnifiedDepartment.name)
        .filter(UnifiedDepartment.is_deleted.is_(False))
        .all()
    )
    department_company_map = {item.id: item.company_id for item in departments}
    department_name_map = {item.id: item.name for item in departments}
    company_ids = sorted({company_id for company_id in department_company_map.values()})
    company_name_map: dict[int, str] = {}
    if company_ids:
        company_name_map = {
            item.id: item.name
            for item in db.query(UnifiedCompany.id, UnifiedCompany.name)
            .filter(
                UnifiedCompany.id.in_(company_ids),
                UnifiedCompany.is_deleted.is_(False),
            )
            .all()
        }
    post_name_map = {
        item.id: item.name
        for item in db.query(UnifiedPost.id, UnifiedPost.name)
        .filter(UnifiedPost.is_deleted.is_(False))
        .all()
    }
    wechat_profile_map: dict[int, UnifiedUserWechatProfile] = {}
    if user_ids:
        wechat_profile_map = {
            item.user_id: item
            for item in db.query(UnifiedUserWechatProfile)
            .filter(UnifiedUserWechatProfile.user_id.in_(user_ids))
            .all()
        }
    binding_map: dict[int, UserFeishuBinding] = {}
    if user_ids:
        binding_map = {
            item.user_id: item
            for item in db.query(UserFeishuBinding)
            .filter(
                UserFeishuBinding.user_id.in_(user_ids),
                UserFeishuBinding.tenant_key == settings.feishu_tenant_key,
                UserFeishuBinding.is_deleted.is_(False),
            )
            .all()
        }

    return [
        {
            "id": item.id,
            "username": item.username,
            "realName": item.real_name,
            "avatar": item.avatar,
            "phone": item.phone,
            "email": item.email,
            "wechat": wechat_profile_map.get(item.id).wechat if wechat_profile_map.get(item.id) else None,
            "wechatQrCodeUrl": wechat_profile_map.get(item.id).wechat_qr_code_url if wechat_profile_map.get(item.id) else None,
            "companyId": department_company_map.get(item.department_id),
            "companyName": company_name_map.get(department_company_map.get(item.department_id)),
            "departmentId": item.department_id,
            "departmentName": department_name_map.get(item.department_id),
            "postId": item.post_id,
            "postName": post_name_map.get(item.post_id),
            "status": item.status,
            "tokenVersion": item.token_version,
            "lastLoginAt": item.last_login_at,
            "roleIds": sorted(role_mapping.get(item.id, [])),
            "feishuOpenId": binding_map.get(item.id).feishu_open_id if binding_map.get(item.id) else None,
            "feishuUserId": binding_map.get(item.id).feishu_user_id if binding_map.get(item.id) else None,
            "feishuBindingStatus": binding_map.get(item.id).status if binding_map.get(item.id) else "UNBOUND",
            "feishuLastSyncedAt": binding_map.get(item.id).last_synced_at if binding_map.get(item.id) else None,
        }
        for item in users
    ]
