@echo off
setlocal
cd /d "%~dp0"
title Build GST Reco EXE
echo ============================================================
echo   GST Reco - build GST Reco.exe (one time, about 5-10 minutes)
echo ============================================================
echo.

if not exist "gst_reco.py" (
    echo ERROR: gst_reco.py not found. Keep this .bat file and gst_reco.py in the same folder.
    pause
    exit /b 1
)

set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% --version >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python is not installed on this computer.
    echo Install it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^) and run this file again.
    pause
    exit /b 1
)

echo [1/4] Creating a private build folder (does not touch your other Python setup)...
if not exist "build_env\Scripts\python.exe" %PY% -m venv build_env
if errorlevel 1 goto :fail

echo [2/4] Installing libraries: PyQt5, pandas, openpyxl, xlrd, PyInstaller...
"build_env\Scripts\python.exe" -m pip install --upgrade pip
"build_env\Scripts\python.exe" -m pip install pyqt5 pandas openpyxl xlrd pyinstaller
if errorlevel 1 goto :fail

echo [3/4] Building GST Reco.exe ...
"build_env\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --name "GST Reco" --hidden-import openpyxl --hidden-import xlrd --collect-submodules openpyxl gst_reco.py
if errorlevel 1 goto :fail

echo [4/4] Copying the finished file...
copy /y "dist\GST Reco.exe" "GST Reco.exe" >nul
if errorlevel 1 goto :fail

echo.
echo ============================================================
echo   DONE.  "GST Reco.exe" is in this folder:
echo   %~dp0
echo   Copy only that one file to any Windows computer and double-click it.
echo   Nothing else needs to be installed there.
echo ============================================================
pause
exit /b 0

:fail
echo.
echo Build failed. Please send a photo of this window.
pause
exit /b 1
