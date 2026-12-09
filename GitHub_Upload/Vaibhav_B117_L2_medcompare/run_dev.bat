@echo off
rem Run MedCompare from source. If packages are missing, a dialog offers to pip-install them (source runs only).
rem Uses MEDCOMPARE_VENV or .\.venv when it exists, otherwise Python 3.12 / 3.11 from the py launcher.
setlocal EnableExtensions
cd /d "%~dp0"
set "VENV=%MEDCOMPARE_VENV%"
if "%VENV%"=="" set "VENV=%CD%\.venv"
set "PYEXE="
if exist "%VENV%\Scripts\python.exe" set "PYEXE=%VENV%\Scripts\python.exe"
if not defined PYEXE call :trypy 3.12
if not defined PYEXE call :trypy 3.11
if not defined PYEXE goto :nopython
"%PYEXE%" -m app.main %*
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" goto :end
echo.
echo MedCompare exited with code %RC%.
pause
:end
endlocal & exit /b %RC%

:nopython
echo Python 3.12 or 3.11 was not found. Install it from https://www.python.org/downloads/ and run this file again.
pause
exit /b 1

:trypy
py -%1 -c "import sys; print(sys.executable)" > "%TEMP%\medcompare_py.txt" 2>nul
if errorlevel 1 exit /b 0
set /p PYEXE=<"%TEMP%\medcompare_py.txt"
exit /b 0
