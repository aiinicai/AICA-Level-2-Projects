@echo off
rem Builds a single-file Windows desktop app: dist\GSTR_9_9C.exe (with the app icon, Excel and PDF support)
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name GSTR_9_9C ^
  --icon assets\gstr_9_9c.ico --add-data "assets;assets" ^
  --collect-all pdfplumber --collect-all pdfminer ^
  --hidden-import xlrd --hidden-import openpyxl --hidden-import pypdf GSTR_9_9C.py
echo.
echo Done. See dist\GSTR_9_9C.exe  (run create_desktop_shortcut.bat to add a Desktop shortcut)
pause
