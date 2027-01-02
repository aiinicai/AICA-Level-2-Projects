@echo off
cd /d "%~dp0"
set PY=py -3
%PY% --version >nul 2>&1 || set PY=python
%PY% --version >nul 2>&1 || (echo Python is not installed. Install it from python.org and tick "Add python.exe to PATH". & pause & exit /b 1)
%PY% -c "import openpyxl, pdfplumber" >nul 2>&1 || %PY% -m pip install openpyxl pdfplumber
%PY% app.py
pause
