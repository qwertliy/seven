# 合同详情页学员接入方案总结

## 1. 本次修改的功能点

- 规划将 `frontend/src/pages/crm/ContractDetailPage/` 中的“培训执行记录”卡片改造为“学员列表”
- 规划在学员列表卡片右上角增加“添加学员”入口，支持直接在合同详情页新增学员
- 新增学员弹窗的基础信息必填项，参考 C 端确认成交弹窗的核心字段口径
- 增加学员支付方式选择，支付方式只保留：
  - 单独支付
  - 统一支付
- 增加“先服务后收费”独立勾选项，不作为支付方式枚举
- 单独支付场景下，新增学员后直接创建 B 端合同来源的 `c_orders` 订单
- 统一支付场景下，新增学员需绑定合同级收款流水，后续多学员可复用同一合同收款流水
- 勾选先服务后收费后，新增学员需先发起审批；审批通过后自动创建订单，订单初始状态为未支付但保持有效
- B 端合同学员订单需要与 C 端成交订单区分：B 端订单不进入 C 端成交列表、不生成 C 端电子合同，但应正常进入学员详情订单列表和学员生命周期
- 添加学员的业务本质是给合同新增一笔 B 端学员订单；如果学员档案已存在，应复用已有学员档案新增订单，不重复创建学员
- 补齐合同级统一收款流水的未来数据方案，为后续统一财务流水、退费、对账预留结构

## 2. 涉及的文件列表

- `frontend/src/pages/crm/ContractDetailPage/index.tsx`
- `frontend/src/pages/crm/cCrmShared.tsx`
- `frontend/src/pages/crm/components/*`（新增学员弹窗、学员列表、流水选择等局部组件建议拆分）
- `backend/app/models/business.py`
- `backend/app/schemas/crm.py`
- `backend/app/services/crm.py`
- `backend/app/services/crm_c.py`
- `backend/app/services/approval_engine.py`
- `backend/app/api/admin/crm.py`
- `backend/app/db/comments.py`
- `backend/alembic/versions/*`
- `migration-docs/C端订单退费审批与财务处理方案_20260519.md`
- `migration-docs/C端CRM线索客户跟进成交管理及数据迁移方案_20260427.md`

## 3. 主要代码逻辑说明

- 当前合同详情页右侧收款记录已是合同累计收款展示，左侧“培训执行记录”只是项目摘要，后续应替换为真实的合同学员关系列表
- 新增学员时应先按手机号、身份证号等关键字段查询是否已有学员档案；已有学员时复用档案并创建新的 B 端合同来源 `c_orders` 订单，未命中时先创建学员档案再创建订单
- 新增订单时按支付方式分流：
  - 单独支付：创建 B 端合同来源的 `c_orders` 订单
  - 统一支付：选择合同统一收款流水，再创建订单并建立学员与流水关联
- “先服务后收费”是独立 checkbox，可与单独支付或统一支付组合；勾选后先创建审批申请，审批通过后再自动落单，订单为未支付但有效
- 统一支付不应只停留在前端“选择一个流水”的展示层，必须沉淀合同级资金流水表，保证后续可追溯、可复用、可对账
- 先服务后收费本质是合同下的一类审批驱动建单流程，建议复用审批中心，但业务类型需要单独区分；审批通过后的订单需支持“未支付但生效”，可进入学员生命周期
- B 端合同学员订单不建议另建独立订单主表，建议统一落入 `c_orders`；通过 `order_biz_type`、`source_type`、`b_contract_id` 等字段区分 C 端成交订单与 B 端合同订单
- 这样学员详情订单、学员列表订单弹窗、资料流转、考试安排、成绩和生命周期可以沿用现有 `c_orders` 链路；C 端成交列表只需增加过滤条件排除 B 端合同订单
- 该方案与既有 C 端退款方案保持口径一致：订单状态、资金流水、审批状态要分层管理，避免把业务状态、财务状态和审批状态混在一个字段里
- 新增表和字段需要同步中文注释、权限中心、操作日志和数据权限语义，合同学员、流水、审批记录都应继承主合同权限

## 4. API 变更记录

> 以下为方案建议接口，尚未落地实现。

### 合同学员

- `GET /api/admin/crm/contracts/{contractId}/students`
- `POST /api/admin/crm/contracts/{contractId}/students`
- `PUT /api/admin/crm/contracts/{contractId}/students/{studentId}`
- `DELETE /api/admin/crm/contracts/{contractId}/students/{studentId}`

### B端合同学员订单

- `GET /api/admin/crm/contracts/{contractId}/student-orders`
- `POST /api/admin/crm/contracts/{contractId}/student-orders`
- `GET /api/admin/crm/contracts/{contractId}/student-orders/{orderId}`
- `POST /api/admin/crm/contracts/{contractId}/student-orders/{orderId}/bind-fund-ledger`

### 合同统一收款流水

- `GET /api/admin/crm/contracts/{contractId}/fund-flows`
- `POST /api/admin/crm/contracts/{contractId}/fund-flows`
- `GET /api/admin/crm/contracts/{contractId}/fund-flows/{fundFlowId}`

### 先服务后收费审批

- `POST /api/admin/crm/contracts/{contractId}/postpay-applications`
- `GET /api/admin/crm/contracts/{contractId}/postpay-applications`
- `GET /api/admin/crm/contracts/{contractId}/postpay-applications/{applicationId}`

### 订单创建

- `POST /api/admin/crm/contracts/{contractId}/students/{studentId}/create-order`
- `POST /api/admin/crm/contracts/{contractId}/students/{studentId}/create-order-with-fund-flow`
