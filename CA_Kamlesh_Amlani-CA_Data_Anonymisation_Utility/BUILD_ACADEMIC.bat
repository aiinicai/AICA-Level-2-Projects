@echo off
setlocal
cd /d "%~dp0"
python -m pytest -q -rs
if errorlevel 1 goto fail
python -m PyInstaller --noconfirm --onedir --windowed --name CA-Anonymisation --hidden-import plugins.pdf_engine --collect-all pymupdf --collect-all pdfminer app.py
if errorlevel 1 goto fail
for /f "delims=" %%I in ('python -c "import sys; print(sys.base_prefix)"') do set "PYBASE=%%I"
if exist "%PYBASE%\abi3t-compat\python3t.dll" (
 copy /y "%PYBASE%\abi3t-compat\python3t.dll" "dist\CA-Anonymisation\_internal\" || goto fail
)
 echo Build complete. Check matching Python compatibility DLL and complete licence/source audit before distribution.
pause
exit /b 0
:fail
 echo Build or tests failed.
pause
exit /b 1
