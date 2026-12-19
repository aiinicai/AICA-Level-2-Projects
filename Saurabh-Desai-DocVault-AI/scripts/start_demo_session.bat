@echo off
REM DocVault AI - start a CLEAN session for recording the demonstration video.
REM Uses a separate data folder (default D:\DocVaultDemo) so that no real client data, folders or
REM history from normal use can appear on screen. Your normal data in %LOCALAPPDATA%\DocVaultAI is untouched.
setlocal
set "DEMOHOME=D:\DocVaultDemo"
if not exist "D:\" set "DEMOHOME=%PUBLIC%\DocVaultDemo"

if exist "%DEMOHOME%" (
    echo A previous demo session exists in %DEMOHOME%.
    choice /C YN /M "Delete it and start completely fresh"
    if errorlevel 2 goto start
    rmdir /S /Q "%DEMOHOME%"
)

:start
if not exist "%DEMOHOME%" mkdir "%DEMOHOME%"
set "DOCVAULT_HOME=%DEMOHOME%"
set "EXE=%~dp0..\dist\DocVaultAI\DocVaultAI.exe"
if exist "%EXE%" (
    start "" "%EXE%"
) else if exist "%~dp0..\DocVaultAI.exe" (
    start "" "%~dp0..\DocVaultAI.exe"
) else (
    set "PYTHONPATH=%~dp0..\src"
    start "" "%~dp0..\.venv\Scripts\pythonw.exe" -m docvault
)
echo DocVault AI started with demo data folder: %DEMOHOME%
endlocal
