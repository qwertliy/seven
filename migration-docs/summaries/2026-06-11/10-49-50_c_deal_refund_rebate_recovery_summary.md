# 本次修改摘要

## 功能点

- 梳理了 C 端成交退款与返费追回联动的完整开发方案。
- 明确退款申请需展示返费信息、支持“无法追回”与特殊说明文件必传。
- 明确退款审批通过后自动生成“退费追回返费”应收账款。
- 完成退款申请弹窗、退款接口、审批快照、应收类型和数据库字段的首版落地。

## 涉及文件

- `migration-docs/C端成交退款返费追回联动开发方案_20260611.md`
- `backend/app/schemas/crm.py`
- `backend/app/models/business.py`
- `backend/app/db/comments.py`
- `backend/app/services/c_order_refunds.py`
- `backend/app/services/finance.py`
- `backend/app/services/approval_presenter.py`
- `backend/alembic/versions/20260611_0090_refund_rebate_recovery.py`
- `frontend/src/api/crm.ts`
- `frontend/src/pages/crm/components/RefundApplicationModal/index.tsx`
- `frontend/src/pages/crm/cCrmShared.tsx`
- `frontend/src/components/approval/approvalSnapshot.ts`

## 主要逻辑

- 退款申请页需要感知订单返费状态。
- 退款审批通过后按可追回/不可追回分支处理。
- 新应收类型需要进入财务应收账款统一体系。
- `GET /api/admin/crm/c-deals/{id}/refundable` 返回返费摘要。
- 退款提交时可传无法追回返费标记与特殊说明文件。
- 退款审批通过后自动创建 `REBATE_RECOVERY` 类型应收账款。

## API 变更记录

- `GET /api/admin/crm/c-deals/{id}/refundable` 返回新增：`hasRebate`、`rebateSummary`。
- `POST /api/admin/crm/c-deals/{id}/refund-applications` 请求新增：`unableRecoverRebate`、`unableRecoverRebateFiles`。
