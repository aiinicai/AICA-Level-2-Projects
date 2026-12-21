@echo off
rem Drag your ERP Excel file onto this file. It makes the deck and the Excel report with no window.
cd /d "%~dp0..\6_Source_Code"
set PYCMD=python
if exist "%LOCALAPPDATA%\SalesStudio\venv\Scripts\python.exe" set PYCMD="%LOCALAPPDATA%\SalesStudio\venv\Scripts\python.exe"
set DATA=%~1
if "%DATA%"=="" set DATA=..\2_Excel_To_Load\ERP_Sales_Data_FY2026-27.xlsx
echo Using file: %DATA%
%PYCMD% app.py --cli --data "%DATA%" --deck
echo.
echo Done. Opening the 3_Your_Reports folder...
start "" "..\3_Your_Reports"
pause
