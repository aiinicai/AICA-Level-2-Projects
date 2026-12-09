@echo off
setlocal EnableExtensions
title CAR Super Breakout Scanner - Install and Run
cd /d "%~dp0"

echo ============================================================
echo   CAR Super Breakout Scanner - by CA Ajay Aggarwal
echo   Installs the required libraries (first time only) and runs
echo ============================================================
echo.

if not exist "car_scanner.py" (
    echo ERROR: car_scanner.py was not found next to this file.
    echo Keep this BAT file in the same folder as car_scanner.py.
    goto :fail
)

rem ---- 1. find Python 3.10+ ---------------------------------------------
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY=python"
)

if not defined PY (
    echo Python 3.10 or newer was not found on this computer.
    where winget >nul 2>&1
    if not errorlevel 1 (
        echo Installing Python 3.12 with winget - please wait...
        winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
        echo.
        echo Python was installed. Please CLOSE this window and double-click
        echo this BAT file again so Windows picks up the new Python.
    ) else (
        echo Please install Python 3.12 from https://www.python.org/downloads/
        echo and tick "Add python.exe to PATH" during setup. Then run this file again.
    )
    goto :fail
)

for /f "delims=" %%v in ('%PY% -c "import sys; print(sys.version.split()[0])"') do set "PYVER=%%v"
echo Using Python %PYVER%
echo.

rem ---- 2. install / update libraries ------------------------------------
echo Installing libraries (this can take a few minutes the first time)...
%PY% -m pip install --disable-pip-version-check --upgrade pip >nul 2>&1
%PY% -m pip install --disable-pip-version-check "streamlit>=1.45.0" "SQLAlchemy>=2.0.30" "pandas>=2.1" "numpy>=1.26" "yfinance>=0.2.54" "feedparser>=6.0.11" "requests>=2.31" "beautifulsoup4>=4.12" "plotly>=5.22" "openpyxl>=3.1.2" "qrcode[pil]>=7.4" "Pillow>=10.3" "bcrypt>=4.1" "python-dotenv>=1.0" "vaderSentiment>=3.3.2"
if errorlevel 1 (
    echo.
    echo ERROR: could not install the required libraries.
    echo Check your internet connection and run this file again.
    goto :fail
)

echo.
echo Installing optional libraries (Claude news sentiment, Postgres)...
%PY% -m pip install --disable-pip-version-check "anthropic>=0.40" >nul 2>&1
if errorlevel 1 (echo   anthropic: skipped - news will use the free VADER method) else (echo   anthropic: OK)
%PY% -m pip install --disable-pip-version-check "psycopg2-binary>=2.9.9" >nul 2>&1
if errorlevel 1 (echo   psycopg2-binary: skipped - only needed for an external Postgres database) else (echo   psycopg2-binary: OK)

if /i "%~1"=="/check" (
    echo.
    echo Check finished: all required libraries are installed.
    goto :end
)

rem ---- 3. run the app ---------------------------------------------------
echo.
echo ============================================================
echo   Starting the app - your browser will open automatically.
echo   Keep this window open while you use the app.
echo   Close this window (or press Ctrl+C) to stop it.
echo ============================================================
echo.
%PY% car_scanner.py --no-install
goto :end

:fail
echo.
pause
exit /b 1

:end
if /i not "%~1"=="/check" pause
endlocal
