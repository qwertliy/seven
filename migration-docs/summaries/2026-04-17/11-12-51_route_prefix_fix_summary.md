# 路由前缀修复总结

## 1. 本次修改的功能点

- 将后台管理接口从认证前缀 `/api/auth` 中拆分出来，统一收口到 `/api/admin`
- 修复公司管理接口 `GET /api/admin/companies` 及相关增删改接口的路由暴露问题
- 保留登录态相关接口在 `/api/auth` 下，包括登录、刷新、登出和当前用户信息 `/api/auth/me`
- 同步调整前端后台管理 API 调用路径，避免继续请求错误的 `/api/auth/*` 管理接口

## 2. 涉及的文件列表

- `backend/app/api/routes_admin.py`
- `backend/app/api/admin/__init__.py`
- `backend/app/api/admin/users.py`
- `backend/app/api/routes_auth.py`
- `frontend/src/api/auth.ts`

## 3. 主要代码逻辑说明

- 在 `backend/app/api/routes_admin.py` 中显式创建 `APIRouter(prefix="/api/admin")`，并统一注册用户、角色、权限、公司、部门、岗位等后台管理子路由
- 将 `backend/app/api/admin/__init__.py` 简化为包声明，避免它继续承担实际路由前缀定义职责，减少“文件看起来是空的但实际有隐式注册”的理解成本
- 从 `backend/app/api/admin/users.py` 中移除 `/me` 接口，避免当前用户信息接口被错误归类到后台管理前缀
- 在 `backend/app/api/routes_auth.py` 中补充 `/api/auth/me`，保证认证初始化流程与前端现有登录态拉取逻辑保持一致
- 在 `frontend/src/api/auth.ts` 中将所有后台管理类请求统一切换为 `/api/admin/*`，认证接口继续使用 `/api/auth/*`

## 4. API 变更记录

- 认证接口保留不变：
  - `POST /api/auth/login`
  - `POST /api/auth/refresh`
  - `POST /api/auth/logout`
  - `GET /api/auth/me`
- 管理接口前缀由 `/api/auth` 调整为 `/api/admin`：
  - `/api/auth/users` -> `/api/admin/users`
  - `/api/auth/roles` -> `/api/admin/roles`
  - `/api/auth/permissions` -> `/api/admin/permissions`
  - `/api/auth/companies` -> `/api/admin/companies`
  - `/api/auth/departments` -> `/api/admin/departments`
  - `/api/auth/posts` -> `/api/admin/posts`
  - `/api/auth/roles/{roleId}/permissions` -> `/api/admin/roles/{roleId}/permissions`
  - `/api/auth/roles/{roleId}/data-permissions` -> `/api/admin/roles/{roleId}/data-permissions`
