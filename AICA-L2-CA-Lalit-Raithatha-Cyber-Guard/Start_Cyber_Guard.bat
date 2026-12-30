@echo off
setlocal
title Cyber Guard
cd /d "%~dp0"
if not exist "cyber_guard.py" goto exe

rem --- find a Python 3 that has tkinter
set "PY="
for /f "usebackq delims=" %%P in (`py -3 -c "import sys,tkinter;print(sys.executable)" 2^>nul`) do set "PY=%%P"
if not defined PY for /f "usebackq delims=" %%P in (`python -c "import sys,tkinter;print(sys.executable)" 2^>nul`) do set "PY=%%P"
if defined PY if not exist "%PY%" set "PY="
if not defined PY goto exe

rem --- pythonw.exe runs the app without a black window
for %%F in ("%PY%") do set "PYW=%%~dpFpythonw.exe"
if not exist "%PYW%" set "PYW=%PY%"
start "" "%PYW%" "%~dp0cyber_guard.py"
if errorlevel 1 goto failed
exit /b 0

:exe
if not exist "CyberGuard.exe" goto nopython
start "" "%~dp0CyberGuard.exe"
if errorlevel 1 goto failed
exit /b 0

:nopython
echo.
echo  Cyber Guard cannot start.
echo.
echo  This PC has no Python 3 with tkinter, or cyber_guard.py is not in
echo  this folder, and CyberGuard.exe is not here either.
echo.
echo  Do ONE of these:
echo    1. Install Python from https://www.python.org/downloads/
echo       and tick "Add python.exe to PATH" during setup.
echo    2. Copy CyberGuard.exe, made with Build_EXE.bat, into this folder.
echo.
echo  Then double-click this file again.
echo.
pause
exit /b 1

:failed
echo.
echo  Windows could not start Cyber Guard. See the message above.
echo  Log file: "%LOCALAPPDATA%\CyberGuard\cyber_guard.log"
echo.
pause
exit /b 1
