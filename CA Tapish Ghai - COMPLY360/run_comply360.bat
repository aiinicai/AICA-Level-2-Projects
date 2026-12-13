@echo off
setlocal EnableExtensions EnableDelayedExpansion
rem ============================================================================
rem  COMPLY360 launcher  (Windows 10 / 11)
rem    run_comply360.bat              start the application
rem    run_comply360.bat install      force re-installation of dependencies
rem    run_comply360.bat check        verify the installation only
rem    run_comply360.bat selftest     run the automated test-suite
rem    run_comply360.bat server       host without a window for an always-on office PC
rem ============================================================================
cd /d "%~dp0"
title COMPLY360
set "EXITCODE=0"
set "MODE=%~1"

rem ---- 1. locate Python 3.12+ ------------------------------------------------
set "PYCMD="
where py >nul 2>nul && (py -3 -c "import sys" >nul 2>nul && set "PYCMD=py -3")
if not defined PYCMD (where python >nul 2>nul && set "PYCMD=python")
if not defined PYCMD (
    echo [ERROR] Python was not found.
    echo         Install Python 3.12 or later from https://www.python.org/downloads/
    echo         and tick "Add python.exe to PATH" during setup, then run this file again.
    set "EXITCODE=1" & goto :fail
)
%PYCMD% -c "import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.12 or later is required. Found:
    %PYCMD% --version
    set "EXITCODE=2" & goto :fail
)

if not exist "comply360.py" (
    echo [ERROR] comply360.py was not found next to this file ^(%~dp0^).
    set "EXITCODE=3" & goto :fail
)

rem ---- 2. requirements.txt (recreated if missing) ----------------------------
if not exist "requirements.txt" (
    echo Creating requirements.txt ...
    (
        echo PySide6-Essentials^>=6.6
        echo SQLAlchemy^>=2.0,^<3
        echo pandas^>=2.1
        echo openpyxl^>=3.1
        echo reportlab^>=4.0
        echo APScheduler^>=3.10,^<4
        echo matplotlib^>=3.8
        echo Pillow^>=10.0
    ) > requirements.txt
)

rem ---- 3. virtual environment ------------------------------------------------
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment ^(.venv^) ...
    %PYCMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create the virtual environment.
        set "EXITCODE=4" & goto :fail
    )
    set "MODE=install"
)
call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo [ERROR] Could not activate the virtual environment. Delete the .venv folder and try again.
    set "EXITCODE=5" & goto :fail
)

rem ---- 4. dependencies (only when needed) -----------------------------------
if /i not "%MODE%"=="install" (
    if not exist ".venv\requirements.installed" set "MODE=install"
)
if /i not "%MODE%"=="install" (
    fc /b "requirements.txt" ".venv\requirements.installed" >nul 2>nul
    if errorlevel 1 set "MODE=install"
)
if /i "%MODE%"=="install" (
    rem -- free-space check on the drive that holds this folder --
    set "FREEMB="
    for /f "usebackq delims=" %%F in (`powershell -NoProfile -Command "[math]::Floor((Get-Item '%~dp0').PSDrive.Free/1MB)" 2^>nul`) do set "FREEMB=%%F"
    if defined FREEMB (
        echo Free space on this drive: !FREEMB! MB
        if !FREEMB! LSS 1200 (
            echo.
            echo [ERROR] Not enough free disk space ^(!FREEMB! MB free, about 1200 MB needed^).
            echo         Free some space, OR move this whole folder to another drive ^(for example D:\COMPLY360^)
            echo         and run run_comply360.bat from there. Then try again.
            set "EXITCODE=8" & goto :fail
        )
    )
    rem -- keep pip's temporary files and cache inside this folder, not on a full C: drive --
    if not exist ".tmp" mkdir ".tmp"
    set "TMP=%~dp0.tmp"
    set "TEMP=%~dp0.tmp"
    set "PIP_CACHE_DIR=%~dp0.tmp\pipcache"
    echo Installing dependencies ^(first run needs internet; afterwards the application works offline^) ...
    python -m pip install --disable-pip-version-check --no-cache-dir --upgrade pip
    python -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt
    if errorlevel 1 (
        echo.
        echo [ERROR] Dependency installation failed.
        echo         - "No space left on device": free disk space ^(need about 1200 MB^) or move this folder to another drive,
        echo           delete the .venv folder, and run this file again.
        echo         - Otherwise check your internet connection / proxy and run again.
        rmdir /s /q ".tmp" >nul 2>nul
        set "EXITCODE=6" & goto :fail
    )
    rmdir /s /q ".tmp" >nul 2>nul
    copy /y "requirements.txt" ".venv\requirements.installed" >nul
)

rem ---- 5. verify -------------------------------------------------------------
python comply360.py --check
if errorlevel 1 (
    echo.
    echo [ERROR] Some packages are missing or broken. Run:  run_comply360.bat install
    del ".venv\requirements.installed" >nul 2>nul
    set "EXITCODE=7" & goto :fail
)
if /i "%~1"=="check" goto :done
if /i "%~1"=="install" goto :done

rem ---- 6. run ----------------------------------------------------------------
if /i "%~1"=="selftest" (
    python comply360.py --selftest
) else if /i "%~1"=="server" (
    python comply360.py --serve %~2
) else (
    python comply360.py
)
set "EXITCODE=%ERRORLEVEL%"
if not "%EXITCODE%"=="0" (
    echo.
    echo [ERROR] COMPLY360 stopped with exit code %EXITCODE%.
    echo         Details are in the log file under %%APPDATA%%\COMPLY360\Logs\comply360.log
    goto :fail
)
goto :done

:fail
echo.
echo ============================================================
echo  The window stays open so you can read the message above.
echo ============================================================
pause
exit /b %EXITCODE%

:done
if /i "%~1"=="selftest" pause
endlocal & exit /b 0
