@echo off
rem ===========================================================================================
rem  MedCompare: build the Windows exe (one-folder, windowed), smoke-test it, zip it.
rem  Every step stops with a readable message on the first failure.
rem
rem  Optional environment variables (all have sensible defaults):
rem    MEDCOMPARE_VENV         virtual-environment folder   (default: .venv next to this file)
rem    MEDCOMPARE_OUT          folder for dist\ and build\  (default: this folder; use a non-synced
rem                            local folder if the project lives in OneDrive/Dropbox)
rem    MEDCOMPARE_PYTHON       full path of python.exe to use instead of the py launcher
rem    MEDCOMPARE_SKIP_TESTS=1 skip step 3 (not recommended; the shipped build ran them)
rem
rem  NOTE: this file deliberately avoids ( ... ) blocks around path variables, because paths such as
rem  "Program Files (x86)" or "Batch-117)" contain parentheses and would break cmd.exe parsing.
rem ===========================================================================================
setlocal EnableExtensions
cd /d "%~dp0"
set "ROOT=%CD%"
set "VENV=%MEDCOMPARE_VENV%"
if "%VENV%"=="" set "VENV=%ROOT%\.venv"
set "OUT=%MEDCOMPARE_OUT%"
if "%OUT%"=="" set "OUT=%ROOT%"
set "DIST=%OUT%\dist"
set "WORK=%OUT%\build\pyinstaller"
set "VPY=%VENV%\Scripts\python.exe"
set "SELFLOG=%TEMP%\medcompare_selftest.txt"

echo.
echo ===== MedCompare build =====
echo Project : %ROOT%
echo Venv    : %VENV%
echo Output  : %DIST%

rem ---------------------------------------------------------------- 1. find Python 3.11 / 3.12
echo.
echo [1/7] Looking for Python 3.12 or 3.11 ...
set "PYEXE="
if not "%MEDCOMPARE_PYTHON%"=="" set "PYEXE=%MEDCOMPARE_PYTHON%"
if not defined PYEXE call :trypy 3.12
if not defined PYEXE call :trypy 3.11
if not defined PYEXE goto :nopython
echo        using %PYEXE%
"%PYEXE%" -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,12) else 1)"
if errorlevel 1 goto :badpython

rem ---------------------------------------------------------------- 2. venv + requirements
echo.
echo [2/7] Creating the virtual environment and installing requirements (needs internet once) ...
if not exist "%VPY%" "%PYEXE%" -m venv "%VENV%"
if not exist "%VPY%" goto :novenv
"%VPY%" -m pip install --disable-pip-version-check --quiet --upgrade pip
if errorlevel 1 goto :nopip
"%VPY%" -m pip install --disable-pip-version-check -r "%ROOT%\requirements.txt"
if errorlevel 1 goto :noreq
"%VPY%" -m pip freeze > "%ROOT%\requirements-lock.txt"
echo        wrote requirements-lock.txt

rem ---------------------------------------------------------------- 3. tests
echo.
echo [3/7] Running the test suite ...
if "%MEDCOMPARE_SKIP_TESTS%"=="1" goto :skiptests
set "QT_QPA_PLATFORM=offscreen"
"%VPY%" -m pytest -q -p no:cacheprovider
if errorlevel 1 goto :testsfailed
goto :build
:skiptests
echo        SKIPPED because MEDCOMPARE_SKIP_TESTS=1

rem ---------------------------------------------------------------- 4. PyInstaller
:build
echo.
echo [4/7] Building the exe with PyInstaller ...
"%VPY%" "%ROOT%\tools\make_icon.py" >nul
if errorlevel 1 goto :noicon
if exist "%ROOT%\data\selftest" rmdir /s /q "%ROOT%\data\selftest"
"%VPY%" -m tests.make_fixtures "%ROOT%\data\selftest" --selftest
if errorlevel 1 goto :noselfset
if exist "%DIST%\MedCompare" rmdir /s /q "%DIST%\MedCompare"
"%VPY%" -m PyInstaller --noconfirm --clean --distpath "%DIST%" --workpath "%WORK%" "%ROOT%\medcompare.spec"
if errorlevel 1 goto :pyifail
if not exist "%DIST%\MedCompare\MedCompare.exe" goto :noexe

rem ---------------------------------------------------------------- 5. smoke test of the exe
echo.
echo [5/7] Smoke-testing the built exe (--selftest) ...
if exist "%SELFLOG%" del "%SELFLOG%"
start /wait "" "%DIST%\MedCompare\MedCompare.exe" --selftest --selftest-log "%SELFLOG%"
set "SELFRC=%ERRORLEVEL%"
if exist "%SELFLOG%" type "%SELFLOG%"
if not "%SELFRC%"=="0" goto :selftestfailed

rem ---------------------------------------------------------------- 6. zip + optional installer
echo.
echo [6/7] Creating the zip ...
"%VPY%" -c "from app.version import __version__; print(__version__)" > "%TEMP%\medcompare_ver.txt"
if errorlevel 1 goto :zipfail
set /p VER=<"%TEMP%\medcompare_ver.txt"
set "ZIP=%DIST%\MedCompare-%VER%-win64.zip"
rem the exe (and antivirus scanning it) can still hold a lock for a moment after the selftest: wait, then retry
powershell -NoProfile -Command "Get-Process MedCompare -ErrorAction SilentlyContinue | Wait-Process -Timeout 60 -ErrorAction SilentlyContinue"
set "ZTRY=0"
:zipagain
set /a ZTRY+=1
if exist "%ZIP%" del "%ZIP%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Compress-Archive -LiteralPath '%DIST%\MedCompare' -DestinationPath '%ZIP%' -CompressionLevel Optimal"
if not errorlevel 1 goto :zipdone
if %ZTRY% GEQ 4 goto :zipfail
echo        zip attempt %ZTRY% failed (file still locked?), retrying in 10 s ...
powershell -NoProfile -Command "Start-Sleep -Seconds 10"
goto :zipagain
:zipdone

set "ISCC="
for %%P in (ISCC.exe) do set "ISCC=%%~$PATH:P"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
set "SETUP="
if not defined ISCC goto :noinno
echo        Inno Setup found: %ISCC%
"%ISCC%" /Qp "/DAppVersion=%VER%" "/DSourceDir=%DIST%\MedCompare" "/DOutDir=%DIST%" "%ROOT%\installer.iss"
if errorlevel 1 goto :innofail
set "SETUP=%DIST%\MedCompare-Setup-%VER%.exe"
goto :report
:noinno
echo        Inno Setup (ISCC.exe) not found: skipping the installer. The zip is the deliverable.

rem ---------------------------------------------------------------- 7. report
:report
echo.
echo [7/7] Done.
echo        Folder : %DIST%\MedCompare
echo        Exe    : %DIST%\MedCompare\MedCompare.exe
echo        Zip    : %ZIP%
if defined SETUP echo        Setup  : %SETUP%
powershell -NoProfile -Command "$f=Get-ChildItem -Recurse -File -LiteralPath '%DIST%\MedCompare'; '        Size   : {0:N1} MB in {1} files (zip {2:N1} MB)' -f (($f|Measure-Object Length -Sum).Sum/1MB), $f.Count, ((Get-Item -LiteralPath '%ZIP%').Length/1MB)"
echo.
echo NOTE: the exe is not code-signed, so Windows SmartScreen may warn on first run (see README.md).
endlocal
exit /b 0

rem ---------------------------------------------------------------- error exits
:nopython
echo.
echo ERROR: Python 3.12 or 3.11 was not found through the "py" launcher.
echo        Install it yourself from https://www.python.org/downloads/ (tick "py launcher"), or run:
echo            winget install Python.Python.3.12
echo        then run this file again. This script never installs Python silently.
exit /b 1
:badpython
echo ERROR: %PYEXE% is not Python 3.11 or 3.12. The OCR and Qt wheels used here are only tested on those versions.
exit /b 1
:novenv
echo ERROR: could not create the virtual environment in %VENV%
exit /b 1
:nopip
echo ERROR: pip could not be upgraded. Check your internet connection.
exit /b 1
:noreq
echo ERROR: installing requirements.txt failed. See the messages above.
exit /b 1
:testsfailed
echo.
echo ERROR: tests failed. The exe was NOT built. Fix the failures above first.
exit /b 1
:noicon
echo ERROR: could not create the application icon.
exit /b 1
:noselfset
echo ERROR: could not generate the bundled selftest reports.
exit /b 1
:pyifail
echo ERROR: PyInstaller failed. See the messages above.
exit /b 1
:noexe
echo ERROR: MedCompare.exe was not produced.
exit /b 1
:selftestfailed
echo.
echo ERROR: the built exe failed its own selftest (exit code %SELFRC%). It must not be shipped.
exit /b 1
:zipfail
echo ERROR: could not create the zip.
exit /b 1
:innofail
echo ERROR: Inno Setup failed. The zip is still usable.
exit /b 1

:trypy
py -%1 -c "import sys; print(sys.executable)" > "%TEMP%\medcompare_py.txt" 2>nul
if errorlevel 1 exit /b 0
set /p PYEXE=<"%TEMP%\medcompare_py.txt"
exit /b 0
