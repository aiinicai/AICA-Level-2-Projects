@echo off
rem Double-click this to open Sales Performance Studio.
cd /d "%~dp0..\6_Source_Code"
set PYCMD=python
if exist "%LOCALAPPDATA%\SalesStudio\venv\Scripts\python.exe" set PYCMD="%LOCALAPPDATA%\SalesStudio\venv\Scripts\python.exe"
echo Starting Sales Performance Studio. Please wait for the window.
echo The very first start can take up to a minute.
%PYCMD% app.py
if errorlevel 1 (
  echo.
  echo Something went wrong. Double-click HELP_Check_My_Setup.bat, then look at crash_log.txt in 6_Source_Code.
  pause
)
