@echo off
REM Run the automated test suite with the Studio's own Python environment.
REM
REM The reference acceptance tests (Apr26.xlsx / May26.xlsx) run when the files
REM are in tests\reference or when STUDIO_REF_DIR points to their folder:
REM   set STUDIO_REF_DIR=D:\path\to\folder
REM   run_tests.bat
REM Otherwise those tests are reported as skipped.
setlocal EnableExtensions
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\PayrollStudio\venv\Scripts\python.exe"
if not exist "%PY%" (
  echo The Studio environment does not exist yet. Run run.bat once first.
  exit /b 1
)
"%PY%" -m pytest -q -p no:cacheprovider -rs %*
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (echo All tests passed.) else (echo Some tests FAILED - see above.)
exit /b %RC%
