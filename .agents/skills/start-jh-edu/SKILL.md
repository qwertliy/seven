---
name: start-jh-edu
description: 在 Windows 上启动、重启、停止或检查本地 jh-edu 开发实例，支持多个 Git worktree 和不同分支并行运行。当用户提出“启动项目”“重启项目”“停止项目”“关闭项目”“查看项目状态”“查看端口”等请求时使用。管理后端、管理端前端和 student-portal 学员端 H5，本地管理端接口通过 Vite /api 代理访问，不启动网关。
---

# 启动 JH Edu

使用技能自带的 `scripts/dev.ps1`。运行状态和日志写入项目根目录的 `.local-dev/`，该目录必须加入 Git 忽略。

其他开发人员需要了解完整功能、手动命令、端口规则或排查方法时，读取 [使用说明](references/使用说明.md)。

## 定位项目

当前目录位于 jh-edu 仓库或 worktree 时，使用当前 Git 根目录；当前目录不在目标仓库时，显式传入 `-ProjectRoot`。

```powershell
git rev-parse --show-toplevel
```

## 执行动作

先将 `SKILL.md` 所在目录解析为技能根目录，再调用其中的脚本。不得假设技能安装在固定用户目录。

```powershell
$skillRoot = Split-Path "<当前技能SKILL.md的绝对路径>" -Parent
& (Join-Path $skillRoot "scripts\dev.ps1") start
& (Join-Path $skillRoot "scripts\dev.ps1") status
& (Join-Path $skillRoot "scripts\dev.ps1") stop
```

- `start`：完整重启当前 worktree 的后端、管理端前端和学员端 H5。
- `status`：仅查看端口、访问地址和进程状态。
- `stop`：同时停止当前 worktree 的后端、管理端前端和学员端 H5。

不得在日常本地开发中启动 `gateway/dev-gateway.mjs`。直接访问 Vite 前端，`/api` 自动代理到对应后端。

主工作区默认使用后端 `8000`、管理端前端 `5173`、学员端 H5 `3000`。worktree 使用自动生成的稳定端口。每个 worktree 的运行状态和日志分别保存在自身根目录的 `.local-dev/`，方便直接排查且不提交到 Git。

## 指定项目或端口

不在目标项目目录中，或生成端口冲突时，显式传参：

```powershell
& (Join-Path $skillRoot "scripts\dev.ps1") start -ProjectRoot "<项目路径>" -BackendPort 18001 -FrontendPort 28001 -StudentPortalPort 38001
```

## 环境与依赖

- 优先读取 worktree 的 `backend/.env`，不存在时读取主工作区的 `backend/.env`。
- worktree 缺少依赖时复用主工作区的 `frontend/node_modules` 和 `backend/local_pydeps`。
- Python 优先使用 worktree 的 `backend/.venv`，其次使用 `JH_EDU_PYTHON` 或系统 `py -3.12`，再回退主工作区虚拟环境和系统 `python`，避免用不兼容的 Python 版本加载二进制依赖。
- 启动时清空 `VITE_API_BASE_URL`，并把 `VITE_API_PROXY_TARGET` 指向当前后端。
- 启动学员端 H5 时在 Git 忽略的 `student-portal/.env.local` 写入当前后端地址，并通过命令行覆盖 H5 端口，不改写已提交的 `student-portal/.env`。
- 只停止技能记录的当前实例进程，不按固定端口随意结束其他进程。

向用户报告当前 worktree、后端地址、管理端前端地址、学员端 H5 地址和进程 PID。
