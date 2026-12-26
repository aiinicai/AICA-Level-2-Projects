@echo off
title SocialPoster
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist ".venv\Scripts\python.exe" (
  echo First run: setting up SocialPoster. This takes a minute...
  %PY% -m venv .venv || (echo Python was not found. Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH". & pause & exit /b 1)
  ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
)
echo Checking required packages...
".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt || (echo Could not install the required packages. Check your internet connection. & pause & exit /b 1)
".venv\Scripts\python.exe" app.py
pause
