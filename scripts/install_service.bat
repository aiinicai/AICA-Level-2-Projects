@echo off
rem Installs and starts only the Windows service (run as Administrator).
cd /d "%~dp0.."
net session >nul 2>&1 || (echo Run as Administrator. & exit /b 1)
".venv\Scripts\python.exe" aidw_service.py --startup auto install || exit /b 1
sc failure AIDWService reset= 86400 actions= restart/5000/restart/5000/restart/30000 || exit /b 1
sc start AIDWService
sc query AIDWService
