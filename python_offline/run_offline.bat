@echo off
echo Starting FinLedger MIS Offline (ICAI AICA Level-2 Capstone)...
python -m pip install -r requirements.txt --quiet
python -m streamlit run app.py
pause
