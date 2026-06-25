# C端确认成交定金/尾款支付方案

## 背景
当前 C 端确认成交流程只支持一次性支付或先服务后收费，无法在成交时拆分定金与尾款，也无法做到“先付定金但订单不生效，尾款付清后再生效”。

## 目标
1. 确认成交时支持勾选“支付定金”。
2. 勾选后可填写定金金额，并实时展示尾款金额。
3. 确认成交后仅发起定金支付，订单暂不生效。
4. 定金支付完成后，订单仍保持未生效状态。
5. 尾款支付完成后，订单才进入生效流程并触发后续业务。
6. 全链路保留中文展示、权限、操作日志与支付状态可视化。

## 设计原则
- 复用现有 C 端订单、银联二维码、支付单、支付状态同步能力，避免新造一套支付体系。
- 将“定金”视作订单首笔支付，将“尾款”视作补足剩余应付金额的第二笔支付。
- 订单生效由“尾款支付成功”触发，而不是由“首笔支付成功”触发。
- 现有“先服务后收费”语义保持不变，二者互相独立。

## 现状判断
- 现有订单支持 `PENDING_PAY / PARTIAL_PAID / PAID / EFFECTIVE_PENDING_PAYMENT` 等状态。
- 现有银联支付支持按订单创建支付单并同步支付状态。
- 现有 `COrder` 已有 `paid_amount`、`unpaid_amount`、`payment_status`、`status` 字段，可承载分期/分笔支付语义。

## 方案拆分

### 1. 前端确认成交弹窗
文件：`frontend/src/pages/crm/cCrmShared.tsx`

- 在“成交配置”或“支付与审批”中新增 `支付定金` 开关。
- 开关开启后显示：
  - `定金金额`
  - `尾款金额` 只读展示，自动计算 `成交金额 - 定金金额`
- 若开启定金：
  - 提交成交时只传定金金额，不直接把成交总金额当作首笔支付金额。
  - 成交成功后，自动进入定金支付流程。
- 若关闭定金：
  - 保持当前一次性支付行为不变。
- 校验：
  - 定金金额 > 0
  - 定金金额 < 成交金额
  - 尾款金额 > 0
- 文案要明确：定金支付完成后订单未生效，尾款付清后才生效。

### 2. 后端确认成交请求与订单字段
文件：
- `backend/app/schemas/crm.py`
- `backend/app/models/business.py`
- `backend/app/db/comments.py`
- `backend/app/services/crm_c.py`

建议新增字段：
- `deposit_enabled`
- `deposit_amount`
- `deposit_paid_amount`
- `deposit_payment_status`
- `balance_paid_amount`
- `balance_payment_status`
- `effect_triggered_at`

也可以采用更轻量的方案：
- 仅新增 `deposit_amount` 与 `deposit_enabled`
- 利用现有 `paid_amount / unpaid_amount / payment_status / status` 表达支付阶段

推荐轻量方案，理由：
- 现有订单支付模型已经支持部分支付。
- 真正需要明确的是“订单何时生效”，因此只要补充定金语义与尾款入口即可。

### 3. 支付单创建与金额控制
文件：
- `backend/app/services/chinaums_pay.py`
- `backend/app/schemas/chinaums_pay.py`
- `backend/app/api/admin/crm.py`

需要支持：
- 给订单创建支付单时传入指定金额，而不总是默认未付全额。
- 定金场景创建首笔支付单时金额 = 定金金额。
- 尾款场景创建支付单时金额 = 订单剩余应付金额。
- 支付回调/查单仍复用现有流程。

### 4. 订单生效时机
文件：
- `backend/app/services/finance.py`
- `backend/app/services/crm_c.py`
- `backend/app/services/chinaums_pay.py`
- `backend/app/services/booking.py`
- `backend/app/services/supplier_finance.py`

规则建议：
- 定金支付成功：
  - `paid_amount` 增加
  - `payment_status` 变为 `PARTIAL`
  - `status` 变为 `PARTIAL_PAID`
  - 不触发订单生效
- 尾款支付成功：
  - `paid_amount` 付清
  - `payment_status` 变为 `PAID`
  - `status` 变为 `PAID`
  - 触发订单生效后的既有动作

如果当前系统“订单生效”是支付完成后直接触发的，需要把触发点收窄到“付清后”而不是“第一笔支付后”。

### 5. 订单操作入口
文件：
- `frontend/src/pages/crm/components/COrderActions/index.tsx`
- `frontend/src/pages/crm/components/ChinaumsPaymentModal/index.tsx`
- `frontend/src/components/COrderStatusTag/index.tsx`
- `frontend/src/pages/crm/cOrderActions.ts`

建议新增“补尾款/支付尾款”入口：
- 仅在订单已勾选定金且仍有未付金额时显示。
- 复用现有银联支付弹窗，只是标题与步骤提示改为尾款支付。
- 支付成功后刷新订单状态和详情。

### 6. 权限与日志
- 确认成交本身仍用原有 `crm:c-deal:create`。
- 若新增尾款按钮，补一个按钮权限，例如 `crm:c-deal:pay-balance`。
- 定金确认、尾款支付、支付状态同步都要有操作日志。

### 7. 验证点
1. 不勾定金时，原成交流程不受影响。
2. 勾定金后，确认成交只生成定金支付需求。
3. 定金支付完成后订单仍不生效。
4. 尾款支付完成后订单生效，并触发原有下游动作。
5. 列表、详情、支付弹窗状态展示正确。
6. 操作日志完整。

## 需要同步确认的风险点
- 订单生效目前是否有其它隐式触发点，需要统一收口。
- 支付单是否允许同一订单同时保留两笔未完成支付单，还是复用单一活跃支付单。
- 定金是否允许手动补尾款，还是只允许在线支付尾款。

## 推荐实施顺序
1. 后端支付金额与订单字段改造
2. 支付生效时机调整
3. 前端确认成交弹窗增加定金
4. 前端尾款支付入口
5. 状态文案、权限、日志、测试补齐
