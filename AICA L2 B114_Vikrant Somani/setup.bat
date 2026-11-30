@echo off
cd /d "%~dp0"
echo Installing Python packages...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo.
echo Done. For scanned files also install Tesseract OCR (see README.md).
pause
