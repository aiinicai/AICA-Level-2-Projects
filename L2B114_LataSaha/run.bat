@echo off
rem Starts the app without a console window (falls back to python if pythonw is missing)
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw GSTR_9_9C.py) || python GSTR_9_9C.py
