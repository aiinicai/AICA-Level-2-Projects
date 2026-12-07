@echo off
cd /d "%~dp0"
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name VSInvoiceParser ^
  --collect-all pdfplumber --collect-all pypdfium2 --collect-all cv2 run_app.py
echo.
echo The .exe is in the "dist" folder. Tesseract (for scans) must still be installed separately.
pause
