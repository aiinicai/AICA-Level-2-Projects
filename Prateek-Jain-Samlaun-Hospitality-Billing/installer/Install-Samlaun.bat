@echo off
cd /d "%~dp0"
echo Installing Samlaun (no admin / no Temp EXE required)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-Samlaun.ps1"
if errorlevel 1 pause
