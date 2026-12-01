@echo off
title Nundi Staff Desk - Setup and Launch
echo ============================================================
echo   Nundi Staff Desk - Nundi ^& Associates
echo   CA Chintu Paul, Partner
echo ============================================================
echo.
echo Checking Python and installing required libraries...
python -m pip install --upgrade pip
python -m pip install openpyxl Pillow mss pynput reportlab
echo.
echo Optional libraries (pywin32, uiautomation) - safe to skip if not needed:
python -m pip install pywin32 uiautomation
echo.
echo Launching Nundi Staff Desk...
python "%~dp0Nundi_Staff_Desk.py"
if errorlevel 1 (
    echo.
    echo [ERROR] Application exited with an error. Please check Python installation.
    pause
)
