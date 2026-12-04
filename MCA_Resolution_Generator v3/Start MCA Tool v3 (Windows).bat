@echo off
title MCA Secretarial and Board Resolution Generator v3.0
cd /d "%~dp0"
python --version >nul 2>&1
if errorlevel 1 (
    echo Python was not found. Install it from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" during installation.
    pause
    exit /b 1
)
if not exist ".installed_v3" (
    echo Installing required libraries - first run only, please wait...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Installing libraries failed. See the message above.
        pause
        exit /b 1
    )
    echo done> .installed_v3
)
echo Starting the app. Your browser will open in a few seconds.
echo Keep this window open while you work. Close it to stop the app.
start "" cmd /c "timeout /t 6 >nul & start http://localhost:8501"
python -m streamlit run mca_resolution_generator_v3.py --server.headless true --server.port 8501 --browser.gatherUsageStats false
echo.
echo The app has stopped. If you see an error above, note it down.
pause
