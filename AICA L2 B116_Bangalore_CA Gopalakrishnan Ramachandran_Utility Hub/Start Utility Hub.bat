@echo off
rem Starts Utility Hub without a console window (first run installs Flet once).
cd /d "%~dp0"
where pyw >nul 2>nul && goto use_pyw
where pythonw >nul 2>nul && goto use_pythonw
echo Python was not found. Install it from https://www.python.org/downloads/
echo and tick "Add Python to PATH" during setup.
pause
exit /b 1
:use_pyw
py -3 -c "import flet" >nul 2>nul || (echo First run: installing Flet, please wait... & py -3 -m pip install -r requirements.txt)
start "" pyw -3 src\main.py
exit /b 0
:use_pythonw
python -c "import flet" >nul 2>nul || (echo First run: installing Flet, please wait... & python -m pip install -r requirements.txt)
start "" pythonw src\main.py
exit /b 0
