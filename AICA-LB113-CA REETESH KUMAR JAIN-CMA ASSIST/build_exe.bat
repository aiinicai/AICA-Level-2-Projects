@echo off
REM ============================================================
REM  CMA Assist - build a single Windows .exe
REM  Requirement: Python 3.10+ for Windows (python.org), with
REM  "Add python.exe to PATH" ticked during installation.
REM  Double-click this file. The exe appears in the "dist" folder.
REM ============================================================
cd /d "%~dp0"
echo.
echo [1/3] Installing required libraries...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :fail

echo.
echo [2/3] Building CMA_Assist.exe (takes 1-3 minutes)...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name CMA_Assist ^
  --collect-submodules pdfminer ^
  --collect-data pdfplumber ^
  --collect-all pypdfium2 --collect-all pypdfium2_raw ^
  --hidden-import docx --hidden-import openpyxl ^
  app.py
if errorlevel 1 goto :fail

echo.
echo [3/3] Done. Your file: %~dp0dist\CMA_Assist.exe
explorer "%~dp0dist"
pause
exit /b 0

:fail
echo.
echo Build failed - check that Python is installed and on PATH (python --version).
pause
exit /b 1
