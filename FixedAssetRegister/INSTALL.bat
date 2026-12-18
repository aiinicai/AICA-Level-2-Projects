@echo off
setlocal
cd /d "%~dp0"
title Fixed Asset Register - Installation
echo.
echo  Installing Fixed Asset Register. Internet connection is needed once.
echo.

set "PY="
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo  Python not found. Downloading and installing Python...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set PY="%LocalAppData%\Programs\Python\Python312\python.exe"
)
if not defined PY goto nopython
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" || goto nopython

if exist ".venv\Scripts\python.exe" ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1 || rmdir /s /q .venv
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv || goto failed

echo  Downloading libraries...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto failed

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1"
echo.
echo  Installation complete. The register will now open in your browser.
start "" wscript.exe "%~dp0Start FAR.vbs"
pause
exit /b 0

:nopython
echo.
echo  Python 3.9 or newer is needed. Install it from https://www.python.org/downloads/
echo  (tick "Add python.exe to PATH"), then run INSTALL.bat again.
pause
exit /b 1

:failed
echo.
echo  Installation failed. Check the internet connection and run INSTALL.bat again.
pause
exit /b 1
