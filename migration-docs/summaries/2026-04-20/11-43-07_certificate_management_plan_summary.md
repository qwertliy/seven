# 证书管理方案文档补充总结

## 1. 本次修改的功能点

- 新增证书管理与基础配置迁移方案文档
- 明确证书管理功能采用“一个证书管理页 + 一个基础配置页”的页面组织方式
- 明确基础配置页采用 Tab 管理工种、等级、方向
- 明确证书采用单证书唯一归属方案，不使用证书与维度关联表
- 明确老系统仅迁移工种、等级、方向基础字典，不将 `product_class` 直接迁移为证书
- 明确权限中心需要同步补齐菜单与按钮粒度权限

## 2. 涉及的文件列表

- `/Volumes/BW7400/work/jh-edu/project-plan/证书管理与基础配置迁移方案.md`
- `/Volumes/BW7400/work/jh-edu/migration-docs/summaries/2026-04-20/11-43-07_certificate_management_plan_summary.md`

## 3. 主要代码逻辑说明

本次未进行业务代码开发，主要完成方案文档沉淀，核心逻辑结论如下：

- 证书主表直接挂载 `work_type_id`、`work_level_id`、`work_direction_id`
- 工种必填，等级可空，方向可空，且方向允许脱离等级
- 证书编码作为技术唯一约束，证书名称加工种等级方向作为业务唯一约束
- 基础维度来源于老系统 `word_class`、`card_level_class`、`word_direction_class`
- 老系统 `product_class` 由于混有班型和产品属性，仅作为历史参考，不直接映射为证书主数据
- 页面交互统一贴合当前后台管理系统现有风格，采用列表、筛选、弹窗的标准后台管理模式

## 4. API 变更记录

本次未修改实际接口代码，但在方案中新增了以下接口规划：

- 基础配置相关接口：
  - `GET /api/admin/work-types`
  - `POST /api/admin/work-types`
  - `PUT /api/admin/work-types/{id}`
  - `PUT /api/admin/work-types/{id}/status`
  - `GET /api/admin/work-levels`
  - `POST /api/admin/work-levels`
  - `PUT /api/admin/work-levels/{id}`
  - `PUT /api/admin/work-levels/{id}/status`
  - `GET /api/admin/work-directions`
  - `POST /api/admin/work-directions`
  - `PUT /api/admin/work-directions/{id}`
  - `PUT /api/admin/work-directions/{id}/status`
  - `GET /api/admin/work-dimension-tree`

- 证书管理相关接口：
  - `GET /api/admin/certificates`
  - `GET /api/admin/certificates/{id}`
  - `POST /api/admin/certificates`
  - `PUT /api/admin/certificates/{id}`
  - `PUT /api/admin/certificates/{id}/status`
  - `GET /api/admin/certificate-options`
