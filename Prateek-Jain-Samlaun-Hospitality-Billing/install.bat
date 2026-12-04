@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo  Samlaun — install on this PC
echo ========================================
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python not found. Install Python 3.11+ from https://www.python.org/downloads/
  echo        Tick "Add python.exe to PATH", then run this again.
  pause
  exit /b 1
)

where node >nul 2>&1
if errorlevel 1 (
  echo ERROR: Node.js not found. Install LTS from https://nodejs.org/
  echo        Then run this again.
  pause
  exit /b 1
)

if not exist ".env" (
  echo ERROR: .env missing. Copy .env from the original PC (same Google Sheet settings).
  pause
  exit /b 1
)

echo [1/4] Creating Python virtual environment...
cd backend
if not exist ".venv" (
  python -m venv .venv
  if errorlevel 1 (
    echo Failed to create .venv
    pause
    exit /b 1
  )
)

echo [2/4] Installing backend packages...
call .venv\Scripts\python.exe -m pip install --upgrade pip
call .venv\Scripts\pip.exe install -r requirements.txt
if errorlevel 1 (
  echo Backend pip install failed.
  pause
  exit /b 1
)
cd ..

echo [3/4] Installing frontend packages...
cd frontend
call npm install --legacy-peer-deps
if errorlevel 1 (
  echo npm install failed.
  pause
  exit /b 1
)
cd ..

echo [4/4] Done.
echo.
echo Next: double-click start.bat
echo   Frontend: http://localhost:5173
echo   Backend:  http://127.0.0.1:8000
echo   Login:    see ADMIN_USERNAME / ADMIN_PASSWORD in .env
echo   Google Sheet panel password: see SHEETS_PANEL_PASSWORD in .env
echo.
pause
