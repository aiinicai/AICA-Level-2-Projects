# ExpenseZest: start on this computer.
#   .\start.ps1            start (prepares everything on first run)
#   .\start.ps1 -Demo      load the fictitious demo organization first (empty database only)
#   .\start.ps1 -Rebuild   rebuild the interface after changing frontend code
param([switch]$Demo, [switch]$Rebuild, [int]$Port = 8000)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$node = Join-Path $root "tools\node"
$python = Join-Path $backend ".venv\Scripts\python.exe"

Write-Host "ExpenseZest" -ForegroundColor Cyan

if (-not (Test-Path $python)) {
    Write-Host "Creating the Python environment (first run only)..."
    Push-Location $backend
    python -m venv .venv
    & $python -m pip install --quiet --upgrade pip
    & $python -m pip install --quiet -r requirements.txt
    Pop-Location
}

$dist = Join-Path $frontend "dist\index.html"
if ($Rebuild -or -not (Test-Path $dist)) {
    if (Test-Path (Join-Path $node "node.exe")) { $env:Path = "$node;$env:Path" }
    Write-Host "Building the interface..."
    Push-Location $frontend
    if (-not (Test-Path "node_modules")) { npm install --no-fund --no-audit }
    npx vite build
    Pop-Location
}

Push-Location $backend
& $python scripts\init_app.py
if ($Demo) { & $python scripts\seed_demo.py }
Write-Host ""
Write-Host "Open http://localhost:$Port in your browser. Press Ctrl+C to stop." -ForegroundColor Green
& $python -m uvicorn expensezest.main:app --host 127.0.0.1 --port $Port
Pop-Location
