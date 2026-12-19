@echo off
REM DocVault AI - one-time setup: creates a local virtual environment and installs
REM the pinned dependencies. Nothing is uploaded; pip downloads packages from PyPI only.
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    set "PYLAUNCH=py -3"
) else (
    set "PYLAUNCH=python"
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment in .venv ...
    %PYLAUNCH% -m venv .venv
    if errorlevel 1 (
        echo ERROR: Could not create the virtual environment. Install Python 3.11+ from python.org first.
        exit /b 1
    )
)

echo Installing dependencies ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Dependency installation failed. See the messages above.
    exit /b 1
)

echo.
echo Setup complete. Optional: install Tesseract OCR (UB Mannheim build) for scanned documents.
echo Start the application with run.bat
endlocal
