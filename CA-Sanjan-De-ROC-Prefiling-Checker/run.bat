@echo off
REM ROC Form Pre-filing Checker - Windows launcher
REM The Python environment is kept outside the project folder (and outside OneDrive)
cd /d "%~dp0"
set "VENV=%LOCALAPPDATA%\roc-prefiling-checker\.venv"
if not exist "%VENV%\Scripts\python.exe" (
    echo First run: creating a private Python environment in %VENV% ...
    python -m venv "%VENV%" || goto :nopython
    "%VENV%\Scripts\python.exe" -m pip install --upgrade pip
    "%VENV%\Scripts\python.exe" -m pip install -r requirements.txt || goto :fail
    echo Installing optional OCR engine - skipped if not available for your Python version...
    "%VENV%\Scripts\python.exe" -m pip install -r requirements-ocr.txt
)
if not exist "demo\cases" "%VENV%\Scripts\python.exe" demo\make_demo.py
"%VENV%\Scripts\python.exe" -m streamlit run app.py
goto :eof
:nopython
echo Python was not found. Install Python 3.10 or later from python.org and tick "Add to PATH".
pause
goto :eof
:fail
echo Installation failed. Please send the messages above to the developer.
pause
