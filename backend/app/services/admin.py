from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import hash_password
from app.models.auth import (
    DataPermissionRule,
    UnifiedDepartment,
    UnifiedPermission,
    UnifiedPost,
    UnifiedRole,
    UnifiedRolePermission,
    UnifiedUser,
    UnifiedUserRole,
)
from app.schemas.admin_manage import (
    BatchSetDataPermissionsRequest,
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


def _replace_user_roles(db: Session, user_id: int, role_ids: list[int]) -> None:
    db.query(UnifiedUserRole).filter(UnifiedUserRole.user_id == user_id).delete()
    for role_id in sorted(set(role_ids)):
        db.add(UnifiedUserRole(user_id=user_id, role_id=role_id, created_by=1))


def replace_role_permissions(db: Session, role_id: int, permission_ids: list[int]) -> None:
    db.query(UnifiedRolePermission).filter(UnifiedRolePermission.role_id == role_id).delete()
    for permission_id in sorted(set(permission_ids)):
        db.add(UnifiedRolePermission(role_id=role_id, permission_id=permission_id, created_by=1))


def create_user(db: Session, payload: UserCreateRequest) -> UnifiedUser:
    if db.query(UnifiedUser).filter(UnifiedUser.username == payload.username).first() is not None:
        raise AppError("USER-CONFLICT-001", "用户名已存在", 409)

    user = UnifiedUser(
        username=payload.username,
        password_hash=hash_password(payload.password),
        real_name=payload.real_name,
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
    _replace_user_roles(db, user.id, payload.role_ids)
    db.commit()
    db.refresh(user)
    return user


def update_user(db: Session, user_id: int, payload: UserUpdateRequest) -> UnifiedUser:
    user = db.query(UnifiedUser).filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False)).first()
    if user is None:
        raise AppError("USER-NOT_FOUND-001", "用户不存在", 404)

    user.real_name = payload.real_name
    user.phone = payload.phone
    user.email = payload.email
    user.department_id = payload.department_id
    user.post_id = payload.post_id
    user.status = payload.status
    user.updated_by = 1
    db.add(user)
    _replace_user_roles(db, user.id, payload.role_ids)
    db.commit()
    db.refresh(user)
    return user


def delete_user(db: Session, user_id: int) -> None:
    user = db.query(UnifiedUser).filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False)).first()
    if user is None:
        raise AppError("USER-NOT_FOUND-001", "用户不存在", 404)

    user.is_deleted = True
    user.updated_by = 1
    db.add(user)
    db.commit()


def reset_user_password(db: Session, user_id: int, new_password: str) -> None:
    user = db.query(UnifiedUser).filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False)).first()
    if user is None:
        raise AppError("USER-NOT_FOUND-001", "用户不存在", 404)

    user.password_hash = hash_password(new_password)
    user.token_version += 1
    user.updated_by = 1
    db.add(user)
    db.commit()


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
    if db.query(UnifiedDepartment).filter(UnifiedDepartment.code == payload.code).first() is not None:
        raise AppError("DEPT-CONFLICT-001", "部门编码已存在", 409)

    dept = UnifiedDepartment(
        code=payload.code,
        name=payload.name,
        parent_id=payload.parent_id,
        leader=payload.leader,
        leader_user_id=payload.leader_id,
        phone=payload.phone,
        sort=payload.sort,
        status=payload.status,
        remark=payload.remark,
        created_by=1,
        updated_by=1,
    )
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return dept


def update_department(db: Session, dept_id: int, payload: DepartmentUpdateRequest) -> UnifiedDepartment:
    dept = db.query(UnifiedDepartment).filter(UnifiedDepartment.id == dept_id, UnifiedDepartment.is_deleted.is_(False)).first()
    if dept is None:
        raise AppError("DEPT-NOT_FOUND-001", "部门不存在", 404)

    dept.name = payload.name
    dept.parent_id = payload.parent_id
    dept.leader = payload.leader
    dept.leader_user_id = payload.leader_id
    dept.phone = payload.phone
    dept.sort = payload.sort
    dept.status = payload.status
    dept.remark = payload.remark
    dept.updated_by = 1
    db.add(dept)
    db.commit()
    db.refresh(dept)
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

    dept.is_deleted = True
    dept.updated_by = 1
    db.add(dept)
    db.commit()


def create_post(db: Session, payload: PostCreateRequest) -> UnifiedPost:
    post = UnifiedPost(
        code=payload.code,
        name=payload.name,
        sort=payload.sort,
        status=payload.status,
        remark=payload.remark,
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

    post.name = payload.name
    post.sort = payload.sort
    post.status = payload.status
    post.remark = payload.remark
    post.updated_by = 1
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


def delete_post(db: Session, post_id: int) -> None:
    post = db.query(UnifiedPost).filter(UnifiedPost.id == post_id, UnifiedPost.is_deleted.is_(False)).first()
    if post is None:
        raise AppError("POST-NOT_FOUND-001", "岗位不存在", 404)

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
