# 证书管理功能开发总结

## 1. 本次修改的功能点

- 新增证书管理后端数据模型：工种、等级、方向、证书
- 新增证书管理数据库迁移脚本，并已在本地执行成功
- 新增基础配置接口：工种管理、等级管理、方向管理、维度树
- 新增证书管理接口：列表、详情、新增、编辑、状态更新、证书选项
- 将证书管理和基础配置菜单/按钮权限同步接入权限中心初始化
- 启动时自动导入老系统工种、等级、方向基础字典快照
- 新增前端 `证书管理页` 与 `证书基础配置页`
- 新增前端证书相关 API 模块、路由、菜单和路径权限控制

## 2. 涉及的文件列表

- `backend/alembic/versions/20260420_0004_add_certificate_management.py`
- `backend/app/models/certificate.py`
- `backend/app/models/__init__.py`
- `backend/app/schemas/certificates.py`
- `backend/app/services/certificate_legacy_snapshot.py`
- `backend/app/services/certificates.py`
- `backend/app/services/bootstrap.py`
- `backend/app/api/admin/work_dimensions.py`
- `backend/app/api/admin/certificates.py`
- `backend/app/api/routes_admin.py`
- `frontend/src/api/certificates.ts`
- `frontend/src/pages/CertificatePage/index.tsx`
- `frontend/src/pages/CertificateBasicConfigPage/index.tsx`
- `frontend/src/router/index.tsx`
- `frontend/src/components/admin/adminNavigation.ts`
- `frontend/src/components/admin/pageRegistry.ts`
- `frontend/src/components/auth/permission.ts`

## 3. 主要代码逻辑说明

- 后端新增 `work_types / work_levels / work_directions / certificates` 四张业务表，支持证书直接挂工种、等级、方向，且方向允许脱离等级
- 服务层对证书和基础配置统一做了归属校验、唯一性校验、状态校验和续证字段校验
- 证书业务唯一规则按 `证书名称 + 工种 + 等级 + 方向` 控制，技术唯一规则按 `certificate_code` 控制
- 基础配置页采用一个页面三 Tab 管理工种、等级、方向，方向支持独立挂工种或挂到具体等级
- 证书管理页支持关键字、工种、等级、方向、状态筛选，并支持新增、编辑、状态更新
- 启动初始化阶段会把确认后的老系统基础字典快照导入到新系统，保证新功能启用后即可使用基础数据
- 菜单和按钮权限已同步到权限种子，前端通过 `PermissionControl` 和路径权限控制进行显隐

## 4. API 变更记录

### 新增基础配置接口

- `GET /api/admin/work-types`
- `POST /api/admin/work-types`
- `PUT /api/admin/work-types/{work_type_id}`
- `PUT /api/admin/work-types/{work_type_id}/status`
- `GET /api/admin/work-levels`
- `POST /api/admin/work-levels`
- `PUT /api/admin/work-levels/{work_level_id}`
- `PUT /api/admin/work-levels/{work_level_id}/status`
- `GET /api/admin/work-directions`
- `POST /api/admin/work-directions`
- `PUT /api/admin/work-directions/{work_direction_id}`
- `PUT /api/admin/work-directions/{work_direction_id}/status`
- `GET /api/admin/work-dimension-tree`

### 新增证书接口

- `GET /api/admin/certificates`
- `GET /api/admin/certificates/{certificate_id}`
- `POST /api/admin/certificates`
- `PUT /api/admin/certificates/{certificate_id}`
- `PUT /api/admin/certificates/{certificate_id}/status`
- `GET /api/admin/certificate-options`

## 5. 验证记录

- `backend`: `.venv/bin/python -m pytest -q` 通过
- `backend`: `.venv/bin/python -m compileall app` 通过
- `backend`: `.venv/bin/alembic upgrade head` 通过
- `frontend`: `npm run build` 通过

## 6. 说明与后续建议

- 当前已按已确认方案实现“一个证书管理页 + 一个基础配置页(Tab 管工种/等级/方向)”
- 老系统基础数据采用已确认的 `hlxfjy_sx` 字典快照导入，新环境启动即可自动补齐
- 前端构建仍存在单包体积较大的提示，后续可按需要做路由懒加载和 chunk 拆分优化
