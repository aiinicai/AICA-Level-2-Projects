@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto :notinstalled
rem Usage: run.bat [viewer or selftest or timeline or alerts or agent or purge]
rem   no argument = show status
if "%~1"=="" goto :status
if /i "%~1"=="agent" goto :agent
if /i "%~1"=="viewer" goto :viewer
".venv\Scripts\python.exe" -m aidw.cli %*
exit /b %ERRORLEVEL%

:status
".venv\Scripts\python.exe" -m aidw.cli status
exit /b %ERRORLEVEL%

:viewer
start "" ".venv\Scripts\pythonw.exe" -m aidw.viewer.app %2 %3
exit /b 0

:agent
".venv\Scripts\python.exe" -m aidw.recorder.agent --console
exit /b %ERRORLEVEL%

:notinstalled
echo The program is not installed yet. Run install.bat first as Administrator.
exit /b 1
