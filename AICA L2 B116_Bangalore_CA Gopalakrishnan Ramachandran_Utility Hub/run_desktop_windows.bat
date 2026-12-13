@echo off
REM Utility Hub - run on Windows desktop (needs Python 3.10+ from python.org)
cd /d "%~dp0"
python -m pip install --upgrade -r requirements.txt
python src\main.py
pause
