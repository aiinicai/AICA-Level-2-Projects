@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\uvicorn.exe" (
  echo Run install.bat first on this PC.
  pause
  exit /b 1
)
if not exist "frontend\node_modules" (
  echo Run install.bat first on this PC.
  pause
  exit /b 1
)

echo Starting Samlaun quietly (no console windows^)...
echo Logs: %CD%\logs\
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_hidden.ps1"

echo Opened http://localhost:5173
echo To stop: run stop.bat
exit /b 0
