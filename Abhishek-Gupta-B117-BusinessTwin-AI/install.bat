@echo off
cd /d "%~dp0"
python -c "import sys; assert sys.version_info >= (3,11)" || goto failed
if not exist ".venv\Scripts\python.exe" python -m venv .venv || goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
powershell.exe -NoLogo -NoProfile -Command "$ErrorActionPreference = 'Stop'; $project = (Get-Location).Path; $shell = New-Object -ComObject WScript.Shell; $shortcut = $shell.CreateShortcut((Join-Path $project 'BusinessTwin AI.lnk')); $shortcut.TargetPath = Join-Path $project '.venv\Scripts\pythonw.exe'; $shortcut.Arguments = [string][char]34 + (Join-Path $project 'launch_app.pyw') + [char]34; $shortcut.WorkingDirectory = $project; $shortcut.IconLocation = (Join-Path $project 'static\BusinessTwin.ico') + ',0'; $shortcut.Description = 'Open BusinessTwin AI'; $shortcut.Save()"
if errorlevel 1 (
    echo Installation complete. Double-click launch.bat to open BusinessTwin AI.
) else (
    echo Installation complete. Double-click the BusinessTwin AI icon.
)
pause
exit /b 0
:failed
echo Installation failed. Check Python 3.11+ and package access.
pause
exit /b 1
