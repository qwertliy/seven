# B端企业CRM业务开发方案

**文档版本**: v1.1  
**创建日期**: 2026年4月20日  
**适用范围**: CRM B端企业、商机、项目、合同、招投标业务设计与开发实施  
**关联文档**:

- /migration-docs/P0-第二阶段-CRM系统增强需求文档_20260409.md
- /migration-docs/数据库实体设计文档_20260409.md
- /migration-docs/新老系统交互与数据映射文档_20260409.md
- /migration-docs/原型文件清单_20260409.md
- /migration-docs/01.原型-P0/crm-enterprise-list.html
- /migration-docs/01.原型-P0/crm-enterprise-detail.html
- /migration-docs/01.原型-P0/crm-opportunity-list.html
- /migration-docs/01.原型-P0/b-project-list.html
- /migration-docs/01.原型-P0/b-project-detail.html

---

## 一、方案背景

当前 CRM B端企业部分原型已覆盖企业、商机、项目、合同、招投标等页面，但原型中的部分业务归属与实际业务流程存在偏差，需要先统一业务口径，再进入正式开发。

本次确认后的业务主线为：

`企业档案 -> 新建商机 -> 商机阶段推进 -> 商机成交 -> 创建一个或多个项目 -> 项目阶段推进`

其中需要特别明确以下修正结论：

1. 招投标不是固定主流程，而是商机推进中的可选阶段能力
2. 商机必须有独立详情页，不能只停留在列表页和企业详情页摘要
3. 企业可能有多个商机、多个项目
4. 一个商机也可能关联多个项目
5. 公司关键人信息、内线信息属于商机上下文，不属于企业主档
6. 商机和项目的每个阶段都支持记录跟进，点击阶段后可查看该阶段的全部跟进信息

---

## 二、目标与范围

### 2.1 本次方案目标

本次方案要实现以下目标：

1. 明确 B端企业业务的页面主结构与职责边界
2. 明确商机阶段、项目阶段的状态机设计
3. 明确阶段推进规则与跟进记录沉淀方式
4. 明确企业、商机、项目之间的业务关系模型
5. 明确前后端接口拆分方式与权限点规划

### 2.2 本次方案范围

本次方案包含：

- 企业档案模块设计
- 商机模块设计
- 项目模块设计
- 合同模块定位
- 招投标模块定位
- 商机阶段设计
- 项目阶段设计
- 阶段跟进模型设计
- 页面清单、接口清单、权限清单

本次方案不包含：

- 最终高保真视觉稿重绘
- 合同审批流引擎的底层实现细节
- 招投标复杂评分体系设计
- 项目成本核算的完整财务方案

---

## 三、核心业务结论

### 3.1 业务主链

统一按以下主链设计：

1. 先建立企业档案
2. 在企业下新建商机
3. 商机在不同阶段内推进与跟进
4. 若商机需要投标，则进入招投标阶段处理
5. 商机赢单后，按实际交付拆分一个或多个项目
6. 项目进入交付阶段管理
7. 合同围绕商机成交与项目执行进行关联

### 3.2 业务对象职责边界

#### 企业档案

企业档案只负责承载企业主数据与企业级汇总，不承载商机私有作战信息。

应承载内容：

- 企业基础信息
- 企业联系人基础库
- 企业历史商机列表
- 企业项目列表
- 企业合同列表
- 企业合作统计

不应承载内容：

- 商机关键人策略
- 商机内线情报
- 某个具体商机的阶段推进细节

#### 商机

商机是 B端销售推进的核心对象。

商机负责：

- 阶段推进
- 阶段跟进
- 关键人维护
- 内线信息维护
- 报价与谈判管理
- 可选招投标处理
- 赢单后拆分项目

#### 项目

项目是商机成交后的交付管理对象。

项目负责：

- 项目立项
- 资源准备
- 交付执行
- 阶段验收
- 结项管理
- 项目阶段跟进

### 3.3 关键关系模型

业务关系按以下规则设计：

- 一个企业可以有多个商机
- 一个企业可以有多个项目
- 一个商机可以关联多个项目
- 一个项目也可以追溯来源商机

因此建议采用以下关系：

- `enterprise_customers` 与 `opportunities` 为 `1:N`
- `enterprise_customers` 与 `projects` 为 `1:N`
- `opportunities` 与 `projects` 为 `N:M`

建议新增中间关系表：

- `opportunity_project_relations`

---

## 四、页面结构方案

### 4.1 第一批核心页面

建议优先建设以下页面：

1. `/crm/enterprises` 企业档案列表
2. `/crm/enterprises/:id` 企业详情
3. `/crm/opportunities` 商机列表
4. `/crm/opportunities/:id` 商机详情
5. `/crm/projects` 项目列表
6. `/crm/projects/:id` 项目详情
7. `/crm/contracts` 合同列表
8. `/crm/contracts/:id` 合同详情

### 4.2 企业详情页面职责

企业详情页面建议包含：

- 企业头部信息
- 企业基础信息
- 企业联系人库
- 企业商机概览
- 企业项目概览
- 企业合同概览
- 企业合作统计
- 企业级跟进摘要

企业详情页面不放：

- 关键人信息
- 内线信息
- 商机阶段作战视图

### 4.3 商机详情页面职责

商机详情页是本方案新增的核心页面，建议包含：

- 商机头部信息
- 商机阶段进度条
- 当前阶段摘要
- 阶段跟进记录区
- 关键人信息
- 内线信息
- 报价与方案信息
- 招投标信息
- 关联项目列表
- 商机全量日志

### 4.4 项目详情页面职责

项目详情页建议包含：

- 项目头部信息
- 项目阶段进度条
- 阶段跟进记录区
- 交付计划
- 交付记录
- 关联合同
- 来源商机
- 项目团队
- 项目全量日志

---

## 五、商机阶段设计

### 5.1 商机阶段定义

建议商机阶段采用如下设计：

| 阶段编码 | 阶段名称 | 说明 |
|---------|---------|------|
| `initial_contact` | 初步接触 | 已识别机会，开始建立联系 |
| `requirement_analysis` | 需求确认 | 明确需求、预算、决策链路 |
| `proposal_quote` | 方案报价 | 提交方案、报价、交付建议 |
| `bidding` | 招投标 | 仅在需要投标时启用 |
| `commercial_negotiation` | 商务谈判 | 条款、价格、合作方式谈判 |
| `won` | 赢单 | 商机确认成交 |
| `lost` | 输单 | 商机终止，记录输单原因 |

### 5.2 商机阶段推进原则

#### 正常推进路径

默认推进路径：

`初步接触 -> 需求确认 -> 方案报价 -> 商务谈判 -> 赢单`

#### 含招投标路径

当商机需要招投标时：

`初步接触 -> 需求确认 -> 方案报价 -> 招投标 -> 商务谈判 -> 赢单`

#### 终止路径

商机可以在以下阶段直接转为输单：

- 初步接触
- 需求确认
- 方案报价
- 招投标
- 商务谈判

### 5.3 商机阶段推进规则

#### 初步接触 -> 需求确认

进入条件建议：

- 已确认企业主体
- 已建立基础联系
- 负责人明确

推进动作：

- 填写初访记录
- 指定负责人
- 建立下一步联系计划

#### 需求确认 -> 方案报价

进入条件建议：

- 需求范围基本明确
- 已知预算区间或采购方式
- 已识别决策链至少一部分

推进动作：

- 更新需求摘要
- 维护关键人信息
- 判断是否需要招投标

#### 方案报价 -> 招投标

进入条件建议：

- 明确客户采购流程要求招投标

推进动作：

- 启用招投标子区块
- 录入招标信息、投标信息、截止时间

#### 方案报价 -> 商务谈判

进入条件建议：

- 不需要招投标
- 已输出方案与报价
- 客户进入商务讨论

#### 招投标 -> 商务谈判

进入条件建议：

- 中标
- 或进入定标后的商务确认阶段

#### 商务谈判 -> 赢单

进入条件建议：

- 双方达成合作意向
- 确认金额、范围、合作方式
- 可以进入项目拆分或合同生成

#### 任意推进阶段 -> 输单

需要记录：

- 输单原因
- 竞争对手
- 是否可二次激活
- 复盘备注

### 5.4 商机阶段跟进设计

商机每个阶段都允许记录多条跟进。

页面交互建议：

1. 顶部展示商机阶段条
2. 点击某个阶段节点
3. 下方切换展示该阶段全部跟进记录
4. 当前阶段支持新增跟进

阶段跟进记录应至少包含：

- 跟进时间
- 跟进方式
- 跟进内容
- 下一步动作
- 附件
- 跟进人

### 5.5 商机关键人和内线设计

关键人信息、内线信息属于商机上下文，不属于企业主档。

建议设计为商机联系人关系表：

- `opportunity_id`
- `contact_id`
- `role_type`
- `influence_level`
- `attitude`
- `is_key_person`
- `is_inside_source`
- `intelligence_note`

这样同一个企业联系人在不同商机中可以拥有不同角色与情报属性。

---

## 六、项目阶段设计

### 6.1 项目阶段定义

建议项目阶段采用如下设计：

| 阶段编码 | 阶段名称 | 说明 |
|---------|---------|------|
| `project_init` | 项目立项 | 商机成交后，项目正式建立 |
| `preparation` | 启动准备 | 团队、计划、资源、排期准备 |
| `delivery_execution` | 交付执行 | 实际执行培训、服务、维保等 |
| `stage_acceptance` | 阶段验收 | 阶段性交付验收、结果确认 |
| `project_closure` | 项目结项 | 项目交付完成，进入结项 |
| `terminated` | 已终止 | 项目异常中止 |

### 6.2 项目阶段推进原则

标准推进路径：

`项目立项 -> 启动准备 -> 交付执行 -> 阶段验收 -> 项目结项`

终止路径：

- `项目立项 -> 已终止`
- `启动准备 -> 已终止`
- `交付执行 -> 已终止`
- `阶段验收 -> 已终止`

### 6.3 项目阶段推进规则

#### 项目立项 -> 启动准备

进入条件建议：

- 来源商机已赢单
- 项目目标明确
- 已指定项目负责人

推进动作：

- 建立项目基本信息
- 关联企业
- 关联来源商机
- 录入项目范围

#### 启动准备 -> 交付执行

进入条件建议：

- 团队成员明确
- 资源准备完成
- 基础排期可执行

推进动作：

- 建立交付计划
- 建立里程碑
- 建立交付物清单

#### 交付执行 -> 阶段验收

进入条件建议：

- 已完成当前批次主要交付
- 可进入客户确认或内部验收

推进动作：

- 记录实际交付结果
- 汇总阶段产出
- 准备验收材料

#### 阶段验收 -> 项目结项

进入条件建议：

- 客户确认或内部确认通过
- 未决问题已关闭或转后续维护

推进动作：

- 记录验收结果
- 生成结项总结
- 更新项目状态

### 6.4 项目阶段跟进设计

项目和商机一样，每个阶段都允许记录多条跟进。

页面交互建议：

1. 顶部展示项目阶段条
2. 点击某个阶段
3. 查看该阶段全部跟进记录
4. 在当前阶段新增跟进

适用场景：

- 交付推进说明
- 风险记录
- 客户反馈
- 验收问题
- 资源协调结果

---

## 七、阶段推进与跟进数据模型建议

### 7.1 跟进记录统一模型

建议对商机和项目采用统一的阶段跟进记录模型。

建议字段：

- `biz_type`：业务类型，建议值 `opportunity` / `project`
- `biz_id`：业务主键 ID
- `stage_code`：所属阶段编码
- `follow_way`：跟进方式
- `content`：跟进内容
- `next_action`：下一步动作
- `attachments`：附件列表
- `created_by`：跟进人
- `created_at`：跟进时间

### 7.2 阶段切换日志

除普通跟进外，建议额外记录阶段切换日志。

建议字段：

- `from_stage`
- `to_stage`
- `changed_by`
- `changed_at`
- `change_reason`

### 7.3 数据展示规则

页面应同时支持两种视图：

1. 全量时间线视图
2. 按阶段筛选视图

其中点击阶段节点时，默认切换为该阶段的跟进记录视图。

---

## 八、表结构设计建议

### 8.1 设计原则

本次 B端企业 CRM 表结构设计遵循以下原则：

1. 企业主档与商机私有作战信息分离
2. 商机与项目均采用阶段化模型，不将阶段信息散落在日志文本中
3. 需要支持“点击阶段查看该阶段跟进”，因此阶段编码必须结构化存储
4. 商机与项目按 `N:M` 设计，避免单外键导致后续拆分困难
5. 招投标作为商机下的业务子表，不单独强行嵌入商机主表
6. 权限、接口、页面均以这些实体关系为基础展开

### 8.2 既有表调整总览

本次建议对已有设计文档中的表进行如下处理：

| 表名 | 处理方式 | 说明 |
|------|---------|------|
| `enterprise_customers` | 继续使用并补字段 | 作为企业主档核心表 |
| `contacts` | 保留并收缩语义 | 仅保留企业联系人基础信息，不再承载商机角色语义 |
| `opportunities` | 继续使用并补字段 | 作为销售推进核心表 |
| `projects` | 继续使用并重定义阶段 | 作为成交后交付主表 |
| `contracts` | 继续使用并补字段 | 增强与商机、项目的关联表达 |
| `follow_records` | 继续使用但扩展字段 | 支持阶段维度跟进查询 |
| `service_projects` | 不作为本次主流程核心表 | 与 `projects` 语义重叠，建议后续兼容归并 |
| `bidding_library` | 继续保留 | 作为企业招标规律与线索沉淀库，不承载单次投标执行 |

### 8.3 企业主档表 `enterprise_customers`

#### 定位

企业主档核心表，用于承载企业静态信息、企业级汇总信息、企业级归属信息。

#### 建议字段

| 字段名 | 类型 | 是否必填 | 说明 |
|------|------|---------|------|
| id | BIGSERIAL | 是 | 主键 |
| legacy_id | BIGINT | 否 | 老系统企业ID |
| company_name | VARCHAR(200) | 是 | 企业名称 |
| unified_social_credit_code | VARCHAR(50) | 否 | 统一社会信用代码 |
| industry | VARCHAR(100) | 否 | 行业 |
| company_size | VARCHAR(50) | 否 | 企业规模 |
| annual_revenue | DECIMAL(15,2) | 否 | 年营业额 |
| province | VARCHAR(50) | 否 | 省份 |
| city | VARCHAR(50) | 否 | 城市 |
| address | VARCHAR(500) | 否 | 详细地址 |
| website | VARCHAR(200) | 否 | 企业官网 |
| customer_level | VARCHAR(20) | 否 | 客户等级，A/B/C/D |
| lifecycle_stage | VARCHAR(50) | 否 | 生命周期阶段 |
| owner_id | BIGINT | 否 | 企业负责人 |
| primary_contact_id | BIGINT | 否 | 主要联系人ID |
| certifications | JSONB | 否 | 企业资质列表 |
| service_demands | JSONB | 否 | 企业服务需求摘要 |
| outsourcing_needs | JSONB | 否 | 外包需求摘要 |
| customer_value_score | DECIMAL(5,2) | 否 | 当前价值评分 |
| potential_value_score | DECIMAL(5,2) | 否 | 潜在价值评分 |
| active_contracts | INTEGER | 是 | 有效合同数 |
| total_contract_value | DECIMAL(15,2) | 是 | 合同总金额 |
| active_projects | INTEGER | 是 | 在执行项目数 |
| total_trainees | INTEGER | 是 | 累计培训人数 |
| status | VARCHAR(20) | 是 | 状态 |
| remark | TEXT | 否 | 备注 |
| created_at | TIMESTAMP | 是 | 创建时间 |
| updated_at | TIMESTAMP | 是 | 更新时间 |
| deleted_at | TIMESTAMP | 否 | 删除时间 |

#### 相对原设计的改动

在现有设计基础上建议补充：

- `website`
- `customer_level`
- `lifecycle_stage`
- `owner_id`
- `total_trainees`
- `remark`

说明：

- 企业表保留汇总值，不承载商机关键人、内线等动态销售策略信息

### 8.4 企业联系人表 `contacts`

#### 定位

企业联系人基础库，仅承载联系人本身资料，不再承载商机语义。

#### 建议字段

| 字段名 | 类型 | 是否必填 | 说明 |
|------|------|---------|------|
| id | BIGSERIAL | 是 | 主键 |
| enterprise_id | BIGINT | 是 | 所属企业 |
| name | VARCHAR(100) | 是 | 姓名 |
| position | VARCHAR(100) | 否 | 职位 |
| department | VARCHAR(100) | 否 | 部门 |
| phone | VARCHAR(50) | 否 | 手机/电话 |
| email | VARCHAR(100) | 否 | 邮箱 |
| wechat | VARCHAR(100) | 否 | 微信 |
| communication_preference | VARCHAR(50) | 否 | 沟通偏好 |
| is_primary | BOOLEAN | 是 | 是否主要联系人 |
| last_contact_time | TIMESTAMP | 否 | 最近联系时间 |
| contact_frequency | INTEGER | 是 | 联系频次 |
| remark | TEXT | 否 | 备注 |
| created_at | TIMESTAMP | 是 | 创建时间 |
| updated_at | TIMESTAMP | 是 | 更新时间 |
| deleted_at | TIMESTAMP | 否 | 删除时间 |

#### 相对原设计的改动

建议将以下字段从 `contacts` 主表中移出，下沉到商机关联表：

- `role_type`
- `influence_level`
- `attitude`
- `relationship_level`

原因：

- 这些字段随商机变化，不属于联系人静态属性
- 同一个联系人在不同商机中可能扮演不同角色

### 8.5 商机主表 `opportunities`

#### 定位

商机主表是销售推进核心表，承载销售目标、阶段、金额、负责人和成交结果。

#### 建议字段

| 字段名 | 类型 | 是否必填 | 说明 |
|------|------|---------|------|
| id | BIGSERIAL | 是 | 主键 |
| legacy_id | BIGINT | 否 | 老系统商机ID |
| opportunity_name | VARCHAR(200) | 是 | 商机名称 |
| enterprise_id | BIGINT | 是 | 所属企业 |
| customer_id | BIGINT | 否 | 关联客户ID |
| owner_id | BIGINT | 是 | 负责人 |
| source | VARCHAR(100) | 否 | 商机来源 |
| opportunity_type | VARCHAR(50) | 否 | 商机类型 |
| certificate_type | VARCHAR(100) | 否 | 证书/服务方向 |
| estimated_amount | DECIMAL(15,2) | 否 | 预计金额 |
| quote_amount | DECIMAL(15,2) | 否 | 当前报价金额 |
| estimated_people | INTEGER | 否 | 预计人数 |
| probability | INTEGER | 否 | 成交概率 |
| stage | VARCHAR(50) | 是 | 当前阶段编码 |
| stage_status | VARCHAR(20) | 是 | 阶段状态，active/completed/closed |
| current_stage_entered_at | TIMESTAMP | 否 | 当前阶段进入时间 |
| expected_close_date | DATE | 否 | 预计成交日期 |
| need_bidding | BOOLEAN | 是 | 是否需要招投标 |
| bidding_status | VARCHAR(50) | 否 | 招投标状态 |
| status | VARCHAR(50) | 是 | 商机状态，active/won/lost/closed |
| win_at | TIMESTAMP | 否 | 赢单时间 |
| lost_at | TIMESTAMP | 否 | 输单时间 |
| lost_reason | TEXT | 否 | 输单原因 |
| competitor_name | VARCHAR(200) | 否 | 竞争对手 |
| reactivatable | BOOLEAN | 是 | 是否可再次激活 |
| last_follow_time | TIMESTAMP | 否 | 最近跟进时间 |
| next_follow_time | TIMESTAMP | 否 | 下次跟进时间 |
| remark | TEXT | 否 | 备注 |
| created_at | TIMESTAMP | 是 | 创建时间 |
| updated_at | TIMESTAMP | 是 | 更新时间 |
| deleted_at | TIMESTAMP | 否 | 删除时间 |

#### 相对原设计的改动

建议改动如下：

- 删除单一 `project_id` 绑定思路，改由关系表维护商机与项目的多对多关系
- 增加 `quote_amount`
- 增加 `stage_status`
- 增加 `current_stage_entered_at`
- 增加 `need_bidding`
- 增加 `bidding_status`
- 增加 `win_at`
- 增加 `lost_at`
- 增加 `lost_reason`
- 增加 `competitor_name`
- 增加 `reactivatable`
- 增加 `last_follow_time`
- 增加 `next_follow_time`

### 8.6 项目主表 `projects`

#### 定位

项目主表是成交后交付核心表，统一承载立项、执行、验收、结项。

#### 建议字段

| 字段名 | 类型 | 是否必填 | 说明 |
|------|------|---------|------|
| id | BIGSERIAL | 是 | 主键 |
| project_name | VARCHAR(200) | 是 | 项目名称 |
| project_code | VARCHAR(50) | 否 | 项目编码 |
| enterprise_id | BIGINT | 是 | 所属企业 |
| owner_id | BIGINT | 是 | 项目负责人 |
| project_type | VARCHAR(50) | 是 | 项目类型 |
| project_stage | VARCHAR(50) | 是 | 当前阶段编码 |
| stage_status | VARCHAR(20) | 是 | 阶段状态 |
| current_stage_entered_at | TIMESTAMP | 否 | 当前阶段进入时间 |
| status | VARCHAR(50) | 是 | 项目状态 |
| estimated_amount | DECIMAL(15,2) | 否 | 预计金额 |
| actual_amount | DECIMAL(15,2) | 否 | 实际金额 |
| service_types | VARCHAR(100)[] | 否 | 服务类型数组 |
| estimated_people | INTEGER | 否 | 预计人数 |
| actual_people | INTEGER | 否 | 实际人数 |
| estimated_period | VARCHAR(100) | 否 | 预计周期 |
| start_date | DATE | 否 | 项目开始日期 |
| planned_end_date | DATE | 否 | 计划结束日期 |
| actual_end_date | DATE | 否 | 实际结束日期 |
| progress_percentage | DECIMAL(5,2) | 是 | 进度百分比 |
| budget | DECIMAL(15,2) | 否 | 项目预算 |
| actual_cost | DECIMAL(15,2) | 否 | 实际成本 |
| profit | DECIMAL(15,2) | 否 | 项目利润 |
| profit_rate | DECIMAL(5,2) | 否 | 利润率 |
| team_members | BIGINT[] | 否 | 团队成员数组 |
| milestones | JSONB | 否 | 里程碑列表 |
| deliverables | JSONB | 否 | 交付物列表 |
| closure_summary | TEXT | 否 | 结项总结 |
| description | TEXT | 否 | 项目描述 |
| created_at | TIMESTAMP | 是 | 创建时间 |
| updated_at | TIMESTAMP | 是 | 更新时间 |

#### 项目阶段编码调整

原设计中的阶段值：

- `opportunity`
- `bidding`
- `contract_signed`
- `delivery`
- `completed`
- `terminated`

建议改为：

- `project_init`
- `preparation`
- `delivery_execution`
- `stage_acceptance`
- `project_closure`
- `terminated`

原因：

- 项目阶段应只描述项目执行状态，不再混入商机、招投标、签约阶段语义

#### 相对原设计的改动

建议补充：

- `stage_status`
- `current_stage_entered_at`
- `actual_amount`
- `actual_people`
- `milestones`
- `closure_summary`
- `profit`
- `profit_rate`

### 8.7 合同表 `contracts`

#### 定位

合同表继续作为合同主数据表，但需增强与商机、项目执行的关系表达。

#### 建议字段

| 字段名 | 类型 | 是否必填 | 说明 |
|------|------|---------|------|
| id | BIGSERIAL | 是 | 主键 |
| legacy_id | BIGINT | 否 | 老系统合同ID |
| contract_no | VARCHAR(100) | 是 | 合同编号 |
| contract_name | VARCHAR(200) | 是 | 合同名称 |
| contract_type | VARCHAR(50) | 是 | 合同类型 |
| customer_id | BIGINT | 否 | 客户ID |
| enterprise_id | BIGINT | 是 | 企业ID |
| opportunity_id | BIGINT | 否 | 来源商机ID |
| project_id | BIGINT | 否 | 主关联项目ID |
| owner_id | BIGINT | 否 | 负责人 |
| certificate_type | VARCHAR(100) | 否 | 服务/证书类型 |
| total_amount | DECIMAL(15,2) | 是 | 合同总金额 |
| paid_amount | DECIMAL(15,2) | 是 | 已收金额 |
| currency | VARCHAR(10) | 是 | 币种 |
| start_date | DATE | 是 | 开始日期 |
| end_date | DATE | 是 | 结束日期 |
| auto_renew | BOOLEAN | 是 | 是否自动续签 |
| status | VARCHAR(50) | 是 | 合同状态 |
| approval_workflow_id | BIGINT | 否 | 审批流程ID |
| current_approver_id | BIGINT | 否 | 当前审批人 |
| approval_history | JSONB | 否 | 审批历史 |
| terms | JSONB | 否 | 合同条款 |
| payment_plan | JSONB | 否 | 付款计划 |
| delivery_plan | JSONB | 否 | 交付计划 |
| attachments | JSONB | 否 | 附件 |
| remark | TEXT | 否 | 备注 |
| created_at | TIMESTAMP | 是 | 创建时间 |
| updated_at | TIMESTAMP | 是 | 更新时间 |
| deleted_at | TIMESTAMP | 否 | 删除时间 |

#### 相对原设计的改动

建议补充：

- `opportunity_id`
- `payment_plan`
- `delivery_plan`

说明：

- 如果后续出现“一份合同覆盖多个项目”的场景，再补 `contract_project_relations` 关系表

### 8.8 阶段跟进表 `follow_records`

#### 定位

继续沿用 `follow_records`，但必须升级为可支持阶段化查询的统一跟进表。

#### 建议字段

| 字段名 | 类型 | 是否必填 | 说明 |
|------|------|---------|------|
| id | BIGSERIAL | 是 | 主键 |
| biz_type | VARCHAR(50) | 是 | 业务类型，lead/customer/opportunity/project/requirement |
| biz_id | BIGINT | 是 | 业务主键ID |
| stage_code | VARCHAR(50) | 否 | 所属阶段编码 |
| record_type | VARCHAR(20) | 是 | normal/stage_change/system |
| follow_way | VARCHAR(50) | 否 | 跟进方式 |
| content | TEXT | 是 | 跟进内容 |
| next_action | TEXT | 否 | 下一步动作 |
| next_follow_time | TIMESTAMP | 否 | 下次跟进时间 |
| attachments | JSONB | 否 | 附件 |
| from_stage | VARCHAR(50) | 否 | 原阶段 |
| to_stage | VARCHAR(50) | 否 | 新阶段 |
| created_by | BIGINT | 是 | 创建人 |
| created_at | TIMESTAMP | 是 | 创建时间 |

#### 相对原设计的改动

建议将原字段语义：

- `follow_type` -> 调整为 `biz_type`
- `related_id` -> 调整为 `biz_id`

并新增：

- `stage_code`
- `record_type`
- `next_action`
- `from_stage`
- `to_stage`

说明：

- 这样才能稳定支持“点击阶段只看该阶段跟进”
- 阶段切换也可复用同一张表记录

### 8.9 新增商机关联人表 `opportunity_contacts`

#### 定位

用于维护商机级关键人、影响者、内线、态度等动态信息。

#### 建议字段

| 字段名 | 类型 | 是否必填 | 说明 |
|------|------|---------|------|
| id | BIGSERIAL | 是 | 主键 |
| opportunity_id | BIGINT | 是 | 商机ID |
| contact_id | BIGINT | 是 | 企业联系人ID |
| role_type | VARCHAR(50) | 否 | 决策者/影响者/使用者/把关者 |
| influence_level | VARCHAR(20) | 否 | 影响力等级 |
| attitude | VARCHAR(20) | 否 | 态度倾向 |
| relationship_level | VARCHAR(20) | 否 | 关系评级 |
| is_key_person | BOOLEAN | 是 | 是否关键人 |
| is_inside_source | BOOLEAN | 是 | 是否内线 |
| intelligence_note | TEXT | 否 | 情报备注 |
| last_contact_time | TIMESTAMP | 否 | 最近联系时间 |
| created_at | TIMESTAMP | 是 | 创建时间 |
| updated_at | TIMESTAMP | 是 | 更新时间 |

#### 索引建议

- INDEX `(opportunity_id)`
- INDEX `(contact_id)`
- INDEX `(opportunity_id, is_key_person)`
- INDEX `(opportunity_id, is_inside_source)`

### 8.10 新增商机项目关系表 `opportunity_project_relations`

#### 定位

用于表达一个商机拆分多个项目，或一个项目追溯来源商机的关系。

#### 建议字段

| 字段名 | 类型 | 是否必填 | 说明 |
|------|------|---------|------|
| id | BIGSERIAL | 是 | 主键 |
| opportunity_id | BIGINT | 是 | 商机ID |
| project_id | BIGINT | 是 | 项目ID |
| relation_type | VARCHAR(50) | 否 | 主项目/拆分项目/补充项目 |
| remark | TEXT | 否 | 备注 |
| created_at | TIMESTAMP | 是 | 创建时间 |

#### 约束建议

- UNIQUE `(opportunity_id, project_id)`

### 8.11 新增商机招投标表 `opportunity_biddings`

#### 定位

用于承载单个商机下的实际招投标执行信息。

#### 建议字段

| 字段名 | 类型 | 是否必填 | 说明 |
|------|------|---------|------|
| id | BIGSERIAL | 是 | 主键 |
| opportunity_id | BIGINT | 是 | 商机ID |
| bidding_no | VARCHAR(100) | 否 | 招投标编号 |
| bidding_title | VARCHAR(200) | 是 | 标的名称 |
| bidding_type | VARCHAR(50) | 否 | 招标方式 |
| publish_date | DATE | 否 | 发布时间 |
| deadline_date | DATE | 否 | 截止时间 |
| estimated_budget | DECIMAL(15,2) | 否 | 预算金额 |
| bid_amount | DECIMAL(15,2) | 否 | 投标金额 |
| status | VARCHAR(50) | 是 | 已报名/投标中/已中标/未中标/放弃 |
| result_date | DATE | 否 | 结果日期 |
| competitor_info | JSONB | 否 | 竞对信息 |
| attachments | JSONB | 否 | 附件 |
| remark | TEXT | 否 | 备注 |
| created_at | TIMESTAMP | 是 | 创建时间 |
| updated_at | TIMESTAMP | 是 | 更新时间 |

#### 与 `bidding_library` 的区别

- `opportunity_biddings`：记录某个商机的单次投标执行
- `bidding_library`：沉淀某企业历史招标规律和招标机会知识库

### 8.12 关于 `service_projects` 的处理建议

当前文档中已有 `service_projects` 表，与 `projects` 语义高度重叠。

本次建议：

1. 新 B端主流程统一以 `projects` 为主表
2. `service_projects` 暂不继续扩展为主业务表
3. 如已有历史兼容需求，可作为旧结构兼容层保留
4. 后续若无兼容诉求，建议逐步归并到 `projects`

---

## 九、接口规划建议

### 9.1 接口收敛原则

接口设计遵循以下原则：

1. 同一类业务能力只保留一个主动作接口，不因入口页面不同重复定义
2. 上下文差异通过请求参数表达，不单独复制一套接口
3. 阶段结果变化优先通过统一的阶段变更接口表达，不单独拆“赢单/输单/关闭”等平级动作接口
4. 审批类操作优先使用统一审核动作，不拆成多个语义相近接口

示例：

- 从企业详情创建商机，仍使用 `POST /api/crm/opportunities`，由请求体传入 `enterprise_id`
- 从商机详情创建项目，仍使用 `POST /api/crm/projects`，由请求体传入 `source_opportunity_id`
- 商机赢单、输单统一通过 `change-stage` 完成
- 合同同意、驳回统一通过 `review` 完成

### 9.2 企业档案

- `GET /api/crm/enterprises`
- `POST /api/crm/enterprises`
- `GET /api/crm/enterprises/{id}`
- `PUT /api/crm/enterprises/{id}`
- `GET /api/crm/enterprises/{id}/contacts`
- `GET /api/crm/enterprises/{id}/opportunities`
- `GET /api/crm/enterprises/{id}/projects`
- `GET /api/crm/enterprises/{id}/contracts`
- `GET /api/crm/enterprises/{id}/stats`

说明：

- 在企业详情中点击“新建商机”时，直接调用 `POST /api/crm/opportunities`
- 请求体中传入 `enterprise_id`

### 9.3 商机

- `GET /api/crm/opportunities`
- `POST /api/crm/opportunities`
- `GET /api/crm/opportunities/{id}`
- `PUT /api/crm/opportunities/{id}`
- `POST /api/crm/opportunities/{id}/change-stage`
- `GET /api/crm/opportunities/{id}/stage-records`
- `POST /api/crm/opportunities/{id}/stage-records`
- `GET /api/crm/opportunities/{id}/contacts`
- `POST /api/crm/opportunities/{id}/contacts`
- `PUT /api/crm/opportunity-contacts/{id}`

说明：

- 商机赢单、输单均通过 `POST /api/crm/opportunities/{id}/change-stage` 实现
- 请求体中传入目标阶段，如 `won`、`lost`
- 从商机详情中创建项目时，直接调用 `POST /api/crm/projects`
- 请求体中传入 `source_opportunity_id`

### 9.4 项目

- `GET /api/crm/projects`
- `POST /api/crm/projects`
- `GET /api/crm/projects/{id}`
- `PUT /api/crm/projects/{id}`
- `POST /api/crm/projects/{id}/change-stage`
- `GET /api/crm/projects/{id}/stage-records`
- `POST /api/crm/projects/{id}/stage-records`
- `GET /api/crm/projects/{id}/contracts`
- `POST /api/crm/projects/{id}/bind-contract`
- `GET /api/crm/projects/{id}/opportunities`

### 9.5 合同

- `GET /api/crm/contracts`
- `POST /api/crm/contracts`
- `GET /api/crm/contracts/{id}`
- `PUT /api/crm/contracts/{id}`
- `POST /api/crm/contracts/{id}/submit-approval`
- `POST /api/crm/contracts/{id}/review`

说明：

- 合同审批通过、驳回、转交等动作统一通过 `review` 处理
- 请求体中通过 `action` 区分，如 `approve`、`reject`、`transfer`

### 9.6 招投标

招投标建议定位为商机下的可选能力：

- `GET /api/crm/opportunities/{id}/bidding`
- `POST /api/crm/opportunities/{id}/bidding`
- `PUT /api/crm/opportunities/{id}/bidding`

如果后续需要独立汇总页，再补充：

- `GET /api/crm/biddings`
- `GET /api/crm/bidding-library`

---

## 十、权限规划建议

### 10.1 权限收敛原则

权限设计遵循以下原则：

1. 同一类能力只保留一个权限点，不因入口不同重复定义
2. 上下文入口不单独生成权限名，仍复用目标资源自身权限
3. 阶段结果变化统一归并到“阶段变更”权限
4. 审批同意、驳回、转交统一归并到“审核”权限

示例：

- 不再单独保留 `crm:enterprise:create-opportunity`，统一使用 `crm:opportunity:create`
- 不再单独保留 `crm:opportunity:create-project`，统一使用 `crm:project:create`
- 不再拆分 `crm:opportunity:win`、`crm:opportunity:lose`，统一使用 `crm:opportunity:change-stage`
- 不再拆分合同审批通过/驳回权限，统一使用 `crm:contract:review`

### 10.2 菜单权限

- `crm:enterprise`
- `crm:opportunity`
- `crm:project`
- `crm:contract`
- `crm:bidding`

### 10.3 企业档案按钮权限

- `crm:enterprise:create`
- `crm:enterprise:update`
- `crm:enterprise:delete`
- `crm:enterprise:export`
- `crm:enterprise:contact:create`
- `crm:enterprise:contact:update`
- `crm:enterprise:contact:delete`

### 10.4 商机按钮权限

- `crm:opportunity:create`
- `crm:opportunity:update`
- `crm:opportunity:delete`
- `crm:opportunity:follow`
- `crm:opportunity:change-stage`
- `crm:opportunity:view-stage-records`
- `crm:opportunity:manage-contacts`
- `crm:opportunity:manage-insider`
- `crm:opportunity:bidding`

### 10.5 项目按钮权限

- `crm:project:create`
- `crm:project:update`
- `crm:project:delete`
- `crm:project:follow`
- `crm:project:change-stage`
- `crm:project:view-stage-records`
- `crm:project:delivery`
- `crm:project:bind-contract`

### 10.6 合同按钮权限

- `crm:contract:create`
- `crm:contract:update`
- `crm:contract:delete`
- `crm:contract:review`
- `crm:contract:download`

---

## 十一、开发顺序建议

建议按以下顺序推进：

1. 企业档案列表与企业详情
2. 商机列表
3. 商机详情
4. 项目列表与项目详情
5. 合同模块
6. 招投标汇总能力

其中最优先需要补的是：

- 商机详情页
- 商机阶段推进能力
- 商机阶段跟进能力
- 项目阶段跟进能力

---

## 十二、最终实施结论

本次 B端企业 CRM 应按“企业是主档、商机是销售核心、项目是交付核心、招投标是商机可选能力”的原则建设。

后续开发中必须坚持以下约束：

1. 企业主档不承载商机私有作战信息
2. 商机必须有独立详情页
3. 关键人和内线归属商机而不是企业
4. 商机与项目都采用阶段化推进
5. 每个阶段都允许沉淀独立跟进记录
6. 阶段点击后必须能查看该阶段全部跟进信息
7. 新增功能时同步补齐权限中心菜单与按钮权限

按此方案推进后，B端企业业务链路会比现有原型更贴近真实销售和交付流程，也更利于后端建模、前端页面拆分和后续权限控制。
