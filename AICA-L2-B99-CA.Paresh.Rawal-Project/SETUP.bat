@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
    if errorlevel 1 (
        echo Python 3.12 or newer is required. Install Python, then run SETUP.bat again.
        goto :failed
    )
    python -m venv ".venv" || goto :failed
)
".venv\Scripts\python.exe" -m pip install "PyQt5==5.15.11" "pandas==3.1.1" "openpyxl==3.1.5" || goto :failed
".venv\Scripts\python.exe" -c "import pandas, openpyxl; from PyQt5 import QtWidgets, QtPrintSupport" || goto :failed
echo Setup complete. Run RUN.bat to open the application.
popd
exit /b 0

:failed
echo Setup did not complete. Review the message above.
popd
exit /b 1
