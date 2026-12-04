@echo off
title Build MCA Resolution Generator v3.0 - Windows EXE
cd /d "%~dp0"
echo ============================================================
echo  MCA Secretarial and Board Resolution Generator v3.0
echo  Building the Windows application (.exe)
echo  This takes 5 to 15 minutes. Please keep this window open.
echo ============================================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo Python was not found. Install Python 3.11 or 3.12 from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" during installation. Then run this file again.
    pause
    exit /b 1
)

echo [1/4] Creating a clean build environment...
if not exist "build_env\Scripts\python.exe" (
    python -m venv build_env
    if errorlevel 1 goto failed
)

echo [2/4] Installing the required libraries...
build_env\Scripts\python -m pip install --upgrade pip >nul
build_env\Scripts\python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto failed

echo [3/4] Building the application...
build_env\Scripts\python -m PyInstaller --noconfirm --onedir --name MCA_Resolution_Generator_v3 ^
  --add-data "mca_resolution_generator_v3.py;." ^
  --collect-all streamlit --copy-metadata streamlit ^
  --collect-submodules google.genai --copy-metadata google-genai ^
  --copy-metadata anthropic --copy-metadata openai --collect-data docx ^
  --exclude-module pkg_resources ^
  run_app.py
if errorlevel 1 goto failed

echo [4/4] Done.
echo.
echo ============================================================
echo  SUCCESS. Your application is in:
echo  %~dp0dist\MCA_Resolution_Generator_v3\
echo.
echo  Double-click MCA_Resolution_Generator_v3.exe in that folder.
echo  To share it, zip the whole MCA_Resolution_Generator_v3 folder.
echo ============================================================
explorer "%~dp0dist\MCA_Resolution_Generator_v3"
pause
exit /b 0

:failed
echo.
echo The build failed. Please note the error shown above.
pause
exit /b 1
