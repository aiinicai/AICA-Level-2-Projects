@echo off
rem Tests each helper library on its own, with a time limit, and says what to fix.
cd /d "%~dp0..\6_Source_Code"
set PYCMD=python
if exist "%LOCALAPPDATA%\SalesStudio\venv\Scripts\python.exe" set PYCMD="%LOCALAPPDATA%\SalesStudio\venv\Scripts\python.exe"
%PYCMD% doctor.py
echo.
pause
