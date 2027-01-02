@echo off
title Shardul House
cd /d "%~dp0"
if not exist "main.py" goto notready
call "tools\prepare.bat"
if errorlevel 1 goto failed
start "" "%LOCALAPPDATA%\PayrollSimplifiedTools\Scripts\pythonw.exe" "%~dp0main.py"
exit /b 0
:notready
echo Please extract the zip file first: right-click it and choose "Extract All".
pause
exit /b 1
:failed
echo.
echo It could not be prepared. Please send a photo of this window.
pause
exit /b 1
