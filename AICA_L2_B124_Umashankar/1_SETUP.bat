@echo off
cd /d "%~dp0"
if exist venv rmdir /s /q venv
py -3.14 -m venv venv || python -m venv venv
if not exist venv\Scripts\python.exe (echo Could not find Python 3.14 & pause & exit /b)
venv\Scripts\python -c "import sys,struct; sys.exit(0 if sys.version_info[:2]==(3,14) and struct.calcsize('P')==8 else 1)" || (echo Python 3.14 64-bit is needed & pause & exit /b)
if exist wheels (venv\Scripts\python -m pip install --no-index --find-links=wheels -r requirements.txt) else (venv\Scripts\python -m pip install -r requirements.txt)
if errorlevel 1 (echo SETUP FAILED - send a screenshot) else (echo SETUP COMPLETED)
pause
