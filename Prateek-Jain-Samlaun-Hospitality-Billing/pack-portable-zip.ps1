# Zip dist\Samlaun-Portable for PCs that block Inno Setup (Error 5 / Temp policy).
# Run after build-exe.ps1. Also copies Install-Samlaun scripts into the folder.
# Also copies the latest Android debug APK into dist\ when present.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$DistRoot = Join-Path $Root "dist"
$Portable = Join-Path $DistRoot "Samlaun-Portable"
$Zip = Join-Path $DistRoot "Samlaun-Portable.zip"

if (-not (Test-Path $DistRoot)) { New-Item -ItemType Directory -Path $DistRoot | Out-Null }

if (-not (Test-Path (Join-Path $Portable "Samlaun.exe"))) {
  throw "dist\Samlaun-Portable missing. Run build-exe.ps1 first."
}

Copy-Item (Join-Path $Root "installer\Install-Samlaun.ps1") $Portable -Force
Copy-Item (Join-Path $Root "installer\Install-Samlaun.bat") $Portable -Force

@"
Samlaun — install on locked PCs (Error 5 / Temp blocked)
=======================================================

Option A (recommended on this PC):
  1. Extract this zip anywhere
  2. Double-click Install-Samlaun.bat
  3. App goes to your user folder, Start Menu + Desktop shortcuts,
     and appears in Settings → Apps

Option B (no install):
  1. Extract the zip
  2. Double-click Samlaun.exe

If Samlaun-Setup.exe shows "Unable to execute file in the temporary directory":
  that is Windows/antivirus blocking Temp. Use Option A or B instead.
"@ | Set-Content (Join-Path $Portable "README-INSTALL.txt") -Encoding UTF8

if (Test-Path $Zip) { Remove-Item $Zip -Force }
Compress-Archive -Path $Portable -DestinationPath $Zip -CompressionLevel Optimal

$ApkSrc = Join-Path $Root "Android app\app\build\outputs\apk\debug\app-debug.apk"
$ApkDst = Join-Path $DistRoot "Samlaun-app-debug.apk"
if (Test-Path $ApkSrc) {
  Copy-Item $ApkSrc $ApkDst -Force
  Write-Host "APK:     $ApkDst"
}

Write-Host "Created: $Zip"
Write-Host "Copy this ZIP to the other PC (not Samlaun-Setup.exe if Temp is blocked)."
