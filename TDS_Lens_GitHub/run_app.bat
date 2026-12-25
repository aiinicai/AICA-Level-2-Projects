@echo off
title TDS Lens
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.12 from python.org and tick "Add Python to PATH".
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe (
  echo First run: installing the libraries. This needs internet and takes a few minutes.
  python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo The libraries could not be installed. Check the internet connection and try again.
    rmdir /s /q .venv
    pause
    exit /b 1
  )
)
.venv\Scripts\python launcher.py
pause
