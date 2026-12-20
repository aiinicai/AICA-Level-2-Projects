@echo off
setlocal
cd /d "%~dp0"
python --version > academic_environment.txt 2>&1
python -m pip freeze >> academic_environment.txt 2>&1
python -m pytest -q -rs > academic_windows_results.txt 2>&1
set "RC=%ERRORLEVEL%"
type academic_windows_results.txt
echo Exit code: %RC%
pause
exit /b %RC%
