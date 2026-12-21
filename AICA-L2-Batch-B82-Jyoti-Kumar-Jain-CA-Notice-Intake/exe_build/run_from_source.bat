@echo off
REM Runs the portable demo straight from the source code (no .exe needed).
REM Run build_exe.bat once first (it installs the packages into .venv_build).
setlocal
cd /d "%~dp0.."
if not exist ".venv_build\Scripts\python.exe" (
  echo Run exe_build\build_exe.bat first - it installs the packages.
  pause
  exit /b 1
)
".venv_build\Scripts\python.exe" exe_build\launcher.py %*
pause
