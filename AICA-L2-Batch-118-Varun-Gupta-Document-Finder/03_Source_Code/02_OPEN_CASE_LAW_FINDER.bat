@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 Case_Law_Finder.py
) else (
    python Case_Law_Finder.py
)
if errorlevel 1 (
    echo.
    echo Could not open the program. Run 01_INSTALL_ONCE.bat first.
    pause
)
