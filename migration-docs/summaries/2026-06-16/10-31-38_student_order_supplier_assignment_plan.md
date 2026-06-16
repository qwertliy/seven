# 订单管理供应商分配与供应商支出申请迁移开发方案

## 背景

当前“申请供应商支出”入口位于成交列表页 `frontend/src/pages/crm/CDealListPage/`，但供应商支出的业务对象是已生效学员订单，入口应迁移到订单管理页 `frontend/src/pages/education/StudentOrderListPage/`。同时需要新增“分配供应商”能力：用户在订单管理页打开弹窗，查看所有可分配供应商的订单，按产品分组批量选择并分配供应商产品价格。

根据最新交互约定，除非需求明确指定，否则新增或改造交互承载容器默认使用弹窗 `Modal`，不再默认使用抽屉 `Drawer`。

## 业务规则

1. 申请供应商支出入口从成交列表移到订单管理。
2. 分配供应商入口放在订单管理页，点击后弹出弹窗。
3. 弹窗内展示可分配订单，筛选条件：
   - 当前用户有订单数据权限。
   - 订单有效，且满足现有供应商支出候选订单基础条件。
   - 订单产品存在启用中的供应商产品价格配置。
   - 订单尚未提交供应商支出申请。
   - 订单尚未生成供应商支出或供应商付款记录。
4. 弹窗内按订单产品分组展示。
5. 每个产品组可选择该产品下的供应商产品价格，并批量勾选订单进行分配。
6. 订单提交供应商支出审批后，供应商不可再修改；后端必须硬校验，前端只做禁选和提示。
7. 分配供应商属于后台写操作，必须接入统一操作日志，并在业务服务中补充业务对象、中文操作内容和变更摘要。

## 后端设计

### 新增接口

1. `GET /api/admin/student-orders/supplier-assignable`
   - 权限：`education:student-order:supplier-assign`
   - 参数：
     - `keyword?: string`
     - `page?: number = 1`
     - `pageSize?: number = 10`
   - 返回：
     - `items`: 可分配订单列表
     - `groups`: 按产品聚合后的分组，含可选供应商价格列表
     - `page/pageSize/total`

2. `POST /api/admin/student-orders/supplier-assign`
   - 权限：`education:student-order:supplier-assign`
   - payload：
     - `assignments: [{ productId: number, supplierProductPriceId: number, orderIds: number[] }]`
     - `remark?: string`
   - 返回：
     - `assignedCount`
     - `items`
     - `skippedItems`

### 服务层

在 `backend/app/services/students.py` 增加：

1. `list_student_order_supplier_assignable`
   - 使用订单管理数据权限。
   - 只返回存在启用供应商产品价格的产品订单。
   - 排除已提交供应商支出申请或已生成供应商支出的订单。
   - 结果按创建时间倒序分页。
   - 返回产品分组和该产品下的供应商价格选项。

2. `assign_student_order_suppliers`
   - 校验 payload 非空。
   - 校验订单均在当前用户数据权限内。
   - 校验订单仍可分配。
   - 校验供应商产品价格存在、启用、未删除，且产品与订单产品一致。
   - 写入订单供应商快照字段：
     - `supplier_id`
     - `supplier_product_price_id`
     - `supplier_name_snapshot`
     - `supplier_product_name_snapshot`
     - `supplier_price_snapshot`
     - `supplier_price_unit_snapshot`
     - `supplier_bound_at`
     - `supplier_bound_by`
   - 记录操作日志目标、中文内容和 diff。

### 权限中心

新增权限种子：

- `education:student-order:supplier-assign`：分配供应商
- `education:student-order:supplier-expense-apply`：申请供应商支出

同步调整：

- 供应商支出申请候选接口权限从 `crm:c-deal:supplier-expense-apply` 改为 `education:student-order:supplier-expense-apply`。
- 供应商支出申请提交接口权限和审计 action 改为 `education:student-order:supplier-expense-apply`。
- 供应商支出申请列表/detail 的相关数据权限基础从成交列表语义调整到订单管理语义。
- 启动权限种子补齐新权限；现有数据库使用一次性 SQL 脚本补齐，并给已有拥有旧权限 `crm:c-deal:supplier-expense-apply` 的角色补齐新权限。

## 前端设计

### 订单管理页

文件：`frontend/src/pages/education/StudentOrderListPage/index.tsx`

新增：

- `分配供应商` 按钮，权限 `education:student-order:supplier-assign`。
- `申请供应商支出` 按钮，权限 `education:student-order:supplier-expense-apply`。
- 订单表格新增供应商展示列：
  - 供应商
  - 供应产品 / 合作价格
  - 供应支出状态

### 分配供应商弹窗

新增组件：

`frontend/src/pages/education/StudentOrderListPage/components/StudentOrderSupplierAssignModal/index.tsx`

功能：

- 使用 `Modal`。
- 弹窗内查询可分配订单。
- `DataTable` 展示订单，按产品分组。
- 每个产品组展示供应商产品价格选择器。
- 勾选订单后提交分配。
- 提交成功后刷新订单列表。

### 供应商支出申请弹窗

现有组件 `SupplierExpenseApplicationSubmitDrawer` 改造为同目录弹窗组件或新增 `SupplierExpenseApplicationSubmitModal`：

- 不再使用 Drawer 作为新入口承载。
- 保留现有候选订单、按供应商选择收款账户、提交审批逻辑。
- 从订单管理页打开。
- 成交列表页移除引用和入口。

## 验证计划

1. 后端：
   - 可分配订单接口只返回有供应商价格且未申请支出的订单。
   - 分配接口可批量写入订单供应商快照。
   - 已提交供应商支出申请的订单再次分配返回错误或跳过。
   - 操作日志包含中文操作内容和变更摘要。

2. 前端：
   - 成交列表页不再展示申请供应商支出入口。
   - 订单管理页展示分配供应商和申请供应商支出入口。
   - 分配弹窗按产品展示可分配订单。
   - 申请供应商支出使用弹窗承载。

3. 权限：
   - 新权限在权限中心可见。
   - 无权限用户不展示对应按钮。
   - 旧角色可通过迁移补齐新权限。

4. 检查：
   - 优先运行后端相关测试或导入检查。
   - 前端运行轻量检查，例如 `npm run build:fast`。
