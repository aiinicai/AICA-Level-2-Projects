@echo off
REM Payroll Consolidation & Analytics Studio - one-click launcher.
REM
REM First run creates a private Python environment in
REM   %LOCALAPPDATA%\PayrollStudio\venv
REM and installs the packages:
REM   * from the "wheelhouse" folder next to this file when it exists
REM     (no internet needed - build it with make_wheelhouse.bat), or
REM   * from the internet otherwise (first run only).
REM After that the app runs fully offline on http://localhost:8501.
setlocal EnableExtensions
cd /d "%~dp0"
set "VENV=%LOCALAPPDATA%\PayrollStudio\venv"
set "PY=%VENV%\Scripts\python.exe"
set "MARK=%VENV%\installed-requirements.txt"

if exist "wheelhouse\" (
  set "REQ=requirements.lock.txt"
  set "PIPARGS=--no-index --find-links wheelhouse"
) else (
  set "REQ=requirements.txt"
  set "PIPARGS="
)

if not exist "%PY%" goto :create
REM Environment exists: reinstall only if the requirements changed since last time.
fc /b "%REQ%" "%MARK%" >nul 2>&1 || goto :install
goto :run

:create
echo Creating Python environment in %VENV% ...
set "WANT="
if exist "wheelhouse\PYTHON_VERSION.txt" set /p WANT=<"wheelhouse\PYTHON_VERSION.txt"
set "FOUND="
set "DONE="
REM Try the wheelhouse's Python first, then 3.13, 3.12, 3.11, 3.14, 3.15, then "python".
for %%V in (%WANT% 3.13 3.12 3.11 3.14 3.15) do call :tryvenv py -%%V
if not defined DONE call :tryvenv python
if defined DONE goto :install
if defined FOUND goto :venverr
goto :nopython

:tryvenv
REM %* is the Python command. Skips it if already done, missing or older than 3.11.
if defined DONE exit /b 0
%* -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 || exit /b 0
set "FOUND=1"
if exist "%VENV%" rmdir /s /q "%VENV%"
%* -m venv "%VENV%" && if exist "%PY%" (set "DONE=1" & exit /b 0)
echo   "%*" could not create the environment; trying the next Python.
if exist "%VENV%" rmdir /s /q "%VENV%"
exit /b 0

:install
echo Installing packages from %REQ% ...
if "%PIPARGS%"=="" "%PY%" -m pip install --disable-pip-version-check --upgrade pip
"%PY%" -m pip install --disable-pip-version-check %PIPARGS% -r "%REQ%"
if errorlevel 1 goto :piperr
copy /y "%REQ%" "%MARK%" >nul

:run
echo Starting the Studio on http://localhost:8501 - close this window to stop it.
"%PY%" -m streamlit run app.py --server.address localhost --browser.gatherUsageStats false
goto :eof

:nopython
echo.
echo Python 3.11 or newer was not found. Install it from python.org
echo (tick "Add python.exe to PATH" or keep the "py" launcher), then run this file again.
pause
goto :eof

:venverr
echo.
echo Python was found but could not create an environment in
echo   %VENV%
echo Check that the folder is writable and not blocked by antivirus, and that its
echo path is short - Windows limits file paths to 260 characters unless long paths
echo are enabled. Delete the folder if it exists and run this file again.
pause
goto :eof

:piperr
echo.
if "%PIPARGS%"=="" (
  echo Package installation failed. This first run needs an internet connection,
  echo or a "wheelhouse" folder built with make_wheelhouse.bat.
) else (
  echo Package installation from the wheelhouse folder failed. The wheelhouse must be
  echo built with the same Python version - see wheelhouse\PYTHON_VERSION.txt.
)
echo Run this file again after fixing the problem.
del "%MARK%" >nul 2>&1
pause
