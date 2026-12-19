@echo off
REM DocVault AI - build a one-folder Windows executable with PyInstaller.
REM Output: dist\DocVaultAI\DocVaultAI.exe
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo The virtual environment was not found. Run setup.bat first.
    exit /b 1
)
echo Running tests before building ...
".venv\Scripts\python.exe" -m pytest -q
if errorlevel 1 (
    echo Tests failed - build aborted.
    exit /b 1
)
echo Building ...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean DocVaultAI.spec
if errorlevel 1 (
    echo ERROR: PyInstaller build failed.
    exit /b 1
)
echo.
echo Build finished: dist\DocVaultAI\DocVaultAI.exe
endlocal
