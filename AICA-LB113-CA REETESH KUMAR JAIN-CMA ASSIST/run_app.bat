@echo off
REM Run CMA Assist from source without building the exe (needs Python on PATH).
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
python app.py
