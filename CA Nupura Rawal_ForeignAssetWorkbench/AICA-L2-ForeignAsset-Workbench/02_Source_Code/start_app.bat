@echo off
cd /d "%~dp0"
where python >nul 2>nul || (echo Python 3.11 or later is required. Install it and tick "Add to PATH". & pause & exit /b 1)
if not exist .venv\Scripts\python.exe python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt
if errorlevel 1 (echo Installation failed. Check your internet connection. & pause & exit /b 1)
streamlit run app.py --server.address localhost
pause
