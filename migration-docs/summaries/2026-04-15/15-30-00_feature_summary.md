# 企业级权限管理系统完善

## 功能点

1. **PermissionPage 动态化**：原页面完全写死静态数据，本次重构为从 API 动态加载角色与权限数据，按角色展示权限卡片，权限按模块分组展示，与原型图 `permission.html` 保持一致。

2. **权限分组逻辑**：根据 `UnifiedPermission` 的 `type`（MENU/BUTTON）和 `parentId` 层级，自动将权限按顶层菜单分组，每组有独立颜色标识，角色已拥有的权限高亮显示（蓝色 checked），未拥有的显示灰色。

3. **新增 reset-password API**：后端新增 `POST /api/auth/users/{user_id}/reset-password` 接口，支持重置用户密码，重置后自动使该用户所有 token 失效（token_version +1）。

4. **新增 assign-permissions API**：后端新增 `PUT /api/auth/roles/{role_id}/permissions` 接口，专门用于给角色重新分配权限列表。

5. **角色列表增加 userCount**：`GET /api/auth/roles` 响应中新增 `userCount` 字段，表示该角色下的用户数量。

6. **前端 API 层补充**：`api/auth.ts` 新增 `resetUserPassword`、`assignRolePermissions` 函数；`RoleListItem` 类型新增 `userCount` 字段。

## 涉及文件

### 后端
- `backend/app/schemas/admin_manage.py` — 新增 `ResetPasswordRequest`、`AssignRolePermissionsRequest`
- `backend/app/services/admin.py` — 新增 `reset_user_password` 服务函数
- `backend/app/api/routes_admin.py` — 新增 `reset-password` 和 `assign-permissions` 路由，`list_roles` 加入 `userCount`

### 前端
- `frontend/src/api/auth.ts` — 新增 `resetUserPassword`、`assignRolePermissions`；`RoleListItem` 增加 `userCount`
- `frontend/src/pages/PermissionPage/index.tsx` — 完整重写，动态加载角色与权限数据
- `frontend/src/pages/PermissionPage/index.css` — 新增 `.prototype-role-info`、`.prototype-permission-group` 类及响应式补充

## 主要代码逻辑

### 权限分组算法（前端）
- 取所有 `type === "MENU"` 且 `parentId == null` 的顶层菜单作为分组依据
- 每个顶层菜单包含自身 + 子菜单 + 直属按钮权限
- 循环分配颜色，若没有结构化菜单则以"全部权限"单组兜底
- 已分配给角色的权限 ID 用 `Set<number>` 快速查找，O(1) 复杂度

### reset_user_password（后端）
- 查找用户 → 更新 `password_hash` → `token_version += 1`（强制登出所有设备）→ commit

### userCount（后端）
- 新增 `_role_user_count_map` 函数，一次性查询 `unified_user_roles` 全量数据，在内存中统计每个角色的用户数，避免 N+1 查询

## API 变更记录

| 方法 | 路径 | 变更类型 | 说明 |
|------|------|----------|------|
| POST | `/api/auth/users/{id}/reset-password` | 新增 | 重置用户密码，body: `{ newPassword }` |
| PUT | `/api/auth/roles/{id}/permissions` | 新增 | 分配角色权限，body: `{ permissionIds }` |
| GET | `/api/auth/roles` | 变更 | 响应新增 `userCount` 字段 |
