# Builds the standalone application and (if Inno Setup 6 is installed) TJC_SmartFiling_Setup.exe.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv\Scripts\python.exe")) { py -3.12 -m venv .venv }
& .venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }

Write-Host "Running tests..."
& .venv\Scripts\python.exe -m pytest -q -p no:warnings
if ($LASTEXITCODE -ne 0) { throw "Tests failed - not building" }

if (-not (Test-Path "vendor\tesseract\tesseract.exe")) {
    Write-Warning "vendor\tesseract not found: the build will work but without OCR. See installer\README.md."
}

& .venv\Scripts\pyinstaller.exe installer\TJC_SmartFiling.spec --noconfirm --distpath dist --workpath build
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# smoke test the frozen build with a throw-away data folder
$env:TJC_SMARTFILING_HOME = Join-Path $env:TEMP "tjc_build_smoke"
$p = Start-Process "dist\TJC_SmartFiling\TJC_SmartFiling.exe" -ArgumentList "--smoke-test" -PassThru -Wait
if ($p.ExitCode -ne 0) { throw "Frozen build smoke test failed ($($p.ExitCode))" }
Remove-Item Env:TJC_SMARTFILING_HOME

$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    & $iscc installer\TJC_SmartFiling.iss
    Write-Host "Installer: installer\Output\TJC_SmartFiling_Setup.exe"
} else {
    Write-Warning "Inno Setup 6 not installed. The portable build is in dist\TJC_SmartFiling. Install Inno Setup 6 and re-run to get the Setup.exe."
}
