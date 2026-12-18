@echo off
setlocal
title GST Reconciliation MVP - Streamlit

REM Run this BAT from the folder containing the Python app.
cd /d "%~dp0"

set "APP=GST_Reconciliation_Streamlit_UserDecisionRefresh_Workflow.py"

if not exist "%APP%" (
    echo ERROR: Application file not found:
    echo   %APP%
    echo.
    echo Keep this BAT file in the same folder as the Python application.
    pause
    exit /b 1
)

where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python was not found in PATH.
    echo Install Python 3.11 or later and enable "Add Python to PATH".
    pause
    exit /b 1
)

echo Checking required Python packages...
python -c "import streamlit, pandas, openpyxl" >nul 2>nul
if errorlevel 1 (
    echo Installing required packages: Streamlit, pandas, openpyxl
    python -m pip install --upgrade pip
    python -m pip install streamlit pandas openpyxl
    if errorlevel 1 (
        echo.
        echo ERROR: Package installation failed. Check your internet connection
        echo or install the packages manually using the README instructions.
        pause
        exit /b 1
    )
)

echo.
echo Starting GST Reconciliation MVP in Streamlit...
echo Your browser should open automatically at http://localhost:8501
echo To stop the application, close this window or press Ctrl+C.
echo.
python -m streamlit run "%APP%"

if errorlevel 1 (
    echo.
    echo Streamlit exited with an error. Review the message above.
    pause
)
endlocal
