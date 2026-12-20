@echo off
REM IntimationCheck - one-click start on Windows
cd /d "%~dp0"
python -m pip install -r requirements.txt
python -m streamlit run app.py
pause
