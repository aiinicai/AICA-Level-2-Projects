@echo off
cd /d "%~dp0"
py -3.11 -c "import tkinter,fitz,pdfminer,pikepdf,openpyxl,cryptography,PIL,docx,pptx,PyInstaller; print('Imports OK')"
if errorlevel 1 exit /b 1
py -3.11 -m pip check
if errorlevel 1 exit /b 1
py -3.11 -m pytest -q -rs -o "addopts=" > windows_test_results.txt 2>&1
set TEST_EXIT=%ERRORLEVEL%
type windows_test_results.txt
if not "%TEST_EXIT%"=="0" exit /b 1
findstr /i /c:" skipped" windows_test_results.txt >nul
if not errorlevel 1 exit /b 1
tesseract --list-langs
if errorlevel 1 exit /b 1
