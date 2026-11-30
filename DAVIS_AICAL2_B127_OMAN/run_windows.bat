@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
if not exist ".venv\Scripts\python.exe" (
    echo First run: creating a private Python environment...
    %PY% -m venv .venv || goto :fail
)
if not exist ".venv\installed.ok" (
    echo Installing libraries. This needs internet and a few minutes...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :fail
    echo ok> ".venv\installed.ok"
)
echo Starting the tool. Your browser will open. Close this window to stop it.
".venv\Scripts\python.exe" -m streamlit run app.py
if errorlevel 1 goto :fail
exit /b 0
:fail
echo.
echo Something went wrong. Check that Python 3.10 or later is installed and "Add to PATH" was ticked.
pause
exit /b 1
