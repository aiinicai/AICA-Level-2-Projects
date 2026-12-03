@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
set "PYTHONUTF8=1"
call "%~dp0runtime_paths.bat"
if errorlevel 1 goto failed
if not exist "%PL_ROOT%\" mkdir "%PL_ROOT%"
if errorlevel 1 goto failed
if not exist "%PL_TMP%\" mkdir "%PL_TMP%"
if errorlevel 1 goto failed
set "TEMP=%PL_TMP%"
set "TMP=%PL_TMP%"
echo PeerLens Assurance 1.3.0 - Professional Edition
echo Created by: CA SIDDHI PAREKH
echo Dedicated runtime: "%PL_ENV%"
echo The previous project-local .venv will not be used or deleted.
if exist "%PL_READY%" if exist "%PL_PY%" goto install
if exist "%PL_READY%" del /q "%PL_READY%"
rem Choose a supported Windows x64 interpreter before creating the environment.
where py >nul 2>nul
if errorlevel 1 goto fallback
py -3.12 -c "import sys,struct; assert sys.platform=='win32' and struct.calcsize('P')==8" >nul 2>nul
if not errorlevel 1 goto create312
py -3.13 -c "import sys,struct; assert sys.platform=='win32' and struct.calcsize('P')==8" >nul 2>nul
if not errorlevel 1 goto create313
:fallback
where python >nul 2>nul
if errorlevel 1 goto no_python
python -c "import sys,struct; assert sys.platform=='win32' and sys.version_info[:2] in ((3,12),(3,13)) and struct.calcsize('P')==8" >nul 2>nul
if errorlevel 1 goto no_python
python -c "import os; assert len(os.environ['PL_ENV'])<=85, 'LocalAppData path unusually long; contact support'"
if errorlevel 1 goto failed
python -m venv --clear "%PL_ENV%"
if errorlevel 1 goto failed
goto install
:create312
py -3.12 -c "import os; assert len(os.environ['PL_ENV'])<=85, 'LocalAppData path unusually long; contact support'"
if errorlevel 1 goto failed
py -3.12 -m venv --clear "%PL_ENV%"
if errorlevel 1 goto failed
goto install
:create313
py -3.13 -c "import os; assert len(os.environ['PL_ENV'])<=85, 'LocalAppData path unusually long; contact support'"
if errorlevel 1 goto failed
py -3.13 -m venv --clear "%PL_ENV%"
if errorlevel 1 goto failed
:install
if exist "%PL_READY%" del /q "%PL_READY%"
"%PL_PY%" -m pip install --disable-pip-version-check -r "%~dp0requirements.txt"
if errorlevel 1 goto failed
"%PL_PY%" -m pip check
if errorlevel 1 goto failed
"%PL_PY%" -c "from PySide6.QtWidgets import QApplication; import openpyxl,xlrd,cryptography,argon2,reportlab,xlsxwriter; print('PeerLens runtime libraries verified.')"
if errorlevel 1 goto failed
>"%PL_READY%" echo PeerLens 1.2.0 R1 runtime verified
if not exist "%PL_READY%" goto failed
echo.
echo INSTALLATION SUCCESSFUL. Double-click run_application.bat.
pause
exit /b 0
:no_python
echo Python 3.12 or 3.13 x64 is required. Install a supported Python from python.org.
goto failed
:failed
echo.
echo Installation did not complete. The old project .venv and your projects were not changed.
echo Rerunning this installer rebuilds only its dedicated incomplete runtime if needed.
echo Keep Windows security enabled. Share the error above if setup still fails.
pause
exit /b 1
