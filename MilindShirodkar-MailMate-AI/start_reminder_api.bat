@echo off
setlocal
title MailMate AI Reminder Service
cd /d "%~dp0"

set "MM_API_HOST=0.0.0.0"
set "MM_API_PORT=8000"
set "MM_API_HEALTH=http://127.0.0.1:%MM_API_PORT%/health"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found at .venv\Scripts\python.exe
    echo Please create the virtual environment and install requirements.txt first.
    pause
    exit /b 1
)

powershell -NoProfile -Command "try { if ((Invoke-WebRequest -Uri '%MM_API_HEALTH%' -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>&1
if %errorlevel%==0 (
    echo MailMate AI Reminder Service is already running on port %MM_API_PORT%.
    timeout /t 3 >nul
    exit /b 0
)

echo Starting MailMate AI Reminder Service on http://%MM_API_HOST%:%MM_API_PORT% ...
echo Press Ctrl+C or close this window to stop the reminder API.
echo.
".venv\Scripts\python.exe" -m uvicorn api.reminder_api:app --host %MM_API_HOST% --port %MM_API_PORT%

echo.
echo MailMate AI Reminder Service has stopped.
pause
