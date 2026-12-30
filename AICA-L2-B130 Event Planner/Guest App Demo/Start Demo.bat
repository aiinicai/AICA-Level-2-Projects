@echo off
title Nihara Wedding Compass - guest app DEMO
cd /d "%~dp0"
echo.
echo  Guest app DEMO (made-up guests, no database)
echo  Wedding code: DEMO     Address: http://127.0.0.1:8080
echo  Close this window to stop the demo.
echo.
start "" /min cmd /c "timeout /t 8 >nul & start http://127.0.0.1:8080"
call npm run dev -- --host 127.0.0.1 --port 8080
