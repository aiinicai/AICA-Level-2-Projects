@echo off
title Sales ^& Purchase Invoice Manager
cd /d "%~dp0"
echo Starting Sales ^& Purchase Invoice Manager...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0server.ps1"
if errorlevel 1 pause
