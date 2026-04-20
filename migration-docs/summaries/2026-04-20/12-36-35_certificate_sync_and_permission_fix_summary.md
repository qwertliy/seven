# 证书同步位置与权限可见性修复总结

## 1. 本次修改的功能点

- 移除 `backend` 中证书基础字典快照文件与启动时自动写入逻辑
- 新增 `sync-service` 侧证书维度同步实现，支持独立执行工种/等级/方向同步
- 新增数据库迁移脚本，直接向 `unified_permissions` 和 `unified_role_permissions` 补入证书相关菜单与按钮权限
- 保留 `bootstrap` 中证书权限种子作为新环境初始化兜底，避免仅依赖迁移后的手工同步

## 2. 涉及的文件列表

- 删除 `backend/app/services/certificate_legacy_snapshot.py`
- 修改 `backend/app/services/certificates.py`
- 修改 `backend/app/services/bootstrap.py`
- 新增 `backend/alembic/versions/20260420_0005_seed_certificate_permissions.py`
- 新增 `sync-service/app/reconciliation/certificate_migrator.py`
- 修改 `sync-service/app/reconciliation/runner.py`
- 修改 `sync-service/app/main.py`

## 3. 主要代码逻辑说明

- 证书基础维度数据不再由业务服务启动时自动导入，改为放到 `sync-service` 中统一负责
- `sync-service` 新增命令 `sync-certificate-dimensions`，按确认后的老系统字典映射，将工种、等级、方向同步到新库
- 证书权限不再只依赖 `seed_initial_data`，而是增加 Alembic 数据迁移，在升级数据库时即写入：
  - `certificate:menu`
  - `certificate-basic-config:menu`
  - `certificate:create`
  - `certificate:update`
  - `work-type:create`
  - `work-type:update`
  - `work-level:create`
  - `work-level:update`
  - `work-direction:create`
  - `work-direction:update`
- 迁移脚本同时会给 `SUPER_ADMIN` 角色补上这些权限关联，确保权限页可直接看到并参与配置

## 4. API / 命令变更记录

### sync-service 新增命令

- `python app/main.py sync-certificate-dimensions`

### backend 新增迁移

- `20260420_0005_seed_certificate_permissions.py`

## 5. 验证记录

- `backend`: `.venv/bin/python -m pytest -q` 通过
- `backend`: `.venv/bin/python -m compileall app` 通过
- `frontend`: `npm run build` 通过
- `sync-service`: `python -m compileall app` 通过

## 6. 说明

- 权限页之前看不到证书权限，根因是权限只在代码初始化逻辑中定义，未对当前数据库状态做单独补齐；本次通过 Alembic 数据迁移解决
- 证书维度同步目前已移到 `sync-service`，如需把老系统工种/等级/方向正式灌入当前环境，需要执行一次 `sync-certificate-dimensions`
