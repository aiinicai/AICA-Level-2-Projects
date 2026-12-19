@echo off
title ExpClaim - AICA demo (start)
rem Runs from this file's own folder, wherever it is started from.
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto run
echo First run: creating the Python environment and installing libraries. This takes a few minutes.
python -m venv .venv
if errorlevel 1 goto nopython
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:run
if not exist "demo-aica\work-start\expclaim.sqlite3" xcopy "demo-aica\data-start" "demo-aica\work-start\" /E /I /Q /Y >nul
echo Using a working copy: demo-aica\work-start  (delete that folder to start the demo afresh)
".venv\Scripts\python.exe" -m expclaim --data "%~dp0demo-aica\work-start"
goto end
:nopython
echo Python was not found. Install Python 3.12+ from python.org and tick 'Add python.exe to PATH'.
goto end
:failed
echo Installing the libraries failed. See the messages above.
:end
pause
