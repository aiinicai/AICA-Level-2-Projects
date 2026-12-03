@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
set "PYTHONUTF8=1"
call "%~dp0runtime_paths.bat"
if errorlevel 1 goto missing
if not exist "%PL_READY%" goto missing
if not exist "%PL_PY%" goto missing

echo Launching PeerLens Assurance 1.3.3 - Single Reviewer Edition
"%PL_PY%" "%~dp0main.py"
if errorlevel 1 (
 echo Application exited with an error. Capture the message above.
 pause
 exit /b 1
)
exit /b 0

:missing
echo First run: double-click install_dependencies.bat and wait for INSTALLATION SUCCESSFUL.
pause
exit /b 1
