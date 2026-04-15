# 本次修改总结

## 功能点

1. 使用 backend/.env 对应的本地 venv 环境安装后端依赖并执行数据库种子初始化
2. 修复历史权限码 `auth:dashboard` 与当前前端页面权限码 `dashboard:view` 不一致的问题
3. 将已有数据库中的旧权限码迁移到新权限码，保留既有角色关联，避免老库升级后仍然无权限
4. 验证 admin 账号当前可返回正确的超级管理员角色和页面权限集合

## 涉及文件

- /Volumes/BW7400/work/jh-edu/backend/app/services/bootstrap.py
- /Volumes/BW7400/work/jh-edu/backend/.env
- /Volumes/BW7400/work/jh-edu/frontend/src/components/admin/AdminHeader.tsx

## 主要代码逻辑说明

- 在 `bootstrap.py` 中新增 `LEGACY_PERMISSION_CODE_MAPPING`，用于定义历史权限码到新权限码的映射关系
- 在 `seed_initial_data` 执行过程中，优先处理历史权限迁移：
  - 若旧权限存在且新权限不存在，则直接把旧权限改为新权限码
  - 若旧权限和新权限同时存在，则把旧权限关联的角色权限关系迁移到新权限，再删除旧权限记录
- 在完成迁移后，再执行当前标准权限集合的补齐与更新，确保默认超级管理员角色绑定全部有效权限
- 使用 venv 中的 Python 执行种子逻辑，确认数据库已写入最新权限关系
- 使用 `build_login_payload` 验证 admin 返回结果，确认包含 `dashboard:view`，且不再包含 `auth:dashboard`

## API 变更记录

- 本次未新增 API
- 本次未修改接口返回结构
- 本次变更影响登录后 `/api/auth/login` 与 `/api/auth/me` 返回的 `permissionCodes` 内容，使其与前端权限判断保持一致

## 验证记录

- `.venv/bin/python - <<PY ... seed_initial_data ... PY` 执行成功
- `.venv/bin/python - <<PY ... build_login_payload ... PY` 验证结果：
  - `ROLE_CODES` 为 `['SUPER_ADMIN']`
  - `HAS_DASHBOARD_VIEW` 为 `True`
  - `HAS_AUTH_DASHBOARD` 为 `False`
- `.venv/bin/python -m pytest` 通过
- `.venv/bin/python -m ruff check .` 通过
- `npm run lint` 通过
- `npm run build` 通过
