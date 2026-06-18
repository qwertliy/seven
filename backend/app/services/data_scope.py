from sqlalchemy.orm import Session

from app.models.auth import DataPermissionRule, UnifiedDepartment, UnifiedRole, UnifiedUser, UnifiedUserRole


DATA_SCOPE_MODULE_ALIASES = {
    "crm:c-lead:list": ("crm:c-lead:list", "crm:c-lead"),
    "crm:c-customer:list": ("crm:c-customer:list", "crm:c-customer"),
    "crm:c-deal:list": ("crm:c-deal:list", "crm:c-deal", "crm:deal"),
    "crm:c-contract:list": ("crm:c-contract:list", "crm:c-deal:list"),
    "crm:c-payment:list": ("crm:c-payment:list", "crm:c-deal:list"),
}


def _module_candidates(module: str) -> tuple[str, ...]:
    """Return the exact module code followed by known legacy data-scope codes."""
    return DATA_SCOPE_MODULE_ALIASES.get(module, (module,))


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

    if best_scope_type == "ALL":
        return {"type": "ALL"}

    if best_scope_type == "DEPT_AND_CHILD":
        dept_ids = get_dept_and_children(db, user.department_id) if user.department_id else []
        return {"type": "DEPT_AND_CHILD", "deptIds": dept_ids}

    if best_scope_type == "DEPT":
        return {"type": "DEPT", "deptIds": [user.department_id] if user.department_id else []}

    if best_scope_type == "CUSTOM":
        dept_ids = [int(x) for x in best_scope_value.split(",") if x.strip().isdigit()] if best_scope_value else []
        return {"type": "CUSTOM", "deptIds": dept_ids}

    if best_scope_type == "NONE":
        return {"type": "NONE"}

    return {"type": "SELF", "userId": user.id}
