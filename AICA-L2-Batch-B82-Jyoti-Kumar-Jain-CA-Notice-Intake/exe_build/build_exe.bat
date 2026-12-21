@echo off
REM ==================================================================
REM  CA Office Notice Intake - SETUP FILE THAT BUILDS THE WINDOWS .EXE
REM  Double-click this file. It needs Python 3.11 / 3.12 / 3.13 and
REM  an internet connection (to download the Python packages once).
REM  Result: dist\CA_Notice_Intake\CA_Notice_Intake.exe
REM ==================================================================
setlocal
cd /d "%~dp0.."
echo.
echo  Step 1 of 4: finding Python ...
set "PY="
py -3.12 -V >nul 2>nul
if not errorlevel 1 set "PY=py -3.12"
if not defined PY (
  py -3 -V >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
  python -V >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo  Python was not found. Install Python 3.12 from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" during installation. Then run this file again.
  pause
  exit /b 1
)
%PY% -V

echo.
echo  Step 2 of 4: creating a private build environment (.venv_build) ...
if not exist ".venv_build\Scripts\python.exe" %PY% -m venv .venv_build
if errorlevel 1 goto :fail
call ".venv_build\Scripts\activate.bat"

echo.
echo  Step 3 of 4: installing the packages (first time takes a few minutes) ...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :fail

echo.
echo  Step 4 of 4: building the .exe ...
pyinstaller --noconfirm --clean exe_build\ca_notice_intake.spec
if errorlevel 1 goto :fail

echo.
echo  ==============================================================
echo   DONE.  Your program is in:
echo     %CD%\dist\CA_Notice_Intake\CA_Notice_Intake.exe
echo   Double-click it. The browser opens with the login page.
echo   Demo login: demo_partner   Password: Demo-Only-Pass-2026
echo   To give it to someone, zip the whole dist\CA_Notice_Intake folder.
echo  ==============================================================
pause
exit /b 0

:fail
echo.
echo  The build stopped with an error. Read the message above, fix it, and run this file again.
pause
exit /b 1
