@echo off
setlocal
cd /d "%~dp0"
rem EXPERIMENTAL - NOT VERIFIED. Builds a stand-alone recorder agent EXE with PyInstaller.
rem Stage 1 is delivered and supported as an installed Python application (install.bat).
rem This EXE has not been tested; pynput/comtypes hidden imports may need adjustment.
rem The Windows service still needs the Python environment (pywin32 service host).
if not exist ".venv\Scripts\python.exe" (
    echo Run install.bat first.
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install pyinstaller || exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onefile --noconsole --name AIDWAgent ^
    --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 ^
    --collect-submodules pywinauto --collect-submodules comtypes ^
    -p . aidw\recorder\agent.py
if errorlevel 1 (
    echo Build failed. See messages above.
    exit /b 1
)
echo Built dist\AIDWAgent.exe - UNTESTED, check the logs before relying on it
