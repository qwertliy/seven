from sqlalchemy.orm import Session

from app.models.auth import (
    DataPermissionRule,
    OperationPermissionRule,
    UnifiedDepartment,
    UnifiedPermission,
    UnifiedRole,
    UnifiedUser,
    UnifiedUserRole,
)


DATA_SCOPE_MODULE_ALIASES = {
    "crm:c-lead:list": ("crm:c-lead:list", "crm:c-lead"),
    "crm:c-customer:list": ("crm:c-customer:list", "crm:c-customer"),
    "crm:c-deal:list": ("crm:c-deal:list", "crm:c-deal", "crm:deal"),
    "crm:c-contract:list": ("crm:c-contract:list", "crm:c-deal:list"),
    "crm:c-payment:list": ("crm:c-payment:list", "crm:c-deal:list"),
    "crm:ai-customer-lead:list": (
        "crm:ai-customer-lead:list",
        "crm:ai-customer-lead:view",
        "crm:ai-customer-lead:menu",
    ),
    "crm:ai-customer-lead:view": (
        "crm:ai-customer-lead:view",
        "crm:ai-customer-lead:list",
        "crm:ai-customer-lead:menu",
    ),
    "crm:ai-customer-lead:menu": (
        "crm:ai-customer-lead:menu",
        "crm:ai-customer-lead:view",
        "crm:ai-customer-lead:list",
    ),
    "education:lifecycle:menu": ("education:lifecycle:menu", "education:lifecycle:view"),
    "education:lifecycle:view": ("education:lifecycle:view", "education:lifecycle:menu"),
    "education:lifecycle:fire-operator:menu": (
        "education:lifecycle:fire-operator:menu",
        "education:lifecycle:fire-operator:view",
    ),
    "education:lifecycle:fire-operator:view": (
        "education:lifecycle:fire-operator:view",
        "education:lifecycle:fire-operator:menu",
    ),
}


def _module_candidates(module: str) -> tuple[str, ...]:
    """Return the exact module code followed by known legacy data-scope codes."""
    candidates = list(DATA_SCOPE_MODULE_ALIASES.get(module, (module,)))
    if module.endswith(":menu"):
        candidates.append(module.replace(":menu", ":view"))
    elif module.endswith(":view"):
        candidates.append(module.replace(":view", ":menu"))
    return tuple(dict.fromkeys(candidates))


def _scope_payload(
    scope_type: str,
    scope_value: str | None,
    user: UnifiedUser,
    db: Session,
    related_user_fields: list[str] | None = None,
    default_user_field: str | None = None,
) -> dict:
    """Convert one saved scope row into the runtime scope payload."""
    def with_relation_fields(payload: dict) -> dict:
        if related_user_fields:
            payload["relatedUserFields"] = related_user_fields
        if default_user_field:
            payload["defaultUserField"] = default_user_field
        return payload

    if scope_type == "ALL":
        return with_relation_fields({"type": "ALL"})

    if scope_type == "DEPT_AND_CHILD":
        dept_ids = get_dept_and_children(db, user.department_id) if user.department_id else []
        return with_relation_fields({"type": "DEPT_AND_CHILD", "deptIds": dept_ids})

    if scope_type == "DEPT":
        return with_relation_fields({"type": "DEPT", "deptIds": [user.department_id] if user.department_id else []})

    if scope_type == "CUSTOM":
        dept_ids = [int(x) for x in scope_value.split(",") if x.strip().isdigit()] if scope_value else []
        return with_relation_fields({"type": "CUSTOM", "deptIds": dept_ids})

    if scope_type == "NONE":
        return with_relation_fields({"type": "NONE"})

    return with_relation_fields({"type": "SELF", "userId": user.id})


def get_dept_and_children(db: Session, dept_id: int) -> list[int]:
    """Return one department id and all descendant department ids."""
    all_dept_ids = [dept_id]
    queue = [dept_id]
    while queue:
        parent_ids = queue[:]
        queue = []
        children = (
            db.query(UnifiedDepartment.id)
            .filter(
                UnifiedDepartment.parent_id.in_(parent_ids),
                UnifiedDepartment.is_deleted.is_(False),
            )
            .all()
        )
        for (child_id,) in children:
            all_dept_ids.append(child_id)
            queue.append(child_id)
    return all_dept_ids


def resolve_data_scope(db: Session, user: UnifiedUser, module: str) -> dict:
    """Resolve the effective data permission scope for one user and module."""
    role_ids = [row.role_id for row in db.query(UnifiedUserRole).filter(UnifiedUserRole.user_id == user.id).all()]
    roles = db.query(UnifiedRole).filter(UnifiedRole.id.in_(role_ids), UnifiedRole.is_deleted.is_(False)).all() if role_ids else []
    module_candidates = _module_candidates(module)

    SCOPE_RANK = {"ALL": 0, "DEPT_AND_CHILD": 1, "DEPT": 2, "CUSTOM": 3, "SELF": 4, "NONE": 5}

    best_scope_type = "SELF"
    best_scope_value: str | None = None

    for role in roles:
        module_rule = (
            db.query(DataPermissionRule)
            .filter(
                DataPermissionRule.role_id == role.id,
                DataPermissionRule.module.in_(module_candidates),
            )
            .order_by((DataPermissionRule.module == module).desc())
            .first()
        )
        effective_scope = module_rule.scope_type if module_rule else role.data_scope
        effective_value = module_rule.scope_value if module_rule else None

        if SCOPE_RANK.get(effective_scope, 99) < SCOPE_RANK.get(best_scope_type, 99):
            best_scope_type = effective_scope
            best_scope_value = effective_value

    return _scope_payload(best_scope_type, best_scope_value, user, db)


def resolve_operation_data_scope(db: Session, user: UnifiedUser, permission_code: str, fallback_module: str | None = None) -> dict:
    """Resolve operation-level data scope for one user and action permission."""
    role_ids = [
        row.role_id
        for row in db.query(UnifiedUserRole)
        .filter(UnifiedUserRole.user_id == user.id)
        .all()
    ]
    if not role_ids:
        return resolve_data_scope(db, user, fallback_module or permission_code)

    permission = (
        db.query(UnifiedPermission)
        .filter(
            UnifiedPermission.code == permission_code,
            UnifiedPermission.is_deleted.is_(False),
        )
        .first()
    )
    if permission is None:
        return resolve_data_scope(db, user, fallback_module or permission_code)

    SCOPE_RANK = {"ALL": 0, "DEPT_AND_CHILD": 1, "DEPT": 2, "CUSTOM": 3, "SELF": 4, "NONE": 5}
    best_scope_type: str | None = None
    best_scope_value: str | None = None
    best_related_user_fields: list[str] | None = None
    best_default_user_field: str | None = None

    rows = (
        db.query(OperationPermissionRule)
        .filter(
            OperationPermissionRule.role_id.in_(role_ids),
            OperationPermissionRule.permission_id == permission.id,
            OperationPermissionRule.status == "ACTIVE",
        )
        .all()
    )
    for row in rows:
        if best_scope_type is None or SCOPE_RANK.get(row.scope_type, 99) < SCOPE_RANK.get(best_scope_type, 99):
            best_scope_type = row.scope_type
            best_scope_value = row.scope_value
            best_related_user_fields = row.related_user_fields
            best_default_user_field = row.default_user_field

    if best_scope_type is None:
        return resolve_data_scope(db, user, fallback_module or permission_code)

    return _scope_payload(
        best_scope_type,
        best_scope_value,
        user,
        db,
        related_user_fields=best_related_user_fields,
        default_user_field=best_default_user_field,
    )
