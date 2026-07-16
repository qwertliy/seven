# backend/scripts 使用说明

本目录存放一次性数据分析、历史迁移、线上补偿和运维修复脚本。脚本通常直接连接当前后端配置的数据库或读取本机文件，执行前必须确认环境变量、数据库连接和输入文件路径。

## 执行约定

推荐从 `backend` 目录执行，优先使用项目虚拟环境：

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/<script_name>.py --help
```

没有 `.venv` 时可临时使用：

```bash
cd backend
PYTHONPATH=. python scripts/<script_name>.py --help
```

执行写库脚本前必须先：

1. 在预发布或备份库验证。
2. 优先使用脚本自带的 `--dry-run`。
3. 记录执行命令、输入参数、输出结果和影响范围。
4. 确认当前连接的不是误配数据库。

## 脚本清单

| 脚本 | 类型 | 是否写库 | 用途 |
| --- | --- | --- | --- |
| `analyze_legacy_payment_ledger.py` | 历史缴费台账分析 | 否 | 读取历史缴费 Excel，输出异常、匹配、金额和迁移候选分析 JSON。 |
| `prepare_legacy_payment_import.py` | 历史缴费迁移计划 | 否 | 基于历史缴费 Excel 生成 dry-run 导入计划 JSON 和摘要 Markdown。 |
| `export_legacy_payment_exceptions.py` | 历史缴费复核导出 | 否 | 导出历史缴费需要人工复核的 Excel 工作簿。 |
| `generate_legacy_payment_migration_sql.py` | 历史缴费 SQL 生成 | 否 | 根据 dry-run 导入计划生成可复核的 PostgreSQL SQL 文件，不直接连接数据库。 |
| `backfill_invoice_file_urls.py` | 发票文件补偿 | 是，支持 `--dry-run` | 从发票云回调 payload 或平台查询回填历史发票文件 URL。 |
| `repair_legacy_fund_ledger_data.py` | 历史台账流水修复 | 是，默认 dry-run，需 `--execute` 写库 | 修复历史台账流水绑定订单错误、删除流水、订单金额、退款状态和历史开票申请订单关系。 |
| `repair_qianjiang_2026_partial_orders.py` | 黔江2026补交费用订单修复 | 是，默认 dry-run，需 `--apply` 写库 | 读取黔江2026需补交费用学员 Excel，匹配订单并修正为部分支付、重建培训费/考试费明细、生成尾款应收。 |
| `backfill_c_contract_approval_instances.py` | 审批实例补偿 | 是，支持 `--dry-run` | 给指定 C 端订单合同补发缺失的审批实例。 |
| `resync_feishu_approval_instances.py` | 飞书审批同步补偿 | 是，默认 dry-run，需 `--execute` 写库/调飞书 | 重推本地审批实例到飞书，支持按 `--instance-no` 指定审批编号，或将业务对象已删除的飞书残留待办同步为终止态。 |
| `backfill_product_fee_snapshots.py` | 产品费用快照补偿 | 是，支持 `--dry-run` | 给历史产品和 C 端订单补默认费用构成、费用快照和收入/提成基数。 |
| `migrate_question_bank.py` | 题库迁移入口 | 是 | 调用 `app.services.question_bank_migration.migrate_question_bank_data` 执行题库迁移。 |
| `repair_business_codes.py` | 业务编码修复 | 是，无 `--dry-run` | 按当前编码规则重建工种、证书、课程产品和历史学员订单编码。 |

## 历史缴费台账迁移链路

这组脚本用于历史缴费 Excel 的分析、计划生成、复核和 SQL 生成。推荐按下面顺序执行。

### 1. 分析台账

```bash
cd backend
.venv/bin/python scripts/analyze_legacy_payment_ledger.py \
  --file /path/to/2021-2023.xlsx \
  --file /path/to/2024-2026.xlsx \
  --output ../rb_local/tmp/legacy_payment_report/legacy_payment_analysis.json \
  --sample-limit 50
```

参数说明：

- `--file`：输入 Excel，可重复传入；不传时使用脚本内置的本机默认路径。
- `--output`：分析 JSON 输出路径。
- `--sample-limit`：每类异常样本最大数量。

### 2. 生成 dry-run 导入计划

```bash
cd backend
.venv/bin/python scripts/prepare_legacy_payment_import.py \
  --file /path/to/2021-2023.xlsx \
  --file /path/to/2024-2026.xlsx \
  --output ../rb_local/tmp/legacy_payment_report/legacy_payment_import_plan.json \
  --summary-output ../rb_local/tmp/legacy_payment_report/legacy_payment_import_plan_summary.md
```

注意：

- 该脚本当前禁止 `--execute` 写库，只生成导入计划。
- 输出计划需人工审核 `summary.executeBlocked`、异常样本、金额统计和匹配结果。

### 3. 导出人工复核 Excel

```bash
cd backend
.venv/bin/python scripts/export_legacy_payment_exceptions.py
```

默认输出：

```text
../rb_local/tmp/legacy_payment_report/legacy_payment_review_items_2021_2026.xlsx
```

### 4. 生成迁移 SQL

```bash
cd backend
.venv/bin/python scripts/generate_legacy_payment_migration_sql.py \
  --plan ../rb_local/tmp/legacy_payment_report/legacy_payment_import_plan.json \
  --output-dir ../rb_local/tmp/legacy_payment_report/sql \
  --operator-id 1 \
  --chunk-size 500
```

参数说明：

- `--plan`：`prepare_legacy_payment_import.py` 生成的导入计划。
- `--output-dir`：SQL 输出目录。
- `--batch-no`：迁移批次号；不传则按当前时间生成。
- `--operator-id`：写入 SQL 中的操作人用户 ID。
- `--chunk-size`：批量 `VALUES` 分段大小。
- `--refresh-plan`：生成 SQL 前先重新生成导入计划。

安全约束：

- 当导入计划仍有阻断项时，脚本会拒绝生成 SQL。
- 生成的 SQL 不会自动执行，必须人工复核后再在目标库执行。

## 发票文件补偿

用于回填历史发票的多格式文件 URL。脚本优先使用回调 payload，其次使用本地已保存回调，最后才查询平台。

```bash
cd backend
.venv/bin/python scripts/backfill_invoice_file_urls.py \
  --dry-run \
  --application-nos KP202607090006 \
  --callback-payload-file /path/to/fapiaoyun_callback.json
```

常用参数：

- `--dry-run`：预览，不提交数据库。
- `--limit`：最多扫描多少条已开票申请，默认 `100`。
- `--ids`：按开票申请 ID 过滤，多个用逗号分隔。
- `--application-nos`：按开票申请单号过滤，多个用逗号分隔。
- `--only-empty`：只处理 `invoice_files` 为空的记录。
- `--callback-payload-file`：发票云回调 JSON 文件，可为单个对象或对象数组。

支持回填的文件字段：

- `invoiceFileUrl`
- `invoiceImageUrl`
- `invoicePdfFileUrl`
- `invoiceXmlFileUrl`
- `xmlFileUrl`
- `ofdFileUrl`

确认 dry-run 结果无误后再去掉 `--dry-run`：

```bash
cd backend
.venv/bin/python scripts/backfill_invoice_file_urls.py \
  --application-nos KP202607090006 \
  --callback-payload-file /path/to/fapiaoyun_callback.json
```

## 历史台账流水修复

用于修复历史台账导入后发现的资金流水和订单状态问题。脚本默认只预览，不写库；只有传入 `--execute` 才提交。

### 1. 将流水重新绑定到另一个订单

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py rebind-ledger \
  --ledger-no LPFLxxxxxxxx \
  --from-order-no OLD_ORDER_NO \
  --to-order-no NEW_ORDER_NO
```

确认输出中的 `before_orders`、`after_orders`、`ledgers`、`allocations` 无误后执行：

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py rebind-ledger \
  --ledger-no LPFLxxxxxxxx \
  --from-order-no OLD_ORDER_NO \
  --to-order-no NEW_ORDER_NO \
  --operator-id 1 \
  --execute
```

可用参数：

- `--ledger-id` / `--ledger-no`：定位要修复的资金流水，二选一。
- `--from-order-id` / `--from-order-no`：原订单；不传时默认使用流水当前 `order_id`。
- `--to-order-id` / `--to-order-no`：目标订单，二选一。
- `--operator-id`：修复操作人用户 ID，默认 `1`。
- `--execute`：提交数据库；不传即 dry-run。

修复内容：

- 更新 `finance_fund_ledgers.order_id`。
- 当流水来源指向原订单时，同步修正 `source_id/source_no`。
- 更新 `finance_fund_ledger_allocations.target_id/target_no`。
- 修正流水和核销快照中的订单号/订单 ID。
- 重算原订单和目标订单的已收金额、未付金额和支付状态。

### 2. 将订单修正为已退款订单

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py mark-refunded \
  --order-no ORDER_NO
```

确认输出无误后执行：

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py mark-refunded \
  --order-no ORDER_NO \
  --operator-id 1 \
  --execute
```

可用参数：

- `--order-id` / `--order-no`：定位订单，二选一。
- `--refund-amount`：退款金额；不传时取 `max(order.paid_amount, order.amount)`。
- `--keep-allocations`：只改订单状态，不释放流水核销关系。
- `--operator-id`：修复操作人用户 ID，默认 `1`。
- `--execute`：提交数据库；不传即 dry-run。

修复内容：

- 设置订单 `payment_status/status/refund_status` 为 `REFUNDED`。
- 设置 `order_effect_status=INVALID`、`order_effect_reason=REFUND_STUDENT`。
- 设置 `refunded_amount`，并清零 `unpaid_amount/receivable_amount`。
- 默认释放该订单下的有效流水核销关系，并回退流水的已核销/未核销金额。

### 3. 删除流水

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py delete-ledger \
  --ledger-no LPFLxxxxxxxx
```

确认输出无误后执行：

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py delete-ledger \
  --ledger-no LPFLxxxxxxxx \
  --operator-id 1 \
  --execute
```

可用参数：

- `--ledger-id` / `--ledger-no`：定位流水，二选一。
- `--operator-id`：删除操作人用户 ID，默认 `1`。
- `--execute`：提交数据库；不传即 dry-run。

删除内容：

- 软删流水本体，设置 `confirm_status=VOIDED`、`match_status=UNMATCHED`、清空已核销/未核销金额。
- 软删该流水下的有效核销记录。
- 如果订单直接挂了这个流水，清掉订单的 `fund_ledger_id/fund_ledger_snapshot`。
- 对受影响订单重新计算支付状态。

### 4. 按收入流水修正成交金额

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py sync-revenue-amount \
  --order-no ORDER_NO
```

确认输出无误后执行：

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py sync-revenue-amount \
  --order-no ORDER_NO \
  --operator-id 1 \
  --execute
```

可用参数：

- `--order-id` / `--order-no`：定位订单，二选一。
- `--operator-id`：修复操作人用户 ID，默认 `1`。
- `--execute`：提交数据库；不传即 dry-run。

修复内容：

- 按该订单直接绑定的收入流水和关联核销到该订单的收入流水，重算订单成交金额。
- 同步更新 `revenue_amount`、`commission_base_amount`、`paid_amount`、`unpaid_amount`、`receivable_amount`。
- 重新计算订单支付状态，并同步订单发票状态。

### 5. 免费服务订单转待支付并设置成交金额

适用于历史免费服务订单需要改为普通待支付订单，并补齐成交金额和应收账款的场景。脚本默认 dry-run，只预览不写库。

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_free_service_order_to_pending.py \
  --order-no ORDER_NO \
  --amount 2580
```

确认输出无误后执行：

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_free_service_order_to_pending.py \
  --order-no ORDER_NO \
  --amount 2580 \
  --operator-id 1 \
  --execute
```

可用参数：

- `--order-id` / `--order-no`：定位订单，二选一。
- `--amount`：目标成交金额，必须大于 `0`。
- `--operator-id`：修复操作人用户 ID，默认 `1`。
- `--allow-non-free`：允许修正非免费服务状态订单；仍会拒绝已有收款或退费订单。
- `--rebuild-fees`：软删原费用项并重建一条培训费明细；不传则只修正订单金额/状态和应收账款。
- `--output`：可选，输出 dry-run 或执行结果 JSON。
- `--execute`：提交数据库；不传即 dry-run。

修复内容：

- 将订单金额、成交收入金额、业绩基数金额设置为目标成交金额。
- 将已收金额设为 `0`，未收金额和应收金额设为目标成交金额。
- 将支付状态改为 `UNPAID`，订单状态改为 `PENDING_PAY`。
- 清理免费服务和先服务后收费审批状态，避免继续按免费服务展示。
- 创建或更新该订单的应收账款，执行时写入 `system_logs` 操作日志。

### 6. 将历史开票申请修正为多个订单

适用于历史导入时把一张发票错误绑定到单个订单，但实际应绑定到多个成交订单，且多个订单成交金额合计等于开票金额的场景。

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py split-invoice-application-orders \
  --application-no LPKPxxxxxxxx \
  --order-nos DD031651,DD032547
```

确认输出无误后执行：

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py split-invoice-application-orders \
  --application-no LPKPxxxxxxxx \
  --order-nos DD031651,DD032547 \
  --operator-id 1 \
  --execute
```

可用参数：

- `--application-id` / `--application-no`：定位开票申请，二选一。
- `--order-ids` / `--order-nos`：要绑定的多个订单，逗号分隔，二选一。
- `--operator-id`：修复操作人用户 ID，默认 `1`。
- `--execute`：提交数据库；不传即 dry-run。

修复内容：

- 校验订单成交金额合计必须等于开票申请金额和审批申请金额。
- 将开票申请和审批申请表头修正为 `BATCH`、`UNIFIED`、`C_ORDER_BATCH`。
- 软删旧的单订单申请明细和开票明细。
- 按订单重建审批申请明细和开票申请明细，已开票金额按各订单成交金额分摊。
- 重新计算相关订单的发票状态。

### 6. 删除历史开票申请

适用于历史数据确认不应该存在某张开票申请，需要软删开票申请、审批申请和明细，并回算订单发票状态的场景。

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py delete-invoice-application \
  --application-no LPKPxxxxxxxx
```

确认输出无误后执行：

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py delete-invoice-application \
  --application-no LPKPxxxxxxxx \
  --operator-id 1 \
  --execute
```

可用参数：

- `--application-id` / `--application-no`：定位开票申请，二选一。
- `--operator-id`：修复操作人用户 ID，默认 `1`。
- `--execute`：提交数据库；不传即 dry-run。

安全约束：

- 只做本地软删，不调用外部开票平台撤销、作废或红冲。
- 如果开票申请或明细已有红冲金额，脚本会拒绝删除。
- 删除后会重新计算受影响订单的发票状态。

### 7. 取消本地红冲状态

适用于历史数据误把蓝票红冲，需要把系统里的开票申请恢复成正常已开票蓝票的场景。该命令只修正本地数据，不调用发票云撤销红票。

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py cancel-red-flush \
  --application-no LPKPxxxxxxxx
```

确认输出无误后执行：

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py cancel-red-flush \
  --application-no LPKPxxxxxxxx \
  --operator-id 1 \
  --execute
```

修复内容：

- 将原开票申请状态恢复为 `ISSUED`。
- 清零原开票申请和明细的红冲金额、红冲状态、红票号码等本地红冲字段。
- 软删该申请下的红冲调整记录。
- 软删由红冲调整记录生成的独立红票申请和红票明细。
- 外部调用记录不删除，仅标记为 `CANCELED` 并保留审计备注。
- 重新计算相关订单的发票状态。

### 8. 给订单补已开票申请

适用于历史订单已经开过票，但系统缺少开票申请记录，需要补一张本地已开票申请的场景。该命令不走审批流、不提交发票云，只补本地申请、申请明细、开票申请和开票明细。

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py add-issued-invoice-application \
  --order-no ORDER_NO \
  --invoice-amount 1000.00 \
  --invoice-no FP12345678
```

确认输出无误后执行：

```bash
cd backend
PYTHONPATH=. .venv/bin/python scripts/repair_legacy_fund_ledger_data.py add-issued-invoice-application \
  --order-no ORDER_NO \
  --invoice-amount 1000.00 \
  --invoice-no FP12345678 \
  --operator-id 1 \
  --execute
```

可用参数：

- `--order-id` / `--order-no`：定位订单，二选一。
- `--invoice-amount`：补开票金额，必填。
- `--invoice-no` / `--invoice-code`：发票号码和发票代码，可选。
- `--invoice-title`：发票抬头；不传默认使用订单客户姓名。
- `--invoice-type`：发票类型，`NORMAL` 普票或 `SPECIAL` 专票，默认 `NORMAL`。
- `--title-type`：抬头类型，`PERSONAL` 或 `ENTERPRISE`，默认 `PERSONAL`。
- `--issued-at`：开票时间，例如 `2026-07-10T10:30:00+08:00`；不传默认当前时间。
- `--application-no` / `--request-no`：自定义申请单号；不传则按系统编号规则生成。
- `--allow-over-invoice`：允许补开票金额超过当前订单可开票金额，默认不允许。
- `--operator-id`：修复操作人用户 ID，默认 `1`。
- `--execute`：提交数据库；不传即 dry-run。

修复内容：

- 创建 `CONVERTED` 的开票审批申请和申请明细。
- 创建 `ISSUED` 的开票申请和开票明细。
- 默认使用系统当前启用的默认开票主体快照。
- 重新计算订单发票状态。

## 合同审批实例补偿

给指定 C 端订单合同补发缺失的审批实例。

```bash
cd backend
.venv/bin/python scripts/backfill_c_contract_approval_instances.py \
  --dry-run \
  --order-no CO202606110017
```

参数说明：

- `--order-no`：目标订单号。
- `--dry-run`：预览，不提交数据库。

执行前确认：

- 订单存在且未删除。
- 订单已有合同。
- 合同还没有 `crm_c_contract` 审批实例。
- 当前存在启用中的 C 端合同审批定义和版本。

## 产品费用快照补偿

给历史产品补默认费用构成，给历史 C 端订单补费用快照，并同步订单收入金额和提成基数。

```bash
cd backend
.venv/bin/python scripts/backfill_product_fee_snapshots.py --dry-run
```

确认输出影响数量后执行：

```bash
cd backend
.venv/bin/python scripts/backfill_product_fee_snapshots.py
```

输出字段：

- `createdProductFees`：新增产品费用构成数量。
- `createdOrderFees`：新增订单费用快照数量。
- `updatedOrders`：更新订单金额字段数量。

## 题库迁移

旧入口脚本，实际逻辑在 `app.services.question_bank_migration.migrate_question_bank_data`。

```bash
cd backend
.venv/bin/python scripts/migrate_question_bank.py
```

该脚本没有 `--dry-run`，执行前必须确认迁移服务内部幂等逻辑和目标数据库。

## 业务编码修复

按当前编码规则重建以下编码：

- 工种 `work_types.code`
- 等级 `work_levels.code`
- 方向 `work_directions.code`
- 证书 `certificates.certificate_code`
- 课程产品 `course_products.product_code`
- 历史学员订单 `c_orders.order_no`
- 退款申请中的订单号同步

执行命令：

```bash
cd backend
.venv/bin/python scripts/repair_business_codes.py
```

注意：

- 该脚本会直接写库，没有 `--dry-run`。
- 执行前必须备份目标库，并先在预发布验证。
- 编码字段涉及唯一约束，脚本会先写入临时编码再按新规则重建。

## 目录维护约定

- 新增脚本必须在本文档补充用途、执行命令、参数和是否写库。
- 写库脚本优先提供 `--dry-run`、明确输出影响数量，并保持可重复执行。
- 一次性业务数据修正优先放脚本或 SQL，不放 Alembic 迁移。
- 不要提交 `__pycache__`、临时 Excel、生成 SQL 或本机绝对路径输出文件。
