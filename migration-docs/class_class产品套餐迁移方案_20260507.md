# 老系统班级迁移为产品套餐方案

## 一、目标

本次迁移的最终目标不是完整还原老系统的工种、等级、方向，而是建立新系统干净、标准的产品体系：

```text
老系统 class_class.id
  -> 新系统产品套餐 course_products
  -> 新系统证书 certificates
  -> 新系统干净工种/等级/方向 work_types/work_levels/work_directions
```

后续迁移学员、订单时，可以通过学员历史 `class_id` 直接定位新系统产品套餐，再完成订单、权益和交付数据迁移。

## 二、数据源

本次迁移只读取 `sync-service/json/` 下的最新 JSON 数据，不再读取老系统数据库。

| 文件 | 说明 |
|------|------|
| `sync-service/json/word_class.json` | 老系统报考工种 |
| `sync-service/json/card_level_class.json` | 老系统证书等级 |
| `sync-service/json/word_direction_class.json` | 老系统职业方向 |
| `sync-service/json/class_class.json` | 老系统班级类型 |
| `sync-service/json/class_dimension_mapping.json` | 老班级维度到新标准证书维度的转换配置 |

当前转换配置覆盖 `class_class.json` 中 73 条未删除班级，共 31 组维度组合。

## 三、核心原则

1. 不全量迁移老系统工种、等级、方向。
2. 新系统只保留产品和证书真正需要的干净维度。
3. 老系统中合场、理论、代报名、消防演习、技能培训、结业证等历史维度不进入新系统维度表。
4. 历史脏维度统一放在 `class_dimension_mapping.json` 中承接。
5. 每个老 `class_class.id` 都直接作为产品套餐 `id`，用于承接历史价格、班型和后续学员订单映射。
6. 产品套餐不自动生成 SKU 组合，SKU 权益后续单独补充。

## 四、配置文件说明

配置文件路径：

```text
sync-service/json/class_dimension_mapping.json
```

每条映射包含：

| 字段 | 说明 |
|------|------|
| `old` | 老班级维度，来自 `word_class_id`、`card_level_class_id`、`word_direction_class_id` |
| `target` | 目标干净证书维度，按 legacy_id 指向目标工种、等级、方向 |
| `classCount` | 当前映射覆盖的班级数量 |
| `classIds` | 当前映射覆盖的老班级 ID |
| `classNames` | 当前映射覆盖的班级名称 |
| `remark` | 归一说明 |

迁移脚本必须以 `target` 作为准，不得直接使用 `old` 生成新系统证书。

## 五、干净维度生成规则

从 `class_dimension_mapping.json` 的 `target` 中提取唯一目标维度，再反查 `word_class.json`、`card_level_class.json`、`word_direction_class.json`。

只创建目标映射中出现过的工种、等级、方向。

生成规则：

1. `target.workTypeLegacyId` 生成 `work_types`。
2. `target.levelLegacyId` 不为空时生成 `work_levels`。
3. `target.directionLegacyId` 不为空时生成 `work_directions`。
4. 工种、等级、方向均使用源 JSON 名称，但可按业务标准做短名称归一，例如消防设施操作员方向展示为“监控”“维保”。
5. `legacy_id` 必须保留，用于后续幂等匹配。

## 六、证书生成规则

基于干净维度自动生成证书。

证书唯一口径：

```text
work_type_id + work_level_id + work_direction_id
```

字段建议：

| 字段 | 规则 |
|------|------|
| `certificate_name` | `{工种}{等级}{方向}`，等级或方向为空时自动跳过 |
| `certificate_code` | 统一业务编码格式 `ZS000001`，按证书主键生成；旧 `CERT_{work_type_legacy_id}_{level_legacy_id or 0}_{direction_legacy_id or 0}` 仅作为历史兼容查找 |
| `certificate_category` | 可先置空 |
| `status` | `ACTIVE` |
| `remark` | `由老班级迁移配置自动生成` |

如果同维度证书已存在，直接复用，不重复创建。

## 七、产品套餐迁移规则

迁移范围：

```text
class_class.deleted_at IS NULL
```

每条老班级生成一个新系统产品套餐。

| 老字段 | 新字段 | 规则 |
|--------|--------|------|
| `id` | `id` / `legacy_class_id` | 统一使用老班级 ID 作为新产品 ID，`legacy_class_id` 同步保留同值 |
| `id` | `product_code` | 统一业务编码格式 `TC000001`，按产品主键生成；老班级 ID 不再写入产品编码 |
| `name` | `product_name` | `{目标工种}{目标等级}{目标方向}-{班级名称}`；同一目标证书下老班级名称重复时，自动追加金额/班型规则后缀避免页面重名 |
| `money` | `sale_price` | 原值迁移 |
| `money` | `original_price` | 原值迁移 |
| `class_rule_id` | `class_rule_id` | 新增字段保存，不写入备注 |
| `id` | `legacy_class_id` | 保存老系统 `class_class.id`，与产品 `id` 保持一致，用于订单、渠道价格和瀚联学苑课程映射 |
| `created_at` | `created_at` | 尽量保留 |
| `updated_at` | `updated_at` | 尽量保留 |
| 映射后的证书 | `certificate_id` | 通过 `class_dimension_mapping.json.target` 匹配证书 |
| 固定值 | `status` | `ON_SHELF` |
| 固定值 | `sales_channel` | 默认 `TO_C` |
| 固定值 | `product_type` | 默认 `STANDARD_CLASS` |

产品幂等规则：

```text
product_name/base_product_name + certificate_id + product_type + sales_channel + class_rule_id + sale_price
```

重复执行迁移时，优先按 `class_class.id` 直接更新同一条产品记录，并同步回填 `legacy_class_id = class_class.id`；历史旧编码 `LEGACY_CLASS_{id}` 不再作为新编码写入。已迁移但仍挂在禁用/删除证书上的历史产品会自动下架并软删除，避免产品列表出现同名脏数据。

消防设施操作员工种（`word_class_id = 29`）的迁移产品额外补充一条 `APPRAISAL_FEE` 费用构成，金额固定为 `295`，用于后续鉴定费支出和财务流程。

## 八、表结构调整

`course_products` 需要新增字段：

```sql
class_rule_id INTEGER NULL
legacy_class_id INTEGER NULL
```

用途：

1. 保存老系统 `class_class.class_rule_id`。
2. 保存老系统 `class_class.id`，新系统产品 ID 直接使用该值。
3. 为后续分班规则、交付规则、权益规则、订单同步和瀚联学苑课程映射预留。
4. 当前不在前端编辑，不写入产品备注。

## 九、后续学员和订单迁移用法

学员或订单历史数据中如果存在 `class_id`，迁移时按以下路径查找：

```text
class_id
  -> class_dimension_mapping.json + class_class.json 计算目标证书和产品名称
  -> course_products 按产品名称、证书、班型规则、金额匹配
  -> course_products.id
  -> course_products.certificate_id
```

这样学员和订单可以直接落到新系统产品套餐，并继承产品关联的标准证书与干净维度。

如果未来需要追溯老维度，可通过 `class_dimension_mapping.json` 根据 `classIds` 反查。

## 十、接口修正

`/api/admin/work-dimension-tree` 应默认只返回启用且未删除的数据：

1. `work_types.status = ACTIVE`
2. `work_levels.status = ACTIVE`
3. `work_directions.status = ACTIVE`
4. `is_deleted = false`

证书选项接口也应过滤禁用等级和禁用方向，避免产品选择到失效证书。

## 十一、权限与数据权限

本次迁移不新增后台页面和按钮，不需要新增权限码。

产品套餐模块按既有 PRD 口径，仅做功能权限控制，不接入数据权限控制。

新增 `class_rule_id` 和 `legacy_class_id` 字段只是历史规则/课程映射引用字段，不单独纳入数据权限控制。

## 十二、校验报告要求

迁移脚本执行后必须输出报告：

1. JSON 源数据读取数量。
2. 目标维度生成数量。
3. 证书生成和复用数量。
4. 产品套餐生成和更新数量。
5. 未匹配 `class_id` 列表。
6. 重复产品编码列表。
7. 学员订单迁移可用的 `class_id -> product_id -> certificate_id` 映射清单。

当前配置已校验：

```text
mapping_count = 31
active_class_count = 73
covered_class_count = 73
missing_count = 0
```

## 十三、执行顺序

建议执行顺序：

1. 备份当前证书、产品相关表。
2. 增加 `course_products.class_rule_id` 和 `course_products.legacy_class_id` 字段。
3. 修正 `work-dimension-tree` 和证书选项过滤逻辑。
4. 清理现有不干净的工种、等级、方向、证书数据。
5. 从 `class_dimension_mapping.json.target` 生成干净维度。
6. 基于干净维度生成证书。
7. 迁移 `class_class.json` 为产品套餐。
8. 输出迁移报告并抽查产品、证书、维度关联。
9. 后续学员和订单迁移使用本地班级映射计划计算产品名称、证书、班型规则和金额后关联产品套餐。
