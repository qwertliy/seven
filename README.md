# JH Edu

## 项目简介

本项目是按照第一阶段实施方案搭建的新系统基础工程，当前已包含以下模块：

- backend：FastAPI 统一权限中心与基础后端服务
- frontend：React + Vite + Bootstrap 5 管理后台前端
- student-portal：Taro + React + TypeScript 学员端，支持 H5 与微信小程序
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
├── student-portal/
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

学员端环境文件：

- [.env](jh-edu/student-portal/.env)

当前本地关键配置为：

- PostgreSQL：`jh_edu`
- Redis：`redis://127.0.0.1:6379/0`
- 后端：`http://127.0.0.1:8000`
- 网关：`http://127.0.0.1:8080`
- 前端默认开发端口：`5173`
- 学员端 H5 默认开发端口：`3000`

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

## 学员端运行

学员端目录：

- [student-portal](jh-edu/student-portal)

学员端基于 Taro 4 + React + TypeScript 开发，同一套源码支持 H5 和微信小程序。

当前关键技术版本：

| 类型 | 依赖 | 版本 |
| ---- | ---- | ---- |
| 跨端框架 | `@tarojs/*` | `4.2.0` |
| 前端框架 | `react` / `react-dom` | `^18.3.1` |
| UI 组件库 | `@nutui/nutui-react-taro` | `^3.0.20` |
| TypeScript | `typescript` | `^5.8.3` |
| 构建器 | `webpack` | `^5.91.0` |

UI 组件使用约定：

- 学员端基础 UI 试点使用 `@nutui/nutui-react-taro`，该组件库用于 Taro React 场景，可同时构建 H5 与微信小程序。
- 页面中优先按组件路径和组件样式路径按需引入 NutUI，避免全量引入导致 H5 / 小程序包体明显增大。
- 业务组件仍保留项目内部封装，例如资料表单、上传字段、课程卡片、服务卡片等；NutUI 主要用于按钮、输入框、标签、信息行、弹窗、Tabs、Toast 等基础 UI。
- 新增或改造学员端页面后，至少执行 `npm run build:h5` 和 `npm run build:weapp`，不能只以 H5 预览效果判断小程序端兼容性。

### 1. 安装依赖

```bash
cd student-portal
npm install
```

### 2. 确认环境配置

学员端环境文件已提交到 Git：

- [.env](jh-edu/student-portal/.env)

当前本地配置为：

```env
process.env.NODE_ENV=development
TARO_APP_API_BASE_URL=http://localhost:8000
TARO_APP_REQUEST_TIMEOUT=30000
```

启动前需先确认后端服务已启动，且 `TARO_APP_API_BASE_URL` 指向的接口地址可访问。

### 3. 启动 H5

```bash
cd student-portal
npm run dev:h5
```

启动后访问：

```text
http://localhost:3000
```

### 4. 启动微信小程序

```bash
cd student-portal
npm run dev:weapp
```

编译产物目录：

```text
student-portal/dist/weapp
```

微信开发者工具导入方式：

1. 打开微信开发者工具
2. 选择“导入项目”
3. 项目目录选择 `student-portal`
4. 小程序源码目录使用 `dist/weapp`，该路径已在 `project.config.json` 中配置

保持 `npm run dev:weapp` 运行，代码变更后会自动重新编译到 `dist/weapp`，微信开发者工具中重新编译即可查看最新效果。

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
5. student-portal
6. gateway

## 默认登录账号

当前初始化管理员账号为：

- 用户名：`admin`
- 密码：`Admin@123456`

登录入口通常通过前端或网关访问：

- 前端开发服务：`http://127.0.0.1:5173`
- 学员端 H5：`http://127.0.0.1:3000`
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

### 学员端检查与构建

```bash
cd student-portal
npm run typecheck
npm run build:h5
npm run build:weapp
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
- 学员端 H5 默认使用 3000 端口，小程序编译产物位于 `student-portal/dist/weapp`
- 当前同步服务仍为骨架实现，Canal 增量消费尚未接入
- 当前网关主要用于本地联调，生产环境还需要补充更完整的 Nginx 部署方式

## 相关文档

- 第一阶段实施方案：[第一阶段开发实施方案.md](jh-edu/project-plan/第一阶段开发实施方案.md)
- 第一阶段任务拆解：[第一阶段任务拆解清单.md](jh-edu/project-plan/第一阶段任务拆解清单.md)
- 原型目录：[01.原型-P0](jh-edu/migration-docs/01.%E5%8E%9F%E5%9E%8B-P0)
