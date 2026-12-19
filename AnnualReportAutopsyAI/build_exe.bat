@echo off
rem Builds dist\AnnualReportAutopsyAI.exe. Needs 64-bit Python 3.11+ from python.org (tick "Add to PATH").
setlocal
cd /d "%~dp0"
python -m venv .venv || goto :fail
call .venv\Scripts\activate.bat || goto :fail
python -m pip install --upgrade pip || goto :fail
pip install -r requirements-dev.txt || goto :fail
python -m pytest -q || goto :fail
pyinstaller --noconfirm --clean --onefile --windowed --name AnnualReportAutopsyAI --add-data "sample_data;sample_data" --collect-all pypdfium2 --collect-all pypdfium2_raw --collect-data docx --collect-data reportlab main.py || goto :fail
echo.
echo Checking the built program...
if exist "%TEMP%\ara_check" rmdir /s /q "%TEMP%\ara_check"
start "" /wait dist\AnnualReportAutopsyAI.exe --sample TCS --out "%TEMP%\ara_check" || goto :fail
if not exist "%TEMP%\ara_check\TCS_autopsy_*.html" goto :fail
if not exist "%TEMP%\ara_check\TCS_autopsy_*.pdf" goto :fail
if not exist "%TEMP%\ara_check\TCS_autopsy_*.docx" goto :fail
if not exist "%TEMP%\ara_check\TCS_autopsy_*.xlsx" goto :fail
echo BUILD OK: dist\AnnualReportAutopsyAI.exe
pause
exit /b 0
:fail
echo BUILD FAILED - see the messages above.
pause
exit /b 1
