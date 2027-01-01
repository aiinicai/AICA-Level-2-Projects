@echo off
setlocal
cd /d "%~dp0"
echo.
echo  Starting FinLens...
if not exist ".venv\Scripts\python.exe" (
  echo Python environment not found. Running first-time setup...
  call setup.bat
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, pandas" >nul 2>nul
if errorlevel 1 (
  echo Required packages are missing or incomplete. Running setup again...
  call setup.bat
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" app.py
if errorlevel 1 (
  echo.
  echo FinLens stopped because of an error. Review the message above.
  pause
)
