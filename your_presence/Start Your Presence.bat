@echo off
rem Double-click to start Your Presence and open it in the browser.
cd /d "%~dp0"
title Your Presence
python -c "import flask, waitress" 2>nul || (
  echo Installing required packages...
  python -m pip install -r requirements.txt
)
start "" http://localhost:5050
python app.py
echo.
echo The server has stopped. Press any key to close this window.
pause >nul
