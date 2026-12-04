# ==============================================================================
# LORE Enterprise — Unified Application Launcher (PowerShell)
# Starts Redis/Memurai, Local Qdrant Bridge, Celery Workers, Backend (8000),
# MCP Streamable HTTP Server (8001), Supervised Cloudflare Tunnel, & Frontend (3000)
# ==============================================================================
param(
    [switch]$NoBrowser
)

$ScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
Set-Location $ScriptDir

Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host "  Starting LORE Enterprise (Async Workers + Supervised MCP HTTPS)..." -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan

# Load root .env if present (without printing secret values)
$envFile = Join-Path $ScriptDir ".env"
if (Test-Path $envFile) {
    Get-Content $envFile -Encoding UTF8 | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $idx = $line.IndexOf("=")
            $k = $line.Substring(0, $idx).Trim()
            $v = $line.Substring($idx + 1).Trim()
            if (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'"))) {
                if ($v.Length -ge 2) { $v = $v.Substring(1, $v.Length - 2) }
            }
            if ($k -and -not (Test-Path "Env:$k")) {
                Set-Item -Path "Env:$k" -Value $v
            }
        }
    }
}

function Test-PortListening([int]$Port) {
    try {
        $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        return ($null -ne $conn)
    } catch {
        $found = netstat -ano | Select-String ":$Port\s+.*LISTENING"
        return ($null -ne $found)
    }
}

function Wait-ForPort([int]$Port, [int]$TimeoutSeconds = 15) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-PortListening $Port) { return $true }
        Start-Sleep -Milliseconds 350
    }
    return $false
}

function Wait-ForHttpOk([string]$Url, [int]$TimeoutSeconds = 20) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
            if ($resp.StatusCode -eq 200) { return $true }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    return $false
}

# 1. Verify Prerequisites & Resolve Python (.venv preferred)
$backendPath = Join-Path $ScriptDir "backend"
$venvPython = Join-Path $backendPath ".venv\Scripts\python.exe"
$PythonExe = if (Test-Path $venvPython) { $venvPython } else {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $cmd.Source } else { $null }
}
if (-not $PythonExe) {
    Write-Host "[ERROR] Python is not installed or not in PATH." -ForegroundColor Red
    if (-not $NoBrowser) { Read-Host -Prompt "Press Enter to exit" }
    exit 1
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] Node.js / npm is not installed or not in PATH." -ForegroundColor Red
    if (-not $NoBrowser) { Read-Host -Prompt "Press Enter to exit" }
    exit 1
}

# 2. Ensure Redis / Memurai Broker on 127.0.0.1:6379
if (Test-PortListening 6379) {
    Write-Host "[1/8] Redis/Memurai broker is already listening on port 6379." -ForegroundColor Green
} else {
    Write-Host "[1/8] Starting local Redis/Memurai broker on 127.0.0.1:6379..." -ForegroundColor Yellow
    $memuraiSvc = Get-Service Memurai -ErrorAction SilentlyContinue
    $startedBroker = $false
    if ($memuraiSvc -and $memuraiSvc.StartType -ne 'Disabled') {
        try {
            Start-Service Memurai -ErrorAction Stop
            $startedBroker = (Wait-ForPort 6379 8)
        } catch {
            $startedBroker = $false
        }
    }
    if (-not $startedBroker) {
        $memuraiExe = "C:\Program Files\Memurai\memurai.exe"
        if (Test-Path $memuraiExe) {
            $redisDir = Join-Path $backendPath "logs\redis"
            New-Item -ItemType Directory -Force -Path $redisDir | Out-Null
            Start-Process -FilePath $memuraiExe -ArgumentList "--bind", "127.0.0.1", "--port", "6379", "--dir", $redisDir -WindowStyle Hidden
            $startedBroker = (Wait-ForPort 6379 10)
        }
    }
    if ($startedBroker) {
        Write-Host "[1/8] Redis/Memurai broker is READY on 127.0.0.1:6379." -ForegroundColor Green
    } else {
        Write-Host "[WARNING] Redis/Memurai could not be started on port 6379. Background workers cannot connect!" -ForegroundColor Red
    }
}

# Configure async Celery + fail-closed MCP defaults for child processes
if ([string]::IsNullOrWhiteSpace($env:CELERY_BROKER_URL)) { $env:CELERY_BROKER_URL = "redis://127.0.0.1:6379/0" }
if ([string]::IsNullOrWhiteSpace($env:CELERY_RESULT_BACKEND)) { $env:CELERY_RESULT_BACKEND = "redis://127.0.0.1:6379/0" }
$env:CELERY_ALWAYS_EAGER = "False"
if ([string]::IsNullOrWhiteSpace($env:LORE_MCP_LOCAL_HOST)) { $env:LORE_MCP_LOCAL_HOST = "127.0.0.1" }
if ([string]::IsNullOrWhiteSpace($env:LORE_MCP_LOCAL_PORT)) { $env:LORE_MCP_LOCAL_PORT = "8001" }
if ([string]::IsNullOrWhiteSpace($env:LORE_MCP_REQUIRE_AUTH)) { $env:LORE_MCP_REQUIRE_AUTH = "True" }

# 3. Start Local Multi-Process Qdrant Bridge (Port 6335) when QDRANT_URL is unset
if ([string]::IsNullOrWhiteSpace($env:QDRANT_URL)) {
    if ([string]::IsNullOrWhiteSpace($env:LORE_LOCAL_QDRANT_BRIDGE_TOKEN)) {
        $tokenBytes = New-Object byte[] 24
        [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($tokenBytes)
        $env:LORE_LOCAL_QDRANT_BRIDGE_TOKEN = [Convert]::ToBase64String($tokenBytes).Replace("+", "-").Replace("/", "_").TrimEnd("=")
    }
    $env:LORE_LOCAL_QDRANT_BRIDGE_URL = "http://127.0.0.1:6335"
    if (Test-PortListening 6335) {
        Write-Host "[2/8] Local Qdrant RPC Bridge is already listening on port 6335." -ForegroundColor Green
    } else {
        Write-Host "[2/8] Starting Local Qdrant RPC Bridge on 127.0.0.1:6335..." -ForegroundColor Yellow
        Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", "Set-Location '$backendPath'; `$host.UI.RawUI.WindowTitle = 'LORE Local Qdrant Bridge (Port 6335)'; & '$PythonExe' -m apps.retrieval.local_qdrant_bridge --host 127.0.0.1 --port 6335"
        if (Wait-ForPort 6335 12) {
            Write-Host "[2/8] Local Qdrant RPC Bridge is READY." -ForegroundColor Green
        } else {
            Write-Host "[WARNING] Local Qdrant RPC Bridge did not bind port 6335 in time." -ForegroundColor Yellow
        }
    }
} else {
    Write-Host "[2/8] External QDRANT_URL configured ($($env:QDRANT_URL)); skipping local Qdrant bridge." -ForegroundColor Green
}

# 4. Start Celery Workers (Visual + Light/Default queues)
$existingCelery = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -and $_.CommandLine -match "lore_enterprise" -and $_.CommandLine -match "celery"
}
$hasVisualWorker = $existingCelery | Where-Object { $_.CommandLine -match "ingestion_visual" }
$hasLightWorker = $existingCelery | Where-Object { $_.CommandLine -match "ingestion_light" }

if ($hasVisualWorker) {
    Write-Host "[3/8] Celery visual worker (ingestion_visual) is already running." -ForegroundColor Green
} else {
    Write-Host "[3/8] Starting Celery Visual Ingestion Worker (-Q ingestion_visual --pool=solo)..." -ForegroundColor Yellow
    Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", "Set-Location '$backendPath'; `$env:LORE_DISABLE_PREWARM='True'; `$host.UI.RawUI.WindowTitle = 'LORE Celery Visual Worker (ingestion_visual)'; & '$PythonExe' -m celery -A lore_enterprise worker -l info -Q ingestion_visual --pool=solo -n visual@%h"
}

if ($hasLightWorker) {
    Write-Host "[4/8] Celery lightweight worker (ingestion_light,celery) is already running." -ForegroundColor Green
} else {
    Write-Host "[4/8] Starting Celery Lightweight Worker (-Q ingestion_light,celery --pool=threads -c 4)..." -ForegroundColor Yellow
    Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", "Set-Location '$backendPath'; `$env:LORE_DISABLE_PREWARM='True'; `$host.UI.RawUI.WindowTitle = 'LORE Celery Light Worker (ingestion_light,celery)'; & '$PythonExe' -m celery -A lore_enterprise worker -l info -Q ingestion_light,celery --pool=threads -c 4 -n light@%h"
}

# 5. Start Django Backend Server (Port 8000)
if (Test-PortListening 8000) {
    Write-Host "[5/8] Backend is already running on port 8000." -ForegroundColor Green
} else {
    Write-Host "[5/8] Starting LORE Governance Engine on 127.0.0.1:8000..." -ForegroundColor Yellow
    Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", "Set-Location '$backendPath'; `$host.UI.RawUI.WindowTitle = 'LORE Backend (Port 8000)'; & '$PythonExe' manage.py runserver 127.0.0.1:8000 --noreload"
}

# 6. Start MCP Streamable HTTP Server (127.0.0.1:8001 by default)
$mcpHost = $env:LORE_MCP_LOCAL_HOST
$mcpPort = [int]$env:LORE_MCP_LOCAL_PORT
if (Test-PortListening $mcpPort) {
    Write-Host "[6/8] MCP Server is already running on port $mcpPort." -ForegroundColor Green
} else {
    Write-Host "[6/8] Starting LORE MCP Streamable HTTP Server on ${mcpHost}:${mcpPort}..." -ForegroundColor Yellow
    Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", "Set-Location '$backendPath'; `$host.UI.RawUI.WindowTitle = 'LORE MCP Server (Port $mcpPort)'; & '$PythonExe' mcp_server.py --transport http --host $mcpHost --port $mcpPort"
}

# 7. Start Next.js Frontend Server (Port 3000)
if (Test-PortListening 3000) {
    Write-Host "[7/8] Frontend is already running on port 3000." -ForegroundColor Green
} else {
    Write-Host "[7/8] Starting LORE Knowledge Grid Interface on port 3000..." -ForegroundColor Yellow
    $frontendPath = Join-Path $ScriptDir "frontend"
    $nextBuild = Join-Path $frontendPath ".next"
    $frontendCmd = if (Test-Path $nextBuild) { "npm start" } else { "npm run dev" }
    Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", "Set-Location '$frontendPath'; `$host.UI.RawUI.WindowTitle = 'LORE Frontend (Port 3000)'; $frontendCmd"
}

# 8. Verify Backend, Local MCP Health, and Remote MCP Connectivity Mode
# Supports 3 modes: lore_connect (default zero-config), cloudflare_tunnel (self-hosted), local_only
Write-Host "[8/8] Verifying Backend, Local MCP health, and Remote MCP Connectivity..." -ForegroundColor Yellow
$null = Wait-ForHttpOk "http://127.0.0.1:8000/api/v1/health/" 20
$mcpLocalOk = Wait-ForHttpOk "http://${mcpHost}:${mcpPort}/health" 20

$remoteMode = if ($env:LORE_REMOTE_MCP_MODE) {
    $env:LORE_REMOTE_MCP_MODE.Trim().ToLower()
} elseif (($env:LORE_MCP_PUBLIC_ENABLED -match "^(1|true|yes)$") -and $env:CLOUDFLARE_TUNNEL_TOKEN) {
    "cloudflare_tunnel"
} elseif ($env:LORE_CONNECT_ENABLED -and ($env:LORE_CONNECT_ENABLED -match "^(0|false|no)$")) {
    "local_only"
} else {
    "lore_connect"
}

$tunnelOutput = @()
$connectState = $null

if ($remoteMode -eq "cloudflare_tunnel") {
    $tunnelScript = Join-Path $backendPath "mcp_tunnel_manager.py"
    if (Test-Path $tunnelScript) {
        $tunnelOutput = & $PythonExe $tunnelScript start --wait-seconds 12 2>&1
    }
} elseif ($remoteMode -eq "lore_connect") {
    $existingConnect = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -and $_.CommandLine -match "lore_connect" -and $_.CommandLine -match "run"
    }
    if (-not $existingConnect) {
        Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", "Set-Location '$backendPath'; `$host.UI.RawUI.WindowTitle = 'LORE Connect Local Agent'; & '$PythonExe' -m lore_connect run"
        Start-Sleep -Seconds 3
    }
    try {
        $rawConnect = & $PythonExe -m lore_connect status --json 2>$null
        if ($rawConnect) {
            $connectState = $rawConnect | ConvertFrom-Json
        }
    } catch {
        $connectState = $null
    }
}

if (-not $NoBrowser) {
    $edgePaths = @(
        "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
    )
    $chromePaths = @(
        "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
        "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe"
    )
    $appLaunched = $false
    foreach ($path in $edgePaths) {
        if (Test-Path $path) {
            Start-Process $path -ArgumentList "--app=http://localhost:3000", "--window-size=1360,860"
            $appLaunched = $true
            break
        }
    }
    if (-not $appLaunched) {
        foreach ($path in $chromePaths) {
            if (Test-Path $path) {
                Start-Process $path -ArgumentList "--app=http://localhost:3000", "--window-size=1360,860"
                $appLaunched = $true
                break
            }
        }
    }
    if (-not $appLaunched) {
        Start-Process "http://localhost:3000"
    }
}

Write-Host "`n========================================================================" -ForegroundColor Green
Write-Host "  LORE Enterprise Startup Status" -ForegroundColor Green
Write-Host "========================================================================" -ForegroundColor Green
Write-Host "  Frontend Web UI:   http://localhost:3000" -ForegroundColor White
Write-Host "  Backend REST API:  http://127.0.0.1:8000/api/v1" -ForegroundColor White
Write-Host "  MCP Server (HTTP): http://${mcpHost}:${mcpPort}/mcp" -ForegroundColor White
Write-Host "  Remote MCP Mode:   $remoteMode" -ForegroundColor Cyan
if ($remoteMode -eq "cloudflare_tunnel") {
    if ($tunnelOutput.Count -gt 0) {
        foreach ($line in $tunnelOutput) {
            Write-Host "  $line" -ForegroundColor Cyan
        }
    } elseif ($mcpLocalOk) {
        Write-Host "  MCP LOCAL: READY" -ForegroundColor Green
        Write-Host "  MCP PUBLIC HTTPS: NOT CONFIGURED" -ForegroundColor Yellow
    } else {
        Write-Host "  MCP LOCAL: DOWN" -ForegroundColor Red
    }
} elseif ($remoteMode -eq "lore_connect") {
    if ($mcpLocalOk) {
        Write-Host "  MCP LOCAL: READY" -ForegroundColor Green
    } else {
        Write-Host "  MCP LOCAL: DOWN" -ForegroundColor Red
    }
    if ($connectState) {
        Write-Host "  LORE CONNECT: $($connectState.status) (Installation: $($connectState.installation_id))" -ForegroundColor Cyan
        if ($connectState.public_mcp_url) {
            Write-Host "  Public MCP HTTPS URL: $($connectState.public_mcp_url)" -ForegroundColor Green
        }
        if ($connectState.last_error) {
            Write-Host "  Connect Detail: $($connectState.last_error)" -ForegroundColor Yellow
        }
    } else {
        Write-Host "  LORE CONNECT: ENROLLMENT_REQUIRED / CONNECTING (Local mode stays active)" -ForegroundColor Yellow
    }
} else {
    Write-Host ("  MCP LOCAL: " + $(if ($mcpLocalOk) { "READY" } else { "DOWN" })) -ForegroundColor Green
    Write-Host "  REMOTE CONNECTIVITY: DISABLED (local_only mode)" -ForegroundColor Gray
}
Write-Host "------------------------------------------------------------------------" -ForegroundColor Gray
Write-Host "  To stop all services cleanly, run Stop_LORE.bat or Stop_LORE.ps1" -ForegroundColor Yellow
Write-Host "========================================================================`n" -ForegroundColor Green
