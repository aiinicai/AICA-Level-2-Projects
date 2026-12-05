# Creates an offline installation package (no internet needed on the office computers):
#   offline_package\TJC_SmartFiling\   = source + wheels\ (all pinned Python packages) + vendor\ (OCR, if prepared)
# On a target PC that already has Python 3.10-3.13: double-click Start_TJC_SmartFiling.bat - bootstrap.py installs from wheels\.
# For PCs without Python, distribute TJC_SmartFiling_Setup.exe instead (build_installer.ps1).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$out = Join-Path $root "offline_package\TJC_SmartFiling"
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory -Force $out | Out-Null

$items = "main.py","bootstrap.py","requirements.txt","Start_TJC_SmartFiling.bat","core","database","reporting","ui","utils","config","assets","documentation"
foreach ($i in $items) { Copy-Item (Join-Path $root $i) $out -Recurse }
Get-ChildItem $out -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

& (Join-Path $root ".venv\Scripts\python.exe") -m pip download --disable-pip-version-check -r (Join-Path $root "requirements.txt") `
    --dest (Join-Path $out "wheels") --only-binary=:all: --platform win_amd64 --python-version 3.12 --implementation cp
if ($LASTEXITCODE -ne 0) { throw "Downloading wheels failed" }

if (Test-Path (Join-Path $root "vendor")) { Copy-Item (Join-Path $root "vendor") $out -Recurse }

# integrity manifest
Get-ChildItem $out -Recurse -File | ForEach-Object {
    "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.FullName.Substring($out.Length + 1)
} | Set-Content (Join-Path $out "SHA256SUMS.txt") -Encoding utf8

Compress-Archive -Path $out -DestinationPath (Join-Path $root "offline_package\TJC_SmartFiling_Offline.zip") -Force
Write-Host "Offline package: offline_package\TJC_SmartFiling_Offline.zip"
