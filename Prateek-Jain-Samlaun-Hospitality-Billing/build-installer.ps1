# Build Samlaun-Setup.exe (Windows installer → Add or Remove Programs)
# Prerequisites: Desktop\Samlaun-Portable from build-exe.ps1
# Usage:
#   powershell -ExecutionPolicy Bypass -File .\build-installer.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Portable = Join-Path $env:USERPROFILE "Desktop\Samlaun-Portable"
$Iss = Join-Path $Root "installer\Samlaun.iss"
$OutSetup = Join-Path $env:USERPROFILE "Desktop\Samlaun-Setup.exe"

function Find-ISCC {
  $candidates = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
  )
  foreach ($c in $candidates) {
    if (Test-Path $c) { return $c }
  }
  $cmd = Get-Command iscc -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  return $null
}

if (-not (Test-Path (Join-Path $Portable "Samlaun.exe"))) {
  Write-Host "Portable folder missing. Building it first..."
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "build-exe.ps1")
  if (-not (Test-Path (Join-Path $Portable "Samlaun.exe"))) {
    throw "Samlaun-Portable not found on Desktop. Run build-exe.ps1 first."
  }
}

$iscc = Find-ISCC
if (-not $iscc) {
  Write-Host "Inno Setup not found. Installing via winget..."
  winget install --id JRSoftware.InnoSetup -e --accept-package-agreements --accept-source-agreements
  $iscc = Find-ISCC
  if (-not $iscc) {
    throw "Inno Setup install failed. Install from https://jrsoftware.org/isinfo.php then re-run."
  }
}

# Patch PortableDir in .iss to this user's Desktop path
$issText = Get-Content $Iss -Raw -Encoding UTF8
$portableEscaped = $Portable -replace '\\', '\\'
$issText = $issText -replace '#define PortableDir ".*"', "#define PortableDir `"$Portable`""
$TempIss = Join-Path $env:TEMP "Samlaun-build.iss"
Set-Content -Path $TempIss -Value $issText -Encoding UTF8

Write-Host "Compiling installer with: $iscc"
Write-Host "Source: $Portable"
& $iscc $TempIss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compile failed" }

if (-not (Test-Path $OutSetup)) {
  # Inno may write to Desktop from OutputDir in iss
  $alt = Join-Path $env:USERPROFILE "Desktop\Samlaun-Setup.exe"
  if (-not (Test-Path $alt)) { throw "Samlaun-Setup.exe not found on Desktop" }
}

Write-Host ""
Write-Host "DONE. Installer ready:"
Write-Host "  $OutSetup"
Write-Host ""
Write-Host "Copy ONLY Samlaun-Setup.exe to the other PC, run it,"
Write-Host "and Samlaun will appear under Settings → Apps (Add or Remove Programs)."
