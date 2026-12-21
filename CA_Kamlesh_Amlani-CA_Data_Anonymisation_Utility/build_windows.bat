@echo off
cd /d "%~dp0"
rem Requires preinstalled validated dependencies and PyInstaller; no network access.
py -3.11 -m PyInstaller --noconfirm --onedir --windowed --name CA-Anonymisation --hidden-import plugins.pdf_engine --collect-all pymupdf --collect-all pdfminer app.py
if errorlevel 1 exit /b 1
