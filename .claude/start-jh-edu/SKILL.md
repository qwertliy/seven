---
name: start-jh-edu
description: Start and verify the local jh-edu development project on Windows. Use when the user asks to 启动项目, start jh-edu, restart/check local services, or bring up the backend, frontend, and gateway for D:\normal-project\jh-edu.
---

# Start JH Edu

Use this skill to start the local `jh-edu` development stack on Windows.

Project root:

```text
D:\normal-project\jh-edu
```

Services:

```text
Backend FastAPI: http://127.0.0.1:8000
Frontend Vite:   http://127.0.0.1:5173
Gateway entry:   http://127.0.0.1:8080
```

Prefer the gateway URL for the user: `http://127.0.0.1:8080`.

## Workflow

1. Check ports before starting anything:

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen | Select-Object LocalAddress,LocalPort,OwningProcess,State
Get-NetTCPConnection -LocalPort 5173 -State Listen | Select-Object LocalAddress,LocalPort,OwningProcess,State
Get-NetTCPConnection -LocalPort 8080 -State Listen | Select-Object LocalAddress,LocalPort,OwningProcess,State
```

If a command returns no matching object, that service is not listening.

2. Start only missing services.

Backend:

```powershell
cmd.exe /d /c start "" /D "D:\normal-project\jh-edu\backend" cmd.exe /k "set PYTHONPATH=D:\normal-project\jh-edu\backend\local_pydeps;D:\normal-project\jh-edu\backend&& D:\program\pathon\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000"
```

Frontend:

```powershell
cmd.exe /d /c start "" /D "D:\normal-project\jh-edu\frontend" cmd.exe /k "npm.cmd run dev -- --host 0.0.0.0 --port 5173"
```

Gateway:

```powershell
cmd.exe /d /c start "" /D "D:\normal-project\jh-edu\gateway" cmd.exe /k "node dev-gateway.mjs"
```

3. Wait 6-10 seconds, then verify:

```powershell
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/health
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:5173
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080
```

Expected backend health contains:

```json
{"code":"SUCCESS","message":"ok","data":{"status":"ok"}}
```

4. Report concise status with process ids and URLs.

## Restarting

If the user asks to restart a service:

1. Find the owning process for the relevant port.
2. Stop only that process with `Stop-Process -Id <pid> -Force`.
3. Start that service again using the command above.
4. Re-check the port and health/HTTP response.

Do not stop unrelated Python, Node, or CMD processes without matching the owning port first.

## Permission Notes

Port checks, stopping processes, and starting new terminal windows may require escalation in the managed sandbox. Request approval with a short reason when needed.

## Common Troubleshooting

- Backend route changes or permission seed changes require backend restart.
- Frontend route/UI changes usually require frontend restart or Vite hot reload.
- If menu permissions were newly seeded, the user may need to log out and log back in to refresh cached `permissionCodes`.
- Use gateway `8080` for normal manual testing because it keeps API and frontend same-origin.
