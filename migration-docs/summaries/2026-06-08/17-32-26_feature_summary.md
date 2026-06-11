# 退款金额双重扣减修复总结

## 1. 本次修改的功能点

- 修复 C 端订单产品变更降价退款后，再发起普通退费时可退金额被产品变更差价重复扣减的问题。
- 产品变更差价退款不再占用普通退费可退额度：
  - 订单从 2605 元变更为 1850 元并退还差价 755 元后，后续普通退费可退金额应为 1850 元。
  - 修复前普通退费可退金额会变为 1095 元，即 1850 - 755。
- 产品变更最终生效时，订单主表 `refunded_amount` 统一归一为普通退费口径，产品变更差价退款仍保留在退款申请、支付退款记录和资金流水中。
- 新增回归测试覆盖产品变更差价退款后再次普通退款的金额计算场景。

## 2. 涉及的文件列表

- `backend/app/services/c_order_refunds.py`
- `backend/app/services/c_order_product_changes.py`
- `backend/tests/test_c_order_refunds.py`
- `migration-docs/summaries/2026-06-08/17-32-26_feature_summary.md`

## 3. 主要代码逻辑说明

### 普通退费可退金额计算

- 新增产品变更退款识别逻辑，按 `refund_biz_type = PRODUCT_CHANGE` 找到产品变更差价退款申请及其绑定的支付退款记录。
- `_current_refundable_amount` 计算普通退费可退金额时：
  - 支付退款金额排除产品变更差价退款。
  - 成功退款申请金额排除产品变更差价退款。
  - 兼容历史订单 `order.refunded_amount` 已经混入产品变更差价的情况，仅在确认包含差价时扣除差价，避免新口径订单被再次扣减。

### 订单退款状态同步

- `_sync_order_refund_state` 同步订单退款金额时，同样排除产品变更差价退款，只按普通退费占用金额更新订单主表退款状态。

### 产品变更生效

- `_apply_product_change` 在产品变更最终生效时，按普通退费申请聚合金额重算 `order.refunded_amount`。
- 产品变更差价退款不再沉淀到当前新产品订单金额口径的 `refunded_amount` 中，避免后续普通退款被重复扣减。

### 回归测试

- 新增 `backend/tests/test_c_order_refunds.py`：
  - 构造原订单金额 2605 元。
  - 模拟产品变更为 1850 元并完成 755 元差价退款。
  - 调用 `get_c_order_refundable` 校验普通退费可退金额为 1850 元、普通已退金额为 0 元。
- 本地验证命令：
  - `python -m pytest backend\tests\test_c_order_refunds.py -q`
  - 结果：`1 passed`

## 4. API 变更记录

- 无新增 API。
- 无接口入参、出参变更。
- 无权限码、菜单、数据库表结构变更。
- 本次仅修正后端退款金额计算口径和产品变更生效后的订单退款字段归一逻辑。
