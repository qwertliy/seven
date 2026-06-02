# 考试时间双字段展示与维护方案

## 背景

消防设施操作员生命周期的考试时间确认阶段需要同时展示两类时间：

- 预选时间：学员或鉴定站预选的考试时间，对应 `preselectedExamTime` / `preselected_exam_time`。
- 准考证时间：准考证上的最终考试时间，对应 `admissionExamTime` / `admission_exam_time`。

业务口径为最终以准考证时间为准；没有准考证时间时，才降级使用预选时间。老数据迁移时应将旧考试时间同时写入预选时间和准考证时间，保证历史记录展示一致。

## 当前现状

- 后端 `education_exam_arrangements` 已具备 `preselected_exam_time`、`admission_exam_time`、`time_mismatch`、`admission_ticket_no` 字段。
- 生命周期列表接口已经返回 `preselectedExamTime`、`admissionExamTime`、`timeMismatch`。
- 考试详情接口已经在考试记录中返回 `preselectedExamTime`、`admissionExamTime`。
- 后端已有维护接口：`PUT /api/admin/education/lifecycle/fire-operator/students/{order_id}/exam-arrangements`，已接入权限 `education:lifecycle:fire-operator:exam-time:update` 和操作日志。
- 前端考试时间确认列表目前只展示“最新考试时间”，详情抽屉也将两个时间合并为一个“考试时间”标签，未满足双字段展示要求。
- 前端“维护时间”按钮当前仍执行生命周期推进逻辑，未接入已有考试安排维护接口。
- 老考试迁移脚本当前主要写入 `admission_exam_time`，需要同步补写 `preselected_exam_time`。

## 实施方案

1. 生命周期考试时间确认阶段列表
   - 仅在 `EXAM_TIME_CONFIRMING` 阶段展示“预选时间”“准考证时间”“最终考试时间”。
   - “最终考试时间”取 `admissionExamTime || preselectedExamTime || latestExamTime`。
   - 当 `preselectedExamTime` 和 `admissionExamTime` 不一致时，展示“时间变更”标记，并提示最终以准考证时间为准。

2. 维护时间弹窗
   - 将“维护时间”按钮改为打开表单弹窗。
   - 表单字段包括预选时间、准考证时间、准考证号、考点、地址、备注。
   - 保存调用已有后端 PUT 接口。
   - 按权限 `education:lifecycle:fire-operator:exam-time:update` 控制按钮展示。

3. 考试详情抽屉
   - 考试记录头部拆分展示预选时间、准考证时间。
   - 准考证时间存在时展示“最终时间”标记。
   - 两个时间不一致时展示提示标签，避免只看到合并后的时间。

4. 老数据迁移
   - 旧系统考试时间迁移时同时写入 `preselected_exam_time` 和 `admission_exam_time`。
   - 已存在历史数据可后续执行一次性 SQL 修复：当 `preselected_exam_time IS NULL AND admission_exam_time IS NOT NULL` 时回填。

5. 验证
   - 前端运行轻量检查，优先使用改动范围内的类型/构建检查。
   - 手工确认考试时间确认阶段列表、详情抽屉、维护弹窗保存后的刷新效果。
