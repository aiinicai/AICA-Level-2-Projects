@echo off
REM Builds the Windows executable with PyInstaller.
REM   build_exe.bat           -> dist\CAFileManager\CAFileManager.exe   (folder build, fast start-up)
REM   build_exe.bat onefile   -> dist\CAFileManager.exe                 (single file, slower start-up)
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\pip install -r requirements.txt
)
if "%1"=="onefile" set CAFM_ONEFILE=1
.venv\Scripts\python tools\make_templates.py
.venv\Scripts\pyinstaller --noconfirm --clean CAFileManager.spec
if errorlevel 1 exit /b 1
if "%1"=="onefile" (set EXE=dist\CAFileManager.exe) else (set EXE=dist\CAFileManager\CAFileManager.exe)
"%EXE%" --selftest
echo Build finished: %EXE%
