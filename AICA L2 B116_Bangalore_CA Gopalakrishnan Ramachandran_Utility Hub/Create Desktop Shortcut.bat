@echo off
rem Puts a "Utility Hub" shortcut with the app icon on your Desktop and in the Start menu.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0create_shortcut.ps1"
pause
