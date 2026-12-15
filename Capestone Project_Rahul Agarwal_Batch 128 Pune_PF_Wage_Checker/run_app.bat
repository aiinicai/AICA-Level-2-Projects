@echo off
REM PF Wage Ceiling and Labour Code Checker - double-click to start.
cd /d "%~dp0"
REM Packages go outside OneDrive so OneDrive does not try to sync them.
set "VENV=%LOCALAPPDATA%\PF_Wage_Checker_venv"

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python 3.10 or newer was not found.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH",
  echo then double-click this file again.
  echo.
  pause
  exit /b 1
)

if not exist "%VENV%\Scripts\python.exe" (
  echo.
  echo FIRST-TIME SETUP: downloading the packages the app needs.
  echo This takes about 2-3 minutes and needs internet. Please wait...
  echo.
  python -m venv "%VENV%" || goto :setupfail
  "%VENV%\Scripts\python" -m pip install --upgrade pip --quiet
  "%VENV%\Scripts\python" -m pip install -r requirements.txt || goto :setupfail
  echo.
  echo Setup finished.
)

echo.
echo Starting the app... your browser will open at http://localhost:8501
echo KEEP THIS WINDOW OPEN while you use the app. Close it to stop the app.
echo.
start "" cmd /c "timeout /t 8 /nobreak >nul & start http://localhost:8501"
"%VENV%\Scripts\python" -m streamlit run app.py --server.headless true
pause
exit /b 0

:setupfail
echo.
echo Setup failed. Check your internet connection and try again.
echo If it keeps failing, delete the folder %VENV% and run this file again.
pause
exit /b 1
