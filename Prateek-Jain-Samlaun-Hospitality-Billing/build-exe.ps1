# Build a portable Samlaun folder (no Python/Node needed on the other PC).
# Run on THIS PC (with Python venv + Node already working):
#   powershell -ExecutionPolicy Bypass -File .\build-exe.ps1
#
# Output: dist\Samlaun-Portable\  (inside this project) → copy that folder to the other PC
# Run:    Samlaun.exe

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$VenvPy = Join-Path $Backend ".venv\Scripts\python.exe"
$VenvPip = Join-Path $Backend ".venv\Scripts\pip.exe"
$DistRoot = Join-Path $Root "dist"
$OutDesktop = Join-Path $DistRoot "Samlaun-Portable"
if (-not (Test-Path $DistRoot)) { New-Item -ItemType Directory -Path $DistRoot | Out-Null }

Write-Host "==> Building frontend..."
Push-Location $Frontend
npm run build
if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
Pop-Location

Write-Host "==> Copying UI into backend\web..."
$WebDest = Join-Path $Backend "web"
if (Test-Path $WebDest) { Remove-Item $WebDest -Recurse -Force }
Copy-Item (Join-Path $Frontend "dist") $WebDest -Recurse

Write-Host "==> Installing PyInstaller + dotenv..."
& $VenvPip install -q "pyinstaller==6.11.1" "python-dotenv==1.0.1"
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

Write-Host "==> Building Samlaun.exe (this can take several minutes)..."
Push-Location $Backend
if (Test-Path "dist") { Remove-Item "dist" -Recurse -Force }
if (Test-Path "build") { Remove-Item "build" -Recurse -Force }
& $VenvPy -m PyInstaller --noconfirm --clean Samlaun.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Pop-Location

$Built = Join-Path $Backend "dist\Samlaun"
if (-not (Test-Path (Join-Path $Built "Samlaun.exe"))) {
  throw "Samlaun.exe was not created"
}

Write-Host "==> Assembling portable folder in dist\..."
if (Test-Path $OutDesktop) { Remove-Item $OutDesktop -Recurse -Force }
Copy-Item $Built $OutDesktop -Recurse

# Config + local billing data next to the exe
$EnvSrc = Join-Path $Root ".env"
if (Test-Path $EnvSrc) {
  Copy-Item $EnvSrc (Join-Path $OutDesktop ".env") -Force
} else {
  Write-Warning ".env not found — add it next to Samlaun.exe before use."
}

$DataSrc = Join-Path $Backend "data"
$DataDst = Join-Path $OutDesktop "data"
if (Test-Path $DataSrc) {
  Copy-Item $DataSrc $DataDst -Recurse -Force
} else {
  New-Item -ItemType Directory -Path $DataDst | Out-Null
}

# Also keep a web copy next to exe (backup if _internal path differs)
$WebBeside = Join-Path $OutDesktop "web"
if (-not (Test-Path $WebBeside)) {
  Copy-Item (Join-Path $Backend "web") $WebBeside -Recurse
}

@"
Samlaun Food & Beverages — Portable
===================================

1. Copy this WHOLE folder to the other PC (USB / network).
2. Double-click Samlaun.exe
3. Browser opens http://127.0.0.1:8000
4. Keep the black console window open while using the app.

Login: see ADMIN_USERNAME / ADMIN_PASSWORD in .env
Google Sheet panel password: SHEETS_PANEL_PASSWORD in .env

No Python or Node.js install required.
Internet needed only for Google Sheet sync.

PDF tip: if invoice PDF fails, install GTK3 runtime once:
https://github.com/tschoonj/GTK-for-Windows-Runtime-Environment-Installer/releases
"@ | Set-Content -Path (Join-Path $OutDesktop "README.txt") -Encoding UTF8

Write-Host ""
Write-Host "DONE. Portable app folder:"
Write-Host "  $OutDesktop"
Write-Host "Copy that folder to the other computer and run Samlaun.exe"
