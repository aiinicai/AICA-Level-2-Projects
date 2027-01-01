@echo off
REM Start FinLens so other computers on the same network can open it.
cd /d "%~dp0"
echo.
echo  Other computers can open one of these addresses (port 8501):
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do echo     http://%%a:8501
echo.
echo  Keep this window open. Press Ctrl+C to stop.
echo.
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" app.py --host 0.0.0.0 --no-browser
) else (
  python app.py --host 0.0.0.0 --no-browser
)
pause
