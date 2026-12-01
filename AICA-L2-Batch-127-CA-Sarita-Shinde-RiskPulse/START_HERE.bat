@echo off
rem RiskPulse: double-click this file. It starts the app from whichever folder this file is in.
cd /d "%~dp0"
title RiskPulse
echo.
echo  RiskPulse is starting. Keep this black window open while you use the app.
echo  (Close it, or press Ctrl+C, to stop the app.)
echo.
where python >nul 2>&1
if errorlevel 1 (
  echo  Python was not found on this computer.
  echo  Install it from python.org and tick "Add python.exe to PATH", then double-click this file again.
  echo.
  pause
  exit /b 1
)
python -c "import streamlit, pandas, plotly, openpyxl, docx" >nul 2>&1
if errorlevel 1 (
  echo  Installing the required packages. This needs the internet and takes a few minutes, once only...
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo  The installation failed. Please take a photo or screenshot of this window and send it to me.
    pause
    exit /b 1
  )
)
echo  Opening the app in your browser at http://localhost:8501 ...
python -m streamlit run app.py --browser.gatherUsageStats false
echo.
pause
