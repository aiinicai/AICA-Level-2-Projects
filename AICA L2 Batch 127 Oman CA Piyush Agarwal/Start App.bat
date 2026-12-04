@echo off
title Truck Booking Notifier
cd /d "%~dp0"
rem Keep the project folder clean: no __pycache__ folders.
set "PYTHONDONTWRITEBYTECODE=1"

rem Use the app's own environment if it is already set up, else the system Python
rem (app.py then sets up the environment by itself the first time).
set "RUN_PY=%USERPROFILE%\.truck-booking-notifier\venv\Scripts\python.exe"
if exist "%RUN_PY%" goto run
set "RUN_PY=python"
where python >nul 2>nul && goto run
set "RUN_PY=py"
where py >nul 2>nul && goto run

echo Python was not found on this computer.
echo Install Python 3.10 or later from https://www.python.org/downloads/ and try again.
pause
exit /b 1

:run
"%RUN_PY%" app.py
if errorlevel 1 (
    echo.
    echo The app stopped with an error. See the message above.
    pause
)
