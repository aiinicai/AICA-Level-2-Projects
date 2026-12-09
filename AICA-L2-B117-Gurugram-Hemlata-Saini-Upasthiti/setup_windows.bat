@echo off
title Upasthiti - first-time setup
cd /d "%~dp0"
echo.
echo  Upasthiti - Attendance, Leave ^& Compliance, reconciled.
echo  First-time setup. This takes a few minutes.
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo  Python is not installed. Install Python 3.12 from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" during installation. Then run this file again.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo  Creating a private Python environment...
  py -3 -m venv .venv
)
echo  Installing the libraries Upasthiti needs...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo  Installing failed. Check the internet connection and run this file again.
  pause
  exit /b 1
)
echo.
echo  Creating the database tables and the first Admin user...
".venv\Scripts\python.exe" run_server.py --setup
pause
