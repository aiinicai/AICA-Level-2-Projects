@echo off
setlocal
cd /d "%~dp0"
set "LOG=%~dp0windows_test_results.txt"
> "%LOG%" echo CA Data Anonymisation RC2 - Existing Python diagnostics
if errorlevel 1 goto writefail
>> "%LOG%" echo Date: %DATE% %TIME%
>> "%LOG%" echo === Python installations ===
py -0p >> "%LOG%" 2>&1
python --version >> "%LOG%" 2>&1
python -c "import sys; print(sys.executable); print(sys.version)" >> "%LOG%" 2>&1
if errorlevel 1 goto nopy
>> "%LOG%" echo === Disk free space (bytes) ===
python -c "import shutil,os,sys; print(os.getcwd(), shutil.disk_usage(os.getcwd()).free); print(sys.executable, shutil.disk_usage(sys.executable).free)" >> "%LOG%" 2>&1
>> "%LOG%" echo === Individual dependency checks ===
for %%M in (tkinter fitz pdfminer pikepdf openpyxl cryptography PIL docx pptx PyInstaller pytest pypdf reportlab) do (
  python -c "import %%M; print('OK: %%M')" >> "%LOG%" 2>&1
  if errorlevel 1 >> "%LOG%" echo FAILED: %%M
)
>> "%LOG%" echo === pip check ===
python -m pip check >> "%LOG%" 2>&1
>> "%LOG%" echo === Tesseract ===
tesseract --version >> "%LOG%" 2>&1
tesseract --list-langs >> "%LOG%" 2>&1
>> "%LOG%" echo === Regression tests ===
python -m pytest -q -rs -o "addopts=" >> "%LOG%" 2>&1
>> "%LOG%" echo Pytest exit code: %ERRORLEVEL%
goto finish
:nopy
>> "%LOG%" echo Python command unavailable. No tests executed.
:finish
>> "%LOG%" echo === End of diagnostics ===
type "%LOG%"
echo.
echo Report saved to "%LOG%"
pause
exit /b 0
:writefail
echo Unable to create report in application folder. Check write permissions.
pause
exit /b 1
