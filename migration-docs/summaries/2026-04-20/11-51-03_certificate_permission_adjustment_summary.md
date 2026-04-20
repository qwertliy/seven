# 证书管理权限口径调整总结

## 1. 本次修改的功能点

- 调整证书管理方案中的权限粒度设计
- 取消状态启用和禁用的独立按钮权限
- 明确状态变更统一归入更新权限控制

## 2. 涉及的文件列表

- `/Volumes/BW7400/work/jh-edu/project-plan/证书管理与基础配置迁移方案.md`
- `/Volumes/BW7400/work/jh-edu/migration-docs/summaries/2026-04-20/11-51-03_certificate_permission_adjustment_summary.md`

## 3. 主要代码逻辑说明

本次未修改业务代码，仅调整方案文档中的权限口径，主要变化如下：

- 证书管理页中的状态变更不再单独拆分为启用权限和禁用权限
- 工种、等级、方向管理中的状态变更也不再单独拆分权限
- 所有状态更新操作统一纳入对应模块的 `update` 权限控制
- 页面操作文案同步从“启用 / 禁用”收敛为“状态更新”

## 4. API 变更记录

本次未修改实际 API 规划。

接口层仍可保留状态更新接口，例如：

- `PUT /api/admin/certificates/{id}/status`
- `PUT /api/admin/work-types/{id}/status`
- `PUT /api/admin/work-levels/{id}/status`
- `PUT /api/admin/work-directions/{id}/status`

但这些接口的权限控制应统一复用对应模块的更新权限，而不是新增单独的状态按钮权限。
