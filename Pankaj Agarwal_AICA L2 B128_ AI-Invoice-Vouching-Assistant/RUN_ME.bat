@echo off
setlocal
cd /d "%~dp0"
set "LOG=%~dp0setup_log.txt"
set "ENV=%LOCALAPPDATA%\AIVouch"
set "VPY=%ENV%\Scripts\python.exe"
echo ==== %DATE% %TIME% ==== > "%LOG%"
if exist "%ENV%\ready.txt" goto run

echo [1 of 3] Finding Python...
set "PY="
for %%P in ("%ProgramFiles%\Python314\python.exe" "%ProgramFiles%\Python313\python.exe" "%ProgramFiles%\Python312\python.exe" "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%LOCALAPPDATA%\Programs\Python\Python311\python.exe") do if not defined PY if exist %%P set "PY=%%~P"
if defined PY goto found
for /f "delims=" %%P in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%P"
if defined PY goto found
for /f "delims=" %%P in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%P"
if defined PY goto found
echo Python was not found >> "%LOG%"
echo Python was not found. Install it from python.org and run this again.
goto fail

:found
echo Using: %PY%
echo Using: %PY% >> "%LOG%"
"%PY%" -c "import sys,platform;print(sys.version, platform.architecture())" >> "%LOG%" 2>&1
echo [2 of 3] Preparing a separate space for the app...
"%PY%" -m venv "%ENV%" >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo [3 of 3] Installing libraries. This takes several minutes. Do not close this window.
"%VPY%" -m pip install --disable-pip-version-check --only-binary=:all: --retries 10 --timeout 60 --log "%~dp0pip_log.txt" -r requirements.txt
if errorlevel 1 goto fail
echo Checking the libraries...
"%VPY%" -c "import onnxruntime, sklearn, rapidocr, zxingcpp, pymupdf, pandas, openpyxl, rapidfuzz, cryptography, PyQt5.QtWidgets; print('All libraries load')" >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo ok > "%ENV%\ready.txt"

:run
echo Starting the app. Keep this window open while you use it.
echo Starting app >> "%LOG%"
"%VPY%" app.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo App closed normally >> "%LOG%"
exit /b 0

:fail
echo FAILED >> "%LOG%"
echo.
echo It did not finish. Tell Claude "failed" - the details are saved in setup_log.txt.
pause
exit /b 1
