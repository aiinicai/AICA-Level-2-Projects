@echo off
setlocal
cd /d "%~dp0"
set "MODE=%~1"
set "VENV=%LOCALAPPDATA%\NDAPracticeSuite\venv"
set "PY="
set "PYTHONDONTWRITEBYTECODE=1"
"%VENV%\Scripts\python.exe" -c "import sys" >nul 2>nul && goto :packages

rem Look for Python 3.10 or later: on the PATH first, then in the usual folders.
call :try py
call :try python
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*" "%ProgramFiles%\Python3*" "%SystemDrive%\Python3*" "%SystemDrive%\NDA_Tools\Python3*") do call :try "%%~D\python.exe"
if not defined PY goto :nopython
echo Setting up for the first time. Internet is needed once...
echo Using Python: %PY%
"%PY%" -m venv --clear "%VENV%" || goto :fail

:packages
"%VENV%\Scripts\python.exe" -c "import flask, openpyxl, waitress" >nul 2>nul && goto :run
echo Installing three packages. This can take a few minutes...
"%VENV%\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto :fail

:run
"%VENV%\Scripts\python.exe" app.py %MODE%
if errorlevel 1 goto :fail
exit /b 0

:try
if defined PY exit /b 0
"%~1" -c "import sys, venv; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)" >nul 2>nul && set "PY=%~1"
exit /b 0

:nopython
echo.
echo Python 3.10 or later was not found on this computer.
echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
echo Then double-click this file again.
pause
exit /b 1

:fail
echo.
echo The app did not start. Take a screenshot of this window.
pause
exit /b 1
