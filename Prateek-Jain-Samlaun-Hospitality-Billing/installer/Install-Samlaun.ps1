# Install Samlaun without Inno Setup (works when Temp EXE is blocked).
# Run from inside the Samlaun-Portable folder:
#   Right-click Install-Samlaun.ps1 → Run with PowerShell
# Or double-click Install-Samlaun.bat

$ErrorActionPreference = "Stop"
$Source = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Test-Path (Join-Path $Source "Samlaun.exe"))) {
  throw "Samlaun.exe not found. Put this script inside the Samlaun-Portable folder."
}

$Dest = Join-Path $env:LOCALAPPDATA "Programs\Samlaun"
Write-Host "Installing to: $Dest"

New-Item -ItemType Directory -Path $Dest -Force | Out-Null

# Copy program files (keep existing .env / data on upgrade)
$exclude = @(".env", "data")
Get-ChildItem $Source -Force | ForEach-Object {
  if ($exclude -contains $_.Name) { return }
  $target = Join-Path $Dest $_.Name
  if ($_.PSIsContainer) {
    if (Test-Path $target) { Remove-Item $target -Recurse -Force }
    Copy-Item $_.FullName $target -Recurse -Force
  } else {
    Copy-Item $_.FullName $target -Force
  }
}

# First install: bring .env and data
foreach ($name in @(".env", "data")) {
  $srcPath = Join-Path $Source $name
  $dstPath = Join-Path $Dest $name
  if (-not (Test-Path $dstPath) -and (Test-Path $srcPath)) {
    Copy-Item $srcPath $dstPath -Recurse -Force
  }
}
if (-not (Test-Path (Join-Path $Dest "data"))) {
  New-Item -ItemType Directory -Path (Join-Path $Dest "data") | Out-Null
}

$Exe = Join-Path $Dest "Samlaun.exe"

# Start Menu shortcut
$StartMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$Wsh = New-Object -ComObject WScript.Shell
$lnk = $Wsh.CreateShortcut((Join-Path $StartMenu "Samlaun Food & Beverages.lnk"))
$lnk.TargetPath = $Exe
$lnk.WorkingDirectory = $Dest
$lnk.Description = "Samlaun Food & Beverages Billing"
$lnk.Save()

# Desktop shortcut
$Desktop = [Environment]::GetFolderPath("Desktop")
$lnk2 = $Wsh.CreateShortcut((Join-Path $Desktop "Samlaun Food & Beverages.lnk"))
$lnk2.TargetPath = $Exe
$lnk2.WorkingDirectory = $Dest
$lnk2.Description = "Samlaun Food & Beverages Billing"
$lnk2.Save()

# Uninstall helper
$UninstallPs1 = Join-Path $Dest "Uninstall-Samlaun.ps1"
@"
`$ErrorActionPreference = 'Stop'
`$App = '$Dest'
Remove-Item (Join-Path `$env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Samlaun Food & Beverages.lnk') -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Samlaun Food & Beverages.lnk') -Force -ErrorAction SilentlyContinue
Remove-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Samlaun' -Recurse -Force -ErrorAction SilentlyContinue
# Keep billing data by default — remove folder except data if you want wipe
Remove-Item `$App -Recurse -Force -ErrorAction SilentlyContinue
Write-Host 'Samlaun removed.'
"@ | Set-Content -Path $UninstallPs1 -Encoding UTF8

# Add or Remove Programs (per-user)
$reg = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Samlaun"
New-Item -Path $reg -Force | Out-Null
Set-ItemProperty $reg -Name "DisplayName" -Value "Samlaun Food & Beverages"
Set-ItemProperty $reg -Name "DisplayVersion" -Value "1.0.0"
Set-ItemProperty $reg -Name "Publisher" -Value "Samlaun Hospitality"
Set-ItemProperty $reg -Name "InstallLocation" -Value $Dest
Set-ItemProperty $reg -Name "DisplayIcon" -Value $Exe
Set-ItemProperty $reg -Name "UninstallString" -Value "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$UninstallPs1`""
Set-ItemProperty $reg -Name "NoModify" -Value 1 -Type DWord
Set-ItemProperty $reg -Name "NoRepair" -Value 1 -Type DWord

Write-Host ""
Write-Host "Installed OK."
Write-Host "  Folder:  $Dest"
Write-Host "  Start Menu + Desktop shortcuts created"
Write-Host "  Listed under Settings → Apps"
Write-Host ""
$launch = Read-Host "Launch Samlaun now? (Y/N)"
if ($launch -match '^[Yy]') {
  Start-Process -FilePath $Exe -WorkingDirectory $Dest
}
