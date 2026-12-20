@echo off
REM Notice Reply Assistant - one-click start on Windows
cd /d "%~dp0"
python -m pip install -r requirements.txt --quiet
python -m streamlit run app.py
pause
