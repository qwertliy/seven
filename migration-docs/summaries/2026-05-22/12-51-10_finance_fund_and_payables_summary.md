# 财务资金管理与应出账款开发总结

## 1. 本次修改的功能点
- 将财务菜单调整为“财务管理 / 资金管理 / 应出账款”。
- 新增资金流水、应收账款、返费支出、鉴定费支出四个财务页面入口。
- 资金流水统一承接财务所有收付款流水，应收账款承接财务应收项。
- 退费申请、返费支出、鉴定费支出继续独立审批、独立流转。
- 开发阶段统一使用 `finance_fund_ledgers`、`finance_receivables`、`finance_refund_applications`，并补齐返费和鉴定费支出表与接口壳子。

## 2. 涉及的文件列表
- `backend/app/services/finance.py`
- `backend/app/api/admin/finance.py`
- `backend/app/models/business.py`
- `backend/app/models/__init__.py`
- `backend/app/services/bootstrap.py`
- `backend/app/db/comments.py`
- `backend/alembic/versions/20260522_0047_add_finance_fund_management.py`
- `frontend/src/api/crm.ts`
- `frontend/src/components/admin/adminNavigation.ts`
- `frontend/src/components/admin/pageRegistry.ts`
- `frontend/src/pages/crm/cCrmShared.tsx`
- `frontend/src/router/index.tsx`
- `frontend/src/pages/finance/FundLedgerPage/index.tsx`
- `frontend/src/pages/finance/ReceivablePage/index.tsx`
- `frontend/src/pages/finance/RefundApplicationPage/index.tsx`
- `frontend/src/pages/finance/RebateApplicationPage/index.tsx`
- `frontend/src/pages/finance/AppraisalFeeApplicationPage/index.tsx`

## 3. 主要代码逻辑说明
- 后端新增财务服务列表与详情查询，按“相关数据”语义做数据权限过滤。
- 资金流水、应收账款、退费申请分别提供列表和详情接口。
- 返费支出、鉴定费支出提供列表和详情接口，复用统一财务表结构与权限体系。
- 前端新增两张支出页面，并与审批详情抽屉联动展示审批进程。
- 菜单、页面路由、页面标题、权限种子保持一致。

## 4. API 变更记录
- 新增：
  - `GET /api/admin/finance/fund-ledgers`
  - `GET /api/admin/finance/fund-ledgers/{id}`
  - `GET /api/admin/finance/receivables`
  - `GET /api/admin/finance/receivables/{id}`
  - `GET /api/admin/finance/payables/refund-applications`
  - `GET /api/admin/finance/payables/refund-applications/{id}`
  - `POST /api/admin/finance/payables/refund-applications/{id}/confirm`
  - `POST /api/admin/finance/payables/refund-applications/{id}/fail`
  - `GET /api/admin/finance/payables/rebate-applications`
  - `GET /api/admin/finance/payables/rebate-applications/{id}`
  - `GET /api/admin/finance/payables/appraisal-fee-applications`
  - `GET /api/admin/finance/payables/appraisal-fee-applications/{id}`
- 权限中心新增：
  - `finance:rebate-application:detail`
  - `finance:appraisal-fee-application:detail`

## 5. 验证结果
- `python -m py_compile ...` 通过
- `npm run typecheck` 通过
