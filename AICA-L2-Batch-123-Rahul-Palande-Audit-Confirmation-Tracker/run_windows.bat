@echo off
cd /d "%~dp0"
set "PY="
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Python is not installed. Install Python 3.12 from python.org, tick "Add python.exe to PATH", then run this file again.
  pause
  exit /b 1
)
echo Installing what the app needs (first run only)...
%PY% -m pip install -r requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 (
  echo Could not install Flask. Check that the internet is on.
  pause
  exit /b 1
)
echo Starting Audit Confirmation Tracker. Your browser will open by itself.
echo Keep this window open while you use the app. Press Ctrl+C to stop.
%PY% app.py
pause
