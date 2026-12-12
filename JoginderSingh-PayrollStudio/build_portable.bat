@echo off
REM Build the portable Windows edition of Payroll Studio:
REM   dist\PayrollStudio-<version>-portable\        (folder - double-click "Payroll Studio.exe")
REM   dist\PayrollStudio-<version>-portable.zip     (the same folder, zipped, to send to others)
REM   dist\PayrollStudio-<version>-setup.exe        (only if Inno Setup 6 is installed)
REM
REM Needs internet the first time (downloads the official embeddable Python and the
REM packages; both are cached in build\cache). Extra options are passed through, e.g.
REM   build_portable.bat --python 3.12
setlocal EnableExtensions
cd /d "%~dp0"

set "PY=%LOCALAPPDATA%\PayrollStudio\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py -3"
%PY% -c "import sys, PIL; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 (
  echo Run run.bat once first - the build uses the Studio's own Python environment.
  exit /b 1
)
%PY% tools\build_portable.py %*
if errorlevel 1 (
  echo.
  echo Build FAILED - see the messages above.
  exit /b 1
)
echo.
echo Done. Send the zip from the dist folder to the other person.
