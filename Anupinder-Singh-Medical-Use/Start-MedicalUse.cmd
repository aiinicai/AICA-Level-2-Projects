@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if not exist "MedicalUse.pyw" (
    echo Extract the entire ZIP before running this launcher.
    goto :failed
)

if exist "MedicalUse.exe" (
    start "" "%~dp0MedicalUse.exe"
    exit /b
)

set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3.12 -c "import sys; assert sys.maxsize > 2**32" >nul 2>nul
        if not errorlevel 1 (
            py -3.12 -m venv .venv
            if errorlevel 1 goto :failed
        )
    )
    if not exist "%PYTHON%" (
        where python >nul 2>nul
        if not errorlevel 1 (
            python -c "import sys; assert sys.version_info[:2] == (3, 12) and sys.maxsize > 2**32" >nul 2>nul
            if not errorlevel 1 (
                python -m venv .venv
                if errorlevel 1 goto :failed
            )
        )
    )
)
if not exist "%PYTHON%" (
    echo Python 3.12 64-bit was not found. Install it with Tcl/Tk included.
    echo To use Medical Use without Python, open the standalone MedicalUse.exe.
    goto :failed
)
"%PYTHON%" -c "import tkinter, cryptography, openpyxl, reportlab" >nul 2>nul
if errorlevel 1 (
    "%PYTHON%" -m pip install -r requirements.txt
    if errorlevel 1 goto :failed
)
"%PYTHON%" "MedicalUse.pyw"
if not errorlevel 1 exit /b 0

:failed
echo.
echo Medical Use could not start. Review the message above.
pause
exit /b 1
