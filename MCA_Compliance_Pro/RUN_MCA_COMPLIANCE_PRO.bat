@echo off
setlocal
title MCA Compliance Pro - Setup and Launch
cd /d "%~dp0"
echo ==================================================
echo          MCA COMPLIANCE PRO - SETUP
echo ==================================================
where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher not found. Install Python 3.11 or newer from https://www.python.org/downloads/
  echo During installation, enable "Add Python to PATH".
  pause
  exit /b 1
)
py -3 -c "import tkinter, sqlite3" >nul 2>nul
if errorlevel 1 (
  echo Python Tkinter is not available. Reinstall Python and include Tcl/Tk support.
  pause
  exit /b 1
)
echo Installing optional packages...
py -3 -m pip install --upgrade pip
py -3 -m pip install -r requirements.txt
if errorlevel 1 (
  echo Optional package installation failed. The core app can still run without these packages.
)
echo Launching MCA Compliance Pro...
py -3 mca_compliance_pro.py
if errorlevel 1 (
  echo Application exited with an error. Review the message above.
  pause
)
endlocal
