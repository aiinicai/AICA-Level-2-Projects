@echo off
setlocal
echo ============================================
echo  ComplianceRadar - Setup (Windows)
echo ============================================

where python >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python 3.11+ not found on PATH. Please install Python 3.11 or higher.
    pause
    exit /b 1
)

if not exist ".venv" (
    echo Creating virtual environment in .venv ...
    python -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt

echo.
echo Setup complete! Run the app with:
echo   .venv\Scripts\python.exe main.py
pause
