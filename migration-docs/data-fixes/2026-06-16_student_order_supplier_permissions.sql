-- 订单管理供应商分配/供应商支出申请权限补齐
-- 执行范围：
-- 1. 新增订单管理按钮权限
-- 2. 给超级管理员补齐权限
-- 3. 将已有 crm:c-deal:supplier-expense-apply 角色授权复制到 education:student-order:supplier-expense-apply
-- 4. 软删除旧成交列表供应商支出申请权限，避免权限中心继续展示旧入口语义

DO $$
DECLARE
    student_order_menu_id INTEGER;
    super_admin_role_id INTEGER;
    supplier_assign_id INTEGER;
    supplier_expense_apply_id INTEGER;
    old_supplier_expense_apply_id INTEGER;
BEGIN
    SELECT id INTO student_order_menu_id
    FROM unified_permissions
    WHERE code = 'education:student-order:menu' AND is_deleted = FALSE
    LIMIT 1;

    IF student_order_menu_id IS NULL THEN
        RAISE EXCEPTION '缺少订单管理菜单权限 education:student-order:menu';
    END IF;

    INSERT INTO unified_permissions (
        code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by
    )
    VALUES (
        'education:student-order:supplier-assign', '分配供应商', 'BUTTON', NULL, NULL,
        student_order_menu_id, 3, 'ACTIVE', FALSE, 1, 1
    )
    ON CONFLICT (code) DO UPDATE
    SET name = EXCLUDED.name,
        type = EXCLUDED.type,
        path = EXCLUDED.path,
        route_name = EXCLUDED.route_name,
        parent_id = EXCLUDED.parent_id,
        sort = EXCLUDED.sort,
        status = 'ACTIVE',
        is_deleted = FALSE,
        updated_by = 1;

    INSERT INTO unified_permissions (
        code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by
    )
    VALUES (
        'education:student-order:supplier-expense-apply', '申请供应商支出', 'BUTTON', NULL, NULL,
        student_order_menu_id, 4, 'ACTIVE', FALSE, 1, 1
    )
    ON CONFLICT (code) DO UPDATE
    SET name = EXCLUDED.name,
        type = EXCLUDED.type,
        path = EXCLUDED.path,
        route_name = EXCLUDED.route_name,
        parent_id = EXCLUDED.parent_id,
        sort = EXCLUDED.sort,
        status = 'ACTIVE',
        is_deleted = FALSE,
        updated_by = 1;

    SELECT id INTO supplier_assign_id
    FROM unified_permissions
    WHERE code = 'education:student-order:supplier-assign'
    LIMIT 1;

    SELECT id INTO supplier_expense_apply_id
    FROM unified_permissions
    WHERE code = 'education:student-order:supplier-expense-apply'
    LIMIT 1;

    SELECT id INTO old_supplier_expense_apply_id
    FROM unified_permissions
    WHERE code = 'crm:c-deal:supplier-expense-apply'
    LIMIT 1;

    SELECT id INTO super_admin_role_id
    FROM unified_roles
    WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE
    LIMIT 1;

    IF super_admin_role_id IS NOT NULL THEN
        INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
        VALUES
            (super_admin_role_id, supplier_assign_id, 1),
            (super_admin_role_id, supplier_expense_apply_id, 1)
        ON CONFLICT (role_id, permission_id) DO NOTHING;
    END IF;

    IF old_supplier_expense_apply_id IS NOT NULL THEN
        INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
        SELECT role_id, supplier_expense_apply_id, created_by
        FROM unified_role_permissions
        WHERE permission_id = old_supplier_expense_apply_id
        ON CONFLICT (role_id, permission_id) DO NOTHING;

        UPDATE unified_permissions
        SET status = 'DISABLED',
            is_deleted = TRUE,
            updated_by = 1
        WHERE id = old_supplier_expense_apply_id;
    END IF;
END $$;
