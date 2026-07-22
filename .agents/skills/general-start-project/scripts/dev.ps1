[CmdletBinding()]
param(
    [ValidateSet("start", "stop", "status", "ports")]
    [string]$Action = "start",
    [string]$ProjectRoot = "",
    [int]$BackendPort = 0,
    [int]$FrontendPort = 0,
    [int]$StudentPortalPort = 0,
    [string]$EnvFile = ""
)

$ErrorActionPreference = "Stop"

if (-not $ProjectRoot) {
    $gitRoot = (& git -C (Get-Location).Path rev-parse --show-toplevel 2>$null)
    if ($LASTEXITCODE -eq 0 -and $gitRoot) {
        $ProjectRoot = $gitRoot.Trim()
    } else {
        throw "Current directory is not inside a Git repository. Pass -ProjectRoot explicitly."
    }
}
$ProjectRoot = (Resolve-Path $ProjectRoot).Path
$InstanceDir = Join-Path $ProjectRoot ".local-dev"
$ConfigFile = Join-Path $InstanceDir "instance.json"
$ProcessFile = Join-Path $InstanceDir "processes.json"
$LogDir = Join-Path $InstanceDir "logs"

function Get-CommonProjectRoot {
    $commonGitDir = (& git -C $ProjectRoot rev-parse --path-format=absolute --git-common-dir 2>$null).Trim()
    if (-not $commonGitDir) { return $ProjectRoot }
    return (Split-Path $commonGitDir -Parent)
}

function Get-DefaultPorts {
    $commonRoot = Get-CommonProjectRoot
    if ([System.IO.Path]::GetFullPath($ProjectRoot).TrimEnd("\") -ieq [System.IO.Path]::GetFullPath($commonRoot).TrimEnd("\")) {
        return @{ backend = 8000; frontend = 5173; studentPortal = 3000 }
    }
    $pathBytes = [System.Text.Encoding]::UTF8.GetBytes($ProjectRoot.ToLowerInvariant())
    $hashBytes = [System.Security.Cryptography.SHA256]::HashData($pathBytes)
    $slot = [System.BitConverter]::ToUInt32($hashBytes, 0) % 1000
    return @{ backend = 18000 + $slot; frontend = 28000 + $slot; studentPortal = 38000 + $slot }
}

function Get-InstanceConfig {
    New-Item -ItemType Directory -Force -Path $InstanceDir | Out-Null
    $defaults = Get-DefaultPorts
    $config = if (Test-Path $ConfigFile) {
        Get-Content -Raw $ConfigFile | ConvertFrom-Json
    } else {
        [pscustomobject]@{
            projectRoot = $ProjectRoot
            backendPort = $defaults.backend
            frontendPort = $defaults.frontend
            studentPortalPort = $defaults.studentPortal
        }
    }
    if (-not $config.PSObject.Properties["studentPortalPort"]) {
        $config | Add-Member -NotePropertyName studentPortalPort -NotePropertyValue $defaults.studentPortal
    }
    if ($BackendPort -gt 0) { $config.backendPort = $BackendPort }
    if ($FrontendPort -gt 0) { $config.frontendPort = $FrontendPort }
    if ($StudentPortalPort -gt 0) { $config.studentPortalPort = $StudentPortalPort }
    $config.projectRoot = $ProjectRoot
    $config | ConvertTo-Json | Set-Content -Encoding utf8 $ConfigFile
    return $config
}

function Get-ListeningProcessId([int]$Port) {
    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) { return [int]$listener.OwningProcess }
    return 0
}

function Import-DotEnv([string]$Path) {
    if (-not (Test-Path $Path)) { throw "Backend environment file not found: $Path" }
    foreach ($line in Get-Content $Path) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith("#") -or -not $trimmed.Contains("=")) { continue }
        $name, $value = $trimmed.Split("=", 2)
        $value = $value.Trim()
        if (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'"))) {
            $value = $value.Substring(1, $value.Length - 2)
        } else {
            $value = ($value -replace '\s+#.*$', '').TrimEnd()
        }
        [Environment]::SetEnvironmentVariable($name.Trim(), $value, "Process")
    }
}

function Resolve-BackendEnvFile {
    if ($EnvFile) { return (Resolve-Path $EnvFile).Path }
    $worktreeEnv = Join-Path $ProjectRoot "backend\.env"
    if (Test-Path $worktreeEnv) { return $worktreeEnv }
    return (Join-Path (Get-CommonProjectRoot) "backend\.env")
}

function Initialize-ProjectDependencies {
    $backendDir = Join-Path $ProjectRoot "backend"
    $backendVenv = Join-Path $backendDir ".venv"
    $backendPython = Join-Path $backendVenv "Scripts\python.exe"
    $frontendDir = Join-Path $ProjectRoot "frontend"
    $studentPortalDir = Join-Path $ProjectRoot "student-portal"

    if (-not (Test-Path $backendPython)) {
        if (-not (Get-Command uv.exe -ErrorAction SilentlyContinue)) {
            throw "Backend virtual environment is missing and uv was not found. Install uv, then run uv venv in $backendDir."
        }
        Push-Location $backendDir
        try { & uv.exe venv } finally { Pop-Location }
    }

    & $backendPython -c "import uvicorn" 2>$null
    if ($LASTEXITCODE -ne 0) {
        if (-not (Get-Command uv.exe -ErrorAction SilentlyContinue)) {
            throw "uvicorn is missing from $backendVenv and uv was not found."
        }
        Push-Location $backendDir
        try { & uv.exe pip install --python $backendPython -e ".[dev]" } finally { Pop-Location }
        if ($LASTEXITCODE -ne 0) { throw "Failed to install backend dependencies in $backendVenv." }
    }

    foreach ($appDir in @($frontendDir, $studentPortalDir)) {
        $packageJson = Join-Path $appDir "package.json"
        $nodeModules = Join-Path $appDir "node_modules"
        if ((Test-Path $packageJson) -and -not (Test-Path $nodeModules)) {
            Push-Location $appDir
            try { & npm.cmd install } finally { Pop-Location }
            if ($LASTEXITCODE -ne 0) { throw "Failed to install dependencies in $appDir." }
        }
    }
}

function Stop-RecordedProcesses {
    if (-not (Test-Path $ProcessFile)) { return }
    $state = Get-Content -Raw $ProcessFile | ConvertFrom-Json
    foreach ($service in @("backend", "frontend", "studentPortal")) {
        $listenerPid = [int]$state."${service}Pid"
        $launcherPid = [int]$state."${service}LauncherPid"
        $port = [int]$state."${service}Port"
        if ($listenerPid -gt 0 -and (Get-ListeningProcessId $port) -eq $listenerPid) {
            & taskkill.exe /PID $listenerPid /T /F 2>$null | Out-Null
        }
        if ($launcherPid -gt 0 -and (Get-Process -Id $launcherPid -ErrorAction SilentlyContinue)) {
            & taskkill.exe /PID $launcherPid /T /F 2>$null | Out-Null
        }
    }
    Remove-Item -LiteralPath $ProcessFile -Force
}

function Assert-PortAvailable([int]$Port, [string]$Service) {
    $ownerPid = Get-ListeningProcessId $Port
    if ($ownerPid -gt 0) { throw "$Service port $Port is already used by PID $ownerPid." }
}

function Wait-ForPort([int]$Port, [string]$Service, [System.Diagnostics.Process]$Launcher, [int]$TimeoutSeconds) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $ownerPid = Get-ListeningProcessId $Port
        if ($ownerPid -gt 0) { return $ownerPid }
        if ($Launcher.HasExited) { throw "$Service exited before listening on port $Port. Check $LogDir." }
        Start-Sleep -Milliseconds 500
    }
    throw "$Service did not listen on port $Port within $TimeoutSeconds seconds. Check $LogDir."
}

function Wait-ForHttp([string]$Uri, [string]$Service, [int]$TimeoutSeconds) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        & curl.exe --silent --show-error --fail --noproxy "*" --max-time 5 $Uri *> $null
        if ($LASTEXITCODE -eq 0) { return }
        Start-Sleep -Milliseconds 750
    }
    throw "$Service did not return a successful HTTP response from $Uri. Check $LogDir."
}

function Get-PrimaryIPv4Address {
    $defaultRoute = Get-NetRoute -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue |
        Where-Object { $_.NextHop -and $_.NextHop -ne "0.0.0.0" } |
        Sort-Object RouteMetric, InterfaceMetric |
        Select-Object -First 1
    if ($defaultRoute) {
        $primaryAddress = Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $defaultRoute.InterfaceIndex -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -notlike "127.*" -and $_.AddressState -eq "Preferred" } |
            Select-Object -First 1
        if ($primaryAddress) { return $primaryAddress.IPAddress }
    }
    $fallbackAddress = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object {
            $_.IPAddress -notlike "127.*" `
                -and $_.AddressState -eq "Preferred" `
                -and $_.InterfaceAlias -notmatch "vEthernet|VMware|VirtualBox|Loopback"
        } |
        Select-Object -First 1
    if ($fallbackAddress) { return $fallbackAddress.IPAddress }
    return ""
}

function Show-Status($Config) {
    $backendPid = Get-ListeningProcessId ([int]$Config.backendPort)
    $frontendPid = Get-ListeningProcessId ([int]$Config.frontendPort)
    $studentPortalPid = Get-ListeningProcessId ([int]$Config.studentPortalPort)
    [pscustomobject]@{
        Worktree = $ProjectRoot
        Backend = "http://127.0.0.1:$($Config.backendPort)"
        BackendPid = if ($backendPid) { $backendPid } else { "stopped" }
        Frontend = "http://127.0.0.1:$($Config.frontendPort)"
        FrontendPid = if ($frontendPid) { $frontendPid } else { "stopped" }
        StudentPortalH5 = "http://127.0.0.1:$($Config.studentPortalPort)"
        StudentPortalPid = if ($studentPortalPid) { $studentPortalPid } else { "stopped" }
    } | Format-List
}

$config = Get-InstanceConfig
if ($Action -eq "ports" -or $Action -eq "status") { Show-Status $config; exit 0 }
if ($Action -eq "stop") { Stop-RecordedProcesses; Show-Status $config; exit 0 }

Stop-RecordedProcesses
Assert-PortAvailable ([int]$config.backendPort) "Backend"
Assert-PortAvailable ([int]$config.frontendPort) "Frontend"
Assert-PortAvailable ([int]$config.studentPortalPort) "StudentPortal"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
Initialize-ProjectDependencies
Import-DotEnv (Resolve-BackendEnvFile)
$localIpv4 = Get-PrimaryIPv4Address
$frontendHosts = @("localhost", "127.0.0.1")
$studentPortalHosts = @("localhost", "127.0.0.1")
if ($localIpv4) {
    $frontendHosts += $localIpv4
    $studentPortalHosts += $localIpv4
}
$corsOrigins = @()
foreach ($hostName in $frontendHosts) {
    $corsOrigins += "http://${hostName}:$($config.frontendPort)"
}
foreach ($hostName in $studentPortalHosts) {
    $corsOrigins += "http://${hostName}:$($config.studentPortalPort)"
}
$studentPortalApiBaseUrl = if ($localIpv4) {
    "http://${localIpv4}:$($config.backendPort)"
} else {
    "http://127.0.0.1:$($config.backendPort)"
}
$env:APP_PORT = [string]$config.backendPort
$env:APP_CORS_ORIGINS = ($corsOrigins | Select-Object -Unique) -join ","
$env:VITE_API_BASE_URL = ""
$env:VITE_API_PROXY_TARGET = "http://127.0.0.1:$($config.backendPort)"
$env:TARO_APP_API_BASE_URL = $studentPortalApiBaseUrl
$studentPortalEnvLocal = Join-Path $ProjectRoot "student-portal\.env.local"
@(
    "TARO_APP_API_BASE_URL=$studentPortalApiBaseUrl"
    "TARO_APP_REQUEST_TIMEOUT=30000"
) | Set-Content -Encoding utf8 $studentPortalEnvLocal

$pythonExe = Join-Path $ProjectRoot "backend\.venv\Scripts\python.exe"
$backendDir = Join-Path $ProjectRoot "backend"
$frontendDir = Join-Path $ProjectRoot "frontend"
$studentPortalDir = Join-Path $ProjectRoot "student-portal"
$backendCommand = "cd /d `"$backendDir`" && set `"PYTHONPATH=$backendDir`" && `"$pythonExe`" -m uvicorn app.main:app --host 0.0.0.0 --port $($config.backendPort)"
$frontendCommand = "cd /d `"$frontendDir`" && npm.cmd run dev -- --host 0.0.0.0 --port $($config.frontendPort) --strictPort"
$taroCommand = Join-Path $studentPortalDir "node_modules\.bin\taro.cmd"
$studentPortalCommand = "cd /d `"$studentPortalDir`" && `"$taroCommand`" build --type h5 --watch --port $($config.studentPortalPort)"
$backendLauncher = Start-Process -FilePath "cmd.exe" -ArgumentList @("/d", "/c", $backendCommand) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $LogDir "backend.out.log") -RedirectStandardError (Join-Path $LogDir "backend.err.log") -PassThru
$frontendLauncher = Start-Process -FilePath "cmd.exe" -ArgumentList @("/d", "/c", $frontendCommand) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $LogDir "frontend.out.log") -RedirectStandardError (Join-Path $LogDir "frontend.err.log") -PassThru
$studentPortalLauncher = Start-Process -FilePath "cmd.exe" -ArgumentList @("/d", "/c", $studentPortalCommand) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $LogDir "student-portal.out.log") -RedirectStandardError (Join-Path $LogDir "student-portal.err.log") -PassThru

try {
    $backendPid = Wait-ForPort ([int]$config.backendPort) "Backend" $backendLauncher 180
    $frontendPid = Wait-ForPort ([int]$config.frontendPort) "Frontend" $frontendLauncher 30
    $studentPortalPid = Wait-ForPort ([int]$config.studentPortalPort) "StudentPortal" $studentPortalLauncher 90
    Wait-ForHttp "http://127.0.0.1:$($config.backendPort)/health" "Backend" 30
    Wait-ForHttp "http://127.0.0.1:$($config.frontendPort)" "Frontend" 30
    Wait-ForHttp "http://127.0.0.1:$($config.studentPortalPort)" "StudentPortal" 30
    [pscustomobject]@{
        backendPort = [int]$config.backendPort
        backendPid = $backendPid
        backendLauncherPid = $backendLauncher.Id
        frontendPort = [int]$config.frontendPort
        frontendPid = $frontendPid
        frontendLauncherPid = $frontendLauncher.Id
        studentPortalPort = [int]$config.studentPortalPort
        studentPortalPid = $studentPortalPid
        studentPortalLauncherPid = $studentPortalLauncher.Id
    } | ConvertTo-Json | Set-Content -Encoding utf8 $ProcessFile
    Show-Status $config
} catch {
    foreach ($process in @($backendLauncher, $frontendLauncher, $studentPortalLauncher)) {
        if ($process -and (Get-Process -Id $process.Id -ErrorAction SilentlyContinue)) {
            & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
        }
    }
    throw
}
