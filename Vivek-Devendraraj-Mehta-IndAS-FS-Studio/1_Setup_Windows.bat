@echo off
title IndAS FS Studio - One-time setup
cd /d "%~dp0"
echo ============================================================
echo   IndAS FS Studio - one-time setup
echo   Installs the libraries into a private folder (.venv) inside
echo   this folder only. Nothing else on the PC is changed.
echo ============================================================
where python >nul 2>nul
if errorlevel 1 (
  echo Python not found. Install Python 3.13 from https://www.python.org/downloads/
  echo During install, TICK "Add python.exe to PATH".
  pause
  exit /b 1
)
python --version
if not exist ".venv" (
  echo Creating private environment in .venv ...
  python -m venv .venv
)
call ".venv\Scripts\activate.bat"
if exist "wheelhouse" (
  echo Installing from the local wheelhouse folder - no internet needed ...
  python -m pip install --no-index --find-links wheelhouse -r requirements.txt
) else (
  echo Installing pinned packages from the official PyPI index ...
  python -m pip install -r requirements.txt
)
if errorlevel 1 (
  echo Setup failed. See messages above.
  pause
  exit /b 1
)
echo.
echo Setup complete. Now double-click 2_Start_App_Windows.bat
pause
