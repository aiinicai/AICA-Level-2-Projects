@echo off
setlocal
title Build MCA Compliance Pro EXE
cd /d "%~dp0"
py -3 -m pip install --upgrade pyinstaller
py -3 -m PyInstaller --noconfirm --clean --windowed --name "MCA_Compliance_Pro" mca_compliance_pro.py
if errorlevel 1 (
  echo Build failed. See errors above.
  pause
  exit /b 1
)
echo.
echo EXE created in: dist\MCA_Compliance_Pro\MCA_Compliance_Pro.exe
echo Keep the complete dist folder together when distributing.
pause
