@echo off
title Utility Hub - Android APK build
rem Builds the Android APK using WSL (Linux inside Windows) - same method as GR Password Vault.
rem The APK is saved in the "Android APK" folder next to this file.
rem A full log is also written to build_log.txt next to this file.
cd /d "%~dp0"
where wsl >nul 2>nul || goto nowsl
wsl -l -q >nul 2>nul || goto nodistro
echo.
echo  Building Utility Hub for Android...
echo  First time: about 30-60 minutes and ~8 GB of downloads. Later builds: a few minutes.
echo  Ubuntu may ask for its password once (the one you chose when setting up Ubuntu).
echo.
wsl --cd "%~dp0." -e bash ./build_android.sh
if errorlevel 1 goto failed
explorer "%~dp0Android APK"
goto end

:nowsl
:nodistro
echo.
echo  WSL (Linux for Windows) is not set up yet. One-time setup:
echo    1. Right-click Start, choose "Terminal (Admin)" and run:   wsl --install
echo    2. Restart the PC.
echo    3. Open "Ubuntu" from the Start menu once and choose a username and password.
echo    4. Double-click this file again.
echo.
goto end

:failed
echo.
echo  The build did not finish. Scroll up to see the error (also saved in build_log.txt).
echo.

:end
pause
