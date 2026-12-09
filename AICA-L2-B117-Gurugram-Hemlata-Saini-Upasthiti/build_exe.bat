@echo off
setlocal
title Upasthiti - build Upasthiti.exe
cd /d "%~dp0"

rem ------------------------------------------------------------------
rem  Builds Upasthiti.exe and copies it to the folder below.
rem  Your config.ini and data folder there are NEVER overwritten.
rem ------------------------------------------------------------------
set "TARGET=D:\App and tools\Upasthiti"

echo.
echo  Upasthiti - Attendance, Leave ^& Compliance, reconciled.
echo  Building Upasthiti.exe into "%TARGET%"
echo  This takes 5-15 minutes the first time.
echo.

where py >nul 2>nul
if errorlevel 1 (
  echo  Python is not installed. Install Python 3.12 from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" during installation. Then run this file again.
  pause
  exit /b 1
)

if not exist ".venv-build\Scripts\python.exe" (
  echo  [1/5] Creating a private Python environment for building...
  py -3 -m venv .venv-build
  if errorlevel 1 goto :failed
) else (
  echo  [1/5] Private Python environment found.
)

echo  [2/5] Installing the libraries (Django, PySide6, PyInstaller...)
".venv-build\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv-build\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 goto :failed

echo  [3/5] Checking the app with its automated tests...
".venv-build\Scripts\python.exe" -m pytest -q -x -p no:cacheprovider
if errorlevel 1 (
  echo.
  echo  Some tests failed, so the .exe was NOT built. Send the text above to your developer.
  pause
  exit /b 1
)

echo  [4/5] Building Upasthiti.exe...
".venv-build\Scripts\python.exe" -m PyInstaller upasthiti.spec --noconfirm --clean --distpath build\dist --workpath build\work
if errorlevel 1 goto :failed

echo  [5/5] Copying to "%TARGET%" (config.ini and data are kept)...
if not exist "%TARGET%" mkdir "%TARGET%"
robocopy "build\dist\Upasthiti" "%TARGET%" /E /NFL /NDL /NJH /NJS /NP /XD data /XF config.ini >nul
if errorlevel 8 goto :failed

rem ---- desktop shortcut with the Upasthiti icon
powershell -NoProfile -Command ^
  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Upasthiti.lnk');" ^
  "$s.TargetPath='%TARGET%\Upasthiti.exe'; $s.WorkingDirectory='%TARGET%';" ^
  "$s.IconLocation='%TARGET%\Upasthiti.exe,0'; $s.Description='Upasthiti - Attendance, Leave & Compliance, reconciled.'; $s.Save()" >nul 2>nul

echo.
echo  Done.  Upasthiti.exe is in "%TARGET%"
echo  A shortcut "Upasthiti" was put on the desktop.
echo  The first start asks you to create the Admin user.
echo.
pause
exit /b 0

:failed
echo.
echo  Something went wrong (see the messages above). Nothing in "%TARGET%" was deleted.
pause
exit /b 1
