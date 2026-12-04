@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo Stopping Samlaun on ports 5173 and 8000...
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":5173" ^| findstr "LISTENING"') do taskkill /F /PID %%P >nul 2>&1
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8000" ^| findstr "LISTENING"') do taskkill /F /PID %%P >nul 2>&1
echo Done.
exit /b 0
