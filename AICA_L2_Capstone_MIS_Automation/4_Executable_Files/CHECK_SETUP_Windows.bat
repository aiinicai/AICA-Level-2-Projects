@echo off
setlocal EnableExtensions
title MIS Automation - setup check
cd /d "%~dp0"
echo.
echo  ==============================================================
echo    SETUP CHECK: Python, libraries and a full test run
echo  ==============================================================
echo.
echo %~dp0 | find /i ".zip" >nul
if not errorlevel 1 goto :inzip

set "PYCMD="
for %%C in ("py -3.13" "py -3.12" "py -3.11" "py -3.14" "py -3" "python" "python3") do call :try %%C
if not defined PYCMD goto :nopy
for /f "delims=" %%V in ('%PYCMD% -c "import sys;print(sys.version.split()[0])"') do set "PYVER=%%V"
echo  Python %PYVER% found  [%PYCMD%]
echo.
set "VDIR=%LOCALAPPDATA%\MIS_Automation_Dashboard\venv"
set "VPY=%VDIR%\Scripts\python.exe"
if exist "%VPY%" ( "%VPY%" -m pip install --no-index --no-deps pip >nul 2>nul || rmdir /s /q "%VDIR%" )
if exist "%VPY%" goto :haveenv
echo  Creating a private Python environment (first run only, about 30 seconds) ...
echo  Location: %VDIR%
%PYCMD% -m venv "%VDIR%" >nul 2>nul
"%VPY%" -m pip install --no-index --no-deps pip >nul 2>nul
if errorlevel 1 (
  echo  [note] Private environment is not usable - using your main Python instead.
  set "VPY=%PYCMD%"
)
:haveenv

%VPY% app.py --check
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (echo  RESULT: everything works. Use START_HERE_Windows.bat to open the dashboard.) else (echo  RESULT: problem found - read the message above and send a screenshot of this window to your trainer / to Claude.)
pause
exit /b %RC%

:try
if defined PYCMD goto :eof
%~1 -c "import sys;sys.exit(0 if sys.version_info>=(3,9) else 1)" >nul 2>nul
if not errorlevel 1 set "PYCMD=%~1"
goto :eof

:nopy
echo  ------------------------------------------------------------------
echo   Python 3.9 or newer was NOT found on this computer.
echo   1. Open https://www.python.org/downloads/ and install Python.
echo   2. On the first installer screen TICK "Add python.exe to PATH".
echo   3. Close this window and double-click this file again.
echo   (If the Microsoft Store opened instead, close it - install from python.org.)
echo  ------------------------------------------------------------------
pause
exit /b 1

:inzip
echo  ------------------------------------------------------------------
echo   This file is being run from INSIDE the zip file.
echo   Right-click the zip  ->  "Extract All..."  ->  open the extracted folder
echo   and double-click this file again.
echo  ------------------------------------------------------------------
pause
exit /b 1
