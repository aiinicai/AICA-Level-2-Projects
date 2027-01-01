@echo off
setlocal
cd /d "%~dp0"
echo.
echo  FinLens - Python environment setup
echo  ---------------------------------
where py >nul 2>nul
if not errorlevel 1 (
  py -3.11 --version >nul 2>nul
  if not errorlevel 1 goto use_py
)
where python >nul 2>nul
if not errorlevel 1 (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
  if not errorlevel 1 goto use_python
)
echo ERROR: Python 3.11 or newer was not found.
echo Install Python 3.11+ from https://www.python.org/downloads/windows/
echo During installation, select "Add Python to PATH".
pause
exit /b 1

:use_py
py -3.11 setup.py
if errorlevel 1 goto failed
goto success

:use_python
python setup.py
if errorlevel 1 goto failed
goto success

:failed
echo.
echo Setup failed. Check the error above and your internet connection.
pause
exit /b 1

:success
echo.
echo Setup completed successfully. Now run start.bat.
pause
exit /b 0
