# 本次修改总结

## 1. 功能点

- 新增 AI 消息管理页面下的定时任务管理能力
- 支持手机通话、短信、微信语音、面谈拜访的本地同步展示
- 后端新增 AI 消息同步执行日志表和运行记录查询
- 启动时接入 AI 消息定时调度器，默认按 30 分钟扫描执行
- 补齐相关权限中心权限点和数据库中文注释

## 2. 涉及文件

- `backend/app/core/app.py`
- `backend/app/core/config.py`
- `backend/app/services/bootstrap.py`
- `backend/app/services/ai_phone_messages.py`
- `backend/app/api/admin/ai_phone_messages.py`
- `backend/app/db/comments.py`
- `backend/alembic/versions/20260514_0044_add_ai_phone_sync_run_logs.py`
- `frontend/src/pages/aiPhone/AiMessageManagementPage/index.tsx`
- `frontend/src/api/aiPhone.ts`
- `rb_local/doc/AI消息定时任务管理开发方案.md`

## 3. 主要逻辑

- 任务配置使用 `handler_key` 绑定固定执行器
- 调度器在应用启动时创建后台循环，按配置间隔扫描到期任务
- 每次执行创建 run 记录，并按 stage 写入 run log
- 同步数据全部落本地库，列表页只查询本地数据
- 通话详情在列表基础上按需补充通话文本和 AI 洞察

## 4. API 变更

- 新增 `GET /api/admin/ai-phone/messages/sync-jobs/{job_id}`
- 新增 `GET /api/admin/ai-phone/messages/sync-jobs/{job_id}/runs`
- 新增 `GET /api/admin/ai-phone/messages/sync-runs/{run_id}/logs`
- `POST /api/admin/ai-phone/messages/sync-jobs`
- `PUT /api/admin/ai-phone/messages/sync-jobs/{job_id}`
- `POST /api/admin/ai-phone/messages/sync-jobs/{job_id}/run`

## 5. 验证

- `python -m py_compile ...` 通过
- `npm.cmd run typecheck` 通过
- `python -m pytest backend/tests/test_model_comments.py` 通过
