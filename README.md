# JH Edu

## 项目简介

本项目是按照第一阶段实施方案搭建的新系统基础工程，当前已包含以下模块：

- backend：FastAPI 统一权限中心与基础后端服务
- frontend：React + Vite + Bootstrap 5 管理后台前端
- gateway：Nginx 统一入口网关
- sync-service：数据同步服务骨架
- migration-docs：原型与迁移相关文档
- project-plan：项目计划与实施方案

当前已完成的核心闭环包括：

- 登录认证
- 刷新 Token
- 退出登录
- 用户 CRUD
- 角色 CRUD
- 权限 CRUD
- PostgreSQL 核心表落库
- 前端基础后台框架（后续按 `/migration-docs/01.原型-P0/` 原型图持续还原）
- 网关反向代理配置

## 目录结构

```text
jh-edu/
├── backend/
├── frontend/
├── gateway/
├── sync-service/
├── migration-docs/
├── project-plan/
└── .env.example
```

## 环境要求

建议本地具备以下运行环境：

- Python 3.12+
- Node.js 20+
- PostgreSQL 16+
- Redis 7+
- Nginx 1.27+
- uv

当前项目在本机已验证可用的关键命令包括：

- Python：`python3`
- Node：`node`
- PostgreSQL：`psql`
- Redis：`redis-server` / `redis-cli`
- Nginx：`nginx`

## 数据库配置

当前协同开发数据库使用：

- 连接用户：`mazhaolin`
- 数据库名：`jh_edu_test`
- 连接方式：`psql -U mazhaolin -d postgres`

如需手动创建数据库：

```bash
psql -U mazhaolin -d postgres -c "CREATE DATABASE jh_edu;"
```

项目默认连接串：

```text
postgresql+psycopg://mazhaolin:postgres123456@47.109.153.40:5432/jh_edu_test
```

## 环境变量

根目录已提供统一模板：

- [.env.example](jh-edu/.env.example)

后端单独模板：

- [.env.example](jh-edu/backend/.env.example)

前端单独模板：

- [.env.example](jh-edu/frontend/.env.example)

当前本地关键配置为：

- PostgreSQL：`jh_edu`
- Redis：`redis://127.0.0.1:6379/0`
- 后端：`http://127.0.0.1:8000`
- 网关：`http://127.0.0.1:8080`
- 前端默认开发端口：`5173`

## 后端运行

后端目录：

- [backend](jh-edu/backend)

### 1. 创建虚拟环境并安装依赖

```bash
cd backend
uv venv
. .venv/bin/activate
uv pip install -e '.[dev]'
```

### 2. 执行数据库迁移

```bash
cd backend
. .venv/bin/activate
alembic upgrade head
```

### 3. 初始化种子数据

```bash
cd backend
. .venv/bin/activate
python -c "from app.db.session import SessionLocal; from app.services.bootstrap import seed_initial_data; db = SessionLocal(); seed_initial_data(db); db.close()"
```

### 4. 启动后端服务

```bash
cd backend
. .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 5. 后端健康检查

```bash
curl http://127.0.0.1:8000/health
```

## 前端运行

前端目录：

- [frontend](jh-edu/frontend)

### 1. 安装依赖

```bash
cd frontend
npm install
```

### 2. 启动开发服务

```bash
cd frontend
npm run dev
```

如需固定端口启动：

```bash
cd frontend
npm run dev -- --host 0.0.0.0 --port 5173
```

### 3. 前端构建

```bash
cd frontend
npm run build
```

### 4. 前端代码检查

```bash
cd frontend
npm run lint
```

## 网关运行

网关配置文件：

- [nginx.conf](jh-edu/gateway/nginx.conf)

当前网关规则：

- `/api/auth/*` → 后端认证与权限中心
- `/api/v2/*` → 新系统后端
- `/api/suffix/*` → 老系统预留入口
- `/` → 前端开发服务

### 1. 启动 Nginx

```bash
cd gateway
nginx -p jh-edu/gateway -c nginx.conf
```

### 2. 验证网关

```bash
curl -I http://127.0.0.1:8080/
```

### 3. 停止 Nginx

```bash
nginx -p jh-edu/gateway -c nginx.conf -s stop
```

## Redis 运行

项目当前已接入 Redis 配置，默认地址：

```text
redis://127.0.0.1:6379/0
```

如本地未启动 Redis，可使用：

```bash
redis-server
```

验证方式：

```bash
redis-cli ping
```

期望输出：

```text
PONG
```

## 数据同步服务运行

同步服务目录：

- [sync-service](jh-edu/sync-service)

当前为第一阶段同步骨架，已提供映射计划输出入口。

### 1. 安装依赖

```bash
cd sync-service
uv venv
. .venv/bin/activate
uv pip install -e .
```

### 2. 运行同步骨架程序

```bash
cd sync-service
. .venv/bin/activate
python app/main.py
```

## 推荐启动顺序

建议按以下顺序启动：

1. PostgreSQL
2. Redis
3. backend
4. frontend
5. gateway

## 默认登录账号

当前初始化管理员账号为：

- 用户名：`admin`
- 密码：`Admin@123456`

登录入口通常通过前端或网关访问：

- 前端开发服务：`http://127.0.0.1:5173`
- 网关入口：`http://127.0.0.1:8080`

如果 5173 被占用，Vite 会自动切到其他端口。

## 常用验证命令

### 后端测试与检查

```bash
cd backend
. .venv/bin/activate
pytest
ruff check .
```

### 前端检查与构建

```bash
cd frontend
npm run lint
npm run build
```

### 登录接口验证

```bash
curl -X POST http://127.0.0.1:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@123456"}'
```

## 当前注意事项

- 前端使用 Vite 7，建议 Node.js 版本不低于 20.19
- 若前端点击登录后无响应，先确认前端是否已加载最新代码，并使用密码 `Admin@123456`
- 若 5173 端口被占用，前端可能自动切换到 5174 或其他端口
- 当前同步服务仍为骨架实现，Canal 增量消费尚未接入
- 当前网关主要用于本地联调，生产环境还需要补充更完整的 Nginx 部署方式

## 相关文档

- 第一阶段实施方案：[第一阶段开发实施方案.md](jh-edu/project-plan/第一阶段开发实施方案.md)
- 第一阶段任务拆解：[第一阶段任务拆解清单.md](jh-edu/project-plan/第一阶段任务拆解清单.md)
- 原型目录：[01.原型-P0](jh-edu/migration-docs/01.%E5%8E%9F%E5%9E%8B-P0)
