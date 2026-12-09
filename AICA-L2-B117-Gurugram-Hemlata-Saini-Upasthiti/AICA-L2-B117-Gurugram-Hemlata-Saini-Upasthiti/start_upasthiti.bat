@echo off
title Upasthiti - Attendance, Leave ^& Compliance, reconciled.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo  Upasthiti is not set up yet. Please run setup_windows.bat first.
  pause
  exit /b 1
)
start "" /b cmd /c "timeout /t 4 >nul & start http://localhost:8000"
".venv\Scripts\python.exe" run_server.py
pause
