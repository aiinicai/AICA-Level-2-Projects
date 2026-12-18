# Shortcuts, optional auto-start and the firewall rule for LAN / Wi-Fi access
$dir = $PSScriptRoot
$port = 8765
try { $port = [int](Get-Content "$dir\config.json" -Raw | ConvertFrom-Json).port } catch {}
$ws = New-Object -ComObject WScript.Shell

function New-Link($path, $arguments) {
    $s = $ws.CreateShortcut($path)
    $s.TargetPath = "$env:WINDIR\System32\wscript.exe"
    $s.Arguments = $arguments
    $s.WorkingDirectory = $dir
    $s.IconLocation = "$env:WINDIR\System32\shell32.dll,165"
    $s.Save()
}

$desktop = [Environment]::GetFolderPath('Desktop')
$menu = [Environment]::GetFolderPath('Programs')
New-Link "$desktop\Fixed Asset Register.lnk" "`"$dir\Start FAR.vbs`""
New-Link "$menu\Fixed Asset Register.lnk" "`"$dir\Start FAR.vbs`""
New-Link "$menu\Stop Fixed Asset Register.lnk" "`"$dir\Stop FAR.vbs`""

$startup = Join-Path ([Environment]::GetFolderPath('Startup')) "Fixed Asset Register.lnk"
$answer = Read-Host " Start the server automatically when this computer starts? (Y/N)"
if ($answer -match '^[Yy]') { New-Link $startup "`"$dir\Start FAR.vbs`" --no-browser" }
elseif (Test-Path $startup) { Remove-Item $startup }

Write-Host " Allowing other computers on the LAN / Wi-Fi (click Yes on the Windows prompt)..."
$rule = 'Fixed Asset Register'
$cmd = "/c netsh advfirewall firewall delete rule name=`"$rule`" & netsh advfirewall firewall add rule name=`"$rule`" dir=in action=allow protocol=TCP localport=$port profile=private,domain"
try { Start-Process cmd.exe -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList $cmd }
catch { Write-Host " Firewall rule was not added. Run INSTALL.bat again and click Yes to use it on LAN." }
