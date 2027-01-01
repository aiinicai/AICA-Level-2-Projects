@echo off
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
%PY% -m pip install -r requirements.txt "pyinstaller>=6.22"
if errorlevel 1 goto fail
set "OUT=%~dp0..\Notice Desk - Final"
%PY% -m PyInstaller --noconfirm --clean --distpath "%OUT%" --workpath "%TEMP%\NoticeDesk_build" NoticeDesk.spec
if errorlevel 1 goto fail
echo.
echo Checking the new program. Please wait...
start "" /wait "%OUT%\NoticeDesk.exe" --check
if errorlevel 1 goto fail
start "" /wait "%OUT%\NoticeDesk.exe" --selftest
if errorlevel 1 goto fail
echo.
rem Tidy up folders left by earlier builds.
if exist "dist\NoticeDesk.exe" del /q "dist\NoticeDesk.exe"
if exist "dist" rmdir "dist"
if exist "build\NoticeDesk" rmdir /s /q "build\NoticeDesk"
if exist "build" rmdir "build"
rmdir /s /q "%TEMP%\NoticeDesk_build"
echo DONE. Your single file is NoticeDesk.exe in the folder "Notice Desk - Final".
explorer "%OUT%"
pause
exit /b 0
:fail
echo.
echo Build failed. Please send a photo of this window.
if exist "%TEMP%\gnd_selftest.txt" type "%TEMP%\gnd_selftest.txt"
pause
