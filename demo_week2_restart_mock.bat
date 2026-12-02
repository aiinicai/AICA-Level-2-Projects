@echo off
rem Restarts the MOCK Tally with the 3 extra vouchers "posted during the week" (week 2 data).
rem If the old mock window does not close by itself, close it by hand (click it, press Ctrl+C), then run this again.
cd /d "%~dp0"
taskkill /fi "WINDOWTITLE eq Mock Tally*" /t /f >nul 2>&1
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":9201 " ^| findstr LISTENING') do taskkill /f /pid %%p >nul 2>&1
timeout /t 2 >nul
start "Mock Tally" cmd /k python mock_tally_server.py --port 9201 --second-wave
echo.
echo Mock Tally restarted WITH the 3 extra vouchers. Now click "Week 2 - click to run" in n8n.
pause
