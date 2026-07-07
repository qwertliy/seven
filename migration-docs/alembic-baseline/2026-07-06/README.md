# Alembic clean baseline 执行方案

## 当前状态

- 基线候选库：`jh_edu_dev`
- 当前版本记录：`20260521_0047`、`20260523_0050`、`20260604_0084`、`20260702_0124`
- 当前 public 表数量：178
- 当前 public view 数量：0
- 相对 `2026-07-03` 上版基线，新增表：`education_booking_records`

## 结论

当前库已经可以作为新的 clean baseline 候选，但正式落地前仍建议再做一次生产库 schema 对比确认。

## 已生成文件

- `jh_edu_dev_schema.sql`：原始 schema-only 导出，保留 `alembic_version`
- `baseline_schema_raw.sql`：排除 `alembic_version` 后的 schema-only 导出
- `baseline_schema.sql`：可作为 baseline 草稿的纯 SQL

## 推荐执行顺序

### 1. 冻结迁移

停止继续新增 Alembic migration 文件，直到 baseline 切换完成。

### 2. 归档旧迁移

将 `backend/alembic/versions/*.py` 整体归档到：

`migration-docs/alembic-archive/2026-07-06/`

不要删除原始归档文件，保留审计追溯。

### 3. 新建 baseline migration

新建一个唯一 revision 的 baseline 文件，例如：

- `backend/alembic/clean_versions/20260706_0001_clean_baseline.py`

要求：

- `down_revision = None`
- 迁移内容只包含当前库完整结构
- 不再引用任何旧 revision 链
- Alembic 只扫描 `backend/alembic/clean_versions/`，历史迁移不再参与解析

### 4. 生产库切换

生产库先备份，然后只做 stamp：

```bash
alembic stamp 20260706_0001
```

不要在生产库重新执行 baseline 的建表 SQL。

### 5. 空库验证

对新环境或空库执行：

```bash
alembic upgrade head
seed_initial_data
```

### 6. 生产备份库验证

恢复一个生产备份库后验证：

```bash
alembic stamp 20260706_0001
alembic upgrade head
seed_initial_data
```

并校验：

- `alembic_version`
- 核心表数量
- 菜单权限
- 审批定义
- 中文 comment

## 这次基线的关键差异

- `education_booking_records` 新增
- 表注释：`教务预约记录表`
- 这是当前库相对上版草稿的唯一结构差异

## 后续规则

- 所有新迁移从 `20260706_0001` 往后写
- 发布分支只允许一个 head
- 并行开发允许多 head，但发布前必须 merge 收敛
- 禁止重复 revision id
- 本地测试环境可直接使用 `backend/.env.test` 指向 `jh_edu_test`，启动前先设置 `APP_ENV=test`
