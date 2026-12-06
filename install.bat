@echo off
setlocal
cd /d "%~dp0"
title AI Digital Workforce - Installer
echo ==============================================
echo  AI Digital Workforce - Stage 1 installer
echo ==============================================

rem --- must be Administrator
net session >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: This installer must run as Administrator.
    echo Right-click install.bat and choose "Run as administrator".
    pause
    exit /b 1
)

rem --- find Python
set "PYCMD="
py -3 --version >nul 2>&1 && set "PYCMD=py -3"
if not defined PYCMD (
    python --version >nul 2>&1 && set "PYCMD=python"
)
if not defined PYCMD goto :nopython
goto :havepython

:nopython
echo.
echo Python 3 was not found on this computer.
where winget >nul 2>&1
if errorlevel 1 (
    echo Please install 64-bit Python 3.12 from https://www.python.org/downloads/windows/
    echo Tick "Add python.exe to PATH" during setup, then run install.bat again.
    pause
    exit /b 1
)
echo Installing Python 3.12 using winget ...
winget install -e --id Python.Python.3.12 --scope machine --accept-package-agreements --accept-source-agreements
if errorlevel 1 (
    echo Automatic Python installation failed. Install Python 3.12 manually from python.org
    pause
    exit /b 1
)
echo.
echo Python was installed. Please CLOSE this window and run install.bat again
echo Windows needs to refresh its settings to find the new Python.
pause
exit /b 0

:havepython
echo Using: %PYCMD%
%PYCMD% setup_installer.py %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" (
    echo Installation did not finish. Details are in logs\install.log
) else (
    echo Installation finished successfully.
)
pause
exit /b %RC%
