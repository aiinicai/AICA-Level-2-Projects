@echo off
setlocal
cd /d "%~dp0"
title VS Invoice and Bank Parser

rem --- find Python (python or the py launcher)
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY ( where py >nul 2>nul && set "PY=py" )
if not defined PY (
    echo Python was not found. Install Python 3.10 or newer from python.org
    echo ^(tick "Add python.exe to PATH" and keep "tcl/tk and IDLE" selected^), then run this file again.
    pause
    exit /b 1
)

rem --- first run only: install libraries (marker file stops it repeating)
if not exist ".deps_ok" (
    echo First run: installing required libraries. This needs internet and takes a few minutes...
    %PY% -m pip install --upgrade pip
    %PY% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo Installation failed. Check the internet connection and run this file again.
        pause
        exit /b 1
    )
    echo ok> .deps_ok
)

%PY% run_app.py
if errorlevel 1 (
    echo.
    echo The app closed with an error. Send a screenshot of this window.
    pause
)
endlocal
