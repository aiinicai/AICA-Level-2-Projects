# Launch Samlaun backend + frontend with no visible console windows.
$ErrorActionPreference = "SilentlyContinue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Logs = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $Logs | Out-Null

function Stop-Port([int]$Port) {
  Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
}

Stop-Port 5173
Stop-Port 8000
Start-Sleep -Seconds 1

$backendCmd = "cd /d `"$Root\backend`" && .venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000 >> `"$Logs\backend.log`" 2>&1"
Start-Process -FilePath "cmd.exe" -ArgumentList "/c", $backendCmd -WindowStyle Hidden

Start-Sleep -Seconds 2

$frontendCmd = "cd /d `"$Root\frontend`" && npm run dev -- --host 0.0.0.0 --port 5173 --strictPort >> `"$Logs\frontend.log`" 2>&1"
Start-Process -FilePath "cmd.exe" -ArgumentList "/c", $frontendCmd -WindowStyle Hidden

Start-Sleep -Seconds 4
Start-Process "http://localhost:5173/"
