@echo off
setlocal
title JE Analysis Tool
cd /d "%~dp0"

echo ==================================================================
echo  JE Analysis Tool - starting...
echo ==================================================================

rem --- 1. Must be run from an extracted folder, not from inside the zip
if not exist "jvtool\server.py" (
  echo.
  echo [X] The tool files were not found next to this .bat file.
  echo     Right-click JE_Analysis_Tool.zip, choose "Extract All...",
  echo     then open the extracted je_analysis_tool folder and run run_app.bat again.
  goto :end
)

rem --- 2. Find Python: try the "py" launcher first, then "python"
set "PY="
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY (
  python -c "import sys" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo.
  echo [X] Python is not installed, or Windows cannot find it.
  echo     1. Download Python 3.11 or newer from https://www.python.org/downloads/
  echo     2. During setup TICK the box "Add python.exe to PATH".
  echo     3. Close this window and double-click run_app.bat again.
  echo     If typing "python" opens the Microsoft Store, turn off the "App execution
  echo     aliases" for python.exe and python3.exe in Windows Settings, Apps, Advanced app settings.
  goto :end
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" || (
  echo [X] Python 3.9 or newer is required. Found:
  %PY% --version
  goto :end
)
echo [OK] Using:
%PY% --version

rem --- 3. Install packages once
%PY% -c "import pandas, openpyxl, xlsxwriter, defusedxml" >nul 2>&1 || (
  echo.
  echo Installing required packages ^(one time, needs internet^)...
  %PY% -m pip install --user -r requirements.txt || (
    echo.
    echo [X] Package installation failed. If your office network blocks the internet,
    echo     ask IT to install: pandas openpyxl xlsxwriter
    goto :end
  )
)

rem --- 4. Start
echo.
%PY% run_app.py
if errorlevel 1 echo [X] The tool stopped with an error - see the message above.

:end
echo.
pause
