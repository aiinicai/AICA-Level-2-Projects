@echo off
rem Starts the local engine bridge (port 9300) that n8n calls with its HTTP Request nodes.
rem Leave this window open while n8n runs the workflow.
cd /d "%~dp0"
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":9300 " ^| findstr LISTENING') do taskkill /f /pid %%p >nul 2>&1
start "Engine Bridge" cmd /k python engine_server.py
echo.
echo Engine bridge started in its own window on http://127.0.0.1:9300
pause
