@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller || goto :error
python -m PyInstaller --noconfirm --onefile --name NEP_Checker ^
  --add-data "app.py;." --add-data "rules;rules" --add-data "checker;checker" ^
  --add-data "sample_data;sample_data" ^
  --collect-all streamlit --collect-all pdfplumber --collect-all pdfminer --collect-all pypdfium2 ^
  --collect-all reportlab --collect-all jinja2 --collect-submodules checker launcher.py || goto :error
echo Done. Your file is dist\NEP_Checker.exe
pause
goto :eof
:error
echo Build failed. Read the messages above.
pause
