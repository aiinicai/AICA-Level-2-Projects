@echo off
setlocal
title Demo launcher
cd /d "%~dp0"
echo ============================================================
echo  Tally to Cashflow demo - one-click start
echo ============================================================
echo.

rem ---- 1. Node.js (n8n needs it). Uses the portable copy in Downloads if Node is not on the PATH.
where node >nul 2>&1
if not errorlevel 1 goto NODE_OK
set "NODEDIR=%USERPROFILE%\Downloads\node-v22.23.5-win-x64\node-v22.23.5-win-x64"
if not exist "%NODEDIR%\node.exe" goto NO_NODE
set "PATH=%NODEDIR%;%PATH%"
:NODE_OK

rem ---- 2. Python (the engine needs it)
python --version >nul 2>&1
if errorlevel 1 goto NO_PY

rem ---- 3. Stop anything left over from an earlier run (mock Tally 9201, bridge 9300, n8n 5678)
echo Stopping old demo windows...
for %%q in (9201 9300 5678) do for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":%%q " ^| findstr LISTENING') do taskkill /f /pid %%p >nul 2>&1
timeout /t 2 /nobreak >nul

rem ---- 4. Reset the demo workbook (Week 1 state)
if exist weekly_demo rmdir /s /q weekly_demo
if exist weekly_demo goto LOCKED
mkdir weekly_demo
copy /y "..\5_Supporting_Data\Anonymised_Consolidated_Cashflow.xlsx" "weekly_demo\Cashflow_MASTER.xlsx" >nul
copy /y "..\5_Supporting_Data\Anonymised_Consolidated_Cashflow.xlsx" "weekly_demo\BEFORE_original_cashflow.xlsx" >nul
echo Workbook reset: weekly_demo\Cashflow_MASTER.xlsx  (original kept as BEFORE_original_cashflow.xlsx)

rem ---- 5. Mock Tally (Week 1 data) and the engine bridge, each in its own window
start "Mock Tally" cmd /k python mock_tally_server.py --port 9201
start "Engine Bridge" cmd /k python engine_server.py
echo Mock Tally and Engine Bridge started.

rem ---- 6. Load the demo workflow into n8n (takes about a minute), then start n8n
set GENERIC_TIMEZONE=Asia/Muscat
set N8N_DIAGNOSTICS_ENABLED=false
set N8N_VERSION_NOTIFICATIONS_ENABLED=false
echo Loading the workflow into n8n (first time can take a few minutes)...
call npx --yes n8n import:workflow --input="%~dp0n8n\n8n_demo_workflow_HTTP_bridge.json"
echo Starting n8n in its own window...
start "n8n" cmd /k "call npx --yes n8n start"
echo Waiting for n8n to start (about 45 seconds)...
timeout /t 45 /nobreak >nul
start "" "http://localhost:5678"
echo.
echo ============================================================
echo  READY. In the browser (http://localhost:5678):
echo   1. Open the workflow named "... DEMO (mock Tally, HTTP bridge)".
echo   2. Click "Week 1 - click to run".
echo   3. For Week 2: run demo_week2_restart_mock.bat, then click
echo      "Week 2 - click to run".
echo  To stop everything: run STOP_DEMO.bat
echo ============================================================
pause
exit /b 0

:NO_NODE
echo Node.js was not found. Expected: %USERPROFILE%\Downloads\node-v22.23.5-win-x64\node-v22.23.5-win-x64\node.exe
pause
exit /b 1

:NO_PY
echo Python was not found. Open a normal Command Prompt and type: python --version
pause
exit /b 1

:LOCKED
echo The weekly_demo folder could not be reset. Close Excel and any open file in it, then run this again.
pause
exit /b 1
