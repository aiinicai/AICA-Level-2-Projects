@echo off
cd /d "%~dp0"
echo %~dp0 | find /i ".zip" >nul
if not errorlevel 1 (
  echo.
  echo  Please EXTRACT the zip first: right-click the zip -^> Extract All, then open the extracted folder.
  pause
  exit /b 1
)
call "%~dp04_Executable_Files\START_DASHBOARD_Windows.bat" %*
