# 证书权限写入与基础维度同步执行总结

## 1. 本次执行的功能点

- 执行 backend Alembic 迁移，将证书相关权限正式写入当前 PostgreSQL 数据库
- 执行 sync-service 证书维度同步命令，将工种、等级、方向同步到当前数据库
- 执行数据库核对，确认权限和基础维度数据已成功落库

## 2. 涉及的文件列表

- `backend/alembic/versions/20260420_0005_seed_certificate_permissions.py`
- `sync-service/app/reconciliation/certificate_migrator.py`
- `sync-service/app/reconciliation/runner.py`
- `sync-service/app/main.py`

## 3. 主要执行逻辑说明

- 使用 `backend/.venv/bin/alembic upgrade head` 执行最新迁移
- 迁移脚本将证书菜单和按钮权限写入 `unified_permissions`
- 同时为 `SUPER_ADMIN` 角色补写 `unified_role_permissions`
- 使用 `sync-service/.venv/bin/python app/main.py sync-certificate-dimensions` 执行证书基础维度同步
- 同步完成后，通过 PostgreSQL 查询核对权限数量和基础维度数量

## 4. 执行结果

### 权限写入结果

已写入并可在权限页中看到以下 10 个权限：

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

### 基础维度同步结果

- `work_types = 10`
- `work_levels = 25`
- `work_directions = 28`

## 5. 关键命令记录

- `backend/.venv/bin/alembic upgrade head`
- `sync-service/.venv/bin/python app/main.py sync-certificate-dimensions`

## 6. 说明

- 当前环境的证书权限已经落库，权限管理页可直接进行分配配置
- 当前环境的工种、等级、方向基础数据已经可供证书管理页与基础配置页使用
