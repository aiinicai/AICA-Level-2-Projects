@echo off
cd /d "%~dp0"
if exist JobTracker.exe (
  start "" JobTracker.exe
) else (
  py -3.12 job_tracker.py
  if errorlevel 1 pause
)
