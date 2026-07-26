# 产品 SKU 与学员权益管理第二阶段调整记录

## 1. 本次修改的功能点

本阶段完成“支付成功生成订单题库权益快照，学员端按快照判断题库权限”的闭环。历史已支付订单不做自动补快照。

- 新增订单题库权益快照表，记录支付时使用的题库、SKU、证书、科目和章节范围。
- 支付成功后按产品当时的题库权益配置生成快照，支持重复支付通知幂等处理。
- 产品动态范围在订单生效时展开为固定科目/章节 ID，产品后续修改不会影响历史订单。
- 学员端题库首页改为读取当前订单的题库权益快照，不再使用旧 `resource_refs` 或旧题库兜底逻辑作为正式权限来源。
- 学员端按快照限制题库、章节和普通题/冲刺题权限，并展示普通题、冲刺题开放状态。
- 后台订单详情增加订单题库权益快照展示。

## 2. 涉及的文件列表

后端：

- `backend/app/models/order_question_entitlement.py`
- `backend/app/models/__init__.py`
- `backend/app/db/comments.py`
- `backend/app/services/order_question_entitlements.py`
- `backend/app/services/chinaums_pay.py`
- `backend/app/services/crm_c.py`
- `backend/app/services/student_portal_learning.py`
- `backend/alembic/clean_versions/c674d8e7a5de_add_order_question_entitlement_snapshots.py`

管理端：

- `frontend/src/api/crm.ts`
- `frontend/src/pages/crm/CDealDetailPage/index.tsx`
- `frontend/src/pages/crm/components/COrderDetailDrawer/index.tsx`

学员端：

- `student-portal/src/api/quiz.ts`
- `student-portal/src/pages/QuizHome/index.tsx`
- `student-portal/src/pages/QuizHome/index.css`

## 3. 主要代码逻辑说明

### 3.1 订单快照

新增 `COrderQuestionEntitlementSnapshot`，一条记录对应一个订单中的产品题库 SKU 权益，唯一约束为订单和产品 SKU 关系。

快照包括：

- 订单、产品、产品 SKU 关系和 SKU 快照；
- 证书和题库版本快照；
- 普通题/冲刺题权限类型；
- 固化后的科目 ID 和章节 ID；
- 生效时间、失效时间和权益状态；
- 完整 JSON 快照及审计字段。

### 3.2 支付成功

在统一的 `finalize_paid_order` 支付完成服务中调用快照生成逻辑，覆盖模拟支付和现有支付回写共用链路。

- 仅全额支付成功订单生成题库权益快照；
- SKU 单购订单没有产品题库范围时不生成该类快照；
- 已存在同一订单、同一产品 SKU 快照时跳过，不重复创建；
- 产品范围为 `ALL` 时，在支付时展开当前启用的科目和章节；
- 订单快照不再依赖产品当前状态变化。

### 3.3 学员端权限

`/api/student/quiz/home` 现在使用当前学员选中订单的有效快照，并根据快照判断：

- 是否拥有题库权益；
- 普通题是否开放；
- 冲刺题是否开放；
- 每个章节是否有可访问题目。

题库首页继续展示章节列表，但无快照或无授权题目时返回锁定状态，不允许进入未授权章节。完整刷题、判题、错题和收藏闭环仍未在本阶段实现。

## 4. API 变更记录

- `GET /api/student/quiz/home`
  - 权限来源从旧 SKU 资源引用切换为订单题库权益快照。
  - `rights` 返回普通题和冲刺题是否开放。
  - 章节项增加 `accessStatus`，当前支持 `OPEN`、`LOCKED`。
- `GET /api/admin/crm/c-deals/{id}`
  - 增加 `questionEntitlementSnapshots`，返回订单题库权益快照。

## 5. 数据库迁移

- 新迁移：`backend/alembic/clean_versions/c674d8e7a5de_add_order_question_entitlement_snapshots.py`
- 当前迁移链：`c674d8e7a5de (head)`
- 已执行：`00b950b12a61 -> c674d8e7a5de`
- 已确认新表：`c_order_question_entitlement_snapshots`
- 已确认当前开发库快照记录数：0

当前开发库没有产品题库权益范围数据，因此没有产生快照记录；待配置产品题库权益并完成新订单支付后，可验证真实快照生成。

## 6. 验证结果

- 后端 Python 编译检查：通过。
- `tests/test_model_comments.py` 与 `tests/test_product_question_scopes.py`：4 passed。
- 管理端 `npm run typecheck`：通过。
- 学员端 `npm run build:weapp`：构建成功。
- `alembic current`：`c674d8e7a5de (head)`。
- `alembic heads`：只有一个 head。
- 数据库新表、索引和版本号已核对。
- `git diff --check`：通过。

学员端构建仅保留项目原有的 iconfont SVG 资源警告，不影响构建成功。

## 7. 本阶段明确不包含

- 历史已支付订单权益快照补偿；
- 学员手动赠送、调整、撤销和权益流水；
- 完整章节刷题、提交答案、自动判题、错题和收藏；
- 课程、约课、资料和模考等其他权益统一化。
