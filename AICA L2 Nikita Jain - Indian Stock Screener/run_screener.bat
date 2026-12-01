@echo off
REM ============================================================
REM  Indian Stock Screener - install dependencies and run
REM  Keep this file in the same folder as stock_screener.py
REM ============================================================
setlocal
cd /d "%~dp0"
title Indian Stock Screener

if not exist stock_screener.py (
    echo.
    echo  stock_screener.py was not found next to this file:
    echo  %~dp0
    echo  Put run_screener.bat and stock_screener.py in the same folder.
    echo.
    pause
    exit /b 1
)

REM ---- 1. Find Python -----------------------------------------
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
    where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
    echo.
    echo  Python was not found on this computer.
    echo  Install Python 3.10 or newer from https://www.python.org/downloads/
    echo  and tick "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)

REM ---- 2. Install dependencies only if something is missing ---
%PY% -c "import PyQt6, pyqtgraph, yfinance, pandas" >nul 2>nul
if errorlevel 1 (
    echo Installing dependencies - this is needed only once...
    %PY% -m pip install --upgrade pip
    %PY% -m pip install PyQt6 pyqtgraph yfinance pandas
    if errorlevel 1 (
        echo.
        echo  Dependency installation failed. See the messages above.
        pause
        exit /b 1
    )
)

REM ---- 3. Run the app without a console window ---------------
REM  pythonw / pyw run the app with no black console window.
REM  Any errors are shown in a pop-up and saved to cache\app.log
echo Starting Indian Stock Screener...
set "PYW="
if "%PY%"=="python" (
    where pythonw >nul 2>nul && set "PYW=pythonw"
) else (
    where pyw >nul 2>nul && set "PYW=pyw -3"
)
if defined PYW (
    start "" %PYW% stock_screener.py
) else (
    %PY% stock_screener.py
    if errorlevel 1 pause
)
endlocal
