@echo off
setlocal
title Cyber Guard - build EXE
cd /d "%~dp0"
echo.
echo  This makes CyberGuard.exe. It takes a few minutes.
echo  Internet is needed once, to download the free PyInstaller tool.
echo.
if not exist "cyber_guard.py" goto nofile
set "PY="
for /f "usebackq delims=" %%P in (`py -3 -c "import sys,tkinter;print(sys.executable)" 2^>nul`) do set "PY=%%P"
if not defined PY for /f "usebackq delims=" %%P in (`python -c "import sys,tkinter;print(sys.executable)" 2^>nul`) do set "PY=%%P"
if defined PY if not exist "%PY%" set "PY="
if not defined PY goto nopython
echo  Using "%PY%"

rem --- everything temporary goes in one folder that is removed at the end
set "WORK=%TEMP%\CyberGuard_build"
if exist "%WORK%" rmdir /s /q "%WORK%"
mkdir "%WORK%"
if errorlevel 1 goto failed

echo.
echo  Step 1 of 3: preparing
"%PY%" -m venv "%WORK%\venv"
if errorlevel 1 goto failed
set "VPY=%WORK%\venv\Scripts\python.exe"

echo  Step 2 of 3: downloading PyInstaller
"%VPY%" -m pip install --disable-pip-version-check --quiet pyinstaller
if errorlevel 1 goto nonet

echo  Step 3 of 3: building
"%VPY%" cyber_guard.py --make-icon "%WORK%\cyberguard.ico"
if errorlevel 1 goto failed
"%VPY%" -m PyInstaller --noconfirm --clean --onefile --windowed --log-level WARN --name CyberGuard --icon "%WORK%\cyberguard.ico" --distpath "%WORK%\dist" --workpath "%WORK%\work" --specpath "%WORK%" "%~dp0cyber_guard.py"
if errorlevel 1 goto failed
if not exist "%WORK%\dist\CyberGuard.exe" goto failed
copy /y "%WORK%\dist\CyberGuard.exe" "%~dp0CyberGuard.exe" >nul
if errorlevel 1 goto inuse
rmdir /s /q "%WORK%"
echo.
echo  DONE. CyberGuard.exe is in this folder:
echo  "%~dp0"
echo  Copy that one file to any Windows 10/11 PC. Python is not needed there.
echo.
pause
exit /b 0

:nofile
echo  cyber_guard.py is not in this folder. Keep all the files together.
goto stop

:nopython
echo  Python 3 with tkinter was not found.
echo  Install it from https://www.python.org/downloads/ and tick
echo  "Add python.exe to PATH" during setup. Then run this file again.
goto stop

:nonet
echo.
echo  PyInstaller could not be downloaded. Check the internet connection.
echo  An office firewall or proxy may also block pypi.org.
goto stop

:inuse
echo.
echo  The new EXE could not replace the old one. Turn Auto-protect off, click
echo  Exit in Cyber Guard, then run this file again.
goto stop

:failed
echo.
echo  The EXE was not made. The message above shows the reason.

:stop
echo.
pause
exit /b 1
