@echo off
title CA ORBIT
cd /d "%~dp0"

echo ============================================
echo   Starting CA ORBIT...
echo   Keep this window open while you use the app.
echo   Close this window to stop CA ORBIT.
echo ============================================
echo.

start "" cmd /c "timeout /t 7 >nul && start http://localhost:3000"

call npm run dev

echo.
echo CA ORBIT has stopped. Press any key to close this window.
pause >nul
