-- 将未分配部门的在职用户统一补到市场部，并设置岗位/角色为招生老师
-- 执行前确认：
--   市场部 department_id = 6
--   招生老师岗位 post_id = 7
--   招生老师角色 role_id = 7
--
-- 影响范围：
--   unified_users 中 is_deleted = false 且 department_id is null 的用户
--
-- 校验：
--   1. 修复后无未分配部门的在职用户
--   2. 目标用户的 department_id / post_id / role_id 已按要求更新

BEGIN;

CREATE TEMP TABLE tmp_target_users ON COMMIT DROP AS
    SELECT id
    FROM unified_users
    WHERE is_deleted = FALSE
      AND department_id IS NULL;

UPDATE unified_users
SET department_id = 6,
    post_id = 7,
    updated_by = 1
WHERE id IN (SELECT id FROM tmp_target_users);

DELETE FROM unified_user_roles
WHERE user_id IN (SELECT id FROM tmp_target_users)
AND role_id <> 7;

INSERT INTO unified_user_roles (user_id, role_id, created_by)
SELECT u.id, 7, 1
FROM tmp_target_users t
JOIN unified_users u ON u.id = t.id
ON CONFLICT (user_id, role_id) DO NOTHING;

COMMIT;

-- 校验一：未分配部门的在职用户数量
SELECT COUNT(*) AS no_department_active_users_after
FROM unified_users
WHERE is_deleted = FALSE
  AND department_id IS NULL;

-- 校验二：目标用户当前归属
SELECT
    u.id,
    u.username,
    u.real_name,
    u.department_id,
    d.name AS department_name,
    u.post_id,
    p.name AS post_name,
    array_agg(ur.role_id ORDER BY ur.role_id) AS role_ids
FROM unified_users u
LEFT JOIN unified_departments d ON d.id = u.department_id
LEFT JOIN unified_posts p ON p.id = u.post_id
LEFT JOIN unified_user_roles ur ON ur.user_id = u.id
WHERE u.id IN (SELECT id FROM tmp_target_users)
GROUP BY u.id, u.username, u.real_name, u.department_id, d.name, u.post_id, p.name
ORDER BY u.id;
