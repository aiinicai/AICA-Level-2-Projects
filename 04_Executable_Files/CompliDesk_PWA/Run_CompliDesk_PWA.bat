@echo off
REM CompliDesk AI - runs on this laptop at http://localhost:8765
cd /d "%~dp0"
python --version >nul 2>&1 || (echo Python is not installed. Install Python 3.10+ from python.org, or open the hosted link instead. & pause & exit /b)
python serve_pwa.py
