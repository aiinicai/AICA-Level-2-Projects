@echo off
cd /d "%~dp0"
echo Starting the MRL Generator. Your browser will open shortly.
echo Close this window to stop the app.
python -m streamlit run app.py
pause
