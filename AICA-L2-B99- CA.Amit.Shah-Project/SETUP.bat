@echo off
title ECR Generator - one time setup
echo.
echo  ECR Generator v4.0 - installing the required Python packages (one time only)...
echo.
where py >/dev/null 2>nul
if %errorlevel%==0 (set PY=py) else (where python >/dev/null 2>/dev/null && set PY=python)
if not defined PY (
  echo  Python is not installed. Install Python 3.10 or newer from python.org
  echo  and tick "Add python.exe to PATH", then run SETUP.bat again.
  pause
  exit /b 1
)
%PY% -m pip install --upgrade pip
%PY% -m pip install openpyxl xlrd reportlab holidays
echo.
echo  Done. Now double-click RUN.bat to start the program.
pause
