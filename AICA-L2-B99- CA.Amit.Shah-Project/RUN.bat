@echo off
cd /d "%~dp0"
where pyw >/dev/null 2>nul
if %errorlevel%==0 (start "" pyw ecr_generator.py & exit /b 0)
where pythonw >/dev/null 2>nul
if %errorlevel%==0 (start "" pythonw ecr_generator.py & exit /b 0)
python ecr_generator.py
pause
