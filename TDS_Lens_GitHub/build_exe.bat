@echo off
title Build TDS_Lens.exe
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run run_app.bat once first.
  pause
  exit /b 1
)
.venv\Scripts\python -m pip install pyinstaller
.venv\Scripts\python -m PyInstaller --noconfirm TDS_Lens.spec
echo.
echo The EXE is in the "dist" folder.
pause
