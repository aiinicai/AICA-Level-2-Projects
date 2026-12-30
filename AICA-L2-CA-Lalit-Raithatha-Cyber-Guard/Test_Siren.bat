@echo off
setlocal
title Cyber Guard - siren test
cd /d "%~dp0"
echo.
echo  Playing the siren for 10 seconds. A small window will open.
echo  If you hear nothing, check the speaker, the volume and mute.
echo.
if not exist "cyber_guard.py" goto exe
set "PY="
for /f "usebackq delims=" %%P in (`py -3 -c "import sys,tkinter;print(sys.executable)" 2^>nul`) do set "PY=%%P"
if not defined PY for /f "usebackq delims=" %%P in (`python -c "import sys,tkinter;print(sys.executable)" 2^>nul`) do set "PY=%%P"
if defined PY if not exist "%PY%" set "PY="
if not defined PY goto exe
"%PY%" "%~dp0cyber_guard.py" --test-siren
if errorlevel 1 goto failed
exit /b 0

:exe
if not exist "CyberGuard.exe" goto nopython
start "" /wait "%~dp0CyberGuard.exe" --test-siren
if errorlevel 1 goto failed
exit /b 0

:nopython
echo  The test cannot run: no Python 3 with tkinter was found, and
echo  CyberGuard.exe is not in this folder.
echo  Install Python from https://www.python.org/downloads/ and try again.
echo.
pause
exit /b 1

:failed
echo.
echo  The siren test did not finish. See the message above.
echo.
pause
exit /b 1
