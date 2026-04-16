# 企业级权限体系落地实现

## 功能点

### 1. 企业级权限设计方案文档
输出 `migration-docs/企业级权限体系设计方案.md`，涵盖：RBAC1 模型说明、数据模型定义、权限树结构规范、数据权限查询逻辑、接口清单、待补齐差距表。

### 2. 后端接口级权限检查（require_permission 依赖项）
- `app/api/deps.py` 新增 `require_permission(code)` FastAPI 依赖
- 运行时查询当前用户所有角色的权限 code 集合，缺少对应权限码时返回 403
- 所有 admin 路由（用户/角色/部门/权限节点 CRUD）全部切换为 `require_permission` 依赖

### 3. 数据权限运行时过滤（data_scope resolver）
- 新增 `app/services/data_scope.py`：`resolve_data_scope(db, user, module)` 
- 查询优先级：模块级规则 > 角色默认 data_scope
- 多角色取权限最大值（ALL > DEPT_AND_CHILD > DEPT > CUSTOM > SELF）
- 辅助函数 `get_dept_and_children` 递归查询子部门
- `list_users` 已接入 scope filter，SUPER_ADMIN 看全部，普通主管看本部门

### 4. 权限树种子数据重构（bootstrap）
- 所有 BUTTON 权限按 parent_code 正确挂在对应父菜单下
- 新增权限节点：`auth:user:delete`、`auth:role:delete`、`auth:role:set-data-permission`、`auth:permission:create/update/delete`、CRM 线索完整按钮权限
- 移除废弃节点：`auth:role`(菜单)、`auth:role:data-scope`、`auth:post`

### 5. 部门管理前端页面（DepartmentPage）
- 新增 `/auth/departments` 路由
- 树形表格展示，支持展开/折叠，支持无限层级
- 完整 CRUD：新增顶级部门 / 新增子部门 / 编辑 / 删除（有子部门时禁止删除）
- 导航栏新增"部门管理"入口（位于用户管理上方）

### 6. PermissionPage 权限管理重构
- Tab 1 角色管理：功能权限弹窗（父权限自动联动）+ 数据权限弹窗（按业务模块单独配置）
- Tab 2 数据权限总览：左侧角色列表 + 右侧模块数据范围只读矩阵
- 角色默认数据范围字段增加提示：作为兜底，各模块可单独覆盖

## 涉及文件

### 后端
- `backend/app/api/deps.py` — 新增 `require_permission`、`_RequirePermission` 类
- `backend/app/api/routes_admin.py` — 全接口切换 require_permission + list_users 接入 data scope filter
- `backend/app/services/data_scope.py` — 新建，数据权限解析服务
- `backend/app/services/bootstrap.py` — 权限树结构重构，按 parent_code 正确挂载

### 前端
- `frontend/src/router/index.tsx` — 新增 `/auth/departments` 路由
- `frontend/src/components/admin/adminNavigation.ts` — 新增"部门管理"导航条目
- `frontend/src/components/admin/pageRegistry.ts` — 新增部门管理页面元数据
- `frontend/src/components/auth/permission.ts` — 新增 `/auth/departments` 路径鉴权
- `frontend/src/pages/DepartmentPage/index.tsx` — 新建部门管理页面
- `frontend/src/pages/DepartmentPage/index.css` — 新建部门管理样式
- `frontend/src/pages/PermissionPage/index.tsx` — 重构权限管理页面
- `frontend/src/pages/PermissionPage/index.css` — 新增数据权限相关样式

### 文档
- `migration-docs/企业级权限体系设计方案.md` — 企业级权限设计方案全文

## API 变更记录

| 方法 | 路径 | 变更类型 | 说明 |
|------|------|----------|------|
| GET | `/api/auth/users` | 变更 | 接入 data scope filter，按角色数据权限过滤返回用户列表 |
| POST/PUT/DELETE | `/api/auth/users/**` | 变更 | 切换为接口级权限检查（require_permission） |
| POST/PUT/DELETE | `/api/auth/roles/**` | 变更 | 切换为接口级权限检查 |
| PUT | `/api/auth/roles/{id}/permissions` | 变更 | 切换为 require_permission("auth:role:assign-permissions") |
| GET/PUT | `/api/auth/roles/{id}/data-permissions` | 变更 | 切换为 require_permission("auth:role:set-data-permission") |
| POST/PUT/DELETE | `/api/auth/departments/**` | 变更 | 切换为接口级权限检查 |
| POST/PUT/DELETE | `/api/auth/permissions/**` | 变更 | 切换为接口级权限检查 |
