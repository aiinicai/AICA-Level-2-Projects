@echo off
REM FinStatement Analyzer - double-click to start. Two windows open (backend + app); keep them open.
REM Close those two windows to stop the app.
cd /d "%~dp0"
set PYTHONPATH=%~dp0

start "FinStatement Analyzer - backend (keep open)" cmd /k ".venv\Scripts\python.exe -m uvicorn finstat.app.api:app --port 8000"
start "FinStatement Analyzer - app (keep open)" cmd /k ".venv\Scripts\python.exe -m streamlit run ui\app.py --server.port 8501 --server.headless true --server.maxUploadSize 50 --browser.gatherUsageStats false"

echo Starting... the app will open in your browser in a few seconds.
timeout /t 8 /nobreak >nul
start "" http://localhost:8501
