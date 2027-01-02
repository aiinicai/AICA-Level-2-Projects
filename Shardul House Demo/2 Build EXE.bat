@echo off
title Shardul House - build EXE
cd /d "%~dp0"
if not exist "main.py" goto notready
call "tools\prepare.bat"
if errorlevel 1 goto failed
taskkill /f /im "Shardul House Demo.exe" >nul 2>nul
echo Making the EXE. This takes a few minutes...
"%LOCALAPPDATA%\PayrollSimplifiedTools\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --name "Shardul House Demo" --icon "%~dp0assets\logo.ico" --collect-all pypdfium2_raw --collect-data pypdfium2 --add-data "%~dp0assets;assets" --add-data "%~dp0demo_data;demo_data" --distpath "%~dp0EXE" --workpath "%LOCALAPPDATA%\PayrollSimplifiedTools\build" --specpath "%LOCALAPPDATA%\PayrollSimplifiedTools\build" "%~dp0main.py"
if errorlevel 1 goto failed
echo.
echo Done. The EXE is in the folder named EXE.
start "" "%~dp0EXE"
pause
exit /b 0
:notready
echo Please extract the zip file first: right-click it and choose "Extract All".
pause
exit /b 1
:failed
echo.
echo The EXE could not be made. Please send a photo of this window.
pause
exit /b 1
