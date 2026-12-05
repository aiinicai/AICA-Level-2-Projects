@echo off
setlocal
cd /d "%~dp0"
title TJC SmartFiling

rem Fast path: environment already prepared
if exist ".venv\Scripts\pythonw.exe" if exist ".venv\.requirements.sha256" (
    start "" ".venv\Scripts\pythonw.exe" bootstrap.py
    exit /b 0
)

rem Find a compatible Python (3.13 .. 3.10) through the Python launcher, then python on PATH
set "PYW="
for %%V in (3.12 3.13 3.11 3.10) do (
    if not defined PYW (
        py -%%V -c "import sys" >nul 2>&1 && set "PYW=pyw -%%V"
    )
)
if not defined PYW (
    python -c "import sys; sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,13) else 1)" >nul 2>&1 && set "PYW=pythonw"
)

if not defined PYW (
    echo A compatible Python was not found.
    where winget >nul 2>&1
    if errorlevel 1 goto nopython
    echo Installing Python 3.12 for the current user from the official source ^(one time^)...
    winget install --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
    if errorlevel 1 goto nopython
    set PYW="%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
)

start "" %PYW% bootstrap.py
exit /b 0

:nopython
echo.
echo Python could not be installed automatically.
echo Please use TJC_SmartFiling_Setup.exe, which includes everything it needs.
pause
exit /b 1
