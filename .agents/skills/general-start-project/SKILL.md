---
name: general-start-project
description: 通用启动项目技能，按当前项目配置启动、重启、停止和检查后端、管理端前端及学员端服务。用户提出启动项目、重启服务、关闭服务、查看状态、查看端口或本地开发服务异常排查时使用。
---

# 通用启动项目

使用技能目录下的 `scripts/dev.ps1` 管理当前 Git worktree 的本地开发服务。

支持 `start`、`stop`、`status` 和 `ports`。启动后端时只使用当前项目 `backend/.venv` 中的 Python 和依赖，不读取或复用 `backend/local_pydeps`。

## 使用方式

先根据当前目录定位 Git 根目录；如不在目标项目内，显式传入 `-ProjectRoot`。

```powershell
$skillRoot = Split-Path "<本技能 SKILL.md 的绝对路径>" -Parent
$script = Join-Path $skillRoot "scripts\dev.ps1"
& $script start
& $script status
& $script stop
```

可选参数：

```powershell
& $script start -ProjectRoot "D:\Workspace\jh-edu" `
  -BackendPort 8000 -FrontendPort 5173 -StudentPortalPort 3000
```

端口参数会写入项目根目录 `.local-dev/instance.json`，后续不传端口参数时沿用该配置。命令行端口参数优先级高于配置文件。

## 环境初始化

`start` 在启动服务前执行以下检查：

- 后端没有 `backend/.venv` 时，执行 `uv venv` 创建虚拟环境。
- 后端虚拟环境缺少 `uvicorn` 时，执行 `uv pip install --python backend/.venv/Scripts/python.exe -e ".[dev]"`。
- 前端没有 `frontend/node_modules` 时，在 `frontend` 目录执行 `npm install`。
- 学员端没有 `student-portal/node_modules` 时，在 `student-portal` 目录执行 `npm install`。
- 后端启动命令的 `PYTHONPATH` 只包含当前项目 `backend`，不包含 `local_pydeps`。

初始化失败时查看 `.local-dev/logs/` 对应服务日志，不要绕过项目的虚拟环境直接使用系统 Python。

## 运行约定

- 日常开发不启动网关；管理端通过 Vite `/api` 代理访问后端。
- 默认主工作区端口为后端 `8000`、管理端 `5173`、学员端 H5 `3000`；端口冲突时使用 `instance.json` 或显式参数调整。
- `stop` 只停止当前 worktree 在 `.local-dev/processes.json` 中记录的进程，不结束其他项目的进程。
- 启动完成后检查三个端口，并请求后端 `/health`。
- 运行状态和日志保存在 `.local-dev/`，该目录不提交 Git。

详细端口、日志和排查说明见 `references/使用说明.md`。
