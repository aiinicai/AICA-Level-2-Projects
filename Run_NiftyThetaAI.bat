@echo off
title NiftyThetaAI - Auto Launcher
color 0A

echo ==============================================
echo   NiftyThetaAI - Auto Setup and Launch
echo   AICA Level 2 Capstone Project
echo ==============================================
echo.

:: Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH.
    echo Please install Python from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during installation.
    pause
    exit /b 1
)

echo Python found.
echo.

:: Create virtual environment if it doesn't exist
if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo Failed to create virtual environment.
        pause
        exit /b 1
    )
)

echo Activating virtual environment...
call venv\Scripts\activate.bat

echo.
echo Installing / Updating dependencies...
python -m pip install --upgrade pip >nul
pip install -r requirements.txt

if errorlevel 1 (
    echo Failed to install dependencies.
    pause
    exit /b 1
)

echo.
echo ==============================================
echo   Launching NiftyThetaAI...
echo   The app will open in your browser.
echo   Press Ctrl+C in this window to stop the server.
echo ==============================================
echo.

streamlit run app.py

pause
