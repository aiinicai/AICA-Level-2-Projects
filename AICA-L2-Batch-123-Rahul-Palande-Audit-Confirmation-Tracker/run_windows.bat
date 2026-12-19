@echo off
cd /d "%~dp0"
echo Installing what the app needs (first run only)...
py -m pip install -r requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 (
  echo Could not install Flask. Check that Python is installed and the internet is on.
  pause
  exit /b 1
)
echo Starting Audit Confirmation Tracker. Your browser will open by itself.
echo Keep this window open while you use the app. Press Ctrl+C to stop.
py app.py
pause
