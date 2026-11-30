@echo off
rem RiskPulse pocket app: double-click this file. It serves the web app on this computer only and opens your browser.
cd /d "%~dp0"
title RiskPulse pocket app
echo.
echo  Starting the RiskPulse pocket app at http://localhost:8000 (this computer only).
echo  Keep this window open while you use it. Press Ctrl+C to stop.
echo.
where python >nul 2>&1
if errorlevel 1 (
  echo  Python was not found. Install it from python.org and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
python serve_pwa.py
echo.
pause
