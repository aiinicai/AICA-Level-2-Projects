# Creates "Utility Hub" shortcuts (Desktop + Start menu) that open the app with its icon,
# without a console window. Run it through "Create Desktop Shortcut.bat".
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$main = Join-Path $root 'src\main.py'
$icon = Join-Path $root 'UH_Icon.ico'

$runner = Get-Command pyw.exe -ErrorAction SilentlyContinue
$arguments = "-3 `"$main`""
if (-not $runner) {
    $runner = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    $arguments = "`"$main`""
}
if (-not $runner) {
    Write-Host 'Python was not found. Install it from https://www.python.org/downloads/ and tick "Add Python to PATH".'
    exit 1
}

$shell = New-Object -ComObject WScript.Shell
$places = @(
    [Environment]::GetFolderPath('Desktop'),
    (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs')
)
foreach ($dir in $places) {
    $lnk = $shell.CreateShortcut((Join-Path $dir 'Utility Hub.lnk'))
    $lnk.TargetPath = $runner.Source
    $lnk.Arguments = $arguments
    $lnk.WorkingDirectory = Join-Path $root 'src'
    $lnk.IconLocation = "$icon,0"
    $lnk.Description = 'Utility Hub - daily calculator and converter'
    $lnk.Save()
}
Write-Host ''
Write-Host '  Done! "Utility Hub" is now on your Desktop and in the Start menu.'
Write-Host '  Tip: right-click it in the Start menu to pin it to the taskbar.'
