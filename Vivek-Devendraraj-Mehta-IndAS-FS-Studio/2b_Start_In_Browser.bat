@echo off
title IndAS FS Studio (browser)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Please run 1_Setup_Windows.bat first.
  pause
  exit /b 1
)
echo Starting IndAS FS Studio on this computer only (http://127.0.0.1:8600) ...
echo Keep this window open while you use the app. Use Quit in the app (or close this window) to stop it.
".venv\Scripts\python.exe" ui\main.py --browser
