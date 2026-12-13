@echo off
setlocal
title Build GSTR-9 PRO EXE
for %%I in ("%~dp0.") do set "APP_DIR=%%~fI"
cd /d "%APP_DIR%"

set "PYTHON="
where py >nul 2>nul
if not errorlevel 1 (
    py -3 --version >nul 2>nul
    if not errorlevel 1 set "PYTHON=py -3"
)
if not defined PYTHON (
    where python >nul 2>nul
    if not errorlevel 1 set "PYTHON=python"
)

if not defined PYTHON (
    echo ERROR: Python 3 was not found.
    echo Install Python 3 and select "Add Python to PATH", then run this file again.
    goto :finish
)

if not exist "%APP_DIR%\GSTR9.py" (
    echo ERROR: GSTR9.py was not found next to this batch file.
    echo Keep Build_GSTR9_EXE.bat and GSTR9.py in the same folder.
    goto :finish
)

%PYTHON% -c "import PyInstaller, openpyxl, xlrd, pymupdf" >nul 2>nul
if errorlevel 1 (
    echo Installing required Python packages. An internet connection may be needed...
    %PYTHON% -m pip install pyinstaller openpyxl xlrd pymupdf
    if errorlevel 1 (
        echo ERROR: Could not install required packages.
        goto :finish
    )
)

echo.
echo Building GSTR9_PRO.exe. Please wait...
%PYTHON% -m PyInstaller --noconfirm --clean --onefile --windowed --name GSTR9_PRO --collect-all pymupdf --distpath "%APP_DIR%" --workpath "%APP_DIR%\build" --specpath "%APP_DIR%\build" "%APP_DIR%\GSTR9.py"
if errorlevel 1 (
    echo.
    echo BUILD FAILED. Read the error above, correct it, then run this file again.
    goto :finish
)

echo.
echo BUILD SUCCESSFUL.
echo Your application is here:
echo "%APP_DIR%\GSTR9_PRO.exe"

:finish
echo.
pause
endlocal
