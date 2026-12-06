@echo off
setlocal
title Build JE Analysis Tool installer
cd /d "%~dp0"

rem 1. Make sure the .exe exists
if not exist "dist\JE_Analysis_Tool.exe" (
  echo dist\JE_Analysis_Tool.exe not found - building it first...
  call build_exe.bat
  if not exist "dist\JE_Analysis_Tool.exe" ( echo [X] The .exe was not built. & goto :end )
)

rem 2. Find Inno Setup's compiler
set "ISCC="
for %%P in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do (
  if exist %%P set "ISCC=%%~P"
)
if not defined ISCC (
  echo.
  echo [X] Inno Setup is not installed. It is free and needed only on THIS computer.
  echo     Install it with:   winget install JRSoftware.InnoSetup
  echo     or download from:  https://jrsoftware.org/isdl.php
  echo     Then run build_installer.bat again.
  goto :end
)

rem 3. Build the installer
"%ISCC%" installer.iss || ( echo [X] Installer build failed. & goto :end )
echo.
echo ==================================================================
echo  DONE.  Installer:  %CD%\installer_output\JE_Analysis_Tool_Setup.exe
echo  Give this Setup file to users - they install it like any other app.
echo ==================================================================
explorer installer_output

:end
echo.
pause
