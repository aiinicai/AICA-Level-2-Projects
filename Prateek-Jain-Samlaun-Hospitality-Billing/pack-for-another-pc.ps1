# Pack Samlaun for install on another Windows PC (same config).
# Run from this folder in PowerShell:
#   .\pack-for-another-pc.ps1
#
# Creates: Desktop\Samlaun-portable-YYYYMMDD.zip
# Includes .env + billing data. Excludes node_modules and .venv (rebuilt on new PC).

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Stamp = Get-Date -Format "yyyyMMdd-HHmm"
$OutDir = Join-Path $env:USERPROFILE "Desktop\Samlaun-portable-$Stamp"
$ZipPath = "$OutDir.zip"

Write-Host "Packing from: $Root"
Write-Host "Temp folder:  $OutDir"

if (Test-Path $OutDir) { Remove-Item $OutDir -Recurse -Force }
New-Item -ItemType Directory -Path $OutDir | Out-Null

$excludeDirNames = @(
  "node_modules", ".venv", "venv", "dist", "dev-dist",
  "__pycache__", ".pytest_cache", ".mypy_cache", ".git", ".idea", ".vscode"
)

function Copy-TreeFiltered {
  param([string]$Source, [string]$Dest)
  New-Item -ItemType Directory -Path $Dest -Force | Out-Null
  Get-ChildItem -Path $Source -Force | ForEach-Object {
    if ($_.PSIsContainer) {
      if ($excludeDirNames -contains $_.Name) { return }
      Copy-TreeFiltered -Source $_.FullName -Dest (Join-Path $Dest $_.Name)
    } else {
      # Skip huge / local junk
      if ($_.Extension -in @(".pyc", ".log")) { return }
      Copy-Item $_.FullName -Destination (Join-Path $Dest $_.Name) -Force
    }
  }
}

Copy-TreeFiltered -Source $Root -Dest $OutDir

# Ensure critical config is present
if (-not (Test-Path (Join-Path $OutDir ".env"))) {
  Write-Warning ".env was missing — copy it manually before using on the other PC."
}
if (-not (Test-Path (Join-Path $OutDir "backend\data"))) {
  Write-Host "Note: backend\data not found (fresh DB will be created on first run)."
}

# Shortcut scripts already in package: install.bat, start.bat
Copy-Item (Join-Path $Root "INSTALL-ANOTHER-PC.md") -Destination $OutDir -Force -ErrorAction SilentlyContinue

if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
Compress-Archive -Path $OutDir -DestinationPath $ZipPath -CompressionLevel Optimal
Remove-Item $OutDir -Recurse -Force

Write-Host ""
Write-Host "Done. Copy this zip to the other PC:"
Write-Host "  $ZipPath"
Write-Host ""
Write-Host "On the other PC: extract zip -> double-click install.bat -> then start.bat"
Write-Host "Google Sheet URL/secret/password stay the same (already in .env)."
