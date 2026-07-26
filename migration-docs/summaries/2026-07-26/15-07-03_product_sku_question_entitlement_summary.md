# 产品 SKU 与学员权益管理第一阶段调整记录

## 1. 本次修改的功能点

本阶段完成后台产品、题库和题库权益范围的第一版闭环，暂不在学员端执行权限校验，也未改造支付成功后的订单权益快照。

- 题库与证书建立归属关系，支持按证书维护默认题库；历史题库的证书字段保持可空，不自动猜测历史数据归属。
- 题库类 SKU 增加题目类型范围：普通题、冲刺题，保留普通题+冲刺题的兼容值。
- 产品详情增加“题库权益”页签，可为每个题库类 SKU 配置题库、全部/指定科目、全部/指定章节。
- 权益范围使用动态规则保存：全部范围保存为 `ALL`，指定范围保存为 `SELECTED` 加 ID 列表；题库内容后续更新后，动态范围可继续使用新增内容。
- 配置时校验证书归属、题库状态、科目/章节归属及章节与科目的匹配关系。
- 产品上架时校验题库 SKU 的权益配置；复制产品时同步复制题库权益范围。
- 新增题库权益配置操作权限，并同步权限种子及已有角色补权。

## 2. 涉及的文件列表

后端：

- `backend/app/models/new_question_bank.py`
- `backend/app/models/product.py`
- `backend/app/models/__init__.py`
- `backend/app/schemas/new_question_bank.py`
- `backend/app/schemas/product.py`
- `backend/app/services/new_question_bank.py`
- `backend/app/services/product_skus.py`
- `backend/app/services/course_products.py`
- `backend/app/api/admin/new_question_bank.py`
- `backend/app/api/admin/course_products.py`
- `backend/app/services/bootstrap.py`
- `backend/app/db/comments.py`
- `backend/alembic/clean_versions/00b950b12a61_add_product_question_entitlement_scopes.py`
- `backend/tests/test_product_question_scopes.py`

前端：

- `frontend/src/api/courseProduct.ts`
- `frontend/src/api/productSku.ts`
- `frontend/src/constants/product.ts`
- `frontend/src/pages/education/ProductSkuPage/index.tsx`
- `frontend/src/pages/education/NewQuestionBankCenterPage/index.tsx`
- `frontend/src/pages/education/CourseProductDetailPage/index.tsx`
- `frontend/src/pages/education/CourseProductDetailPage/QuestionBankEntitlementPanel/index.tsx`

## 3. 主要代码逻辑说明

- `NewQuestionBank.certificate_id` 表示题库适用证书，`is_default` 在同一证书下互斥；启用题库才可被产品配置。
- `CourseProductSkuScope` 与产品 SKU 关系一对一，保存题库 ID、科目范围、章节范围和审计字段。
- 产品题库选项接口只返回当前产品主证书下的启用题库，并附带当前题库的启用科目和章节。
- 替换范围接口采用整组替换方式，避免旧配置残留；配置过程使用统一业务审计记录。
- 题库 SKU 类型在 SKU 新增/编辑、产品上架和权益配置接口分别校验，避免仅依赖前端限制。
- 前端产品详情页按题库 SKU 展示配置卡片；普通题/冲刺题为 SKU 类型只读信息，范围配置为科目和章节层级，不下沉到具体题目 ID。

## 4. API 变更记录

- `GET /api/admin/course-products/question-bank-options?certificateId={id}`
  - 返回证书下启用题库及其科目、章节选项。
- `GET /api/admin/course-products/{id}/question-bank-scopes`
  - 返回产品当前题库权益范围。
- `PUT /api/admin/course-products/{id}/question-bank-scopes`
  - 整体替换产品题库权益范围，需要 `product:package:question-bank-scope:update` 权限。
- `GET /api/admin/new-question-banks`
  - 增加 `certificateId` 筛选参数。
- 现有产品 SKU 接口返回并接收 `questionScopeType`。
- 现有题库新增/编辑接口接收 `certificateId`、`isDefault`。

## 5. 数据库迁移与回滚说明

- 新迁移文件位于 `backend/alembic/clean_versions/00b950b12a61_add_product_question_entitlement_scopes.py`，现从兼容桥接 revision `ec777e38b2a5` 继续。
- 新增 `backend/alembic/clean_versions/ec777e38b2a5_restore_missing_revision.py`，用于恢复开发库已记录但本地缺失的历史 revision；该文件为无操作桥接，不猜测或重放无法恢复的历史 DDL。
- 迁移增加 SKU 题目范围字段、题库证书/默认字段、新建题库权益范围表及权限种子。
- 升级路径对表、字段、索引和权限种子做存在性检查，设计为可重复执行；没有执行共享开发库迁移，也没有手工修改共享数据库结构。
- 由于幂等迁移无法仅凭数据库结构区分“本迁移创建”与“迁移前已存在”的同名字段，回滚前应先核对共享库结构和迁移执行记录；本次未对共享库执行回滚或升级。

## 6. 验证结果及已知限制

- `backend/.venv/Scripts/python.exe -m pytest -q tests/test_product_question_scopes.py tests/test_model_comments.py`：4 passed。
- `frontend` 执行 `npm run typecheck`：通过。
- `git diff --check`：通过。
- `tests/test_course_products.py` 仍受项目既有 SQLite 初始化问题阻断：`new_questions.legacy_payload` 使用 PostgreSQL `JSONB`，SQLite 建表不支持；该问题发生在测试初始化阶段，不是本次题库权益逻辑引入。
- 已在当前配置的开发库执行 `alembic upgrade head`，完成 `ec777e38b2a5 -> 00b950b12a61`；复核结果为当前 revision 为 `00b950b12a61`，且 `alembic heads` 只有一个 head。
- 迁移后已核对：`course_skus.question_scope_type`、`new_question_banks.certificate_id`、`new_question_banks.is_default`、`course_product_sku_scopes` 和题库权益配置权限均已存在。
- 原先开发库引用本地缺失的 `ec777e38b2a5` 问题已通过迁移文件恢复，没有手工修改 `alembic_version`。
- 历史题库的 `certificate_id` 未自动补齐，后续需要业务人员按实际证书关系维护；未归属证书的历史题库不会出现在新的产品权益选项中。

## 7. 本地工作区说明

本次修改未创建、未暂存、未提交任何 Git commit，保留在当前工作区，便于确认后继续调整或回滚。
