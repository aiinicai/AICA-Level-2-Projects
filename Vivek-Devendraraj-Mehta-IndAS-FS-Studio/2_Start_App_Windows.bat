@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Please run 1_Setup_Windows.bat first.
  pause
  exit /b 1
)
REM Opens IndAS FS Studio in its own window (no console). Use 2b_Start_In_Browser.bat to use the browser instead.
start "" ".venv\Scripts\pythonw.exe" ui\main.py
