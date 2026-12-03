@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
set "PYTHONUTF8=1"
call "%~dp0runtime_paths.bat"
if errorlevel 1 goto missing
if not exist "%PL_READY%" goto missing
if not exist "%PL_PY%" goto missing

"%PL_PY%" -m unittest discover -s tests -p "test_*.py" -v
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%

:missing
echo First run: double-click install_dependencies.bat and wait for INSTALLATION SUCCESSFUL.
pause
exit /b 1
