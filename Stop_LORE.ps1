# ==============================================================================
# LORE Enterprise — Background Services Shutdown (PowerShell)
# Stops Supervised Cloudflare Tunnel, Celery Workers, Qdrant Bridge,
# Backend (Port 8000), MCP Server (Port 8001), Frontend (Port 3000), & Redis
# ==============================================================================

$ScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$backendPath = Join-Path $ScriptDir "backend"
$venvPython = Join-Path $backendPath ".venv\Scripts\python.exe"
$PythonExe = if (Test-Path $venvPython) { $venvPython } else {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $cmd.Source } else { $null }
}

Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "  Stopping LORE Enterprise Background Services..." -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan

# 1. Stop LORE Connect Local Agent cleanly (without orphans)
if ($PythonExe) {
    $connectPkg = Join-Path $backendPath "lore_connect\local_agent.py"
    if (Test-Path $connectPkg) {
        Write-Host "Stopping LORE Connect Local Agent (if running)..." -ForegroundColor Yellow
        Push-Location $backendPath
        try {
            & $PythonExe -m lore_connect stop | ForEach-Object { Write-Host "  $_" -ForegroundColor Gray }
        } finally {
            Pop-Location
        }
    }
    $connectProcs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -and $_.CommandLine -match "lore_connect" -and $_.CommandLine -match "run"
    }
    foreach ($cp in $connectProcs) {
        Stop-Process -Id $cp.ProcessId -Force -ErrorAction SilentlyContinue
    }
}

# 1b. Stop supervised Cloudflare Named Tunnel cleanly (without orphans)
$tunnelScript = Join-Path $backendPath "mcp_tunnel_manager.py"
if ($PythonExe -and (Test-Path $tunnelScript)) {
    Write-Host "Stopping supervised Cloudflare MCP tunnel (if running)..." -ForegroundColor Yellow
    & $PythonExe $tunnelScript stop | ForEach-Object { Write-Host "  $_" -ForegroundColor Gray }
}

# 2. Stop LORE Celery workers cleanly
$celeryProcs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -and $_.CommandLine -match "lore_enterprise" -and $_.CommandLine -match "celery"
}
foreach ($proc in $celeryProcs) {
    Write-Host "Stopping LORE Celery worker (PID $($proc.ProcessId))..." -ForegroundColor Yellow
    Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
}

# 3. Stop LORE Local Qdrant RPC Bridge, Backend, MCP, and Frontend port listeners
$ports = @(8000, 8001, 3000, 6335)
foreach ($port in $ports) {
    try {
        $connections = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        if ($connections) {
            foreach ($conn in $connections) {
                $pidToKill = $conn.OwningProcess
                Write-Host "Stopping service on port $port (PID $pidToKill)..." -ForegroundColor Yellow
                Stop-Process -Id $pidToKill -Force -ErrorAction SilentlyContinue
            }
        } else {
            Write-Host "Port $port is not running." -ForegroundColor Gray
        }
    } catch {
        $lines = netstat -ano | Select-String ":$port\s+.*LISTENING"
        foreach ($line in $lines) {
            $parts = ($line -split '\s+') | Where-Object { $_ -ne '' }
            $pidToKill = $parts[-1]
            if ($pidToKill -match '^\d+$') {
                Write-Host "Stopping service on port $port (PID $pidToKill)..." -ForegroundColor Yellow
                Stop-Process -Id ([int]$pidToKill) -Force -ErrorAction SilentlyContinue
            }
        }
    }
}

# 4. Stop user-launched Memurai process if it was started by start_lore.ps1
$memuraiProcs = Get-CimInstance Win32_Process -Filter "Name = 'memurai.exe'" -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -and $_.CommandLine -match "logs\\redis"
}
foreach ($mp in $memuraiProcs) {
    Write-Host "Stopping LORE local Memurai process (PID $($mp.ProcessId))..." -ForegroundColor Yellow
    Stop-Process -Id $mp.ProcessId -Force -ErrorAction SilentlyContinue
}

Write-Host "`n======================================================================" -ForegroundColor Green
Write-Host "  All LORE services have been stopped." -ForegroundColor Green
Write-Host "======================================================================`n" -ForegroundColor Green
