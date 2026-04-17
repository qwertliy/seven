# 用户头像与筛选改造总结

## 1. 本次修改的功能点

- 新系统用户表增加头像字段 `avatar`
- 老系统 `system_user.avatar` 数据已重新同步到新系统
- 登录后右上角用户区域支持优先展示真实头像，无头像时回退为姓名首字
- 用户管理页面新增头像列
- 用户管理页面新增公司、部门、岗位筛选
- 用户新增/编辑弹窗支持维护头像地址

## 2. 涉及的文件列表

- `backend/app/models/auth.py`
- `backend/app/api/admin/users.py`
- `backend/app/services/admin.py`
- `backend/app/services/auth.py`
- `backend/app/schemas/admin.py`
- `backend/app/schemas/admin_manage.py`
- `backend/app/schemas/auth.py`
- `backend/alembic/versions/20260417_0003_add_user_avatar.py`
- `sync-service/app/reconciliation/migrator.py`
- `frontend/src/api/auth.ts`
- `frontend/src/components/auth/authStorage.ts`
- `frontend/src/components/admin/AdminHeader/index.tsx`
- `frontend/src/components/admin/AdminHeader/index.css`
- `frontend/src/pages/UserPage/index.tsx`
- `frontend/src/pages/UserPage/index.css`

## 3. 主要代码逻辑说明

- 在 `UnifiedUser` 模型上新增 `avatar` 字段，并通过 Alembic 迁移将其落到 PostgreSQL
- 在认证返回结构中补充 `avatar`，保证登录、刷新、拉取当前用户时都能拿到头像
- 在用户管理接口中统一构建用户列表项，同时回填公司名称、岗位名称、头像等展示字段，避免前端额外拼装
- 在 `sync-service` 中扩展用户同步 SQL，读取老系统 `system_user.avatar` 并写入 `unified_users.avatar`
- 用户管理页基于现有“用户只挂部门”的规则，通过部门反查公司，实现公司筛选而不改变业务归属
- 顶部头部组件优先渲染头像图片，没有头像时回退到原有文本头像

## 4. API 变更记录

- 登录态返回新增字段：
  - `user.avatar`
- 用户管理列表项新增字段：
  - `avatar`
  - `companyId`
  - `companyName`
  - `postName`
- 用户新增/编辑请求新增字段：
  - `avatar`
