@echo off
title NiftyThetaAI Flashy
echo Starting NiftyThetaAI Multi-Index Dashboard...
python -m venv venv 2>nul
call venv\Scripts\activate.bat
pip install -r requirements.txt -q
python flashy_app.py
pause
