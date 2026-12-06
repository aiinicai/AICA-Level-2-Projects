@echo off
setlocal
title Build JE Analysis Tool .exe
cd /d "%~dp0"
echo ==================================================================
echo  Building JE_Analysis_Tool.exe  (takes 2-5 minutes)
echo ==================================================================

set "PY="
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY ( python -c "import sys" >nul 2>&1 && set "PY=python" )
if not defined PY ( echo [X] Python not found. Install it from python.org first. & goto :end )

echo Installing build tools...
%PY% -m pip install -r requirements.txt pyinstaller || ( echo [X] pip install failed. & goto :end )

echo Building...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name JE_Analysis_Tool ^
  --icon "assets\app.ico" ^
  --add-data "assets;assets" ^
  --add-data "jvtool\static;jvtool\static" ^
  --add-data "templates;templates" ^
  --add-data "sample_data;sample_data" ^
  --add-data "sample_data_30;sample_data_30" ^
  --hidden-import xlsxwriter --hidden-import openpyxl --hidden-import defusedxml --hidden-import python_calamine ^
  --exclude-module matplotlib --exclude-module scipy --exclude-module tkinter --exclude-module pytest ^
  run_app.py || ( echo [X] Build failed - see messages above. & goto :end )

echo.
echo ==================================================================
echo  DONE.  Your executable is:  %CD%\dist\JE_Analysis_Tool.exe
echo  Copy that single file to any Windows PC - Python is NOT needed there.
 echo  It runs without a black window: use the Exit button in the browser to stop it.
echo ==================================================================
explorer dist

:end
echo.
pause
