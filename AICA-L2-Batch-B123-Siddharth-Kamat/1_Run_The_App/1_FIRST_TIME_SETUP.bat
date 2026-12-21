@echo off
rem Run this ONE time. It builds a clean private folder with the helper libraries.
rem The folder lives in a short path (%LOCALAPPDATA%\SalesStudio) so Windows long-path errors cannot happen.
rem If Windows or an antivirus program is busy with a file, the install is tried again up to 3 times.
set VENVDIR=%LOCALAPPDATA%\SalesStudio\venv
set TRIES=0
cd /d "%~dp0..\6_Source_Code"
echo ============================================================
echo  First-time setup for Sales Performance Studio
echo  It downloads ready-made helper libraries only (nothing is compiled).
echo  It takes 2 to 5 minutes. Keep this window open.
echo ============================================================
echo.
echo Tip: close IDLE, other Python windows and the app before you continue.
echo.

:attempt
set /a TRIES+=1
echo ---- Attempt %TRIES% of 3 ----
echo Step 1 of 4: making a clean private folder...
if exist "%VENVDIR%" rmdir /s /q "%VENVDIR%"
python -m venv "%VENVDIR%"
if errorlevel 1 goto nopython
echo Step 2 of 4: updating the installer...
"%VENVDIR%\Scripts\python.exe" -m pip install --upgrade pip --only-binary=:all: --timeout 30 -q
echo Step 3 of 4: installing the helpers...
"%VENVDIR%\Scripts\python.exe" -m pip install --only-binary=:all: --timeout 30 --no-cache-dir -r requirements.txt
if not errorlevel 1 goto verify
if %TRIES% GEQ 3 goto failed
echo.
echo Windows or your antivirus was busy with a file. Waiting 15 seconds, then trying again...
timeout /t 15 /nobreak >nul
goto attempt

:verify
echo Step 4 of 4: checking every helper loads...
"%VENVDIR%\Scripts\python.exe" doctor.py
echo.
echo If you see "Everything the app needs is installed", close this window
echo and double-click 2_START_THE_APP.bat
pause
exit /b 0

:nopython
echo.
echo Could not start Python. Install Python from python.org and tick "Add python.exe to PATH".
pause
exit /b 1

:failed
echo.
echo The install did not finish after 3 tries. Nothing was compiled, so your laptop is safe.
echo If the message says "Access is denied", your antivirus is probably scanning the new files.
echo Wait 5 minutes, then run this file again. Take a photo of this window and send it to Claude
echo with the line: "My setup for Sales Performance Studio failed, here is the screen."
pause
exit /b 1
