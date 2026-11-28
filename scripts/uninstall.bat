@echo off
rem Removes the service and logon task (run as Administrator).
rem Recorded DATA is NOT deleted: C:\ProgramData\AIDigitalWorkforce stays until you delete it.
cd /d "%~dp0.."
net session >nul 2>&1 || (echo Run as Administrator. & exit /b 1)
sc stop AIDWService
".venv\Scripts\python.exe" aidw_service.py remove
schtasks /Delete /TN "AIDW Agent" /F
echo.
echo Uninstalled service and logon task. Recorded data was kept.
