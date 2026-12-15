@echo off
REM Runs the automated tests and shows coverage.
cd /d "%~dp0"
set "VENV=%LOCALAPPDATA%\PF_Wage_Checker_venv"
if not exist "%VENV%\Scripts\python.exe" (
  echo Run run_app.bat once first to set up Python packages.
  pause
  exit /b 1
)
"%VENV%\Scripts\python" -m pip install -r requirements-dev.txt --quiet
"%VENV%\Scripts\python" -m pytest --cov=pfwage --cov-report=term-missing
pause
