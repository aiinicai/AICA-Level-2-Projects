@echo off
rem Prepares Python and the libraries, once. Needs internet only the first time.
set "TOOLS=%LOCALAPPDATA%\PayrollSimplifiedTools"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%TOOLS%\ready4.txt" exit /b 0
if exist "%TOOLS%\Scripts\python.exe" goto libraries
echo First-time preparation. Please keep the internet on; this takes a few minutes.
if exist "%PY%" goto libraries
py -3.12 -c "import sys" >nul 2>nul
if errorlevel 1 goto download
for /f "delims=" %%P in ('py -3.12 -c "import sys; print(sys.executable)"') do set "PY=%%P"
goto libraries
:download
echo Downloading Python from python.org...
curl -L --fail -o "%TEMP%\python-3.12.10-amd64.exe" https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe
if errorlevel 1 exit /b 1
echo Installing Python...
start /wait "" "%TEMP%\python-3.12.10-amd64.exe" /quiet InstallAllUsers=0 PrependPath=0 Include_test=0
if not exist "%PY%" exit /b 1
:libraries
echo Downloading the libraries...
if exist "%TOOLS%\Scripts\python.exe" goto install
"%PY%" -m venv "%TOOLS%"
if errorlevel 1 exit /b 1
:install
"%TOOLS%\Scripts\python.exe" -m pip install --upgrade pip
"%TOOLS%\Scripts\python.exe" -m pip install -r "%~dp0..\requirements.txt"
if errorlevel 1 exit /b 1
echo ready> "%TOOLS%\ready4.txt"
exit /b 0
