@echo off
rem Creates a "GSTR 9 and 9C" shortcut (with the app icon) on your Desktop.
rem Uses dist\GSTR_9_9C.exe if you have built it, otherwise runs GSTR_9_9C.py with pythonw.
setlocal
set "APP=%~dp0"
if exist "%APP%dist\GSTR_9_9C.exe" goto exe
for /f "delims=" %%i in ('where pythonw 2^>nul') do set "PYW=%%i"
if not defined PYW (echo pythonw.exe not found. Install Python or build the exe first. & pause & exit /b 1)
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\GSTR 9 and 9C.lnk'); $s.TargetPath='%PYW%'; $s.Arguments='\"%APP%GSTR_9_9C.py\"'; $s.WorkingDirectory='%APP%'; $s.IconLocation='%APP%assets\gstr_9_9c.ico'; $s.Description='GSTR 9 and 9C Preparation'; $s.Save()"
goto done
:exe
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\GSTR 9 and 9C.lnk'); $s.TargetPath='%APP%dist\GSTR_9_9C.exe'; $s.WorkingDirectory='%APP%'; $s.IconLocation='%APP%assets\gstr_9_9c.ico'; $s.Description='GSTR 9 and 9C Preparation'; $s.Save()"
:done
echo Shortcut created on your Desktop.
pause
