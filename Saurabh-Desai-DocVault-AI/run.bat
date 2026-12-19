@echo off
REM DocVault AI - start the desktop application from source.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo The virtual environment was not found. Run setup.bat first.
    exit /b 1
)
set "PYTHONPATH=%~dp0src"
start "" ".venv\Scripts\pythonw.exe" -m docvault %*
endlocal
