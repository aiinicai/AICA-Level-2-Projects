@echo off
cd /d "%~dp0"
where py >nul 2>nul && (py -3 run_sss_suite.py) || (python run_sss_suite.py)
if errorlevel 1 pause
