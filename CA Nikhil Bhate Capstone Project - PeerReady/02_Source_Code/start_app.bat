@echo off
REM PeerReady - one-click launcher for Windows
REM First run creates a private Python environment and installs packages (needs internet once).
cd /d "%~dp0"
where python >nul 2>nul || (echo Python 3.10+ is required. Install it from python.org and tick "Add to PATH". & pause & exit /b 1)
if not exist ".venv" (
  echo Setting up PeerReady for the first time...
  python -m venv .venv
  call .venv\Scripts\activate.bat
  python -m pip install --upgrade pip
  pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)
streamlit run app.py --browser.gatherUsageStats false
pause
