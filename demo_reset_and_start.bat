@echo off
rem Resets the demo and starts the MOCK Tally (week 1 data) on port 9201.
rem Run from the 4_Executable_Files folder. Needs Python (python --version) and: pip install --user openpyxl
cd /d "%~dp0"
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":9201 " ^| findstr LISTENING') do taskkill /f /pid %%p >nul 2>&1
if exist weekly_demo rmdir /s /q weekly_demo
mkdir weekly_demo
copy /y "..\5_Supporting_Data\Anonymised_Consolidated_Cashflow.xlsx" "weekly_demo\Cashflow_MASTER.xlsx" >nul
copy /y "..\5_Supporting_Data\Anonymised_Consolidated_Cashflow.xlsx" "weekly_demo\BEFORE_original_cashflow.xlsx" >nul
start "Mock Tally" cmd /k python mock_tally_server.py --port 9201
echo.
echo Demo reset. Mock Tally (week 1) is running in its own window on http://127.0.0.1:9201
echo weekly_demo\Cashflow_MASTER.xlsx is the live cashflow; BEFORE_original_cashflow.xlsx is the untouched copy.
pause
