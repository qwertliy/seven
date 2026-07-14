from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.core.security import hash_password
from app.models.auth import (
    DataPermissionRule,
    UnifiedCompany,
    UnifiedDepartment,
    UnifiedPermission,
    UnifiedPost,
    UnifiedRole,
    UnifiedRolePermission,
    UnifiedUser,
    UnifiedUserWechatProfile,
    UnifiedUserRole,
    OperationPermissionRule,
)
from app.models.booking import EducationSite
from app.schemas.admin_manage import (
    BatchSetDataPermissionsRequest,
    BatchSetOperationPermissionScopesRequest,
    CompanyCreateRequest,
    CompanyUpdateRequest,
    DepartmentCreateRequest,
    DepartmentUpdateRequest,
    PermissionCreateRequest,
    PermissionUpdateRequest,
    PostCreateRequest,
    PostUpdateRequest,
    RoleCreateRequest,
    RoleUpdateRequest,
    UserCreateRequest,
    UserUpdateRequest,
)


def _normalize_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _get_wechat_profile(db: Session, user_id: int) -> UnifiedUserWechatProfile | None:
    """Return one user's WeChat profile row if it exists."""
    return (
        db.query(UnifiedUserWechatProfile)
        .filter(
            UnifiedUserWechatProfile.user_id == user_id,
        )
        .first()
    )


def _upsert_wechat_profile(db: Session, user_id: int, wechat: str | None, wechat_qr_code_url: str | None) -> None:
    """Create or update one user's WeChat profile row."""
    profile = _get_wechat_profile(db, user_id)
    if profile is None:
        profile = UnifiedUserWechatProfile(
            user_id=user_id,
            wechat=_normalize_text(wechat),
            wechat_qr_code_url=_normalize_text(wechat_qr_code_url),
            created_by=1,
            updated_by=1,
        )
        db.add(profile)
        return
    profile.wechat = _normalize_text(wechat)
    profile.wechat_qr_code_url = _normalize_text(wechat_qr_code_url)
    profile.updated_by = 1
    db.add(profile)


def _generate_unique_code(db: Session, model: type, prefix: str, start_from: int | None = None) -> str:
    if start_from is not None:
        candidate = f"{prefix}_{start_from}"
        if db.query(model).filter(model.code == candidate).first() is None:
            return candidate

    next_number = 1
    while True:
        candidate = f"{prefix}_{next_number}"
        if db.query(model).filter(model.code == candidate).first() is None:
            return candidate
        next_number += 1


def _get_company_or_404(db: Session, company_id: int) -> UnifiedCompany:
    company = (
        db.query(UnifiedCompany)
        .filter(UnifiedCompany.id == company_id, UnifiedCompany.is_deleted.is_(False))
        .first()
    )
    if company is None:
        raise AppError("COMPANY-NOT_FOUND-001", "公司不存在", 404)
    return company


def _get_site_or_404(db: Session, site_id: int) -> EducationSite:
    """Return one site by ID or raise an error."""
    site = (
        db.query(EducationSite)
        .filter(EducationSite.id == site_id, EducationSite.is_deleted.is_(False))
        .first()
    )
    if site is None:
        raise AppError("SITE-NOT_FOUND-001", "站点不存在", 404)
    return site


def _department_snapshot(dept: UnifiedDepartment | None) -> dict | None:
    """Build one department audit snapshot."""
    if dept is None:
        return None
    return {
        "id": dept.id,
        "code": dept.code,
        "name": dept.name,
        "companyId": dept.company_id,
        "siteId": dept.site_id,
        "siteName": dept.site_name_snapshot,
        "parentId": dept.parent_id,
        "leader": dept.leader,
        "leaderId": dept.leader_user_id,
        "phone": dept.phone,
        "sort": dept.sort,
        "status": dept.status,
        "remark": dept.remark,
    }


def _validate_department_parent(
    db: Session,
    company_id: int,
    site_id: int,
    parent_id: int | None,
    current_dept_id: int | None = None,
) -> None:
    if parent_id is None:
        return

    parent = (
        db.query(UnifiedDepartment)
        .filter(
            UnifiedDepartment.id == parent_id,
            UnifiedDepartment.is_deleted.is_(False),
        )
        .first()
    )
    if parent is None:
        raise AppError("DEPT-PARENT-NOT_FOUND-001", "上级部门不存在", 404)

    if parent.company_id != company_id:
        raise AppError("DEPT-PARENT-COMPANY-001", "上级部门必须属于同一公司", 400)
    if parent.site_id != site_id:
        raise AppError("DEPT-PARENT-SITE-001", "上级部门必须属于同一站点", 400)

    if current_dept_id is None:
        return

    if parent.id == current_dept_id:
        raise AppError("DEPT-PARENT-SELF-001", "上级部门不能是当前部门", 400)

    cursor = parent
    visited: set[int] = {current_dept_id}
    while cursor.parent_id is not None:
        if cursor.parent_id in visited:
            raise AppError("DEPT-PARENT-CYCLE-001", "部门层级不能形成循环", 400)
        visited.add(cursor.parent_id)
        cursor = (
            db.query(UnifiedDepartment)
            .filter(
                UnifiedDepartment.id == cursor.parent_id,
                UnifiedDepartment.is_deleted.is_(False),
            )
            .first()
        )
        if cursor is None:
            break


def _replace_user_roles(db: Session, user_id: int, role_ids: list[int]) -> None:
    db.query(UnifiedUserRole).filter(UnifiedUserRole.user_id == user_id).delete()
    for role_id in sorted(set(role_ids)):
        db.add(UnifiedUserRole(user_id=user_id, role_id=role_id, created_by=1))


def replace_role_permissions(db: Session, role_id: int, permission_ids: list[int]) -> None:
    normalized_ids = sorted(set(permission_ids))
    if normalized_ids:
        existing_ids = {
            row.id
            for row in db.query(UnifiedPermission.id)
            .filter(
                UnifiedPermission.id.in_(normalized_ids),
                UnifiedPermission.is_deleted.is_(False),
            )
            .all()
        }
        invalid_ids = [permission_id for permission_id in normalized_ids if permission_id not in existing_ids]
        if invalid_ids:
            raise AppError(
                "ROLE-PERMISSION-INVALID-001",
                f"权限项不存在或已删除：{','.join(str(item) for item in invalid_ids)}",
                400,
            )
    db.query(UnifiedRolePermission).filter(UnifiedRolePermission.role_id == role_id).delete()
    for permission_id in normalized_ids:
        db.add(UnifiedRolePermission(role_id=role_id, permission_id=permission_id, created_by=1))


def create_user(db: Session, payload: UserCreateRequest) -> UnifiedUser:
    if db.query(UnifiedUser).filter(UnifiedUser.username == payload.username).first() is not None:
        raise AppError("USER-CONFLICT-001", "用户名已存在", 409)

    user = UnifiedUser(
        username=payload.username,
        password_hash=hash_password(payload.password),
        real_name=payload.real_name,
        avatar=_normalize_text(payload.avatar),
        phone=payload.phone,
        email=payload.email,
        department_id=payload.department_id,
        post_id=payload.post_id,
        status=payload.status,
        created_by=1,
        updated_by=1,
    )
    db.add(user)
    db.flush()
    _upsert_wechat_profile(db, user.id, payload.wechat, payload.wechat_qr_code_url)
    _replace_user_roles(db, user.id, payload.role_ids)
    db.commit()
    db.refresh(user)
    return user


def create_company(db: Session, payload: CompanyCreateRequest) -> UnifiedCompany:
    short_name = _normalize_text(payload.short_name)
    if short_name is None:
        raise AppError("COMPANY-SHORT-NAME-001", "公司简称不能为空", 400)
    company = UnifiedCompany(
        code=_generate_unique_code(db, UnifiedCompany, "COMPANY"),
        name=payload.name.strip(),
        short_name=short_name,
        credit_code=_normalize_text(payload.credit_code),
        legal_person=_normalize_text(payload.legal_person),
        contact_phone=_normalize_text(payload.contact_phone),
        address=_normalize_text(payload.address),
        logo_url=_normalize_text(payload.logo_url),
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=1,
        updated_by=1,
    )
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


def update_company(db: Session, company_id: int, payload: CompanyUpdateRequest) -> UnifiedCompany:
    company = _get_company_or_404(db, company_id)
    short_name = _normalize_text(payload.short_name)
    if short_name is None:
        raise AppError("COMPANY-SHORT-NAME-001", "公司简称不能为空", 400)
    company.name = payload.name.strip()
    company.short_name = short_name
    company.credit_code = _normalize_text(payload.credit_code)
    company.legal_person = _normalize_text(payload.legal_person)
    company.contact_phone = _normalize_text(payload.contact_phone)
    company.address = _normalize_text(payload.address)
    company.logo_url = _normalize_text(payload.logo_url)
    company.status = payload.status
    company.remark = _normalize_text(payload.remark)
    company.updated_by = 1
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


def delete_company(db: Session, company_id: int) -> None:
    company = _get_company_or_404(db, company_id)

    has_departments = (
        db.query(UnifiedDepartment)
        .filter(
            UnifiedDepartment.company_id == company_id,
            UnifiedDepartment.is_deleted.is_(False),
        )
        .first()
        is not None
    )
    if has_departments:
        raise AppError("COMPANY-HAS_DEPARTMENTS-001", "请先删除该公司下的部门", 400)

    company.is_deleted = True
    company.updated_by = 1
    db.add(company)
    db.commit()


def update_user(db: Session, user_id: int, payload: UserUpdateRequest) -> UnifiedUser:
    user = db.query(UnifiedUser).filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False)).first()
    if user is None:
        raise AppError("USER-NOT_FOUND-001", "用户不存在", 404)

    user.real_name = payload.real_name
    user.avatar = _normalize_text(payload.avatar)
    user.phone = payload.phone
    user.email = payload.email
    user.department_id = payload.department_id
    user.post_id = payload.post_id
    user.status = payload.status
    user.updated_by = 1
    db.add(user)
    _upsert_wechat_profile(db, user.id, payload.wechat, payload.wechat_qr_code_url)
    _replace_user_roles(db, user.id, payload.role_ids)
    db.commit()
    db.refresh(user)
    set_audit_target("auth_user", user.id, user.real_name)
    set_audit_content(f"编辑用户【{user.real_name}】微信信息")
    set_audit_diff({"after": {"wechat": payload.wechat, "wechatQrCodeUrl": payload.wechat_qr_code_url}})
    return user


def delete_user(db: Session, user_id: int) -> None:
    user = db.query(UnifiedUser).filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False)).first()
    if user is None:
        raise AppError("USER-NOT_FOUND-001", "用户不存在", 404)

    user.is_deleted = True
    user.updated_by = 1
    db.add(user)
    db.commit()
    set_audit_target("auth_user", user.id, user.real_name)
    set_audit_content(f"删除用户【{user.real_name}】")
    set_audit_diff({"after": {"isDeleted": True}})


def reset_user_password(db: Session, user_id: int, new_password: str) -> None:
    user = db.query(UnifiedUser).filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False)).first()
    if user is None:
        raise AppError("USER-NOT_FOUND-001", "用户不存在", 404)

    user.password_hash = hash_password(new_password)
    user.token_version += 1
    user.updated_by = 1
    db.add(user)
    db.commit()
    set_audit_target("auth_user", user.id, user.real_name)
    set_audit_content(f"重置用户【{user.real_name}】密码")
    set_audit_diff({"after": {"tokenVersion": user.token_version}})


def create_role(db: Session, payload: RoleCreateRequest) -> UnifiedRole:
    if db.query(UnifiedRole).filter(UnifiedRole.code == payload.code).first() is not None:
        raise AppError("ROLE-CONFLICT-001", "角色编码已存在", 409)

    role = UnifiedRole(
        code=payload.code,
        name=payload.name,
        data_scope=payload.data_scope,
        status=payload.status,
        is_system=payload.is_system,
        remark=payload.remark,
        created_by=1,
        updated_by=1,
    )
    db.add(role)
    db.flush()
    replace_role_permissions(db, role.id, payload.permission_ids)
    db.commit()
    db.refresh(role)
    return role


def update_role(db: Session, role_id: int, payload: RoleUpdateRequest) -> UnifiedRole:
    role = db.query(UnifiedRole).filter(UnifiedRole.id == role_id, UnifiedRole.is_deleted.is_(False)).first()
    if role is None:
        raise AppError("ROLE-NOT_FOUND-001", "角色不存在", 404)

    role.name = payload.name
    role.data_scope = payload.data_scope
    role.status = payload.status
    role.remark = payload.remark
    role.updated_by = 1
    db.add(role)
    replace_role_permissions(db, role.id, payload.permission_ids)
    db.commit()
    db.refresh(role)
    return role


def delete_role(db: Session, role_id: int) -> None:
    role = db.query(UnifiedRole).filter(UnifiedRole.id == role_id, UnifiedRole.is_deleted.is_(False)).first()
    if role is None:
        raise AppError("ROLE-NOT_FOUND-001", "角色不存在", 404)

    role.is_deleted = True
    role.updated_by = 1
    db.add(role)
    db.commit()


def _get_role_or_error(db: Session, role_id: int) -> UnifiedRole:
    """Return one active role or raise a business error."""
    role = db.query(UnifiedRole).filter(UnifiedRole.id == role_id, UnifiedRole.is_deleted.is_(False)).first()
    if role is None:
        raise AppError("ROLE-NOT_FOUND-001", "角色不存在", 404)
    return role


def collect_department_child_ids(db: Session, department_ids: list[int]) -> list[int]:
    """Return department ids including all descendants of the given departments."""
    normalized_ids = [item for item in dict.fromkeys(department_ids) if item > 0]
    if not normalized_ids:
        return []
    departments = (
        db.query(UnifiedDepartment.id, UnifiedDepartment.parent_id)
        .filter(UnifiedDepartment.is_deleted.is_(False))
        .all()
    )
    children_by_parent: dict[int, list[int]] = {}
    existing_ids: set[int] = set()
    for department in departments:
        existing_ids.add(department.id)
        if department.parent_id is not None:
            children_by_parent.setdefault(department.parent_id, []).append(department.id)
    result: set[int] = set()
    stack = [item for item in normalized_ids if item in existing_ids]
    while stack:
        dept_id = stack.pop()
        if dept_id in result:
            continue
        result.add(dept_id)
        stack.extend(children_by_parent.get(dept_id, []))
    return sorted(result)


def pull_role_users(
    db: Session,
    role_id: int,
    user_ids: list[int],
    department_ids: list[int],
    include_children: bool,
    operator_id: int | None = None,
) -> dict:
    """Attach selected or department-scoped users to one role idempotently."""
    role = _get_role_or_error(db, role_id)
    normalized_user_ids = {item for item in user_ids if item > 0}
    normalized_department_ids = [item for item in dict.fromkeys(department_ids) if item > 0]
    effective_department_ids = (
        collect_department_child_ids(db, normalized_department_ids)
        if include_children
        else normalized_department_ids
    )

    if effective_department_ids:
        department_user_ids = {
            row.id
            for row in db.query(UnifiedUser.id)
            .filter(
                UnifiedUser.department_id.in_(effective_department_ids),
                UnifiedUser.is_deleted.is_(False),
            )
            .all()
        }
        normalized_user_ids.update(department_user_ids)

    if not normalized_user_ids:
        raise AppError("ROLE-PULL-USERS-EMPTY-001", "请选择需要拉取的用户", 400)

    valid_user_rows = (
        db.query(UnifiedUser.id, UnifiedUser.real_name)
        .filter(
            UnifiedUser.id.in_(sorted(normalized_user_ids)),
            UnifiedUser.is_deleted.is_(False),
        )
        .all()
    )
    valid_user_ids = {row.id for row in valid_user_rows}
    if not valid_user_ids:
        raise AppError("ROLE-PULL-USERS-EMPTY-002", "可拉取用户不存在或已删除", 400)

    existing_user_ids = {
        row.user_id
        for row in db.query(UnifiedUserRole.user_id)
        .filter(
            UnifiedUserRole.role_id == role_id,
            UnifiedUserRole.user_id.in_(valid_user_ids),
        )
        .all()
    }
    target_user_ids = sorted(valid_user_ids - existing_user_ids)
    for user_id in target_user_ids:
        db.add(UnifiedUserRole(user_id=user_id, role_id=role_id, created_by=operator_id or 1))
    db.commit()

    user_name_map = {row.id: row.real_name for row in valid_user_rows}
    sample_names = [user_name_map.get(user_id, str(user_id)) for user_id in target_user_ids[:10]]
    set_audit_target("unified_role", role.id, role.name)
    set_audit_content(f"为角色【{role.name}】拉取用户 {len(target_user_ids)} 人")
    set_audit_diff(
        {
            "roleId": role.id,
            "roleName": role.name,
            "requestedUserIds": sorted(normalized_user_ids),
            "departmentIds": normalized_department_ids,
            "effectiveDepartmentIds": effective_department_ids,
            "includeChildren": include_children,
            "addedUserIds": target_user_ids,
            "addedUserNames": sample_names,
            "skippedExistingCount": len(existing_user_ids),
        }
    )
    return {
        "roleId": role.id,
        "addedCount": len(target_user_ids),
        "skippedExistingCount": len(existing_user_ids),
        "userIds": target_user_ids,
    }


def create_permission(db: Session, payload: PermissionCreateRequest) -> UnifiedPermission:
    if db.query(UnifiedPermission).filter(UnifiedPermission.code == payload.code).first() is not None:
        raise AppError("PERM-CONFLICT-001", "权限编码已存在", 409)

    permission = UnifiedPermission(
        parent_id=payload.parent_id,
        type=payload.type,
        code=payload.code,
        name=payload.name,
        path=payload.path,
        component=payload.component,
        icon=payload.icon,
        method=payload.method,
        route_name=payload.route_name,
        sort=payload.sort,
        status=payload.status,
        remark=payload.remark,
        created_by=1,
        updated_by=1,
    )
    db.add(permission)
    db.commit()
    db.refresh(permission)
    return permission


def update_permission(db: Session, permission_id: int, payload: PermissionUpdateRequest) -> UnifiedPermission:
    permission = db.query(UnifiedPermission).filter(
        UnifiedPermission.id == permission_id,
        UnifiedPermission.is_deleted.is_(False),
    ).first()
    if permission is None:
        raise AppError("PERM-NOT_FOUND-001", "权限不存在", 404)

    permission.parent_id = payload.parent_id
    permission.type = payload.type
    permission.name = payload.name
    permission.path = payload.path
    permission.component = payload.component
    permission.icon = payload.icon
    permission.method = payload.method
    permission.route_name = payload.route_name
    permission.sort = payload.sort
    permission.status = payload.status
    permission.remark = payload.remark
    permission.updated_by = 1
    db.add(permission)
    db.commit()
    db.refresh(permission)
    return permission


def delete_permission(db: Session, permission_id: int) -> None:
    permission = db.query(UnifiedPermission).filter(
        UnifiedPermission.id == permission_id,
        UnifiedPermission.is_deleted.is_(False),
    ).first()
    if permission is None:
        raise AppError("PERM-NOT_FOUND-001", "权限不存在", 404)

    permission.is_deleted = True
    permission.updated_by = 1
    db.add(permission)
    db.commit()


def create_department(db: Session, payload: DepartmentCreateRequest) -> UnifiedDepartment:
    _get_company_or_404(db, payload.company_id)
    site = _get_site_or_404(db, payload.site_id)
    if site.company_id != payload.company_id:
        raise AppError("DEPT-SITE-COMPANY-001", "部门所属站点必须属于当前公司", 400)
    _validate_department_parent(db, payload.company_id, payload.site_id, payload.parent_id)

    dept = UnifiedDepartment(
        company_id=payload.company_id,
        site_id=site.id,
        site_name_snapshot=site.site_name,
        code=_generate_unique_code(db, UnifiedDepartment, "DEPT"),
        name=payload.name.strip(),
        parent_id=payload.parent_id,
        leader=_normalize_text(payload.leader),
        leader_user_id=payload.leader_id,
        phone=_normalize_text(payload.phone),
        sort=payload.sort,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=1,
        updated_by=1,
    )
    db.add(dept)
    db.commit()
    db.refresh(dept)
    set_audit_target("unified_department", dept.id, dept.name)
    set_audit_content(f"新增部门【{dept.name}】，所属站点【{dept.site_name_snapshot or '-'}】")
    set_audit_diff({"before": None, "after": _department_snapshot(dept)})
    return dept


def update_department(db: Session, dept_id: int, payload: DepartmentUpdateRequest) -> UnifiedDepartment:
    dept = db.query(UnifiedDepartment).filter(UnifiedDepartment.id == dept_id, UnifiedDepartment.is_deleted.is_(False)).first()
    if dept is None:
        raise AppError("DEPT-NOT_FOUND-001", "部门不存在", 404)

    before = _department_snapshot(dept)
    _get_company_or_404(db, payload.company_id)
    site = _get_site_or_404(db, payload.site_id)
    if site.company_id != payload.company_id:
        raise AppError("DEPT-SITE-COMPANY-001", "部门所属站点必须属于当前公司", 400)
    _validate_department_parent(db, payload.company_id, payload.site_id, payload.parent_id, current_dept_id=dept_id)

    dept.company_id = payload.company_id
    dept.site_id = site.id
    dept.site_name_snapshot = site.site_name
    dept.name = payload.name.strip()
    dept.parent_id = payload.parent_id
    dept.leader = _normalize_text(payload.leader)
    dept.leader_user_id = payload.leader_id
    dept.phone = _normalize_text(payload.phone)
    dept.sort = payload.sort
    dept.status = payload.status
    dept.remark = _normalize_text(payload.remark)
    dept.updated_by = 1
    db.add(dept)
    db.commit()
    db.refresh(dept)
    set_audit_target("unified_department", dept.id, dept.name)
    set_audit_content(f"修改部门【{dept.name}】，所属站点【{dept.site_name_snapshot or '-'}】")
    set_audit_diff({"before": before, "after": _department_snapshot(dept)})
    return dept


def delete_department(db: Session, dept_id: int) -> None:
    dept = db.query(UnifiedDepartment).filter(UnifiedDepartment.id == dept_id, UnifiedDepartment.is_deleted.is_(False)).first()
    if dept is None:
        raise AppError("DEPT-NOT_FOUND-001", "部门不存在", 404)

    has_children = db.query(UnifiedDepartment).filter(
        UnifiedDepartment.parent_id == dept_id,
        UnifiedDepartment.is_deleted.is_(False),
    ).first() is not None
    if has_children:
        raise AppError("DEPT-HAS_CHILDREN-001", "请先删除该部门下的子部门", 400)

    has_users = (
        db.query(UnifiedUser)
        .filter(
            UnifiedUser.department_id == dept_id,
            UnifiedUser.is_deleted.is_(False),
        )
        .first()
        is not None
    )
    if has_users:
        raise AppError("DEPT-HAS_USERS-001", "请先移除该部门下的用户", 400)

    before = _department_snapshot(dept)
    dept.is_deleted = True
    dept.updated_by = 1
    db.add(dept)
    db.commit()
    set_audit_target("unified_department", dept.id, dept.name)
    set_audit_content(f"删除部门【{dept.name}】")
    set_audit_diff({"before": before, "after": _department_snapshot(dept)})


def create_post(db: Session, payload: PostCreateRequest) -> UnifiedPost:
    code = payload.code
    if code is None:
        code = _generate_unique_code(db, UnifiedPost, "POST")
    elif db.query(UnifiedPost).filter(UnifiedPost.code == code).first() is not None:
        raise AppError("POST-CONFLICT-001", "岗位编码已存在", 409)

    post = UnifiedPost(
        code=code,
        name=payload.name.strip(),
        sort=payload.sort,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=1,
        updated_by=1,
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


def update_post(db: Session, post_id: int, payload: PostUpdateRequest) -> UnifiedPost:
    post = db.query(UnifiedPost).filter(UnifiedPost.id == post_id, UnifiedPost.is_deleted.is_(False)).first()
    if post is None:
        raise AppError("POST-NOT_FOUND-001", "岗位不存在", 404)

    post.name = payload.name.strip()
    post.sort = payload.sort
    post.status = payload.status
    post.remark = _normalize_text(payload.remark)
    post.updated_by = 1
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


def delete_post(db: Session, post_id: int) -> None:
    post = db.query(UnifiedPost).filter(UnifiedPost.id == post_id, UnifiedPost.is_deleted.is_(False)).first()
    if post is None:
        raise AppError("POST-NOT_FOUND-001", "岗位不存在", 404)

    has_users = (
        db.query(UnifiedUser)
        .filter(
            UnifiedUser.post_id == post_id,
            UnifiedUser.is_deleted.is_(False),
        )
        .first()
        is not None
    )
    if has_users:
        raise AppError("POST-HAS_USERS-001", "请先移除该岗位下的用户", 400)

    post.is_deleted = True
    post.updated_by = 1
    db.add(post)
    db.commit()


def get_role_data_permissions(db: Session, role_id: int) -> list[DataPermissionRule]:
    return db.query(DataPermissionRule).filter(DataPermissionRule.role_id == role_id).all()


def set_role_data_permissions(db: Session, role_id: int, payload: BatchSetDataPermissionsRequest) -> list[DataPermissionRule]:
    db.query(DataPermissionRule).filter(DataPermissionRule.role_id == role_id).delete()
    rules = []
    for rule in payload.rules:
        obj = DataPermissionRule(
            role_id=role_id,
            module=rule.module,
            scope_type=rule.scope_type,
            scope_value=rule.scope_value,
            status="ACTIVE",
            created_by=1,
            updated_by=1,
        )
        db.add(obj)
        rules.append(obj)
    db.commit()
    for rule in rules:
        db.refresh(rule)
    return rules


def get_role_operation_permission_scopes(db: Session, role_id: int) -> list[OperationPermissionRule]:
    """Return operation permission scope rules for one role."""
    return db.query(OperationPermissionRule).filter(OperationPermissionRule.role_id == role_id).all()


def _active_operation_permission_ids(db: Session, permission_ids: list[int]) -> set[int]:
    """Return active action or legacy button permission ids from the given ids."""
    if not permission_ids:
        return set()
    return {
        row.id
        for row in db.query(UnifiedPermission.id)
        .filter(
            UnifiedPermission.id.in_(permission_ids),
            UnifiedPermission.is_deleted.is_(False),
            UnifiedPermission.type.in_(("BUTTON", "ACTION")),
        )
        .all()
    }


OPERATION_SCOPE_USER_FIELD_OPTIONS = {
    "order.created_by",
    "order.owner_id",
    "order.teacher_id",
    "order.recruiter_id",
    "order.source_owner_id",
    "student.created_by",
    "student.owner_id",
    "student.recruiter_id",
    "student.source_owner_id",
    "student.teacher_id",
    "student.class_teacher_id",
    "student.head_teacher_id",
}


def set_role_operation_permission_scopes(
    db: Session,
    role_id: int,
    payload: BatchSetOperationPermissionScopesRequest,
) -> list[OperationPermissionRule]:
    """Replace all operation permission scope rules for one role."""
    db.query(OperationPermissionRule).filter(OperationPermissionRule.role_id == role_id).delete()
    rules: list[OperationPermissionRule] = []
    permission_ids = [rule.permission_id for rule in payload.rules]
    existing_ids = _active_operation_permission_ids(db, permission_ids)
    if permission_ids:
        missing_ids = [permission_id for permission_id in dict.fromkeys(permission_ids) if permission_id not in existing_ids]
        if missing_ids:
            raise AppError(
                "ROLE-OPERATION-SCOPE-INVALID-001",
                f"操作权限不存在或不是操作权限：{','.join(str(item) for item in missing_ids)}",
                400,
            )
    for rule in payload.rules:
        related_user_fields = [
            field
            for field in dict.fromkeys(rule.related_user_fields or [])
            if field in OPERATION_SCOPE_USER_FIELD_OPTIONS
        ]
        invalid_fields = [field for field in (rule.related_user_fields or []) if field not in OPERATION_SCOPE_USER_FIELD_OPTIONS]
        if invalid_fields:
            raise AppError(
                "ROLE-OPERATION-SCOPE-INVALID-002",
                f"相关用户字段不支持：{','.join(invalid_fields)}",
                400,
            )
        default_user_field = rule.default_user_field if rule.default_user_field in OPERATION_SCOPE_USER_FIELD_OPTIONS else None
        if rule.default_user_field and default_user_field is None:
            raise AppError("ROLE-OPERATION-SCOPE-INVALID-003", "默认用户字段不支持", 400)
        if default_user_field and default_user_field not in related_user_fields:
            related_user_fields.insert(0, default_user_field)
        obj = OperationPermissionRule(
            role_id=role_id,
            permission_id=rule.permission_id,
            scope_type=rule.scope_type,
            scope_value=rule.scope_value,
            related_user_fields=related_user_fields,
            default_user_field=default_user_field,
            status="ACTIVE",
            created_by=1,
            updated_by=1,
        )
        db.add(obj)
        rules.append(obj)
    db.commit()
    for rule in rules:
        db.refresh(rule)
    return rules
