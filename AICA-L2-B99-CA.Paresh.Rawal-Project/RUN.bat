@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Run SETUP.bat first.
    popd
    exit /b 1
)
".venv\Scripts\python.exe" "Accounts_vs_2b.py"
set "app_exit=%errorlevel%"
popd
exit /b %app_exit%
