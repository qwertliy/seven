# 权限管理系统全面完善 - RolePage 合并 + 全按钮功能接入

## 功能点

### 删除 RolePage
1. 路由 `/auth/roles` 从 `router/index.tsx` 中移除
2. 侧边导航"角色管理"条目从 `adminNavigation.ts` 移除
3. `pageRegistry.ts` 中 `/auth/roles` 条目移除
4. `permission.ts` 中 `/auth/roles` 路径鉴权逻辑移除
5. 角色管理功能完全整合到权限管理页面（`PermissionPage`）

### PermissionPage 全面重构
- **角色卡片**：展示角色名、状态标签（启用/禁用）、系统角色徽章、用户数、权限数、数据范围
- **不展示权限明细**，改为"编辑权限"按钮触发弹窗
- **新增角色**：弹窗填写角色编码、名称、数据范围、状态、备注，调用 `POST /api/auth/roles`
- **编辑角色**：弹窗回填现有数据，调用 `PUT /api/auth/roles/{id}`
- **分配权限弹窗**：按模块分组显示所有权限，支持全选/分组全选/单项勾选，保存调用 `PUT /api/auth/roles/{id}/permissions`
- **禁用/启用**：切换角色状态，即时调用接口更新
- **删除角色**：二次确认弹窗，系统角色禁用删除按钮，调用 `DELETE /api/auth/roles/{id}`
- **Toast 通知**：操作成功后底部弹出成功提示

### UserPage 全面重构
- **新增用户弹窗**：填写用户名、密码、姓名、手机、邮箱、部门、岗位、状态、角色（多选），调用 `POST /api/auth/users`
- **编辑用户弹窗**：回填现有数据（不可改用户名），调用 `PUT /api/auth/users/{id}`
- **重置密码弹窗**：输入新密码+确认密码，调用 `POST /api/auth/users/{id}/reset-password`，重置后用户所有设备自动退出
- **删除用户**：二次确认，不能删除当前登录用户，调用 `DELETE /api/auth/users/{id}`
- **最近登录时间**：表格新增"最近登录"列，格式化展示
- **Toast 通知**：各操作成功提示

### 后端优化
- `_role_user_count_map` 改为 SQL GROUP BY 聚合查询，避免全表扫描
- `create_role_route` / `update_role_route` 响应统一包含 `userCount`
- `replace_role_permissions` 从私有函数 `_replace_role_permissions` 改为公开导出
- bootstrap 权限清单：移除 `auth:role` (菜单)、`auth:role:data-scope`，新增 `auth:role:delete`、`auth:user:delete`
- 用户列表响应新增 `lastLoginAt` 字段

## 涉及文件

### 前端
- `frontend/src/router/index.tsx`
- `frontend/src/components/admin/adminNavigation.ts`
- `frontend/src/components/admin/pageRegistry.ts`
- `frontend/src/components/auth/permission.ts`
- `frontend/src/pages/PermissionPage/index.tsx`
- `frontend/src/pages/PermissionPage/index.css`
- `frontend/src/pages/UserPage/index.tsx`
- `frontend/src/pages/UserPage/index.css`
- `frontend/src/api/auth.ts`

### 后端
- `backend/app/api/routes_admin.py`
- `backend/app/services/admin.py`
- `backend/app/services/bootstrap.py`

## API 变更记录

| 方法 | 路径 | 变更类型 | 说明 |
|------|------|----------|------|
| GET | `/api/auth/users` | 变更 | 响应新增 `lastLoginAt` 字段 |
| POST | `/api/auth/roles` | 变更 | 响应新增 `userCount: 0` 字段 |
| PUT | `/api/auth/roles/{id}` | 变更 | 响应新增 `userCount` 字段（实时统计） |
| GET | `/api/auth/roles` | 优化 | `userCount` 改为 SQL GROUP BY 聚合查询 |
