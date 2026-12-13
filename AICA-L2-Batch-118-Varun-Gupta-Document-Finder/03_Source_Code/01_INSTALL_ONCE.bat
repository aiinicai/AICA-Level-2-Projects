@echo off
setlocal
cd /d "%~dp0"
echo.
echo ===========================================
echo    DOCUMENT FINDER - ONE TIME INSTALL
 echo ===========================================
echo.
where py >nul 2>nul
if %errorlevel%==0 (
    set "PYTHON_CMD=py -3"
) else (
    set "PYTHON_CMD=python"
)
%PYTHON_CMD% --version
if errorlevel 1 (
    echo.
    echo ERROR: Install Python from https://www.python.org/downloads/
    echo Tick 'Add python.exe to PATH' during Python installation.
    pause
    exit /b 1
)
%PYTHON_CMD% -m pip install --upgrade pymupdf python-docx openpyxl
if errorlevel 1 (
    echo.
    echo Installation failed. Check internet connection and Python installation.
    pause
    exit /b 1
)
echo.
echo Installing support for old .doc files (requires Microsoft Word)...
%PYTHON_CMD% -m pip install --upgrade pywin32
if errorlevel 1 echo NOTE: Old .doc files may not work. PDF and .docx still work.
echo.
echo Setup complete. Double-click 02_OPEN_CASE_LAW_FINDER.bat
pause
