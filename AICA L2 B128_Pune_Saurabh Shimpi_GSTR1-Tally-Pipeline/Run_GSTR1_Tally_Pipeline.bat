@echo off
cd /d "%~dp0"
if exist "GSTR1_Tally_Pipeline.exe" (
    start "" "GSTR1_Tally_Pipeline.exe"
    exit /b 0
)
if exist "GSTR1_Tally_Pipeline_v2.exe" (
    start "" "GSTR1_Tally_Pipeline_v2.exe"
    exit /b 0
)
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "Run_GSTR1_Tally_Pipeline.pyw"
) else (
    python "02_Source_Code\main_app.py"
)
