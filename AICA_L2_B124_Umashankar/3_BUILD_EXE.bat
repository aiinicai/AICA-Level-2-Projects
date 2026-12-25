@echo off
cd /d "%~dp0"
if not exist venv\Scripts\pyinstaller.exe (echo Run 1_SETUP.bat successfully first & pause & exit /b)
venv\Scripts\pyinstaller --noconfirm --name ICFR_Model --add-data "app.py;." --collect-all streamlit --collect-all plotly --collect-all reportlab --collect-all pptx launcher.py
if errorlevel 1 (echo BUILD FAILED - send a screenshot) else (echo EXE is in dist\ICFR_Model)
pause
