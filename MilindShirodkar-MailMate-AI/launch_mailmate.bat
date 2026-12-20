@echo off
setlocal
title MailMate AI
cd /d "%~dp0"

set "MM_PORT=8501"
set "MM_URL=http://localhost:%MM_PORT%"
set "MM_HEALTH=http://127.0.0.1:%MM_PORT%/_stcore/health"
set "MM_API_PORT=8000"
set "MM_API_HEALTH=http://127.0.0.1:%MM_API_PORT%/health"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found at .venv\Scripts\python.exe
    echo Please create the virtual environment and install requirements.txt first.
    pause
    exit /b 1
)

rem --- Start FastAPI Reminder Service if not already running ---
powershell -NoProfile -Command "try { if ((Invoke-WebRequest -Uri '%MM_API_HEALTH%' -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>&1
if not %errorlevel%==0 (
    echo Starting MailMate AI Reminder Service on http://0.0.0.0:%MM_API_PORT% ...
    start "MailMate AI Reminder API" /min ".venv\Scripts\python.exe" -m uvicorn api.reminder_api:app --host 0.0.0.0 --port %MM_API_PORT%
)

rem --- If MailMate AI is already running, just open it in the browser ---
powershell -NoProfile -Command "try { if ((Invoke-WebRequest -Uri '%MM_HEALTH%' -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>&1
if %errorlevel%==0 (
    echo MailMate AI is already running. Opening %MM_URL% ...
    start "" "%MM_URL%"
    timeout /t 3 >nul
    exit /b 0
)

rem --- Background helper: wait until the server is ready, then open the default browser ---
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for ($i = 0; $i -lt 60; $i++) { try { if ((Invoke-WebRequest -Uri '%MM_HEALTH%' -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { Start-Process '%MM_URL%'; break } } catch {}; Start-Sleep -Seconds 1 }"

echo Starting MailMate AI on %MM_URL% ...
echo Your browser will open automatically when the server is ready.
echo Close this window or press Ctrl+C to stop MailMate AI.
echo.
".venv\Scripts\python.exe" -m streamlit run app.py --server.port %MM_PORT% --server.headless true

echo.
echo MailMate AI has stopped.
pause
